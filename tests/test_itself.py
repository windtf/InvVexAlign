"""Functions that write over their own code, or over a constant that they read. The programs are in fixtures/src/itself.c.

A proof takes both for what the file says, so it would be about another program. A strict contract keeps all stores away
from there, and that is a part of the claim. A historical contract says nothing about it. Every function here is about to
return 1, and one with "two" in its name makes that a 2 before it gets there. A proof that it is equal to ``one`` would
be wrong wherever a program may change its code.

The lifter refuses such a store if it knows where it goes. That can depend on where a block begins. So a check of saved
evidence must not take the borders from the evidence, or else a border hides the store. If only a run shows where the
store goes, the tests find it, and the check runs them again.
"""

import pytest
import unicorn
import unicorn.x86_const
from building import ARM, BUILD, ROOT, X86, described

import invexalign.lift
import invexalign.run
from invexalign import bundle, image, isa
from invexalign.case import from_mapping
from invexalign.cli import main
from invexalign.contract import Contract
from invexalign.lift import IMAGE_BASES, lift, lift_symbol, open_binary
from invexalign.machine import Function
from invexalign.recheck import recheck
from invexalign.run import run
from invexalign.verify import EQUIVALENT, UNDECIDED

#: How the function gets to the address, and what the tool calls the store then. The lifter sees only the first one by itself.
WAYS = {
    "at_once": "store-to-fixed-address",
    "after_a_jump": "store-to-its-own-code",
    "through_the_stack": "store-to-its-own-code",
    "in_a_loop": "store-to-its-own-code",
    "as_a_constant": "store-to-its-own-constants",
}
NAMES = [f"{number}_{way}" for way in WAYS for number in ("one", "two")]
BOTH = pytest.mark.parametrize("on", [X86, ARM])


def compared(on, name, profile="historical"):
    """One of them with the function that returns 1. Nobody looks at memory afterwards, so only the result counts."""
    more = {"memory": "ignored"} if profile == "historical" else {}
    return from_mapping(described((on, "itself.so", name), (on, "itself.so", "one"), {"N": 32}, [], returns=32, profile=profile, **more), ROOT)


def full_check(folder, capsys):
    capsys.readouterr()
    return main(["recheck", str(folder), "--regenerate", "--jobs", "1"]), capsys.readouterr().out


@pytest.fixture
def older(monkeypatch):
    """The tool as it was when it did not look at where the stores of a test run go."""

    def use(borders=()):
        with monkeypatch.context() as here:
            here.setattr(Function, "overwritten", lambda *_: "", raising=False)
            here.setattr(invexalign.run, "lift_symbol", lambda project, symbol, abi, contract: lift_symbol(project, symbol, abi, contract, borders))
            yield

    return use


def proved(older, solver, case, folder, borders=()):
    """The evidence that such a version would have written."""
    for _ in older(borders):
        outcome = run(case, solver, jobs=1)
        assert outcome.verdict == EQUIVALENT, outcome.reason
        bundle.write(outcome, case, folder)
    return folder


@pytest.mark.parametrize("name", ["one", *NAMES])
def test_what_they_do_where_a_program_may_change_its_code(name):
    """An emulator that allows it. This is on x86-64 only, because an AArch64 processor may go on with the old instruction for a while."""
    data = (BUILD / X86 / "itself.so").read_bytes()
    file, machine = image.load(data), unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_64)
    base, back, stack = IMAGE_BASES[0], 0x100000, 0x200000
    for start, size in ((base, 0x10000), (back, 0x1000), (stack, 0x1000)):
        machine.mem_map(start, size, unicorn.UC_PROT_ALL)
    for segment in file.segments:
        machine.mem_write(base + segment.address, segment.contents)
    machine.mem_write(stack + 0x800, back.to_bytes(8, "little"))
    machine.reg_write(unicorn.x86_const.UC_X86_REG_RSP, stack + 0x800)
    machine.emu_start(lift(BUILD / X86 / "itself.so", name, isa.SYSV).address, back)
    assert machine.reg_read(unicorn.x86_const.UC_X86_REG_EAX) == (2 if name.startswith("two") else 1)


@BOTH
@pytest.mark.parametrize("profile", ["historical", "strict"])
@pytest.mark.parametrize("name", NAMES)
def test_there_is_no_proof(on, name, profile, bitwuzla):
    outcome = run(compared(on, name, profile), bitwuzla, jobs=1)
    assert outcome.verdict == UNDECIDED
    if profile == "historical":
        assert outcome.kind == "unsupported" and f"unsupported behaviour in {name}" in outcome.reason
        assert f"{WAYS[name[4:]]} at +0x" in outcome.reason
    else:
        assert outcome.kind in ("unsupported", "safety")


@BOTH
@pytest.mark.parametrize("name", NAMES)
def test_the_full_check_takes_the_genuine_evidence(on, name, bitwuzla, tmp_path, capsys):
    case = compared(on, name)
    bundle.write(run(case, bitwuzla, jobs=1), case, tmp_path / "bundle")
    status, said = full_check(tmp_path / "bundle", capsys)
    assert status == 0 and "ACCEPTED: UNKNOWN" in said, said


@BOTH
@pytest.mark.parametrize("borders", ["before the store", "everywhere"])
@pytest.mark.parametrize("name", ["one_at_once", "two_at_once"])
def test_a_border_in_the_evidence_hides_nothing(on, name, borders, older, bitwuzla, tmp_path, capsys):
    """Somebody lifts the function with another block from the store on, or from each instruction. Then there is a proof."""
    case = compared(on, name)
    [refusal] = lift(case.left.binary, name, case.left.abi).refusals
    places = [int(refusal.at, 16)] if borders == "before the store" else range(256)
    folder = proved(older, bitwuzla, case, tmp_path / "bundle", borders=places)
    status, said = full_check(folder, capsys)
    assert status == 1 and "does not support its verdict" in said
    assert "lifting the left binary again gives different block semantics: another list of refused instructions" in said


@BOTH
@pytest.mark.parametrize("pinned", [False, True], ids=["the bundle alone", "with the case"])
@pytest.mark.parametrize("name", [name for name in NAMES if not name.endswith("at_once")])
def test_a_proof_from_a_version_that_did_not_look(on, name, pinned, older, bitwuzla, tmp_path):
    """There is no border in the wrong place here. The jump and the loop are in the program."""
    case = compared(on, name)
    folder = proved(older, bitwuzla, case, tmp_path / "bundle")
    report = recheck(folder, bitwuzla, jobs=1, case=case if pinned else None)
    assert not report.accepted and report.verdict == EQUIVALENT
    [said] = report.problems
    assert said.startswith("the proof is about the code in the file") and f"{WAYS[name[4:]]} at +0x" in said


@pytest.mark.parametrize(
    ("abi", "name", "reason"),
    [
        (isa.SYSV, "refused_store_to_fixed_address_1", "store-to-fixed-address"),
        (isa.SYSV, "refused_load_from_fixed_address_1", "load-from-fixed-address"),
        (isa.AAPCS64, "refused_store_to_fixed_address_1", "store-to-fixed-address"),
        (isa.AAPCS64, "refused_load_from_fixed_address_1", "load-from-fixed-address"),
    ],
)
def test_what_is_refused_once_is_refused_again(abi, name, reason):
    """AArch64 needs two instructions for an address like this. A block that began with the second would not show it."""
    file = BUILD / abi.isa / "samples.so"
    saved = lift(file, name, abi)
    [refusal] = saved.refusals
    assert refusal.reason == reason
    assert again(file, abi, saved) == saved
    apart = lift(file, name, abi, cuts=range(64))
    assert [(r.at, r.reason) for r in apart.refusals] == ([(refusal.at, reason)] if abi.isa == X86 else [])
    if abi.isa == ARM:
        assert again(file, abi, apart) == saved != apart


def test_more_borders_alone_change_nothing():
    """An earlier version of the lifter began more blocks. If they hide nothing, its evidence still counts."""
    file = BUILD / X86 / "bitflip.so"
    alone, earlier = (lift(file, "flip_words", isa.SYSV, cuts=cuts) for cuts in ((), range(256)))
    assert len(earlier.blocks) > len(alone.blocks)
    assert again(file, isa.SYSV, earlier) == earlier and again(file, isa.SYSV, alone) == alone


def again(file, abi, saved):
    return invexalign.lift.lift_again(file, saved.symbol, abi, IMAGE_BASES[0], Contract(()), saved)


def test_which_bytes_count():
    """Only a store that touches one of them does."""
    function = lift_symbol(open_binary(BUILD / X86 / "itself.so", isa.SYSV, IMAGE_BASES[0]), "two_as_a_constant", isa.SYSV)
    [(number, data)] = function.constants
    assert int.from_bytes(data, "little") == 1
    end = function.address + len(function.code)
    for kind, first, last in (("code", function.address, end), ("constants", number, number + 4)):
        assert [function.overwritten(first + at, 4) for at in (-4, -3, 0)] == ["", kind, kind]
        assert [function.overwritten(last + at, 4) for at in (-4, -1, 0)] == [kind, kind, ""]
    assert not function.overwritten(function.address, 0) and function.overwritten(0, 2**64) == "code"
