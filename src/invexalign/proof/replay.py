"""Running a saved counterexample again, or an input that a fault ends on one side only.

The file is not taken at its word. The input is rebuilt from it, held against the
contract, and run on the lifted code and on every engine at hand. Both endings and what
differs between them have to come out as they were saved, and an engine that reads the
machine code by itself has to confirm both sides.

If an engine once contradicted the lifted code or itself on this input, the file says so,
and then the input stays open. Another run that goes well does not explain the first one.

Before anything runs, the file has to agree with itself. Each engine that agrees has the
whole output of its side on record, and was about the programs of this bundle. That does not
depend on which engines are at hand today, so a new run cannot make up for it either.

A bundle can have several files about the same start of the machine, whatever they call their
inputs. All of them are about the same two runs. So a conflict in one of them leaves the input
open in each, even where it is confirmed for the first time today. And a file that contradicts
itself, or another one, speaks against all of them.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import pathlib
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace

from ..execution.confirm import (
    AGREES,
    SIDES,
    SKIPPED,
    Replay,
    conflict,
    disorder,
    doubt,
    recorded,
    replay_to_json,
    replays_in,
    retold,
    shown,
    unlike,
    unseen,
    unwatched,
)
from ..execution.engines import BLOCKS, replay_on
from ..model.contract import Problem
from ..model.machine import PUBLIC
from ..model.traces import (
    FOUND,
    Contrast,
    Mismatch,
    Pair,
    Sample,
    compare,
    contrast,
    ending_of,
    extent,
    memory_from_json,
    number_from_json,
    observe,
    public_memory,
    return_slots,
    rule_from_json,
    same_start,
)
from .bundle import COUNTEREXAMPLE, FAULT, Bundle, BundleError, damaged, difference_to_json, load_json, read, sum_up
from .outcome import DIFFERENT

#: Registers that the first files of version 2 do not know. No function in them uses one.
LATER = {"fs", "gs"}


@dataclass
class Rerun:
    """What became of a saved input."""

    saved: Mapping
    sample: Sample
    replays: list[Replay] = field(default_factory=list)
    #: Whatever did not come out as it was saved.
    problems: list[str] = field(default_factory=list)
    #: Why what it shows is not confirmed here, if it is not.
    doubt: str = ""
    #: Whether that is only because no engine could run one of the two functions, neither now nor when it was saved.
    unseen: bool = False
    #: What evidence is still missing for a difference that is confirmed.
    open: list[str] = field(default_factory=list)


def replay(path: pathlib.Path, engines: Sequence[str]) -> tuple[Bundle, Rerun]:
    """Run the input in a ``counterexample.json``, an ``unconfirmed-1.json`` or a ``fault.json`` on every engine that can take it."""
    folder = path.parent
    if path.name not in (COUNTEREXAMPLE, FAULT) and not re.fullmatch(r"unconfirmed-\d+\.json", path.name):
        raise BundleError(f"only a {COUNTEREXAMPLE}, an unconfirmed-1.json or a {FAULT} can be run again, not {path.name}")
    if problems := damaged(folder):
        raise BundleError(f"the evidence was altered: {problems[0]}")
    bundle = read(folder)
    return bundle, rerun(bundle, engines, path.name)


def rerun(bundle: Bundle, engines: Sequence[str], name: str = COUNTEREXAMPLE) -> Rerun:
    """Run one of the inputs of a bundle again. If the verdict or a finding rests on it, the record has to bear that out.

    The record is all that the bundle has about this input, in this file and in every other one.
    """
    with _reading(f"cannot read {'the counterexample' if name == COUNTEREXAMPLE else name} in {bundle.folder}"):
        this = _file(bundle, name)
        found = Rerun(this.saved, this.sample, problems=_wrong(bundle, this))
        said = {side: this.saved[side]["output"] for side in SIDES}, this.saved[this.kind]
        rows = [(row, "was recorded") for row in this.saved["replayed on"]]
        conflicts = [f"when this was recorded, {against}"] if (against := conflict(this.replays)) else []
    sound = [] if found.problems else [this]
    for other in _about_the_same(bundle, this):
        same = f"{other.name} is about the same input"
        with _reading(f"{same}, and nobody can read what it says"):
            wrong = [f"something is wrong there: {what}" for what in _wrong(bundle, other)]
            wrong = wrong or [what for file in sound for what in _contradictions(file, other)]
            found.problems += [f"{same}, and {what}" for what in wrong]
            if not wrong:
                sound.append(other)
                rows += [(row, f"{other.name} says, which is about the same input") for row in other.saved["replayed on"] if row["result"] == AGREES]
            if against := conflict(other.replays):
                conflicts.append(f"{same}, and there {against}")
                if this.believed:
                    found.problems.append(f"it calls the {this.shows} confirmed, but {conflicts[-1]}")
    _run(bundle, engines, found, contrast if this.kind == CONTRAST else compare, *said, rows)
    if conflicts:  # whatever comes out today does not explain what went wrong then
        found.doubt = "; ".join([*filter(None, [conflict(found.replays)]), *conflicts])
    found.unseen = unseen(found.replays) and not conflicts
    if found.doubt:
        found.open = []
    return found


#: What a file says about its input: the first difference between two results, or how a fault ends the two functions differently.
FIRST_DIFFERENCE, CONTRAST = "first difference", "contrast"


@dataclass(frozen=True)
class _File:
    """What a bundle has on record about an input under one name."""

    name: str
    saved: Mapping
    sample: Sample
    #: Whether it calls that confirmed, or the verdict rests on it.
    believed: bool

    @property
    def kind(self) -> str:
        """The files that a verdict or a finding rests on have a kind of their own. An input in doubt says which one it is."""
        return CONTRAST if self.name == FAULT or (self.name != COUNTEREXAMPLE and CONTRAST in self.saved) else FIRST_DIFFERENCE

    @property
    def shows(self) -> str:
        return "finding" if self.kind == CONTRAST else "difference"

    @property
    def replays(self) -> list[Replay]:
        return replays_in(self.saved)


def _file(bundle: Bundle, name: str) -> _File:
    saved = load_json(bundle.folder / name)
    believed = saved.get("confirmed") is True or (bundle.result["verdict"], name) == (DIFFERENT, COUNTEREXAMPLE)
    return _File(name, saved, _sample(bundle, saved), believed)


def _about_the_same(bundle: Bundle, this: _File) -> Iterator[_File]:
    """The other files about the same start. What they and their inputs are called says nothing about that."""
    for name in bundle.inputs:
        if name != this.name:
            with _reading(f"nobody can say whether {name} is about the same input"):
                other = _file(bundle, name)
                same = _same(bundle, this, other)
            if same:
                yield other


def _same(bundle: Bundle, one: _File, other: _File) -> bool:
    """Whether two files are about one start. An old file may leave out registers that its functions do not use. They make no difference."""
    parties = list(zip(SIDES, bundle.problem.parties, strict=True))
    there = [(file.saved[side]["registers at entry"], party) for file in (one, other) for side, party in parties]
    left_out = {f"{party.label}.{name}": 0 for values, party in there for name in party.abi.registers if name not in values}
    if same_start(bundle.problem, *(replace(file.sample, registers={**file.sample.registers, **left_out}) for file in (one, other))):
        return True
    observe(bundle.problem, other.sample, 0)  # raises if its arguments say one thing and its registers another
    return False


@contextlib.contextmanager
def _reading(otherwise: str) -> Iterator[None]:
    """Say this if a file lacks something there, or has it in a form that the tool never writes."""
    try:
        yield
    except BundleError:
        raise
    except (OSError, ValueError, KeyError, TypeError, AttributeError, AssertionError) as problem:
        raise BundleError(f"{otherwise}: {type(problem).__name__}: {problem}") from problem


def _wrong(bundle: Bundle, file: _File) -> list[str]:
    """Where a file does not agree with itself, with the programs of its bundle or with result.json. No engine has to run for that."""
    saved, records = file.saved, file.replays
    found = [*disorder(saved), *_other_programs(bundle, records), *_listed(bundle, file.name, saved, records)]
    if FIRST_DIFFERENCE in saved and CONTRAST in saved:
        found.append("it has a difference between two results and a fault that ends only one function, and no input shows both")
    if saved.get("still open", unwatched(records)) != unwatched(records):
        found.append("what it calls still open is not what its own replays leave open")
    against = recorded(saved)
    if file.believed and not found and against:
        found.append(f"it calls the {file.shows} confirmed, but on its own record {against}")
    if not file.believed and not against:
        found.append(f"it says that nobody has confirmed the {file.shows}, but on its own record both sides are confirmed")
    return found


def _contradictions(one: _File, other: _File) -> Iterator[str]:
    """Where the other file says something else than the first one. Both are about the same two runs, so nothing should be different."""
    ours, theirs = one.saved, other.saved
    if other.kind != one.kind:
        yield f"it has a {other.kind}, and {one.name} has a {one.kind}"
    elif theirs[one.kind] != ours[one.kind]:
        there, here = (json.dumps(saved[one.kind]) for saved in (theirs, ours))
        yield f"it has another {one.kind} than {one.name}: {there}, and not {here}"
    for side in SIDES:
        if wrong := unlike(theirs[side]["output"], ours[side]["output"], f"the one of {one.name}"):
            yield f"it has another output for the {side} function: {wrong}"
    for row in (row for row in theirs["replayed on"] if row["result"] == AGREES):
        for part in (part for mine in ours["replayed on"] for part in retold(row, mine) if part != "output"):  # that one is the output above
            yield f"its record of {row['engine']} about the {row['side']} function has another entry for {part!r} than the one of {one.name}"


def _other_programs(bundle: Bundle, records: Sequence[Replay]) -> Iterator[str]:
    """Rows of engines that read a program by themselves, but not the one that this bundle is about."""
    for side, party in zip(SIDES, bundle.problem.parties, strict=True):
        function = party.function
        wanted = {"program": getattr(bundle.case, side).sha256, "entry point": hex(function.address)}
        if function.code:  # an older bundle may not have it
            wanted["machine code"] = hashlib.sha256(function.code).hexdigest()
        for then in records:
            if then.side != side or not then.independent or then.result == SKIPPED:
                continue
            if wrong := next((part for part, value in wanted.items() if then.record.get(part) != value), None):
                what = f"another {wrong} than this bundle" if wrong in then.record else f"nothing for {wrong!r}"
                yield f"the record of {then.engine} about the {side} function has {what}"


def _listed(bundle: Bundle, name: str, saved: Mapping, records: Sequence[Replay]) -> Iterator[str]:
    """What result.json says about an input in doubt has to be what its own file says. Whoever reads only the result sees the conflict there."""
    here = {"file": name, "test": saved["test"], "conflict": bool(conflict(records)), "because": saved.get("not confirmed because")}
    if any(row["file"] == name and row != here for row in bundle.result.get("unconfirmed", [])):
        yield "result.json does not say the same about it"


def _sample(bundle: Bundle, saved: Mapping) -> Sample:
    """The input as it was saved: arguments, memory, and all registers of both sides. Nothing is made up."""
    problem, complete = bundle.problem, bundle.result["schema"] > 1
    registers: dict[str, int] = {}
    stacks = {}
    for side, party in zip(SIDES, problem.parties, strict=True):
        state, there = saved[side], party.abi.registers
        values = state["registers at entry"]
        missing = sorted(there.keys() - values.keys())
        if complete and missing and not (bundle.result["schema"] == 2 and LATER.issuperset(missing) and party.function.used.isdisjoint(missing)):
            raise ValueError(f"it has no value for {', '.join(missing)} of the {side} function")
        if unknown := sorted(values.keys() - there.keys()):
            raise ValueError(f"it has a value for {', '.join(unknown)} of the {side} function, and there is no such register")
        registers |= {f"{party.label}.{name}": 0 for name in missing if name in LATER}
        registers |= {f"{party.label}.{name}": _number(value, there[name], f"{name} of the {side} function") for name, value in values.items()}
        registers[str(party.return_address.param)] = _number(state["return address"], 64, f"the return address of the {side} function")
        if complete:
            stacks[party.label] = rule_from_json(state["every other stack byte"])
    inputs = {i.name: _number(saved["inputs"][i.name], i.bits, i.name) for i in problem.contract.inputs}
    if unknown := sorted(saved["inputs"].keys() - inputs.keys()):
        raise ValueError(f"it has a value for {', '.join(unknown)}, and the contract has no such input")
    # A bundle of version 1 can lack registers that the function does not use and the contents of unused stack.
    sample = Sample(saved["test"], FOUND, inputs, seed="replay", registers=registers, stacks=stacks, **memory_from_json(problem, saved))
    if complete:
        _all_there(problem, sample, saved.get("regions not shown", {}))
    return sample


def _number(text: str, bits: int, what: str) -> int:
    try:
        return number_from_json(text, bits)
    except ValueError as problem:
        raise ValueError(f"{what}: {problem}") from problem


def _all_there(problem: Problem, sample: Sample, unseen: Mapping[str, Mapping]) -> None:
    """Every region has its bytes in the file, or a digest of what the rest of the file says about them. No byte is there twice."""
    memory = public_memory(problem, sample)
    named = return_slots(problem, sample)
    for region in problem.contract.regions:
        place = extent(region, sample.inputs)
        if region.name in sample.contents:
            named[PUBLIC].append(place)
        elif region.name not in unseen:
            raise ValueError(f"it does not say what {region.name} holds")
        elif sum_up(memory, place) != unseen[region.name]:
            raise ValueError(f"the bytes of {region.name} are not the ones that it was about")
    for name, here in sample.cells.items():
        if twice := next((address for address in here if any(address in place for place in named[name])), None):
            raise ValueError(f"it has two entries for the byte at {twice:#x}")


#: Looks at a pair of runs for a difference between two results, or for a fault that ends them differently.
Look = Callable[[Problem, Pair], Mismatch | Contrast | None]


def _run(
    bundle: Bundle, engines: Sequence[str], found: Rerun, look: Look, outputs: Mapping[str, dict], saved: object, rows: Sequence[tuple[Mapping, str]]
) -> None:
    problem, sample = bundle.problem, found.sample
    try:
        pair = observe(problem, sample, BLOCKS)
    except AssertionError as wrong:
        found.problems.append(str(wrong))
        return
    if pair is None:
        found.problems.append("the contract does not allow this input")
        return
    if (shows := look(problem, pair)) is None:
        without = look is compare and contrast(problem, pair)
        found.problems.append(f"there are no two results on this input, because {without}" if without else "the lifted functions do not differ on this input")
        return
    if isinstance(shows, Contrast):
        if str(shows) != saved:
            found.problems.append(f"{shows}, and that is not as recorded")
    elif difference_to_json(shows) != saved:
        found.problems.append(f"the first difference is {shows.what}, and not as recorded")
    for side, party, trace in zip(SIDES, problem.parties, (pair.left, pair.right), strict=True):
        ending = ending_of(problem, party, trace)
        if ending is None or shown(problem, sample, ending) != outputs[side]:
            found.problems.append(f"the {side} function leaves something else behind than was recorded")
    found.replays = replay_on(engines, [bundle.folder / "functions" / f"{side}.bin" for side in SIDES])(problem, sample)
    for replay in found.replays:
        now = replay_to_json(problem, sample, replay)
        for part, where in ((part, where) for then, where in rows for part in retold(then, now)):
            found.problems.append(f"the run of the {replay.side} function on {replay.engine} has another entry for {part!r} than {where}")
    found.doubt = doubt(problem, sample, shows, found.replays)
    found.open = [] if found.doubt else unwatched(found.replays)


__all__ = ["Rerun", "replay", "rerun"]
