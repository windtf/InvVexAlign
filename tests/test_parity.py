"""The imported benchmarks are the 59 of the paper, unchanged and accounted for."""

import json
import pathlib

import importer
import listing
import manifest
import pytest
import report

PARITY = pathlib.Path(manifest.__file__).parent
CASES = json.loads(manifest.MANIFEST.read_text())["cases"]


def test_the_manifest_matches_the_files():
    fresh = manifest.manifest()
    assert manifest.problems(fresh) == []
    assert json.loads(manifest.MANIFEST.read_text()) == fresh


def test_the_gates_ask_for_the_right_numbers():
    public = [name for name, case in CASES.items() if "B" in case["gates"]]
    required = [name for name, case in CASES.items() if case["required"]]
    assert (len(CASES), len(public), len(required)) == (59, 20, 58)
    assert CASES.keys() - required == {"s351-gcc"}


def test_every_function_is_the_one_that_the_authors_ran():
    compared = [case[side]["archived listing"] for case in CASES.values() for side in ("left", "right") if "archived listing" in case[side]]
    assert len(compared) == 112
    assert not any(entry["differences"] for entry in compared)


@pytest.mark.parametrize("old, new", [("0x4, %rax", "0x8, %rax"), (".L_602081:", ".L_602082:"), ("movl", "movq"), ("%edx", "%ecx")])
def test_a_changed_listing_is_noticed(old, new):
    ours = listing.read_objdump((PARITY / "binaries" / "tsvc-gcc-O1.dis").read_text())["s000"]
    archived = "\n".join(importer.listings("s000-gcc")[0])
    assert not listing.compare(ours, archived.splitlines()).differences
    changed = archived.replace(old, new, 1)
    assert changed != archived, f"the listing has no {old}"
    assert listing.compare(ours, changed.splitlines()).differences


LOG = """VERSION: abc
Target                      Rewrite
.f:                         .f:
movl $0x0, %eax             pxor %xmm0, %xmm0
retq                        retq
COLLECTING DATA
 ===== PROOF COMPLETE =====
STATE (0, 0)
    to (1, 2) via target: 0  1  rewrite: 0  2
STATE (1, 2)
    to (1, 2) via target: 1  1  rewrite: 2
Equivalent: yes
"""


def test_a_log_is_read_for_its_listing_and_its_ending():
    found = importer.read_log(LOG.splitlines())
    assert found["left"] == [".f:", "movl $0x0, %eax", "retq"]
    assert found["right"] == [".f:", "pxor %xmm0, %xmm0", "retq"]
    assert (found["outcome"], found["automaton"]) == ("Equivalent: yes", {"nodes": 2, "edges": 2})


def test_the_tests_of_the_examples_are_there():
    index = json.loads((PARITY / "tests" / "index.json").read_text())
    for name in importer.TESTS:
        found = importer.load_tests(name)
        assert len(found) == index[name]["tests"] > 0
        assert any(test["memory"] for test in found)


def test_the_report_is_up_to_date():
    found = report.rows()
    assert report.PAGE.read_text() == report.page(found)
    assert json.loads(report.DATA.read_text())["rows"] == found
