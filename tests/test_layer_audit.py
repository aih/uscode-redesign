"""The flags `scripts/layer_audit.py` gives the Act texts of a section's own law.

ADR-0142 and BUILDLOG 203: the audit is read before a set is attributed.
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Text:
    label: str
    text: str = ""
    kind: str = "gpo"
    truncated: bool = False


@pytest.fixture(scope="module")
def layer_audit():
    spec = importlib.util.spec_from_file_location("layer_audit_script", REPO_ROOT / "scripts" / "layer_audit.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_law_with_no_text_is_flagged_none(layer_audit):
    assert layer_audit.flags([], "20114") == ["NONE"]
    assert layer_audit.flags([Text("Pub. L. 103–272, § 1(e)", kind="none")], "20114") == ["NONE"]


def test_a_text_labelled_as_the_section_the_law_sets_out_is_ok(layer_audit):
    set_out = Text("Pub. L. 103–272, § 1(e), the section it sets out as section 20114", "§ 20114. Judicial enforcement")
    assert layer_audit.flags([set_out], "20114") == ["OK"]


def test_a_provision_is_ok_when_its_words_print_the_sections_number(layer_audit):
    prints = Text(
        "Pub. L. 110–432, div. A, title I, § 103(a)",
        "“§ 20156. Railroad safety risk reduction program “(a) IN GENERAL.—Not later than 4 years.”.",
    )
    assert layer_audit.flags([prints], "20156") == ["OK"]
    plain = Text("Pub. L. 103–272, § 1(e)", "Subtitles II, III, and V to X of title 49 are enacted as follows:")
    assert layer_audit.flags([plain], "20114") == ["PLAIN"]


def test_a_printed_page_is_flagged_until_another_text_of_the_law_is_the_section(layer_audit):
    page = Text("Pub. L. 103–272, § 1(e), the page as printed", "108 STAT. 870")
    cited = Text("Pub. L. 95–598 (92 Stat. 2559)", "92 STAT. 2559")
    assert layer_audit.flags([page], "20114") == ["PAGE"]
    assert layer_audit.flags([cited], "303") == ["PAGE"]
    set_out = Text("Pub. L. 103–272, § 1(e), the section it sets out as section 20114", "§ 20114.")
    assert layer_audit.flags([page, set_out], "20114") == ["OK"]


def test_a_cut_text_and_an_open_quotation_are_flagged_beside_what_else_holds(layer_audit):
    cut = Text("Pub. L. 98–89, the section it sets out as section 2101", "§ 2101. General definitions", truncated=True)
    assert layer_audit.flags([cut], "2101") == ["CUT"]
    left_open = Text(
        "Pub. L. 111–207, § 3(a)", "Chapter 35 is amended by adding at the end the following: “§ 3507. Passenger vessel"
    )
    assert layer_audit.flags([left_open], "3507") == ["OPEN"]
