"""From a case to an outcome: open the binaries, lift, and verify.

This needs angr. Everything that only checks or replays saved evidence stays
clear of this module.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import replace

from .alignment.verify import verify
from .execution.engines import replay_on
from .lifting.lift import IMAGE_BASES, lift_symbol, open_binary
from .model.case import Case
from .proof.outcome import Outcome, Settings
from .smt.solver import Budget, Solver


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
    note: Callable[[str], None] = lambda _: None,
) -> Outcome:
    """Compare the two functions of a case."""
    started = time.perf_counter()
    case.check_files()
    sides = (case.left, case.right)
    projects = [open_binary(side.binary, side.abi, base) for side, base in zip(sides, IMAGE_BASES, strict=True)]
    problem = case.problem(*(lift_symbol(project, side.symbol, side.abi, case.contract) for project, side in zip(projects, sides, strict=True)))
    lifted = time.perf_counter() - started
    budget = case.solver.budget
    settings = Settings(
        solver=replace(solver),
        second=replace(second) if second else None,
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
    replayer = replay_on(engines, [side.binary for side in sides])
    outcome = verify(problem, settings, replayer, note)
    outcome.seconds = {"lifting": lifted, **outcome.seconds}
    return outcome
