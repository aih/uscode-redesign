"""`python -m provenance`: the layer pipeline from the command line.

    python -m provenance collect "20 U.S.C. 1681"   one section's packet, as the model reads it
    python -m provenance sizes --set pilot           the size of every request in a set
    python -m provenance run --set pilot             steps 1 to 4, with a report of tokens and cost
    python -m provenance publish --set pilot         the passed layers in the layout they are stored in
    python -m provenance record --set t20-ch38       a staged set on the site, into its descriptor
    python -m provenance check-answer CITATION FILE  an answer written by hand or by a session, checked
    python -m provenance names                       the laws' names in a store's layers, as they are read now
    python -m provenance refresh --write             layers carried to the versions the site serves now

`run --session` sends nothing: it writes each request under
`session/{set}/` in the work directory and exits 75, and reads the answers
written there on its next run. A set's descriptor may hold `findings`, what a
reader of a section found in it: the run returns that section once more with
them after the review's own return, and reviews what comes back (ADR-0106).

A descriptor's `parts` is the most words of text one request holds: a section
with more is asked in parts, each with a request, a return and a review of its
own, and the section's layer is built from the parts' answers joined
(ADR-0132). A finding for one part is listed under `42 U.S.C. 402, part 2`.

`refresh` reads which sections of the titles that have layers have none for
the version the site serves. A section whose newer version has the material
of the version its layer was built on takes that layer, in a set written under
the store, and every other one is listed in a set to be built, which
`refresh --build` builds (ADR-0141).

`run --wait SECONDS` stops waiting for a batch after that long and exits with
status 75. The same command, run again, reads the batch's results and goes on
from there. `LAYERS_WORK_DIR` names the directory the commands keep their
files in, `data/layers` when it is not set.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import http.client
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from provenance import attribute, batches, check, parts, publish, refresh, review
from provenance import layer as layer_format
from provenance.collect import CODE_API, Packet, act_name, collect
from provenance.cost import Usage
from provenance.http import USER_AGENT, Fetcher, quote

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("LAYERS_WORK_DIR") or ROOT.parent / "data" / "layers")

SITE = "https://uscode.linkedlegislation.org"

#: The exit status of a run that stopped waiting for its batch (EX_TEMPFAIL).
WAITING = 75


def load_set(name: str) -> dict[str, Any]:
    path = ROOT / "sets" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def slug(packet: Packet) -> str:
    return packet.identifier.removeprefix("/us/usc/").replace("/", "-").replace("–", "-")


def packets_for(args: argparse.Namespace, fetcher: Fetcher) -> list[Packet]:
    citations = list(args.citation or [])
    if args.set:
        citations += load_set(args.set)["sections"]
    if not citations:
        raise SystemExit("name a section or a --set")
    at_once = min(getattr(args, "at_once", None) or 1, len(citations))
    if at_once < 2 or fetcher.offline:
        return [collect(citation, fetcher) for citation in citations]
    # Several sections at once, each read by one thread through the one
    # fetcher (ADR-0135). The packets come back in the order asked for.
    pool = ThreadPoolExecutor(max_workers=at_once)
    try:
        return list(pool.map(lambda citation: collect(citation, fetcher), citations))
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def asked(args: argparse.Namespace, sections: dict[str, Packet]) -> tuple[dict[str, Packet], dict[str, list[str]]]:
    """(what a set's requests are about, by name; the names of the parts of
    each section that is asked in parts). A section is asked whole unless the
    set's descriptor gives `parts` and the section's text is longer."""
    limit = load_set(args.set).get("parts") if getattr(args, "set", None) else getattr(args, "words", None)
    units: dict[str, Packet] = {}
    members: dict[str, list[str]] = {}
    for name, packet in sections.items():
        pieces = parts.split(packet, limit)
        if len(pieces) == 1:
            units[name] = packet
            continue
        members[name] = [f"{name}.p{piece.part.number}of{piece.part.of}" for piece in pieces]  # type: ignore[union-attr]
        units.update(zip(members[name], pieces))
    return units, members


def plain(citation: str) -> str:
    """A citation with a hyphen for the Code's en dash, and single spaces."""
    return " ".join(citation.replace("–", "-").split())


def reader_findings(set_id: str, packets: dict[str, Packet]) -> dict[str, list[str]]:
    """The `findings` of a set's descriptor by section name: what someone who
    read a section of the set found in it, in sentences."""
    listed = load_set(set_id).get("findings") or {}
    names = {plain(parts.label(packet)): name for name, packet in packets.items()}
    unknown = [citation for citation in listed if plain(citation) not in names]
    if unknown:
        raise SystemExit(f"findings for a section the set does not hold: {', '.join(unknown)}")
    return {names[plain(citation)]: list(found) for citation, found in listed.items() if found}


def command_collect(args: argparse.Namespace) -> None:
    fetcher = Fetcher(DATA / "cache", offline=args.offline)
    units, _ = asked(args, {slug(packet): packet for packet in packets_for(args, fetcher)})
    wanted = getattr(args, "part", None)
    for packet in units.values():
        if wanted and (packet.part is None or packet.part.number != wanted):
            continue
        sys.stdout.write(attribute.render(packet))
        for warning in packet.warnings if packet.part is None or packet.part.number == 1 else ():
            print(f"warning: {warning}", file=sys.stderr)


def command_sizes(args: argparse.Namespace) -> None:
    fetcher = Fetcher(DATA / "cache", offline=args.offline)
    packets, _ = asked(args, {slug(packet): packet for packet in packets_for(args, fetcher)})
    system = attribute.prompt(attribute.PROMPT)
    count = batches.have_key() and not args.no_count
    rows = []
    for packet in packets.values():
        text = attribute.render(packet)
        held = [s for s in packet.section.segments if packet.part is None or s.key in packet.part.segments]
        row: dict[str, Any] = {
            "section": parts.label(packet),
            "segments": len(held),
            "sources": len(packet.sources) - 1,
            "text_chars": sum(len(s.view) for s in held),
            "packet_chars": len(text),
            "packet_words": len(text.split()),
        }
        if count:
            row["input_tokens"] = batches.count_tokens(attribute.params(packet))
        rows.append(row)
    words = [row["packet_words"] for row in rows]
    summary: dict[str, Any] = {
        "sections": len(rows),
        "instructions_words": len(system.split()),
        "packet_words": sum(words),
        "packet_words_median": statistics.median(words),
        "packet_chars": sum(row["packet_chars"] for row in rows),
        "text_chars": sum(row["text_chars"] for row in rows),
    }
    if count:
        summary["input_tokens"] = sum(row["input_tokens"] for row in rows)
    print(json.dumps({"summary": summary, "sections": rows}, ensure_ascii=False, indent=1))


def _parse(record: dict[str, Any]) -> dict[str, Any] | None:
    if record.get("failed") or record.get("stop_reason") not in ("end_turn", "stop_sequence"):
        return None
    try:
        parsed = json.loads(record["text"])
    except (KeyError, json.JSONDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def command_run(args: argparse.Namespace) -> None:
    refresh = (CODE_API,) if getattr(args, "refresh", False) else ()
    fetcher = Fetcher(DATA / "cache", offline=args.offline, refresh=refresh)
    store = batches.Store(DATA / "model")
    out = DATA / "sets" / (args.set or "adhoc")
    out.mkdir(parents=True, exist_ok=True)
    sections = {slug(packet): packet for packet in packets_for(args, fetcher)}
    # What the requests are about: a section, or one part of a section the
    # set asks in parts. `members` names the parts of each such section.
    packets, members = asked(args, sections)
    for url in fetcher.failed:
        print(f"answered 500 at every try, read as no answer: {url}", file=sys.stderr)
    options = {"model": args.model, "effort": args.effort}
    wait = getattr(args, "wait", None)
    deadline = None if wait is None else time.monotonic() + wait

    by_session = getattr(args, "session", False)
    carry_from = getattr(args, "carry_from", None)

    def earlier(request: dict[str, Any]) -> dict[str, Any] | None:
        return attribute.at_release(request, carry_from)

    def run(requests: dict[str, dict[str, Any]], step: str = "") -> dict[str, dict[str, Any]]:
        if not requests:
            return {}
        left = None if deadline is None else max(0.0, deadline - time.monotonic())
        session = batches.Session(DATA / "session" / (args.set or "adhoc"), step=step) if by_session else None
        return batches.run(
            requests,
            store,
            batch=not args.direct,
            wait=left,
            session=session,
            earlier=earlier if carry_from else None,
        )

    built_with = {"prompt": f"{attribute.PROMPT}+{review.PROMPT}", "model": args.model}

    state: dict[str, dict[str, Any]] = {
        name: {"section": parts.label(packet), "usage": {}, "revised": False, "status": "held", "held_for": []}
        for name, packet in packets.items()
    }
    usage = {step: Usage() for step in ("attribute", "revise", "review")}
    answered = dict.fromkeys(usage, 0)

    carried = dict.fromkeys(usage, 0)

    def record(step: str, name: str, answer: dict[str, Any]) -> None:
        answered[step] += 1
        carried[step] += bool(answer.get("carried"))
        if answer.get("stored") is not True or args.count_stored:
            usage[step].add(answer.get("usage"))
        state[name]["usage"].setdefault(step, []).append(answer.get("usage"))

    def attempt(name: str, answer: dict[str, Any]) -> check.Built | None:
        parsed = _parse(answer)
        state[name]["answer"] = answer.get("text", "")
        if parsed is None:
            state[name]["faults"] = [f"no usable answer ({answer.get('failed') or answer.get('stop_reason')})"]
            return None
        built = check.build(packets[name], parsed, built=built_with)
        state[name]["faults"] = built.faults
        state[name]["counts"] = {
            key: len(parsed.get(key, [])) for key in ("bases", "marks", "errors", "differences")
        }
        state[name]["differences"] = parsed.get("differences", [])
        return built

    if members:
        print(f"attribute: {len(packets)} requests for {len(sections)} sections, {len(members)} of them in parts")
    else:
        print(f"attribute: {len(packets)} sections")
    answers = run({name: attribute.params(packet, **options) for name, packet in packets.items()}, "attribute")
    builds: dict[str, check.Built | None] = {}
    for name, answer in answers.items():
        record("attribute", name, answer)
        builds[name] = attempt(name, answer)

    def joined(name: str) -> tuple[dict[str, Any], list[list[str]]] | None:
        """One answer of the answers to a section's parts, and what each part
        has to settle with the others; `None` while a part has no answer
        that holds up."""
        units = members[name]
        if any(builds.get(unit) is None or builds[unit].layer is None for unit in units):  # type: ignore[union-attr]
            return None
        given = [json.loads(state[unit]["answer"]) for unit in units]
        return parts.join(sections[name], [packets[unit] for unit in units], given)

    # Parts whose answers give a provision they share different bases go back
    # with what the other parts give.
    for name, units in members.items():
        together = joined(name)
        for unit, found in zip(units, together[1] if together else []):
            if found:
                state[unit]["faults"] = found
                builds[unit] = check.Built(None, found, builds[unit].entries)  # type: ignore[union-attr]

    def revise(findings: dict[str, list[str]]) -> None:
        requests = {
            name: attribute.revise_params(packets[name], state[name]["answer"], found, **options)
            for name, found in findings.items()
            if not state[name]["revised"]
        }
        if not requests:
            return
        print(f"revise: {len(requests)} sections")
        for name, answer in run(requests, "revise").items():
            state[name]["revised"] = True
            record("revise", name, answer)
            builds[name] = attempt(name, answer)

    revise({name: state[name]["faults"] for name, built in builds.items() if built is None or built.layer is None})

    def reviewed(names: list[str], findings: dict[str, list[str]] | None = None) -> dict[str, review.Outcome]:
        """Review the sections named. With `findings`, a reader's by section,
        each request holds its section's findings (ADR-0121)."""
        requests = {
            name: review.params(
                packets[name],
                builds[name].entries,  # type: ignore[union-attr]
                findings=(findings or {}).get(name),
                **options,
            )
            for name in names
        }
        if not requests:
            return {}
        print(f"review: {len(requests)} sections")
        outcomes: dict[str, review.Outcome] = {}
        for name, answer in run(requests, "review").items():
            record("review", name, answer)
            parsed = _parse(answer)
            if parsed is None:
                state[name]["held_for"] = ["the review gave no usable answer"]
                continue
            outcomes[name] = review.outcome(builds[name].entries, parsed)  # type: ignore[union-attr]
            state[name]["review"] = {
                "confirmed": outcomes[name].confirmed,
                "disputed": outcomes[name].disputed,
                "missed": outcomes[name].missed,
                "unanswered": outcomes[name].unanswered,
            }
        return outcomes

    def ready() -> list[str]:
        return [name for name, built in builds.items() if built is not None and built.layer is not None]

    def found_by(result: review.Outcome) -> list[str]:
        return (
            [f"{d['id']} disputed: {d['reason']}" for d in result.disputed]
            + [f"missed: {json.dumps(m, ensure_ascii=False)}" for m in result.missed]
            + [f"{entry} has no verdict" for entry in result.unanswered]
        )

    #: What the last review of a section left standing, for a section it did not pass.
    standing: dict[str, list[str]] = {}

    def settle(outcomes: dict[str, review.Outcome]) -> None:
        for name, result in outcomes.items():
            if result.passed:
                state[name]["status"] = "passed"
                standing.pop(name, None)
            else:
                state[name]["status"] = "held"
                standing[name] = found_by(result)

    settle(reviewed(ready()))
    again = {name: found for name, found in standing.items() if not state[name]["revised"]}
    revise(again)
    settle(reviewed([name for name in again if name in ready()]))

    # A reader's findings on a section, from the set's descriptor: the section
    # goes back once more with them and with what the last review left
    # standing, and is reviewed again.
    read = reader_findings(args.set, packets) if args.set else {}
    informed = bool(read) and load_set(args.set).get("review") == "informed"
    if read:
        requests = {
            name: attribute.revise_params(
                packets[name],
                state[name].get("answer", ""),
                standing.get(name, []) + [f"a reader of the set: {text}" for text in found],
                **options,
            )
            for name, found in read.items()
        }
        print(f"revise, on a reader's findings: {len(requests)} sections")
        for name, answer in run(requests, "revise").items():
            record("revise", name, answer)
            builds[name] = attempt(name, answer)
            state[name].update(status="held", held_for=[], returned_for=read[name])
            state[name].pop("review", None)
        settle(reviewed([name for name in read if name in ready()], read if informed else None))
        for name in read:
            if state[name]["status"] != "passed" and not state[name].get("faults"):
                state[name]["held_for"] = ["the review disputes it after a reader returned it"]

    def write(name: str, packet: Packet, layer: dict[str, Any], entry: dict[str, Any]) -> None:
        entry["spans"] = len(layer["spans"])
        entry["statute_match"] = check.statute_match(packet, layer)
        data = layer_format.canonical(layer)
        entry["layer_bytes"] = len(data)
        entry["layer_gzip_bytes"] = len(layer_format.gzip_bytes(data))
        (out / f"{name}.layer.json").write_bytes(data)

    for name, packet in packets.items():
        built = builds.get(name)
        entry = state[name]
        if entry["status"] != "passed" and not entry["held_for"]:
            entry["held_for"] = entry.get("faults") or ["the review disputes it after one return"]
        if packet.part is None and built is not None and built.layer is not None:
            write(name, packet, built.layer, entry)

    # A section asked in parts passes when every part has, and its layer is
    # built from the parts' answers joined.
    for name, units in members.items():
        each = [state[unit] for unit in units]
        entry: dict[str, Any] = {
            "section": sections[name].citation,
            "parts": len(units),
            "usage": {},
            "revised": any(part["revised"] for part in each),
            "status": "held",
            "held_for": [
                f"part {number}: {'; '.join(map(str, part['held_for']))}"
                for number, part in enumerate(each, 1)
                if part["status"] != "passed"
            ],
        }
        together = joined(name) if not entry["held_for"] else None
        if together is not None:
            whole = check.build(sections[name], together[0], built=built_with)
            entry["held_for"] = [
                f"part {number}: {fault}" for number, found in enumerate(together[1], 1) for fault in found
            ] or whole.faults
            if not entry["held_for"] and whole.layer is not None:
                entry["status"] = "passed"
                write(name, sections[name], whole.layer, entry)
        for part in each:
            for step, used in part["usage"].items():
                entry["usage"].setdefault(step, []).extend(used)
        entry["counts"] = {
            key: sum(part.get("counts", {}).get(key, 0) for part in each)
            for key in ("bases", "marks", "errors", "differences")
        }
        entry["by_part"] = [{key: value for key, value in part.items() if key not in ("answer", "usage")} for part in each]
        state[name] = entry
    state = {name: state[name] for name in sections}
    for entry in state.values():
        entry.pop("answer", None)

    totals = Usage()
    for step in usage.values():
        totals.input += step.input
        totals.output += step.output
        totals.cache_read += step.cache_read
        totals.cache_write += step.cache_write
        totals.requests += step.requests
    batch = not args.direct
    report = {
        "set": args.set or "adhoc",
        "model": args.model,
        "effort": args.effort or "model default",
        "prompts": [attribute.PROMPT, review.PROMPT],
        **({"review": "informed"} if informed else {}),
        "priced_as": "session" if by_session else "batch" if batch else "standard",
        "sections": len(sections),
        "passed": sum(1 for entry in state.values() if entry["status"] == "passed"),
        "held": sum(1 for entry in state.values() if entry["status"] != "passed"),
        "answers": answered,
        **({"carried_from": carry_from, "carried": carried} if carry_from else {}),
        "usage": {step: value.as_dict(batch=batch) for step, value in usage.items()},
        "total": totals.as_dict(batch=batch),
        "dollars_per_section": round(totals.dollars(batch=batch) / max(len(sections), 1), 4),
        "by_section": state,
    }
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "by_section"}, indent=1))
    for name, entry in state.items():
        print(f"  {entry['section']:22s} {entry['status']:7s} {'; '.join(map(str, entry['held_for']))[:140]}")


def command_publish(args: argparse.Namespace) -> None:
    """Write a set's layers and manifest under `--to`, and print what the set's
    descriptor records as `published`.

    The layers are the `*.layer.json` files a run wrote. Where the run's
    report is beside them, only the sections it passed are published."""
    path = ROOT / "sets" / f"{args.set}.json"
    descriptor = json.loads(path.read_text(encoding="utf-8"))
    source = Path(args.layers) if args.layers else DATA / "sets" / args.set
    names = sorted(found.name.removesuffix(".layer.json") for found in source.glob("*.layer.json"))
    held: list[str] = []
    report = source / "report.json"
    if report.exists():
        by_section = json.loads(report.read_text(encoding="utf-8"))["by_section"]
        held = [name for name in names if by_section.get(name, {}).get("status") != "passed"]
        names = [name for name in names if name not in held]
    if not names:
        raise SystemExit(f"{source}: no layer to publish")
    layers = [json.loads((source / f"{name}.layer.json").read_text(encoding="utf-8")) for name in names]
    target = Path(args.to) if args.to else DATA / "publish"
    ran = json.loads(report.read_text(encoding="utf-8")) if report.exists() else None
    record = publish.write_set(target, descriptor["id"], descriptor["title"], layers, ran)
    print(json.dumps(record, indent=1))
    if not args.layers:
        (source / "published.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(
        f"{record['sections']} of the set's {len(descriptor['sections'])} sections under {target}"
        + (f"; held: {', '.join(held)}" if held else ""),
        file=sys.stderr,
    )
    if args.write:
        descriptor["published"] = record
        path.write_text(json.dumps(descriptor, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def command_check_answer(args: argparse.Namespace) -> None:
    """Say whether an answer file holds up, before a run reads it: the form
    of the answer, and for an attribution the checks of step 3 against the
    section's packet, read from the cache. For a part of a section (`--part N
    --words LIMIT`) an entry that rests on a note paragraph the part's request
    leaves out is a fault here; a run leaves it to the review. For a review,
    `--review REQUEST` names the request file and every entry it lists must
    have a verdict."""
    text = Path(args.path).read_text(encoding="utf-8")
    problem = batches.unfit(text, review.REVIEW_SCHEMA if args.review else attribute.ANSWER_SCHEMA)
    faults = [problem] if problem else []
    if not faults and args.review:
        listed = Path(args.review).read_text(encoding="utf-8").split("\nATTRIBUTION\n")[-1]
        entries = [line.split(" | ")[0] for line in listed.splitlines() if " | " in line]
        given = [verdict.get("id") for verdict in json.loads(text).get("verdicts", [])]
        faults += [f"{entry} has no verdict" for entry in entries if entry not in given]
        faults += [f"{verdict} is not an entry of the attribution" for verdict in given if verdict not in entries]
    elif not faults:
        if not args.citation:
            raise SystemExit("name the section the answer is for")
        packet = collect(args.citation, Fetcher(DATA / "cache", offline=True))
        if getattr(args, "part", None):
            pieces = parts.split(packet, getattr(args, "words", None))
            if not 1 <= args.part <= len(pieces) or pieces[0].part is None:
                raise SystemExit(f"the section has no part {args.part} at {getattr(args, 'words', None)} words")
            packet = pieces[args.part - 1]
        built = check.build(packet, json.loads(text))
        faults = [*built.faults, *parts.not_given(packet, json.loads(text))]
        if not faults and built.layer is not None:
            print(f"ok: {len(built.layer['spans'])} spans")
            return
    for fault in faults:
        print(f"fault: {fault}")
    if faults:
        raise SystemExit(1)
    print("ok")


def _get(url: str) -> Any:
    """The JSON at `url`, or `None` for a 404."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:  # noqa: S310 - https only, see quote()
            body = answer.read()
            if answer.headers.get("Content-Encoding", "").lower() == "gzip":
                body = gzip.decompress(body)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise SystemExit(f"{url}: HTTP {error.code}") from error
    return json.loads(body)


def _get_file(url: str) -> bytes | None:
    """The file the site serves at `url`, as the bytes that were published, or
    `None` for a 404. A layer, a manifest and a report are served as their gzip
    files with `Content-Encoding: gzip`, and urllib leaves the body as sent.
    A request that gets no answer (a dropped connection, a timeout) or a 429,
    502, 503 or 504 is tried again, four times in all."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:  # noqa: S310 - https only, see quote()
                return answer.read()
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            if error.code not in (429, 502, 503, 504) or attempt == 3:
                raise SystemExit(f"{url}: HTTP {error.code}") from error
        except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
            if attempt == 3:
                raise SystemExit(f"{url}: no answer ({error})") from error
        time.sleep(5 * (attempt + 1))
    return None


_HASH = re.compile(r"[0-9a-f]{64}")
_LAYER_NAME = re.compile(r"[a-z][a-z0-9-]{0,31}")


def _copy_set(site: str, held: dict[str, Any], manifest: dict[str, Any], store: Path) -> int:
    """Write a set's manifest, its report and its members under `store` in the
    published layout (ADR-0102), each read from the site and compared with the
    digest that names it. Nothing is written unless every file agrees."""
    set_id = manifest["id"]
    chosen = "?set=" + urllib.parse.quote(set_id)
    wanted = [(publish.manifest_key(set_id), held["sha256"], quote(site, held["manifest"]))]
    report = manifest.get("report")
    if report:
        if report.get("key") != publish.report_key(set_id) or not held.get("report"):
            raise SystemExit(f"the manifest of {set_id!r} names a report the site does not list")
        wanted.append((report["key"], report["sha256"], quote(site, held["report"])))
    for member in manifest["members"]:
        name, content_hash, sha256 = member["layer"], member["content_hash"], member["sha256"]
        identifier = member["identifier"]
        if not (_LAYER_NAME.fullmatch(name) and _HASH.fullmatch(content_hash) and _HASH.fullmatch(sha256)):
            raise SystemExit(f"the manifest of {set_id!r} has a member that names no file: {member.get('citation')!r}")
        key = publish.object_key(name, content_hash, sha256)
        if member["key"] != key or not identifier.startswith("/us/usc/"):
            raise SystemExit(f"the manifest of {set_id!r} has a member that names no file: {member.get('citation')!r}")
        wanted.append((key, sha256, quote(site, f"/api/v1/layers/{name}{identifier}") + chosen))
    files: dict[str, bytes] = {}
    for key, sha256, url in wanted:
        data = _get_file(url)
        if data is None or hashlib.sha256(data).hexdigest() != sha256:
            raise SystemExit(f"{site} does not serve {key} as the file its digest names")
        files[key] = data
    for key, data in files.items():
        target = store / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return len(files)


def command_record(args: argparse.Namespace) -> None:
    """Read a set from a site that holds it, live or staged, and print what
    the set's descriptor records as `published`.

    The digest is the one the site states for the set's manifest file, and the
    counts are the manifest's. `--write` puts the record in the descriptor.
    `--report PATH` writes the report of the set's build there. `--store DIR`
    copies the set's files from the site into a store such as
    `provenance/store`, each compared with its digest."""
    path = ROOT / "sets" / f"{args.set}.json"
    descriptor = json.loads(path.read_text(encoding="utf-8"))
    listing = _get(quote(args.site, "/api/v1/layers")) or {}
    held = next((entry for entry in listing.get("sets", []) if entry["id"] == descriptor["id"]), None)
    if held is None:
        raise SystemExit(f"{args.site} holds no set {descriptor['id']!r}")
    manifest = _get(quote(args.site, held["manifest"]))
    if manifest is None:
        raise SystemExit(f"{args.site} does not serve the manifest of {descriptor['id']!r}")
    record = publish.record_of(manifest, held["sha256"])
    print(json.dumps(record, indent=1))
    if args.report:
        report = _get(quote(args.site, held["report"])) if held.get("report") else None
        if report is None:
            raise SystemExit(f"{args.site} holds no report for {descriptor['id']!r}")
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if getattr(args, "store", None):
        copied = _copy_set(args.site, held, manifest, Path(args.store))
        print(f"{descriptor['id']}: {copied} files written under {args.store}", file=sys.stderr)
    if args.write:
        descriptor["published"] = record
        path.write_text(json.dumps(descriptor, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def command_names(args: argparse.Namespace) -> None:
    """Give each law in the layers a store holds the name `collect.act_name`
    reads for it now, and print how many layers of each set change.

    A source that has a `title` takes the law's name, or loses the `title`
    where the law gives itself none; nothing else in a layer changes. With
    `--write` each set that has a changed layer is written again under the
    store with its report, its descriptor records the new manifest, and the
    objects no manifest names any more are deleted."""
    store = Path(args.store) if args.store else ROOT / "store"
    fetcher = Fetcher(DATA / "cache", offline=args.offline)
    names: dict[str, str | None] = {}
    wrote = False
    for set_id in args.set or sorted(found.parent.name for found in (store / "sets").glob("*/manifest.json.gz")):
        layers = publish.read_layers(store, set_id)
        changed = 0
        for layer in layers:
            before = layer_format.canonical(layer)
            for source in layer["sources"]:
                law = source.get("href")
                if source.get("kind") != "law" or not law or "title" not in source:
                    continue
                if law not in names:
                    names[law] = act_name(law, fetcher)
                if names[law]:
                    source["title"] = names[law]
                else:
                    del source["title"]
            changed += layer_format.canonical(layer) != before
        print(f"{set_id}: {changed} of {len(layers)} layers change")
        if not changed or not args.write:
            continue
        manifest = publish.read_manifest(store, set_id)
        record = publish.write_set(store, set_id, manifest["title"], layers, publish.read_report(store, set_id))
        path = ROOT / "sets" / f"{set_id}.json"
        descriptor = json.loads(path.read_text(encoding="utf-8"))
        descriptor["published"] = record
        path.write_text(json.dumps(descriptor, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        wrote = True
    named = sum(1 for name in names.values() if name)
    print(f"{len(names)} laws with a title: {named} named, {len(names) - named} without a name", file=sys.stderr)
    if wrote:
        print(f"{len(publish.prune(store))} objects no manifest names were deleted", file=sys.stderr)


def command_refresh(args: argparse.Namespace) -> None:
    """Survey the titles that have layers, carry each lapsed layer the newer
    version can take, and list the sections left to build; or, with `--build`,
    build the sets a survey listed.

    Without `--write` the survey prints what it would write. `--summary PATH`
    writes the run's figures as JSON and `--body PATH` the same as Markdown."""
    store = Path(args.store) if args.store else ROOT / "store"
    holdings = refresh.Holdings(store, ROOT / "sets")
    if args.build:
        summary = _read_summary(args)
        try:
            _build_waiting(args, holdings, summary)
        finally:
            _write_summary(args, summary)
        return
    fetcher = Fetcher(DATA / "cache", offline=args.offline, refresh=(CODE_API,))
    try:
        found = refresh.survey(refresh.Site(fetcher), holdings, args.title)
    except refresh.RefreshError as error:
        raise SystemExit(f"refresh: {error}") from None
    checked = [one.title for one in found]
    settled = [refresh.settle(one, holdings, fetcher) for one in found if one.lapsed or one.new or one.held]
    if args.write:
        summary = refresh.write(settled, holdings, checked=checked)
    else:
        summary = refresh.summarize(settled, checked)
    _write_summary(args, summary)
    print(json.dumps({key: value for key, value in summary.items() if key != "titles"}, indent=1))
    sys.stdout.write(refresh.describe(summary))


def _read_summary(args: argparse.Namespace) -> dict[str, Any]:
    path = Path(args.summary) if args.summary else None
    if path is None or not path.exists():
        return {"checked": [], "carried": 0, "waiting": 0, "held": 0, "titles": []}
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def _write_summary(args: argparse.Namespace, summary: dict[str, Any]) -> None:
    if args.summary:
        Path(args.summary).write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if args.body:
        Path(args.body).write_text(refresh.describe(summary), encoding="utf-8")


def _build_waiting(args: argparse.Namespace, holdings: refresh.Holdings, summary: dict[str, Any]) -> None:
    """Build each set that waits: the steps of `run`, then the passed layers
    written under the store with the set's report. Nothing is built where
    more sections wait than `--limit`. A set whose batch is still open is
    left for the next run, which exits 75 as `run` does."""
    waiting = holdings.waiting()
    total = sum(len(described["sections"]) for described in waiting)
    summary.pop("not_built", None)
    if not waiting:
        print("no set waits to be built")
        return
    named = ", ".join(described["id"] for described in waiting)
    if args.limit and total > args.limit:
        summary["not_built"] = (
            f"{total} sections wait in {named}: more than the {args.limit} that are built without a go-ahead, "
            "so none was built. `python -m provenance refresh --build --limit 0` builds them."
        )
        print(summary["not_built"])
        return
    if not args.session and not batches.have_key():
        summary["not_built"] = (
            f"{total} sections wait in {named}. No key is set for the model ({batches.KEY_VARIABLE}), "
            "so none was built."
        )
        print(summary["not_built"])
        return
    still: batches.Pending | None = None
    built = list(summary.get("built", []))
    for described in waiting:
        set_id = described["id"]
        run = argparse.Namespace(
            citation=[],
            set=set_id,
            offline=args.offline,
            at_once=1,
            model=attribute.MODEL,
            effort=None,
            direct=False,
            count_stored=True,
            session=args.session,
            refresh=False,
            wait=args.wait,
            carry_from=None,
        )
        try:
            command_run(run)
        except batches.Pending as waiting_on:
            print(f"{set_id}: waiting: {waiting_on}")
            still = waiting_on
            continue
        built.append(_publish_built(holdings, described))
    if built:
        summary["built"] = built
    if still is not None:
        raise still


def _publish_built(holdings: refresh.Holdings, described: dict[str, Any]) -> dict[str, Any]:
    """Write the layers a run of a waiting set passed under the store, record
    the build in the set's descriptor, and return its figures."""
    set_id = described["id"]
    out = DATA / "sets" / set_id
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    listed = described["refresh"]["sections"]
    layers = []
    for name, entry in report["by_section"].items():
        if entry["status"] != "passed":
            continue
        layer = json.loads((out / f"{name}.layer.json").read_text(encoding="utf-8"))
        if listed.get(layer["identifier"], {}).get("content_hash") != layer["content_hash"]:
            raise SystemExit(
                f"{set_id}: {layer['citation']} was built on another version than the set lists; run refresh again"
            )
        layers.append(layer)
    held = [entry["section"] for entry in report["by_section"].values() if entry["status"] != "passed"]
    record = publish.write_set(holdings.store, set_id, described["title"], layers, report) if layers else None
    refresh.mark_built(
        holdings,
        set_id,
        on=time.strftime("%Y-%m-%d", time.gmtime()),
        passed=len(layers),
        held=held,
        published=record,
    )
    return {
        "set": set_id,
        "sections": len(report["by_section"]),
        "passed": len(layers),
        "held": held,
        "dollars": report["total"].get("dollars", 0.0),
    }


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m provenance", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)

    def common(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("citation", nargs="*", help='a section, e.g. "20 U.S.C. 1681"')
        sub.add_argument("--set", help="a set descriptor in provenance/sets")
        sub.add_argument("--offline", action="store_true", help="read the two sites from the cache only")
        sub.add_argument(
            "--at-once",
            type=int,
            default=1,
            metavar="N",
            help="the sections read from the two sites at the same time (default 1)",
        )

    def in_parts(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--words", type=int, help="the most words of text a part holds, as a set's `parts` gives it")
        sub.add_argument("--part", type=int, metavar="N", help="the part of the section, counted from 1")

    sub = commands.add_parser("collect", help="print a section's packet")
    common(sub)
    in_parts(sub)
    sub.set_defaults(run=command_collect)

    sub = commands.add_parser("sizes", help="the size of each request, in tokens when a key is set")
    common(sub)
    sub.add_argument("--no-count", action="store_true", help="do not ask the API to count tokens")
    sub.set_defaults(run=command_sizes)

    sub = commands.add_parser("run", help="attribute, check, review, and report tokens and cost")
    common(sub)
    sub.add_argument("--model", default=attribute.MODEL)
    sub.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    sub.add_argument("--direct", action="store_true", help="one request at a time instead of a batch")
    sub.add_argument("--count-stored", action="store_true", help="count the usage of stored answers too")
    sub.add_argument(
        "--session",
        action="store_true",
        help="write the requests as files for the session that runs this to answer, and read its answers",
    )
    sub.add_argument(
        "--refresh",
        action="store_true",
        help="read each section from the Code's API again, whatever the cache holds",
    )
    sub.add_argument(
        "--wait",
        type=float,
        metavar="SECONDS",
        help=f"stop waiting for a batch after this long and exit {WAITING}; run again to go on",
    )
    sub.add_argument(
        "--carry-from",
        metavar="LABEL",
        help="read the answer stored for the same request at release point LABEL, where there is one",
    )
    sub.set_defaults(run=command_run)

    sub = commands.add_parser("publish", help="write a set's passed layers in the layout they are stored in")
    sub.add_argument("--set", required=True, help="a set descriptor in provenance/sets")
    sub.add_argument("--layers", help="the directory of *.layer.json files (default: the set's last run)")
    sub.add_argument("--to", help="the directory to write under (default: data/layers/publish)")
    sub.add_argument("--write", action="store_true", help="record what was published in the descriptor")
    sub.set_defaults(run=command_publish)

    sub = commands.add_parser("check-answer", help="check an answer file before a run reads it")
    sub.add_argument("citation", nargs="?", help='the section an attribution is for, e.g. "20 U.S.C. 1681"')
    sub.add_argument("path", help="the answer file")
    sub.add_argument("--review", metavar="REQUEST", help="the answer is a review of this request file")
    in_parts(sub)
    sub.set_defaults(run=command_check_answer)

    sub = commands.add_parser("record", help="a set the site holds, as its descriptor records it")
    sub.add_argument("--set", required=True, help="a set descriptor in provenance/sets")
    sub.add_argument("--site", default=SITE, help=f"the site that holds the set (default: {SITE})")
    sub.add_argument("--report", metavar="PATH", help="write the set's report to this file")
    sub.add_argument(
        "--store",
        metavar="DIR",
        help="copy the set's files from the site into this store, e.g. provenance/store",
    )
    sub.add_argument("--write", action="store_true", help="put the record in the descriptor")
    sub.set_defaults(run=command_record)

    sub = commands.add_parser("names", help="give the laws in a store's layers the names they have now")
    sub.add_argument("--set", action="append", help="a set the store holds (default: every set); may be given again")
    sub.add_argument("--store", help="the store to read and write (default: provenance/store)")
    sub.add_argument("--offline", action="store_true", help="read the Statutes at Large site from the cache only")
    sub.add_argument("--write", action="store_true", help="write the changed sets and their descriptors")
    sub.set_defaults(run=command_names)

    sub = commands.add_parser(
        "refresh", help="carry layers to the versions the site serves now, and list the sections left to build"
    )
    sub.add_argument(
        "--title", action="append", help="a title's number (default: every title with layers); may be given again"
    )
    sub.add_argument("--store", help="the store to read and write (default: provenance/store)")
    sub.add_argument("--offline", action="store_true", help="read the Code site from the cache only")
    sub.add_argument(
        "--write",
        action="store_true",
        help="write the carried sets under the store and the descriptors of the sets to build",
    )
    sub.add_argument("--build", action="store_true", help="build the sets a survey listed, in place of a survey")
    sub.add_argument(
        "--limit",
        type=int,
        default=refresh.BUILD_LIMIT,
        metavar="N",
        help=f"with --build: build nothing where more than N sections wait (default {refresh.BUILD_LIMIT}; 0 for no limit)",
    )
    sub.add_argument(
        "--session",
        action="store_true",
        help="with --build: write the requests as files for the session that runs this to answer",
    )
    sub.add_argument(
        "--wait",
        type=float,
        metavar="SECONDS",
        help=f"with --build: stop waiting for a batch after this long and exit {WAITING}",
    )
    sub.add_argument("--summary", metavar="PATH", help="write the run's figures to this file as JSON")
    sub.add_argument("--body", metavar="PATH", help="write the run's figures to this file as Markdown")
    sub.set_defaults(run=command_refresh)

    args = parser.parse_args()
    try:
        args.run(args)
    except batches.Pending as waiting:
        print(f"waiting: {waiting}")
        raise SystemExit(WAITING) from None


if __name__ == "__main__":
    main()
