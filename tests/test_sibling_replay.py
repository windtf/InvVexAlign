"""A5 of the third review, followed up: what another file says about the same input, when one file is replayed alone.

``aligncheck replay`` gets the name of one file. The bundle can have another file about the same start of the machine, under
another name. The reviewed code asked the others only if the chosen file was believed already, and it asked them only for
conflicts that are called conflicts. So a conflict on record was forgotten as soon as the same input went well under another
name (A5a). And a saved agreement that has another result in it went unnoticed next door (A5b).

Every test starts from genuine witnesses, which ``verify --native`` writes. It puts a history together from copies of them,
lists it in result.json as the tool would, and makes the manifest fit. Then it runs the command of the review on the files,
with and without ``--native``, each time as a new process. Both functions really run again there.
"""

import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys

import evidence
import oracle
import pytest
from records import ROOT, digest, ran
from test_saved_witness import CASE, INDEPENDENT, LOST, SIDE, STRANGE, UNREADABLE, WRITTEN, about, read, row_of, told

from invexalign import bundle as bundles
from invexalign import replay as replaying
from invexalign.bundle import damaged
from invexalign.confirm import AGREES, DISAGREES, SIDES, SKIPPED
from invexalign.traces import FLAGS, prepare, same_start
from invexalign.verify import UNDECIDED

pytest_plugins = ["telling"]
pytestmark = pytest.mark.skipif(oracle.runner("x86_64") != [], reason="this needs an x86-64 processor")
#: The reviewer's second script, byte for byte.
SCRIPT, SHA256 = ROOT / "tests" / "witness" / "check_sibling_replay.py", "797fdd82bbb1fb4aa6b1994389d272a8675612bf27316eb6c751112ca6c6391d"
FIRST, SECOND, THIRD = "counterexample.json", "unconfirmed-1.json", "unconfirmed-2.json"
#: Both ways to run a saved input again, and the engines that run then. The second way also runs the machine code on this processor.
MODES = {"default": [], "native": ["--native"]}
TODAY = {"default": {"lifted", "unicorn"}, "native": {"lifted", "unicorn", "native"}}
REPRODUCED, REJECTED, NOT_CONFIRMED, UNREAD = range(4)
#: How the command says what came out.
VERDICTS = {REPRODUCED: "reproduced: ", REJECTED: "REJECTED: ", NOT_CONFIRMED: "not confirmed: "}
ABSENT = "it is not installed"
OTHER = {"left": "right", "right": "left"}
FIXED = "both programs, the case file, the chosen file, every start of the machine, every other row and label, and the manifest fits"
#: The controls for the two cases. Both pass on the reviewed code as well.
FOR_A5A, FOR_A5B = "test_a5a_another_input_is_confirmed_next_to_the_conflict", "test_a5b_a_partial_record_changes_nothing"


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """Genuine evidence for a case, from the command itself. Each is made once."""
    found = {}

    def give(case=CASE):
        if case not in found:
            folder = found[case] = tmp_path_factory.mktemp("genuine") / "bundle"
            done = ran("verify", case, "--out", folder, "--native")
            assert done.status == 1 and [row["result"] for row in read(folder)["replayed on"]] == [AGREES] * 6, done.said
        return found[case]

    return give


@pytest.fixture(scope="module")
def another(tmp_path_factory):
    """A genuine witness about another input: the second one of a run whose first one met a conflict."""
    folder = tmp_path_factory.mktemp("another") / "bundle"
    done = ran("verify", CASE, "--out", folder, "--native", contradict="left first", log=folder.parent / "log")
    assert done.status == 1 and [row["result"] for row in read(folder)["replayed on"]] == [AGREES] * 6, done.said
    return read(folder)


# ------------------------------------------------------------- what a file can say


def named(saved, test="another-name"):
    return copy.deepcopy(saved) | {"test": test}


def in_doubt(saved, because):
    """The words of the tool for a difference that nobody has confirmed."""
    saved |= {"confirmed": False, "not confirmed because": because}
    saved.pop("still open", None)
    return saved


def skipped(saved, *sides):
    """No engine besides the lifted code could run these functions."""
    saved = copy.deepcopy(saved)
    for side in sides:
        for engine in INDEPENDENT:
            row = row_of(saved, engine, side)
            kept = {name: row[name] for name in ("engine", "side", "independent")}
            row.clear()
            row |= kept | {"result": SKIPPED, "detail": ABSENT}
    why = "; ".join(f"{engine} was skipped, {ABSENT}" for engine in INDEPENDENT)
    return in_doubt(saved, f"no independent engine has run the {sides[0]} function ({why})")


def another_result(saved, engine, side):
    """The engine left another number behind than the lifted code, and the tool saw that."""
    saved = copy.deepcopy(saved)
    row = row_of(saved, engine, side)
    then = row["output"]["return value"]
    now = row["output"]["return value"] = hex(int(then, 16) ^ 1)
    row |= {"result": DISAGREES, "detail": f"the return value is {then} when lifted and {now} here"}
    return in_doubt(saved, f"the lifted code and {engine} disagree about the {side} function: {row['detail']}")


def two_ends(saved, engine, side):
    """The engine ran the function twice, and the two runs did not end alike. The tool saw that as well."""
    saved = copy.deepcopy(saved)
    row = row_of(saved, engine, side)
    number = row["output"]["return value"]
    row |= {"result": DISAGREES, "detail": f"rax was {number} the first time and {hex(int(number, 16) ^ 1)} the second time"}
    row["conflict"] = {"between": "a run that nobody watched, and a watched one", "difference": row["detail"], "first": {}, "second": {}}
    return in_doubt(saved, f"{engine} contradicts itself about the {side} function: {row['detail']}")


def flipped(saved, engine, side):
    """One bit of what an engine returned, and nothing else. Its row still says that it agrees. Also what the reason has to say."""
    saved = copy.deepcopy(saved)
    output = row_of(saved, engine, side)["output"]
    then, now = output["return value"], hex(int(output["return value"], 16) ^ 1)
    output["return value"] = now
    return saved, [f"the record of {engine} about the {side} function says that it agrees", f"return value is {now} in its output, and {then}"]


#: The conflicts that an honest tool can have on record.
CONFLICTS = {
    "unicorn sees another result": ("unicorn", another_result),
    "native sees another result": ("native", another_result),
    "native contradicts itself": ("native", two_ends),
}
CONFLICT = pytest.mark.parametrize(("engine", "kind"), CONFLICTS.values(), ids=CONFLICTS)


# ---------------------------------------------------------- bundles and commands


def write(folder, genuine, *files):
    """A copy of the genuine evidence with these files about inputs, listed as the tool lists them, and a manifest that fits."""
    shutil.copytree(genuine, folder)
    names = [FIRST, *(f"unconfirmed-{number}.json" for number in range(1, len(files)))]
    listed = []
    for name, saved in zip(names, files, strict=True):
        (folder / name).write_text(json.dumps(saved | {"replay": f"aligncheck replay {name}"}, indent=1) + "\n")
        if not saved["confirmed"]:
            conflict = any(row["result"] == DISAGREES for row in saved["replayed on"])
            listed.append({"file": name, "test": saved["test"], "conflict": conflict, "because": saved["not confirmed because"]})
    first, inputs = files[0]["first difference"], ", ".join(f"{name} = {value}" for name, value in files[0]["inputs"].items())
    reason = f"with {inputs}, {first['what']} is {first['left']} on the left and {first['right']} on the right"

    def result(data):
        data |= {"unconfirmed": listed, "reason": reason}
        if not files[0]["confirmed"]:
            data |= {"verdict": UNDECIDED, "kind": "replay" if listed[0]["conflict"] else "unconfirmed"}
            data["reason"] += f" when lifted, but {listed[0]['because']}"
            for claim in data["claims"]:
                claim["status"] = "not proved"

    evidence.edit("result.json", result)(folder)
    evidence.reseal(folder)
    # Every file is as it is listed, so nothing but its meaning can speak against this bundle.
    assert damaged(folder) == [] and bundles.read(folder).examples == names
    return folder


def starts(folder, *names):
    """Whether the first of these files is about the same start as each other one, and the start of each function.

    The second part does not go by the tool's own comparison. It has every register, the return address and every byte that a
    function may use, as one digest. Where that is all of memory, the digest leaves it out.
    """
    bundle, found = bundles.read(folder), {}
    samples = {name: replaying._sample(bundle, read(folder, name)) for name in names}
    for name, sample in samples.items():
        found[name] = {}
        for side, party in zip(SIDES, bundle.problem.parties, strict=True):
            setup = prepare(bundle.problem, party, sample)
            state = [["return address", setup.return_address], *sorted([r, v] for r, v in setup.registers.items() if r not in FLAGS)]
            for place, stretches in sorted(setup.layout.items()):
                short = [(first, end) for first, end, _ in stretches if end - first < 1 << 20]
                state += [[place, first, bytes(setup.memory[place][a] for a in range(first, end)).hex()] for first, end in short]
            found[name][side] = hashlib.sha256(json.dumps(state).encode()).hexdigest()
    return [same_start(bundle.problem, samples[names[0]], samples[name]) for name in names[1:]], found


def same(folder, *names):
    """These files are about one start. This goes into the record of the test."""
    equal, digests = starts(folder, *names)
    assert all(equal) and len({json.dumps(state) for state in digests.values()}) == 1, digests
    return {"start of both functions, as a digest": digests}


def replays(folder, *names):
    """The command of the review for each of these files, in both modes."""
    return {f"{name}, {mode}": ran("replay", folder / name, *more) for name in names for mode, more in MODES.items()}


def came_back(one):
    """The engines that have run a function just now and left behind what the file has on record."""
    lines = [line.split() for line in one.said.splitlines() if line.endswith("  as recorded")]
    return {(engine, side) for side, _, engine, *_ in lines}


def ended(one, status):
    """The exit status, and one line with the verdict that belongs to it."""
    assert one.status == status, f"exit status {one.status}, and not {status}: {one.said}"
    for other, words in VERDICTS.items():
        assert sum(line.startswith(words) for line in one.said.splitlines()) == (other == status), one.said


def show(tell, genuine, folder, done, row, control, reached, **facts):
    """Keep what the commands did. The first one stands for the test."""
    first = next(iter(done.values()))
    tell(row=row, control=control, reached=reached, fixed=FIXED, about=about(genuine), evidence={"manifest of the bundle": digest(folder / "manifest.json")})
    tell(command=first.command, exit_status=first.status, said=first.said.splitlines(), commands=told(done), **facts)


def all_went_well(one, mode):
    """Every engine that this mode asks for ran both functions just now, and each left behind what is on record."""
    assert came_back(one) == {(engine, side) for engine in TODAY[mode] for side in SIDES}, one.said


def not_confirmed(done, name, *reasons):
    """Status 2 in both modes, although all goes well today. The line with the verdict has the reason."""
    for mode in MODES:
        one = done[f"{name}, {mode}"]
        ended(one, NOT_CONFIRMED)
        all_went_well(one, mode)
        [last] = [line for line in one.said.splitlines() if line.startswith(VERDICTS[NOT_CONFIRMED])]
        assert all(reason in last for reason in reasons), one.said


def refused(done, name, *words):
    """Status 1 in both modes, although all goes well today. One line has the whole reason."""
    for mode in MODES:
        one = done[f"{name}, {mode}"]
        ended(one, REJECTED)
        all_went_well(one, mode)
        assert any(all(word in line for word in words) for line in one.said.splitlines()), one.said


def reproduced(done, *names):
    for name in names:
        for mode in MODES:
            ended(done[f"{name}, {mode}"], REPRODUCED)
            all_went_well(done[f"{name}, {mode}"], mode)


# ------------------------------------------------------------------------ A5a


@CONFLICT
@SIDE
def test_a5a_a_fresh_agreement_does_not_settle_a_recorded_conflict(tell, made, tmp_path, side, engine, kind):
    genuine = made()
    conflicting = kind(read(genuine), engine, side)
    folder, because = write(tmp_path / "bundle", genuine, conflicting, named(skipped(read(genuine), *SIDES))), conflicting["not confirmed because"]
    before = {path: digest(path) for path in folder.rglob("*") if path.is_file()}
    states, done = same(folder, FIRST, SECOND), replays(folder, SECOND)
    show(tell, genuine, folder, done, "A5a", FOR_A5A, states)
    tell(changed=f"{FIRST} has a conflict on record: {because}. {SECOND} has the same start, and no engine could run it")
    tell(expected=f"exit status 2 in both modes. The reason names {FIRST} and says: {because}")
    not_confirmed(done, SECOND, f"{FIRST} is about the same input, and there {because}")
    assert {path: digest(path) for path in folder.rglob("*") if path.is_file()} == before  # nobody rewrites the evidence


@SIDE
def test_a5a_a_conflict_that_the_tool_itself_wrote_down(tell, made, tmp_path, side):
    """Here a run of the tool met a conflict on every input. Only the file about the first start under another name is added."""
    genuine, honest = made(), tmp_path / "honest"
    first = ran("verify", CASE, "--out", honest, "--native", contradict=side, log=tmp_path / "log")
    names = bundles.read(honest).examples
    assert first.status == 2 and len(names) == 8, first.said
    folder = write(tmp_path / "bundle", honest, *(read(honest, name) for name in names), named(skipped(read(genuine), *SIDES)))
    last = "unconfirmed-8.json"
    states, done = same(folder, FIRST, last), replays(folder, last)
    check = ran("recheck", folder, "--case", CASE, "--regenerate", "--native")
    show(tell, genuine, folder, done, "A5a", FOR_A5A, states | {"the first conflict": first.changed[0]}, check=told({"recheck": check})["recheck"])
    tell(changed=f"{last} has the same start as {FIRST}, and no engine could run it. In the other eight files the tool wrote down a conflict")
    tell(expected=f"exit status 2 in both modes, and {FIRST} is named with the conflict that the tool saw")
    not_confirmed(done, last, f"{FIRST} is about the same input, and there native contradicts itself about the {side} function")
    # The other seven conflicts are about other inputs, and nobody brings them up here.
    assert not any(name in one.said for one in done.values() for name in names[1:])
    assert f"the functions differ on the input another-name as well, but {FIRST} is about the same input" in check.said, check.said


#: Where the chosen file ("this") and the one that speaks against it ("it") can stand, next to files about another input ("else").
ORDERS = {
    "it comes first": ["it", "this"],
    "it comes last": ["this", "it"],
    "it is the first of three": ["it", "else", "this"],
    "it is the last of three": ["else", "this", "it"],
    "it is the second of three": ["else", "it", "this"],
    "it is the eleventh": ["this", *["else"] * 9, "it"],
}
ORDER = pytest.mark.parametrize("order", ORDERS.values(), ids=ORDERS)


def arranged(folder, genuine, order, another, **files):
    """A bundle with these files in this order, and the names that they got."""
    others = (named(another if place == 0 else skipped(another, *SIDES), f"else-{place}") for place in range(len(order)))
    write(folder, genuine, *(files.get(part) or other for part, other in zip(order, others, strict=True)))
    names = dict(zip(order, bundles.read(folder).examples, strict=True))
    return names["this"], names["it"]


@ORDER
def test_a5a_wherever_the_conflict_stands(tell, made, another, tmp_path, order):
    genuine, folder = made(), tmp_path / "bundle"
    conflicting = two_ends(read(genuine), "native", "right")
    chosen, other = arranged(folder, genuine, order, another, this=named(skipped(read(genuine), *SIDES)), it=conflicting)
    states, done = same(folder, chosen, other), replays(folder, chosen)
    show(tell, genuine, folder, done, "A5a", FOR_A5A, states)
    tell(changed=f"{other} has a conflict on record, and {chosen} has the same start. There are {len(order)} files")
    tell(expected=f"exit status 2 in both modes, and {other} is named with its conflict")
    not_confirmed(done, chosen, f"{other} is about the same input, and there {conflicting['not confirmed because']}")


def backwards(saved):
    saved["replayed on"].reverse()
    return saved


#: What else two files with the same start can have in common or not.
LOOKS = {
    "both have the same name for the input": lambda saved, this: (saved, this | {"test": saved["test"]}),
    "the conflict stands in the last row": lambda saved, this: (backwards(saved), this),
    "both have their rows in another order": lambda saved, this: (backwards(saved), backwards(this)),
}


@pytest.mark.parametrize("look", LOOKS.values(), ids=LOOKS)
def test_a5a_names_and_the_order_of_rows_do_not_matter(tell, made, tmp_path, look):
    genuine = made()
    conflicting, waiting = look(another_result(read(genuine), "native", "left"), named(skipped(read(genuine), *SIDES)))
    folder = write(tmp_path / "bundle", genuine, conflicting, waiting)
    states, done = same(folder, FIRST, SECOND), replays(folder, SECOND)
    rows = {saved["test"]: [[row["engine"], row["side"], row["result"]] for row in saved["replayed on"]] for saved in (conflicting, waiting)}
    show(tell, genuine, folder, done, "A5a", FOR_A5A, states | {"rows": rows})
    tell(changed=f"{FIRST} has a conflict on record", expected=f"exit status 2 in both modes, and {FIRST} is named with its conflict")
    not_confirmed(done, SECOND, f"{FIRST} is about the same input, and there {conflicting['not confirmed because']}")


@SIDE
def test_a5a_one_function_was_on_record_already(tell, made, tmp_path, side):
    """The chosen file had an independent run of one function. Only the other one gains its first run today."""
    genuine = made()
    conflicting = another_result(read(genuine), "native", side)
    folder = write(tmp_path / "bundle", genuine, conflicting, named(skipped(read(genuine), OTHER[side])))
    states, done = same(folder, FIRST, SECOND), replays(folder, SECOND)
    show(tell, genuine, folder, done, "A5a", FOR_A5A, states)
    tell(changed=f"{FIRST} has a conflict on record, and {SECOND} has runs of the {side} function alone")
    tell(expected=f"exit status 2 in both modes, and {FIRST} is named with its conflict")
    not_confirmed(done, SECOND, f"{FIRST} is about the same input, and there {conflicting['not confirmed because']}")


OTHER_WORDS = {name: entry for name, entry in WRITTEN.items() if name != "the same words"}
WORDS_OF_A_START = ("inputs", "contents", "further bytes", "every other byte")


@pytest.mark.parametrize(("case", "written"), OTHER_WORDS.values(), ids=OTHER_WORDS)
def test_a5a_the_same_start_in_other_words(tell, made, tmp_path, case, written):
    genuine = made(case)
    conflicting, waiting = another_result(read(genuine), "native", "left"), named(skipped(read(genuine), *SIDES))
    written(waiting)
    folder = write(tmp_path / "bundle", genuine, conflicting, waiting)
    states, done = same(folder, FIRST, SECOND), replays(folder, SECOND)
    words = {name: {part: read(folder, name).get(part) for part in WORDS_OF_A_START} for name in (FIRST, SECOND)}
    show(tell, genuine, folder, done, "A5a", FOR_A5A, states | words)
    tell(changed=f"{SECOND} has the start of {FIRST} in other words", expected=f"exit status 2 in both modes, and {FIRST} is named with its conflict")
    not_confirmed(done, SECOND, f"{FIRST} is about the same input, and there {conflicting['not confirmed because']}")


@pytest.mark.parametrize("claimed", [False, True], ids=["nobody had confirmed it", "it is confirmed on record"])
def test_a5a_a_register_that_an_old_file_leaves_out(tell, made, tmp_path, claimed):
    """The first version of the evidence could leave out registers that a function does not use. That does not make another input either."""
    genuine = made()
    conflicting = another_result(read(genuine), "native", "left")
    files = [read(genuine), named(conflicting)] if claimed else [conflicting, named(skipped(read(genuine), *SIDES))]
    gone = {side: files[1][side]["registers at entry"].pop("r13") for side in SIDES}
    folder, chosen, other = write(tmp_path / "bundle", genuine, *files), *((FIRST, SECOND) if claimed else (SECOND, FIRST))
    evidence.edit("result.json", lambda result: (result.update(schema=1), result.pop("contract profile")))(folder)
    evidence.reseal(folder)
    done = replays(folder, chosen)
    show(tell, genuine, folder, done, "A5a", FOR_A5A, {"r13 in the first file, and not in the second": gone})
    tell(changed=f"{other} has a conflict on record, and {SECOND} has no value for r13. The bundle has version 1")
    tell(expected=f"exit status {REJECTED if claimed else NOT_CONFIRMED} in both modes, and {other} is named with its conflict")
    assert damaged(folder) == []
    (refused if claimed else not_confirmed)(done, chosen, f"{other} is about the same input, and there {conflicting['not confirmed because']}")


def test_a5a_every_conflict_is_named(tell, made, tmp_path):
    """Three files about one start. Two of them have a conflict, each about another function."""
    genuine = made()
    one, other = another_result(read(genuine), "unicorn", "left"), named(two_ends(read(genuine), "native", "right"), "a-third-name")
    folder = write(tmp_path / "bundle", genuine, one, named(skipped(read(genuine), *SIDES)), other)
    states, done = same(folder, FIRST, SECOND, THIRD), replays(folder, SECOND)
    show(tell, genuine, folder, done, "A5a", FOR_A5A, states)
    tell(changed=f"{FIRST} and {THIRD} have a conflict on record", expected="exit status 2 in both modes, and both files are named, each with its conflict")
    not_confirmed(done, SECOND, *(f"{name} is about the same input, and there {s['not confirmed because']}" for name, s in ((FIRST, one), (THIRD, other))))


def test_a5a_the_conflict_is_the_reason_even_if_nothing_can_run_today(tell, made, tmp_path):
    """Without any engine the input is not confirmed anyway. But whoever installs one must not think that this is all that it lacks."""
    genuine = made()
    conflicting = another_result(read(genuine), "native", "left")
    folder, because = write(tmp_path / "bundle", genuine, conflicting, named(skipped(read(genuine), *SIDES))), conflicting["not confirmed because"]
    states, done = same(folder, FIRST, SECOND), {name: ran("replay", folder / name, clean=True) for name in (SECOND, FIRST)}
    show(tell, genuine, folder, done, "A5a", FOR_A5A, states)
    tell(changed=f"{FIRST} has a conflict on record, and today there is no engine", expected="exit status 2 for both files, and the conflict is the reason")
    for one in done.values():
        ended(one, NOT_CONFIRMED)
        assert came_back(one) == {("lifted", side) for side in SIDES}, one.said
    assert f"{FIRST} is about the same input, and there {because}" in done[SECOND].said, done[SECOND].said
    assert f"when this was recorded, {because}" in done[FIRST].said, done[FIRST].said


@CONFLICT
@SIDE
def test_a5a_the_file_with_the_conflict_stays_in_doubt(tell, made, tmp_path, side, engine, kind):
    """The same bundles, and the other name. The reviewed code already got this one right."""
    genuine = made()
    conflicting = kind(read(genuine), engine, side)
    folder, because = write(tmp_path / "bundle", genuine, conflicting, named(skipped(read(genuine), *SIDES))), conflicting["not confirmed because"]
    states, done = same(folder, FIRST, SECOND), replays(folder, FIRST)
    show(tell, genuine, folder, done, "A5a", "this test", states)
    tell(changed=f"{FIRST} has a conflict on record: {because}", expected="exit status 2 in both modes, with this conflict")
    not_confirmed(done, FIRST, f"when this was recorded, {because}")


@CONFLICT
@SIDE
def test_a5a_another_input_is_confirmed_next_to_the_conflict(tell, made, another, tmp_path, side, engine, kind):
    """The second file is about another address and another word. Its outputs and its first difference come from a genuine run."""
    genuine = made()
    conflicting = kind(read(genuine), engine, side)
    folder, because = write(tmp_path / "bundle", genuine, conflicting, named(skipped(another, *SIDES))), conflicting["not confirmed because"]
    [equal], digests = starts(folder, FIRST, SECOND)
    inputs, done = {name: read(folder, name)["inputs"] for name in (FIRST, SECOND)}, replays(folder, SECOND, FIRST)
    check = ran("recheck", folder, "--case", CASE, "--regenerate", "--native")
    show(tell, genuine, folder, done, "A5a", "this test", {"start of both functions, as a digest": digests, "inputs": inputs})
    tell(changed=f"{FIRST} has a conflict on record, and {SECOND} is about another input", check=told({"recheck": check})["recheck"])
    tell(expected=f"exit status 0 for {SECOND} in both modes. {FIRST} still ends with 2, and the check of the whole bundle still shows its conflict")
    assert not equal and digests[FIRST] != digests[SECOND] and inputs[FIRST] != inputs[SECOND]
    reproduced(done, SECOND)
    assert not any(FIRST in done[f"{SECOND}, {mode}"].said for mode in MODES)
    not_confirmed(done, FIRST, f"when this was recorded, {because}")
    assert because in (folder / "result.json").read_text()
    [line] = [line for line in check.said.splitlines() if "STILL OPEN" in line and FIRST in line]
    assert because in line, check.said


@CONFLICT
@SIDE
def test_a5a_a_conflict_still_stands_against_a_claim_on_record(tell, made, tmp_path, side, engine, kind):
    """The chosen file calls the difference confirmed. The reviewed code already refused that."""
    genuine = made()
    conflicting = named(kind(read(genuine), engine, side))
    folder, because = write(tmp_path / "bundle", genuine, read(genuine), conflicting), conflicting["not confirmed because"]
    states, done = same(folder, FIRST, SECOND), replays(folder, FIRST, SECOND)
    show(tell, genuine, folder, done, "A5a", "this test", states)
    tell(changed=f"{SECOND} has a conflict on record, and {FIRST} says that the difference is confirmed")
    tell(expected=f"exit status 1 for {FIRST}, and 2 for {SECOND}, in both modes")
    refused(done, FIRST, f"{SECOND} is about the same input, and there {because}")
    not_confirmed(done, SECOND, f"when this was recorded, {because}")


# ------------------------------------------------------------------------ A5b


def partial(genuine, side):
    """The same start under another name, with both engines on one side and none on the other."""
    return named(skipped(read(genuine), OTHER[side]))


@pytest.mark.parametrize("engine", INDEPENDENT)
@SIDE
def test_a5b_one_bit_of_a_saved_agreement_in_another_file(tell, made, tmp_path, side, engine):
    genuine = made()
    sibling = partial(genuine, side)
    changed, words = flipped(sibling, engine, side)
    folder, intact = write(tmp_path / "bundle", genuine, read(genuine), changed), write(tmp_path / "intact", genuine, read(genuine), sibling)
    states, done = same(folder, FIRST, SECOND), replays(folder, FIRST)
    differ = sorted(path.name for path in folder.rglob("*") if path.is_file() and digest(path) != digest(intact / path.relative_to(folder)))
    show(tell, genuine, folder, done, "A5b", FOR_A5B, states | {"files that are not as in the intact copy": differ})
    for name in (SECOND, "manifest.json"):
        shutil.copyfile(intact / name, folder / name)
    restored = replays(folder, FIRST)
    tell(changed=f"one bit of what {engine} returned for the {side} function, in {SECOND} alone. Its row still says that it agrees", restored=told(restored))
    tell(expected=f"exit status 1 in both modes. The reason names {SECOND}, {engine}, the {side} function, the return value and both numbers")
    assert differ == ["manifest.json", SECOND]
    refused(done, FIRST, f"{SECOND} is about the same input", *words)
    reproduced(restored, FIRST)


def strange(change, words):
    """What happens to a row, and what the reason has to name, as one function."""
    return lambda row: (change(row), words)[1]


#: Rows that claim agreement and cannot come from a run that agreed. The one that calls itself a conflict is not among them.
WRONG = LOST | {name: strange(*entry) for name, entry in STRANGE.items() if "conflict" not in name}


@pytest.mark.parametrize("change", WRONG.values(), ids=WRONG)
def test_a5b_a_row_there_that_no_run_can_leave_behind(tell, made, tmp_path, change):
    genuine = made()
    sibling = partial(genuine, "left")
    words = change(row_of(sibling, "native", "left"))
    folder = write(tmp_path / "bundle", genuine, read(genuine), sibling)
    states, done = same(folder, FIRST, SECOND), replays(folder, FIRST)
    show(tell, genuine, folder, done, "A5b", FOR_A5B, states, changed=f"the native row of the left function in {SECOND} alone")
    tell(expected=f"exit status 1 in both modes, and {SECOND} is named with {' and '.join(words)}")
    refused(done, FIRST, f"{SECOND} is about the same input", *words)


@ORDER
def test_a5b_wherever_the_wrong_row_stands(tell, made, another, tmp_path, order):
    """If the chosen file comes first, it is believed. Otherwise nobody could run it. If the wrong row comes first, the verdict rests on that file."""
    genuine, folder = made(), tmp_path / "bundle"
    changed, words = flipped(read(genuine) if order[0] == "it" else partial(genuine, "right"), "unicorn", "right")
    waiting = read(genuine) if order[0] == "this" else named(skipped(read(genuine), *SIDES), "a-third-name")
    chosen, other = arranged(folder, genuine, order, another, this=waiting, it=changed)
    states, done = same(folder, chosen, other), replays(folder, chosen)
    show(tell, genuine, folder, done, "A5b", FOR_A5B, states)
    tell(changed=f"one bit of what unicorn returned for the right function, in {other}. {chosen} has the same start, and there are {len(order)} files")
    tell(expected=f"exit status 1 in both modes, and {other} is named with the engine, the function, the place and both numbers")
    refused(done, chosen, f"{other} is about the same input", *words)


def another_number(saved):
    """The left function returns something else in the whole file: in its own output, in every row, and in the first difference."""
    then = saved["left"]["output"]["return value"]
    now = hex(int(then, 16) ^ 4)
    for output in (saved["left"]["output"], *(row["output"] for row in saved["replayed on"] if row["side"] == "left")):
        output["return value"] = now
    saved["first difference"]["left"] = now
    return ["the left function", "return value", now, then]


def another_first_difference(saved):
    saved["first difference"] = {"what": "byte 0 of word", "address": saved["inputs"]["P"], "left": "0x0", "right": "0x1"}
    return ["first difference", "byte 0 of word", "return value"]


def another_load(saved):
    """The processor would have loaded from another address, with the same result."""
    row_of(saved, "native", "left")["accesses"][0] = "load 4 0x1000"
    return ["native", "the left function", "'accesses'"]


#: A file can agree with itself and still say something else about the same runs than the chosen one.
STORIES = {"another return value": another_number, "another first difference": another_first_difference, "another load": another_load}


@pytest.mark.parametrize("change", STORIES.values(), ids=STORIES)
def test_a5b_two_files_that_tell_different_stories(tell, made, tmp_path, change):
    genuine = made()
    sibling = partial(genuine, "left")
    words = change(sibling)
    folder = write(tmp_path / "bundle", genuine, read(genuine), sibling)
    states, done = same(folder, FIRST, SECOND), replays(folder, FIRST)
    show(tell, genuine, folder, done, "A5b", FOR_A5B, states)
    tell(changed=f"{SECOND} agrees with itself, and says something else about the same start: {', '.join(words)}")
    tell(expected=f"exit status 1 in both modes, and {SECOND} is named with what is different there")
    refused(done, FIRST, f"{SECOND} is about the same input", *words)


def test_a5b_a_load_that_only_a_run_today_can_refute(tell, made, tmp_path):
    """No other file has a run on the processor. So the wrong list comes to light as soon as somebody asks for one, and not before."""
    genuine = made()
    sibling, waiting = partial(genuine, "left"), named(skipped(read(genuine), *SIDES), "a-third-name")
    words = another_load(sibling)
    folder = write(tmp_path / "bundle", genuine, sibling, waiting)
    states, done = same(folder, FIRST, SECOND), replays(folder, SECOND)
    show(tell, genuine, folder, done, "A5b", FOR_A5B, states)
    tell(changed=f"the first load in the native row of {FIRST}")
    tell(expected=f"exit status 1 with --native, and {FIRST} is named. Without --native nobody can know, so exit status 0")
    ended(done[f"{SECOND}, default"], REPRODUCED)
    ended(done[f"{SECOND}, native"], REJECTED)
    assert any(all(word in line for word in (FIRST, *words)) for line in done[f"{SECOND}, native"].said.splitlines()), done[f"{SECOND}, native"].said


#: What result.json can say about the other file that its own rows do not say.
LISTED = {
    "a conflict that the file does not have": {"conflict": True},
    "a reason that the file does not have": {"because": "native contradicts itself about the left function: rax was 0x1 and then 0x0"},
}


@pytest.mark.parametrize("words", LISTED.values(), ids=LISTED)
def test_a5b_the_result_says_something_else_about_the_other_file(tell, made, tmp_path, words):
    genuine = made()
    folder = write(tmp_path / "bundle", genuine, read(genuine), partial(genuine, "left"))
    evidence.edit("result.json", lambda result: result["unconfirmed"][0].update(words))(folder)
    evidence.reseal(folder)
    states, done = same(folder, FIRST, SECOND), replays(folder, FIRST)
    show(tell, genuine, folder, done, "A5b", FOR_A5B, states | words)
    tell(changed=f"what result.json says about {SECOND}", expected=f"exit status 1 in both modes, with {SECOND} and result.json as the reason")
    assert damaged(folder) == []
    refused(done, FIRST, f"{SECOND} is about the same input", "result.json")


def another_argument(saved):
    saved["inputs"]["P"] = hex(int(saved["inputs"]["P"], 16) + 64)


def another_register(saved):
    values = saved["left"]["registers at entry"]
    values["rdi"] = hex(int(values["rdi"], 16) + 64)


#: Besides words that the tool never writes, two parts of a start that do not fit each other.
UNCLEAR = UNREADABLE | {
    "an argument that its register does not have": (another_argument, "L.rdi = P does not hold"),
    "a register that does not have its argument": (another_register, "L.rdi = P does not hold"),
}


@pytest.mark.parametrize(("written", "word"), UNCLEAR.values(), ids=UNCLEAR)
def test_a5b_a_start_that_nobody_can_read(tell, made, tmp_path, written, word):
    """Nobody can say whether that file is about the same input. So nobody can say either what is on record about it."""
    genuine = made()
    sibling = partial(genuine, "left")
    written(sibling)
    folder = write(tmp_path / "bundle", genuine, read(genuine), sibling)
    done = replays(folder, FIRST)
    show(tell, genuine, folder, done, "A5b", FOR_A5B, {"what is wrong with it": word})
    tell(changed=f"one part of the start in {SECOND}", expected=f"exit status 3 in both modes, with {SECOND} as the reason")
    for one in done.values():
        assert one.status == UNREAD and f"whether {SECOND} is about the same input" in one.said and word in one.said, one.said


@pytest.mark.parametrize("sides", [("left",), ("right",), SIDES], ids=["left", "right", "both"])
def test_a5b_a_partial_record_changes_nothing(tell, made, tmp_path, sides):
    """Engines that were really skipped leave a gap in one file. They take nothing away from the other."""
    genuine = made()
    folder = write(tmp_path / "bundle", genuine, read(genuine), named(skipped(read(genuine), *sides)))
    states, done = same(folder, FIRST, SECOND), replays(folder, FIRST, SECOND)
    show(tell, genuine, folder, done, "A5b", "this test", states, changed=f"nothing. In {SECOND} no engine could run these functions: {', '.join(sides)}")
    tell(expected="exit status 0 for both files in both modes")
    reproduced(done, FIRST, SECOND)


@pytest.mark.parametrize("engine", INDEPENDENT)
@SIDE
def test_a5b_the_changed_file_itself_is_refused(tell, made, tmp_path, side, engine):
    """The same bundles, and the other name. The reviewed code already refused this one."""
    genuine = made()
    changed, words = flipped(partial(genuine, side), engine, side)
    folder = write(tmp_path / "bundle", genuine, read(genuine), changed)
    states, done = same(folder, FIRST, SECOND), replays(folder, SECOND)
    show(tell, genuine, folder, done, "A5b", "this test", states)
    tell(changed=f"one bit of what {engine} returned for the {side} function, in {SECOND}", expected="exit status 1 in both modes")
    for mode in MODES:
        ended(done[f"{SECOND}, {mode}"], REJECTED)
        assert all(word in done[f"{SECOND}, {mode}"].said for word in words), done[f"{SECOND}, {mode}"].said


def test_a5b_a_wrong_row_about_another_input_changes_nothing(tell, made, another, tmp_path):
    """Nobody can believe the second file. But it says nothing about the input of the first one."""
    genuine = made()
    changed, words = flipped(named(skipped(another, "right")), "native", "left")
    folder = write(tmp_path / "bundle", genuine, read(genuine), changed)
    [equal], digests = starts(folder, FIRST, SECOND)
    done, check = replays(folder, FIRST, SECOND), ran("recheck", folder, "--case", CASE, "--regenerate")
    show(tell, genuine, folder, done, "A5b", "this test", {"start of both functions, as a digest": digests}, check=told({"recheck": check})["recheck"])
    tell(changed=f"one bit of what native returned for the left function, in {SECOND}, which is about another input")
    tell(expected=f"exit status 0 for {FIRST} and 1 for {SECOND} in both modes, and the check of the whole bundle refuses it")
    assert not equal and digests[FIRST] != digests[SECOND]
    reproduced(done, FIRST)
    for mode in MODES:
        ended(done[f"{SECOND}, {mode}"], REJECTED)
    assert check.status == REJECTED and all(word in check.said for word in (SECOND, *words)), check.said


# -------------------------------------------------- the second script of the review


def test_the_second_script_of_the_review_finds_no_fault(tell):
    """Byte for byte as it came. It reaches for two things inside the tool of pull request 2, and on_this_version.py hands them to it."""
    assert digest(SCRIPT) == SHA256
    command = [sys.executable, "-BS", *(path.relative_to(ROOT).as_posix() for path in (SCRIPT.with_name("on_this_version.py"), SCRIPT))]
    done = subprocess.run(command, cwd=ROOT, env={"PATH": os.environ["PATH"]}, capture_output=True, text=True, check=False)
    said = (done.stdout + done.stderr).splitlines()
    tell(row="the script", changed="what the script itself changes", fixed="everything else", expected="exit status 0", control="inside the script", said=said)
    tell(command=" ".join(["python3", *command[1:]]), exit_status=done.returncode)
    assert done.returncode == 0 and said[-1] == "Failed decisions 0 of 4. All 10 controls passed.", said
