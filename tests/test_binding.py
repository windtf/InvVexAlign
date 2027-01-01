"""The trial of the Bitwuzla library, tools/binding, on a whole proof and on one thing at a time."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "binding"))

import compare  # noqa: E402

SAVED = json.loads((ROOT / "docs" / "binding.json").read_text())


@pytest.fixture(scope="module")
def again():
    return compare.compare(ROOT / "proofs" / "bitflip-x86", answers=False)


def test_both_ways_ask_the_same_questions(again):
    (saved,) = (p for p in SAVED["proofs"] if p["proof"] == "bitflip-x86")
    assert again["same names, kinds and expected answers"] and again["obligations"] == saved["obligations"]
    assert again["assertions"] == saved["assertions"] and not again["assertions"]["different"]
    assert not again["with other variables"]
    assert again["digest"]["ours"] == saved["digest"]["ours"]


def test_the_saved_trial_covers_both_proofs_and_a_vector_step():
    assert [p["proof"] for p in SAVED["proofs"]] == ["bitflip-cross", "bitflip-x86", "s000-gcc"]
    for proof in SAVED["proofs"]:
        assert proof["same names, kinds and expected answers"] and proof["same answers, all as expected"]
        assert not proof["assertions"]["different"] and not proof["with other variables"]


def test_a_wrong_formula_counts_as_different():
    """An assertion with one other constant, in a query whose assertions are false together either way."""
    lines = "(set-logic QF_BV)\n(declare-const x (_ BitVec 8))\n(assert (bvult x {}))\n(assert false)\n(check-sat)\n"
    terms = compare.module("terms")
    x = terms.var("x", 8)
    theirs = [terms.ult(x, terms.bv(5, 8)), terms.FALSE]
    assert compare.same_formulas(lines.format("#x05"), theirs) == {"identical": 2, "equivalent": 0, "different": 0}
    assert compare.same_formulas(lines.format("#x06"), theirs) == {"identical": 1, "equivalent": 0, "different": 1}


def test_a_piece_of_a_register_is_that_part_of_the_whole():
    terms = compare.module("terms")
    wide = terms.var("R.ymm1", 256)
    text = "(set-logic QF_BV)\n(declare-const |R.ymm1[63:32]| (_ BitVec 32))\n(assert (= |R.ymm1[63:32]| #x00000001))\n(check-sat)\n"
    for high, low, how in ((63, 32, "identical"), (31, 0, "different")):
        assert compare.same_formulas(text, [terms.eq(terms.extract(high, low, wide), terms.bv(1, 32))])[how] == 1


def test_the_bits_that_a_condition_is_about_are_the_same():
    """Whoever reads a case asks this about its conditions, to see which flags they look at."""
    for terms in (compare.terms, compare.module("terms")):
        x, y = terms.var("x", 64), terms.var("y", 8)
        assert terms.demanded([(terms.eq(terms.extract(15, 8, x), y), 1)]) == {"x": 0xFF00, "y": 0xFF}


def test_one_thing_at_a_time():
    assert compare.operators(rounds=5)["differ"] == []
    assert compare.malformed() == SAVED["exercises"]["input that is not a query"]
    assert compare.malformed()["accepted by our reader"] == []
    steps = compare.heap_step()
    assert steps == SAVED["exercises"]["heap step of the brief"]
    assert [step["library"] for step in steps.values()] == ["unsat", "sat"]
    assert compare.deep_chain(500)["length"] == 500
