"""From a case to an outcome: open the binaries, lift, and verify or diagnose.

This needs angr. Everything that only checks or replays saved evidence stays
clear of this module.
"""

from __future__ import annotations

import pathlib
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, replace

from . import __version__
from .bounded import diagnose
from .case import Case
from .engines import replay_on
from .journal import Journal, JournalError, digest, source_digest
from .lift import IMAGE_BASES, lift_symbol, open_binary, versions
from .outcome import Outcome, Settings
from .solver import Budget, Solver
from .verify import verify


def run(
    case: Case,
    solver: Solver,
    *,
    second: Solver | None = None,
    jobs: int = 4,
    timeout_ms: int | None = None,
    steps: int | None = None,
    seconds: float | None = None,
    engines: Sequence[str] = ("lifted", "unicorn"),
    journal: pathlib.Path | None = None,
    note: Callable[[str], None] = lambda _: None,
) -> Outcome:
    """Compare the two functions of a case. With a ``journal``, go on from what is in there, and write down every further answer."""
    started = time.perf_counter()
    case.check_files()
    sides = (case.left, case.right)
    projects = [open_binary(side.binary, side.abi, base) for side, base in zip(sides, IMAGE_BASES, strict=True)]
    problem = case.problem(*(lift_symbol(project, side.symbol, side.abi, case.contract) for project, side in zip(projects, sides, strict=True)))
    lifted = time.perf_counter() - started
    budget = case.solver.budget
    memory = Journal()
    settings = Settings(
        solver=replace(solver, journal=memory),
        second=replace(second, journal=memory) if second else None,
        budget=budget if timeout_ms is None else Budget(timeout_ms, budget.memory_mb),
        quick=case.solver.quick,
        jobs=jobs,
        plan=case.tests,
        limits=case.search.limits,
        steps=case.search.steps if steps is None else steps,
        seconds=case.search.seconds if seconds is None else seconds,
        given=case.search.given,
        learn_from_failures=case.search.learn_from_failures,
    )
    if journal is not None:
        memory.keep(journal, _about(case, settings))
        if memory.earlier:
            note(f"going on from {len(memory.earlier)} earlier {'run' if len(memory.earlier) == 1 else 'runs'}, with {memory.at_hand} answers")
    replayer = replay_on(engines, [side.binary for side in sides])
    bounded = case.memory.mode == "bounded"
    try:
        outcome = diagnose(case, problem, projects, settings, replayer) if bounded else verify(problem, settings, replayer, note)
    except JournalError:
        memory.close()
        raise
    outcome.seconds = {"lifting": lifted, **outcome.seconds}
    memory.close(outcome.verdict)
    return outcome


def _about(case: Case, settings: Settings) -> dict:
    """Everything that decides what a run asks and what the answers are."""

    def program(solver: Solver) -> dict:
        return {"name": solver.name, "version": solver.version, "sha256": digest(solver.path), "options": [*solver.options, *solver.limits]}

    limits = {name: getattr(settings, name) for name in ("steps", "seconds", "learn_from_failures")}
    limits |= {name: asdict(getattr(settings, name)) for name in ("limits", "quick", "budget")}
    return {
        "case": case.source,
        "programs": [case.left.sha256, case.right.sha256],
        "tool": {"version": __version__, "source": source_digest()},
        "libraries": versions(),
        "solver": program(settings.solver),
        "second solver": program(settings.second) if settings.second else None,
        "limits": limits,
    }
