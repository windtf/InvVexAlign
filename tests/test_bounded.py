"""T05: the bounded mode lists every address or refuses, and never proves anything."""

import dataclasses
import pathlib

import pytest
from angr.concretization_strategies.solutions import SimConcretizationStrategySolutions
from angr.sim_manager import SimulationManager

from invexalign.bounded import LOSSY
from invexalign.case import MemoryPlan, load
from invexalign.confirm import AGREES
from invexalign.run import run
from invexalign.solver import UNSAT
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED

CASES = pathlib.Path(__file__).resolve().parents[1] / "cases"


def bounded(name: str, limit: int = 256):
    return dataclasses.replace(load(CASES / f"{name}.toml"), memory=MemoryPlan("bounded", limit))


def listed(outcome) -> list[tuple[str, int]]:
    """The number of addresses of every access, function by function."""
    ways = outcome.diagnosis[0]["symbolic accesses on each path"]
    return [(side, access["addresses"]) for side in "LR" for way in ways[side] for access in way]


def test_it_lists_all_256_addresses(bitwuzla):
    outcome = run(bounded("poke-256-bounded"), bitwuzla)
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "bounded")
    assert "never proves equivalence" in outcome.reason
    assert listed(outcome) == [("L", 256), ("L", 256), ("R", 256), ("R", 256)]
    access = outcome.diagnosis[0]["symbolic accesses on each path"]["L"][0][0]
    assert int(access["to"], 16) - int(access["from"], 16) == 255
    # Bitwuzla agrees that there is no other address, and no other path.
    assert [c.obligation.kind for c in outcome.preliminary] == ["listing"] * 6 + ["difference"]
    assert all(c.answer.status == UNSAT for c in outcome.preliminary)


def test_it_refuses_257_addresses(bitwuzla):
    outcome = run(bounded("poke-257-bounded"), bitwuzla)
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "addresses")
    assert outcome.reason == "the load at +0xc in poke_257 has more than 256 possible addresses, the limit of the bounded memory mode"
    assert outcome.diagnosis == []


def test_with_a_higher_limit_it_lists_all_257(bitwuzla):
    outcome = run(bounded("poke-257-bounded", 257), bitwuzla)
    assert listed(outcome) == [("L", 257), ("L", 257), ("R", 257), ("R", 257)]


@pytest.mark.parametrize("name", ["poke-257-x86", "poke-257-cross"])
def test_the_symbolic_heap_proves_the_same_without_listing(name, bitwuzla):
    outcome = run(load(CASES / f"{name}.toml"), bitwuzla)
    assert outcome.verdict == EQUIVALENT
    # One store in the code is one store in the proof, whatever its address.
    stores = [c.obligation for c in outcome.attempt.checked if c.obligation.kind == "safety" and "store" in c.obligation.purpose]
    assert len(stores) == 2


@pytest.mark.parametrize("name", ["overlap-x86", "overlap-cross", "guarded-store-x86", "guarded-store-cross"])
def test_stores_and_loads_that_may_overlap(name, bitwuzla):
    outcome = run(bounded(name), bitwuzla)
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "bounded"), outcome.reason
    assert outcome.reason.endswith("found no difference")
    # The contract allows offsets from 0 to 60, and angr has to hear about that.
    assert {number for _, number in listed(outcome)} == {61}


def test_an_address_that_angr_forgets_is_noticed(bitwuzla, monkeypatch):
    complete = SimConcretizationStrategySolutions._concretize
    monkeypatch.setattr(SimConcretizationStrategySolutions, "_concretize", lambda self, memory, addr, **options: complete(self, memory, addr, **options)[1:])
    outcome = run(bounded("poke-256-bounded"), bitwuzla)
    assert outcome.verdict == UNDECIDED
    assert "cannot show that L's load at +0x4 has no address besides the 255 that were listed (sat)" in outcome.reason


def test_a_path_that_angr_forgets_is_noticed(bitwuzla, monkeypatch):
    complete = SimulationManager.step

    def forgetful(self, **options):
        complete(self, **options)
        self.stashes["active"] = self.stashes["active"][-1:]
        return self

    monkeypatch.setattr(SimulationManager, "step", forgetful)
    outcome = run(bounded("guarded-store-x86"), bitwuzla)
    assert outcome.verdict == UNDECIDED
    assert "cannot show that every input takes one of the 1 paths of L (sat)" in outcome.reason


@pytest.mark.parametrize("name", ["bitflip-x86", "bitflip-cross", "step-x86", "step-cross", "mix-x86", "mix-cross"])
def test_right_pairs_agree_here_too_but_are_not_proved(name, bitwuzla):
    outcome = run(bounded(name), bitwuzla)
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "bounded")
    assert outcome.reason.endswith("found no difference")


@pytest.mark.parametrize("name", ["wrong-mask", "wrong-mask-cross", "skip-odd", "skip-odd-cross", "mix-one-bit", "mix-one-bit-rare", "step-low-half-cross"])
def test_mutants_are_told_apart_and_replayed(name, bitwuzla):
    outcome = run(bounded(name), bitwuzla)
    assert outcome.verdict == DIFFERENT
    assert {r.result for r in outcome.counterexample.replays} == {AGREES}


@pytest.mark.parametrize(
    ("name", "kind", "reason"),
    [
        ("past-the-end", "safety", "store of 4 bytes at +0x2c touches 0x500000000004, outside the buffer and the stack"),
        ("rare-syscall-cross", "unsupported", "an instruction that is not supported: svc at +"),
    ],
)
def test_it_says_what_stopped_it(name, kind, reason, bitwuzla):
    outcome = run(bounded(name), bitwuzla)
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, kind)
    assert reason in outcome.reason


def test_the_lossy_options_exist_in_this_version_of_angr():
    assert len(LOSSY) >= 30
