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

import invexalign.lifting.lift
import invexalign.run
from invexalign.cli import main
from invexalign.execution import native
from invexalign.execution.confirm import AGREES, DISAGREES, SIDES, SKIPPED, doubt
from invexalign.execution.engines import replay_on
from invexalign.lifting.lift import IMAGE_BASES, lift_symbol, open_binary
from invexalign.model.traces import FOUND, Sample, compare, observe
from invexalign.proof import bundle
from invexalign.proof.outcome import DIFFERENT, UNDECIDED

OVERLOOKED = ("reads_beyond", "writes_and_restores", "loads_twice_as_much")
#: Where the word is, and what it holds.
PLACE, WORD = 0x10000, 0x04030201


def described(left, right="the_next_number", isa=X86, **contract):
    return building.case((isa, "unseen.so", left), (isa, "unseen.so", right), {"P": 64}, [words("word", "P", 1)], returns=32, **contract)


def mistaken(names, other):
    """A lifter that gives some functions the meaning of another one. Their machine code is still their own."""

    def lift(project, symbol, abi, contract=None):
        function = lift_symbol(project, symbol, abi, contract)
        return replace(function, blocks=lift_symbol(project, other, abi, contract).blocks) if symbol in names else function

    return lift


misread = mistaken(OVERLOOKED, "one_word")


def replayed(name, engine, lifter=misread, **contract):
    """Both functions of a pair on one engine, for one input, and why this does not confirm that they differ, if it does not."""
    case = described(name, **contract)
    sides = zip((case.left, case.right), IMAGE_BASES, strict=True)
    problem = case.problem(*(lifter(open_binary(side.binary, side.abi, base), side.symbol, side.abi) for side, base in sides))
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


@pytest.mark.parametrize("name", OVERLOOKED)
def test_unicorn_notices_what_the_lifter_overlooked(name):
    left, right, doubts = replayed(name, "unicorn")
    assert (left.result, right.result) == (DISAGREES, AGREES)
    at, size = (PLACE, 8) if name == "loads_twice_as_much" else (PLACE + 4, 4)
    assert left.detail.endswith(f"(load of {size} bytes at {at:#x} is outside the allowed memory)")
    assert "the lifted code and unicorn disagree about the left function" in doubts


@pytest.mark.parametrize("name", OVERLOOKED)
def test_unicorn_checks_accesses_even_where_every_address_is_allowed(name):
    left, right, _ = replayed(name, "unicorn", profile="historical")
    assert (left.result, right.result) == (DISAGREES, AGREES)
    assert left.detail.startswith("byte 5 of all that it loads and stores")


def concluded(name, folder, monkeypatch, engines, isa=X86):
    """The whole tool with a lifter that overlooks something."""
    monkeypatch.setattr(invexalign.run, "lift_symbol", misread)
    case = described(name, isa=isa)
    outcome = building.run(case, building.find_bitwuzla(), jobs=2, engines=engines)
    bundle.write(outcome, case, folder)
    return outcome


@pytest.mark.parametrize("name", OVERLOOKED)
def test_unicorn_blocks_a_difference_if_accesses_disagree(name, tmp_path, monkeypatch):
    outcome = concluded(name, tmp_path / "bundle", monkeypatch, ("lifted", "unicorn"))
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "replay"), outcome.reason
    assert "the lifted code and unicorn disagree about the left function" in outcome.reason


def example(folder):
    return json.loads((folder / "counterexample.json").read_text())


def test_the_evidence_lists_every_load_and_store(tmp_path, monkeypatch):
    outcome = concluded("one_word", tmp_path / "bundle", monkeypatch, ("lifted", "unicorn"))
    assert outcome.verdict == DIFFERENT, outcome.reason
    data = example(tmp_path / "bundle")
    place = int(data["inputs"]["P"], 16)
    for replay in data["replayed on"]:
        if replay["engine"] == "unicorn":
            stack = int(data[replay["side"]]["registers at entry"]["rsp"], 16)
            assert replay.get("accesses") == [f"load 4 {place:#x}", f"load 8 {stack:#x}"]
    assert data.get("still open") == []


# ------------------------------------------------- code that Unicorn cannot run

NO_AVX = "unicorn does not know AVX, and may take vmovd "


@pytest.fixture
def avx2(processor):
    if "avx2" not in native.features():
        pytest.skip("this processor has no AVX2")


def test_only_the_processor_confirms_a_difference_between_functions_with_avx(avx2, tmp_path, capsys):
    """Without it, nobody but the lifter has run them, and the verdict stays open."""
    case, bitwuzla = described("one_word_with_avx", "the_next_number_with_avx"), building.find_bitwuzla()
    outcome = building.run(case, bitwuzla, jobs=2, engines=("lifted", "unicorn"))
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "unconfirmed") and NO_AVX in outcome.reason, outcome.reason
    outcome = building.run(case, bitwuzla, jobs=2, engines=("lifted", "unicorn", "native"))
    assert outcome.verdict == DIFFERENT, outcome.reason
    folder = tmp_path / "bundle"
    bundle.write(outcome, case, folder)
    data = example(folder)
    said = {(r["engine"], r["side"]): r for r in data["replayed on"]}
    for side in SIDES:
        assert said["unicorn", side]["result"] == SKIPPED and NO_AVX in said["unicorn", side]["detail"]
        assert said["native", side]["result"] == AGREES
        assert "accesses" not in said["native", side]
    assert data["still open"] == [f"no independent engine has recorded what the {side} function loads and stores" for side in SIDES]
    assert main(["recheck", str(folder)]) == 2 and "UNCONFIRMED" in capsys.readouterr().out
    assert main(["recheck", str(folder), "--native"]) == 0 and "STILL OPEN" in capsys.readouterr().out


def test_unicorn_reads_the_code_itself_to_see_that_it_is_not_for_it():
    """The lifter calls the instructions by other names. They are still those of AVX."""
    lifter = mistaken(("one_word_with_avx",), "one_word")
    left, right, doubts = replayed("one_word_with_avx", "unicorn", lifter=lifter)
    assert (left.result, right.result) == (SKIPPED, AGREES) and left.detail == f"{NO_AVX}(%rdi), %xmm0 at +0x0 for something else"
    assert "the left function" in doubts


# --------------------------------------------------------------- without a list


def test_without_such_a_list_the_evidence_says_what_is_missing(tmp_path, monkeypatch, capsys):
    """QEMU runs the code of another processor, and its results count. But it does not say what the code loads and stores."""
    if oracle.runner(ARM) in (None, []):
        pytest.skip("this needs an emulator for AArch64")
    for module in (invexalign.lifting.lift, invexalign.run):  # QEMU itself may lie at 0x400000
        monkeypatch.setattr(module, "IMAGE_BASES", (0x20000000, 0x10000000))
    folder = tmp_path / "bundle"
    outcome = concluded("one_word", folder, monkeypatch, ("lifted", "native"), ARM)
    assert outcome.verdict == DIFFERENT, outcome.reason
    missing = [f"no independent engine has recorded what the {side} function loads and stores" for side in SIDES]
    assert [line.partition(", because ")[0] for line in example(folder).get("still open", [])] == missing
    # Unicorn has a list for each side.
    assert main(["recheck", str(folder), "--regenerate"]) == 0
    assert "STILL OPEN" not in capsys.readouterr().out
