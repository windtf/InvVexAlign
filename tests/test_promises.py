"""Promises that the original has, and that a contract can make, too.

With ``--bound`` it looks only at runs that enter each block a few times, and with ``--verify_nacl``
the index register of each access to memory is a small number. It always takes for granted that the
order of the operands of a sum or a product does not matter, which is true unless both are NaNs.
All three narrow the claim: a proof says nothing about the other runs, and a difference that only
they have is none. ``--alignment_predicate`` narrows nothing. It helps the search, and the evidence
says that there was help.
"""

import copy
import functools
import json
import re
import shutil

import pytest
from building import ARM, ROOT, X86, described

from invexalign import bundle
from invexalign.case import CaseError, MemoryPlan, from_mapping
from invexalign.confirm import AGREES
from invexalign.floats import F64
from invexalign.graph import END, START
from invexalign.lift import lift
from invexalign.recheck import recheck
from invexalign.replay import rerun
from invexalign.run import run
from invexalign.solver import find_bitwuzla
from invexalign.traces import BLIND, HELD_OUT, TRAINING
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED

TWO = {"P": "rdi", "I": "rsi"}
NACL = [0x10, 0xFFFF_FFF0]


def pair(left, right, places, returns=None, on=(X86, X86), search=None, inputs=None, **contract):
    """What the case file says about two functions that take the same inputs in registers."""
    contract |= {"returns": returns} if returns else {}
    data = described((on[0], "promises.so", left), (on[1], "promises.so", right), {}, [], profile="historical", **contract)
    data["contract"]["inputs"] = inputs or dict.fromkeys(places, 64)
    data["left"]["arguments"] = places
    data["right"]["arguments"] = places if on[1] == X86 else {name: f"x{n}" for n, name in enumerate(places)}
    return data | ({"search": search} if search else {})


def element(right, left="load_element", returns=32, indices=NACL, **more):
    return pair(left, right, TWO, returns, **({"indices": indices} if indices else {}), **more)


def summed(**more):
    return pair("sum_by_pointer", "sum_by_index", {**TWO, "N": "edx"}, 32, inputs={"P": 64, "I": 64, "N": 32}, **more)


def ones(right, rounds=None, **more):
    return pair("count_ones", right, {"X": "rdi"}, 32, **({"rounds": rounds} if rounds else {}), **more)


def numbers(name, nans="at most one", places=TWO):
    """Two functions that do the same with floating-point numbers, in another order."""
    return pair(name, f"{name}_again", places, 64, nans=nans)


def sums(nans="at most one", right="add_floats_at_once"):
    places = {"P": "rdi", "I": "rsi", "N": "edx"}
    return pair("add_floats", right, places, inputs={"P": 64, "I": 64, "N": 32}, nans=nans)


def helped(predicate, left="sum_down", right="sum_down_again", places=None, returns=64, **search):
    return pair(left, right, places or {"X": "rdi"}, returns, search={"predicate": predicate, **search})


FILL = ("fill", "fill_by_index", {"P": "rdi", "N": "rsi", "V": "rdx"}, None)
SAME_ELEMENT = "(= L.rdi (bvadd P (bvshl R.rax #x0000000000000002)))"

PROVED = {
    "an index below 2^32": element("load_element_by_half"),
    "an index below 2^32 on both processors": element("load_element_by_half", on=(X86, ARM)),
    "an index in a loop": summed(indices=NACL),
    "no more than two ones": ones("count_up_to_two", 2),
    "no more than one": ones("count_up_to_one", 1),
    "three rounds of the same loop on both processors": ones("count_ones", 3, on=(X86, ARM)),
    "both promises": summed(indices=NACL, rounds=2),
    "a sum in either order": numbers("add_doubles"),
    "a product in either order": numbers("multiply_doubles"),
    "sums at once and in the other order": sums(),
    "a predicate from somebody else": helped("(= L.rdi R.rcx)"),
    "a predicate with memory": helped(SAME_ELEMENT, *FILL, predicate_with_memory=True),
}

DIFFER = {
    "an index of 64 bits": (element("load_element_by_half", indices=None), "return value"),
    "another element": (element("load_next_element"), "return value"),
    "an address is not an access": (element("element_address_by_half", "element_address", 64), "return value"),
    "an index that comes round again": (summed(), "return value"),
    "three ones": (ones("count_up_to_two", 3), "return value"),
    "any number of ones": (ones("count_up_to_two"), "return value"),
    "two ones": (ones("count_up_to_one", 2), "return value"),
    "a sum of two NaNs": (numbers("add_doubles", "any"), "return value"),
    "a product of two NaNs": (numbers("multiply_doubles", "any"), "return value"),
    "sums of two NaNs at once": (sums("any"), "the byte"),
    "a difference in either order": (numbers("subtract_doubles"), "return value"),
    "three numbers, two of them first": (numbers("add_three", places={"X": "rdi", "Y": "rsi", "Z": "rdx"}), "return value"),
}

OPEN = {
    "a loop that never stops so early": (pair("two_or_three", "two_or_three", {"X": "rdi"}, 32, rounds=1), "tests", "allows none of the planned test inputs"),
    "a predicate that never holds": (helped("(= L.rdi (bvadd R.rcx #x0000000000000001))"), "alignment", "no alignment describes the test runs"),
    "a predicate that says too little": (helped("(= L.rdi L.rdi)"), "", ""),
}


@functools.cache
def outcome(name):
    data = PROVED.get(name) or (DIFFER.get(name) or OPEN[name])[0]
    return run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3, engines=("lifted", "unicorn", "native"))


@pytest.mark.parametrize("name", PROVED)
def test_the_promise_is_enough(name):
    found = outcome(name)
    assert found.verdict == EQUIVALENT, found.reason
    assert {p.sample.split for p in found.pairs} >= {TRAINING, HELD_OUT, BLIND}
    assert found.reason.endswith("with the help of the predicate in the case file") == ("predicate" in name)


@pytest.mark.parametrize("name", DIFFER)
def test_the_promise_is_not_enough(name):
    found, what = outcome(name), DIFFER[name][1]
    assert found.verdict == DIFFERENT, found.reason
    example = found.counterexample
    assert not example.doubt and example.mismatch.what.startswith(what)
    assert {r.side for r in example.replays if r.result == AGREES and r.engine != "lifted"} == {"left", "right"}


@pytest.mark.parametrize("name", OPEN)
def test_nothing_is_proved(name):
    (_, kind, words), found = OPEN[name], outcome(name)
    assert found.verdict == UNDECIDED and (kind in ("", found.kind)) and words in found.reason, found.reason


def test_every_test_keeps_the_promises():
    """The runs of a proof under a promise are those that the promise is about."""
    for pair_of_runs in outcome("no more than two ones").pairs:
        assert pair_of_runs.sample.inputs["X"].bit_count() <= 2
    for name in ("an index below 2^32", "an index in a loop"):
        assert all(0x10 <= p.sample.inputs["I"] <= 0xFFFF_FFF0 for p in outcome(name).pairs if p.sample.inputs.get("N", 1))
    assert outcome("three ones").counterexample.pair.sample.inputs["X"].bit_count() == 3
    assert outcome("two ones").counterexample.pair.sample.inputs["X"].bit_count() == 2
    for name, both in (("a sum of two NaNs", True), ("a difference in either order", False)):
        example = outcome(name).counterexample.pair
        assert example.left.two_nans == example.right.two_nans == all(F64.is_nan(example.sample.inputs[i]) for i in TWO) == both
    assert not any(
        run.two_nans for name in ("a sum in either order", "sums at once and in the other order") for p in outcome(name).pairs for run in (p.left, p.right)
    )


def test_a_bounded_claim_lists_every_run():
    """There is nothing to align. Each pair of runs is a case of its own, and the paths beyond the bound are left out."""
    found = outcome("no more than two ones")
    assert found.candidates[0].outcome == "proved" and found.candidates[0].predicate is None
    assert {(edge.source, edge.target) for edge in found.attempt.graph.edges} == {(START, END)}
    assert max(edge.left.count(block) for edge in found.attempt.graph.edges for block in edge.left) == 2


# ---------------------------------------------------------------- the evidence

KEPT = [
    "an index below 2^32 on both processors",
    "an index in a loop",
    "both promises",
    "sums at once and in the other order",
    "a predicate with memory",
    "another element",
    "two ones",
    "a sum of two NaNs",
]


def relift(some, side):
    party = getattr(some.case, side)
    return lift(party.binary, party.symbol, party.abi, some.problem.parties[side == "right"].function.image[0], some.case.contract)


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    folder = tmp_path_factory.mktemp("promises")

    @functools.cache
    def one(name):
        place = folder / str(KEPT.index(name))
        bundle.write(outcome(name), from_mapping(PROVED.get(name) or DIFFER[name][0], ROOT), place)
        return place

    return one


@pytest.mark.parametrize("name", [name for name in KEPT if name in PROVED])
def test_the_evidence_survives_a_full_recheck(saved, name, bitwuzla):
    report = recheck(saved(name), bitwuzla, lifter=relift)
    assert report.accepted and report.regenerated, report.problems


@pytest.mark.parametrize("name", [name for name in KEPT if name in DIFFER])
def test_a_saved_difference_can_be_run_again(saved, name):
    again = rerun(bundle.read(saved(name)), ("lifted", "unicorn", "native"))
    assert not again.problems and not again.doubt
    assert {r.side for r in again.replays if r.result == AGREES and r.independent} == {"left", "right"}


def test_the_result_says_what_was_promised_and_who_helped(saved):
    said = {
        name: json.loads((saved(name) / "result.json").read_text())
        for name in ("both promises", "a predicate with memory", "sums at once and in the other order")
    }
    promises = {
        "contract: every index register is from 0x10 to 0xfffffff0 at each access to memory",
        "contract: no block of either function runs more than 2 times",
    }
    assert promises <= set(said["both promises"]["assumptions"]) and not promises & set(said["a predicate with memory"]["assumptions"])
    numbers = "contract: no addition or multiplication of floating-point numbers has two operands that are NaNs"
    assert [name for name, result in said.items() if numbers in result["assumptions"]] == ["sums at once and in the other order"]
    assert said["both promises"]["assistance"] == "none"
    assert said["a predicate with memory"]["assistance"] == f"the alignment predicate {SAME_ELEMENT}"


def altered(folder, target, change):
    """A copy of some evidence in which somebody has changed one file and sealed the folder again."""
    shutil.copytree(folder, target)
    file, alter = change
    data = json.loads((target / file).read_text())
    alter(data)
    (target / file).write_text(json.dumps(data, indent=2))
    manifest = json.loads((target / "manifest.json").read_text())
    manifest["files"][file] = bundle.digest(target / file)
    (target / "manifest.json").write_text(json.dumps(manifest))
    return target


CHANGED = {
    "a promise is gone": ("both promises", ("case.json", lambda c: c["contract"].pop("indices")), "what the contract does not promise"),
    "a promise is wider": ("both promises", ("case.json", lambda c: c["contract"].update(indices=[0, 1 << 32])), "what the contract does not promise"),
    "any NaNs": ("sums at once and in the other order", ("case.json", lambda c: c["contract"].pop("nans")), "what the contract does not promise"),
    "more rounds": ("both promises", ("case.json", lambda c: c["contract"].update(rounds=3)), "obligation .* is missing"),
    "nobody helped": ("a predicate with memory", ("result.json", lambda r: r.update(assistance="none")), "had this help: none"),
    "the help is gone from the case": ("a predicate with memory", ("case.json", lambda c: c.pop("search")), "According to case.json it had: none"),
}


@pytest.mark.parametrize("name", CHANGED)
def test_a_changed_promise_is_found_out(saved, tmp_path, name, bitwuzla):
    """A clean recheck is enough. It does not need the lifter."""
    which, change, words = CHANGED[name]
    folder = altered(saved(which), tmp_path / "changed", change)
    try:
        problems = recheck(folder, bitwuzla).problems
    except bundle.BundleError as problem:
        problems = [str(problem)]
    assert any(re.search(words, problem) for problem in problems), problems


# --------------------------------------------------------------- the case file

REFUSED = {
    "a strict contract with a limit on rounds": (lambda d: d["contract"].update(profile="strict"), "only a historical contract"),
    "a strict contract without two NaNs": (
        lambda d: (d["contract"].pop("rounds"), d["contract"].pop("indices"), d["contract"].update(profile="strict", nans="at most one")),
        "only a historical contract",
    ),
    "some other number of NaNs": (lambda d: d["contract"].update(nans="none"), "must be any or at most one"),
    "a limit of nothing": (lambda d: d["contract"].update(rounds=0), "at least 1"),
    "one end of a range": (lambda d: d["contract"].update(indices=[16]), "lowest and the highest"),
    "a range that is upside down": (lambda d: d["contract"].update(indices=[17, 16]), "lowest and the highest"),
    "a range beyond 64 bits": (lambda d: d["contract"].update(indices=[0, 1 << 64]), "lowest and the highest"),
    "a predicate about nothing known": (lambda d: d.update(search={"predicate": "(= L.rax R.nothing)"}), "R.nothing"),
    "a predicate that is a number": (lambda d: d.update(search={"predicate": "L.rax"}), "is not a condition"),
    "half of a predicate": (lambda d: d.update(search={"predicate_with_memory": True}), "needs a predicate"),
}


@pytest.mark.parametrize("name", REFUSED)
def test_a_wrong_promise_is_refused(name):
    alter, message = REFUSED[name]
    data = copy.deepcopy(PROVED["both promises"])
    alter(data)
    with pytest.raises(CaseError, match=message):
        from_mapping(data, ROOT)


def test_the_bounded_mode_refuses_promises():
    case = from_mapping(PROVED["no more than two ones"], ROOT)
    found = run(case.__class__(**{**case.__dict__, "memory": MemoryPlan("bounded", 16)}), find_bitwuzla())
    assert (found.verdict, found.kind) == (UNDECIDED, "bounded") and "bounded memory mode" in found.reason
