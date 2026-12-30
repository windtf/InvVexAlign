"""When a difference counts.

Two lifted functions that end differently may only show a mistake in the lifter. So a
difference is a verdict only if engines that read the machine code by themselves have run
both functions, each came back to its caller and left behind exactly what the lifted code
did, and the two results differ in the place where the lifted ones do. An engine that is
missing or gives up leaves the question open.

An engine that sees something else than the lifted code, or that contradicts itself, is
more than that. It is a conflict, and it blocks this input for good. No other engine can
make up for it, and neither can another try that goes better. A different input can still
show the difference, but then the conflict stays on record next to it.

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

    @property
    def watched(self) -> bool:
        """Whether the engine saw every load and store."""
        return self.record.get("accesses") is not None

    @property
    def conflict(self) -> str:
        """What this engine saw that does not go together with the lifted code or with itself."""
        if "conflict" in self.record:
            return f"{self.engine} contradicts itself about the {self.side} function: {self.detail}"
        return f"the lifted code and {self.engine} disagree about the {self.side} function: {self.detail}" if self.result == DISAGREES else ""


#: Runs a sample again on every engine, one function after the other.
Replayer = Callable[[Problem, Sample], list[Replay]]


def conflict(replays: Sequence[Replay]) -> str:
    """The first engine that saw something else than the lifted code, or that contradicts itself."""
    return next((r.conflict for r in replays if r.conflict), "")


def doubt(problem: Problem, sample: Sample, found: Mismatch | Contrast, replays: Sequence[Replay]) -> str:
    """Why a difference between two results, or between a fault and another ending, is not confirmed. Nothing if it is."""
    if against := conflict(replays):
        return against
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


def recorded(saved: Mapping) -> str:
    """What the replays in a saved counterexample leave in doubt, or nothing if they bear the difference out.

    This goes by what each engine did, and not by the words "confirmed" and "agrees" that somebody wrote next to it.
    """
    replays = [Replay(r["engine"], r["side"], r["result"], r["detail"], r["independent"], record=r) for r in saved["replayed on"]]
    if against := conflict(replays):
        return against
    for side in SIDES:
        good = (r for r in replays if r.side == side and r.independent and r.result == AGREES)
        if not any(r.record.get("output") == saved[side]["output"] for r in good):
            return f"no independent engine has left the {side} function's output on record"
    return ""


def unwatched(replays: Sequence[Replay]) -> list[str]:
    """What is still open about a confirmed difference: the functions whose loads and stores no independent engine has recorded.

    Their results do differ. But nobody would notice a load from the wrong place whose value is not used, or a
    store there that is undone later.
    """
    found = []
    for side in SIDES:
        good = [r for r in replays if r.side == side and r.independent and r.result == AGREES]
        if not any(r.watched for r in good):
            why = "".join(f", because {r.record['no accesses because']}" for r in good if "no accesses because" in r.record)
            found.append(f"no independent engine has recorded what the {side} function loads and stores{why}")
    return found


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


#: What can be different on another machine, or with another version of an engine. An engine that contradicts itself may do that in many ways.
_OF_THE_MACHINE = ("version", "detail", "no accesses because", "conflict")
#: An emulator may split a load or store into others, and the next version may do it in another way.
_OF_THE_VERSION = ("loads", "stores", "accesses", "accesses left out", "sha256 of all accesses")


def retold(saved: Mapping, now: Mapping) -> list[str]:
    """What a saved replay says in another way than one that has just run. It is the same function on the same input, so nothing should be."""
    if (saved["engine"], saved["side"], saved["result"]) != (now["engine"], now["side"], now["result"]):
        return []
    skipped = set(_OF_THE_MACHINE)
    if now["engine"] != "native" and saved.get("version") != now.get("version"):
        skipped.update(_OF_THE_VERSION)
    # A list that was missing then, or is missing now, is no contradiction.
    return [part for part in saved if part not in skipped and None not in (saved[part], now.get(part)) and saved[part] != now[part]]


def replay_to_json(problem: Problem, sample: Sample, replay: Replay) -> dict:
    found = {"engine": replay.engine, "side": replay.side, "result": replay.result, "detail": replay.detail, "independent": replay.independent}
    if replay.output is not None:
        found["output"] = shown(problem, sample, replay.output)
    return {**found, **replay.record}


__all__ = [
    "AGREES", "DISAGREES", "SIDES", "SKIPPED", "Replay", "Replayer", "conflict", "doubt", "recorded", "replay_to_json", "retold", "shown",
    "unwatched",
]  # fmt: skip
