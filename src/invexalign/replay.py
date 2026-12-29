"""Running a saved counterexample again, or an input that a fault ends on one side only.

The file is not taken at its word. The input is rebuilt from it, held against the
contract, and run on the lifted code and on every engine at hand. Both endings and what
differs between them have to come out as they were saved, and an engine that reads the
machine code by itself has to confirm both sides.
"""

from __future__ import annotations

import pathlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from .bundle import COUNTEREXAMPLE, FAULT, Bundle, BundleError, damaged, difference_to_json, load_json, read, sum_up
from .confirm import SIDES, Replay, doubt, replay_to_json, retold, shown, unwatched
from .contract import Problem
from .engines import BLOCKS, replay_on
from .machine import PUBLIC
from .traces import (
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
    observe,
    public_memory,
    return_slots,
    rule_from_json,
)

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
    #: What evidence is still missing for a difference that is confirmed.
    open: list[str] = field(default_factory=list)


def replay(path: pathlib.Path, engines: Sequence[str]) -> tuple[Bundle, Rerun]:
    """Run the input in a ``counterexample.json`` or a ``fault.json`` on every engine that can take it."""
    folder = path.parent
    if path.name not in (COUNTEREXAMPLE, FAULT):
        raise BundleError(f"only a {COUNTEREXAMPLE} or a {FAULT} can be run again, not {path.name}")
    if problems := damaged(folder):
        raise BundleError(f"the evidence was altered: {problems[0]}")
    bundle = read(folder)
    return bundle, rerun(bundle, engines, path.name)


def rerun(bundle: Bundle, engines: Sequence[str], name: str = COUNTEREXAMPLE) -> Rerun:
    try:
        saved = load_json(bundle.folder / name)
        found = Rerun(saved, _sample(bundle, saved))
        records = [Replay(r["engine"], r["side"], r["result"], r["detail"], r["independent"], record=r) for r in saved["replayed on"]]
        outputs = {side: saved[side]["output"] for side in SIDES}
        said = outputs, saved["contrast" if name == FAULT else "first difference"], [then.record for then in records]
        if saved.get("still open", unwatched(records)) != unwatched(records):
            found.problems.append("what it calls still open is not what its own replays leave open")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as problem:
        raise BundleError(f"cannot read the input in {bundle.folder / name}: {type(problem).__name__}: {problem}") from problem
    _run(bundle, engines, found, contrast if name == FAULT else compare, *said)
    return found


def _sample(bundle: Bundle, saved: Mapping) -> Sample:
    """The input as it was saved: arguments, memory, and all registers of both sides. Nothing is made up."""
    problem, complete = bundle.problem, bundle.result["schema"] > 1
    registers: dict[str, int] = {}
    stacks = {}
    for side, party in zip(SIDES, problem.parties, strict=True):
        state = saved[side]
        missing = sorted(party.abi.registers.keys() - state["registers at entry"].keys())
        if complete and missing and not (LATER.issuperset(missing) and party.function.used.isdisjoint(missing)):
            raise ValueError(f"it has no value for {', '.join(missing)} of the {side} function")
        registers |= {f"{party.label}.{name}": 0 for name in missing if name in LATER}
        registers |= {f"{party.label}.{name}": int(value, 16) for name, value in state["registers at entry"].items()}
        registers[str(party.return_address.param)] = int(state["return address"], 16)
        if complete:
            stacks[party.label] = rule_from_json(state["every other stack byte"])
    inputs = {i.name: int(saved["inputs"][i.name], 16) for i in problem.contract.inputs}
    # A bundle of version 1 can lack registers that the function does not use and the contents of unused stack.
    sample = Sample(saved["test"], FOUND, inputs, seed="replay", registers=registers, stacks=stacks, **memory_from_json(problem, saved))
    if complete:
        _all_there(problem, sample, saved.get("regions not shown", {}))
    return sample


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


def _run(bundle: Bundle, engines: Sequence[str], found: Rerun, look: Look, outputs: Mapping[str, dict], saved: object, records: Sequence[Mapping]) -> None:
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
        for part in (part for then in records for part in retold(then, now)):
            found.problems.append(f"the run of the {replay.side} function on {replay.engine} has another entry for {part!r} than was recorded")
    found.doubt = doubt(problem, sample, shows, found.replays)
    found.open = [] if found.doubt else unwatched(found.replays)


__all__ = ["Rerun", "replay", "rerun"]
