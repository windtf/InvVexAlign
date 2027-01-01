"""Loops with an index that starts below zero. What they know about it is about signed numbers."""

import pytest
from building import ARM, X86, case, words

from invexalign.alignment import learn
from invexalign.alignment.learn import Value
from invexalign.proof.outcome import DIFFERENT, EQUIVALENT, UNDECIDED
from invexalign.run import run
from invexalign.smt.solver import find_bitwuzla
from invexalign.smt.terms import bv, neg, show, var, zext

INPUTS = {"A": 64, "N": 32}
ONE, TWO, WRONG = "from_the_middle", "from_the_middle_by_two", "from_the_middle_all_pairs"
SIDES = {"x86": X86, "arm": ARM}


def compared(left, right, **search):
    """The verdict on two functions, such as ``("x86", ONE)``. Each sums up N words from the address A on."""
    (one, first), (other, second) = left, right
    sides = (SIDES[one], "signed.so", first), (SIDES[other], "signed.so", second)
    arrays = [words("a", "A", "N", access="read-only")]
    made = case(*sides, INPUTS, arrays, returns=32, assume={"at most 4096 words": "(bvule N #x00001000)"}, search=search)
    return run(made, find_bitwuzla(), jobs=3)


def with_a_sign(found):
    return [fact.text for facts in found.attempt.refined.invariants.values() for fact in facts if fact.text.endswith("(signed)")]


@pytest.mark.parametrize(("left", "right"), [("x86", "x86"), ("arm", "arm"), ("x86", "arm")])
def test_one_step_and_two_steps_from_below_zero_are_equal(left, right):
    found = compared((left, ONE), (right, TWO))
    assert found.verdict == EQUIVALENT, found.reason
    assert with_a_sign(found)


def test_without_signed_facts_there_is_no_proof(monkeypatch):
    monkeypatch.setattr(learn, "_with_sign", lambda *_: [])
    found = compared(("x86", ONE), ("x86", TWO), candidates=2, steps=1)
    assert found.verdict == UNDECIDED and found.kind in ("coverage", "safety"), found.reason


@pytest.mark.parametrize("isa", SIDES)
def test_the_word_that_is_left_over_counts(isa):
    found = compared((isa, ONE), (isa, WRONG))
    assert found.verdict == DIFFERENT, found.reason
    assert found.counterexample.pair.sample.inputs["N"] % 2


def proposed(width, first=None, **columns):
    """What is said about some values with a sign. Each value is given by what the tests have seen in it."""
    names = list(columns)
    table = [[number % (1 << width) for number in row] for row in zip(*columns.values(), strict=True)]
    values = [Value(name, var(name, width)) for name in names]
    facts = learn._with_sign(values, table, range(len(names)), lambda term: (first or {}).get(term.param))
    return {fact.text.removesuffix(" (signed)") for fact in facts}


@pytest.mark.parametrize("width", [32, 64])
def test_what_is_proposed_about_numbers_below_zero(width):
    rising = proposed(width, i=[-6, -4, -2, 0, 2], end=[4, 4, 4, 4, 4])
    assert rising == {"i <= 2", "i >= -6", "i >= -8", "i < end", "end - i >= 2"}
    below = proposed(width, i=[-100, -36, -4])
    assert below == {"i < 0", "i <= -2", "i <= -4", "i >= -128"}
    both = proposed(width, start=[-5, -5, -5], i=[-5, -3, 1])
    assert {"start <= i", "i <= 1", "i >= -5", "i >= -8", "start < 0", "start <= -2", "start <= -4"} <= both


def test_an_index_from_below_zero_is_compared_with_its_first_value():
    count = zext(var("N", 32), 64)
    known = proposed(64, {"i": neg(count), "n": count}, i=[-6, -4, 0], n=[6, 6, 6])
    start = show(neg(count))
    assert {f"{start} <= i", f"i <= {start}"} <= known
    assert not any(show(count) in text for text in known - {f"{start} <= i", f"i <= {start}"}), "n is never below zero"


def test_numbers_that_never_go_below_zero_need_no_sign():
    first = {"i": bv(0, 64)}
    assert proposed(64, first, i=[0, 1, 2], n=[3, 3, 3]) == set()
    assert proposed(32, i=[0, 1, 2], n=[3, 3, 3]) == set()


def test_a_limit_that_every_number_keeps_is_not_worth_a_question():
    assert proposed(32, i=[-(1 << 31), 5]) == {"i <= 5", "i <= 8"}
    assert proposed(64, i=[-(1 << 60), 5]) == {"i <= 5", "i <= 8"}
