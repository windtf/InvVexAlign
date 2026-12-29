"""When a difference counts.

Two lifted functions that end differently may only show a mistake in the lifter. So a
difference is a verdict only if engines that read the machine code by themselves have run
both functions, each came back to its caller and left behind exactly what the lifted code
did, and the two results differ in the place where the lifted ones do. An engine that is
missing, gives up or sees something else leaves the question open.

A fault that stops only one function is worth knowing, but there are no two results then.
So it is a finding of its own. It is confirmed in the same way, by the same signal at the
same instruction, and it never makes a verdict.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from .contract import HISTORICAL, Problem
from .machine import Fault
from .traces import Contrast, Ending, Mismatch, Sample, contrasted, extent, first_difference, public_memory, stretches

AGREES, DISAGREES, SKIPPED = "agrees", "disagrees", "skipped"
SIDES = ("left", "right")


@dataclass(frozen=True)
class Replay:
    """One function on one engine, next to what the lifted code did."""

    engine: str
    side: str
    result: str
    detail: str = ""
    #: Whether the engine reads the machine code by itself.
    independent: bool = False
    #: What the function left behind, if it came back, or the fault that stopped it.
    output: Ending | None = None
    #: How the program was laid out, and what the engine saw.
    record: Mapping[str, object] = field(default_factory=dict)


#: Runs a sample again on every engine, one function after the other.
Replayer = Callable[[Problem, Sample], list[Replay]]


def conflict(replays: Sequence[Replay]) -> Replay | None:
    """An engine that saw something else than the lifted code."""
    return next((r for r in replays if r.result == DISAGREES), None)


def doubt(problem: Problem, sample: Sample, found: Mismatch | Contrast, replays: Sequence[Replay]) -> str:
    """Why a difference between two results, or between a fault and another ending, is not confirmed. Nothing if it is."""
    if against := conflict(replays):
        return f"the lifted code and {against.engine} disagree about the {against.side} function: {against.detail}"
    endings: list[Ending] = []
    for side in SIDES:
        others = [r for r in replays if r.side == side and r.independent]
        good = next((r.output for r in others if r.result == AGREES and r.output is not None), None)
        if good is None:
            why = "; ".join(f"{r.engine} was skipped, {r.detail}" for r in others) or "there is no engine for it"
            return f"no independent engine has run the {side} function ({why})"
        endings.append(good)
    left, right = endings
    if isinstance(found, Contrast):
        return "" if contrasted(left, right) == found else "the independent runs of both functions do not end in the same two ways"
    if isinstance(left, Fault) or isinstance(right, Fault):
        return "a fault stops one of the independent runs, so there are no two results"
    if first_difference(problem, sample.inputs, public_memory(problem, sample), left, right) != found:
        return "the independent runs of both functions do not differ in the same place"
    return ""


def shown(problem: Problem, sample: Sample, output: Ending) -> dict:
    """What a caller sees after a function has returned: its observable memory and its results. Or the fault that stopped it."""
    if isinstance(output, Fault):
        return {"stopped by": output.signal.name, "at": output.at}
    contract = problem.contract
    everything = contract.profile == HISTORICAL
    before = public_memory(problem, sample)
    places = {r.name: extent(r, sample.inputs) for r in contract.regions if r.observable or everything}
    found: dict = {name: bytes(output.changed.get(address, before[address]) for address in place).hex() for name, place in places.items()}
    others = {a: b for a, b in output.changed.items() if not any(a in place for place in places.values())}
    if everything and others:
        found["other bytes"] = {hex(first): data.hex() for first, data in stretches(others)}
    return found | {name: hex(value) for name, value in output.values.items()}


def replay_to_json(problem: Problem, sample: Sample, replay: Replay) -> dict:
    found = {"engine": replay.engine, "side": replay.side, "result": replay.result, "detail": replay.detail, "independent": replay.independent}
    if replay.output is not None:
        found["output"] = shown(problem, sample, replay.output)
    return {**found, **replay.record}


__all__ = ["AGREES", "DISAGREES", "SIDES", "SKIPPED", "Replay", "Replayer", "conflict", "doubt", "replay_to_json", "shown"]
