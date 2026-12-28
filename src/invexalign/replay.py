"""Running a saved counterexample again."""

from __future__ import annotations

import json
import pathlib
from collections.abc import Sequence
from dataclasses import dataclass

from .bundle import BundleError, damaged, read
from .contract import Party
from .engines import ENGINES, Observed, Skip
from .terms import mask
from .traces import FOUND, Sample, prepare


@dataclass
class Line:
    """One function on one engine."""

    engine: str
    side: str
    outcome: str
    matches: bool | None


def replay(path: pathlib.Path, engines: Sequence[str]) -> tuple[dict, list[Line]]:
    """Run the input in ``counterexample.json`` on every engine that can take it."""
    folder = path.parent
    if problems := damaged(folder):
        raise BundleError(f"the evidence was altered: {problems[0]}")
    bundle = read(folder)
    saved = json.loads(path.read_text())
    registers = {}
    for side, party in zip(("left", "right"), bundle.problem.parties, strict=True):
        entry = {f"{party.label}.{name}": int(value, 16) for name, value in saved[side]["registers at entry"].items()}
        registers |= entry | {str(party.return_address.param): int(saved[side]["return address"], 16)}
    inputs = {name: int(value, 16) for name, value in saved["inputs"].items()}
    # The seed only feeds the contents of unused stack, which must not matter.
    sample = Sample(saved["test"], FOUND, inputs, bytes.fromhex(saved["contents"]), seed="replay", registers=registers)
    lines = []
    for side, party in zip(("left", "right"), bundle.problem.parties, strict=True):
        setup = prepare(bundle.problem, party, sample)
        for name in engines:
            try:
                seen = ENGINES[name](bundle.problem, party, setup, sample, folder / "functions" / f"{side}.bin")
            except Skip as reason:
                lines.append(Line(name, side, f"skipped: {reason}", None))
                continue
            shown = _shown(seen, party, bundle.problem.contract.returns)
            lines.append(Line(name, side, json.dumps(shown), shown == saved[side]["output"]))
    return saved, lines


def _shown(seen: Observed, party: Party, returns: int | None) -> dict:
    if not seen.returned:
        return {"did not return": seen.detail}
    found = {}
    if seen.buffer or returns is None:
        found["buffer"] = seen.buffer.hex()
    if returns is not None:
        found["return value"] = hex(seen.result & mask(returns))
    return found
