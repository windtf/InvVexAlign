"""What a run on the processor does not show by itself (R8 of the review).

The registers and the memory after a run say nothing about a load whose value nobody uses, or about a store that is
undone later. The functions in ``unseen.c`` do such things. Here the lifter overlooks them: it takes each of these
functions for ``one_word``, which only loads the word that it returns. Their results are the same, so only a list of
all loads and stores can tell that the lifted code is wrong.
"""

import json
from dataclasses import replace

import building
import oracle
import pytest
from building import ARM, X86, words

import invexalign.lift
import invexalign.run
from invexalign import bundle
from invexalign.cli import main
from invexalign.confirm import AGREES, DISAGREES, SIDES, doubt
from invexalign.engines import replay_on
from invexalign.lift import IMAGE_BASES, lift_symbol, open_binary
from invexalign.traces import FOUND, Sample, compare, observe
from invexalign.verify import DIFFERENT, UNDECIDED

OVERLOOKED = ("reads_beyond", "writes_and_restores", "loads_twice_as_much")
#: Where the word is, and what it holds.
PLACE, WORD = 0x10000, 0x04030201


def described(left, right="the_next_number", isa=X86, **contract):
    return building.case((isa, "unseen.so", left), (isa, "unseen.so", right), {"P": 64}, [words("word", "P", 1)], returns=32, **contract)


def misread(project, symbol, abi, contract=None):
    """The machine code of a function, and the meaning of ``one_word`` if it is one of those above."""
    function = lift_symbol(project, symbol, abi, contract)
    return replace(function, blocks=lift_symbol(project, "one_word", abi, contract).blocks) if symbol in OVERLOOKED else function


def replayed(name, engine, **contract):
    """Both functions of a pair on one engine, for one input, and why this does not confirm that they differ, if it does not."""
    case = described(name, **contract)
    sides = zip((case.left, case.right), IMAGE_BASES, strict=True)
    problem = case.problem(*(misread(open_binary(side.binary, side.abi, base), side.symbol, side.abi) for side, base in sides))
    sample = Sample("one", FOUND, {"P": PLACE}, {"word": WORD.to_bytes(4, "little")}, seed="unseen")
    left, right = found = replay_on([engine], (case.left.binary, case.right.binary))(problem, sample)
    return left, right, doubt(problem, sample, compare(problem, observe(problem, sample, 100)), found)


@pytest.fixture
def processor():
    if oracle.runner(X86) != []:
        pytest.skip("this needs an x86-64 processor")


@pytest.mark.parametrize("engine", ["unicorn", "native"])
def test_functions_that_are_read_right_are_confirmed(processor, engine):
    left, right, doubts = replayed("one_word", engine)
    assert (left.result, right.result, doubts) == (AGREES, AGREES, "")


@pytest.mark.parametrize("engine", ["unicorn", "native"])
@pytest.mark.parametrize("name", OVERLOOKED)
def test_what_the_lifter_overlooked_is_noticed(processor, name, engine):
    left, right, doubts = replayed(name, engine)
    assert (left.result, right.result) == (DISAGREES, AGREES)
    at, size = (PLACE, 8) if name == "loads_twice_as_much" else (PLACE + 4, 4)
    assert left.detail.endswith(f"(load of {size} bytes at {at:#x} is outside the allowed memory)")
    assert f"the lifted code and {engine} disagree about the left function" in doubts


@pytest.mark.parametrize("name", OVERLOOKED)
def test_it_is_noticed_even_where_every_address_is_allowed(processor, name):
    """Under the historical profile, an access outside the regions is no error. But the lifted code has to make the same one."""
    left, right, _ = replayed(name, "native", profile="historical")
    assert (left.result, right.result) == (DISAGREES, AGREES)
    if name == "writes_and_restores":  # a page that the lifted code only loads from can only be read here
        assert "it was ended by signal 11 " in left.detail and left.detail.endswith(f"for the address {PLACE + 4:#x})")
    else:
        assert left.detail.startswith("byte 5 of all that it loads and stores") and left.detail.endswith("a load from 0x10004 here")


def concluded(name, folder, monkeypatch, engines, isa=X86):
    """The whole tool with a lifter that overlooks something."""
    monkeypatch.setattr(invexalign.run, "lift_symbol", misread)
    case = described(name, isa=isa)
    outcome = building.run(case, building.find_bitwuzla(), jobs=2, engines=engines)
    bundle.write(outcome, case, folder)
    return outcome


@pytest.mark.parametrize("name", OVERLOOKED)
def test_a_native_run_alone_does_not_confirm_such_a_difference(processor, name, tmp_path, monkeypatch):
    """This is how it goes for AVX, which Unicorn does not run."""
    outcome = concluded(name, tmp_path / "bundle", monkeypatch, ("lifted", "native"))
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "replay"), outcome.reason
    assert "the lifted code and native disagree about the left function" in outcome.reason


def example(folder):
    return json.loads((folder / "counterexample.json").read_text())


def test_the_evidence_lists_every_load_and_store(processor, tmp_path, monkeypatch):
    outcome = concluded("one_word", tmp_path / "bundle", monkeypatch, ("lifted", "native"))
    assert outcome.verdict == DIFFERENT, outcome.reason
    data = example(tmp_path / "bundle")
    place = int(data["inputs"]["P"], 16)
    for replay in data["replayed on"]:
        if replay["engine"] == "native":
            stack = int(data[replay["side"]]["registers at entry"]["rsp"], 16)
            assert replay.get("accesses") == [f"load 4 {place:#x}", f"load 8 {stack:#x}"]
    assert data.get("still open") == []


def test_without_such_a_list_the_evidence_says_what_is_missing(tmp_path, monkeypatch, capsys):
    """QEMU runs the code of another processor, and its results count. But it does not say what the code loads and stores."""
    if oracle.runner(ARM) in (None, []):
        pytest.skip("this needs an emulator for AArch64")
    for module in (invexalign.lift, invexalign.run):  # QEMU itself may lie at 0x400000
        monkeypatch.setattr(module, "IMAGE_BASES", (0x20000000, 0x10000000))
    folder = tmp_path / "bundle"
    outcome = concluded("one_word", folder, monkeypatch, ("lifted", "native"), ARM)
    assert outcome.verdict == DIFFERENT, outcome.reason
    missing = [f"no independent engine has recorded what the {side} function loads and stores" for side in SIDES]
    assert [line.partition(", because ")[0] for line in example(folder).get("still open", [])] == missing
    # Unicorn has a list for each side.
    assert main(["recheck", str(folder), "--regenerate"]) == 0
    assert "STILL OPEN" not in capsys.readouterr().out
