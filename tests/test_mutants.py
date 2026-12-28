"""A few of the mutants that tools/mutants.py goes through, each picked for a reason."""

import pytest
from mutants import CASES, Mutant, fault, library, verdict

from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED


@pytest.mark.parametrize("isa", CASES)
def test_the_judge_finds_no_fault_with_the_fixture(isa):
    assert fault(isa, library(isa)) == ""


@pytest.mark.parametrize(
    ("isa", "byte", "bit", "change", "expected"),
    [
        ("x86_64", 0x26, 4, "`adc rcx, 2`", (EQUIVALENT, "proof", "obligations hold")),  # two kinds of instruction set the carry
        ("aarch64", 0x0B, 5, "`subs w1, w1, #1`", (EQUIVALENT, "proof", "obligations hold")),
        ("x86_64", 0x28, 0, "`cmp al, cl`", (DIFFERENT, "counterexample", "N = 258,")),  # no test run is that long
        ("x86_64", 0x08, 3, "`add edi, 4`", (UNDECIDED, "safety", "outside the public region")),  # loses the upper half of the address
        ("x86_64", 0x20, 5, "`push 0x488f14f7`", (UNDECIDED, "return", "it goes to 0x488f14f7 and not back to its caller")),
        ("aarch64", 0x2C, 6, "`ret x28`", (UNDECIDED, "return", "and not back to its caller")),
        # VEX gives up on the whole block here, and does not say why.
        ("x86_64", 0x24, 1, "the same in other bytes", (UNDECIDED, "unsupported", "undecodable at +0x24")),
    ],
)
def test_one_wrong_bit(isa, byte, bit, change, expected):
    mutant = Mutant(isa, byte, bit)
    assert mutant.change()[2] == change
    outcome = verdict(mutant, jobs=4)
    verdict_, kind, words = expected
    assert (outcome.verdict, outcome.kind) == (verdict_, kind), outcome.reason
    assert words in outcome.reason
    works = verdict_ == EQUIVALENT or kind == "unsupported"
    assert (fault(isa, mutant.library()) == "") == works
