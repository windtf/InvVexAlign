"""From a case to an outcome: open the binaries, lift, and verify or diagnose.

This needs angr. Everything that only checks or replays saved evidence stays
clear of this module.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence

from .bounded import diagnose
from .case import Case
from .engines import replay_on
from .lift import IMAGE_BASES, lift_symbol, open_binary
from .solver import Budget, Solver
from .verify import Outcome, Settings, verify


def run(
    case: Case,
    solver: Solver,
    *,
    second: Solver | None = None,
    jobs: int = 4,
    timeout_ms: int | None = None,
    engines: Sequence[str] = ("lifted", "unicorn"),
    note: Callable[[str], None] = lambda _: None,
) -> Outcome:
    """Compare the two functions of a case."""
    started = time.perf_counter()
    sides = (case.left, case.right)
    for side in sides:
        side.check_binary()
    projects = [open_binary(side.binary, side.abi, base) for side, base in zip(sides, IMAGE_BASES, strict=True)]
    memory = case.contract.fixed
    problem = case.problem(*(lift_symbol(project, side.symbol, side.abi, memory) for project, side in zip(projects, sides, strict=True)))
    lifted = time.perf_counter() - started
    budget = case.solver.budget
    settings = Settings(
        solver=solver,
        second=second,
        budget=budget if timeout_ms is None else Budget(timeout_ms, budget.memory_mb),
        quick=case.solver.quick,
        jobs=jobs,
        plan=case.tests,
        limits=case.search.limits,
        learn_from_failures=case.search.learn_from_failures,
        rounds=case.search.rounds,
    )
    replayer = replay_on(engines, [side.binary for side in sides])
    bounded = case.memory.mode == "bounded"
    outcome = diagnose(case, problem, projects, settings, replayer) if bounded else verify(problem, settings, replayer, note)
    outcome.seconds = {"lifting": lifted, **outcome.seconds}
    return outcome
