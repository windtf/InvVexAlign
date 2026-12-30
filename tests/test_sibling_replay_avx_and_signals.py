"""A5 of the third review, followed up, for what only later versions of the tool can compare: code with AVX, and functions that a signal stops.

If a signal stops only one of two functions, the finding has a file of its own, ``fault.json``. Any other input on which that
happens is in doubt, and gets a file like every input in doubt. All of them can be about one start, so they have to go together.
And Unicorn does not know AVX. Without the processor, nothing runs there but the lifted code.

The tests are made like those of ``test_sibling_replay.py``: genuine witnesses, copies of them put together in a bundle that lists
them as the tool would, and the command of the review, with and without ``--native``.
"""

import copy
import functools
import json
import shutil

import evidence
import oracle
import pytest
from disposable import unpacked
from records import ROOT, digest, ran
from test_saved_witness import INDEPENDENT, SIDE, read, row_of, told
from test_saved_witness_avx_and_signals import AVX, DIVIDES, FAULT, OLD, SIGNALS
from test_sibling_replay import (
    FIRST,
    FIXED,
    MODES,
    NOT_CONFIRMED,
    OTHER,
    REJECTED,
    REPRODUCED,
    SECOND,
    another_result,
    came_back,
    ended,
    flipped,
    in_doubt,
    named,
    not_confirmed,
    refused,
    replays,
    reproduced,
    same,
    skipped,
    starts,
)
from test_sibling_replay import write as with_a_difference

from invexalign import bundle as bundles
from invexalign import native
from invexalign.bundle import damaged
from invexalign.confirm import DISAGREES, SIDES, SKIPPED

pytest_plugins = ["telling"]
pytestmark = pytest.mark.skipif(oracle.runner("x86_64") != [] or "avx2" not in native.features(), reason="this needs an x86-64 processor with AVX2")
#: The file that each genuine run rests on.
WITNESS = {AVX: FIRST, DIVIDES: FAULT}
#: The controls. All pass without the repair, too.
INTACT, ELSEWHERE = "test_a5b_a_partial_record_changes_nothing", "test_a5a_another_input_is_confirmed_next_to_the_conflict"


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """Genuine evidence from the command itself. ``contradict`` lets the native engine contradict itself there, and the tool writes that down."""

    @functools.cache
    def give(case, contradict=""):
        folder = tmp_path_factory.mktemp("genuine") / "bundle"
        done = ran("verify", case, "--out", folder, "--native", "--quiet", contradict=contradict, log=folder.parent / "log")
        assert done.status in (1, 2) and (folder / WITNESS[case]).is_file(), done.said
        return folder

    return give


def write(folder, genuine, first, *others):
    """A copy of the genuine evidence about a signal, with these files about inputs. The first one is the finding."""
    shutil.copytree(genuine, folder)
    for old in folder.glob("unconfirmed-*.json"):
        old.unlink()
    listed = []
    for number, saved in enumerate((first, *others)):
        name = f"unconfirmed-{number}.json" if number else FAULT
        (folder / name).write_text(json.dumps(saved | {"replay": f"aligncheck replay {name}"}, indent=1) + "\n")
        if number and not saved["confirmed"]:
            conflict = any(row["result"] == DISAGREES for row in saved["replayed on"])
            listed.append({"file": name, "test": saved["test"], "conflict": conflict, "because": saved["not confirmed because"]})

    def result(data):
        data |= {"unconfirmed": listed, "findings": [data["findings"][0] | {"what": first["contrast"], "confirmed": first["confirmed"]}]}
        if not first["confirmed"]:
            data["kind"] = "replay" if any(row["result"] == DISAGREES for row in first["replayed on"]) else "fault"
            data["reason"] = f"with {first['inputs']}, {first['contrast']} when lifted, but {first['not confirmed because']}"

    evidence.edit("result.json", result)(folder)
    evidence.reseal(folder)
    assert damaged(folder) == [] and bundles.read(folder).result["verdict"] == "UNKNOWN"
    return folder


def show(tell, genuine, folder, done, row, control, reached, **facts):
    """Keep what the commands did. The first one stands for the test."""
    first, [name] = next(iter(done.values())), [name for name in (FIRST, FAULT) if (genuine / name).is_file()]
    saved = read(genuine, name)
    about = {
        "case": {"case.json": digest(genuine / "case.json")},
        "programs": {side: saved[side]["sha256"] for side in SIDES},
        "input": saved["inputs"],
        "outputs": {side: saved[side]["output"] for side in SIDES},
        "manifest of the evidence": digest(genuine / "manifest.json"),
    }
    tell(row=row, control=control, reached=reached, fixed=FIXED, about=about, evidence={"manifest of the bundle": digest(folder / "manifest.json")})
    tell(command=first.command, exit_status=first.status, said=first.said.splitlines(), commands=told(done), **facts)


# ------------------------------------------------------------------------ A5a


@SIDE
@pytest.mark.parametrize("order", ["the finding has the conflict", "the finding is the chosen file"])
def test_a5a_a_conflict_about_a_signal(tell, made, tmp_path, side, order):
    """The tool itself wrote down the conflict: one of two runs on the processor ended in another way."""
    genuine, contrary = made(DIVIDES), read(made(DIVIDES, side), FAULT)
    waiting, because = named(skipped(read(genuine, FAULT), *SIDES)), contrary["not confirmed because"]
    first = order == "the finding has the conflict"
    folder = write(tmp_path / "bundle", genuine, *((contrary, waiting) if first else (waiting, named(contrary, "a-third-name"))))
    chosen, other = (SECOND, FAULT) if first else (FAULT, SECOND)
    states, done = same(folder, chosen, other), replays(folder, chosen)
    check = ran("recheck", folder, "--case", DIVIDES, "--regenerate", "--native")
    show(tell, genuine, folder, done, "A5a", ELSEWHERE, states, check=told({"recheck": check})["recheck"])
    tell(changed=f"{other} has a conflict on record: {because}. {chosen} has the same start, and no engine could run it")
    tell(expected=f"exit status 2 in both modes. The reason names {other} and says: {because}")
    assert f"native contradicts itself about the {side} function" in because
    not_confirmed(done, chosen, f"{other} is about the same input, and there {because}")
    assert "Confirmed on both sides" not in check.said and because in check.said, check.said


@SIDE
def test_a5a_a_conflict_about_a_signal_stands_against_a_claim(tell, made, tmp_path, side):
    """The finding is confirmed on its own record. That was refused before the repair as well."""
    genuine, contrary = made(DIVIDES), named(read(made(DIVIDES, side), FAULT))
    folder = write(tmp_path / "bundle", genuine, read(genuine, FAULT), contrary)
    states, done = same(folder, FAULT, SECOND), replays(folder, FAULT, SECOND)
    show(tell, genuine, folder, done, "A5a", "this test", states)
    tell(changed=f"{SECOND} has a conflict on record, and {FAULT} says that the finding is confirmed")
    tell(expected=f"exit status 1 for {FAULT}, and 2 for {SECOND}, in both modes")
    refused(done, FAULT, "it calls the finding confirmed", f"{SECOND} is about the same input, and there {contrary['not confirmed because']}")
    not_confirmed(done, SECOND, f"when this was recorded, {contrary['not confirmed because']}")


@SIDE
def test_a5a_another_input_is_confirmed_next_to_the_conflict(tell, made, tmp_path, side):
    """The second file is about other numbers. It comes from a genuine run that met a conflict on its first input."""
    genuine, contrary, elsewhere = made(DIVIDES), read(made(DIVIDES, side), FAULT), read(made(DIVIDES, f"{side} first"), FAULT)
    folder = write(tmp_path / "bundle", genuine, contrary, named(skipped(elsewhere, *SIDES)))
    [equal], digests = starts(folder, FAULT, SECOND)
    inputs, done = {name: read(folder, name)["inputs"] for name in (FAULT, SECOND)}, replays(folder, SECOND, FAULT)
    show(tell, genuine, folder, done, "A5a", "this test", {"start of both functions, as a digest": digests, "inputs": inputs})
    tell(changed=f"{FAULT} has a conflict on record, and {SECOND} is about another input", expected=f"exit status 0 for {SECOND}, and 2 for {FAULT}")
    assert elsewhere["confirmed"] and not equal and inputs[FAULT] != inputs[SECOND]
    reproduced(done, SECOND)
    not_confirmed(done, FAULT, f"when this was recorded, {contrary['not confirmed because']}")


def with_avx(done, name, statuses):
    """With AVX the processor is the only engine besides the lifted code."""
    for (mode, status), engines in zip(statuses.items(), ({"lifted"}, {"lifted", "native"}), strict=True):
        ended(done[f"{name}, {mode}"], status)
        assert came_back(done[f"{name}, {mode}"]) == {(engine, side) for engine in engines for side in SIDES}, done[f"{name}, {mode}"].said


@SIDE
def test_a5a_a_conflict_about_a_difference_with_avx(tell, made, tmp_path, side):
    genuine = made(AVX)
    conflicting = another_result(read(genuine), "native", side)
    folder, because = with_a_difference(tmp_path / "bundle", genuine, conflicting, named(skipped(read(genuine), *SIDES))), conflicting["not confirmed because"]
    states, done = same(folder, FIRST, SECOND), replays(folder, SECOND)
    show(tell, genuine, folder, done, "A5a", INTACT, states)
    tell(changed=f"{FIRST} has a conflict on record: {because}. {SECOND} has the same start, and no engine could run it")
    tell(expected=f"exit status 2 in both modes, and {FIRST} is named with its conflict. Without --native no engine can run this code")
    with_avx(done, SECOND, dict.fromkeys(MODES, NOT_CONFIRMED))
    assert all(f"{FIRST} is about the same input, and there {because}" in one.said for one in done.values()), done


@pytest.mark.parametrize("named_there", [True, False], ids=["the other file names fs and gs", "the other file does not"])
def test_a5a_a_published_file_without_the_segments(tell, tmp_path, named_there):
    """A published witness of an earlier version, which knows neither fs nor gs. Here it has a conflict, and another file has the same start."""
    unpacked(ROOT / "parity" / "attempts" / "candidate" / f"{OLD}.tar.xz", tmp_path, OLD)
    genuine = tmp_path / "attempts" / OLD / "bundle"
    conflicting, waiting = read(genuine), named(read(genuine))
    row, first = row_of(conflicting, "unicorn", "right"), conflicting["first difference"]
    row |= {
        "result": DISAGREES,
        "output": conflicting["left"]["output"],
        "detail": f"the byte at {first['address']} is {first['right']} when lifted and {first['left']} here",
    }
    in_doubt(conflicting, f"the lifted code and unicorn disagree about the right function: {row['detail']}")
    for row in waiting["replayed on"]:
        if row["engine"] != "lifted":
            kept = {name: row[name] for name in ("engine", "side", "independent")}
            row.clear()
            row |= kept | {"result": SKIPPED, "detail": "it is not installed"}
    in_doubt(waiting, "no independent engine has run the left function (unicorn was skipped, it is not installed)")
    for side in SIDES if named_there else ():
        waiting[side]["registers at entry"] |= {"fs": "0x1000", "gs": "0x2000"}
    folder = with_a_difference(tmp_path / "bundle", genuine, conflicting, waiting)
    done = {f"{SECOND}, default": ran("replay", folder / SECOND)}
    show(tell, genuine, folder, done, "A5a", ELSEWHERE, {"fs and gs there": [name in waiting["left"]["registers at entry"] for name in ("fs", "gs")]})
    tell(changed=f"{FIRST} has a conflict on record, and no value for fs and gs", expected=f"exit status 2, and {FIRST} is named with its conflict")
    ended(done[f"{SECOND}, default"], NOT_CONFIRMED)
    assert f"{FIRST} is about the same input, and there {conflicting['not confirmed because']}" in done[f"{SECOND}, default"].said


# ------------------------------------------------------------------------ A5b


@pytest.mark.parametrize(("change", "words"), SIGNALS.values(), ids=SIGNALS)
@pytest.mark.parametrize("engine", INDEPENDENT)
def test_a5b_what_a_row_there_says_about_a_signal(tell, made, tmp_path, engine, change, words):
    genuine = made(DIVIDES)
    sibling = named(skipped(read(genuine, FAULT), "right"))
    change(row_of(sibling, engine, "left"))
    folder = write(tmp_path / "bundle", genuine, read(genuine, FAULT), sibling)
    states, done = same(folder, FAULT, SECOND), replays(folder, FAULT)
    row = {part: row_of(sibling, engine, "left")[part] for part in ("result", "detail", "output")}
    show(tell, genuine, folder, done, "A5b", INTACT, states | {"this row": row, "the output of its side": sibling["left"]["output"]})
    tell(changed=f"what {engine} says about the function that a signal stops, in {SECOND} alone: {change.__name__.replace('_', ' ')}")
    tell(expected=f"exit status 1 in both modes, and {SECOND} is named with the engine, the function and both values")
    refused(done, FAULT, f"{SECOND} is about the same input", f"the record of {engine} about the left function says that it agrees", *words)


def two_results(saved):
    """The same start, but here both functions return, and the results differ. The file agrees with itself."""
    del saved["contrast"]
    saved["first difference"] = {"what": "return value", "address": None, "left": "0x1", "right": "0x0"}
    for output in (saved["left"]["output"], *(row["output"] for row in saved["replayed on"] if row["side"] == "left" and "output" in row)):
        output.clear()
        output["return value"] = "0x1"
    for row in (row for row in saved["replayed on"] if row["side"] == "left" and "output" in row):
        row["detail"] = ""
    return ["it has a first difference", f"{FAULT} has a contrast"]


def another_contrast(saved):
    """The same signal, and the right function is said to be the one that it stops."""
    saved["contrast"] = "the left function returns and the right one is stopped by SIGFPE at +0x4"
    return ["another contrast", "the left function returns", "the right one returns"]


@pytest.mark.parametrize("change", [two_results, another_contrast], ids=["two results", "another contrast"])
def test_a5b_a_finding_and_another_story(tell, made, tmp_path, change):
    genuine = made(DIVIDES)
    sibling = named(skipped(read(genuine, FAULT), *SIDES))
    words = change(sibling)
    folder = write(tmp_path / "bundle", genuine, read(genuine, FAULT), sibling)
    states, done = same(folder, FAULT, SECOND), replays(folder, FAULT)
    show(tell, genuine, folder, done, "A5b", INTACT, states)
    tell(changed=f"{SECOND} says something else about the same start: {change.__name__.replace('_', ' ')}")
    tell(expected=f"exit status 1 in both modes, and {SECOND} is named with what is different there")
    refused(done, FAULT, f"{SECOND} is about the same input", *words)


def test_a5b_one_file_with_two_stories(tell, made, tmp_path):
    """A file has a difference or a finding. No input shows both."""
    genuine = made(DIVIDES)
    both = copy.deepcopy(read(genuine, FAULT)) | {"first difference": {"what": "return value", "address": None, "left": "0x1", "right": "0x0"}}
    folder = write(tmp_path / "bundle", genuine, both)
    done = replays(folder, FAULT)
    show(tell, genuine, folder, done, "A5b", INTACT, {"entries": [both["contrast"], both["first difference"]]})
    tell(changed=f"{FAULT} has a first difference as well", expected="exit status 1 in both modes, and the reason names both")
    refused(done, FAULT, "no input shows both")


@SIDE
def test_a5b_one_bit_of_a_saved_agreement_with_avx(tell, made, tmp_path, side):
    """Nothing can run this code by default, and the file that is wrong is wrong all the same."""
    genuine = made(AVX)
    changed, words = flipped(named(skipped(read(genuine), OTHER[side])), "native", side)
    folder = with_a_difference(tmp_path / "bundle", genuine, read(genuine), changed)
    states, done = same(folder, FIRST, SECOND), replays(folder, FIRST)
    show(tell, genuine, folder, done, "A5b", INTACT, states)
    tell(changed=f"one bit of what the processor returned for the {side} function, in {SECOND} alone. Its row still says that it agrees")
    tell(expected=f"exit status 1 in both modes. The reason names {SECOND}, native, the {side} function, the return value and both numbers")
    with_avx(done, FIRST, dict.fromkeys(MODES, REJECTED))
    for one in done.values():
        assert any(all(word in line for word in (f"{SECOND} is about the same input", *words)) for line in one.said.splitlines()), one.said


@pytest.mark.parametrize("sides", [("left",), ("right",), SIDES], ids=["left", "right", "both"])
@pytest.mark.parametrize("case", [AVX, DIVIDES], ids=["with AVX", "with a signal"])
def test_a5b_a_partial_record_changes_nothing(tell, made, tmp_path, case, sides):
    genuine, file = made(case), WITNESS[case]
    saved, before = read(genuine, file), digest(genuine / file)
    folder = {AVX: with_a_difference, DIVIDES: write}[case](tmp_path / "bundle", genuine, saved, named(skipped(saved, *sides)))
    states, done = same(folder, file, SECOND), replays(folder, file, SECOND)
    show(tell, genuine, folder, done, "A5b", "this test", states, changed=f"nothing. In {SECOND} no engine could run these functions: {', '.join(sides)}")
    if case == AVX:
        tell(expected="exit status 0 for both files with --native, and 2 without, because nothing else can run this code")
        for name in (file, SECOND):
            with_avx(done, name, {"default": NOT_CONFIRMED, "native": REPRODUCED})
    else:
        tell(expected="exit status 0 for both files in both modes")
        reproduced(done, file, SECOND)
    assert digest(genuine / file) == before
