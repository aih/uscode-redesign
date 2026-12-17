"""The amending Acts of a section, counted from its source credit (ADR-0125).

The credits here are written the way the Code writes them, through the parser
layer's `apparatus`, so a count is tested on the text and references the
program reads. The test at the bottom holds
`docs/verification/amendment-counts.json` equal to a fresh run on the fixtures.
"""

import csv
import gzip
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

from ingest.parser import iter_sections, parser_for_fragment

REPO_ROOT = Path(__file__).resolve().parent.parent
NS1 = 'xmlns="http://xml.house.gov/schemas/uslm/1.0"'


def _load():
    spec = importlib.util.spec_from_file_location(
        "amendment_counts", REPO_ROOT / "scripts" / "amendment_counts.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["amendment_counts"] = module
    spec.loader.exec_module(module)
    return module


amendment_counts = _load()


def pl(congress: int, number: int, rest: str = "") -> str:
    words = f"Pub. L. {congress}–{number}{rest}"
    return f'<ref href="/us/pl/{congress}/{number}">{words}</ref>'


def act(day: str, chapter: int, words: str) -> str:
    return f'<ref href="/us/act/{day}/ch{chapter}">{words}, ch. {chapter}</ref>'


def stat(volume: int, page: int) -> str:
    return f'<ref href="/us/stat/{volume}/{page}">{volume} Stat. {page}</ref>'


def count_of(credit: str, notes: str = ""):
    xml = (
        f'<section {NS1} identifier="/us/usc/t0/s1"><num>§ 1.</num><heading>Name</heading>'
        f"<content>Text.</content><sourceCredit>({credit}.)</sourceCredit>{notes}</section>"
    )
    apparatus = parser_for_fragment(xml).apparatus(xml)
    return amendment_counts.count(apparatus.credit, apparatus.credit_refs), apparatus


def test_acts_after_the_first_are_amending_acts():
    found, _ = count_of(
        f"{act('1938-06-25', 676, 'June 25, 1938')}, § 6, {stat(52, 1062)}; "
        f"{act('1949-10-26', 736, 'Oct. 26, 1949')}, § 6, {stat(63, 912)}; "
        f"{pl(87, 30, ', § 5')}, May 5, 1961, {stat(75, 67)}; "
        f"{pl(114, 187, ', title IV, § 404')}, June 30, 2016, {stat(130, 586)}"
    )
    assert found.citations == 4
    assert found.acts == ("act-1949-10-26-ch736", "pl-87-30", "pl-114-187")
    assert found.other == ()
    assert (found.enacted, found.last) == (1938, 2016)


def test_a_section_with_one_citation_has_no_amending_act():
    found, _ = count_of(f"{pl(93, 205, ', § 7')}, Dec. 28, 1973, {stat(87, 892)}")
    assert (found.citations, found.acts, found.enacted, found.last) == (1, (), 1973, None)


def test_the_act_after_as_added_is_where_the_section_came_from():
    found, _ = count_of(
        f"{act('1935-08-14', 531, 'Aug. 14, 1935')}, title XVIII, § 1862, as added "
        f"{pl(89, 97, ', title I, § 102(a)')}, July 30, 1965, {stat(79, 325)}; "
        f"amended {pl(90, 248, ', title I, § 127(b)')}, Jan. 2, 1968, {stat(81, 846)}"
    )
    assert found.acts == ("pl-90-248",)
    assert (found.enacted, found.last) == (1965, 1968)


def test_as_added_and_amended_names_one_act_the_section_came_from():
    found, _ = count_of(
        f"{pl(91, 513, ', title II, § 413')}, as added and amended "
        f"{pl(98, 473, ', title II')}, §§ 303, 2301(d)–(f), Oct. 12, 1984, {stat(98, 2044)}; "
        f"{pl(99, 570, ', title I')}, §§ 1153(b), 1864, Oct. 27, 1986, {stat(100, 3207)}"
    )
    assert found.acts == ("pl-99-570",)
    assert found.enacted == 1984


def test_added_and_amended_by_the_first_act_counts_no_amendment_for_it():
    found, _ = count_of(
        f"Added and amended {pl(113, 291, ', div. A, title IX, § 901(b)(1)')}, Dec. 19, 2014, "
        f"{stat(128, 3463)}; {pl(114, 328, ', div. A, title IX, § 902(a)')}, Dec. 23, 2016, {stat(130, 2343)}"
    )
    assert found.acts == ("pl-114-328",)
    assert found.enacted == 2014


def test_an_act_after_as_amended_in_the_first_citation_is_an_amending_act():
    found, _ = count_of(
        f"{pl(93, 344, ', title III, § 313')}, formerly {pl(99, 272, ', title XX, § 20001')}, "
        f"Apr. 7, 1986, {stat(100, 390)}, as amended {pl(99, 509, ', title VII, § 7006')}, "
        f"Oct. 21, 1986, {stat(100, 1949)}; renumbered § 313 of {pl(93, 344)} and amended "
        f"{pl(101, 508, ', title XIII, § 13214(a)')}, Nov. 5, 1990, {stat(104, 1388)}"
    )
    assert found.acts == ("pl-99-509", "pl-101-508")
    assert (found.enacted, found.last) == (1986, 1990)


def test_two_acts_of_one_later_citation_are_two_amending_acts():
    found, _ = count_of(
        f"{pl(89, 554, ', § 1')}, Sept. 6, 1966, {stat(80, 461)}; "
        f"{pl(99, 500, ', § 101(c)')}, Oct. 18, 1986, {stat(100, 1783)}, and "
        f"{pl(99, 591, ', § 101(c)')}, Oct. 30, 1986, {stat(100, 3341)}; "
        f"{pl(99, 500, ', § 101(m)')}, Oct. 18, 1986, {stat(100, 1783)}"
    )
    assert found.citations == 3
    assert found.acts == ("pl-99-500", "pl-99-591")


def test_a_plan_an_order_and_a_proclamation_are_other_instruments():
    found, _ = count_of(
        f"{act('1916-07-17', 247, 'July 17, 1916')}, § 4, {stat(39, 386)}; "
        "Ex. Ord. No. 6166, § 2, June 10, 1933; "
        f"1946 Reorg. Plan No. 3, § 403, eff. July 16, 1946, 11 F.R. 7876, {stat(60, 1100)}; "
        f"Proc. No. 2695, eff. July 4, 1946, 11 F.R. 7517, {stat(60, 1352)}; "
        f"{pl(86, 231)}, Sept. 8, 1959, {stat(73, 466)}"
    )
    assert found.acts == ("pl-86-231",)
    assert found.other == ("Ex. Ord. No. 6166", "1946 Reorg. Plan No. 3", "Proc. No. 2695")
    assert found.last == 1959


def test_the_revised_statutes_and_a_numbered_resolution_are_acts():
    found, _ = count_of(
        f"R.S. § 4807; {act('1907-03-04', 2907, 'Mar. 4, 1907')}, {stat(34, 1269)}; "
        f"June 11, 1906, No. 27, § 1, {stat(34, 831)}"
    )
    assert found.enacted == amendment_counts.REVISED_STATUTES_YEAR
    assert found.acts == ("act-1907-03-04-ch2907", "res-June 11, 1906-no27")
    first, _ = count_of(
        f"Joint Res. No. 9, Jan. 27, 1894, {stat(28, 577)}; {act('1934-06-07', 426, 'June 7, 1934')}, {stat(48, 926)}"
    )
    assert (first.enacted, first.acts) == (1894, ("act-1934-06-07-ch426",))


def test_a_public_law_printed_with_no_reference_is_an_act():
    found, _ = count_of(
        f"{act('1952-06-27', 477, 'June 27, 1952')}, title I, § 104, {stat(66, 174)}; "
        f"Pub. L. 87-510, § 4(a)(2), June 28, 1962, {stat(76, 123)}"
    )
    assert found.acts == ("pl-87-510",)
    assert found.last == 1962


def test_a_semicolon_inside_brackets_does_not_end_a_citation():
    credit = "(Pub. L. 106–113, div. B, § 1000(a)(7) [div. A, § 201; § 202], Nov. 29, 1999, 113 Stat. 1536; Pub. L. 107–1.)"
    spans = amendment_counts.citations(credit)
    assert [credit[a:b].strip(" .")[:14] for a, b in spans] == ["Pub. L. 106–11", "Pub. L. 107–1"]


def test_changes_noted_are_the_paragraphs_of_the_amendments_note():
    notes = (
        '<notes type="uscNote"><note topic="amendments"><heading>Amendments</heading>'
        "<p>2016—Subsec. (a). Pub. L. 114–187 added par. (2).</p>"
        "<p>Subsec. (b). Pub. L. 114–187 struck out par. (3).</p>"
        "<p>1961—Pub. L. 87–30 amended section generally.</p></note>"
        '<note topic="effectiveDateOfAmendment"><heading>Effective Date</heading><p>One.</p></note></notes>'
    )
    _, apparatus = count_of(f"{pl(87, 30)}, May 5, 1961, {stat(75, 67)}", notes)
    assert amendment_counts.changes_noted(apparatus) == 3


def test_a_fixture_section_counts_its_two_amending_acts():
    path = REPO_ROOT / "tests" / "fixtures" / "usc16_slice.xml"
    files = amendment_counts.build([path])
    rows = {row["identifier"]: row for row in files[0]["rows"]}
    assert files[0]["release_point"] == "119-102not101"
    assert files[0]["sections"] == len(list(iter_sections(str(path))))
    row = rows["/us/usc/t16/s45f"]
    assert row["citation"] == "16 U.S.C. 45f"
    assert (row["enacted"], row["amending_acts"], row["last_amended"]) == (1978, 2, 2004)
    row = rows["/us/usc/t16/s17j–2"]
    assert (row["enacted"], row["amending_acts"], row["last_amended"]) == (1946, 4, 2014)


def test_the_rows_are_ranked_and_written_as_csv(tmp_path):
    files = amendment_counts.build([REPO_ROOT / relative for relative in amendment_counts.FIXTURES])
    rows = amendment_counts.ranked(files)
    numbers = [row["amending_acts"] for row in rows]
    assert numbers == sorted(numbers, reverse=True)
    out = tmp_path / "counts.csv"
    amendment_counts.write_csv(rows, out)
    with out.open(encoding="utf-8", newline="") as handle:
        written = list(csv.DictReader(handle))
    assert list(written[0]) == [
        "citation",
        "identifier",
        "heading",
        "status",
        "enacted",
        "amending_acts",
        "other_instruments",
        "last_amended",
        "changes_noted",
    ]
    assert len(written) == len(rows)
    assert written[0]["citation"] == "1 U.S.C. 112b"


def test_a_layer_is_joined_by_the_content_hash_of_the_section(tmp_path):
    path = REPO_ROOT / "tests" / "fixtures" / "usc16_slice.xml"
    record = next(r for r in iter_sections(str(path)) if r.identifier == "/us/usc/t16/s45f")
    content_hash = hashlib.sha256(record.content_key.encode("utf-8")).hexdigest()
    key = f"objects/sources/{content_hash[:2]}/{content_hash}.0000000000000000.json.gz"
    layer = {
        "spans": [
            {"t": "a", "s": "pl-95-625", "k": "enacted"},
            {"t": "b", "s": "pl-103-437", "k": "amendment"},
            {"t": "c", "s": "pl-103-437", "k": "amendment"},
            {"t": "d", "s": "pl-108-447", "k": "amendment"},
            {"t": "e", "s": "ed", "k": "editorial"},
        ]
    }
    (tmp_path / key).parent.mkdir(parents=True)
    with gzip.open(tmp_path / key, "wt", encoding="utf-8") as handle:
        json.dump(layer, handle)
    for set_id in ("a-set", "b-set"):
        (tmp_path / "sets" / set_id).mkdir(parents=True)
        manifest = {
            "id": set_id,
            "members": [{"layer": "sources", "content_hash": content_hash, "key": key}],
        }
        with gzip.open(tmp_path / "sets" / set_id / "manifest.json.gz", "wt", encoding="utf-8") as handle:
            json.dump(manifest, handle)

    files = amendment_counts.build([path], tmp_path)
    rows = {row["identifier"]: row for row in files[0]["rows"]}
    assert (rows["/us/usc/t16/s45f"]["layer"], rows["/us/usc/t16/s45f"]["acts_in_text"]) == ("b-set", 2)
    assert (rows["/us/usc/t16/s45e"]["layer"], rows["/us/usc/t16/s45e"]["acts_in_text"]) == ("", None)


def test_the_committed_artifact_is_current():
    files = amendment_counts.build([REPO_ROOT / relative for relative in amendment_counts.FIXTURES])
    report = amendment_counts.summary(files, 25)
    assert amendment_counts.render(report) == amendment_counts.OUT.read_text(encoding="utf-8")
