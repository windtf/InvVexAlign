"""When a difference counts.

Two lifted functions that end differently may only show a mistake in the lifter. So a
difference is a verdict only if engines that read the machine code by themselves have run
both functions, each came back to its caller and left behind exactly what the lifted code
did, and the two results differ in the place where the lifted ones do. An engine that is
missing or gives up leaves the question open.

An engine that sees something else than the lifted code, or that contradicts itself, is
more than that. It is a conflict, and it blocks this input for good. No other engine can
make up for it, and neither can another try that goes better or the same input under
another name. A different input can still show the difference, but then the conflict stays
on record next to it, and somebody has to explain it. An input that no engine could run
stays on record, too. It is no evidence, but nothing about it needs an explanation.

A fault that stops only one function is worth knowing, but there are no two results then.
So it is a finding of its own. It is confirmed in the same way, by the same signal at the
same instruction, and it never makes a verdict.

A saved difference comes with a row for each of these runs, and so does a saved finding.
Whoever reads it holds every row against the output that the file gives for that side,
before anything runs again. The rows have to agree among themselves, whichever engines are
at hand today.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from signal import Signals

from .contract import HISTORICAL, Problem
from .machine import PUBLIC, Fault
from .traces import Contrast, Ending, Mismatch, Sample, contrasted, extent, first_difference, public_memory, stretches

AGREES, DISAGREES, SKIPPED = "agrees", "disagrees", "skipped"
SIDES = ("left", "right")
#: Every engine, and whether it reads the machine code by itself. This is a fact about the engine, and no file can change it.
INDEPENDENT = {"lifted": False, "unicorn": True, "native": True}
#: All that there is to say about an engine that did not run.
_NOTHING_RAN = {"engine", "side", "result", "detail", "independent"}
#: The number that x86-64 has for the exception behind each signal that the lifted code speaks about: a division without a result,
#: and a protection fault, such as one by a misaligned operand.
EXCEPTIONS: dict[int, int] = {Signals.SIGFPE: 0, Signals.SIGSEGV: 13}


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


def unseen(replays: Sequence[Replay]) -> bool:
    """Whether nothing is known but that no engine could run one of the two functions. A conflict is more than that."""
    ran = {r.side for r in replays if r.independent and r.result == AGREES}
    return not conflict(replays) and ran != set(SIDES)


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


def replays_in(saved: Mapping) -> list[Replay]:
    """The rows of a saved counterexample. Whether an engine is independent is not up to the file."""
    return [Replay(r["engine"], r["side"], r["result"], r["detail"], INDEPENDENT.get(r["engine"], False), record=r) for r in saved["replayed on"]]


def recorded(saved: Mapping) -> str:
    """What the replays in a saved counterexample leave in doubt, or nothing if they bear the difference out.

    This goes by what each engine did, and not by the words "confirmed" and "agrees" that somebody wrote next to it.
    """
    if wrong := next(disorder(saved), ""):
        return wrong
    replays = replays_in(saved)
    if against := conflict(replays):
        return against
    for side in SIDES:
        if not any(r.side == side and r.independent and r.result == AGREES for r in replays):
            return f"no independent engine has left the {side} function's output on record"
    return ""


def disorder(saved: Mapping) -> Iterator[str]:
    """What is wrong with the rows of a saved counterexample, one line for each row that has something wrong.

    An engine that agrees has nothing to complain about, and has left behind all that its side has on record: every byte of
    each buffer, every other byte that counts, and the return value. Or the same signal has stopped it at the same instruction,
    and its own words say so, too. One row that says something else is enough, whatever the other rows say, and whether or not
    its engine runs again today.
    """
    for row in saved["replayed on"]:
        engine, side, result = row["engine"], row["side"], row["result"]
        if engine not in INDEPENDENT or side not in SIDES or result not in (AGREES, DISAGREES, SKIPPED):
            yield f"no run leaves a row with the engine {engine!r}, the side {side!r} and the result {result!r}"
            continue
        where = f"the record of {engine} about the {side} function"
        if row["independent"] is not INDEPENDENT[engine]:
            yield f"{where} has {row['independent']!r} for 'independent', and this engine is {'' if INDEPENDENT[engine] else 'not '}independent"
        elif result == SKIPPED:
            if more := sorted(row.keys() - _NOTHING_RAN):
                yield f"{where} says that it was skipped, and still has {more[0]!r}"
        elif result == AGREES and "conflict" not in row and (wrong := unlike(row.get("output"), saved[side]["output"]) or _objection(row)):
            yield f"{where} says that it agrees, but {wrong}"


def _objection(row: Mapping) -> str:
    """What an engine that agrees still has to say. If the function came back, that is nothing, and if a signal stopped it, it is which one and where."""
    output, said = row["output"], row["detail"]
    if "stopped by" not in output:
        return said
    fault = Fault(Signals[output["stopped by"]], output["at"])
    if row["engine"] == "lifted":  # It goes on with the reason.
        fits = said.startswith(f"the processor faults at {fault.at}: ")
    elif row["engine"] == "unicorn":
        fits = said == f"it was stopped by {fault}"
    else:
        place = int(row["entry point"], 16) + int(fault.at, 16)
        fits = said == f"it was ended by signal {fault.signal.value} at {place:#x}, exception {EXCEPTIONS[fault.signal]}"
    return "" if fits else f"it says {said!r}, and its output is {fault}"


def unlike(output: object, wanted: Mapping, whose: str = "the output of the function") -> str:
    """The first place where an output, as :func:`shown` writes it, is not the one that it should be."""
    if not isinstance(output, Mapping):
        return "it has no output"
    for name in dict.fromkeys((*wanted, *output)):
        if name not in output:
            return f"its output has nothing for {name!r}"
        if name not in wanted:
            return f"its output has {name!r}, which the function did not leave behind"
        if output[name] != wanted[name]:
            what, here, there = _apart(name, output[name], wanted[name])
            return f"{what} is {here} in its output, and {there} in {whose}"
    return ""


def _apart(name: str, here: object, there: object) -> tuple[str, object, object]:
    """Where two entries of an output are not the same: the first byte that differs, or the whole entry if it does not stand for bytes."""
    try:
        ours, theirs = _bytes(here), _bytes(there)
    except (ValueError, TypeError):
        return name, here, there
    if name == "return value" or ours == theirs:
        return name, here, there
    place = min(a for a in ours.keys() | theirs.keys() if ours.get(a) != theirs.get(a))
    what = f"the byte at {place:#x}" if isinstance(there, Mapping) else f"byte {place} of {name}"
    return what, *(f"{found[place]:#04x}" if place in found else "missing" for found in (ours, theirs))  # type: ignore[return-value]


def _bytes(entry: object) -> dict[int, int]:
    """The bytes that an entry stands for: those of a buffer in order, or those at some addresses."""
    listed = entry if isinstance(entry, Mapping) else {"0": entry}
    return {int(first, 16) + i: b for first, data in listed.items() for i, b in enumerate(bytes.fromhex(data))}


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
    """What counts after a function has returned: observable memory, its results, and what conditions at the end are about. Or the fault that stopped it."""
    if isinstance(output, Fault):
        return {"stopped by": output.signal.name, "at": output.at}
    contract = problem.contract
    everything = contract.profile == HISTORICAL or any(PUBLIC in contract.asked(party.label) for party in problem.parties)
    before = public_memory(problem, sample)
    places = {r.name: extent(r, sample.inputs) for r in contract.regions if r.observable or everything}
    found: dict = {name: bytes(output.changed.get(address, before[address]) for address in place).hex() for name, place in places.items()}
    others = {a: b for a, b in output.changed.items() if not any(a in place for place in places.values())}
    if everything and others:
        found["other bytes"] = {hex(first): data.hex() for first, data in stretches(others)}
    found |= {name: hex(value) for name, value in output.values.items()}
    found |= {f"{name} at the end": hex(bits) for name, bits in output.asked.items()}  # a condition is about these, and about nothing else
    if output.stack is not None:
        found["changed on the stack"] = {hex(first): data.hex() for first, data in stretches(output.pushed)}
    return found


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
    "AGREES", "DISAGREES", "EXCEPTIONS", "INDEPENDENT", "SIDES", "SKIPPED", "Replay", "Replayer", "conflict", "disorder", "doubt", "recorded",
    "replay_to_json", "replays_in", "retold", "shown", "unlike", "unseen", "unwatched",
]  # fmt: skip
