"""The layer pipeline (ADR-0101), offline.

Everything here runs from `tests/fixtures/layers`: the two sites' answers for
20 U.S.C. 1681 as the collector cached them, a hand-written answer in the form
the model returns, the layer that answer builds, and the hand attribution of
the same section from the Title IX report the feature is modelled on.
"""

import argparse
import copy
from concurrent.futures import ThreadPoolExecutor
from dataclasses import astuple
import email.message
import gzip
import http.client
import io
import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from ingest.parser import parser_for_fragment
from ingest.records import Apparatus, ApparatusNote, ApparatusParagraph, Reference, utf16_length
from provenance import attribute, batches, check, parts, review
from provenance import layer as layer_format
from provenance.__main__ import command_run, slug
from provenance.collect import (
    EDITORS,
    Note,
    Packet,
    Source,
    StatuteText,
    SECTION_CHARS,
    STATUTE_CHARS,
    STATUTES_API,
    CODE_API,
    CollectError,
    _act_name,
    _credit_date,
    act_name,
    _placed,
    _positive_law,
    _read_credit,
    _set_out as _set_out_provision,
    _sources,
    citation_of,
    collect,
    law_label,
    law_of,
    source_id,
    _with_laws_in_words,
)
from provenance.cost import Usage
from provenance.http import FetchError, Fetcher, NotCached, Response, quote
from provenance.packet import Offsets, QuoteError, fold, section_text, subtract

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "layers"
NS = 'xmlns="http://xml.house.gov/schemas/uslm/1.0"'


@pytest.fixture(scope="module")
def packet():
    return collect("20 U.S.C. 1681", Fetcher(FIXTURES / "cache", offline=True))


@pytest.fixture(scope="module")
def answer():
    return json.loads((FIXTURES / "t20-s1681.answer.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def golden():
    return json.loads((FIXTURES / "t20-s1681.layer.json").read_text(encoding="utf-8"))


def text_of(xml: str):
    return section_text("/us/usc/t0/s1", parser_for_fragment(xml).text_stream(xml))


# ------------------------------------------------------------------ segments

SECTION = (
    f'<section {NS} identifier="/us/usc/t0/s1"><num>§ 1.</num><heading> Name</heading>\n'
    f'<subsection identifier="/us/usc/t0/s1/a"><num>(a)</num><heading> Rule</heading>'
    f"<content>The  Secretary\nshall act, and the Secretary may wait "
    f'<ref class="footnoteRef" idref="fn1">1</ref><note type="footnote" id="fn1"><num>1</num> So in original.</note> here.</content>'
    f"</subsection>\n"
    f'<subsection identifier="/us/usc/t0/s1/b"><num>(b)</num><content> Second.</content></subsection>'
    f"</section>"
)


def test_segments_are_the_stream_cut_by_provision_with_headings_apart():
    text = text_of(SECTION)
    assert [(s.key, s.role, text.short(s.block), s.view) for s in text.segments] == [
        ("H1", "heading", ".", "Name"),
        ("H2", "heading", "a", "Rule"),
        ("S1", "text", "a", "(a) The Secretary shall act, and the Secretary may wait [^F1] here."),
        ("S2", "text", "b", "(b) Second."),
    ]
    assert text.text[text.number[0] : text.number[1]] == "§ 1."
    assert [(f.key, f.text) for f in text.footnotes] == [("F1", "1 So in original.")]


def test_a_quotation_becomes_a_range_of_the_stream():
    text = text_of(SECTION)
    segment = text.segment("S1")
    start, end = segment.locate("shall act")
    assert text.text[start:end] == "shall act"
    # Whitespace is one space in the view and whatever it is in the stream.
    start, end = segment.locate("The Secretary shall")
    assert text.text[start:end] == "The  Secretary\nshall"


def test_a_quotation_has_to_name_one_place():
    segment = text_of(SECTION).segment("S1")
    with pytest.raises(QuoteError, match="more than once"):
        segment.locate("Secretary")
    with pytest.raises(QuoteError, match="not in the segment"):
        segment.locate("Commissioner")
    start, end = segment.locate("Secretary", within="the Secretary may wait")
    assert text_of(SECTION).text[start:end] == "Secretary"
    with pytest.raises(QuoteError, match="`within` is not in the segment"):
        segment.locate("Secretary", within="the Secretary might")


def test_a_quotation_its_within_holds_more_than_once_is_the_one_within_ends_with():
    """The "a" of "may": every run that occurs once in the segment and holds
    that letter holds an "a" of "Secretary" or "wait" too (ADR-0124)."""
    text = text_of(SECTION)
    segment = text.segment("S1")
    start, end = segment.locate("a", within="the Secretary ma")
    assert text.text[start:end] == "a"
    assert text.text[start - 1 : end + 1] == "may"
    # A run that holds the words more than once and ends with other words names no place.
    with pytest.raises(QuoteError, match="more than once in `within`, which does not end with it"):
        segment.locate("a", within="the Secretary may")
    # The run still has to occur once.
    with pytest.raises(QuoteError, match="`within` occurs more than once"):
        segment.locate("y", within="Secretary")
    # Words the run holds once are found wherever they stand in it.
    start, end = segment.locate("m", within="the Secretary may")
    assert text.text[start : end + 2] == "may"


def test_a_quotation_typed_with_plain_quotes_and_dashes_still_matches():
    xml = f'<section {NS} identifier="/us/usc/t0/s1"><content>the term “park” means—</content></section>'
    text = text_of(xml)
    start, end = text.segments[0].locate('"park" means-')
    assert text.text[start:end] == "“park” means—"
    assert fold("“a” –") == '"a" -'


def test_a_quotation_across_a_footnote_covers_it_and_the_hole_is_cut_out():
    text = text_of(SECTION)
    segment = text.segment("S1")
    for quote in ("may wait [^F1] here", "may wait here"):
        span = segment.locate(quote)
        pieces = subtract(span, segment.holes)
        assert [text.text[a:b] for a, b in pieces] == ["may wait ", " here"]


def test_offsets_convert_between_code_points_and_utf16():
    offsets = Offsets("a\U0001d7d8b")
    assert [offsets.to_utf16(i) for i in range(4)] == [0, 1, 3, 4]
    assert [offsets.to_index(u) for u in (0, 1, 3, 4)] == [0, 1, 2, 3]


# ------------------------------------------------------------------ collect


def test_law_identifiers():
    assert law_of("/us/pl/92/318/tIX/s901") == "/us/pl/92/318"
    assert law_of("/us/act/1890-07-02/ch647/s1") == "/us/act/1890-07-02/ch647"
    assert law_of("/us/stat/86/373") is None
    assert law_of("/us/usc/t20/s1681") is None
    assert source_id("/us/pl/92/318") == "pl-92-318"
    assert law_label("/us/pl/92/318") == "Pub. L. 92–318"
    assert law_label("/us/act/1890-07-02/ch647") == "Act of July 2, 1890, ch. 647"


def test_a_url_carries_an_en_dash_percent_encoded():
    assert quote("https://example.org/api/v1", "/us/usc/t42/s2000d–1").endswith("/us/usc/t42/s2000d%E2%80%931")
    with pytest.raises(ValueError):
        quote("http://example.org", "/x")


def test_an_offline_fetcher_refuses_what_it_does_not_hold():
    with pytest.raises(NotCached):
        Fetcher(FIXTURES / "cache", offline=True).get("https://uscode.linkedlegislation.org/api/v1/us/usc/t20/s9999")


def test_a_refreshed_address_is_asked_for_once_and_its_cached_answer_replaced(tmp_path, monkeypatch):
    code, statutes = "https://code.example/api/v1", "https://statutes.example/api/v1"
    fetcher = Fetcher(tmp_path, delay=0, refresh=(code,))
    for url in (f"{code}/us/usc/t20/s1681", f"{statutes}/us/pl/92/318/s901"):
        path = fetcher.path_for(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"url": url, "status": 200, "body": {"text": "as cached"}}), encoding="utf-8")
    asked = []

    def fetch(url):
        asked.append(url)
        return 200, {"text": "as served now"}

    monkeypatch.setattr(fetcher, "_fetch", fetch)

    assert fetcher.get(f"{code}/us/usc/t20/s1681").body == {"text": "as served now"}
    assert fetcher.get(f"{code}/us/usc/t20/s1681").body == {"text": "as served now"}
    assert fetcher.get(f"{statutes}/us/pl/92/318/s901").body == {"text": "as cached"}
    assert asked == [f"{code}/us/usc/t20/s1681"]
    # The next process reads what this one fetched.
    assert Fetcher(tmp_path, offline=True).get(f"{code}/us/usc/t20/s1681").body == {"text": "as served now"}


def test_a_body_that_is_not_json_is_fetched_and_cached_as_text(tmp_path, monkeypatch):
    url = "https://statutes.example/api/v1/us/pl/98/549/s2?format=xml"
    fetcher = Fetcher(tmp_path, delay=0)
    asked = []

    def once(asked_url):
        asked.append(asked_url)
        return 200, b"<section><num>Sec. 2.</num></section>", None

    monkeypatch.setattr(fetcher, "_once", once)
    assert fetcher.text(url).body == "<section><num>Sec. 2.</num></section>"
    assert fetcher.text(url).cached and asked == [url]
    assert Fetcher(tmp_path, offline=True).text(url).body == "<section><num>Sec. 2.</num></section>"


class _Answer:
    """What `urlopen` returns, as far as the fetcher reads it."""

    def __init__(self, status, body):
        self.status, self._body = status, json.dumps(body).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_a_host_that_knows_the_caller_is_sent_its_token_at_its_own_pace(tmp_path, monkeypatch):
    from provenance.http import known_callers

    setting = '{"statutes.example": {"token": "stat_abc", "delay": 0.25}, "slow.example": {"delay": 3}}'
    callers = known_callers(setting)
    assert callers == {"statutes.example": ("stat_abc", 0.25), "slow.example": (None, 3.0)}
    assert known_callers("") == {}
    monkeypatch.setenv("LAYERS_API_TOKENS", setting)
    assert Fetcher(tmp_path).callers == callers

    sent, waits = [], []

    def urlopen(request, timeout):
        sent.append((request.full_url, request.get_header("Authorization")))
        return _Answer(200, {})

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr("provenance.http.time.sleep", waits.append)
    fetcher = Fetcher(tmp_path, delay=1.0, callers=callers)
    for url in ("https://statutes.example/a", "https://statutes.example/b", "https://code.example/a", "https://code.example/b"):
        fetcher.get(url)
    assert sent == [
        ("https://statutes.example/a", "Bearer stat_abc"),
        ("https://statutes.example/b", "Bearer stat_abc"),
        ("https://code.example/a", None),
        ("https://code.example/b", None),
    ]
    # One wait before the second request to each host: the caller's pace, then the fetcher's.
    assert len(waits) == 2 and 0.2 < waits[0] <= 0.25 and 0.9 < waits[1] <= 1.0

    # A token the site refuses is no answer for the address: the run stops and nothing is cached.
    def refused(request, timeout):
        raise _refusal(request.full_url, 401)

    monkeypatch.setattr(urllib.request, "urlopen", refused)
    with pytest.raises(FetchError, match="answered 401 to the caller's token"):
        fetcher.get("https://statutes.example/c")
    with pytest.raises(NotCached):
        Fetcher(tmp_path, offline=True).get("https://statutes.example/c")
    # A host that was sent no token keeps its 401 as the address's answer.
    assert fetcher.get("https://code.example/c").status == 401


def test_requests_to_a_host_start_its_pause_apart_whichever_thread_sends_them(tmp_path, monkeypatch):
    starts, lock = [], threading.Lock()
    active = most = 0

    def urlopen(request, timeout):
        nonlocal active, most
        with lock:
            starts.append(time.monotonic())
            active += 1
            most = max(most, active)
        time.sleep(0.1)
        with lock:
            active -= 1
        return _Answer(200, {})

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    fetcher = Fetcher(tmp_path, delay=1.0, callers={"statutes.example": (None, 0.04)})
    with ThreadPoolExecutor(max_workers=4) as pool:
        answers = list(pool.map(fetcher.get, [f"https://statutes.example/{n}" for n in range(8)]))
    assert [answer.status for answer in answers] == [200] * 8 and fetcher.requests == 8
    starts.sort()
    assert all(later - earlier >= 0.035 for earlier, later in zip(starts, starts[1:]))
    # Each request takes longer than the pause, so several are out at once.
    assert 2 <= most <= 4


def test_an_address_two_threads_ask_for_at_once_is_fetched_once(tmp_path, monkeypatch):
    url = "https://statutes.example/api/v1/us/pl/105/277"
    sent = []

    def urlopen(request, timeout):
        sent.append(request.full_url)
        time.sleep(0.05)
        return _Answer(200, {"text": "served"})

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    fetcher = Fetcher(tmp_path, delay=0)
    with ThreadPoolExecutor(max_workers=4) as pool:
        answers = list(pool.map(fetcher.get, [url] * 4))
    assert sent == [url]
    assert sorted(answer.cached for answer in answers) == [False, True, True, True]
    assert [answer.body for answer in answers] == [{"text": "served"}] * 4
    # The answer is written beside its place and moved there: the cache holds it and nothing else.
    assert [path for path in tmp_path.rglob("*") if path.is_file()] == [fetcher.path_for(url)]


def test_a_set_s_sections_are_collected_several_at_once_in_the_order_listed(tmp_path, monkeypatch):
    import provenance.__main__ as cli

    lock = threading.Lock()
    active = most = 0

    def collect(citation, fetcher):
        nonlocal active, most
        with lock:
            active += 1
            most = max(most, active)
        time.sleep(0.03 if citation.endswith("1") else 0.01)  # the first of each ten is the slowest
        with lock:
            active -= 1
        return citation

    monkeypatch.setattr(cli, "collect", collect)
    citations = [f"1 U.S.C. {n}" for n in range(1, 25)]
    args = argparse.Namespace(citation=list(citations), set=None, at_once=4)
    assert cli.packets_for(args, Fetcher(tmp_path, delay=0)) == citations
    assert 2 <= most <= 4
    # One at a time unless asked, and when nothing is read from the sites.
    for quiet in (
        (argparse.Namespace(citation=list(citations), set=None, at_once=1), Fetcher(tmp_path, delay=0)),
        (argparse.Namespace(citation=list(citations), set=None), Fetcher(tmp_path, delay=0)),
        (argparse.Namespace(citation=list(citations), set=None, at_once=4), Fetcher(tmp_path, offline=True)),
    ):
        most = 0
        assert cli.packets_for(*quiet) == citations and most == 1

    # A section that cannot be read stops the run with its error.
    def failing(citation, fetcher):
        if citation == "1 U.S.C. 3":
            raise FetchError("https://code.example/x: no answer, 4 tries")
        return citation

    monkeypatch.setattr(cli, "collect", failing)
    with pytest.raises(FetchError, match="no answer"):
        cli.packets_for(args, Fetcher(tmp_path, delay=0))


def _refusal(url, status, headers=None):
    message = email.message.Message()
    for name, value in (headers or {}).items():
        message[name] = value
    return urllib.error.HTTPError(url, status, "refused", message, io.BytesIO(b"{}"))


def _served(monkeypatch, answers):
    """Make `urlopen` give `answers` in turn (an exception is raised), and
    record the waits between tries."""
    asked, waits = [], []

    def urlopen(request, timeout):
        asked.append(request.full_url)
        answer = answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr("provenance.http.time.sleep", waits.append)
    return asked, waits


def test_a_dropped_connection_is_tried_again_and_the_answer_cached(tmp_path, monkeypatch):
    url = "https://code.example/api/v1/us/usc/t8/s1101"
    asked, waits = _served(
        monkeypatch,
        [
            http.client.RemoteDisconnected("Remote end closed connection without response"),
            TimeoutError("timed out"),
            _Answer(200, {"text": "served"}),
        ],
    )
    fetcher = Fetcher(tmp_path, delay=0, backoff=(2.0, 10.0, 30.0))

    assert fetcher.get(url).body == {"text": "served"}
    assert asked == [url, url, url]
    assert waits == [2.0, 10.0]
    assert Fetcher(tmp_path, offline=True).get(url).status == 200


def test_a_429_waits_as_long_as_the_site_says_and_no_longer_than_the_cap(tmp_path, monkeypatch):
    url = "https://statutes.example/api/v1/us/pl/89/236/s1"
    asked, waits = _served(
        monkeypatch,
        [
            _refusal(url, 429, {"Retry-After": "7"}),
            _refusal(url, 503, {"Retry-After": "900"}),
            _refusal(url, 502),
            _Answer(200, {"text": "served"}),
        ],
    )

    assert Fetcher(tmp_path, delay=0).get(url).status == 200
    assert len(asked) == 4
    assert waits == [7.0, 120.0, 30.0]


def test_an_address_that_never_answers_raises_and_is_not_cached(tmp_path, monkeypatch):
    url = "https://statutes.example/api/v1/us/pl/89/236/s2"
    asked, _ = _served(monkeypatch, [_refusal(url, 503) for _ in range(4)])
    fetcher = Fetcher(tmp_path, delay=0)

    with pytest.raises(FetchError, match="answered 503, 4 tries"):
        fetcher.get(url)
    assert len(asked) == 4
    assert not fetcher.path_for(url).exists()


def test_an_address_the_site_fails_on_is_kept_as_a_500(tmp_path, monkeypatch):
    """A 500 at every try, on a site that answers 200 for the last address
    the run read from it, is that address's answer."""
    held, broken = "https://statutes.example/api/v1/us/pl/106/113", "https://statutes.example/api/v1/us/pl/106/113/s1007"
    asked, _ = _served(
        monkeypatch,
        [_Answer(200, {"law": {}}), *[_refusal(broken, 500) for _ in range(4)], _Answer(200, {"law": {}})],
    )
    fetcher = Fetcher(tmp_path, delay=0)
    assert fetcher.get(held).status == 200

    answer = fetcher.get(broken)
    assert (answer.status, answer.body) == (500, None)
    assert asked == [held, broken, broken, broken, broken, held]
    assert list(fetcher.failed) == [broken]
    # It is read from the cache after that, and an offline run lists it too.
    offline = Fetcher(tmp_path, offline=True)
    assert offline.get(broken).status == 500 and list(offline.failed) == [broken]

    # The address the site is asked for again can be one the run read from the cache.
    other = "https://statutes.example/api/v1/us/pl/106/113/s1008"
    asked, _ = _served(monkeypatch, [*[_refusal(other, 500) for _ in range(4)], _Answer(200, {"law": {}})])
    fetcher = Fetcher(tmp_path, delay=0)
    assert fetcher.get(held).cached and fetcher.get(other).status == 500
    assert asked == [other, other, other, other, held]


def test_a_500_is_not_kept_when_the_site_is_not_answering(tmp_path, monkeypatch):
    held, broken = "https://statutes.example/api/v1/us/pl/106/113", "https://statutes.example/api/v1/us/pl/106/113/s1007"

    # The run has read no address of the site.
    _served(monkeypatch, [_refusal(broken, 500) for _ in range(4)])
    fetcher = Fetcher(tmp_path, delay=0)
    with pytest.raises(FetchError, match="answered 500, 4 tries"):
        fetcher.get(broken)
    assert not fetcher.path_for(broken).exists()

    # The site fails on the address it answered before.
    _served(monkeypatch, [_Answer(200, {"law": {}}), *[_refusal(broken, 500) for _ in range(4)], _refusal(held, 500)])
    fetcher = Fetcher(tmp_path, delay=0)
    fetcher.get(held)
    with pytest.raises(FetchError):
        fetcher.get(broken)

    # One of the tries was not a 500.
    _served(monkeypatch, [_refusal(broken, 500), _refusal(broken, 503), _refusal(broken, 500), _refusal(broken, 500)])
    with pytest.raises(FetchError):
        fetcher.get(broken)
    assert not fetcher.path_for(broken).exists() and not fetcher.failed


def test_a_404_is_an_answer_and_is_not_tried_again(tmp_path, monkeypatch):
    url = "https://statutes.example/api/v1/us/pl/1/1/s1"
    asked, waits = _served(monkeypatch, [_refusal(url, 404)])
    fetcher = Fetcher(tmp_path, delay=0)

    assert fetcher.get(url).status == 404
    assert (asked, waits) == ([url], [])
    assert fetcher.get(url).cached


def test_a_section_of_an_appendix_title_is_cited_by_its_law():
    assert citation_of("/us/usc/t20/s1681", "20", "§ 1681.") == "20 U.S.C. 1681"
    assert citation_of("/us/usc/t42/s2000d–1", "42", "§ 2000d–1.") == "42 U.S.C. 2000d–1"
    # Title 18 Appendix holds two laws, and each has a section 1.
    assert citation_of("/us/usc/t18a/pl/96/456/s1", "18a", "§ 1.") == "Pub. L. 96–456, § 1 (18 U.S.C. App.)"
    assert citation_of("/us/usc/t18a/pl/91/538/s1", "18a", "§ 1.") == "Pub. L. 91–538, § 1 (18 U.S.C. App.)"
    assert (
        citation_of("/us/usc/t50a/act/1917-05-18/ch15/s212", "50a", "§ 212.")
        == "Act of May 18, 1917, ch. 15, § 212 (50 U.S.C. App.)"
    )


def test_the_revised_statutes_are_a_source_where_the_credit_cites_them(tmp_path):
    fetcher = Fetcher(tmp_path, offline=True)
    # The credit prints the citation as words, with no reference to follow.
    alone = _sources(Apparatus(credit="(R.S. § 4807.)", credit_refs=(), notes=()), fetcher, [])
    assert [s.id for s in alone] == ["rs", EDITORS]
    revised = alone[0]
    assert (revised.kind, revised.label, revised.title, revised.enacted) == (
        "law", "R.S. § 4807", "Revised Statutes", "1874-06-22",
    )  # fmt: skip
    assert revised.href is None and revised.in_credit and revised.cited == ("R.S. § 4807",)
    assert [(t.kind, t.label) for t in revised.texts] == [("none", "R.S. § 4807")]

    several = _sources(Apparatus(credit="(R.S. §§ 2289, 2290 and 2291.)", credit_refs=(), notes=()), fetcher, [])
    assert several[0].cited == ("R.S. §§ 2289, 2290 and 2291",)
    assert [s.id for s in _sources(Apparatus(credit="(June 7, 1934, ch. 426.)", credit_refs=(), notes=()), fetcher, [])] == [EDITORS]  # fmt: skip


def test_a_public_law_the_credit_prints_as_words_is_a_source():
    # 5 U.S.C. 3108: the credit has a space after the dash, and its one reference is the page.
    page = Reference("/us/stat/80/416", "80 Stat. 416")
    credit = "(Pub. L. 89– 554, Sept. 6, 1966, 80 Stat. 416.)"
    law = Reference("/us/pl/89/554", "Pub. L. 89– 554")
    assert _with_laws_in_words(credit, (page,)) == (law, page)
    read = _read_credit(credit, (law, page))
    assert read.first == "/us/pl/89/554" and read.pages == {"/us/pl/89/554": (("80", "416"),)}
    source = _sources(Apparatus(credit=credit, credit_refs=(page,), notes=()), _Statutes({}), [])[0]
    assert (source.id, source.label, source.enacted) == ("pl-89-554", "Pub. L. 89–554", "1966-09-06")
    assert source.in_credit and source.cited == ("Pub. L. 89– 554",)

    # 8 U.S.C. 1104: a hyphen, and the law's section follows as words.
    credit = (
        "(June 27, 1952, ch. 477, title I, § 104, 66 Stat. 174; Pub. L. 87-510, § 4(a)(2), June 28, 1962, "
        "76 Stat. 123; Pub. L. 88–426, title III, § 305(43), Aug. 14, 1964, 78 Stat. 428.)"
    )
    refs = (
        Reference("/us/act/1952-06-27/ch477/tI/s104", "June 27, 1952, ch. 477, title I, § 104"),
        Reference("/us/stat/66/174", "66 Stat. 174"),
        Reference("/us/stat/76/123", "76 Stat. 123"),
        Reference("/us/pl/88/426/tIII/s305/43", "Pub. L. 88–426, title III, § 305(43)"),
        Reference("/us/stat/78/428", "78 Stat. 428"),
    )
    found = _with_laws_in_words(credit, refs)
    assert [ref.href for ref in found] == [
        "/us/act/1952-06-27/ch477/tI/s104",
        "/us/stat/66/174",
        "/us/pl/87/510",
        "/us/stat/76/123",
        "/us/pl/88/426/tIII/s305/43",
        "/us/stat/78/428",
    ]
    read = _read_credit(credit, found)
    assert [astuple(ref) for ref in read.listed["/us/pl/87/510"]] == [("/us/pl/87/510/s4/a/2", "Pub. L. 87–510, § 4(a)(2)")]
    assert read.pages["/us/pl/87/510"] == (("76", "123"),)
    # A law a reference names adds none.
    assert _with_laws_in_words("(Pub. L. 104–208, div. C, title III.)", (CREDIT,)) == (CREDIT,)


def test_a_joint_resolution_the_credit_cites_by_number_is_a_source(tmp_path):
    fetcher = Fetcher(tmp_path, offline=True)
    # The credit prints the resolution as a date and a number, and its one reference is the page.
    page = Reference("/us/stat/35/578", "35 Stat. 578")
    alone = _sources(Apparatus(credit="(May 28, 1908, No. 30, 35 Stat. 578.)", credit_refs=(page,), notes=()), fetcher, [])
    assert [s.id for s in alone] == ["res-1908-05-28-no30", EDITORS]
    resolution = alone[0]
    assert (resolution.kind, resolution.label, resolution.enacted, resolution.stat) == (
        "law", "Joint Res. of May 28, 1908, No. 30", "1908-05-28", "35 Stat. 578",
    )  # fmt: skip
    assert resolution.href is None and resolution.in_credit and resolution.title is None
    assert resolution.cited == ("May 28, 1908, No. 30",)
    assert [(t.kind, t.label) for t in resolution.texts] == [("none", "May 28, 1908, No. 30")]

    def first(credit):
        return _sources(Apparatus(credit=credit, credit_refs=(), notes=()), fetcher, [])[0]

    public = first("(Nov. 12, 1903, P. Res. No. 1, 33 Stat. 1.)")
    assert (public.id, public.label) == ("res-1903-11-12-no1", "Joint Res. of Nov. 12, 1903, No. 1")
    numbered = first("(Joint Res. No. 9, Jan. 27, 1894, 28 Stat. 577.)")
    assert (numbered.id, numbered.cited, numbered.stat) == (
        "res-1894-01-27-no9", ("Joint Res. No. 9, Jan. 27, 1894",), "28 Stat. 577",
    )  # fmt: skip
    # Two sections of one resolution are one source.
    twice = first("(June 11, 1906, No. 27, § 1, 34 Stat. 831; June 11, 1906, No. 27, § 2, 34 Stat. 832.)")
    assert twice.cited == ("June 11, 1906, No. 27, § 1", "June 11, 1906, No. 27, § 2")
    # A date before a chapter or a public law is an Act's, not a resolution's.
    assert [s.id for s in _sources(Apparatus(credit="(June 7, 1934, ch. 426, 48 Stat. 926.)", credit_refs=(), notes=()), fetcher, [])] == [EDITORS]  # fmt: skip


def test_a_resolution_stands_in_the_list_where_the_credit_names_it():
    act = {"identifier": "/us/act/1907-03-04/ch2907", "enacted": "1907-03-04"}
    earlier = {"identifier": "/us/act/1864-06-30/ch184", "enacted": "1864-06-30"}
    site = _Statutes(
        {
            "/us/act/1907-03-04/ch2907": {"served_identifier": "/us/act/1907-03-04/ch2907", "level": "law", "law": act},
            "/us/act/1864-06-30/ch184": {"served_identifier": "/us/act/1864-06-30/ch184", "level": "law", "law": earlier},
            "/us/pl/94/235/s5": _section("/us/pl/94/235/s5", "Sec. 5. Section 3 is amended."),
        }
    )
    later = Reference("/us/act/1907-03-04/ch2907", "Mar. 4, 1907, ch. 2907")
    amended = _note("amendments", "1976—Pub. L. 94–235 struck out a proviso.", ("/us/pl/94/235/s5", "Pub. L. 94–235, § 5"))
    leading = Apparatus(
        credit="(June 11, 1906, No. 27, § 1, 34 Stat. 831; Mar. 4, 1907, ch. 2907, 34 Stat. 1269.)",
        credit_refs=(later,),
        notes=(amended,),
    )
    assert [s.id for s in _sources(leading, site, [])] == [
        "res-1906-06-11-no27", "act-1907-03-04-ch2907", "pl-94-235", EDITORS,
    ]  # fmt: skip
    # After the last Act the credit names, and before a law that a note alone names.
    before = Reference("/us/act/1864-06-30/ch184", "June 30, 1864, ch. 184, §§ 1, 2")
    closing = Apparatus(
        credit="(June 30, 1864, ch. 184, §§ 1, 2, 13 Stat. 325; June 11, 1906, No. 27, § 1, 34 Stat. 831.)",
        credit_refs=(before,),
        notes=(amended,),
    )
    assert [s.id for s in _sources(closing, site, [])] == [
        "act-1864-06-30-ch184", "res-1906-06-11-no27", "pl-94-235", EDITORS,
    ]  # fmt: skip


class _Statutes:
    """The Statutes at Large site, answering from a table of identifiers."""

    def __init__(self, held, xml=None):
        self.held = held
        self.xml = xml or {}
        self.asked = []

    def get(self, url):
        identifier = next((i for i in self.held if url in (i, quote(STATUTES_API, i))), None)
        self.asked.append(identifier or url)
        if identifier is None:
            return Response(url, 404, {"detail": "not found"}, cached=True)
        return Response(url, 200, self.held[identifier], cached=True)

    def text(self, url):
        identifier = next((i for i in self.xml if quote(STATUTES_API, i) + "?format=xml" == url), None)
        self.asked.append(f"{identifier}?format=xml" if identifier else url)
        if identifier is None:
            return Response(url, 404, None, cached=True)
        return Response(url, 200, self.xml[identifier], cached=True)


LAW = {"identifier": "/us/pl/104/208", "enacted": "1996-09-30", "source": {"package": "STATUTE-110"}}


def _part(identifier, level, *children):
    """A division, title or subtitle as the site answers for it."""
    listed = [{"identifier": child, "is_section": child.rsplit("/", 1)[-1][:2] in ("s3",)} for child in children]
    return {"served_identifier": identifier, "resolution": "exact", "level": level, "law": LAW, "children": listed}


def _section(identifier, text, *, resolution="exact", occurrences=1, provision=None):
    body = {"served_identifier": identifier, "resolution": resolution, "level": "section", "law": LAW}
    return body | {"text": text, "occurrences": occurrences, "provision": provision}


def _note(topic, text, *refs):
    paragraph = ApparatusParagraph(text=text, refs=tuple(Reference(href, said) for href, said in refs))
    return ApparatusNote(index=0, topic=topic, role=None, heading=None, paragraphs=(paragraph,))


#: Pub. L. 104–208 as far as these tests go: division A and division C each
#: have a title III with a section 306, and the site finds division A's first.
OMNIBUS = {
    "/us/pl/104/208/dC/tIII": _part("/us/pl/104/208/dC/tIII", "title", "/us/pl/104/208/dC/tIII/stA"),
    "/us/pl/104/208/dC": _part("/us/pl/104/208/dC", "division", "/us/pl/104/208/dC/tIII"),
    "/us/pl/104/208/dC/tIII/stA": _part(
        "/us/pl/104/208/dC/tIII/stA", "subtitle", "/us/pl/104/208/dC/tIII/stA/s305", "/us/pl/104/208/dC/tIII/stA/s306"
    ),
    "/us/pl/104/208/s306/a/1": _section(
        "/us/pl/104/208/dA/tIII/s306", "Sec. 306. None of the funds available to the Judiciary", resolution="section_number"
    ),
    "/us/pl/104/208/dC/tIII/stA/s306/a/1": _section(
        "/us/pl/104/208/dC/tIII/stA/s306",
        "SEC. 306. APPEALS FROM ORDERS OF REMOVAL.",
        provision={
            "identifier": "/us/pl/104/208/dC/tIII/stA/s306/a/1",
            "found": True,
            "xml": "<paragraph>(1) by redesignating subsection (j) as subsection (i)</paragraph>",
        },
    ),
}
CREDIT = Reference("/us/pl/104/208/dC/tIII", "Pub. L. 104–208, div. C, title III")
BY_NUMBER = Reference("/us/pl/104/208/s306/a/1", "Pub. L. 104–208, § 306(a)(1)")


def test_a_section_cited_by_number_alone_is_read_in_the_division_the_credit_names():
    site = _Statutes(OMNIBUS)
    amended = _note("amendments", "Subsec. (i). Pub. L. 104–208, § 306(a)(1), redesignated subsec. (j).", astuple(BY_NUMBER))
    apparatus = Apparatus(credit="(Pub. L. 104–208, div. C, title III.)", credit_refs=(CREDIT,), notes=(amended,))
    law = _sources(apparatus, site, [])[0]
    assert [(t.href, t.served, t.kind) for t in law.texts] == [
        ("/us/pl/104/208/s306/a/1", "/us/pl/104/208/dC/tIII/stA/s306/a/1", "ocr")
    ]
    assert law.texts[0].text == "(1) by redesignating subsection (j) as subsection (i)"
    # The section is in the title the credit names, and the rest of the division is not read.
    assert site.asked == [
        "/us/pl/104/208/s306/a/1",
        "/us/pl/104/208/dC/tIII",
        "/us/pl/104/208/dC/tIII/stA",
        "/us/pl/104/208/dC/tIII/stA/s306/a/1",
    ]


def test_the_division_is_also_read_from_a_reference_that_names_a_section():
    # The credit's reference names a section, and the note gives another by number alone.
    held = OMNIBUS | {
        "/us/pl/104/208/dC/tIII/s305/a/3": _section("/us/pl/104/208/dC/tIII/stA/s305", "SEC. 305. DETENTION AND REMOVAL."),
    }
    credit = Reference("/us/pl/104/208/dC/tIII/s305/a/3", "Pub. L. 104–208, div. C, title III, § 305(a)(3)")
    amended = _note("amendments", "Pub. L. 104–208, § 306(a)(1), redesignated subsec. (j).", astuple(BY_NUMBER))
    apparatus = Apparatus(credit="(Pub. L. 104–208, div. C, title III, § 305(a)(3).)", credit_refs=(credit,), notes=(amended,))
    texts = _sources(apparatus, _Statutes(held), [])[0].texts
    assert [t.served for t in texts] == ["/us/pl/104/208/dC/tIII/stA/s305", "/us/pl/104/208/dC/tIII/stA/s306/a/1"]


def test_the_credit_says_which_division_and_title_each_section_is_in():
    credit = (
        "(June 27, 1952, ch. 477, title II, ch. 4, § 241, as added and amended Pub. L. 104–208, div. C, title III, "
        "§§ 305(a)(3), 306(a)(1), 328(a)(1), Sept. 30, 1996, 110 Stat. 3009–598, 3009–607; Pub. L. 106–386, div. A, "
        "§ 107(f), div. B, title V, §§ 1506(a)(1), 1513(f), Oct. 28, 2000, 114 Stat. 1479, 1527; Pub. L. 109–162, "
        "title XI, § 1196(a), (b), Jan. 5, 2006, 119 Stat. 3130; Pub. L. 99–500, § 101(b) [title II, § 206(a), "
        "formerly § 206], Oct. 18, 1986, 100 Stat. 1783–39.)"
    )
    refs = (
        Reference("/us/act/1952-06-27/ch477", "June 27, 1952, ch. 477"),
        Reference("/us/pl/104/208/dC/tIII", "Pub. L. 104–208, div. C, title III"),
        Reference("/us/stat/110/3009-598", "110 Stat. 3009–598"),
        Reference("/us/pl/106/386/dA/s107/f", "Pub. L. 106–386, div. A, § 107(f)"),
        Reference("/us/stat/114/1479", "114 Stat. 1479"),
        Reference("/us/pl/109/162/tXI/s1196/a", "Pub. L. 109–162, title XI, § 1196(a)"),
        Reference("/us/stat/119/3130", "119 Stat. 3130"),
        Reference("/us/pl/99/500/s101/b/tII/s206/a", "Pub. L. 99–500, § 101(b) [title II, § 206(a), formerly § 206]"),
    )
    assert _placed(credit, refs) == {
        "/us/act/1952-06-27/ch477": {"241": "/us/act/1952-06-27/ch477/tII"},
        "/us/pl/104/208": dict.fromkeys(("305", "306", "328"), "/us/pl/104/208/dC/tIII"),
        # The second division is in the credit's words and in no reference.
        "/us/pl/106/386": {
            "107": "/us/pl/106/386/dA",
            "1506": "/us/pl/106/386/dB/tV",
            "1513": "/us/pl/106/386/dB/tV",
        },
        # A year is not a section, and neither is what stands in brackets.
        "/us/pl/109/162": {"1196": "/us/pl/109/162/tXI"},
        "/us/pl/99/500": {"101": "/us/pl/99/500"},
    }


def test_a_section_is_read_in_the_division_the_credit_lists_it_under():
    # The credit's reference names division A, and its words put section 306 in division C.
    credit = Reference("/us/pl/104/208/dA/s101/a", "Pub. L. 104–208, div. A, § 101(a)")
    held = OMNIBUS | {"/us/pl/104/208/dA/s101/a": _section("/us/pl/104/208/dA/tI/s101", "Sec. 101. (a) For programs")}
    amended = _note("amendments", "Pub. L. 104–208, § 306(a)(1), redesignated subsec. (j).", astuple(BY_NUMBER))
    apparatus = Apparatus(
        credit="(Pub. L. 104–208, div. A, § 101(a), div. C, title III, § 306(a)(1), Sept. 30, 1996, 110 Stat. 3009.)",
        credit_refs=(credit,),
        notes=(amended,),
    )
    texts = _sources(apparatus, _Statutes(held), [])[0].texts
    assert [t.served for t in texts] == ["/us/pl/104/208/dA/tI/s101", "/us/pl/104/208/dC/tIII/stA/s306/a/1"]


def test_a_section_in_another_title_of_the_division_is_found_there():
    # The credit names title III, and the note cites a section of title VI by number alone.
    held = OMNIBUS | {
        "/us/pl/104/208/dC": _part("/us/pl/104/208/dC", "division", "/us/pl/104/208/dC/tIII", "/us/pl/104/208/dC/tVI"),
        "/us/pl/104/208/dC/tVI": _part("/us/pl/104/208/dC/tVI", "title", "/us/pl/104/208/dC/tVI/s306"),
        "/us/pl/104/208/dC/tIII/stA": _part("/us/pl/104/208/dC/tIII/stA", "subtitle", "/us/pl/104/208/dC/tIII/stA/s305"),
        "/us/pl/104/208/dC/tVI/s306/a/1": _section("/us/pl/104/208/dC/tVI/s306", "SEC. 306. In title VI."),
    }
    amended = _note("amendments", "Pub. L. 104–208, § 306(a)(1), redesignated subsec. (j).", astuple(BY_NUMBER))
    apparatus = Apparatus(credit="(Pub. L. 104–208, div. C, title III.)", credit_refs=(CREDIT,), notes=(amended,))
    text = _sources(apparatus, _Statutes(held), [])[0].texts[0]
    assert (text.served, text.text) == ("/us/pl/104/208/dC/tVI/s306", "SEC. 306. In title VI.")


def test_a_section_found_outside_the_division_the_code_names_is_not_its_text():
    # Division C as the site holds it has no section 306.
    held = OMNIBUS | {
        "/us/pl/104/208/dC/tIII/stA": _part("/us/pl/104/208/dC/tIII/stA", "subtitle", "/us/pl/104/208/dC/tIII/stA/s305")
    }
    amended = _note("amendments", "Pub. L. 104–208, § 306(a)(1), redesignated subsec. (j).", astuple(BY_NUMBER))
    apparatus = Apparatus(credit="(Pub. L. 104–208, div. C, title III.)", credit_refs=(CREDIT,), notes=(amended,))
    warnings = []
    text = _sources(apparatus, _Statutes(held), warnings)[0].texts[0]
    assert (text.kind, text.text) == ("none", "")
    assert text.why == (
        "section 306 as the site finds it is /us/pl/104/208/dA/tIII/s306, "
        "and the division the Code names has no section 306"
    )
    assert warnings == [f"/us/pl/104/208: no statute text ({text.why})"]


def test_a_section_cited_by_number_alone_is_taken_where_the_code_names_no_division():
    apparatus = Apparatus(
        credit="(Pub. L. 104–208.)",
        credit_refs=(Reference("/us/pl/104/208", "Pub. L. 104–208"),),
        notes=(_note("amendments", "Pub. L. 104–208, § 306(a)(1), redesignated subsec. (j).", astuple(BY_NUMBER)),),
    )
    text = _sources(apparatus, _Statutes(OMNIBUS), [])[0].texts[0]
    assert (text.served, text.kind) == ("/us/pl/104/208/dA/tIII/s306", "ocr")


def test_an_identifier_that_several_sections_share_gives_no_text():
    held = OMNIBUS | {
        "/us/pl/104/208/s306/a/1": _section(
            "/us/pl/104/208/dA/tIII/s306", "Sec. 306. None of the funds", resolution="section_number", occurrences=3
        )
    }
    apparatus = Apparatus(
        credit="(Pub. L. 104–208.)",
        credit_refs=(Reference("/us/pl/104/208", "Pub. L. 104–208"),),
        notes=(_note("amendments", "Pub. L. 104–208, § 306(a)(1), redesignated subsec. (j).", astuple(BY_NUMBER)),),
    )
    text = _sources(apparatus, _Statutes(held), [])[0].texts[0]
    assert (text.kind, text.why) == (
        "none",
        "the Statutes at Large site holds 3 sections under /us/pl/104/208/dA/tIII/s306",
    )


def test_a_law_a_codification_note_says_the_text_was_based_on_is_a_source():
    based_on = (
        "The text of subsec. (j) of section 1252 of this title, which was redesignated as subsec. (i) of this "
        "section by Pub. L. 104–208, § 306(a)(1), was based on section 242(j) of act June 27, 1952, ch. 477, "
        "as added Sept. 13, 1994, Pub. L. 103–322, title II, § 20301(a), 108 Stat. 1823."
    )
    added = ("/us/pl/103/322/tII/s20301/a", "Pub. L. 103–322, title II, § 20301(a)")
    held = OMNIBUS | {
        "/us/pl/103/322/tII/s20301/a": _section("/us/pl/103/322/tII/stC/s20301", "(a) Incarceration.— Section 242")
    }
    codification = _note("codification", based_on, astuple(BY_NUMBER), added)
    apparatus = Apparatus(credit="(Pub. L. 104–208, div. C, title III.)", credit_refs=(CREDIT,), notes=(codification,))
    sources = _sources(apparatus, _Statutes(held), [])
    assert [(s.id, s.in_credit) for s in sources[:-1]] == [("pl-104-208", True), ("pl-103-322", False)]
    assert sources[1].texts[0].text == "(a) Incarceration.— Section 242"

    # A Codification note that says something else names no source.
    other = _note("codification", "Section was enacted as part of Pub. L. 103–322, and not as part of the Act.", added)
    apparatus = Apparatus(credit="(Pub. L. 104–208, div. C, title III.)", credit_refs=(CREDIT,), notes=(other,))
    assert [s.id for s in _sources(apparatus, _Statutes(held), [])] == ["pl-104-208", EDITORS]


# ------------------------------------------------- the section's own text


USLM = 'xmlns="http://schemas.gpo.gov/xml/uslm"'


def _quoted(number, words):
    return f'<section>\n<heading>“removal</heading>\n<num value="{number}">“Sec. {number}. </num><content>{words}</content></section>\n'


def _inserting(*sections, lead="(3) by inserting after section 238 the following new sections:"):
    """A provision that sets out sections in quoted text, as the site serves its XML."""
    quoted = "<page>110 STAT. 3009–589</page>".join(sections)
    return (
        f'<paragraph {USLM}><num value="3">(3) </num><content>{lead[4:]}'
        f"<quotedContent>{quoted}</quotedContent></content></paragraph>"
    )


def test_the_credit_lists_sections_as_words_and_says_what_a_section_was_and_which_law_added_it():
    credit = (
        "(June 27, 1952, ch. 477, title II, ch. 4, § 240, as added Pub. L. 104–208, div. C, title III, "
        "§§ 308(g)(8)(D), 384, Sept. 30, 1996, 110 Stat. 3009–624; Pub. L. 109–162, title XI, § 1196(a), (b), "
        "(e)–(g), Jan. 5, 2006, 119 Stat. 3130; Pub. L. 95–87, title IV, § 413, formerly § 412, Aug. 3, 1977, "
        "91 Stat. 466, renumbered § 413, Pub. L. 101–508, title VI, § 6010(1), Nov. 5, 1990, 104 Stat. 1388–296.)"
    )
    refs = (
        Reference("/us/act/1952-06-27/ch477", "June 27, 1952, ch. 477"),
        Reference("/us/pl/104/208/dC/tIII", "Pub. L. 104–208, div. C, title III"),
        Reference("/us/stat/110/3009-624", "110 Stat. 3009–624"),
        Reference("/us/pl/109/162/tXI/s1196/a", "Pub. L. 109–162, title XI, § 1196(a)"),
        Reference("/us/stat/119/3130", "119 Stat. 3130"),
        Reference("/us/pl/95/87/tIV/s413", "Pub. L. 95–87, title IV, § 413"),
        Reference("/us/stat/91/466", "91 Stat. 466"),
        Reference("/us/pl/101/508/tVI/s6010/1", "Pub. L. 101–508, title VI, § 6010(1)"),
    )
    read = _read_credit(credit, refs)
    assert (read.first, read.added_by) == ("/us/act/1952-06-27/ch477", "/us/pl/104/208")
    assert {law: [astuple(ref) for ref in listed] for law, listed in read.listed.items()} == {
        "/us/act/1952-06-27/ch477": [("/us/act/1952-06-27/ch477/tII/s240", "Act of June 27, 1952, ch. 477, title II, § 240")],
        "/us/pl/104/208": [
            ("/us/pl/104/208/dC/tIII/s308/g/8/D", "Pub. L. 104–208, div. C, title III, § 308(g)(8)(D)"),
            ("/us/pl/104/208/dC/tIII/s384", "Pub. L. 104–208, div. C, title III, § 384"),
        ],
        # A subsection after a comma is the last section's, and a range of them is the section.
        "/us/pl/109/162": [
            ("/us/pl/109/162/tXI/s1196/b", "Pub. L. 109–162, title XI, § 1196(b)"),
            ("/us/pl/109/162/tXI/s1196", "Pub. L. 109–162, title XI, § 1196"),
        ],
    }
    # What follows the date is not read: the renumbering names the number the reference has.
    assert {href: astuple(ref) for href, ref in read.former.items()} == {
        "/us/pl/95/87/tIV/s413": ("/us/pl/95/87/tIV/s412", "Pub. L. 95–87, title IV, § 413, formerly § 412")
    }


def test_a_section_the_credit_prints_as_words_is_read():
    # 8 U.S.C. 1367: the reference stops at the title, and section 384 enacted the section.
    held = OMNIBUS | {
        "/us/pl/104/208/dC/tIII/s384": _section("/us/pl/104/208/dC/tIII/stF/s384", "SEC. 384. PENALTIES FOR DISCLOSURE."),
        "/us/pl/104/208/dC/tIII/s308/g/8/D": _section(
            "/us/pl/104/208/dC/tIII/stA/s308",
            "SEC. 308.",
            provision={"identifier": "/us/pl/104/208/dC/tIII/stA/s308/g/8/D", "found": True, "xml": "<p>(D) Section 364</p>"},
        ),
        "/us/pl/104/208/s308/g/8/D": _section("/us/pl/104/208/dA/tIII/s308", "Sec. 308.", resolution="section_number"),
    }
    credit = "(Pub. L. 104–208, div. C, title III, §§ 308(g)(8)(D), 384, 399, Sept. 30, 1996, 110 Stat. 3009–624.)"
    apparatus = Apparatus(credit=credit, credit_refs=(CREDIT,), notes=())
    site = _Statutes(held)
    texts = _sources(apparatus, site, [])[0].texts
    # Section 399 is in the credit and not in the law: it gives no line.
    assert [(t.label, t.served, t.text) for t in texts] == [
        ("Pub. L. 104–208, div. C, title III, § 308(g)(8)(D)", "/us/pl/104/208/dC/tIII/stA/s308/g/8/D", "(D) Section 364"),
        ("Pub. L. 104–208, div. C, title III, § 384", "/us/pl/104/208/dC/tIII/stF/s384", "SEC. 384. PENALTIES FOR DISCLOSURE."),
    ]

    # A section a note's reference names is read once, under the reference.
    by_number = ("/us/pl/104/208/s308/g/8/D", "Pub. L. 104–208, § 308(g)(8)(D)")
    noted = Apparatus(credit=credit, credit_refs=(CREDIT,), notes=(_note("amendments", "Pub. L. 104–208, § 308(g)(8)(D).", by_number),))
    held["/us/pl/104/208/dC/tIII/stA"] = _part("/us/pl/104/208/dC/tIII/stA", "subtitle", "/us/pl/104/208/dC/tIII/stA/s308")
    held["/us/pl/104/208/dC/tIII/stA/s308/g/8/D"] = held["/us/pl/104/208/dC/tIII/s308/g/8/D"]
    assert [t.label for t in _sources(noted, _Statutes(held), [])[0].texts] == [
        "Pub. L. 104–208, § 308(g)(8)(D)",
        "Pub. L. 104–208, div. C, title III, § 384",
    ]

    # Where no listed section can be read, the law's text is what it was: the pages the credit cites.
    page = Reference("/us/stat/110/3010", "110 Stat. 3010")
    none = _Statutes(OMNIBUS | {page.href: {"documents": [{"identifier": "/us/pl/104/208", "text": "As printed."}]}})
    paged = Apparatus(credit=credit.replace("3009–624", "3010"), credit_refs=(CREDIT, page), notes=())
    assert [(t.label, t.text) for t in _sources(paged, none, [])[0].texts] == [
        ("Pub. L. 104–208, div. C, title III (110 Stat. 3010)", "As printed.")
    ]


def test_a_long_provision_that_sets_out_the_section_is_read_as_that_section():
    # 8 U.S.C. 1229a: section 304(a)(3) sets out sections 239, 240 and 240A of the 1952 Act.
    long = "An immigration judge shall conduct proceedings. " * 300
    xml = _inserting(_quoted("239", "Written notice shall be given. " * 100), _quoted("240", long), _quoted("240A", "The Attorney General may cancel removal."))
    provision = {"identifier": "/us/pl/104/208/dC/tIII/stA/s304/a/3", "found": True, "xml": xml}
    held = {
        "/us/act/1952-06-27/ch477/tII/s240": _section("/us/pl/82/414/tII/ch4/s240", "Sec. 240. The Commissioner shall prepare a list."),
        "/us/pl/104/208/dC/tIII/s304/a/3": _section("/us/pl/104/208/dC/tIII/stA/s304", "SEC. 304.", provision=provision),
        "/us/pl/109/13/dB/tI/s101/d": _section("/us/pl/109/13/dB/tI/s101", "(d) Other requests. " * 1000),
    }
    credit = (
        "(June 27, 1952, ch. 477, title II, ch. 4, § 240, as added Pub. L. 104–208, div. C, title III, § 304(a)(3), "
        "Sept. 30, 1996, 110 Stat. 3009–589; amended Pub. L. 109–13, div. B, title I, § 101(d), May 11, 2005, 119 Stat. 304.)"
    )
    refs = (
        Reference("/us/act/1952-06-27/ch477", "June 27, 1952, ch. 477"),
        Reference("/us/pl/104/208/dC/tIII/s304/a/3", "Pub. L. 104–208, div. C, title III, § 304(a)(3)"),
        Reference("/us/pl/109/13/dB/tI/s101/d", "Pub. L. 109–13, div. B, title I, § 101(d)"),
    )
    warnings = []
    act, adding, amending, _ = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), _Statutes(held), warnings)

    # The 1952 Act had another section 240, which is not this one's text.
    assert [(t.kind, t.why) for t in act.texts] == [("none", "the credit says Pub. L. 104–208 added the section")]
    assert warnings == ["/us/act/1952-06-27/ch477: no statute text (the credit says Pub. L. 104–208 added the section)"]

    (text,) = adding.texts
    assert text.label == "Pub. L. 104–208, div. C, title III, § 304(a)(3), the section it sets out as section 240"
    assert text.text.startswith("(3) by inserting after section 238 the following new sections: “removal “Sec. 240. An immigration")
    assert "Written notice" not in text.text and "cancel removal" not in text.text and "110 STAT." not in text.text
    assert STATUTE_CHARS < len(text.text) < SECTION_CHARS and not text.truncated

    # A provision of another law that is as long is cut where it was.
    assert [(len(t.text), t.truncated) for t in amending.texts] == [(STATUTE_CHARS, True)]


def test_a_whole_section_that_sets_out_the_section_is_read_from_its_xml():
    # 47 U.S.C. 531: section 2 of the 1984 Act sets out title VI, and the reference names no provision of it.
    xml = (
        f"<section {USLM}><num>Sec. 2. </num><content>The Communications Act of 1934 is amended by inserting the "
        f"following new title:<quotedContent><title><part>{_quoted('611', 'A franchising authority may establish requirements.')}"
        f"{_quoted('612', 'x' * 20_000)}</part></title></quotedContent></content></section>"
    )
    held = {"/us/pl/98/549/s2": _section("/us/pl/98/549/s2", "Sec. 2. " + "x" * 30_000)}
    credit = "(June 19, 1934, ch. 652, title VI, § 611, as added Pub. L. 98–549, § 2, Oct. 30, 1984, 98 Stat. 2782.)"
    refs = (
        Reference("/us/act/1934-06-19/ch652", "June 19, 1934, ch. 652"),
        Reference("/us/pl/98/549/s2", "Pub. L. 98–549, § 2"),
    )
    site = _Statutes(held, {"/us/pl/98/549/s2": xml})
    (text,) = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), site, [])[1].texts
    assert text.label == "Pub. L. 98–549, § 2, the section it sets out as section 611"
    assert text.text == (
        "Sec. 2. The Communications Act of 1934 is amended by inserting the following new title: "
        "“removal “Sec. 611. A franchising authority may establish requirements."
    )
    assert site.asked[-1] == "/us/pl/98/549/s2?format=xml"

    # Where the provision sets out no section of that number, or two, it is the provision, cut.
    for other in (
        xml.replace('"611"', '"613"').replace("Sec. 611.", "Sec. 613."),
        xml.replace('"612"', '"611"').replace("Sec. 612.", "Sec. 611."),
    ):
        (text,) = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), _Statutes(held, {"/us/pl/98/549/s2": other}), [])[1].texts
        # The law the credit says added the section is carried further than another law is.
        assert (text.label, len(text.text), text.truncated) == ("Pub. L. 98–549, § 2", 30_008, False)


def test_a_heading_printed_above_a_quoted_section_s_number_is_read_with_the_section():
    # 29 U.S.C. 713: Pub. L. 105–220, § 403, sets out sections 1 to 19 of the Rehabilitation Act, each in a
    # wrapper that holds its heading and the section, the heading on the line above “Sec. 14.”
    def above(number, heading, words):
        return (
            f'<level>\n<heading class="centered">“<inline class="smallCaps">{heading}</inline></heading>\n'
            f'<section>\n<num value="{number}">“Sec. {number}. </num><content>{words}</content></section>\n</level>\n'
        )

    xml = (
        f"<section {USLM}><num>Sec. 403. </num><content>The Rehabilitation Act of 1973 is amended to read as "
        f"follows:<quotedContent>{above('13', 'information clearinghouse', 'x' * 20_000)}"
        f"{above('14', 'transfer of funds', 'No funds may be used for another purpose.')}</quotedContent></content></section>"
    )
    held = {"/us/pl/105/220/tIV/s403": _section("/us/pl/105/220/tIV/s403", "Sec. 403. " + "x" * 30_000)}
    credit = "(Pub. L. 93–112, § 14, as added Pub. L. 105–220, title IV, § 403, Aug. 7, 1998, 112 Stat. 1122.)"
    refs = (
        Reference("/us/pl/93/112", "Pub. L. 93–112"),
        Reference("/us/pl/105/220/tIV/s403", "Pub. L. 105–220, title IV, § 403"),
    )
    site = _Statutes(held, {"/us/pl/105/220/tIV/s403": xml})
    (text,) = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), site, [])[1].texts
    assert text.label == "Pub. L. 105–220, title IV, § 403, the section it sets out as section 14"
    assert text.text == (
        "Sec. 403. The Rehabilitation Act of 1973 is amended to read as follows: "
        "“transfer of funds “Sec. 14. No funds may be used for another purpose."
    )

    # A heading beside anything more than the one section is not the section's.
    more = xml.replace("</section>\n</level>\n</quotedContent>", "</section>\n<p>and</p></level>\n</quotedContent>")
    assert more != xml
    (text,) = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), _Statutes(held, {"/us/pl/105/220/tIV/s403": more}), [])[1].texts
    assert text.text.endswith("to read as follows: “Sec. 14. No funds may be used for another purpose.")


def test_the_section_s_own_law_is_carried_whole():
    held = {
        "/us/pl/91/173/tI/s103": _section("/us/pl/91/173/tI/s103", "Sec. 103. " + "a" * 70_000),
        "/us/pl/95/164/tII/s201": _section("/us/pl/95/164/tII/s201", "Sec. 201. " + "b" * 70_000),
    }
    credit = "(Pub. L. 91–173, title I, § 103, Dec. 30, 1969, 83 Stat. 749; Pub. L. 95–164, title II, § 201, Nov. 9, 1977, 91 Stat. 1297.)"
    refs = (
        Reference("/us/pl/91/173/tI/s103", "Pub. L. 91–173, title I, § 103"),
        Reference("/us/pl/95/164/tII/s201", "Pub. L. 95–164, title II, § 201"),
    )
    enacting, amending, _ = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), _Statutes(held), [])
    assert [(len(t.text), t.truncated) for t in enacting.texts] == [(SECTION_CHARS, True)]
    assert [(len(t.text), t.truncated) for t in amending.texts] == [(STATUTE_CHARS, True)]


def test_a_section_is_read_at_the_number_it_was_enacted_under():
    # 30 U.S.C. 1242: section 413 as enacted is the section the Code now cites as 414.
    held = {
        "/us/pl/95/87/tIV/s413": _section("/us/pl/95/87/tIV/s413", "Sec. 413. Interagency cooperation."),
        "/us/pl/95/87/tIV/s412": _section("/us/pl/95/87/tIV/s412", "Sec. 412. Miscellaneous powers."),
    }
    credit = "(Pub. L. 95–87, title IV, § 413, formerly § 412, Aug. 3, 1977, 91 Stat. 466, renumbered § 413, Pub. L. 101–508.)"
    refs = (Reference("/us/pl/95/87/tIV/s413", "Pub. L. 95–87, title IV, § 413"),)
    (text,) = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), _Statutes(held), [])[0].texts
    assert (text.label, text.served, text.text) == (
        "Pub. L. 95–87, title IV, § 413, formerly § 412",
        "/us/pl/95/87/tIV/s412",
        "Sec. 412. Miscellaneous powers.",
    )


def test_a_section_a_small_law_sets_out_is_read_where_the_law_has_no_such_section():
    # 30 U.S.C. 3: the 1913 Act's one section amends the 1910 Act to read as sections 1 to 6.
    law = {"identifier": "/us/pl/62/386", "enacted": "1913-02-25", "source": {"package": "STATUTE-37"}}
    answer = {
        "served_identifier": "/us/pl/62/386",
        "resolution": "prefix",
        "level": "law",
        "law": law,
        "children": [{"identifier": "/us/pl/62/386/s1", "is_section": True}],
    }
    xml = (
        f"<section {USLM}><content>That the Act is amended to read as follows:<quotedContent><p>“That there is "
        f"established a Bureau of Mines.</p>{_quoted('2', 'That it shall be the province of the bureau.')}"
        f"{_quoted('3', 'That the director shall report.')}</quotedContent></content></section>"
    )
    credit = "(Feb. 25, 1913, ch. 72, § 2, 37 Stat. 681.)"
    refs = (Reference("/us/act/1913-02-25/ch72/s2", "Feb. 25, 1913, ch. 72, § 2"),)
    site = _Statutes({"/us/act/1913-02-25/ch72/s2": answer}, {"/us/pl/62/386/s1": xml})
    (text,) = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), site, [])[0].texts
    assert (text.label, text.served, text.kind) == (
        "Feb. 25, 1913, ch. 72, § 2, as section 1 of the Act sets it out",
        "/us/pl/62/386/s1",
        "ocr",
    )
    assert text.text == "That the Act is amended to read as follows: “removal “Sec. 2. That it shall be the province of the bureau."

    # A law of more sections is not searched.
    more = answer | {"children": [{"identifier": f"/us/pl/62/386/s{n}", "is_section": True} for n in range(1, 6)]}
    site = _Statutes({"/us/act/1913-02-25/ch72/s2": more}, {"/us/pl/62/386/s1": xml})
    (text,) = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), site, [])[0].texts
    assert (text.kind, text.why) == ("none", "not in this law as enacted")
    assert not [asked for asked in site.asked if asked.endswith("?format=xml")]


def test_a_section_of_a_positive_law_title_is_read_under_its_number_in_the_code():
    # 3 U.S.C. 401: section 2(a) of the 1996 Act adds chapter 5 to title 3 in quoted text, sections 401 to 471.
    xml = (
        f'<subsection {USLM}><num value="a">(a) </num><heading>In General.—</heading><content>Title 3, United States '
        f"Code, is amended by adding at the end the following:<quotedContent>{_quoted('401', 'As used in this chapter. ' * 20)}"
        f"{_quoted('402', 'x' * 20_000)}</quotedContent></content></subsection>"
    )
    provision = {"identifier": "/us/pl/104/331/s2/a", "found": True, "xml": xml}
    held = {"/us/pl/104/331/s2/a": _section("/us/pl/104/331/s2", "Sec. 2.", provision=provision)}
    credit = "(Added Pub. L. 104–331, § 2(a), Oct. 26, 1996, 110 Stat. 4054.)"
    apparatus = Apparatus(credit=credit, credit_refs=(Reference("/us/pl/104/331/s2/a", "Pub. L. 104–331, § 2(a)"),), notes=())

    (text,) = _sources(apparatus, _Statutes(held), [], number="401")[0].texts
    assert text.label == "Pub. L. 104–331, § 2(a), the section it sets out as section 401"
    assert text.text.startswith("(a) In General.—Title 3, United States Code, is amended by adding at the end the following: “removal “Sec. 401. As used")
    assert len(text.text) < 700 and not text.truncated

    # The number the credit gives is the Act's section, and the provision is not searched for it:
    # without the Code's number the provision is carried as the section's own law is.
    (text,) = _sources(apparatus, _Statutes(held), [])[0].texts
    assert (text.label, len(text.text) > 20_000, text.truncated) == ("Pub. L. 104–331, § 2(a)", True, False)

    # A number the provision does not set out gives the provision.
    (text,) = _sources(apparatus, _Statutes(held), [], number="403")[0].texts
    assert text.label == "Pub. L. 104–331, § 2(a)"


def _set_out(number, heading, words):
    """A section of a title that an Act sets out without quotation, as the site serves the 1976 Act's."""
    return (
        f'<section identifier="/us/pl/94/553/tI/s101/t17/ch5/s{number}">\n<num value="{number}">§ {number}. </num>'
        f"<heading>{heading}</heading><sidenote><p>17 USC {number}.</p></sidenote>\n<content>{words}</content></section>\n"
    )


def test_a_section_of_a_title_set_out_without_quotation_is_read_under_its_number():
    # 17 U.S.C. 501: section 101 of the 1976 Act amends title 17 to read as chapters 1 to 8, which its XML
    # holds as a title below the section, and the title's first section is another section 101.
    def act(body):
        return (
            f'<section {USLM} identifier="/us/pl/94/553/tI/s101"><num value="101">Sec. 101. </num><chapeau>Title 17 of the '
            f"United States Code is hereby amended in its entirety to read as follows:</chapeau>{body}</section>"
        )

    chapters = (
        f"<chapter><num>Chapter 1.—</num><heading>SUBJECT MATTER</heading>{_set_out('101', 'Definitions', 'y' * 20_000)}</chapter>"
        f"<page>90 STAT. 2584</page><chapter><num>Chapter 5.—</num><heading>INFRINGEMENT</heading>"
        f"{_set_out('501', 'Infringement of copyright', 'Anyone who violates any of the exclusive rights is an infringer.')}"
        f"{_set_out('502', 'Remedies for infringement: Injunctions', 'Any court may grant injunctions.')}</chapter>"
    )
    xml = act(f"<title><num>TITLE 17—</num><heading>COPYRIGHTS</heading>{chapters}</title>")
    held = {"/us/pl/94/553/tI/s101": _section("/us/pl/94/553/tI/s101", "Sec. 101. " + "y" * 30_000)}
    credit = "(Pub. L. 94–553, title I, § 101, Oct. 19, 1976, 90 Stat. 2584.)"
    apparatus = Apparatus(credit=credit, credit_refs=(Reference("/us/pl/94/553/tI/s101", "Pub. L. 94–553, title I, § 101"),), notes=())

    def read(xml, number):
        site = _Statutes(held, {"/us/pl/94/553/tI/s101": xml})
        (text,) = _sources(apparatus, site, [], number=number)[0].texts
        return text

    text = read(xml, "501")
    assert text.label == "Pub. L. 94–553, title I, § 101, the section it sets out as section 501"
    assert text.text == (
        "Sec. 101. Title 17 of the United States Code is hereby amended in its entirety to read as follows: "
        "§ 501. Infringement of copyright Anyone who violates any of the exclusive rights is an infringer."
    )

    # The title's own section 101 is read for 17 U.S.C. 101, and the Act's section 101 is not taken for it.
    assert read(xml, "101").text.startswith("Sec. 101. Title 17 of the United States Code is hereby amended in its entirety to read as follows: § 101. Definitions yyy")

    # A section the title does not hold gives the provision, although the credit names a section 101.
    assert (read(xml, "601").label, len(read(xml, "601").text)) == ("Pub. L. 94–553, title I, § 101", 30_010)

    # A section that stands under anything other than a title, chapter or other such level is not read.
    assert read(act(f"<content>{chapters}</content>"), "501").label == "Pub. L. 94–553, title I, § 101"
    assert read(act(_set_out("501", "Infringement of copyright", "Anyone who violates.")), "501").label == "Pub. L. 94–553, title I, § 101"

    # Outside a title enacted as positive law, a section is read from quoted text alone.
    site = _Statutes(held, {"/us/pl/94/553/tI/s101": xml})
    assert [t.label for t in _sources(apparatus, site, [])[0].texts] == ["Pub. L. 94–553, title I, § 101"]


def test_a_section_of_an_enacted_title_cited_by_a_page_is_read_at_its_own_address():
    # 11 U.S.C. 101 and 303: the credit cites Pub. L. 95–598 by a page alone. The site holds each section the Act
    # sets out under title 11 as a section of its own, and a page's answer lists the units on it.
    law = {"identifier": "/us/pl/95/598", "enacted": "1978-11-06", "citation": "92 Stat. 2549"}
    title_11 = "/us/pl/95/598/tI/s101/t11"

    def unit(identifier, num, is_section=True):
        return {"identifier": identifier, "num": num, "is_section": is_section}

    def page(text, *units):
        return {"documents": [{"identifier": "/us/pl/95/598", "text": text, "units": list(units)}]}

    def section(identifier, text, **more):
        return _section(identifier, text, **more) | {"law": law, "provenance": {"text": "ocr"}}

    definitions = "§ 101. Definitions In this title— (1) “accountant” means accountant authorized. " + "(2) more. " * 600
    involuntary = "§ 303. Involuntary cases (a) An involuntary case may be commenced. (k) On the next page."
    held = {
        "/us/pl/95/598": {"served_identifier": "/us/pl/95/598", "level": "law", "law": law, "children": []},
        "/us/stat/92/2549": page(
            "An Act To establish a uniform Law on the Subject of Bankruptcies. Sec. 101. The law relating to bankruptcy "
            "is codified and enacted as title 11. § 101. Definitions In this title— (1) “accountant” means",
            unit("/us/pl/95/598/tI/s101", "101"),
            unit(title_11, "11", is_section=False),
            unit(f"{title_11}/ch1/s101", "101"),
        ),
        f"{title_11}/ch1/s101": section(f"{title_11}/ch1/s101", definitions),
        "/us/stat/92/2559": page("§ 303. Involuntary cases (a) An involuntary case may be", unit(f"{title_11}/ch3/schI/s303", "303")),
        f"{title_11}/ch3/schI/s303": section(f"{title_11}/ch3/schI/s303", involuntary),
    }

    def read(number, cited="92 Stat. 2549", *, title="11", held=held):
        credit = f"(Pub. L. 95–598, Nov. 6, 1978, {cited}.)"
        refs = (Reference("/us/pl/95/598", "Pub. L. 95–598"), Reference(f"/us/stat/{cited.replace(' Stat. ', '/')}", cited))
        (text,) = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), _Statutes(held), [], number=number, title=title)[0].texts
        return text

    # The section of the title, whole, and not the Act's own section 101 on the same page.
    text = read("101")
    assert (text.label, text.served) == ("Pub. L. 95–598, the section it sets out as section 101", f"{title_11}/ch1/s101")
    assert (text.text, text.kind, text.truncated) == (definitions.strip(), "ocr", False)
    text = read("303", "92 Stat. 2559")
    assert (text.label, text.text) == ("Pub. L. 95–598, the section it sets out as section 303", involuntary)

    # Outside a title enacted as positive law the page is read as printed.
    printed = read(None, title=None)
    assert (printed.label, printed.served) == ("Pub. L. 95–598 (92 Stat. 2549)", None)
    assert printed.text.startswith("An Act To establish a uniform Law")
    # So is a page that lists no section of that number under the title, or more than one.
    assert read("102").label == "Pub. L. 95–598 (92 Stat. 2549)"
    assert read("101", title="12").label == "Pub. L. 95–598 (92 Stat. 2549)"
    twice = held | {"/us/stat/92/2549": page("§ 101.", unit(f"{title_11}/ch1/s101", "101"), unit(f"{title_11}/ch3/s101", "101"))}
    assert read("101", held=twice).label == "Pub. L. 95–598 (92 Stat. 2549)"
    # And a section the site holds more than once under its address.
    shared = held | {f"{title_11}/ch1/s101": section(f"{title_11}/ch1/s101", definitions, occurrences=2)}
    assert read("101", held=shared).label == "Pub. L. 95–598 (92 Stat. 2549)"

    # A law that amended the section, cited by a page alone, is read from the page.
    later = {"identifier": "/us/pl/99/554", "enacted": "1986-10-27", "citation": "100 Stat. 3088"}
    amended = held | {
        "/us/pl/99/554": {"served_identifier": "/us/pl/99/554", "level": "law", "law": later, "children": []},
        "/us/stat/100/3097": {
            "documents": [{"identifier": "/us/pl/99/554", "text": "Sec. 201. Title 11 is amended.", "units": [unit("/us/pl/99/554/t11/s101", "101")]}]
        },
    }
    credit = "(Pub. L. 95–598, Nov. 6, 1978, 92 Stat. 2549; Pub. L. 99–554, Oct. 27, 1986, 100 Stat. 3097.)"
    refs = (
        Reference("/us/pl/95/598", "Pub. L. 95–598"),
        Reference("/us/stat/92/2549", "92 Stat. 2549"),
        Reference("/us/pl/99/554", "Pub. L. 99–554"),
        Reference("/us/stat/100/3097", "100 Stat. 3097"),
    )
    first, second = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), _Statutes(amended), [], number="101", title="11")[:2]
    assert [t.label for t in first.texts] == ["Pub. L. 95–598, the section it sets out as section 101"]
    assert [t.label for t in second.texts] == ["Pub. L. 99–554 (100 Stat. 3097)"]


def test_a_section_of_an_enacted_title_is_found_by_its_heading_and_by_the_number_it_was_enacted_under():
    # 28 U.S.C. 1916 to 1919: the scanned text of the Act of June 25, 1948, ch. 646, has no section 1916 on
    # 62 Stat. 955 and prints sections 1917 to 1919 as 1916 to 1918.
    law = {"identifier": "/us/pl/80/773", "aliases": ["/us/act/1948-06-25/ch646"], "enacted": "1948-06-25", "citation": "62 Stat. 869"}
    chapter = "/us/pl/80/773/t28/ptV/ch123"
    printed = {
        "1915": "Proceedings in forma pauperis",
        "1916": "District courts; fee on filing notice of or petition for appeal",
        "1917": "District courts; fines, forfeitures and criminal proceedings",
        "1918": "District courts; dismissal for lack of jurisdiction",
        "1920": "Taxation of costs",
    }
    held = {
        "/us/act/1948-06-25/ch646": {"served_identifier": "/us/pl/80/773", "level": "law", "law": law, "children": []},
        "/us/stat/62/955": {
            "documents": [
                {
                    "identifier": "/us/pl/80/773",
                    "text": "the page as the volume prints it",
                    "units": [
                        {"identifier": f"{chapter}/s{num}", "num": num, "heading": heading, "is_section": True}
                        for num, heading in printed.items()
                    ],
                }
            ],
        },
    } | {
        f"{chapter}/s{num}": _section(f"{chapter}/s{num}", f"§ {num}. {heading} The text.") | {"law": law, "provenance": {"text": "ocr"}}
        for num, heading in printed.items()
    }

    def read(number, heading, credit="(June 25, 1948, ch. 646, 62 Stat. 955.)", *, held=held):
        refs = (Reference("/us/act/1948-06-25/ch646", "June 25, 1948, ch. 646"), Reference("/us/stat/62/955", "62 Stat. 955"))
        apparatus = Apparatus(credit=credit, credit_refs=refs, notes=())
        (text,) = _sources(apparatus, _Statutes(held), [], number=number, title="28", heading=heading)[0].texts
        return text

    # The section with the Code's heading, whatever number the text gives it.
    text = read("1917", "District courts; fee on filing notice of or petition for appeal")
    assert text.served == f"{chapter}/s1916"
    assert text.label == "June 25, 1948, ch. 646, the section it sets out under this section's heading, numbered 1916 in this text"
    assert read("1918", "District courts; fines, forfeitures and criminal proceedings").served == f"{chapter}/s1917"
    # No section has the Code's heading: the section of the number.
    text = read("1918", "Dismissal for lack of jurisdiction")
    assert (text.served, text.label) == (f"{chapter}/s1918", "June 25, 1948, ch. 646, the section it sets out as section 1918")
    assert read("1916", "Seamen’s suits").served == f"{chapter}/s1916"
    # Two sections have it: the section of the number.
    both = held | {"/us/stat/62/955": {"documents": [{"identifier": "/us/pl/80/773", "text": "the page", "units": [
        {"identifier": f"{chapter}/s{num}", "num": num, "heading": "Definitions", "is_section": True} for num in ("1915", "1916")]}]}}
    assert read("1916", "Definitions", held=both).served == f"{chapter}/s1916"
    # A page with no section of the heading or the number is read as printed.
    text = read("1919", "Dismissal of an action")
    assert (text.served, text.label, text.text) == (None, "June 25, 1948, ch. 646 (62 Stat. 955)", "the page as the volume prints it")
    # A unit the site lists without a heading is taken by its number.
    bare = held | {"/us/stat/62/955": {"documents": [{"identifier": "/us/pl/80/773", "text": "the page", "units": [
        {"identifier": f"{chapter}/s1920", "num": "1920", "is_section": True}]}]}}
    assert read("1920", "Taxation of costs", held=bare).served == f"{chapter}/s1920"

    # 28 U.S.C. 1745 was enacted as section 1746 and renumbered: the section is read at the number it was enacted under.
    renumbered = "(June 25, 1948, ch. 646, 62 Stat. 955, § 1920; renumbered § 1919, May 24, 1949, ch. 139, § 92(e), 63 Stat. 103.)"
    text = read("1919", "Taxation of costs in certain cases", renumbered)
    assert (text.served, text.label) == (f"{chapter}/s1920", "June 25, 1948, ch. 646, the section it sets out as section 1920")
    assert _read_credit(renumbered, ()).enacted_as == "1920"
    # 11 U.S.C. 930: an amendment stands between the two.
    later = "(Pub. L. 95–598, Nov. 6, 1978, 92 Stat. 2623, § 927; Pub. L. 98–353, title III, § 496, July 10, 1984, 98 Stat. 384; renumbered § 930, Pub. L. 100–597, § 7(1), Nov. 3, 1988, 102 Stat. 3029.)"
    assert _read_credit(later, ()).enacted_as == "927"
    assert _read_credit("(Pub. L. 95–598, Nov. 6, 1978, 92 Stat. 2623; Pub. L. 98–353, title III, § 496, July 10, 1984, 98 Stat. 384.)", ()).enacted_as is None
    assert _read_credit("(June 25, 1948, ch. 646, 62 Stat. 955; May 24, 1949, ch. 139, § 92(e), 63 Stat. 103, § 5; renumbered § 6.)", ()).enacted_as is None


def test_a_section_of_an_enacted_title_is_found_where_the_credit_cites_the_provision_that_enacts_the_title():
    # 49 U.S.C. 20101 and 301: the credit cites `Pub. L. 103–272, § 1(e)` and `Pub. L. 97–449, § 1(b)` with a page.
    # The site holds no subsection (e) of the first, and the second is one sentence. Each section the law sets out
    # is a section of its own on the site, and the page's answer lists it.
    law = {"identifier": "/us/pl/103/272", "enacted": "1994-07-05", "citation": "108 Stat. 745"}
    chapter = "/us/pl/103/272/stV/ptA/ch201/schI"
    first = "Section 1. (a) Certain general and permanent laws of the United States are revised, codified, and enacted."

    def section(identifier, text, **more):
        return _section(identifier, text, **more) | {"law": law, "provenance": {"text": "ocr"}}

    def unit(identifier, num, heading=None, is_section=True):
        return {"identifier": identifier, "num": num, "heading": heading, "is_section": is_section}

    def page(*units, text="the page as printed"):
        return {"documents": [{"identifier": "/us/pl/103/272", "text": text, "units": list(units)}]}

    purpose = "§ 20101. Purpose The purpose of this chapter is to promote safety in every area of railroad operations."
    held = {
        "/us/pl/103/272/s1/e": section("/us/pl/103/272/s1", first, resolution="prefix"),
        "/us/stat/108/863": page(
            unit(f"{chapter}", "I", "GENERAL", is_section=False),
            unit(f"{chapter}/s20101", "20101", "Purpose"),
            unit(f"{chapter}/s20102", "20102", "Definitions"),
        ),
        f"{chapter}/s20101": section(f"{chapter}/s20101", purpose),
        f"{chapter}/s20102": section(f"{chapter}/s20102", "§ 20102. Definitions In this part—"),
    }

    def read(number, heading, cited="108 Stat. 863", *, title="49", held=held, provision="/us/pl/103/272/s1/e", said="Pub. L. 103–272, § 1(e)"):
        credit = f"({said}, July 5, 1994, {cited}.)"
        refs = (Reference(provision, said), Reference(f"/us/stat/{cited.replace(' Stat. ', '/')}", cited))
        apparatus = Apparatus(credit=credit, credit_refs=refs, notes=())
        (text,) = _sources(apparatus, _Statutes(held), [], number=number, title=title, heading=heading)[0].texts
        return text

    # The section the page lists under a chapter of the law, read at its address.
    text = read("20101", "Purpose")
    assert (text.label, text.served) == ("Pub. L. 103–272, § 1(e), the section it sets out as section 20101", f"{chapter}/s20101")
    assert (text.text, text.kind, text.truncated) == (purpose, "ocr", False)
    assert read("20102", "Definitions").served == f"{chapter}/s20102"
    # Outside a title enacted as positive law, and where the page lists no such section, the law has no such provision.
    assert (read(None, "Purpose", title=None).kind, read(None, "Purpose", title=None).why) == ("none", "not in this law as enacted")
    assert read("20103", "General authority").kind == "none"
    # A section of the law's own on the page stands under no chapter and is not taken.
    own = held | {"/us/stat/108/863": page(unit("/us/pl/103/272/s2", "2", "Purpose")), "/us/pl/103/272/s2": section("/us/pl/103/272/s2", "Sec. 2.")}
    assert read("2", "Purpose", held=own).kind == "none"
    # Nor is one that stands under a section of the law.
    nested = held | {"/us/stat/108/863": page(unit("/us/pl/103/272/s1/ch201/s20101", "20101", "Purpose"))}
    assert read("20101", "Purpose", held=nested).kind == "none"
    # A page that lists a section under the title is read by ADR-0138's rule alone.
    under_title = "/us/pl/103/272/s1/t49/ch201/s20101"
    both = held | {
        "/us/stat/108/863": page(unit(under_title, "20101", "Purpose"), unit(f"{chapter}/s20101", "20101", "Purpose")),
        under_title: section(under_title, "§ 20101. Purpose Under the title."),
    }
    assert read("20101", "Purpose", held=both).served == under_title

    # A provision the site holds that enacts the title and prints none of its sections: 49 U.S.C. 5101.
    opening = "(d) Title 49, United States Code, is amended by adding the following immediately after subtitle I:"
    hazmat = "/us/pl/103/272/stIII/ch51/s5101"
    enacts = {
        "/us/pl/103/272/s1/d": section("/us/pl/103/272/s1", first, provision={"identifier": "/us/pl/103/272/s1/d", "found": True, "xml": f"<subsection>{opening}</subsection>"}),
        "/us/stat/108/759": page(unit(hazmat, "5101", "Purpose")),
        hazmat: section(hazmat, "§ 5101. Purpose The purpose of this chapter is to provide adequate protection."),
    }
    text = read("5101", "Purpose", "108 Stat. 759", held=enacts, provision="/us/pl/103/272/s1/d", said="Pub. L. 103–272, § 1(d)")
    assert (text.label, text.served) == ("Pub. L. 103–272, § 1(d), the section it sets out as section 5101", hazmat)
    # Where no cited page lists the section, the provision is the text, as before.
    text = read("5102", "Definitions", "108 Stat. 759", held=enacts, provision="/us/pl/103/272/s1/d", said="Pub. L. 103–272, § 1(d)")
    assert (text.label, text.text) == ("Pub. L. 103–272, § 1(d)", opening)
    # A provision that prints the section is the text, and no page is read for it.
    adds = "(a) Chapter 401 is amended by adding: “§ 40122. Federal Aviation Administration personnel management system “(a) In general.—"
    later = {"identifier": "/us/pl/104/264", "enacted": "1996-10-09", "citation": "110 Stat. 3213"}
    added = {
        "/us/pl/104/264/tII/s253": _section("/us/pl/104/264/tII/s253", adds) | {"law": later, "provenance": {"text": "ocr"}},
        "/us/stat/110/3237": {"documents": [{"identifier": "/us/pl/104/264", "text": "the page", "units": [unit("/us/pl/104/264/tII/ch401/s40122", "40122")]}]},
    }
    credit = "(Added Pub. L. 104–264, title II, § 253, Oct. 9, 1996, 110 Stat. 3237.)"
    refs = (Reference("/us/pl/104/264/tII/s253", "Pub. L. 104–264, title II, § 253"), Reference("/us/stat/110/3237", "110 Stat. 3237"))
    site = _Statutes(added)
    (text,) = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), site, [], number="40122", title="49")[0].texts
    assert (text.label, text.text) == ("Pub. L. 104–264, title II, § 253", adds)
    assert "/us/stat/110/3237" not in site.asked
    # A provision of the law that names the section amends it and is the text: 49 U.S.C. 41107, whose credit cites
    # `Pub. L. 103–272, §§ 1(e), 4(k)(1)` and whose cited page lists the section that subsection (e) sets out.
    strikes = "(1) In sections 41107, 41901(b)(1), 41902(a), and 41903(a) and (b), strike “or between places in Alaska”."
    alaska = "/us/pl/103/272/stVII/ptA/sptII/ch411/s41107"
    amends = {
        "/us/pl/103/272/s4/k/1": section("/us/pl/103/272/s4", "Sec. 4.", provision={"identifier": "/us/pl/103/272/s4/k/1", "found": True, "xml": f"<paragraph>{strikes}</paragraph>"}),
        "/us/stat/108/1121": page(unit(alaska, "41107", "Transportation of mail")),
        alaska: section(alaska, "§ 41107. Transportation of mail A certificate to provide foreign air transportation."),
    }
    text = read("41107", "Transportation of mail", "108 Stat. 1121", held=amends, provision="/us/pl/103/272/s4/k/1", said="Pub. L. 103–272, § 4(k)(1)")
    assert (text.label, text.text, text.served) == ("Pub. L. 103–272, § 4(k)(1)", strikes, "/us/pl/103/272/s4/k/1")


def test_a_section_the_site_holds_as_no_unit_is_read_from_the_words_of_the_cited_page():
    # 49 U.S.C. 20114: the site's answer for 108 Stat. 870 lists sections 20113 and 20115 as Pub. L. 103–272 sets
    # them out, and the page's words print section 20114 between the two.
    law = {"identifier": "/us/pl/103/272", "enacted": "1994-07-05", "citation": "108 Stat. 745"}
    chapter = "/us/pl/103/272/stV/ptA/ch201/schI"
    first = "Section 1. (a) Certain general and permanent laws of the United States are revised, codified, and enacted."

    def section(identifier, text, **more):
        return _section(identifier, text, **more) | {"law": law, "provenance": {"text": "ocr"}}

    def page(words, *numbers):
        units = [{"identifier": f"{chapter}/s{n}", "num": n, "heading": None, "is_section": True} for n in numbers]
        return {"documents": [{"identifier": "/us/pl/103/272", "text": words, "units": units}]}

    judicial = "§ 20114. Judicial procedures (a) Criminal Contempt.— The defendant may demand a jury trial."
    held = {
        "/us/pl/103/272/s1/e": section("/us/pl/103/272/s1", first, resolution="prefix"),
        "/us/stat/108/870": page(f"outside the State. {judicial} § 20115. User fees (a) Schedule of Fees.—", "20113", "20115"),
        f"{chapter}/s20113": section(f"{chapter}/s20113", "§ 20113. Enforcement by the States outside the State."),
        f"{chapter}/s20115": section(f"{chapter}/s20115", "§ 20115. User fees (a) Schedule of Fees.—"),
    }

    def read(number, cited="108 Stat. 870", *, title="49", held=held):
        said = "Pub. L. 103–272, § 1(e)"
        refs = (Reference("/us/pl/103/272/s1/e", said), Reference(f"/us/stat/{cited.replace(' Stat. ', '/')}", cited))
        apparatus = Apparatus(credit=f"({said}, July 5, 1994, {cited}.)", credit_refs=refs, notes=())
        (text,) = _sources(apparatus, _Statutes(held), [], number=number, title=title, heading="Judicial procedures")[0].texts
        return text

    text = read("20114")
    assert text.label == "Pub. L. 103–272, § 1(e), the section it sets out as section 20114 (108 Stat. 870)"
    assert (text.text, text.kind, text.served, text.truncated) == (judicial, "ocr", None, False)
    # A section that runs on to the next page is read to the next section's mark there, or to a chapter's heading.
    runs = held | {
        "/us/stat/108/870": page(f"outside the State. {judicial}", "20113"),
        "/us/stat/108/871": page("The defendant shall be tried by rule 42(b). § 20115. User fees", "20115"),
    }
    assert read("20114", held=runs).text == f"{judicial} The defendant shall be tried by rule 42(b)."
    last = runs | {"/us/stat/108/871": page("The defendant shall be tried by rule 42(b). CHAPTER 203—SAFETY APPLIANCES Sec. 20301.")}
    assert read("20114", held=last).text == f"{judicial} The defendant shall be tried by rule 42(b)."
    # No mark after it, a mark printed twice, a mark in quoted text, and a title not enacted as positive law: no text.
    assert read("20114", held=held | {"/us/stat/108/870": page(f"outside the State. {judicial}", "20113")}).kind == "none"
    assert read("20114", held=held | {"/us/stat/108/870": page(f"{judicial} {judicial} § 20115. User fees", "20113")}).kind == "none"
    quoted = "is amended to read: “§ 20114. Judicial procedures “(a) In general.— § 20115. User fees"
    assert read("20114", held=held | {"/us/stat/108/870": page(quoted, "20113")}).kind == "none"
    assert read(None, title=None).why == "not in this law as enacted"
    # A section the page lists is read at its address, as before.
    assert read("20115").served == f"{chapter}/s20115"


def test_a_section_a_later_law_restated_is_read_on_the_page_the_credit_prints_for_that_law():
    # 49 U.S.C. 31504: Pub. L. 97–449 enacted it as section 3104, and the credit goes on `renumbered § 31504 and
    # amended Pub. L. 103–272, § 1(c), (e), July 5, 1994, 108 Stat. 745, 1030`. The reference is to subsection (c),
    # one sentence, and page 1030 lists the section as subsection (e) restated it.
    first = {"identifier": "/us/pl/97/449", "enacted": "1983-01-12", "citation": "96 Stat. 2413"}
    later = {"identifier": "/us/pl/103/272", "enacted": "1994-07-05", "citation": "108 Stat. 745"}
    enacted = "/us/pl/97/449/t49/stII/ch31/s3104"
    restated = "/us/pl/103/272/stVI/ptB/ch315/s31504"
    sentence = "(c) Chapter 31 of subtitle II is redesignated and restated as chapter 315 of subtitle VI of title 49."
    plates = "§ 31504. Identification of motor vehicles (a) General Authority.— The Secretary of Transportation may—"

    def section(identifier, text, law, **more):
        return _section(identifier, text, **more) | {"law": law, "provenance": {"text": "ocr"}}

    def page(law, *units, start=False):
        listed = [{"identifier": i, "num": n, "heading": h, "is_section": True} for i, n, h in units]
        return {"documents": [{"identifier": law, "text": "the page as printed", "units": listed}]}

    held = {
        "/us/pl/97/449": {"law": first, "level": "law", "children": []},
        "/us/stat/96/2439": page("/us/pl/97/449", (enacted, "3104", "Identification of motor vehicles")),
        enacted: section(enacted, "§ 3104. Identification of motor vehicles (a) The Secretary of Transportation may—", first),
        "/us/pl/103/272/s1/c": section(
            "/us/pl/103/272/s1", "Section 1.", later, provision={"identifier": "/us/pl/103/272/s1/c", "found": True, "xml": f"<subsection>{sentence}</subsection>"}
        ),
        "/us/pl/103/272/s1/e": section("/us/pl/103/272/s1", "Section 1.", later, resolution="prefix"),
        "/us/stat/108/745": page("/us/pl/103/272", ("/us/pl/103/272/s1", "1", None)),
        "/us/stat/108/1030": page("/us/pl/103/272", (restated, "31504", "Identification of motor vehicles")),
        restated: section(restated, plates, later),
    }
    credit = (
        "(Pub. L. 97–449, Jan. 12, 1983, 96 Stat. 2439, § 3104; renumbered § 31504 and amended "
        "Pub. L. 103–272, § 1(c), (e), July 5, 1994, 108 Stat. 745, 1030.)"
    )
    refs = (
        Reference("/us/pl/97/449", "Pub. L. 97–449"),
        Reference("/us/stat/96/2439", "96 Stat. 2439"),
        Reference("/us/pl/103/272/s1/c", "Pub. L. 103–272, § 1(c)"),
        Reference("/us/stat/108/745", "108 Stat. 745"),
    )

    def read(held=held, credit=credit, title="49", number="31504"):
        apparatus = Apparatus(credit=credit, credit_refs=refs, notes=())
        return _sources(apparatus, _Statutes(held), [], number=number, title=title, heading="Identification of motor vehicles")

    own, law = read()[:2]
    assert own.texts[0].label == "Pub. L. 97–449, the section it sets out as section 3104"
    said, set_out = law.texts
    assert (said.label, said.text) == ("Pub. L. 103–272, § 1(c)", sentence)
    assert (set_out.label, set_out.served) == ("Pub. L. 103–272, § 1(e), the section it sets out as section 31504", restated)
    assert (set_out.text, set_out.kind) == (plates, "ocr")
    # Where no page the credit prints for the law lists the section, the provision the site holds is the one text.
    (text,) = read(held | {"/us/stat/108/1030": page("/us/pl/103/272")})[1].texts
    assert (text.label, text.text) == ("Pub. L. 103–272, § 1(c)", sentence)
    (text,) = read(credit=credit.replace(", 1030", ""))[1].texts
    assert text.text == sentence
    # Nor is a page read outside a title enacted as positive law.
    (text,) = read(title=None, number=None)[1].texts
    assert text.text == sentence


def test_a_section_a_law_adds_is_read_beside_the_section_that_adds_it():
    # 49 U.S.C. 41311: the site's section 205 of Pub. L. 103–305 ends at "the following:", and the section it adds
    # is a section of its own beside it, `/us/pl/103/305/tII/s41311`, which the cited page lists.
    law = {"identifier": "/us/pl/103/305", "enacted": "1994-08-23", "citation": "108 Stat. 1569"}
    adds = "(1) Restrictions.— Chapter 413 of subtitle VII is amended by adding at the end the following:"
    added = "“§41311. Gambling restrictions “(a) In General.— An air carrier may not install any gambling device.”."

    def section(identifier, text, **more):
        return _section(identifier, text, **more) | {"law": law, "provenance": {"text": "ocr"}}

    def page(*units):
        listed = [{"identifier": i, "num": n, "heading": h, "is_section": True} for i, n, h in units]
        return {"documents": [{"identifier": "/us/pl/103/305", "text": "the page as printed", "units": listed}]}

    own = ("/us/pl/103/305/tII/s205", "205", "GAMBLING ON COMMERCIAL AIRCRAFT.")
    beside = ("/us/pl/103/305/tII/s41311", "41311", "Gambling restrictions")
    held = {
        "/us/pl/103/305/tII/s205/a/1": section(
            own[0], f"SEC. 205. GAMBLING ON COMMERCIAL AIRCRAFT. (a) In General.— {adds}",
            provision={"identifier": "/us/pl/103/305/tII/s205/a/1", "found": True, "xml": f"<paragraph>{adds}</paragraph>"},
        ),
        "/us/stat/108/1583": page(("/us/pl/103/305/tII/s204", "204", "PASSENGER FACILITY CHARGES."), own, beside),
        beside[0]: section(beside[0], added),
    }

    def read(held=held, *, number="41311", title="49", heading="Gambling restrictions"):
        said = "Pub. L. 103–305, title II, § 205(a)(1)"
        refs = (Reference("/us/pl/103/305/tII/s205/a/1", said), Reference("/us/stat/108/1583", "108 Stat. 1583"))
        apparatus = Apparatus(credit=f"(Added {said}, Aug. 23, 1994, 108 Stat. 1583.)", credit_refs=refs, notes=())
        (text,) = _sources(apparatus, _Statutes(held), [], number=number, title=title, heading=heading)[0].texts
        return text

    text = read()
    assert text.label == "Pub. L. 103–305, title II, § 205(a)(1), the section it sets out as section 41311"
    assert (text.text, text.kind, text.served) == (added, "ocr", beside[0])
    # A section beside it under another number is not taken, whatever its heading, nor is the law's own section.
    other = ("/us/pl/103/305/tII/s41312", "41312", "Gambling restrictions")
    assert read(held | {"/us/stat/108/1583": page(own, other)}).text == adds
    named = ("/us/pl/103/305/tII/s205", "205", "Gambling restrictions")
    assert read(held | {"/us/stat/108/1583": page(named)}).text == adds
    # Nor is a section of that number under another part of the law.
    apart = ("/us/pl/103/305/tIII/s41311", "41311", "Gambling restrictions")
    assert read(held | {"/us/stat/108/1583": page(own, apart)}).text == adds
    # Nor is a section whose text does not begin with the section's mark in quotation: a section of the law's own.
    assert read(held | {beside[0]: section(beside[0], "SEC. 41311. GAMBLING RESTRICTIONS. An air carrier may not.")}).text == adds
    # Outside a title enacted as positive law the provision is the text.
    assert read(number=None, title=None).text == adds


def test_a_section_set_out_under_a_provision_the_site_does_not_hold_is_read_from_the_words_of_the_section():
    # 49 U.S.C. 41312: the site holds no (A) under paragraph (51) of section 6 of Pub. L. 103–429 and answers the
    # reference with section 6, whose words print `(51) (A) Chapter 413 is amended … the following: “§41312. …”. (B)`.
    law = {"identifier": "/us/pl/103/429", "enacted": "1994-10-31", "citation": "108 Stat. 4377"}
    added = (
        "(51) (A) Chapter 413 is amended by adding immediately after section 41311 the following: "
        "“§41312. Ending or suspending foreign air transportation “(a) General.— An air carrier may end the transportation "
        "to a “place”. “(b) Temporary Suspension.— The Secretary may authorize the temporary suspension.”."
    )
    before = "SEC. 6. TITLE 49, UNITED STATES CODE. Title 49 is amended as follows: (50) In section 41110(e), strike “(51)”."
    after = "(B) The analysis of chapter 413 is amended. (52) The chapter heading is amended to read: “CHAPTER 417— OPERATIONS”."

    def held(words):
        answer = _section("/us/pl/103/429/s6", words, resolution="prefix") | {"law": law, "provenance": {"text": "ocr"}}
        page = {"documents": [{"identifier": "/us/pl/103/429", "text": "the page as printed", "units": []}]}
        return {"/us/pl/103/429/s6/51/A": answer, "/us/stat/108/4384": page}

    def read(words=f"{before} {added} {after}", *, number="41312", title="49", credit="Added"):
        said = "Pub. L. 103–429, § 6(51)(A)"
        refs = (Reference("/us/pl/103/429/s6/51/A", said), Reference("/us/stat/108/4384", "108 Stat. 4384"))
        apparatus = Apparatus(credit=f"({credit} {said}, Oct. 31, 1994, 108 Stat. 4384.)", credit_refs=refs, notes=())
        (text,) = _sources(apparatus, _Statutes(held(words)), [], number=number, title=title)[0].texts
        return text

    text = read()
    assert text.label == "Pub. L. 103–429, § 6(51)(A), the section it sets out as section 41312"
    assert (text.text, text.kind, text.served, text.truncated) == (added, "ocr", "/us/pl/103/429/s6", False)
    # The text begins at the section's mark where the words before it do not print the paragraph's designator,
    # and a section that ends the Act's section is read to its end.
    assert read(f"{before} {added}".replace("(51) (A) Chapter", "Chapter").replace("strike “(51)”", "strike “a”")).text == added.split(": ", 1)[1]
    # A mark printed twice, a quotation nothing closes, and a section with no number in the Code: no text.
    assert read(f"{before} {added} {added}").why == "not in this law as enacted"
    assert read(f"{before} {added[:-2]}").why == "not in this law as enacted"
    assert read(number=None, title=None).why == "not in this law as enacted"


def test_a_section_of_an_enacted_title_is_found_in_the_section_of_the_law_that_sets_the_title_out():
    # 46 U.S.C. 3301: the credit cites Pub. L. 98–89 by a page alone. The law has four sections, the first of which
    # enacts subtitle II of title 46 as quoted text, and the page's answer lists no section.
    law = {"identifier": "/us/pl/98/89", "enacted": "1983-08-26", "citation": "97 Stat. 500"}
    children = [{"identifier": f"/us/pl/98/89/s{n}", "is_section": True} for n in (1, 2, 3, 4)]
    xml = (
        '<section xmlns="http://schemas.gpo.gov/xml/uslm" identifier="/us/pl/98/89/s1"><num value="1">Section 1. </num>'
        "<content>Certain general and permanent laws are revised, consolidated, and enacted as title 46, as follows:"
        '<quotedContent><title><num value="46">TITLE 46—</num><heading>SHIPPING</heading><chapter><num value="33">CHAPTER 33—</num>'
        '<section><num value="3301">§ 3301. </num><heading>Vessels subject to inspection</heading>\n'
        "<content>The following categories of vessels are subject to inspection under this part: (1) freight vessels.</content></section>"
        '<section><num value="3302">§ 3302. </num><heading>Exemptions</heading><content>(a) A vessel is not excluded.</content></section>'
        '<section><num value="33304">§ 3304. </num><heading>Carrying individuals</heading>\n<content>A documented vessel may carry individuals.</content></section>'
        '<section><num value="3304">§ 3305. </num><heading>Scope of inspection</heading>\n<content>The inspection process shall ensure.</content></section>'
        "</chapter></title></quotedContent></content></section>"
    )
    held = {
        "/us/pl/98/89": {"served_identifier": "/us/pl/98/89", "level": "law", "law": law, "children": children},
        "/us/stat/97/510": {"documents": [{"identifier": "/us/pl/98/89", "text": "§ 3101. Authority to suspend inspection § 3301. Vessels subject to inspection", "units": []}]},
    }

    def read(number, *, title="46", held=held, xml={"/us/pl/98/89/s1": xml}):
        credit = "(Pub. L. 98–89, Aug. 26, 1983, 97 Stat. 510.)"
        refs = (Reference("/us/pl/98/89", "Pub. L. 98–89"), Reference("/us/stat/97/510", "97 Stat. 510"))
        site = _Statutes(held, xml)
        (text,) = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), site, [], number=number, title=title)[0].texts
        return text, site

    text, site = read("3301")
    assert (text.label, text.served) == ("Pub. L. 98–89, the section it sets out as section 3301", "/us/pl/98/89/s1")
    assert text.text == (
        "Section 1. Certain general and permanent laws are revised, consolidated, and enacted as title 46, as follows: "
        "§ 3301. Vessels subject to inspection The following categories of vessels are subject to inspection under this part: (1) freight vessels."
    )
    assert "/us/pl/98/89/s2?format=xml" not in site.asked
    # A section is found by the number its text prints where the XML's `value` is another: the site's file of this
    # law has `value="121302"` on § 12302 and `value="7304"` on § 7305.
    for number, words in (("3304", "§ 3304. Carrying individuals A documented vessel"), ("3305", "§ 3305. Scope of inspection The inspection")):
        text, _ = read(number)
        assert text.label == f"Pub. L. 98–89, the section it sets out as section {number}"
        assert words in text.text
    # A number no section of the law sets out, and a section outside a positive-law title: the page as printed.
    text, site = read("3303")
    assert text.label == "Pub. L. 98–89 (97 Stat. 510)"
    assert [asked.rsplit("/", 1)[-1] for asked in site.asked if asked.endswith("?format=xml")] == [f"s{n}?format=xml" for n in (1, 2, 3, 4)]
    text, site = read(None, title=None)
    assert text.label == "Pub. L. 98–89 (97 Stat. 510)"
    assert not [asked for asked in site.asked if asked.endswith("?format=xml")]
    # A law with more sections than `ENACTING`, or with a part beside its sections, is not read that way.
    many = held | {"/us/pl/98/89": held["/us/pl/98/89"] | {"children": [{"identifier": f"/us/pl/98/89/s{n}", "is_section": True} for n in range(1, 8)]}}
    assert read("3301", held=many)[0].label == "Pub. L. 98–89 (97 Stat. 510)"
    mixed = held | {"/us/pl/98/89": held["/us/pl/98/89"] | {"children": [*children[:1], {"identifier": "/us/pl/98/89/tI", "is_section": False}]}}
    assert read("3301", held=mixed)[0].label == "Pub. L. 98–89 (97 Stat. 510)"


def test_a_provision_whose_text_ends_before_the_section_it_adds_is_read_from_the_whole_section():
    # 46 U.S.C. 3507 and 3508: Pub. L. 111–207, § 3(a), adds both. GPO's file ends subsection (a) inside section
    # 3507, and the site's text of the provision is those words alone; the Act's whole section has the rest.
    opening = "(a) In General.—Chapter 35 of title 46, United States Code, is amended by adding at the end the following:"
    cut = f"{opening}“§ 3507. Passenger vessel security“(a) Vessel Design.—Each vessel shall comply with the following:“(i) a guide;"
    whole_text = (
        f"SEC. 3. CRUISE VESSEL SECURITY. {cut}“(ii) a log book under section 3508.“(l) Definitions.—In this section:"
        "“§ 3508. Crime scene preservation training“(a) In General.—The Secretary shall develop training standards.”."
        " (b) Clerical Amendment.—The table of contents is amended."
    )
    provision = {"identifier": "/us/pl/111/207/s3/a", "found": True, "xml": f"<subsection {USLM}>{cut}</subsection>"}
    held = {"/us/pl/111/207/s3/a": _section("/us/pl/111/207/s3", whole_text, provision=provision)}

    def read(number, *, credit="(Added Pub. L. 111–207, § 3(a), July 27, 2010, 124 Stat. 2244.)", held=held):
        refs = (Reference("/us/pl/111/207/s3/a", "Pub. L. 111–207, § 3(a)"),)
        apparatus = Apparatus(credit=credit, credit_refs=refs, notes=())
        (text,) = _sources(apparatus, _Statutes(held), [], number=number, title="46")[0].texts
        return text

    text = read("3507")
    assert (text.label, text.served) == ("Pub. L. 111–207, § 3(a), the section it sets out as section 3507", "/us/pl/111/207/s3")
    assert text.text == (
        f"{opening} “§ 3507. Passenger vessel security“(a) Vessel Design.—Each vessel shall comply with the following:"
        "“(i) a guide;“(ii) a log book under section 3508.“(l) Definitions.—In this section:"
    )
    text = read("3508")
    assert text.label == "Pub. L. 111–207, § 3(a), the section it sets out as section 3508"
    assert text.text.startswith(f"{opening} “§ 3508. Crime scene preservation training") and text.text.endswith("is amended.")
    # A provision whose quotation is closed and prints the section is the provision.
    closed = cut + "”."
    whole = held | {"/us/pl/111/207/s3/a": _section("/us/pl/111/207/s3", whole_text, provision=provision | {"xml": f"<subsection {USLM}>{closed}</subsection>"})}
    assert read("3507", held=whole).label == "Pub. L. 111–207, § 3(a)"
    # A number the whole section does not mark as a quoted section: the provision.
    assert read("3509").label == "Pub. L. 111–207, § 3(a)"


def test_the_code_site_says_which_titles_are_enacted_as_positive_law():
    titles = [
        {"num": "5", "name": "GOVERNMENT ORGANIZATION AND EMPLOYEES", "is_positive_law": True},
        {"num": "5a", "name": "Title 5 Appendix", "is_positive_law": False},
        {"num": "20", "name": "EDUCATION", "is_positive_law": False},
    ]
    site = _Statutes({CODE_API + "/titles": titles})
    assert [_positive_law(title, site) for title in ("5", "5a", "20", "99")] == [True, False, False, False]
    with pytest.raises(CollectError, match="answered 404 for its list of titles"):
        _positive_law("5", _Statutes({}))


def test_a_law_cited_twice_without_a_section_has_one_text():
    whole = {"served_identifier": "/us/pl/104/208", "resolution": "exact", "level": "law", "law": LAW}
    site = _Statutes(OMNIBUS | {"/us/pl/104/208": whole})
    apparatus = Apparatus(
        credit="(Pub. L. 104–208, div. C, title III.)",
        credit_refs=(CREDIT,),
        notes=(_note("amendments", "1996—Pub. L. 104–208 amended section generally.", ("/us/pl/104/208", "Pub. L. 104–208")),),
    )
    law = _sources(apparatus, site, [])[0]
    assert [(t.href, t.kind) for t in law.texts] == [("/us/pl/104/208/dC/tIII", "none")]


#: Pub. L. 106–398 as the site has it: two sections of its own, and the bill
#: section 1 enacts, which the site holds under addresses it does not serve.
NDAA = {"identifier": "/us/pl/106/398", "aliases": ["/us/pl/106/398"], "source": {"package": "STATUTE-114"}}
EEOICPA = "/us/pl/106/398/s1/dC/tXXXVI/s3602"
ENACTING = {
    "served_identifier": "/us/pl/106/398/s1",
    "resolution": "prefix",
    "level": "section",
    "law": NDAA,
    "text": "SECTION 1. The provisions of H.R. 5408 of the 106th Congress are hereby enacted into law.",
    "occurrences": 1,
    "provision": {"identifier": EEOICPA, "found": False},
}
BRACKETED = "Pub. L. 106–398, § 1 [div. C, title XXXVI, § 3602]"
BRACKETED_CREDIT = f"({BRACKETED}, Oct. 30, 2000, 114 Stat. 1654, 1654A–495.)"
BRACKETED_REFS = (Reference(EEOICPA, BRACKETED), Reference("/us/stat/114/1654", "114 Stat. 1654"))


def _printed_page(law, text, *units, runs_on=None):
    """A page as the site answers for it: what it prints of one law, the
    section the top of the page is in, and the units on it, that section
    first."""
    on_page = [runs_on, *units] if runs_on else units
    listed = [{"identifier": i, "level": "section", "num": i.rsplit("/s", 1)[-1], "is_section": True} for i in on_page]
    return {"documents": [{"identifier": law, "unit_on_page": runs_on, "units": listed, "text": text}]}


def test_a_reference_says_which_provision_of_a_set_out_act_it_names():
    def read(href, text):
        return _set_out_provision(Reference(href, text), law_of(href))

    assert read(EEOICPA, BRACKETED) == ("/us/pl/106/398/s1", "dC/tXXXVI/s3602")
    assert read(
        "/us/pl/105/277/dA/s101/f/tVIII/s405/b", "Pub. L. 105–277, div. A, § 101(f) [title VIII, § 405(b)]"
    ) == ("/us/pl/105/277/dA/s101/f", "tVIII/s405/b")
    assert read("/us/pl/98/473/tI/s101/c/tI", "Pub. L. 98–473, title I, § 101(c) [title I]") == (
        "/us/pl/98/473/tI/s101/c",
        "tI",
    )
    # A designation the editors supply, and a division they name, set out no Act.
    assert read("/us/pl/102/488/s2/s1", "Pub. L. 102–488, § 2[(1)]") is None
    assert read("/us/pl/110/417/dA/tIII/s317", "Pub. L. 110–417, [div. A], title III, § 317") is None
    assert read("/us/pl/104/208/dC/tIII/s306/a/1", "Pub. L. 104–208, div. C, title III, § 306(a)(1)") is None


def test_the_credit_says_which_pages_it_prints_for_each_law():
    assert _read_credit(BRACKETED_CREDIT, BRACKETED_REFS).pages == {EEOICPA: (("114", "1654"), ("114", "1654A–495"))}
    twice = (
        "(Pub. L. 95–625, title XI, § 1102, Nov. 10, 1978, 92 Stat. 3545; Pub. L. 99–500, § 101(h) [title I, § 116(a)], "
        "Oct. 18, 1986, 100 Stat. 1783–242, 1783–266, and Pub. L. 99–591, § 101(h) [title I, § 116(a)], Oct. 30, 1986, "
        "100 Stat. 3341–242, 3341–266; Pub. L. 99–590, title X, § 1001, Oct. 30, 1986, 100 Stat. 3339.)"
    )
    refs = (
        Reference("/us/pl/95/625/tXI/s1102", "Pub. L. 95–625, title XI, § 1102"),
        Reference("/us/stat/92/3545", "92 Stat. 3545"),
        Reference("/us/pl/99/500/s101/h/tI/s116/a", "Pub. L. 99–500, § 101(h) [title I, § 116(a)]"),
        Reference("/us/stat/100/1783-242", "100 Stat. 1783–242"),
        Reference("/us/pl/99/591/s101/h/tI/s116/a", "Pub. L. 99–591, § 101(h) [title I, § 116(a)]"),
        Reference("/us/stat/100/3341-242", "100 Stat. 3341–242"),
        Reference("/us/pl/99/590/tX/s1001", "Pub. L. 99–590, title X, § 1001"),
        Reference("/us/stat/100/3339", "100 Stat. 3339"),
    )
    assert _read_credit(twice, refs).pages == {
        "/us/pl/95/625/tXI/s1102": (("92", "3545"),),
        "/us/pl/99/500/s101/h/tI/s116/a": (("100", "1783–242"), ("100", "1783–266")),
        "/us/pl/99/591/s101/h/tI/s116/a": (("100", "3341–242"), ("100", "3341–266")),
        "/us/pl/99/590/tX/s1001": (("100", "3339"),),
    }


def test_a_provision_of_an_act_the_law_enacts_by_reference_is_read_from_the_page_the_credit_cites():
    unit = "/us/stat/114/1654A–1/dC/tXXXVI/s3602"
    site = _Statutes(
        {
            EEOICPA: ENACTING,
            "/us/stat/114/1654a–495": _printed_page(
                "/us/pl/106/398",
                "SEC. 3601. SHORT TITLE. This title may be cited as the “Energy Employees Occupational Illness "
                "Compensation Program Act of 2000”. SEC. 3602. FINDINGS; SENSE OF CONGRESS. (a) Findings.— The "
                "Congress finds the following: (1) Since World War II,",
                "/us/stat/114/1654A–1/dC/tXXXVI/s3601",
                unit,
            ),
            # The section runs on to the next page, where section 3611 begins.
            "/us/stat/114/1654a–496": _printed_page(
                "/us/pl/106/398",
                "Federal nuclear activities have been recognized as ultra-hazardous. “Sec. 9. A quoted section.” "
                "SEC. 3611. ESTABLISHMENT OF PROGRAM. (a) Program Established.—",
                "/us/stat/114/1654A–1/dC/tXXXVI/s3611",
                runs_on=unit,
            ),
        }
    )
    apparatus = Apparatus(credit=BRACKETED_CREDIT, credit_refs=BRACKETED_REFS, notes=())
    text = _sources(apparatus, site, [])[0].texts[0]
    assert (text.href, text.served, text.kind) == (EEOICPA, unit, "ocr")
    assert text.label == f"{BRACKETED} (114 Stat. 1654A–495)"
    assert text.text == (
        "SEC. 3602. FINDINGS; SENSE OF CONGRESS. (a) Findings.— The Congress finds the following: (1) Since World "
        "War II, Federal nuclear activities have been recognized as ultra-hazardous. “Sec. 9. A quoted section.”"
    )
    # The page the law begins on is not read: the last page the credit prints has the section.
    assert site.asked == [EEOICPA, "/us/stat/114/1654a–495", "/us/stat/114/1654a–496"]


def test_a_set_out_section_that_runs_on_from_the_page_before_is_read_back_to_its_number():
    law = {"identifier": "/us/pl/105/277", "source": {"package": "STATUTE-112"}}
    href = "/us/pl/105/277/dA/s101/f/tVIII/s405/b"
    said = "Pub. L. 105–277, div. A, § 101(f) [title VIII, § 405(b)]"
    unit = "/us/pl/105/277/dA/tVIII/stIV/s405"
    site = _Statutes(
        {
            # The site has no address for the sixth Act section 101 sets out, and answers with section 101.
            href: _section("/us/pl/105/277/dA/s101", "Sec. 101. (a) For programs", resolution="prefix") | {"law": law},
            "/us/stat/112/2681–417": _printed_page(
                "/us/pl/105/277", "SEC. 404. ADULT EDUCATION. Amended. SEC. 405. CONFORMING AMENDMENTS. (a) References.—", unit
            ),
            "/us/stat/112/2681–418": _printed_page(
                "/us/pl/105/277",
                "(b) Section 103 of Public Law 95–250 is amended. SEC. 406. EFFECTIVE DATE.",
                "/us/pl/105/277/dA/tVIII/stIV/s406",
                runs_on=unit,
            ),
        }
    )
    credit = f"({said}, Oct. 21, 1998, 112 Stat. 2681–337, 2681–418.)"
    refs = (Reference(href, said), Reference("/us/stat/112/2681-337", "112 Stat. 2681–337"))
    text = _sources(Apparatus(credit=credit, credit_refs=refs, notes=()), site, [])[0].texts[0]
    assert text.served == unit and text.label == f"{said} (112 Stat. 2681–418)"
    assert text.text == (
        "SEC. 405. CONFORMING AMENDMENTS. (a) References.— (b) Section 103 of Public Law 95–250 is amended."
    )


def test_a_note_s_reference_to_a_set_out_provision_takes_the_pages_of_the_credit_s():
    law = {"identifier": "/us/pl/105/277", "source": {"package": "STATUTE-112"}}
    outer = _section("/us/pl/105/277/dA/s101", "Sec. 101. (a) For programs", resolution="prefix") | {"law": law}
    in_credit = Reference("/us/pl/105/277/dA/s101/f/tVIII/s405/b", "Pub. L. 105–277, div. A, § 101(f) [title VIII, § 405(b)]")
    in_note = Reference("/us/pl/105/277/s101/f/tVIII/s405/b/1", "Pub. L. 105–277, § 101(f) [title VIII, § 405(b)(1)]")
    site = _Statutes(
        {
            in_credit.href: outer,
            in_note.href: outer,
            "/us/stat/112/2681–417": _printed_page(
                "/us/pl/105/277", "SEC. 405. CONFORMING AMENDMENTS. (b) Amended.", "/us/pl/105/277/dA/tVIII/stIV/s405"
            ),
        }
    )
    apparatus = Apparatus(
        credit=f"({in_credit.text}, Oct. 21, 1998, 112 Stat. 2681–337, 2681–417.)",
        credit_refs=(in_credit, Reference("/us/stat/112/2681-337", "112 Stat. 2681–337")),
        notes=(_note("amendments", "1998—Subsec. (a). Pub. L. 105–277, § 101(f) [title VIII, § 405(b)(1)], struck out second sentence.", astuple(in_note)),),
    )
    # One text for the two references: the same section, read from the same page.
    texts = _sources(apparatus, site, [])[0].texts
    assert [(t.href, t.text) for t in texts] == [(in_credit.href, "SEC. 405. CONFORMING AMENDMENTS. (b) Amended.")]


def test_a_set_out_provision_with_no_section_of_its_own_is_the_page_the_credit_cites_as_printed():
    law = {"identifier": "/us/pl/98/473", "source": {"package": "STATUTE-98"}}
    href = "/us/pl/98/473/tI/s101/c/tI/s100"
    said = "Pub. L. 98–473, title I, § 101(c) [title I, § 100]"
    held = {
        href: {"served_identifier": "/us/pl/98/473/tI/s101/c/tI", "resolution": "prefix", "level": "title", "law": law},
        "/us/stat/98/1848": _printed_page("/us/pl/98/473", "funds appropriated to the Bureau of Indian Affairs may be used"),
    }
    refs = (Reference(href, said), Reference("/us/stat/98/1837", "98 Stat. 1837"))

    def read(credit, notes=()):
        warnings = []
        return _sources(Apparatus(credit=credit, credit_refs=refs, notes=notes), _Statutes(held), warnings)[0].texts[0], warnings

    text, _ = read(f"({said}, Oct. 12, 1984, 98 Stat. 1837, 1848.)")
    assert (text.kind, text.served) == ("ocr", None)
    assert text.label == f"{said} (98 Stat. 1848, the page as printed)"
    assert text.text == "funds appropriated to the Bureau of Indian Affairs may be used"
    # One page alone is the page the law begins on, and is not the provision's.
    text, warnings = read(f"({said}, Oct. 12, 1984, 98 Stat. 1837.)")
    assert (text.kind, text.why) == ("none", "in an Act the law sets out, and the pages the credit cites do not show it")
    assert warnings == ["/us/pl/98/473: no statute text (in an Act the law sets out, and the pages the credit cites do not show it)"]


def test_a_provision_the_code_renumbers_in_brackets_is_read_under_the_act_s_number():
    from provenance.collect import _enacted_at

    renumbered = Reference("/us/pl/102/488/s2/4/s3", "Pub. L. 102–488, § 2(4)[(3)]")
    assert _enacted_at(renumbered) == "/us/pl/102/488/s2/4"
    assert _enacted_at(Reference("/us/pl/102/488/s2/s1", "Pub. L. 102–488, § 2[(1)]")) == "/us/pl/102/488/s2"
    # A target that does not end with the bracket's number is the provision's own.
    for href, text in (
        ("/us/pl/97/304/s5", "Pub. L. 97–304, § 5[(a)]"),
        ("/us/pl/101/380/tIV/s4201/c", "Pub. L. 101–380, title IV, § 4201(c)[(d)]"),
        ("/us/pl/106/398/s1/dC/tXXXVI/s3602", "Pub. L. 106–398, § 1 [div. C, title XXXVI, § 3602]"),
        ("/us/pl/92/318/tIX/s901", "Pub. L. 92–318, title IX, § 901"),
    ):
        assert _enacted_at(Reference(href, text)) == href

    asked = []

    class Site:
        offline = False

        def get(self, url):
            asked.append(url)
            body = {
                "law": {"identifier": "/us/pl/102/488"},
                "level": "section",
                "resolution": "exact",
                "served_identifier": "/us/pl/102/488/s2",
                "provision": {"found": True, "identifier": "/us/pl/102/488/s2/4", "xml": "<paragraph>(4) At the end of section 6 insert “For fiscal years after fiscal year 1991”.</paragraph>"},
                "provenance": {"source": "STATUTE-106.xml"},
            }
            return Response(url, 200, body, cached=False)

    from provenance.collect import _statute_text

    text, _ = _statute_text(renumbered, "/us/pl/102/488", [], Site())
    assert asked == ["https://statutes.linkedlegislation.org/api/v1/us/pl/102/488/s2/4"]
    assert text.label == "Pub. L. 102–488, § 2(4)[(3)]" and text.text.startswith("(4) At the end of section 6 insert")


def test_a_set_out_provision_the_site_holds_at_its_own_address_is_read_there():
    law = {"identifier": "/us/pl/99/591", "source": {"package": "STATUTE-100"}}
    href = "/us/pl/99/591/s101/h/tI/s116/a"
    said = "Pub. L. 99–591, § 101(h) [title I, § 116(a)]"
    provision = {"identifier": href, "found": True, "xml": "<subsection>(a) Section 1102(a) is amended.</subsection>"}
    site = _Statutes({href: _section("/us/pl/99/591/s101/h/tI/s116", "Sec. 116. (a) Section 1102(a)", provision=provision) | {"law": law}})
    refs = (Reference(href, said), Reference("/us/stat/100/3341-242", "100 Stat. 3341–242"))
    text = _sources(Apparatus(credit=f"({said}, Oct. 30, 1986, 100 Stat. 3341–242, 3341–266.)", credit_refs=refs, notes=()), site, [])[0].texts[0]
    assert (text.served, text.label, text.text) == (href, said, "(a) Section 1102(a) is amended.")
    assert site.asked == [href]


#: Pub. L. 99–499 as the site has it: no law, and its Statute Compilation.
COMPILED = "/us/sComp/99/499"
UNLOADED = {"congress": 99, "number": 499, "identifier": "/us/pl/99/499", "loaded": False}
SARA = "Superfund Amendments and Reauthorization Act of 1986"
COMPILATION = {
    COMPILED: {
        "served_identifier": COMPILED,
        "resolution": "exact",
        "level": "compilation",
        "view": "compiled",
        "law": UNLOADED,
        "currency": {"kind": "compiled", "current_through": {"pl": "116-92", "enacted": "2019-12-20"}},
        "compilation": {"short_titles": [SARA, "Emergency Planning and Community Right-To-Know Act of 1986"]},
        "children": [
            {"identifier": f"{COMPILED}/s1", "is_section": True},
            {"identifier": f"{COMPILED}/tIII", "is_section": False},
        ],
    },
    f"{COMPILED}/s1": {"text": f"SECTION 1. SHORT TITLE AND TABLE OF CONTENTS. This Act may be cited as the “{SARA}”."},
    # Subtitle A stands between the title and the section.
    f"{COMPILED}/tIII/s301": {"served_identifier": f"{COMPILED}/tIII", "resolution": "prefix", "level": "title", "law": UNLOADED},
    f"{COMPILED}/s301": {
        "served_identifier": f"{COMPILED}/tIII/stA/s301",
        "resolution": "section_number",
        "level": "section",
        "law": UNLOADED,
        "text": "SEC. 301. ESTABLISHMENT OF STATE COMMISSIONS. (a) Not later than six months after the date of the "
        "enactment of this title, the Governor of each State shall appoint a State emergency response commission.",
        "occurrences": 1,
        "provision": None,
    },
}
EPCRA_CREDIT = "(Pub. L. 99–499, title III, § 301, Oct. 17, 1986, 100 Stat. 1729.)"
EPCRA_REFS = (
    Reference("/us/pl/99/499/tIII/s301", "Pub. L. 99–499, title III, § 301"),
    Reference("/us/stat/100/1729", "100 Stat. 1729"),
)


#: The site's record at `/us/pl/85/177`: an Act of 1958 on page 177 of volume 72.
RICE = {"identifier": "/us/pl/85/177", "enacted": "1958-06-04", "citation": "72 Stat. 177", "short_titles": []}
IAEA_CREDIT = "(Pub. L. 85–177, § 2, Aug. 28, 1957, 71 Stat. 453; Pub. L. 96–465, title II, § 2206(a)(7)(A), Oct. 17, 1980, 94 Stat. 2161.)"
IAEA_REFS = (
    Reference("/us/pl/85/177/s2", "Pub. L. 85–177, § 2"),
    Reference("/us/stat/71/453", "71 Stat. 453"),
    Reference("/us/pl/96/465/tII/s2206/a/7/A", "Pub. L. 96–465, title II, § 2206(a)(7)(A)"),
    Reference("/us/stat/94/2161", "94 Stat. 2161"),
)


def test_a_record_in_another_volume_than_the_credit_cites_is_another_laws():
    apparatus = Apparatus(credit=IAEA_CREDIT, credit_refs=IAEA_REFS, notes=())
    held = {
        "/us/pl/85/177/s2": {
            "served_identifier": "/us/pl/85/177/s2",
            "resolution": "exact",
            "level": "section",
            "law": RICE,
            "text": "Sec. 2. (a) Section 353 (b) of the Agricultural Adjustment Act of 1938, as amended, is further amended.",
            "provenance": {"text": "ocr"},
        },
        "/us/pl/85/177": {"served_identifier": "/us/pl/85/177", "level": "law", "law": RICE, "children": []},
    }
    site = _Statutes(held)
    warnings: list[str] = []
    law = _sources(apparatus, site, warnings)[0]
    why = "the Statutes at Large site holds the law of 72 Stat. 177 as Pub. L. 85–177, and the credit cites 71 Stat. 453"
    # Nothing of the record is the law's: no text, the credit's date, no page, no name.
    assert [(t.href, t.kind, t.text, t.why) for t in law.texts] == [("/us/pl/85/177", "none", "", why)]
    assert (law.id, law.href, law.enacted, law.stat, law.title, law.name) == (
        "pl-85-177", "/us/pl/85/177", "1957-08-28", None, None, None,
    )  # fmt: skip
    assert f"/us/pl/85/177: no statute text ({why})" in warnings
    # No compilation is asked for under the law's numbers.
    assert "/us/sComp/85/177" not in site.asked and quote(STATUTES_API, "/us/sComp/85/177") not in site.asked

    # A record in the volume the credit cites is the law's, whatever its first page.
    same = RICE | {"enacted": "1957-08-28", "citation": "71 Stat. 453"}
    kept = _sources(apparatus, _Statutes({key: answer | {"law": same} for key, answer in held.items()}), [])[0]
    assert (kept.enacted, kept.stat, [t.kind for t in kept.texts]) == ("1957-08-28", "71 Stat. 453", ["ocr"])
    # A record without a citation, and a law the credit prints no page for, are read as before.
    bare = RICE | {"citation": None}
    assert _sources(apparatus, _Statutes({key: answer | {"law": bare} for key, answer in held.items()}), [])[0].enacted == "1958-06-04"
    pageless = Apparatus(credit=IAEA_CREDIT, credit_refs=(IAEA_REFS[0], *IAEA_REFS[2:]), notes=())
    assert _sources(pageless, _Statutes(held), [])[0].enacted == "1958-06-04"


def test_a_law_the_site_does_not_hold_is_read_from_its_statute_compilation():
    apparatus = Apparatus(credit=EPCRA_CREDIT, credit_refs=EPCRA_REFS, notes=())
    site = _Statutes(COMPILATION)
    warnings: list[str] = []
    law = _sources(apparatus, site, warnings)[0]
    assert warnings == []
    [text] = law.texts
    # The text keeps the address the Code cites it by, and says where it was read and through which law.
    assert (text.href, text.served, text.kind) == ("/us/pl/99/499/tIII/s301", f"{COMPILED}/tIII/stA/s301", "compiled")
    assert text.label == "Pub. L. 99–499, title III, § 301, as compiled with amendments through Pub. L. 116–92"
    assert text.text.startswith("SEC. 301. ESTABLISHMENT OF STATE COMMISSIONS.")
    # The law keeps its own address. Its date is the credit's, and its name the one the compilation's first section gives.
    assert (law.id, law.href, law.enacted, law.title, law.name, law.stat) == (
        "pl-99-499", "/us/pl/99/499", "1986-10-17", SARA, SARA, None,
    )  # fmt: skip
    # The law is asked for first, and the compilation where the site answers 404.
    assert site.asked[0] == quote(STATUTES_API, "/us/pl/99/499/tIII/s301")
    assert site.asked[1:4] == [COMPILED, f"{COMPILED}/tIII/s301", f"{COMPILED}/s301"]

    # No compilation: no text, and the date is still the credit's.
    warnings = []
    bare = _sources(apparatus, _Statutes({}), warnings)[0]
    assert [(t.kind, t.why) for t in bare.texts] == [("none", "the Statutes at Large site answered 404")]
    assert (bare.enacted, bare.title, bare.name) == ("1986-10-17", None, None)
    assert warnings == ["/us/pl/99/499: no statute text (the Statutes at Large site answered 404)"]
    # A compilation under the same numbers that names another law as its own is not read.
    other = COMPILATION | {COMPILED: COMPILATION[COMPILED] | {"law": {"identifier": "/us/act/1986-10-17/ch499"}}}
    assert [t.kind for t in _sources(apparatus, _Statutes(other), [])[0].texts] == ["none"]
    # A compilation without the provision gives no text, and still the law's name.
    without = {key: COMPILATION[key] for key in (COMPILED, f"{COMPILED}/s1")}
    unread = _sources(apparatus, _Statutes(without), [])[0]
    assert ([t.kind for t in unread.texts], unread.name) == (["none"], SARA)
    assert act_name("/us/pl/99/499", _Statutes(COMPILATION)) == SARA
    # A law the site holds is not read from a compilation of it.
    held = COMPILATION | {COMPILED: COMPILATION[COMPILED] | {"law": UNLOADED | {"loaded": True}}}
    assert [t.kind for t in _sources(apparatus, _Statutes(held), [])[0].texts] == ["none"]


def test_a_layer_says_a_law_read_from_a_compilation_has_no_text_as_enacted(packet, answer):
    from dataclasses import replace

    first = packet.sources[0]
    compiled = tuple(replace(text, kind="compiled") for text in first.texts if text.kind != "none")
    assert compiled
    changed = replace(packet, sources=(replace(first, texts=compiled), *packet.sources[1:]))
    request = attribute.render(changed)
    assert f"pl-92-318 | {compiled[0].label} | compiled" in request
    built = check.build(changed, answer, built={"prompt": "hand", "model": "none"})
    assert built.faults == []
    assert built.layer["sources"][0]["text"] == "none"
    layer_format.validate(built.layer)


def test_the_date_the_credit_prints_for_a_law():
    credit = (
        "(Pub. L. 96–510, title I, § 126, as added Pub. L. 99–499, title I, § 126(a), Oct. 17, 1986, 100 Stat. 1690; "
        "amended Pub. L. 101–508, title VI, § 6301, Nov. 5, 1990, 104 Stat. 1388–319.)"
    )

    def printed(href, text):
        return _credit_date(credit, [Reference(href, text)])

    assert printed("/us/pl/99/499/tI/s126/a", "Pub. L. 99–499, title I, § 126(a)") == "1986-10-17"
    assert printed("/us/pl/101/508/tVI/s6301", "Pub. L. 101–508, title VI, § 6301") == "1990-11-05"
    # The date after "as added" is the adding law's.
    assert printed("/us/pl/96/510/tI/s126", "Pub. L. 96–510, title I, § 126") is None
    assert printed("/us/pl/100/1", "Pub. L. 100–1") is None


def _naming(law, sections):
    """The site as far as a law's name goes: the law's and each part's list of
    children, in the order the sections are given, and each section's text."""
    held = {}
    for identifier, text in sections.items():
        held[identifier] = {"text": text}
        steps = identifier[len(law) + 1 :].split("/")
        for depth in range(len(steps)):
            above = "/".join([law, *steps[:depth]])
            child = "/".join([law, *steps[: depth + 1]])
            listed = held.setdefault(above, {"children": []})["children"]
            if child not in [entry["identifier"] for entry in listed]:
                listed.append({"identifier": child, "is_section": depth == len(steps) - 1})
    return _Statutes(held)


def test_a_law_s_name_is_the_short_title_it_gives_itself():
    law = "/us/pl/93/112"
    site = _naming(
        law,
        {
            f"{law}/s1": "That this Act, with the following table of contents, may be cited as the "
            "“Rehabilitation Act of 1973”: TABLE OF CONTENTS",
        },
    )
    # The site lists the title with what follows its closing quotation mark.
    assert _act_name(law, ["Rehabilitation Act of 1973”:"], site) == "Rehabilitation Act of 1973"

    # The first listed title is a title's own, and the Act names itself in its last section.
    law = "/us/pl/102/392"
    listed = ["Congressional Operations Appropriations Act, 1993", "Legislative Branch Appropriations Act, 1993"]
    site = _naming(
        law,
        {
            f"{law}/tI/s117": "Sec. 117. This title may be cited as the “Congressional Operations Appropriations Act, 1993”.",
            f"{law}/tIII/s325": "Sec. 325. This Act may be cited as the “Legislative Branch Appropriations Act, 1993”.",
        },
    )
    assert _act_name(law, listed, site) == "Legislative Branch Appropriations Act, 1993"

    # A second name the sentence gives is not taken for the first.
    law = "/us/pl/114/94"
    site = _naming(
        law,
        {f"{law}/s1": "(a) Short Title.— this Act may be cited as the “Fixing America’s Surface Transportation Act” or the “FAST Act”."},
    )
    assert _act_name(law, ["Fixing America’s Surface Transportation Act” or the", "FAST Act"], site) == (
        "Fixing America’s Surface Transportation Act"
    )


LISTED = "Medical Library Assistance Extension Act of 1970"


@pytest.mark.parametrize(
    "sentence, name",
    [
        (f"SHORT TITLE Section 1. This Art may be cited as I he “{LISTED}”.", LISTED),
        (f"That, this Act may be cited as the “{LISTED}”.", LISTED),
        (f"making appropriations (this Act may be cited as the “{LISTED}”) for", LISTED),
        (f"That this Act with the following table of contents may be cited as the “{LISTED}”:", LISTED),
        (f"Sec. 9. This joint resolution may be cited as the “{LISTED}”.", LISTED),
        (f"That this Act shall be known as the “{LISTED}”.", LISTED),
        (f"SECTION 1. SHORT TITLE. This Act may be known as the “{LISTED}“.", LISTED),
        (f"This Act shall be known and may be cited as the ‘{LISTED}’.", LISTED),
        (f"short title Section 1. This Act may lie cited as the “{LISTED}”.", LISTED),
        (f"That this Act be cited as the “{LISTED}”.", LISTED),
        (f"That titles II through VII of this Act may be cited as the “{LISTED}”.", None),
        # A listed title is found without its quotation marks.
        (f"This Act may be cited as the {LISTED}.", LISTED),
        # A name the site does not list is read from between the sentence's quotation marks.
        (f"This Act may be cited as the “{LISTED} Amendments”.", f"{LISTED} Amendments"),
        (
            "(a) Short Title.— This Act may be cited as the “Pension Protection Act of 2006”. (b) Table of Contents.—",
            "Pension Protection Act of 2006",
        ),
        ("This Act may be cited as the Naval Appropriation Act, 1946.", None),
        (f"Sec. 101. This title may be cited as the “{LISTED}”.", None),
        (f"Title I of this Act may be cited as the “{LISTED}”.", None),
        (
            "The Act of August 29, 1935, as in force prior to the date of the enactment of this Act, "
            f"may be cited as the “{LISTED}”.",
            None,
        ),
    ],
)
def test_the_sentence_in_which_an_act_names_itself(sentence, name):
    law = "/us/pl/91/212"
    assert _act_name(law, [LISTED], _naming(law, {f"{law}/s1": sentence})) == name


def test_a_law_that_names_only_its_parts_has_no_name():
    law = "/us/pl/104/208"
    listed = ["Child Pornography Prevention Act of 1996", "Department of Justice Appropriations Act, 1997"]
    inside = {
        f"{law}/dA/tI/s121": "Sec. 121. This Act may be cited as the “Child Pornography Prevention Act of 1996”.",
        f"{law}/dA/tI/s122": "This Act may be cited as the “Department of Justice Appropriations Act, 1997”.",
    }
    site = _naming(law, inside)
    assert _act_name(law, listed, site) is None
    # A section inside a division is not read: `This Act` there is the Act the division sets out.
    assert set(site.asked) == {law}

    # A law the site lists no short title for is not read.
    site = _naming(law, inside)
    assert _act_name(law, [], site) is None
    assert site.asked == []

    # The last section is read where the first names nothing, and a law of one section is read once.
    law = "/us/pl/101/508"
    site = _naming(law, {f"{law}/tI/s1": "Sec. 1. This title may be cited as the “Part Act”."})
    assert _act_name(law, ["Part Act"], site) is None
    assert site.asked == [law, f"{law}/tI", f"{law}/tI/s1", law, f"{law}/tI"]

    # The last section is not read where the first names the law.
    site = _naming(law, {f"{law}/s1": "This Act may be cited as the “Whole Act”.", f"{law}/s2": "Sec. 2. Effective date."})
    assert _act_name(law, ["Whole Act"], site) == "Whole Act"
    assert site.asked == [law, f"{law}/s1"]

    # A sentence in the body of a section names an Act the section sets out.
    law = "/us/pl/98/473"
    set_out = "This Act may be cited as the “Department of the Interior and Related Agencies Appropriations Act, 1985”."
    body = "Sec. 101. (a) Such sums as may be necessary. " * 10
    listed = ["Department of the Interior and Related Agencies Appropriations Act, 1985"]
    site = _naming(law, {f"{law}/tI/s101": f"{body}{set_out} (d) Such amounts.", f"{law}/tIV/s401": f"Sec. 401. {set_out} (b) For."})
    assert _act_name(law, listed, site) is None
    # The name that ends a law's first section or its last is the law's.
    for sections in ({f"{law}/s1": body + set_out}, {f"{law}/s1": body, f"{law}/s2": body + set_out}):
        assert _act_name(law, listed, _naming(law, sections)) == listed[0]

    # A section more than `NAME_DEPTH` levels below the law is not reached.
    deep = f"{law}/tI/stA/ch1/sch2/s1"
    site = _naming(law, {deep: "This Act may be cited as the “Whole Act”."})
    assert _act_name(law, ["Whole Act"], site) is None
    assert deep not in site.asked


def test_a_layer_has_the_law_s_name_and_a_request_the_first_listed_title(packet, answer):
    """The request prints the first short title the site lists, as it did, so
    a stored answer is still read; the layer's `title` is the law's name."""
    from dataclasses import replace

    first = packet.sources[0]
    assert (first.title, first.name) == ("Education Amendments of 1972", "Education Amendments of 1972")
    unnamed = replace(packet, sources=(replace(first, title="A Part's Act of 1972", name=None), *packet.sources[1:]))
    assert "pl-92-318 | Pub. L. 92–318 | 1972-06-23 | A Part's Act of 1972 | in the credit" in attribute.render(unnamed)
    built = check.build(unnamed, answer, built={"prompt": "hand", "model": "none"})
    assert built.faults == []
    assert "title" not in built.layer["sources"][0]
    assert built.layer["sources"][2]["title"] == "Education Amendments of 1976"


def test_the_packet_for_section_1681(packet):
    assert packet.identifier == "/us/usc/t20/s1681"
    assert packet.citation == "20 U.S.C. 1681"
    assert packet.content_hash == "c89cfff4912f8a90c039c46e62bef549aaaa8f937c13ffef1c03f1e828b2e8a9"
    assert [s.id for s in packet.sources] == [
        "pl-92-318", "pl-93-568", "pl-94-482", "pl-96-88", "pl-99-514", EDITORS,
    ]  # fmt: skip
    first = packet.sources[0]
    assert (first.label, first.enacted, first.title) == ("Pub. L. 92–318", "1972-06-23", "Education Amendments of 1972")
    # Volume 86 is a conversion of the scanned page.
    assert {t.kind for s in packet.sources for t in s.texts} == {"ocr"}
    assert first.texts[0].text.startswith("sex discrimination prohibited Sec. 901. (a) No person")
    # A cited subsection is that subsection, without the margin's note.
    assert packet.sources[1].texts[0].text.startswith("(a) Section 901(a) of the Education Amendments of 1972 is amended")
    assert "20 USC 1681" not in packet.sources[1].texts[0].text


def test_notes_that_bear_on_origin_go_in_full_and_the_rest_by_heading(packet):
    full = {note.heading for note in packet.notes if note.full and note.paragraphs}
    assert full == {"References in Text", "Amendments", "Transfer of Functions"}
    assert packet.note_paragraph("N3.3") == "1974—Subsec. (a)(6). Pub. L. 93–568 added par. (6)."
    assert packet.note_paragraph("N3.9") is None
    rendered = attribute.render(packet)
    assert "N3.2 | 1976—Subsec. (a)(6) to (9)." in rendered
    assert "Other notes, by heading only: " in rendered
    assert "Effective Date of 1976 Amendment" in rendered
    assert "shall take effect upon the date of enactment" not in rendered


def test_the_request_is_the_instructions_then_the_packet(packet):
    request = attribute.params(packet)
    assert request["model"] == "claude-opus-5-6"
    assert request["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "{method}" not in request["system"][0]["text"]
    assert request["messages"][0]["content"].startswith("SECTION: 20 U.S.C. 1681. Sex\n")
    assert request["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert batches.digest(request) == batches.digest(attribute.params(packet))


# -------------------------------------------------------------------- check


def test_the_hand_answer_builds_the_golden_layer(packet, answer, golden):
    built = check.build(packet, answer, built={"prompt": "hand", "model": "none"})
    assert built.faults == []
    assert layer_format.canonical(built.layer) == layer_format.canonical(golden)


def test_the_title_16_fixture_is_built_from_its_hand_answer():
    """16 U.S.C. 1241 is a section of the corpus the tests load, so the
    reader's view runs over it in the browser suite. Its layer is what the same
    build makes of the hand answer beside it."""
    name = "t16-s1241"
    section = collect("16 U.S.C. 1241", Fetcher(FIXTURES / "cache", offline=True))
    hand = json.loads((FIXTURES / f"{name}.answer.json").read_text(encoding="utf-8"))
    held = json.loads((FIXTURES / f"{name}.layer.json").read_text(encoding="utf-8"))

    built = check.build(section, hand, built={"prompt": "hand", "model": "none"})

    assert built.faults == []
    assert layer_format.canonical(built.layer) == layer_format.canonical(held)
    stream = parser_for_fragment(section.xml).text_stream(section.xml)
    assert layer_format.validate(held, stream.text) == []
    by_source: dict[str, str] = {}
    for span in held["spans"]:
        if span["k"] in ("amendment", "editorial") and span.get("ref", "").startswith("N"):
            by_source.setdefault(span["s"], span["ref"])
    # Each amending Act's words rest on the paragraph of the Amendments note
    # that names the Act.
    for source, ref in by_source.items():
        label = next(item["label"] for item in held["sources"] if item["id"] == source)
        assert label in held["refs"][ref]["text"]


def test_the_golden_layer_is_the_text_stream_and_nothing_else(packet, golden):
    stream = parser_for_fragment(packet.xml).text_stream(packet.xml)
    assert layer_format.validate(golden, stream.text) == []
    assert layer_format.text_of(golden) == stream.text
    assert golden["text_length"] == utf16_length(stream.text)
    assert [(b["id"], b["o"], b["o"] + b["n"]) for b in golden["blocks"]] == [
        (b.identifier, b.start, b.end) for b in stream.blocks
    ]


def test_the_golden_layer_agrees_with_the_hand_attribution(golden):
    """Character for character, the source of every character is the one the
    Title IX report shades it as. The two runs that differ are "of Education":
    the report shades "Secretary of Education", and the Code's note says that
    "Secretary" was substituted for "Commissioner"."""
    hand = json.loads((FIXTURES / "t20-s1681.hand.json").read_text(encoding="utf-8"))["runs"]

    def characters(pairs):
        return [(ch, source) for source, text in pairs for ch in text if not ch.isspace()]

    by_hand = characters(hand)
    by_layer = characters((span["s"], span["t"]) for span in golden["spans"])
    assert [ch for ch, _ in by_hand] == [ch for ch, _ in by_layer]
    differing = [i for i, (a, b) in enumerate(zip(by_hand, by_layer)) if a != b]
    assert "".join(by_hand[i][0] for i in differing) == "ofEducation" * 2
    assert {(by_hand[i][1], by_layer[i][1]) for i in differing} == {("pl-96-88", "pl-92-318")}


def test_what_the_golden_layer_says(golden):
    spans = golden["spans"]
    assert spans[0] == {"t": "§ 1681.", "s": "ed", "k": "editorial", "b": "form"}
    title_26 = next(span for span in spans if span["t"] == "title 26")
    assert title_26 == {
        "t": "title 26", "s": "ed", "k": "editorial", "b": "note", "ref": "N3.1",
        "orig": "the Internal Revenue Code of 1986",
    }  # fmt: skip
    # The Act says "from the date of enactment of this Act, nor for six years
    # after such date": each date in the Code stands in place of its own words.
    dates = [span["orig"] for span in spans if span["t"] == "June 23, 1972" and "orig" in span]
    assert dates[:2] == ["the date of enactment of this Act", "such date"]
    secretary = [span for span in spans if span["t"] == "Secretary"]
    assert len(secretary) == 2 and secretary[0]["k"] == "editorial-under-law" and secretary[0]["s"] == "pl-96-88"
    assert golden["refs"]["N9.1"]["topic"] == "transferOfFunctions"
    assert golden["refs"]["N3.3"]["text"] == "1974—Subsec. (a)(6). Pub. L. 93–568 added par. (6)."


@pytest.mark.parametrize(
    "change, fault",
    [
        (lambda a: a["bases"].pop(0), "no base is given for the section"),
        (lambda a: a["bases"][2].update(source="pl-1-1"), "'pl-1-1' is not on the list of sources"),
        (lambda a: a["bases"][2].update(at="a/66"), "'a/66' is not a provision of this section"),
        (lambda a: a["bases"][2].update(note="N3.9"), "N3.9 is not a note paragraph of this section"),
        (lambda a: a["bases"][2].update(note=""), "rests on a note and names none"),
        (lambda a: a["bases"][0].update(source="ed"), "a provision cannot have the editors as its base"),
        (lambda a: a["marks"][0].update(within=""), "occurs more than once"),
        (lambda a: a["marks"][6].update(quote="title 27"), "quotation is not in the segment"),
        (lambda a: a["marks"][6].update(seg="S99"), "'S99' is not a segment of this section"),
        (lambda a: a["marks"][6].update(source="pl-99-514"), "an editorial change has source 'pl-99-514'"),
        (lambda a: a["marks"].append(dict(a["marks"][6])), "overlaps another mark"),
        (lambda a: a["errors"].append({"seg": "S1", "quote": "No person", "within": "", "ref": "F1"}), "F1 is not a footnote"),
    ],
)
def test_an_answer_that_does_not_hold_up_builds_nothing(packet, answer, change, fault):
    broken = copy.deepcopy(answer)
    change(broken)
    built = check.build(packet, broken)
    assert built.layer is None
    assert any(fault in line for line in built.faults), built.faults


def test_an_open_mark_names_no_source(packet, answer):
    opened = copy.deepcopy(answer)
    opened["marks"][6].update(kind="open", source="", basis="statute", note="", why="no note gives the source")
    built = check.build(packet, opened)
    assert built.faults == []
    span = next(span for span in built.layer["spans"] if span["t"] == "title 26")
    assert span["s"] is None and span["k"] == "open"


def test_a_noted_error_is_a_second_mark_that_keeps_the_source():
    xml = (
        f'<section {NS} identifier="/us/usc/t0/s1"><num>§ 1.</num><content>as defined in section section '
        f'<ref class="footnoteRef" idref="fn1">1</ref><note type="footnote" id="fn1"><num>1</num> So in original.</note>'
        f" 7801 of this title</content><sourceCredit>(<ref href=\"/us/pl/92/318/s1\">Pub. L. 92–318, § 1</ref>.)</sourceCredit></section>"
    )
    from provenance.collect import Packet, Source

    text = text_of(xml)
    packet = Packet(
        identifier="/us/usc/t0/s1", citation="0 U.S.C. 1", heading="", release="119-1", content_hash="0" * 64,
        status=None, xml=xml, section=text, credit="(Pub. L. 92–318, § 1.)",
        sources=(Source("pl-92-318", "law", "Pub. L. 92–318", href="/us/pl/92/318"), Source(EDITORS, "editors", "Code editors")),
        notes=(),
    )  # fmt: skip
    built = check.build(
        packet,
        {
            "bases": [{"at": ".", "source": "pl-92-318", "basis": "credit", "note": ""}],
            "marks": [],
            "errors": [{"seg": "S1", "quote": "section section", "within": "", "ref": "F1"}],
            "differences": [],
        },
    )
    assert built.faults == []
    assert [(s["t"], s["s"], s.get("sic"), s.get("ref")) for s in built.layer["spans"]] == [
        ("§ 1.", "ed", None, None),
        ("as defined in ", "pl-92-318", None, None),
        ("section section", "pl-92-318", "F1", None),
        (" ", "pl-92-318", None, None),
        ("11 So in original.", "ed", None, "F1"),
        (" 7801 of this title", "pl-92-318", None, None),
    ]
    assert built.layer["refs"] == {"F1": {"kind": "footnote", "text": "1 So in original."}}


def test_the_share_of_attributed_words_found_in_the_statute_text(packet, golden):
    shares = check.statute_match(packet, golden)
    assert set(shares) == {"pl-92-318", "pl-93-568", "pl-94-482"}
    assert all(share > 0.95 for share in shares.values())


# -------------------------------------------------------------------- layer


def test_one_byte_form(golden):
    data = layer_format.canonical(golden)
    assert data == layer_format.canonical(json.loads(data))
    assert data.endswith(b"}\n") and b", " not in data[:200]
    assert layer_format.gzip_bytes(data) == layer_format.gzip_bytes(data)
    assert len(layer_format.gzip_bytes(data)) < 5_000


@pytest.mark.parametrize(
    "change, problem",
    [
        (lambda l: l["spans"][5].update(t=l["spans"][5]["t"] + "x"), "text_length is not the length of the spans"),
        (lambda l: l["spans"][5].update(s="pl-0-0"), "names source 'pl-0-0', which is not listed"),
        (lambda l: l["spans"][5].update(k="amended"), "has kind 'amended'"),
        (lambda l: l["spans"][0].update(ref="N9.9"), "points to 'N9.9', which is not in refs"),
        (lambda l: l["spans"].insert(1, dict(l["spans"][0])), "repeats the span before it"),
        (lambda l: l["blocks"][3].update(n=10**6), "lies outside the text"),
        (lambda l: l.update(format="usc-layer/0"), "format is not 'usc-layer/1'"),
    ],
)
def test_a_layer_that_departs_from_the_format_is_refused(golden, change, problem):
    broken = copy.deepcopy(golden)
    change(broken)
    assert any(problem in line for line in layer_format.validate(broken)), layer_format.validate(broken)


def test_a_layer_is_refused_against_a_different_text(golden):
    assert layer_format.validate(golden, layer_format.text_of(golden) + " ") == [
        "the spans are not the section's text stream"
    ]


# ------------------------------------------------------------------- review


def test_the_review_reads_the_packet_and_the_entries(packet, answer):
    built = check.build(packet, answer)
    request = review.params(packet, built.entries)
    content = request["messages"][0]["content"]
    assert "\nATTRIBUTION\nB1 | base | . | pl-92-318 | credit\n" in content
    assert "M7 | mark | S8 | 'title 26' | ed | editorial | note N3.1 | orig 'the Internal Revenue Code of 1986'" in content
    confirmed = {"verdicts": [{"id": e["id"], "verdict": "confirm", "reason": ""} for e in built.entries], "missed": []}
    assert review.outcome(built.entries, confirmed).passed
    disputed = copy.deepcopy(confirmed)
    disputed["verdicts"][3].update(verdict="dispute", reason="N3.2 says otherwise")
    result = review.outcome(built.entries, disputed)
    assert not result.passed and result.disputed == [{"id": "B4", "reason": "N3.2 says otherwise"}]
    assert not review.outcome(built.entries, {"verdicts": confirmed["verdicts"][1:], "missed": []}).passed
    assert not review.outcome(built.entries, {**confirmed, "missed": [{"seg": "S1"}]}).passed


def test_a_review_request_holds_a_readers_findings_after_the_entries(packet, answer):
    """ADR-0121. Without findings a request is the packet and the entries alone."""
    entries = check.build(packet, answer).entries
    plain = review.params(packet, entries)
    assert review.params(packet, entries, findings=None) == plain
    assert review.params(packet, entries, findings=[]) == plain

    informed = review.params(packet, entries, findings=["N3.2 gives the words.", "The heading is the editors'."])
    content = informed["messages"][0]["content"]
    assert content == plain["messages"][0]["content"] + (
        "\n" + review.FINDINGS + "- N3.2 gives the words.\n- The heading is the editors'.\n"
    )
    assert review.FINDINGS.startswith("A READER'S FINDINGS\n")
    assert {key: value for key, value in informed.items() if key != "messages"} == {
        key: value for key, value in plain.items() if key != "messages"
    }


def test_the_review_is_shown_which_occurrence_a_mark_is_about(packet, answer):
    """"June 23, 1972" is in its segment twice. The answer says which with
    `within`, and the reviewer is given the same."""
    built = check.build(packet, answer)
    content = review.render_entries(built.entries)
    assert (
        "M1 | mark | S3 | 'June 23, 1972' (the occurrence within 'for one year from June 23, 1972') | "
        "ed | editorial | statute | orig 'the date of enactment of this Act'\n"
    ) in content
    assert (
        "M2 | mark | S3 | 'June 23, 1972' (the occurrence within 'nor for six years after June 23, 1972') | "
        "ed | editorial | statute | orig 'such date'\n"
    ) in content
    # A mark whose words occur once has no such note.
    assert "M7 | mark | S8 | 'title 26' | ed |" in content
    # Words their `within` holds more than once are the ones it ends with (ADR-0124).
    letter = {"id": "M9", "type": "mark", "seg": "S3", "quote": "s", "within": "as the Register of Copyrights",
              "source": "ed", "kind": "editorial", "basis": "statute"}  # fmt: skip
    assert "'s' (the occurrence that ends 'as the Register of Copyrights') | " in review.render_entries([letter])
    assert "the occurrence within" in attribute.prompt(review.PROMPT)


def test_a_prompt_names_its_method_and_an_earlier_one_reads_as_it_did():
    first = attribute.prompt("attribute-1")
    second = attribute.prompt(attribute.PROMPT)
    assert attribute.PROMPT == "attribute-5" and review.PROMPT == "review-5"
    assert '"this chapter" or "this subchapter" where the Act says "this title"' in first
    assert "{method" not in first and "{method" not in second
    # The second method marks the word that changed and not the words beside it.
    assert 'the mark is "chapter" and `orig` is "title"' in second
    assert 'the mark is "chapter" and `orig` is "title"' in attribute.prompt(review.PROMPT)
    assert "`ed` is a base only for headings" in second
    assert "The `note` field holds one id" in second
    assert 'the mark is "chapter" and `orig` is "title"' not in first
    # The third method follows a note that lists separate changes over an Act's
    # text that restates the provision, and marks a word of the Code whole.
    earlier = attribute.prompt("attribute-2")
    for sentence in (
        "Where the note for an Act lists separate changes to a provision",
        'the mark is "subchapter" and not "sub"',
        'the mark is "July"',
    ):
        assert sentence in second and sentence in attribute.prompt(review.PROMPT)
        assert sentence not in earlier and sentence not in attribute.prompt("review-2")
    assert "an entry that follows the note is right" in attribute.prompt(review.PROMPT)
    # The fourth method states the points the readers of the earlier sets
    # settled: the runs inside a substitution, digits, a rewritten citation.
    third = attribute.prompt("attribute-3")
    for sentence in (
        "the words that stand in both keep the source they had",
        "A number or a year takes the smallest run of digits that changed",
        "is one run that begins with its first word",
        "is marked with its parentheses",
    ):
        assert sentence in second and sentence in attribute.prompt(review.PROMPT)
        assert sentence not in third and sentence not in attribute.prompt("review-3")
    # It says what statute text read from a compilation is.
    compiled = "`compiled` statute text is in the Act's own words"
    assert compiled in second and compiled in attribute.prompt(review.PROMPT) and compiled not in third
    # The fifth method states two points the build of Title 42 left open: words
    # the editors left out and supplied nothing for, and a heading that differs
    # from the Act's by a word. It says what a page read as printed is.
    fourth = attribute.prompt("attribute-4")
    for sentence in (
        "Where the Code leaves out words of the Act and puts none in their place, nothing is marked",
        '"title 5" where the Act reads "title 5, United States Code" is the Act\'s',
        "A heading that leaves out, adds or changes a word of the Act's heading is the editors'",
        'A label that ends "the page as printed"',
    ):
        assert sentence in second and sentence in attribute.prompt(review.PROMPT)
        assert sentence not in fourth and sentence not in attribute.prompt("review-4")
    assert "when the Act's own text carries it, allowing for capitals" in fourth


def test_the_token_counter_is_given_the_schema_of_the_answer(monkeypatch, packet):
    seen = {}

    class Messages:
        def count_tokens(self, **given):
            seen.update(given)
            return type("Count", (), {"input_tokens": 4321})()

    monkeypatch.setattr(batches, "client", lambda: type("Client", (), {"messages": Messages()})())
    params = attribute.params(packet)
    assert batches.count_tokens(params) == 4321
    assert set(seen) == {"model", "system", "messages", "output_config"}
    assert seen["output_config"] == params["output_config"]


# ---------------------------------------------------------------------- run


def test_cost_is_the_usage_at_the_batch_price():
    usage = Usage()
    usage.add({"input_tokens": 1_000_000, "output_tokens": 100_000, "cache_read_input_tokens": 2_000_000, "cache_creation_input_tokens": 0})
    assert usage.dollars(batch=True) == pytest.approx(2.00 + 1.00 + 0.20)
    assert usage.dollars(batch=False) == pytest.approx(4.00 + 2.00 + 0.40)


def test_a_run_from_stored_answers_makes_no_call_and_writes_the_layer(packet, answer, golden, tmp_path, monkeypatch, capsys):
    """Both passes answered from the store: the run needs no key, sends
    nothing, and the layer it writes is the golden one but for `built`."""
    import provenance.__main__ as cli

    monkeypatch.setattr(cli, "DATA", tmp_path)
    monkeypatch.delenv(batches.KEY_VARIABLE, raising=False)
    (tmp_path / "cache").parent.mkdir(parents=True, exist_ok=True)
    import shutil

    shutil.copytree(FIXTURES / "cache", tmp_path / "cache")
    store = batches.Store(tmp_path / "model")
    usage = {"input_tokens": 5000, "output_tokens": 2000, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    store.put(
        attribute.params(packet, model=attribute.MODEL, effort=None),
        {"stop_reason": "end_turn", "text": json.dumps(answer), "usage": usage, "model": attribute.MODEL},
    )
    entries = check.build(packet, answer).entries
    verdicts = {"verdicts": [{"id": e["id"], "verdict": "confirm", "reason": ""} for e in entries], "missed": []}
    store.put(
        review.params(packet, entries, model=attribute.MODEL, effort=None),
        {"stop_reason": "end_turn", "text": json.dumps(verdicts), "usage": usage, "model": attribute.MODEL},
    )

    args = type("Args", (), dict(citation=["20 U.S.C. 1681"], set=None, offline=True, model=attribute.MODEL, effort=None, direct=False, count_stored=True))()
    command_run(args)

    report = json.loads((tmp_path / "sets" / "adhoc" / "report.json").read_text(encoding="utf-8"))
    assert (report["passed"], report["held"]) == (1, 0)
    assert report["total"]["input_tokens"] == 10_000 and report["total"]["output_tokens"] == 4_000
    assert report["total"]["dollars"] == pytest.approx((10_000 * 2 + 4_000 * 10) / 1_000_000)
    written = json.loads((tmp_path / "sets" / "adhoc" / f"{slug(packet)}.layer.json").read_text(encoding="utf-8"))
    assert written["built"] == {"pipeline": "layers-1", "prompt": "attribute-5+review-5", "model": "claude-opus-5-6"}
    assert {**written, "built": golden["built"]} == golden


class FakeBatches:
    """The Message Batches API as `batches.run` uses it. A batch ends when the
    test says so, and each request is answered by `answer(params)`: the text
    of a message, or the name of a result that did not succeed."""

    def __init__(self, answer):
        self.answer = answer
        self.sent: dict[str, list[dict]] = {}
        self.ended: set[str] = set()

    def create(self, requests):
        batch_id = f"msgbatch_{len(self.sent) + 1}"
        self.sent[batch_id] = list(requests)
        return type("Batch", (), {"id": batch_id})()

    def retrieve(self, batch_id):
        ended = batch_id in self.ended
        counts = type("Counts", (), {"processing": 0 if ended else len(self.sent[batch_id])})()
        return type("Batch", (), {"processing_status": "ended" if ended else "in_progress", "request_counts": counts})()

    def results(self, batch_id):
        for request in self.sent[batch_id]:
            text = self.answer(request["params"])
            if text in ("errored", "expired", "canceled"):
                result = type("Result", (), {"type": text})()
            else:
                usage = type("Usage", (), {"input_tokens": 5000, "output_tokens": 2000, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0})()
                block = type("Block", (), {"type": "text", "text": text})()
                message = type("Message", (), {"model": "claude-opus-5-5", "stop_reason": "end_turn", "content": [block], "usage": usage})()
                result = type("Result", (), {"type": "succeeded", "message": message})()
            yield type("Entry", (), {"custom_id": request["custom_id"], "result": result})()

    def client(self):
        return type("Client", (), {"messages": type("Messages", (), {"batches": self})()})()


def test_a_batch_that_has_not_ended_is_left_open_and_read_by_the_next_run(tmp_path, monkeypatch):
    api = FakeBatches(lambda params: json.dumps({"echo": params["n"]}))
    monkeypatch.setattr(batches, "client", api.client)
    store = batches.Store(tmp_path)
    requests = {"one": {"n": 1}, "two": {"n": 2}}

    with pytest.raises(batches.Pending) as waiting:
        batches.run(requests, store, wait=0, say=lambda line: None)
    assert waiting.value.batches == ["msgbatch_1"] and waiting.value.requests == 2
    assert list(store.open_batches()) == ["msgbatch_1"]

    # Still processing: the same requests are not sent a second time.
    with pytest.raises(batches.Pending):
        batches.run(requests, store, wait=0, say=lambda line: None)
    assert list(api.sent) == ["msgbatch_1"]

    api.ended.add("msgbatch_1")
    answers = batches.run({**requests, "three": {"n": 1}}, store, wait=0, say=lambda line: None)
    assert {name: json.loads(answer["text"]) for name, answer in answers.items()} == {
        "one": {"echo": 1},
        "two": {"echo": 2},
        "three": {"echo": 1},
    }
    assert answers["one"]["via"] == "batch msgbatch_1" and "stored" not in answers["one"]
    assert store.open_batches() == {}
    assert list(api.sent) == ["msgbatch_1"]
    # And a later run reads them from the store with no client at all.
    monkeypatch.setattr(batches, "client", lambda: pytest.fail("no call is needed"))
    assert batches.run(requests, store, wait=0)["two"]["stored"] is True


def test_a_request_that_did_not_succeed_is_an_answer_and_is_not_sent_again(tmp_path, monkeypatch):
    api = FakeBatches(lambda params: "errored" if params["n"] == 2 else json.dumps({"echo": params["n"]}))
    api.ended.add("msgbatch_1")
    monkeypatch.setattr(batches, "client", api.client)
    store = batches.Store(tmp_path)

    answers = batches.run({"one": {"n": 1}, "two": {"n": 2}}, store, wait=0, say=lambda line: None)

    assert answers["two"] == {"via": "batch msgbatch_1", "failed": "errored", "text": "", "usage": None}
    again = batches.run({"one": {"n": 1}, "two": {"n": 2}}, store, wait=0, say=lambda line: None)
    assert again["two"]["failed"] == "errored" and again["two"]["stored"] is True
    assert list(api.sent) == ["msgbatch_1"]


def test_a_run_that_stops_waiting_is_continued_by_the_same_command(packet, answer, golden, tmp_path, monkeypatch, capsys):
    """Three runs of one command: the first sends the attribution and stops,
    the second reads it, builds, sends the review and stops, the third writes
    the layer and the report. Two batches are sent in all."""
    import shutil

    import provenance.__main__ as cli

    entries = check.build(packet, answer).entries
    verdicts = {"verdicts": [{"id": e["id"], "verdict": "confirm", "reason": ""} for e in entries], "missed": []}

    def respond(params):
        return json.dumps(verdicts if params["system"] == review.params(packet, entries)["system"] else answer)

    api = FakeBatches(respond)
    monkeypatch.setattr(batches, "client", api.client)
    monkeypatch.setattr(cli, "DATA", tmp_path)
    shutil.copytree(FIXTURES / "cache", tmp_path / "cache")
    args = type("Args", (), dict(citation=["20 U.S.C. 1681"], set=None, offline=True, model=attribute.MODEL, effort=None, direct=False, count_stored=True, wait=0))()
    report = tmp_path / "sets" / "adhoc" / "report.json"

    with pytest.raises(batches.Pending):
        command_run(args)
    assert list(api.sent) == ["msgbatch_1"] and not report.exists()

    api.ended.add("msgbatch_1")
    with pytest.raises(batches.Pending):
        command_run(args)
    assert list(api.sent) == ["msgbatch_1", "msgbatch_2"] and not report.exists()

    api.ended.add("msgbatch_2")
    command_run(args)
    assert list(api.sent) == ["msgbatch_1", "msgbatch_2"]
    written = json.loads(report.read_text(encoding="utf-8"))
    assert (written["passed"], written["held"]) == (1, 0)
    # Every answer the set is built from is counted, whichever run received it.
    assert written["total"]["input_tokens"] == 10_000 and written["total"]["output_tokens"] == 4_000
    layer = json.loads((tmp_path / "sets" / "adhoc" / f"{slug(packet)}.layer.json").read_text(encoding="utf-8"))
    assert {**layer, "built": golden["built"]} == golden


# ------------------------------------------- requests answered in a session


def test_a_session_is_given_each_request_as_files_and_its_answers_are_read(tmp_path):
    store = batches.Store(tmp_path / "model")
    session = batches.Session(tmp_path / "session", step="attribute")
    schema = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"], "additionalProperties": False}
    requests = {
        name: {
            "model": "claude-opus-5-5",
            "system": [{"type": "text", "text": "Count."}],
            "messages": [{"role": "user", "content": f"Count {name}."}],
            "output_config": {"format": {"type": "json_schema", "schema": schema}},
        }
        for name in ("one", "two")
    }

    with pytest.raises(batches.Pending, match="2 requests waiting on the session"):
        batches.run(requests, store, session=session, say=lambda line: None)

    pending = json.loads((tmp_path / "session" / "pending.json").read_text(encoding="utf-8"))
    assert [(entry["name"], entry["step"]) for entry in pending] == [("one", "attribute"), ("two", "attribute")]
    first = pending[0]
    assert Path(first["instructions"]).read_text(encoding="utf-8") == "Count."
    assert json.loads(Path(first["schema"]).read_text(encoding="utf-8")) == schema
    assert Path(first["request"]).read_text(encoding="utf-8") == "Count one."
    assert first["instructions"] == pending[1]["instructions"]

    # One answer in the schema's form, one that is not.
    Path(first["answer"]).write_text('{"n": 1}', encoding="utf-8")
    Path(pending[1]["answer"]).write_text('{"n": "two"}', encoding="utf-8")
    with pytest.raises(batches.Pending, match="1 requests waiting"):
        batches.run(requests, store, session=session, say=lambda line: None)
    left = json.loads((tmp_path / "session" / "pending.json").read_text(encoding="utf-8"))
    assert [entry["name"] for entry in left] == ["two"]
    assert "is not of type 'integer'" in left[0]["refused"]

    Path(pending[1]["answer"]).write_text('{"n": 2}', encoding="utf-8")
    answers = batches.run(requests, store, session=session, say=lambda line: None)
    assert {name: json.loads(answer["text"]) for name, answer in answers.items()} == {"one": {"n": 1}, "two": {"n": 2}}
    assert answers["two"] == {
        "via": "session",
        "model": "claude-opus-5-5",
        "stop_reason": "end_turn",
        "text": '{"n": 2}',
        "usage": None,
    }
    assert json.loads((tmp_path / "session" / "pending.json").read_text(encoding="utf-8")) == []
    # The answers are in the store now, and a run without the session reads them there.
    assert batches.run(requests, store, wait=0)["one"]["stored"] is True


def confirmed(entries):
    return {"verdicts": [{"id": e["id"], "verdict": "confirm", "reason": ""} for e in entries], "missed": []}


def test_a_run_in_a_session_stops_for_each_step_and_builds_the_same_layer(packet, answer, golden, tmp_path, monkeypatch):
    """Three runs of `run --session`: the attribution request is written and
    answered, then the review, then the layer and the report are written. No
    client is made."""
    import shutil

    import provenance.__main__ as cli

    monkeypatch.setattr(batches, "client", lambda: pytest.fail("a session run sends nothing"))
    monkeypatch.setattr(cli, "DATA", tmp_path)
    shutil.copytree(FIXTURES / "cache", tmp_path / "cache")
    args = type("Args", (), dict(citation=["20 U.S.C. 1681"], set=None, offline=True, model=attribute.MODEL, effort=None, direct=False, count_stored=True, session=True))()
    pending = tmp_path / "session" / "adhoc" / "pending.json"
    report = tmp_path / "sets" / "adhoc" / "report.json"

    with pytest.raises(batches.Pending):
        command_run(args)
    (asked,) = json.loads(pending.read_text(encoding="utf-8"))
    assert asked["step"] == "attribute" and asked["name"] == slug(packet)
    assert Path(asked["request"]).read_text(encoding="utf-8") == attribute.render(packet)
    Path(asked["answer"]).write_text(json.dumps(answer), encoding="utf-8")

    with pytest.raises(batches.Pending):
        command_run(args)
    (asked,) = json.loads(pending.read_text(encoding="utf-8"))
    assert asked["step"] == "review" and "\nATTRIBUTION\n" in Path(asked["request"]).read_text(encoding="utf-8")
    Path(asked["answer"]).write_text(json.dumps(confirmed(check.build(packet, answer).entries)), encoding="utf-8")

    command_run(args)
    written = json.loads(report.read_text(encoding="utf-8"))
    assert (written["passed"], written["held"], written["priced_as"]) == (1, 0, "session")
    assert written["answers"] == {"attribute": 1, "revise": 0, "review": 1}
    assert written["total"]["requests"] == 0 and written["total"]["dollars"] == 0
    layer = json.loads((tmp_path / "sets" / "adhoc" / f"{slug(packet)}.layer.json").read_text(encoding="utf-8"))
    assert {**layer, "built": golden["built"]} == golden
    assert layer["built"]["model"] == attribute.MODEL


def test_a_request_as_it_was_at_an_earlier_release_point_differs_in_one_line(packet):
    request = attribute.params(packet)
    before = attribute.at_release(request, "119-0")
    was, now = before["messages"][0]["content"].splitlines(), request["messages"][0]["content"].splitlines()
    assert [(a, b) for a, b in zip(was, now, strict=True) if a != b] == [
        ("Release point: 119-0", f"Release point: {packet.release}")
    ]
    assert {k: v for k, v in before.items() if k != "messages"} == {k: v for k, v in request.items() if k != "messages"}
    assert attribute.at_release(request, packet.release) is None
    assert attribute.at_release({**request, "messages": [{"role": "user", "content": "no such line"}]}, "119-0") is None


def test_a_run_reads_the_answer_stored_for_the_request_at_an_earlier_release_point(packet, tmp_path, monkeypatch):
    monkeypatch.setattr(batches, "client", lambda: pytest.fail("nothing is sent"))
    store = batches.Store(tmp_path / "model")
    request = attribute.params(packet)

    def earlier(asked):
        return attribute.at_release(asked, "119-0")

    store.put(earlier(request), {"text": "{}", "usage": None})
    answers = batches.run({"one": request}, store, earlier=earlier)
    assert (answers["one"]["text"], answers["one"]["carried"], answers["one"]["stored"]) == ("{}", True, True)
    assert store.get(request)["carried"] is True


def test_a_request_that_differs_in_more_than_its_release_point_is_not_carried(packet, tmp_path):
    store = batches.Store(tmp_path / "model")
    request = attribute.params(packet)

    def earlier(asked):
        return attribute.at_release(asked, "119-0")

    other = earlier(request)
    other["messages"][0]["content"] += "N9.9 | A note the section did not have.\n"
    store.put(other, {"text": "{}", "usage": None})
    with pytest.raises(batches.Pending):
        batches.run({"one": request}, store, earlier=earlier, session=batches.Session(tmp_path / "session"))
    assert store.get(request) is None


def test_a_run_with_carry_from_builds_the_layer_from_the_answers_of_the_earlier_release_point(
    packet, answer, golden, tmp_path, monkeypatch
):
    """The answers are stored for requests that name another release point.
    A run with `carry_from` reads them, sends nothing, and says so in its report."""
    import shutil

    import provenance.__main__ as cli

    monkeypatch.setattr(batches, "client", lambda: pytest.fail("a run that carries sends nothing"))
    monkeypatch.setattr(cli, "DATA", tmp_path)
    shutil.copytree(FIXTURES / "cache", tmp_path / "cache")
    store = batches.Store(tmp_path / "model")
    entries = check.build(packet, answer).entries
    said = {"via": "session", "model": attribute.MODEL, "stop_reason": "end_turn", "usage": None}
    store.put(attribute.at_release(attribute.params(packet), "119-0"), {**said, "text": json.dumps(answer)})
    store.put(
        attribute.at_release(review.params(packet, entries), "119-0"),
        {**said, "text": json.dumps(confirmed(entries))},
    )
    given = dict(citation=["20 U.S.C. 1681"], set=None, offline=True, model=attribute.MODEL, effort=None, direct=False, count_stored=True, session=True)

    with pytest.raises(batches.Pending):
        command_run(type("Args", (), given)())

    command_run(type("Args", (), {**given, "carry_from": "119-0"})())
    written = json.loads((tmp_path / "sets" / "adhoc" / "report.json").read_text(encoding="utf-8"))
    assert (written["passed"], written["held"]) == (1, 0)
    assert written["carried_from"] == "119-0"
    assert written["carried"] == {"attribute": 1, "revise": 0, "review": 1}
    layer = json.loads((tmp_path / "sets" / "adhoc" / f"{slug(packet)}.layer.json").read_text(encoding="utf-8"))
    assert {**layer, "built": golden["built"]} == golden


def test_an_answer_file_is_checked_before_a_run_reads_it(packet, answer, tmp_path, monkeypatch, capsys):
    import shutil

    import provenance.__main__ as cli

    monkeypatch.setattr(cli, "DATA", tmp_path)
    shutil.copytree(FIXTURES / "cache", tmp_path / "cache")
    path = tmp_path / "answer.json"

    def check_answer(**given):
        cli.command_check_answer(type("Args", (), {"citation": None, "review": None, "path": str(path), **given})())
        return capsys.readouterr().out

    path.write_text(json.dumps(answer), encoding="utf-8")
    spans = len(check.build(packet, answer).layer["spans"])
    assert check_answer(citation="20 U.S.C. 1681") == f"ok: {spans} spans\n"

    wrong = copy.deepcopy(answer)
    wrong["marks"][-1]["quote"] = "words the segment does not hold"
    path.write_text(json.dumps(wrong), encoding="utf-8")
    with pytest.raises(SystemExit):
        check_answer(citation="20 U.S.C. 1681")
    assert capsys.readouterr().out.startswith("fault: ")

    path.write_text(json.dumps({"bases": []}), encoding="utf-8")
    with pytest.raises(SystemExit):
        check_answer(citation="20 U.S.C. 1681")
    assert "is a required property" in capsys.readouterr().out

    # A review answers every entry its request lists, and no other.
    entries = check.build(packet, answer).entries
    request = tmp_path / "request.md"
    request.write_text(review.params(packet, entries)["messages"][0]["content"], encoding="utf-8")
    verdicts = confirmed(entries)
    path.write_text(json.dumps(verdicts), encoding="utf-8")
    assert check_answer(review=str(request)) == "ok\n"
    short = {"verdicts": verdicts["verdicts"][1:] + [{"id": "M99", "verdict": "confirm", "reason": ""}], "missed": []}
    path.write_text(json.dumps(short), encoding="utf-8")
    with pytest.raises(SystemExit):
        check_answer(review=str(request))
    out = capsys.readouterr().out
    assert f"fault: {entries[0]['id']} has no verdict" in out
    assert "fault: M99 is not an entry of the attribution" in out


# ------------------------------------------ findings recorded in a descriptor


def returned(packet, answer, tmp_path, monkeypatch, respond_to_return, **also):
    """A run of a one-section set whose descriptor holds a finding, over a
    stand-in for the Batches API. Returns (the report's entry, the requests sent).
    `also` is added to the descriptor."""
    import shutil

    import provenance.__main__ as cli

    entries = check.build(packet, answer).entries
    review_system = review.params(packet, entries)["system"]

    def respond(params):
        said = params["messages"][0]["content"]
        if params["system"] == review_system:
            return json.dumps(respond_to_return["review"](said))
        if "\nFINDINGS\n" in said:
            return json.dumps(respond_to_return["revise"])
        return json.dumps(answer)

    api = FakeBatches(respond)
    monkeypatch.setattr(batches, "client", api.client)
    monkeypatch.setattr(cli, "DATA", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path / "package")
    shutil.copytree(FIXTURES / "cache", tmp_path / "cache")
    sets = tmp_path / "package" / "sets"
    sets.mkdir(parents=True)
    described = {
        "id": "one",
        "title": "One section",
        "sections": ["20 U.S.C. 1681"],
        "findings": {"20 U.S.C. 1681": ["The heading is the editors'."]},
        **also,
    }
    (sets / "one.json").write_text(json.dumps(described), encoding="utf-8")
    args = type("Args", (), dict(citation=None, set="one", offline=True, model=attribute.MODEL, effort=None, direct=False, count_stored=True, wait=0))()
    for _ in range(6):
        try:
            command_run(args)
            break
        except batches.Pending:
            api.ended.update(api.sent)
    report = json.loads((tmp_path / "sets" / "one" / "report.json").read_text(encoding="utf-8"))
    sent = [request["params"]["messages"][0]["content"] for batch in api.sent.values() for request in batch]
    return report["by_section"][slug(packet)], sent


def test_a_finding_in_the_descriptor_returns_a_section_that_passed(packet, answer, tmp_path, monkeypatch):
    """A section the review passed goes back once more with a finding the
    set's descriptor records, and passes when the review confirms what comes back."""
    entries = check.build(packet, answer).entries
    entry, sent = returned(
        packet, answer, tmp_path, monkeypatch, {"revise": answer, "review": lambda said: confirmed(entries)}
    )

    # The attribution, its review, the return. The answer came back unchanged,
    # so its review is the one already stored.
    assert len(sent) == 3
    assert "\nFINDINGS\n- a reader of the set: The heading is the editors'.\n" in sent[2]
    assert entry["status"] == "passed" and entry["held_for"] == []
    assert entry["returned_for"] == ["The heading is the editors'."]


def test_a_section_the_review_disputes_after_that_return_is_held(packet, answer, tmp_path, monkeypatch):
    changed = copy.deepcopy(answer)
    dropped = changed["marks"].pop()
    entries = check.build(packet, answer).entries
    fewer = check.build(packet, changed).entries

    def reviewer(said):
        if len(said.split("\nATTRIBUTION\n")[-1].splitlines()) == len(entries):
            return confirmed(entries)
        missed = {key: dropped.get(key, "") for key in ("seg", "quote", "within", "source", "kind", "basis", "note", "orig", "why")}
        return {**confirmed(fewer), "missed": [{"at": "", **missed}]}

    entry, sent = returned(packet, answer, tmp_path, monkeypatch, {"revise": changed, "review": reviewer})

    assert len(sent) == 4
    assert entry["status"] == "held"
    assert entry["held_for"] == ["the review disputes it after a reader returned it"]
    assert len(entry["review"]["missed"]) == 1


def test_an_informed_review_reads_the_findings(packet, answer, tmp_path, monkeypatch):
    """ADR-0121. The return came back as the attribution was, and its review
    is a new request, since it holds the reader's findings."""
    entries = check.build(packet, answer).entries
    entry, sent = returned(
        packet,
        answer,
        tmp_path,
        monkeypatch,
        {"revise": answer, "review": lambda said: confirmed(entries)},
        review="informed",
    )

    # The attribution, its review, the return, and a review that reads the findings.
    assert len(sent) == 4
    assert "A READER'S FINDINGS" not in sent[1]
    assert sent[3] == sent[1] + "\n" + review.FINDINGS + "- The heading is the editors'.\n"
    assert entry["status"] == "passed" and entry["held_for"] == []
    report = json.loads((tmp_path / "sets" / "one" / "report.json").read_text(encoding="utf-8"))
    assert report["review"] == "informed"


def test_an_informed_review_that_disputes_an_entry_holds_the_section(packet, answer, tmp_path, monkeypatch):
    entries = check.build(packet, answer).entries

    def reviewer(said):
        verdicts = confirmed(entries)
        if "\nA READER'S FINDINGS\n" in said:
            verdicts["verdicts"][3].update(verdict="dispute", reason="N3.2 says otherwise")
        return verdicts

    entry, sent = returned(
        packet, answer, tmp_path, monkeypatch, {"revise": answer, "review": reviewer}, review="informed"
    )

    assert len(sent) == 4
    assert entry["status"] == "held"
    assert entry["held_for"] == ["the review disputes it after a reader returned it"]
    assert entry["review"]["disputed"] == [{"id": entries[3]["id"], "reason": "N3.2 says otherwise"}]


def test_a_set_without_the_key_is_reviewed_without_the_findings(packet, answer, tmp_path, monkeypatch):
    entries = check.build(packet, answer).entries
    entry, sent = returned(
        packet, answer, tmp_path, monkeypatch, {"revise": answer, "review": lambda said: confirmed(entries)}
    )
    assert all("A READER'S FINDINGS" not in said for said in sent)
    report = json.loads((tmp_path / "sets" / "one" / "report.json").read_text(encoding="utf-8"))
    assert "review" not in report


def test_a_finding_for_a_section_the_set_does_not_hold_stops_the_run(packet, tmp_path, monkeypatch):
    import provenance.__main__ as cli

    monkeypatch.setattr(cli, "ROOT", tmp_path)
    (tmp_path / "sets").mkdir()
    (tmp_path / "sets" / "one.json").write_text(
        json.dumps({"id": "one", "sections": ["20 U.S.C. 1681"], "findings": {"20 U.S.C. 1682": ["x"]}}),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="findings for a section the set does not hold: 20 U.S.C. 1682"):
        cli.reader_findings("one", {slug(packet): packet})


def test_the_command_line_says_it_is_waiting_and_exits_75(monkeypatch, capsys):
    import provenance.__main__ as cli

    def waits(args):
        raise batches.Pending(["msgbatch_9"], 3)

    monkeypatch.setattr(cli, "command_run", waits)
    monkeypatch.setattr("sys.argv", ["provenance", "run", "20 U.S.C. 1681", "--wait", "0"])

    with pytest.raises(SystemExit) as stopped:
        cli.main()

    assert stopped.value.code == 75
    assert "waiting: 3 requests waiting on msgbatch_9" in capsys.readouterr().out


def test_a_staged_set_is_recorded_from_what_the_site_serves(golden, tmp_path, monkeypatch, capsys):
    """`record` reads the set listing, the manifest and the report from the
    site and writes the same record the build printed."""
    import provenance.__main__ as cli
    from provenance import publish

    built = tmp_path / "box"
    ran = {"set": "ch38", "sections": 2, "passed": 1, "held": 1}
    record = publish.write_set(built, "ch38", "Chapter 38", [golden], ran)
    manifest = publish.read_manifest(built, "ch38")
    served = {
        "https://site.example/api/v1/layers": {
            "sets": [{"id": "ch38", "sha256": record["sha256"], "manifest": "/api/v1/layers/sets/ch38/manifest", "report": "/api/v1/layers/sets/ch38/report"}]
        },
        "https://site.example/api/v1/layers/sets/ch38/manifest": manifest,
        "https://site.example/api/v1/layers/sets/ch38/report": ran,
    }
    monkeypatch.setattr(cli, "_get", served.get)
    monkeypatch.setattr(cli, "ROOT", tmp_path / "package")
    sets = tmp_path / "package" / "sets"
    sets.mkdir(parents=True)
    described = {"id": "ch38", "title": "Chapter 38", "sections": ["20 U.S.C. 1681", "20 U.S.C. 1682"]}
    (sets / "ch38.json").write_text(json.dumps(described), encoding="utf-8")

    args = type("Args", (), dict(set="ch38", site="https://site.example", report=str(tmp_path / "report.json"), write=True))()
    cli.command_record(args)

    assert json.loads(capsys.readouterr().out) == record
    assert json.loads((sets / "ch38.json").read_text(encoding="utf-8")) == {**described, "published": record}
    assert json.loads((tmp_path / "report.json").read_text(encoding="utf-8")) == ran

    monkeypatch.setattr(cli, "_get", {"https://site.example/api/v1/layers": {"sets": []}}.get)
    with pytest.raises(SystemExit, match="holds no set 'ch38'"):
        cli.command_record(args)


def test_a_file_read_from_the_site_is_tried_again_after_a_dropped_connection(monkeypatch):
    """`record --store` reads hundreds of files in a row. A connection the
    site or a proxy drops is tried again, four times in all, and a 404 is
    still no file."""
    import io
    import urllib.error

    import provenance.__main__ as cli

    waits: list[float] = []
    monkeypatch.setattr(cli.time, "sleep", waits.append)
    answers: list = [urllib.error.URLError(ConnectionResetError(104, "Connection reset by peer")), ConnectionResetError(104, "reset"), b"file"]

    def urlopen(request, timeout=None):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)

    monkeypatch.setattr(cli.urllib.request, "urlopen", urlopen)
    assert cli._get_file("https://site.example/a") == b"file"
    assert waits == [5, 10]

    answers[:] = [TimeoutError("timed out")] * 4
    with pytest.raises(SystemExit, match="no answer"):
        cli._get_file("https://site.example/a")

    answers[:] = [urllib.error.HTTPError("https://site.example/a", 404, "Not Found", None, None)]
    assert cli._get_file("https://site.example/a") is None


def test_record_copies_a_set_into_a_store_from_what_the_site_serves(golden, tmp_path, monkeypatch, capsys):
    """`record --store` reads the manifest, the report and each member from the
    site and writes them in the published layout. A file that is not the one
    its digest names stops it with nothing written."""
    import provenance.__main__ as cli
    from provenance import publish

    built = tmp_path / "box"
    ran = {"set": "ch38", "sections": 1, "passed": 1, "held": 0}
    record = publish.write_set(built, "ch38", "Chapter 38", [golden], ran)
    manifest = publish.read_manifest(built, "ch38")
    member = manifest["members"][0]
    site = "https://site.example"
    layer_url = f"{site}/api/v1/layers/sources{member['identifier']}?set=ch38"
    files = {
        f"{site}/api/v1/layers/sets/ch38/manifest": (built / publish.manifest_key("ch38")).read_bytes(),
        f"{site}/api/v1/layers/sets/ch38/report": (built / publish.report_key("ch38")).read_bytes(),
        layer_url: (built / member["key"]).read_bytes(),
    }
    listed = {"id": "ch38", "sha256": record["sha256"], "manifest": "/api/v1/layers/sets/ch38/manifest", "report": "/api/v1/layers/sets/ch38/report"}
    served = {f"{site}/api/v1/layers": {"sets": [listed]}, f"{site}/api/v1/layers/sets/ch38/manifest": manifest}
    monkeypatch.setattr(cli, "_get", served.get)
    monkeypatch.setattr(cli, "_get_file", files.get)
    monkeypatch.setattr(cli, "ROOT", tmp_path / "package")
    sets = tmp_path / "package" / "sets"
    sets.mkdir(parents=True)
    described = {"id": "ch38", "title": "Chapter 38", "sections": ["20 U.S.C. 1681"]}
    (sets / "ch38.json").write_text(json.dumps(described), encoding="utf-8")

    def held_under(root):
        return {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()}

    store = tmp_path / "store"
    args = type("Args", (), dict(set="ch38", site=site, report=None, write=False, store=str(store)))()
    cli.command_record(args)

    assert held_under(store) == held_under(built)
    assert len(held_under(store)) == 3
    assert "ch38: 3 files written" in capsys.readouterr().err
    # Without --write the descriptor is as it was.
    assert json.loads((sets / "ch38.json").read_text(encoding="utf-8")) == described

    files[layer_url] = gzip.compress(b"{}")
    other = tmp_path / "other"
    args.store = str(other)
    with pytest.raises(SystemExit, match="does not serve objects/sources/"):
        cli.command_record(args)
    assert not other.exists()

    del files[layer_url]
    with pytest.raises(SystemExit, match="does not serve objects/sources/"):
        cli.command_record(args)
    assert not other.exists()


def test_publish_writes_the_sections_a_run_passed_and_records_the_set(golden, tmp_path, monkeypatch, capsys):
    """`publish` reads a run's layers, leaves out a held section, writes the
    set where the site's store reads it, and records it in the descriptor."""
    import provenance.__main__ as cli
    from provenance import publish
    from storage.layers import DirectoryLayers

    monkeypatch.setattr(cli, "ROOT", tmp_path / "package")
    monkeypatch.setattr(cli, "DATA", tmp_path / "data")
    sets = tmp_path / "package" / "sets"
    sets.mkdir(parents=True)
    (sets / "two.json").write_text(
        json.dumps({"id": "two", "title": "Two sections", "sections": ["20 U.S.C. 1681", "20 U.S.C. 1682"]}),
        encoding="utf-8",
    )
    run = tmp_path / "data" / "sets" / "two"
    run.mkdir(parents=True)
    held = copy.deepcopy(golden)
    held["content_hash"] = "ab" * 32
    (run / "t20-s1681.layer.json").write_bytes(layer_format.canonical(golden))
    (run / "t20-s1682.layer.json").write_bytes(layer_format.canonical(held))
    (run / "report.json").write_text(
        json.dumps({"by_section": {"t20-s1681": {"status": "passed"}, "t20-s1682": {"status": "held"}}}),
        encoding="utf-8",
    )

    args = type("Args", (), dict(set="two", layers=None, to=None, write=True))()
    cli.command_publish(args)

    out = tmp_path / "data" / "publish"
    record = json.loads(capsys.readouterr().out)
    assert record["sections"] == 1 and record["manifest"] == "sets/two/manifest.json.gz"
    assert [member["identifier"] for member in publish.read_manifest(out, "two")["members"]] == ["/us/usc/t20/s1681"]
    assert json.loads((sets / "two.json").read_text(encoding="utf-8")) == {
        "id": "two",
        "title": "Two sections",
        "sections": ["20 U.S.C. 1681", "20 U.S.C. 1682"],
        "published": record,
    }
    staged = DirectoryLayers(out).get("sources", golden["content_hash"], set_id="two")
    assert staged is not None and staged.data == layer_format.gzip_bytes(layer_format.canonical(golden))
    assert DirectoryLayers(out).get("sources", "ab" * 32, set_id="two") is None
    # The run's report is published with the set, and says which section was held.
    import gzip

    report = DirectoryLayers(out).set_file("two", "report")
    assert report is not None
    assert json.loads(gzip.decompress(report.data))["by_section"]["t20-s1682"] == {"status": "held"}


TWICE = (
    '<section xmlns="http://xml.house.gov/schemas/uslm/1.0" identifier="/us/usc/t0/s2">'
    "<num>§ 2.</num><heading> Two of one letter</heading>"
    '<subsection identifier="/us/usc/t0/s2/j"><num>(j)</num><heading> First</heading>'
    "<content> One.</content></subsection>"
    '<subsection identifier="/us/usc/t0/s2/j"><num>(j)</num><heading> Second</heading>'
    '<paragraph identifier="/us/usc/t0/s2/j/1"><num>(1)</num><content> Two.</content></paragraph>'
    "</subsection></section>"
)


def test_names_writes_the_sets_whose_laws_have_other_names_now(golden, tmp_path, monkeypatch, capsys):
    """`names` gives each law that has a `title` the name the collector reads
    for it now, writes the sets that change with their reports, records them,
    and deletes the objects no manifest names any more."""
    import hashlib

    import provenance.__main__ as cli
    from provenance import publish

    package = tmp_path / "package"
    store = package / "store"
    monkeypatch.setattr(cli, "ROOT", package)
    monkeypatch.setattr(cli, "DATA", tmp_path / "data")
    (package / "sets").mkdir(parents=True)
    other = copy.deepcopy(golden)
    other["content_hash"] = "ab" * 32
    other["sources"] = [source for source in other["sources"] if source["id"] != "pl-94-482"]
    other["spans"] = [span | {"s": "pl-92-318"} if span["s"] == "pl-94-482" else span for span in other["spans"]]
    records = {
        "one": publish.write_set(store, "one", "One", [golden], {"set": "one"}),
        "bare": publish.write_set(store, "bare", "Bare", [other]),
    }
    for set_id, record in records.items():
        (package / "sets" / f"{set_id}.json").write_text(
            json.dumps({"id": set_id, "title": set_id, "sections": ["20 U.S.C. 1681"], "published": record}),
            encoding="utf-8",
        )
    old = {member["key"] for member in publish.read_manifest(store, "one")["members"]}
    kept = {member["key"] for member in publish.read_manifest(store, "bare")["members"]}

    asked = []

    def name(law, fetcher):
        asked.append(law)
        return {"/us/pl/94/482": None, "/us/pl/96/88": "Department of Education Organization Act of 1979"}.get(
            law, next(source["title"] for source in golden["sources"] if source.get("href") == law)
        )

    monkeypatch.setattr(cli, "act_name", name)
    args = type("Args", (), dict(set=None, store=None, offline=True, write=True))()
    cli.command_names(args)

    printed = capsys.readouterr()
    assert printed.out.splitlines() == ["bare: 1 of 1 layers change", "one: 1 of 1 layers change"]
    assert "4 laws with a title: 3 named, 1 without a name" in printed.err
    assert "2 objects no manifest names were deleted" in printed.err
    # A law is asked for once, and one that has no title is not asked for.
    assert sorted(asked) == ["/us/pl/92/318", "/us/pl/94/482", "/us/pl/96/88", "/us/pl/99/514"]

    (layer,) = publish.read_layers(store, "one")
    titles = {source["id"]: source.get("title") for source in layer["sources"]}
    assert titles == {
        "pl-92-318": "Education Amendments of 1972",
        "pl-93-568": None,
        "pl-94-482": None,
        "pl-96-88": "Department of Education Organization Act of 1979",
        "pl-99-514": "Tax Reform Act of 1986",
        "ed": None,
    }
    assert "title" not in next(source for source in layer["sources"] if source["id"] == "pl-94-482")
    # Nothing but the names changed, and the layer is still one of its format.
    assert layer["spans"] == golden["spans"] and layer_format.validate(layer) == []
    assert publish.read_report(store, "one") == {"set": "one"}
    assert publish.read_report(store, "bare") is None

    for set_id in records:
        manifest = store / publish.manifest_key(set_id)
        descriptor = json.loads((package / "sets" / f"{set_id}.json").read_text(encoding="utf-8"))
        assert descriptor["published"]["sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest()
        assert descriptor["published"]["sha256"] != records[set_id]["sha256"]
    held = {path.relative_to(store).as_posix() for path in (store / "objects").rglob("*.json.gz")}
    assert held == {member["key"] for s in records for member in publish.read_manifest(store, s)["members"]}
    assert not held & (old | kept)

    # A second run changes nothing and writes nothing.
    before = {path: path.read_bytes() for path in store.rglob("*.gz")}
    cli.command_names(args)
    assert capsys.readouterr().out.splitlines() == ["bare: 0 of 1 layers change", "one: 0 of 1 layers change"]
    assert {path: path.read_bytes() for path in store.rglob("*.gz")} == before


def test_a_second_provision_under_one_identifier_has_its_own_name():
    """16 U.S.C. 460cc–2 has two subsections (j); 7 of Title 16's 5,095
    sections repeat an identifier inside themselves."""
    section = section_text("/us/usc/t0/s2", parser_for_fragment(TWICE).text_stream(TWICE))

    assert [(b.key.removeprefix("/us/usc/t0/s2"), section.short(b.key), b.parent) for b in section.blocks] == [
        ("", ".", None),
        ("/j", "j", "/us/usc/t0/s2"),
        ("/j~2", "j~2", "/us/usc/t0/s2"),
        ("/j/1", "j/1", "/us/usc/t0/s2/j~2"),
    ]
    assert {b.identifier for b in section.blocks} == {
        "/us/usc/t0/s2",
        "/us/usc/t0/s2/j",
        "/us/usc/t0/s2/j/1",
    }
    by_view = {s.view: section.short(s.block) for s in section.segments}
    assert by_view["First"] == "j"
    assert by_view["Second"] == "j~2"
    assert by_view["(j)"] == "j~2"
    assert by_view["(j) One."] == "j"
    assert section.block_named("j~2").start > section.block_named("j").start


SCHEMA = Path(layer_format.__file__).resolve().parent / "schema" / "usc-layer-1.schema.json"


@pytest.fixture(scope="module")
def schema():
    import jsonschema

    document = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(document)
    return jsonschema.Draft202012Validator(document)


def test_the_schema_file_and_the_module_name_the_same_values(schema):
    definitions = schema.schema["$defs"]
    assert set(schema.schema["properties"]) == set(schema.schema["required"]) == layer_format.MEMBERS
    assert schema.schema["properties"]["format"]["const"] == layer_format.FORMAT
    assert schema.schema["properties"]["layer"]["const"] == layer_format.LAYER
    assert tuple(definitions["span"]["properties"]["k"]["enum"]) == layer_format.KINDS
    assert tuple(definitions["span"]["properties"]["b"]["enum"]) == layer_format.BASES
    assert tuple(definitions["source"]["properties"]["kind"]["enum"]) == layer_format.SOURCE_KINDS
    assert tuple(definitions["source"]["properties"]["text"]["enum"]) == layer_format.TEXT_KINDS


def test_the_golden_layer_conforms_to_the_schema_file(schema, golden):
    assert [error.message for error in schema.iter_errors(golden)] == []


@pytest.mark.parametrize(
    "change",
    [
        lambda l: l["spans"][5].update(k="amended"),
        lambda l: l["spans"][5].update(b="guess"),
        lambda l: l["spans"][5].update(found=True),
        lambda l: l["spans"][5].update(s=None),
        lambda l: l["spans"][5].update(k="open"),
        lambda l: l["spans"][0].update(b="note"),
        lambda l: l["blocks"][3].pop("n"),
        lambda l: l["sources"][0].pop("text"),
        lambda l: l["refs"].update(note3={"kind": "note", "text": "x"}),
        lambda l: l["refs"]["N2.1"].pop("sha256"),
        lambda l: l.update(format="usc-layer/0"),
        lambda l: l.update(extra=1),
        lambda l: l.pop("built"),
    ],
)
def test_the_schema_file_refuses_what_it_can_state(schema, golden, change):
    broken = copy.deepcopy(golden)
    change(broken)
    assert list(schema.iter_errors(broken)) != []
    assert layer_format.validate(broken) != []


def test_the_enacting_act_is_enacted_and_a_later_acts_provision_is_an_amendment(golden):
    kinds = {(s["s"], s["k"]) for s in golden["spans"] if s["k"] in ("enacted", "amendment")}
    assert kinds == {
        ("pl-92-318", "enacted"),
        ("pl-93-568", "amendment"),
        ("pl-94-482", "amendment"),
    }


def test_a_section_that_a_note_says_was_restated_has_no_enacted_text(packet, answer):
    restated = copy.deepcopy(answer)
    assert restated["bases"][0]["at"] == "."
    restated["bases"][0].update(source="pl-94-482", basis="note", note="N3.2")
    built = check.build(packet, restated)
    assert built.faults == []
    assert "enacted" not in {span["k"] for span in built.layer["spans"]}


# ------------------------------------------------- a section asked in parts


def part_answers(pieces, answer):
    """The hand answer for the section as an answer for each part: the bases
    for the section, for `H*` and for the part's provisions and headings, and
    the marks and errors on the part's segments."""
    section = pieces[0].section

    def here(part, base):
        at = base["at"]
        if at in (".", "H*"):
            return True
        if at.startswith("H"):
            return at in part.segments
        return section.block_named(at).key in part.provisions

    return [
        {
            "bases": [base for base in answer["bases"] if here(piece.part, base)],
            **{
                member: [item for item in answer.get(member, []) if item["seg"] in piece.part.segments]
                for member in ("marks", "errors", "differences")
            },
        }
        for piece in pieces
    ]


def test_a_long_section_is_cut_at_its_provisions_into_parts(packet):
    assert parts.words(packet) == 925
    assert parts.split(packet, 925) == [packet] and parts.split(packet, None) == [packet]

    pieces = parts.split(packet, 300)
    section = packet.section
    assert [(piece.part.number, piece.part.of) for piece in pieces] == [(1, 4), (2, 4), (3, 4), (4, 4)]
    held = [sorted(piece.part.segments, key=lambda key: (key[0], int(key[1:]))) for piece in pieces]
    assert held[0] == ["H1", "H2", "H3", "H4", "S1", "S2", "S3"]
    assert held[3] == ["H12", "H13", "S17", "S18"]
    assert sorted(key for keys in held for key in keys) == sorted(segment.key for segment in section.segments)
    # A part's provisions are the ones in it and the ones around them.
    assert sorted(section.short(key) for key in pieces[1].part.provisions) == [
        ".", "a", "a/3", "a/4", "a/5", "a/6", "a/6/A", "a/6/B",
    ]  # fmt: skip
    assert "this request is for part 1: the provisions `a/1` and `a/2`, with the words of `a`" in pieces[0].part.says
    assert "that contains the part (`a`)" in pieces[1].part.says
    assert "this request is for part 4: the provisions `b` and `c`. " in pieces[3].part.says
    assert "contains the part" not in pieces[3].part.says


def test_a_request_for_a_part_holds_its_text_and_the_notes_that_bear_on_it(packet):
    pieces = parts.split(packet, 300)
    whole = attribute.render(packet)
    first, second, third, last = (attribute.render(piece) for piece in pieces)

    assert second.splitlines()[:5] == [*whole.splitlines()[:3], "PART 2 of 4", pieces[1].part.says]
    text = second.split("\nTEXT\n")[1].split("\n\nFOOTNOTES\n")[0].splitlines()
    assert [line.split(" | ")[0] for line in text] == ["H5", "S4", "H6", "S5", "H7", "S6", "H8", "S7", "S8", "S9"]
    assert all(line in whole.splitlines() for line in text)
    assert second.split("\nSOURCES\n")[1].split("\n\nNOTES\n")[0] == whole.split("\nSOURCES\n")[1].split("\n\nNOTES\n")[0]

    # `Subsec. (a)(6)(A).`, `Subsec. (a)(6) to (9).` and `Subsec. (a)(6).` are
    # given to the part that holds (a)(6), and the second to the part that
    # holds (a)(7) to (9) as well; `referred to in subsecs. (b) and (c)` to the last.
    given = lambda request: [line.split(" | ")[0] for line in request.split("\nNOTES\n")[1].splitlines() if line.startswith("N") and "." in line.split(" | ")[0]]
    assert given(whole) == ["N2.1", "N3.1", "N3.2", "N3.3", "N9.1"]
    assert given(first) == ["N9.1"]
    assert given(second) == ["N3.1", "N3.2", "N3.3", "N9.1"]
    assert given(third) == ["N3.2", "N9.1"]
    assert given(last) == ["N2.1", "N9.1"]
    # The Act the credit names first is in every part; an amending Act's
    # provision is in the parts that are given a paragraph that cites it.
    texts = lambda request: [line.split(" | ")[0] for line in request.split("\nSTATUTE TEXT\n")[1].splitlines() if " | ocr" in line]
    assert texts(whole) == ["pl-92-318", "pl-93-568", "pl-94-482", "pl-96-88", "pl-96-88", "pl-99-514"]
    assert texts(first) == ["pl-92-318", "pl-96-88", "pl-96-88"]
    assert texts(second) == texts(whole)
    assert texts(third) == ["pl-92-318", "pl-94-482", "pl-96-88", "pl-96-88"]


@pytest.mark.parametrize(
    "opening,provisions",
    [
        ("2025—Subsec. (b)(2). Pub. L. 118–273, § 2(b)(1), substituted", [("b", "2")]),
        ("Subsec. (e)(2)(C), (D)(i). Pub. L. 118–273, § 3(b), substituted", [("e", "2")]),
        ("Subsec. (c)(3) to (5). Pub. L. 108–203 redesignated", [("c", "3"), ("c", "4"), ("c", "5")]),
        ("Subsecs. (a), (c)(1) to (3). Pub. L. 1", [("a", None), ("c", "1"), ("c", "2"), ("c", "3")]),
        ("Subsecs. (x) to (bb). Pub. L. 1", [("x", None), ("y", None), ("z", None), ("aa", None), ("bb", None)]),
        ("1988—Subsecs. (b)(4)(A)(ii)(II), (c)(2)(A)(ii)(II). Pub. L. 100–647", [("b", "4"), ("c", "2")]),
        ("Subsecs. (h), (i). Pub. L. 98–21 redesignated", [("h", None), ("i", None)]),
        ("Subsec. (b)(1). Act Aug. 1, 1956, ch. 836, § 102(d)(1), inserted", [("b", "1")]),
        # A clause of the provision before or another subsection: not read.
        ("Subsecs. (b)(1)(A)(i), (ii). Pub. L. 1", None),
        ("Subsec. (a), concluding provisions. Pub. L. 1", None),
        ("Pub. L. 98–21, § 301(a)(6), inserted", None),
        ("1939—Act Aug. 10, 1939, amended section generally.", None),
        ("Par. (3). Pub. L. 1", None),
    ],
)
def test_the_provisions_the_opening_words_of_a_note_paragraph_name(opening, provisions):
    assert parts.named(opening) == provisions


def test_the_provisions_a_references_in_text_paragraph_names():
    assert parts.referred("This chapter, referred to in subsecs. (b) and (c), was in the original") == [("b", None), ("c", None)]
    assert parts.referred("Section 302 of the Act, referred to in subsec. (d)(2)(C)(ii)(I), probably means") == [("d", "2")]
    assert parts.referred("The Act, referred to in text, is act Aug. 14, 1935") is None


def test_the_sections_a_citation_lists_after_a_law():
    assert parts.sections_after(", §§ 307(a)(1), 308(b)(1), substituted “age 60”") == ["/s307/a/1", "/s308/b/1"]
    assert parts.sections_after(", §§ 306(c)(4), 308(b) (2), (3), inserted") == ["/s306/c/4", "/s308"]
    assert parts.sections_after(", §§ 108(a)–(c), 112(a), substituted") == ["/s108", "/s112/a"]
    assert parts.sections_after(", §§ 301–303, added") == []
    assert parts.sections_after(" substituted “x” for “y”") == []


def lettered(*subsections, notes=(), sources=()):
    """A packet for a section of one-sentence subsections, each `(letter,
    words)`, with an Amendments note of the paragraphs `notes`, each `(text,
    the provisions of Pub. L. 1–1 it cites)`."""
    xml = f'<section {NS} identifier="/us/usc/t0/s1"><num>§ 1.</num><heading> Name</heading>' + "".join(
        f'<subsection identifier="/us/usc/t0/s1/{letter}"><num>({letter})</num><content> {words}</content></subsection>'
        for letter, words in subsections
    ) + "</section>"
    note = Note(
        key="N1",
        index=0,
        topic="amendments",
        heading="Amendments",
        paragraphs=tuple(text for text, _ in notes),
        full=True,
        cites=tuple(tuple((f"/us/pl/1/1{below}", f"Pub. L. 1–1{words}") for below, words in cited) for _, cited in notes),
    )
    first = Source(id="pl-1-0", kind="law", label="Pub. L. 1–0", href="/us/pl/1/0", texts=(StatuteText("/us/pl/1/0/s1", None, "Pub. L. 1–0, § 1", "gpo", "x"),))
    return Packet("/us/usc/t0/s1", "0 U.S.C. 1", "Name", "1-1", "0" * 64, None, xml, text_of(xml), "(Pub. L. 1–0.)", (first, *sources, Source(EDITORS, "editors", "Code editors")), (note,))


FOUR = [("a", "one two three four"), ("b", "one two three four"), ("c", "one two three four"), ("d", "one two three four")]


def test_a_paragraph_goes_with_the_one_before_it_and_a_redesignated_subsection_with_its_old_letter():
    """Two parts, (a) and (b) then (c) and (d). A paragraph without opening
    words is on the provision of the paragraph before it; one that opens a
    year without naming a provision is for the whole section; (d) was (b)
    until 1990, so what a note says of (b) may be in either part."""
    amended = Source(
        id="pl-1-1",
        kind="law",
        label="Pub. L. 1–1",
        href="/us/pl/1/1",
        texts=tuple(StatuteText(f"/us/pl/1/1/{tail}", None, f"Pub. L. 1–1, § {tail}", "gpo", "x") for tail in ("s2", "s2/a", "s3", "s4", "s9")),
    )
    packet = lettered(
        *FOUR,
        notes=[
            ("1995—Subsec. (c). Pub. L. 1–1, § 3, inserted “x”.", [("/s3", ", § 3")]),
            ("Pub. L. 1–1, § 4, inserted “y”.", [("/s4", ", § 4")]),
            ("1990—Subsec. (d). Pub. L. 1–1, § 5, redesignated subsec. (b) as (d).", [("/s5", ", § 5")]),
            ("1985—Subsec. (a). Pub. L. 1–1, § 2(a), inserted “z”.", [("/s2/a", ", § 2(a)")]),
            ("Subsec. (b). Pub. L. 1–1, § 6, inserted “w”.", [("/s6", ", § 6")]),
            ("1980—Pub. L. 1–1, § 7, amended section generally.", [("/s7", ", § 7")]),
        ],
        sources=(amended,),
    )
    first, second = parts.split(packet, 12)
    assert [sorted(piece.part.left_out) for piece in (first, second)] == [["N1.1", "N1.2"], ["N1.4"]]
    # 1990 and 1985 open with paragraphs the second part is not given … and
    # the year stands before the paragraph that is.
    assert first.part.years == () and second.part.years == (("N1.5", "1985"),)
    assert "N1.5 | [1985] Subsec. (b). Pub. L. 1–1, § 6" in attribute.render(second)
    # § 2(a) holds what the first part's paragraph cites, so § 2 gives way to
    # it there; no paragraph cites § 9 or its section, so every part has it.
    left = lambda piece: sorted(href.removeprefix("/us/pl/1/1/") for _, href in piece.part.texts_left_out)
    assert left(first) == ["s2", "s3", "s4"]
    assert left(second) == ["s2", "s2/a"]


def test_a_subsection_of_another_section_is_no_redesignation_in_this_one():
    """42 U.S.C. 1395ww: former subsection (d) became subsection (j) of
    another section, so what a note says of (d) is not on this section's (j)."""
    moved = (
        "1983—Subsec. (a). Pub. L. 1–1, § 3, added subsec. (a) and redesignated former subsec. (a), relating to "
        "charges, as subsec. (c) of section 1814 of act Aug. 14, 1935, which is classified to subsec. (c) of section 1395f of this title."
    )
    packet = lettered(
        *FOUR,
        notes=[(moved, [("/s3", ", § 3")]), ("1980—Subsec. (a). Pub. L. 1–1, § 4, inserted “y”.", [("/s4", ", § 4")])],
    )
    first, second = parts.split(packet, 12)
    assert [sorted(piece.part.left_out) for piece in (first, second)] == [[], ["N1.1", "N1.2"]]
    here = moved.replace("as subsec. (c) of section 1814 of act Aug. 14, 1935, which is classified to subsec. (c) of section 1395f of this title", "as subsec. (c)")
    packet = lettered(*FOUR, notes=[(here, [("/s3", ", § 3")]), ("1980—Subsec. (a). Pub. L. 1–1, § 4, inserted “y”.", [("/s4", ", § 4")])])
    first, second = parts.split(packet, 12)
    assert [sorted(piece.part.left_out) for piece in (first, second)] == [[], []]


def test_a_provision_out_of_its_series_stays_with_the_one_before_it():
    """42 U.S.C. 405: the Code's file has clauses (ii) and (iii) of subsection
    (j)(6)(C) as provisions of the section, after (j)."""
    four = "one two three four"
    packet = lettered(
        ("a", four), ("j", four), ("ii", "one two"), ("iii", "one two"), ("k", four), ("l", four), ("m", four),
        notes=[
            ("1995—Subsec. (j)(6)(C)(ii). Pub. L. 1–1, § 3, inserted “x”.", [("/s3", ", § 3")]),
            ("Subsec. (l). Pub. L. 1–1, § 4, inserted “y”.", [("/s4", ", § 4")]),
        ],
    )  # fmt: skip
    pieces = parts.split(packet, 12)
    short = lambda piece: sorted(packet.section.short(key) for key in piece.part.provisions)
    assert [short(piece) for piece in pieces] == [[".", "a"], [".", "ii", "iii", "j"], [".", "k", "l"], [".", "m"]]
    assert "part 2: the provisions `j`, `ii` and `iii`. " in pieces[1].part.says
    assert [sorted(piece.part.left_out) for piece in pieces] == [["N1.1", "N1.2"], ["N1.2"], ["N1.1"], ["N1.1", "N1.2"]]


def test_the_answers_to_the_parts_join_into_the_answer_for_the_section(packet, answer, golden):
    pieces = parts.split(packet, 300)
    answers = part_answers(pieces, answer)
    for piece, given in zip(pieces, answers):
        built = check.build(piece, given)
        assert built.faults == [] and built.layer is not None

    joined, findings = parts.join(packet, pieces, answers)
    assert findings == [[], [], [], []]
    assert [base["at"] for base in joined["bases"]] == [".", "a/6", "a/7", "a/8", "a/9", "H*"]
    assert joined["marks"] == answer["marks"]
    layer = check.build(packet, joined).layer
    assert {**layer, "built": golden["built"]} == golden


def test_an_answer_for_a_part_names_its_own_segments_and_provisions(packet, answer):
    pieces = parts.split(packet, 300)
    first = part_answers(pieces, answer)[0]
    elsewhere = next(mark for mark in answer["marks"] if mark["seg"] not in pieces[0].part.segments)
    wrong = {
        **first,
        "bases": [*first["bases"], {"at": "a/6", "source": "pl-93-568", "basis": "note", "note": "N3.3"}, {"at": "H12", "source": "ed", "basis": "statute", "note": ""}],
        "marks": [*first["marks"], elsewhere],
    }
    faults = check.build(pieces[0], wrong).faults
    assert f"B{len(first['bases']) + 1}: 'a/6' is a provision of another part" in faults
    assert f"B{len(first['bases']) + 2}: H12 is a heading of another part" in faults
    assert f"M{len(first['marks']) + 1}: {elsewhere['seg']} is a segment of another part" in faults
    # A provision that contains the part can be given a base.
    around = {**first, "bases": [*first["bases"], {"at": "a", "source": "pl-92-318", "basis": "credit", "note": ""}]}
    assert check.build(pieces[0], around).faults == []


def test_parts_that_give_a_provision_they_share_different_bases_each_have_a_finding(packet, answer):
    pieces = parts.split(packet, 300)
    answers = part_answers(pieces, answer)
    answers[1] = {**answers[1], "bases": [*answers[1]["bases"], {"at": "a", "source": "pl-94-482", "basis": "note", "note": "N3.2"}]}
    _, findings = parts.join(packet, pieces, answers)
    assert findings[3] == []  # (b) and (c) are no part of (a)
    assert findings[0] == findings[1] == findings[2] and len(findings[0]) == 1
    assert findings[0][0].startswith(
        "the parts of the section are answered apart, and their answers give the provision `a` different bases: "
        "part 1 gives pl-92-318 (credit, as the base of `.`); part 2 gives pl-94-482 (note N3.2); "
        "part 3 gives pl-92-318 (credit, as the base of `.`). A provision has one base"
    )


def test_a_heading_keeps_the_source_its_own_part_gives_it(packet, answer, golden):
    """`H*` is the editors' in three parts, and the last part says its two
    headings are the Act's: the joined answer names those two."""
    pieces = parts.split(packet, 300)
    answers = part_answers(pieces, answer)
    answers[3] = {**answers[3], "bases": [{"at": ".", "source": "pl-92-318", "basis": "credit", "note": ""}]}
    joined, findings = parts.join(packet, pieces, answers)
    assert findings == [[], [], [], []]
    named = [(base["at"], base["source"], base["basis"]) for base in joined["bases"] if base["at"].startswith("H")]
    assert named == [("H*", "ed", "statute"), ("H12", "pl-92-318", "credit"), ("H13", "pl-92-318", "credit")]
    layer = check.build(packet, joined).layer
    theirs = [span["s"] for span in layer["spans"] if span["t"].strip() in ("Institution of higher education defined",)]
    assert layer is not None and len(layer["spans"]) != len(golden["spans"])
    assert all(source == "pl-92-318" for source in theirs)


def in_parts(tmp_path, monkeypatch, **described):
    """The arguments of `run --set long --session` for a set of 20 U.S.C.
    1681 asked in parts of at most 300 words."""
    import shutil

    import provenance.__main__ as cli

    monkeypatch.setattr(batches, "client", lambda: pytest.fail("a session run sends nothing"))
    monkeypatch.setattr(cli, "DATA", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path / "package")
    shutil.copytree(FIXTURES / "cache", tmp_path / "cache")
    (tmp_path / "package" / "sets").mkdir(parents=True)
    descriptor = {"id": "long", "title": "One section in parts", "parts": 300, "sections": ["20 U.S.C. 1681"], **described}
    (tmp_path / "package" / "sets" / "long.json").write_text(json.dumps(descriptor), encoding="utf-8")
    given = {"citation": None, "set": "long", "offline": True, "model": attribute.MODEL, "effort": None, "direct": False, "count_stored": True, "session": True}
    return type("Args", (), given)()


def answer_pending(tmp_path, step, respond):
    """Write an answer for each request that waits, and return the requests."""
    waiting = json.loads((tmp_path / "session" / "long" / "pending.json").read_text(encoding="utf-8"))
    assert {asked["step"] for asked in waiting} == {step}
    for asked in waiting:
        Path(asked["answer"]).write_text(json.dumps(respond(asked)), encoding="utf-8")
    return waiting


def test_a_run_asks_a_long_section_in_parts_and_builds_one_layer(packet, answer, golden, tmp_path, monkeypatch):
    args = in_parts(tmp_path, monkeypatch)
    pieces = parts.split(packet, 300)
    answers = dict(zip((f"{slug(packet)}.p{n}of4" for n in range(1, 5)), part_answers(pieces, answer)))
    entries = {name: check.build(piece, answers[name]).entries for name, piece in zip(answers, pieces)}

    with pytest.raises(batches.Pending):
        command_run(args)
    asked = answer_pending(tmp_path, "attribute", lambda request: answers[request["name"]])
    assert [request["name"] for request in asked] == list(answers)
    assert Path(asked[2]["request"]).read_text(encoding="utf-8") == attribute.render(pieces[2])

    with pytest.raises(batches.Pending):
        command_run(args)
    asked = answer_pending(tmp_path, "review", lambda request: confirmed(entries[request["name"]]))
    assert len(asked) == 4
    assert Path(asked[1]["request"]).read_text(encoding="utf-8") == review.params(pieces[1], entries[asked[1]["name"]])["messages"][0]["content"]

    command_run(args)
    report = json.loads((tmp_path / "sets" / "long" / "report.json").read_text(encoding="utf-8"))
    assert (report["sections"], report["passed"], report["held"]) == (1, 1, 0)
    assert report["answers"] == {"attribute": 4, "revise": 0, "review": 4}
    entry = report["by_section"][slug(packet)]
    assert list(report["by_section"]) == [slug(packet)]
    assert (entry["section"], entry["parts"], entry["status"]) == ("20 U.S.C. 1681", 4, "passed")
    assert [part["section"] for part in entry["by_part"]] == [f"20 U.S.C. 1681, part {n}" for n in range(1, 5)]
    assert entry["counts"]["marks"] == len(answer["marks"]) and entry["spans"] == len(golden["spans"])
    layer = json.loads((tmp_path / "sets" / "long" / f"{slug(packet)}.layer.json").read_text(encoding="utf-8"))
    assert {**layer, "built": golden["built"]} == golden
    assert sorted(path.name for path in (tmp_path / "sets" / "long").glob("*.layer.json")) == [f"{slug(packet)}.layer.json"]


def test_parts_that_disagree_are_returned_with_what_the_others_give(packet, answer, golden, tmp_path, monkeypatch):
    args = in_parts(tmp_path, monkeypatch)
    pieces = parts.split(packet, 300)
    answers = dict(zip((f"{slug(packet)}.p{n}of4" for n in range(1, 5)), part_answers(pieces, answer)))
    second = f"{slug(packet)}.p2of4"
    differs = {**answers[second], "bases": [*answers[second]["bases"], {"at": "a", "source": "pl-94-482", "basis": "note", "note": "N3.2"}]}

    with pytest.raises(batches.Pending):
        command_run(args)
    answer_pending(tmp_path, "attribute", lambda request: differs if request["name"] == second else answers[request["name"]])
    with pytest.raises(batches.Pending):
        command_run(args)
    # The three parts of (a) go back; the part that holds (b) and (c) is reviewed.
    waiting = json.loads((tmp_path / "session" / "long" / "pending.json").read_text(encoding="utf-8"))
    assert sorted((asked["step"], asked["name"][-5:]) for asked in waiting) == [("revise", "p1of4"), ("revise", "p2of4"), ("revise", "p3of4")]
    said = Path(waiting[1]["request"]).read_text(encoding="utf-8")
    assert "\nFINDINGS\n- the parts of the section are answered apart, and their answers give the provision `a` different bases: " in said
    for asked in waiting:
        Path(asked["answer"]).write_text(json.dumps(answers[asked["name"]]), encoding="utf-8")

    entries = {name: check.build(piece, answers[name]).entries for name, piece in zip(answers, pieces)}
    with pytest.raises(batches.Pending):
        command_run(args)
    answer_pending(tmp_path, "review", lambda request: confirmed(entries[request["name"]]))
    command_run(args)
    report = json.loads((tmp_path / "sets" / "long" / "report.json").read_text(encoding="utf-8"))
    entry = report["by_section"][slug(packet)]
    assert entry["status"] == "passed" and entry["revised"] is True
    assert [part["revised"] for part in entry["by_part"]] == [True, True, True, False]
    layer = json.loads((tmp_path / "sets" / "long" / f"{slug(packet)}.layer.json").read_text(encoding="utf-8"))
    assert {**layer, "built": golden["built"]} == golden


def test_a_section_is_held_while_one_of_its_parts_is(packet, answer, tmp_path, monkeypatch):
    args = in_parts(tmp_path, monkeypatch)
    pieces = parts.split(packet, 300)
    answers = dict(zip((f"{slug(packet)}.p{n}of4" for n in range(1, 5)), part_answers(pieces, answer)))
    entries = {name: check.build(piece, answers[name]).entries for name, piece in zip(answers, pieces)}
    third = f"{slug(packet)}.p3of4"

    def reviewed(request):
        verdicts = confirmed(entries[request["name"]])
        if request["name"] == third:
            verdicts["verdicts"][0] = {"id": verdicts["verdicts"][0]["id"], "verdict": "dispute", "reason": "Not the enacting Act."}
        return verdicts

    for step, respond in (("attribute", lambda request: answers[request["name"]]), ("review", reviewed), ("revise", lambda request: answers[request["name"]])):
        with pytest.raises(batches.Pending):
            command_run(args)
        answer_pending(tmp_path, step, respond)
    command_run(args)  # the same answer has the same review, which is read from the store
    report = json.loads((tmp_path / "sets" / "long" / "report.json").read_text(encoding="utf-8"))
    entry = report["by_section"][slug(packet)]
    assert (report["passed"], report["held"], entry["status"]) == (0, 1, "held")
    assert entry["held_for"] == ["part 3: the review disputes it after one return"]
    assert not list((tmp_path / "sets" / "long").glob("*.layer.json"))


def test_a_finding_in_the_descriptor_is_for_the_part_it_names(packet, answer, golden, tmp_path, monkeypatch):
    args = in_parts(tmp_path, monkeypatch, findings={"20 U.S.C. 1681, part 2": ["The heading is the editors'."]}, review="informed")
    pieces = parts.split(packet, 300)
    answers = dict(zip((f"{slug(packet)}.p{n}of4" for n in range(1, 5)), part_answers(pieces, answer)))
    entries = {name: check.build(piece, answers[name]).entries for name, piece in zip(answers, pieces)}
    for step in ("attribute", "review"):
        with pytest.raises(batches.Pending):
            command_run(args)
        answer_pending(tmp_path, step, (lambda request: answers[request["name"]]) if step == "attribute" else (lambda request: confirmed(entries[request["name"]])))
    with pytest.raises(batches.Pending):
        command_run(args)
    (asked,) = answer_pending(tmp_path, "revise", lambda request: answers[request["name"]])
    assert asked["name"].endswith(".p2of4")
    assert "- a reader of the set: The heading is the editors'." in Path(asked["request"]).read_text(encoding="utf-8")
    with pytest.raises(batches.Pending):
        command_run(args)
    (asked,) = answer_pending(tmp_path, "review", lambda request: confirmed(entries[request["name"]]))
    assert "A READER'S FINDINGS" in Path(asked["request"]).read_text(encoding="utf-8")
    command_run(args)
    report = json.loads((tmp_path / "sets" / "long" / "report.json").read_text(encoding="utf-8"))
    entry = report["by_section"][slug(packet)]
    assert entry["status"] == "passed" and entry["by_part"][1]["returned_for"] == ["The heading is the editors'."]
    layer = json.loads((tmp_path / "sets" / "long" / f"{slug(packet)}.layer.json").read_text(encoding="utf-8"))
    assert {**layer, "built": golden["built"]} == golden


def test_an_answer_file_for_a_part_is_checked_against_the_part(packet, answer, tmp_path, monkeypatch, capsys):
    import shutil

    import provenance.__main__ as cli

    monkeypatch.setattr(cli, "DATA", tmp_path)
    shutil.copytree(FIXTURES / "cache", tmp_path / "cache")
    pieces = parts.split(packet, 300)
    path = tmp_path / "answer.json"
    path.write_text(json.dumps(part_answers(pieces, answer)[1]), encoding="utf-8")

    def check_answer(**given):
        cli.command_check_answer(type("Args", (), {"citation": "20 U.S.C. 1681", "review": None, "path": str(path), "words": 300, **given})())
        return capsys.readouterr().out

    assert check_answer(part=2).startswith("ok: ")
    with pytest.raises(SystemExit):
        check_answer(part=1)
    assert "is a segment of another part" in capsys.readouterr().out
    # N3.1 is `Subsec. (a)(6)(A).`: the first part's request leaves it out.
    first = part_answers(pieces, answer)[0]
    first["bases"][0] = {**first["bases"][0], "basis": "note", "note": "N3.1"}
    assert check.build(pieces[0], first).faults == []
    path.write_text(json.dumps(first), encoding="utf-8")
    with pytest.raises(SystemExit):
        check_answer(part=1)
    assert capsys.readouterr().out == "fault: B1: N3.1 is a note paragraph this part's request does not give\n"
    with pytest.raises(SystemExit, match="the section has no part 5 at 300 words"):
        check_answer(part=5)
