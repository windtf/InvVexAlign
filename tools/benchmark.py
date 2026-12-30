#!/usr/bin/env python3
"""Run every case, one after the other, and write docs/benchmark.md.

    make report

Each case runs as a user would run it, in a process of its own, so that its time
and its memory are its own. The numbers come from the evidence it leaves in runs/.
"""

from __future__ import annotations

import datetime
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import time
import tomllib
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fixtures"))

from samples import SAMPLES  # noqa: E402

from invexalign.cli import ERROR_STATUS  # noqa: E402
from invexalign.forms import FORMS  # noqa: E402
from invexalign.solver import Budget, Solver, find_bitwuzla  # noqa: E402

RUNS = ROOT / "runs"
REPORT = ROOT / "docs" / "benchmark.md"
MATRIX = tomllib.loads((ROOT / "tests" / "matrix.toml").read_text())

#: The memory checks of the brief's Appendix A, with the answers it expects.
APPENDIX = {"smt/memory-step.smt2": "unsat", "smt/memory-step-mutant.smt2": "sat"}

ISA = {"x86_64": "x86-64", "aarch64": "AArch64"}
SAME, CROSS = PAIRINGS = ("x86-64 and x86-64", "x86-64 and AArch64")
ANCHORS = {"bitflip-x86": SAME, "bitflip-cross": CROSS}
VERDICTS = ("EQUIVALENT", "DIFFERENT", "UNKNOWN", "refused")
KINDS = {
    "entry": "the contract can be met, and allows what it says it allows",
    "exits": "every way out of a block is known",
    "safety": "an access stays inside its region",
    "coverage": "a pair of paths without an edge is impossible",
    "preservation": "a fact still holds after an edge",
    "frame": "no byte outside the buffer changes",
    "output": "the caller sees the same, and gets its registers back",
    "rank": "a count falls, so the loop ends",
}


@dataclass
class Run:
    """One case, what it gave, and what that took."""

    name: str
    status: int
    seconds: float
    message: str
    result: dict = field(default_factory=dict)
    index: dict = field(default_factory=dict)
    functions: list[dict] = field(default_factory=list)
    #: For each side, the blocks that some test run went through.
    visited: list[set[str]] = field(default_factory=lambda: [set(), set()])

    @property
    def verdict(self) -> str:
        return "refused" if self.status == ERROR_STATUS else self.result["verdict"]

    @property
    def expected(self) -> bool:
        return self.verdict == MATRIX[self.name]["verdict"] and self.result.get("kind") == MATRIX[self.name].get("kind", self.result.get("kind"))

    @property
    def pairing(self) -> str:
        case = tomllib.loads((ROOT / "cases" / f"{self.name}.toml").read_text())
        return f"{ISA[case['left']['isa']]} and {ISA[case['right']['isa']]}"

    @property
    def bounded(self) -> bool:
        return self.result.get("memory mode") == "bounded"

    @property
    def queries(self) -> list[dict]:
        return self.index.get("obligations", [])


def run_case(name: str) -> Run:
    """Verify one case and read back its evidence."""
    folder = RUNS / name
    command = [sys.executable, "-m", "invexalign.cli", "verify", f"cases/{name}.toml", "--out", str(folder), "--quiet"]
    shutil.rmtree(folder, ignore_errors=True)
    started = time.perf_counter()
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    run = Run(name, done.returncode, time.perf_counter() - started, (done.stdout or done.stderr).strip())
    if done.returncode == ERROR_STATUS:
        # A refusal leaves no evidence of its own. Say so, or it would look like a run that never happened.
        folder.mkdir(parents=True)
        (folder / "refused.json").write_text(json.dumps({"exit status": done.returncode, "reason": run.message}, indent=2) + "\n")
    elif done.returncode not in (0, 1, 2):
        sys.exit(f"benchmark: {name} ended with status {done.returncode}: {run.message}")
    else:
        run.result = json.loads((folder / "result.json").read_text())
        run.index = json.loads((folder / "obligations" / "index.json").read_text())
        run.functions = [json.loads((folder / "functions" / f"{side}.json").read_text()) for side in ("left", "right")]
        for path in (folder / "traces").glob("*.jsonl"):
            for line in path.read_text().splitlines():
                trace = json.loads(line)
                for seen, side in zip(run.visited, ("left", "right"), strict=True):
                    seen |= {row["at"] for row in trace[side]["rows"]}
    print(f"{run.seconds:6.1f} s  {name:28} {run.verdict:10} {'' if run.expected else 'NOT AS EXPECTED'}".rstrip(), flush=True)
    return run


def compare_instructions(isa: str) -> bool:
    """Run every sample of one ISA against the emulator. This is a part of the tests."""
    command = [sys.executable, "-m", "pytest", "tests/test_instructions.py", "-k", isa]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    print(done.stdout.strip().splitlines()[-1], f"({ISA[isa]} instructions)", flush=True)
    return done.returncode == 0


# ------------------------------------------------------------------- writing


def table(head: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """A Markdown table with numbers on the right."""
    rows = [[str(cell) for cell in row] for row in rows]
    right = [bool(rows) and all(re.fullmatch(r"[\d.,/ ]*|–", row[i]) for row in rows) for i in range(len(head))]
    lines = [head, ["---:" if r else "---" for r in right], *rows]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)


def by_pairing(runs: Sequence[Run], rows: dict[str, Callable[[list[Run]], object]]) -> str:
    groups = [[r for r in runs if r.pairing == pairing] for pairing in PAIRINGS]
    return table(["", *PAIRINGS], [[label, *(count(group) for group in groups)] for label, count in rows.items()])


def verdicts(runs: Sequence[Run]) -> str:
    def having(verdict: str) -> Callable[[list[Run]], object]:
        return lambda group: sum(r.verdict == verdict for r in group)

    return by_pairing(
        runs,
        {
            "Pass: `EQUIVALENT`, with a complete proof": having("EQUIVALENT"),
            "Fail: `DIFFERENT`, with an input that shows it": having("DIFFERENT"),
            "`UNKNOWN`, with a reason": having("UNKNOWN"),
            "Refused before any work, as the case file is wrong": having("refused"),
            "**All cases**": len,
            "Cases with the verdict that they should have": lambda group: sum(r.expected for r in group),
        },
    )


def cases(runs: Sequence[Run]) -> str:
    rows = []
    for run in runs:
        if run.verdict == "refused":
            rows.append([f"`{run.name}`", MATRIX[run.name]["serves"], run.verdict, f"{run.seconds:.1f}", *["–"] * 7])
            continue
        counters, memory = run.result["counters"], run.result["peak memory MB"]
        kind = run.result["kind"]
        rows.append(
            [
                f"`{run.name}`",
                MATRIX[run.name]["serves"],
                run.verdict if run.verdict != "UNKNOWN" else f"UNKNOWN: {kind}",
                f"{run.seconds:.1f}",
                f"{counters['solver seconds']:.1f}",
                counters["solver calls"],
                memory["verifier"],
                memory["largest solver process"] or "–",
                counters["predicates tried"],
                f"{counters['nodes']} / {counters['edges']}" if counters["nodes"] else "–",
                f"{counters['obligations that hold']} / {len(run.queries)}",
            ]
        )
    head = ["Case", "Test", "Verdict", "Time, s", "SMT time, s", "Queries", "Verifier, MB", "Solver, MB", "Predicates", "Nodes / edges", "Proved"]
    return table(head, rows)


def obligations(runs: Sequence[Run]) -> str:
    chosen = [r for r in runs if r.name in ANCHORS]
    others = [[r for r in runs if r.pairing == pairing and not r.bounded] for pairing in PAIRINGS]

    def cell(group: Iterable[Run], kind: str) -> list[object]:
        found = [q for r in group for q in r.queries if q["kind"] == kind]
        return [len(found), f"{sum(q['seconds'] for q in found):.1f}"]

    groups = [*(f"`{r.name}`" for r in chosen), *(f"All of {p}" for p in PAIRINGS)]
    head = ["Type", "What it shows", *(text for group in groups for text in (group, "s"))]
    return table(head, [[kind, about, *(c for group in (*([r] for r in chosen), *others) for c in cell(group, kind))] for kind, about in KINDS.items()])


def phases(runs: Sequence[Run]) -> str:
    chosen = [r for r in runs if r.name in ANCHORS]
    names = list(dict.fromkeys(phase for r in chosen for phase in r.result["seconds"]))
    return table(["Seconds", *(f"`{r.name}`" for r in chosen)], [[n, *(f"{r.result['seconds'].get(n, 0):.2f}" for r in chosen)] for n in names])


def levels(runs: Sequence[Run]) -> str:
    """Four things that are easy to mix up, counted one by one."""

    def functions(group: Iterable[Run]) -> dict[tuple, tuple[dict, dict, set[str]]]:
        """Each function once, with every block that any case's tests went through."""
        found: dict[tuple, tuple[dict, dict, set[str]]] = {}
        for r in group:
            for side, code, seen in zip(("left", "right"), r.functions, r.visited, strict=False):
                about = r.result["functions"][side]
                key = (about["sha256"], about["symbol"])
                found.setdefault(key, (about, code, set()))[2].update(seen)
        return found

    def whole(group: list[Run]) -> str:
        every = functions(group).values()
        return f"{sum(not about['unsupported'] for about, _, _ in every)} of {len(every)}"

    def blocks(group: list[Run]) -> str:
        every = [b for _, code, _ in functions(group).values() for name, b in code["blocks"].items() if name != "entry"]
        return f"{sum(not _refused(b) for b in every)} of {len(every)}"

    def accesses(group: list[Run]) -> int:
        return sum(len(b["events"]) for _, code, _ in functions(group).values() for b in code["blocks"].values())

    def proved(group: list[Run]) -> str:
        queries = [q for r in group if r.verdict == "EQUIVALENT" for q in r.queries]
        return f"{sum(q['actual'] == q['expected'] for q in queries)} of {len(queries)}"

    def tests(group: list[Run]) -> int:
        return sum(sum(r.result["counters"]["tests"].values()) for r in group if r.result)

    def visited(group: list[Run]) -> str:
        every = [(name, seen) for _, code, seen in functions(r for r in group if not r.bounded).values() for name in code["blocks"] if name != "entry"]
        return f"{sum(name in seen for name, seen in every)} of {len(every)}"

    return by_pairing(
        runs,
        {
            "**Lifted**: functions in which every instruction is supported": whole,
            "**Executed exactly**: basic blocks turned into formulas": blocks,
            "… loads and stores in them, each with its address kept as a formula": accesses,
            "**Proved**: obligations that hold in the `EQUIVALENT` cases": proved,
            "**Tested**: inputs on which both functions ran": tests,
            "… basic blocks that some test run went through, without the bounded mode, which has no test runs": visited,
        },
    )


def _refused(block: dict) -> bool:
    return any(e["target"].startswith("!") and e["guard"] == "true" for e in block["exits"])


def unsupported(runs: Sequence[Run]) -> str:
    rows = []
    for run in runs:
        for side in ("left", "right"):
            about = run.result["functions"][side] if run.result else {"unsupported": []}
            for what in about["unsupported"]:
                fate = "proved to be out of reach" if run.verdict == "EQUIVALENT" else run.result["reason"]
                rows.append([f"`{run.name}`", f"`{about['symbol']}`, {ISA[about['isa']]}", f"`{what}`", fate])
    return table(["Case", "Function", "Not supported", "What became of it"], rows)


def samples(agree: dict[str, bool]) -> str:
    def count(isa: str, refused: bool) -> int:
        return sum(bool(s.refused) == refused for s in SAMPLES[isa])

    rows = [
        ["Instruction names that the lifter accepts", *(len(FORMS[i]) for i in ISA)],
        ["Their forms, by the kinds of the operands", *(sum(map(len, FORMS[i].values())) for i in ISA)],
        ["Sample functions made of them", *(count(i, False) for i in ISA)],
        ["… that gave the same registers and memory in Unicorn", *(count(i, False) if agree[i] else "NOT ALL" for i in ISA)],
        ["Sample functions with something it must refuse", *(count(i, True) for i in ISA)],
        ["… that it refused, for the expected reason", *(count(i, True) if agree[i] else "NOT ALL" for i in ISA)],
    ]
    return table(["", *ISA.values()], rows)


def refusals() -> str:
    rows = []
    for isa, text in ISA.items():
        reasons = Counter(s.refused for s in SAMPLES[isa] if s.refused)
        rows.append([text, ", ".join(f"`{reason}`" for reason in sorted(reasons))])
    return table(["ISA", "Refused, by name"], rows)


def appendix(solver: Solver, answers: dict[str, str]) -> str:
    return table(["File", "Expected", f"Bitwuzla {solver.version} says"], [[f"[`{name}`](../{name})", APPENDIX[name], answers[name]] for name in APPENDIX])


def machine() -> str:
    try:
        cpu = re.search(r"^model name\s*:\s*(.+)$", pathlib.Path("/proc/cpuinfo").read_text(), re.MULTILINE)
    except OSError:
        cpu = None
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    return f"{cpu[1] if cpu else platform.processor() or platform.machine()}, {os.cpu_count()} cores, {memory:.0f} GiB of memory, {platform.system()}"


def report(runs: Sequence[Run], agree: dict[str, bool], memory_checks: str) -> str:
    versions = runs[0].result["versions"]
    tools = ", ".join(f"{name} {versions[name]}" for name in ("python", "bitwuzla", "angr", "pyvex", "capstone"))
    ordered = sorted(runs, key=lambda r: list(MATRIX).index(r.name))
    bounded = [r for r in runs if r.bounded]
    template = (ROOT / "tools" / "benchmark.template.md").read_text()
    filled = {
        "date": datetime.date.today().isoformat(),
        "machine": machine(),
        "tools": tools,
        "total": f"{sum(r.seconds for r in runs):.0f}",
        "verdicts": verdicts(runs),
        "same": cases([r for r in ordered if r.pairing == SAME]),
        "cross": cases([r for r in ordered if r.pairing == CROSS]),
        "obligations": obligations(ordered),
        "phases": phases(ordered),
        "levels": levels(runs),
        "bounded": " and ".join(f"`{r.name}`" for r in bounded),
        "unsupported": unsupported(ordered),
        "samples": samples(agree),
        "refusals": refusals(),
        "appendix": memory_checks,
    }
    text = re.sub(r"\{\{(\w+)\}\}", lambda m: filled.pop(m[1]), template)
    assert not filled, f"the template does not use {', '.join(filled)}"
    return text


def main() -> int:
    solver = find_bitwuzla()
    answers = {name: solver.run_file(ROOT / name, Budget()).status for name in APPENDIX}
    runs = [run_case(name) for name in MATRIX]
    with ThreadPoolExecutor() as pool:
        agree = dict(zip(ISA, pool.map(compare_instructions, ISA), strict=True))
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(report(runs, agree, appendix(solver, answers)))
    print(f"wrote {REPORT.relative_to(ROOT)}")
    return 0 if answers == APPENDIX and all(r.expected for r in runs) and all(agree.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
