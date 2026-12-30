"""Reduced A5 diagnostic for InvVexAlign PR 2 at f344b72e.

From the repository root run python3 -BS /path/to/check_sibling_replay.py.
Requires Python 3.12+ and the checked-in relabelled-x86 fixture.
Uses a temporary directory, no real executable, solver or independent engine.
Only the two fresh machine engine adapters are simulated. The CLI, manifest
reader, state comparison, lifted execution and confirmation logic are real.
This minimal replay bundle is not meant for proof rechecking or scoring.

Exit 1 means one or more decisions failed the test. Exit 0 means they all
met expectations. An exception or failed control makes the run inconclusive.
"""
import contextlib
import hashlib
import io
import json
import shutil
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "src"))
from invexalign import bundle, cli, confirm, engines, outcome, replay, traces

FIRST = "counterexample.json"
SECOND = "unconfirmed-1.json"
FIXTURE = Path("tests/accepted_once/relabelled-x86")


def require(ok, reason):
    if not ok:
        raise RuntimeError("Inconclusive. " + reason)


def check(folder):
    def put(name, data):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data) + "\n")

    for name in ("case.json", "functions/left.json", "functions/right.json", "alignment.json"):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURE / name, path)

    result = {"schema": 2, "contract profile": "strict", "verdict": "UNKNOWN"}
    put("invariants.json", {"nodes": {}, "ranks": []})
    put("obligations/index.json", {"obligations": [], "budget": {"timeout_ms": 1000, "memory_mb": 500}})
    put("result.json", result)
    initial = bundle.read(folder)
    problem = initial.problem

    def agree(job):
        # Model the known functions directly. The "ret" pops eight bytes.
        value = job.sample.inputs["A"] ^ job.sample.inputs["B"]
        fn = job.party.function
        require(fn.symbol in ("mix_xor", "mix_one_bit"), "Unexpected fixture.")
        if fn.symbol == "mix_one_bit":
            value ^= 0x20000
        side = initial.case.left if job.party is problem.parties[0] else initial.case.right
        record = {"program": side.sha256, "entry point": hex(fn.address),
                  "machine code": hashlib.sha256(fn.code).hexdigest()}
        registers = dict(job.setup.registers, rsp=job.setup.registers["rsp"] + 8)
        return engines.Observed(True, traces.Output({}, value), registers, record=record)

    for name in ("unicorn", "native"):
        engines.ENGINES[name] = engines.Engine(agree, True)
    paths = [folder / "functions" / f"{side}.bin" for side in confirm.SIDES]
    simulate = engines.replay_on(list(engines.ENGINES), paths)

    def example(test, a, kind):
        sample = traces.Sample(test, traces.FOUND, {"A": a, "B": 3}, seed="same")
        pair = traces.observe(problem, sample, engines.BLOCKS)
        mismatch = traces.compare(problem, pair)
        rows = simulate(problem, sample)
        require(mismatch and not confirm.doubt(problem, sample, mismatch, rows), "Baseline run failed.")
        if kind in ("skipped", "partial", "hidden"):
            for i, row in enumerate(rows):
                if row.independent and (kind == "skipped" or row.side == "right"):
                    rows[i] = confirm.Replay(row.engine, row.side, confirm.SKIPPED, "unavailable", True)
        if kind in ("explicit", "hidden"):
            i = next(i for i, r in enumerate(rows) if r.engine == "native" and r.side == "left")
            before = rows[i].output
            rows[i] = replace(rows[i], output=replace(before, value=before.value ^ 1))
            if kind == "explicit":
                rows[i] = replace(rows[i], result=confirm.DISAGREES, detail="different return value")
        doubt = confirm.doubt(problem, sample, mismatch, rows)
        require(bool(doubt) == (kind != "valid"), "Unexpected saved confirmation state.")
        return outcome.Counterexample(pair, mismatch, rows, doubt)

    def run(label, primary, secondary, which, a, expected, native, control=True):
        x = example("original", 4, primary)
        y = example("another-name", a, secondary)
        result["verdict"] = "UNKNOWN" if x.doubt else "DIFFERENT"
        result["unconfirmed"] = []
        for name, ex in ((FIRST, x), (SECOND, y)):
            if ex.doubt:
                result["unconfirmed"].append(bundle._unconfirmed(name, ex))
            put(name, bundle._counterexample(name, ex, problem, initial.case))
        put("result.json", result)
        put("manifest.json", bundle.manifest(folder, initial.case))
        require(not bundle.damaged(folder), "Manifest failed.")
        current = bundle.read(folder)
        states = [replay._sample(current, bundle.load_json(folder / name)) for name in (FIRST, SECOND)]
        require(traces.same_start(current.problem, *states) == (a == 4), "Unexpected input identity.")
        output = io.StringIO()
        args = ["replay", str(folder / which)] + (["--native"] if native else [])
        with contextlib.redirect_stdout(output):
            status = cli.main(args)
        said = output.getvalue()
        require(status in (0, 1, 2), "Unexpected CLI error.")
        prefix = {0: "reproduced:", 1: "REJECTED:", 2: "not confirmed:"}[expected]
        ok = status == expected and any(line.startswith(prefix) for line in said.splitlines())
        if not control:
            sibling = FIRST if which == SECOND else SECOND
            ok = ok and all(word in said.lower() for word in (sibling, "native", "left"))
        print("PASS" if ok else "FAIL", label, f"expected {expected}, got {status}")
        if not ok:
            print(said.strip().replace(str(folder), "BUNDLE"))
        if control:
            require(ok, f"Failed control {label}.")
        return int(not ok)

    failed = 0
    for native in (False, True):
        print("\nMode", "--native" if native else "default")
        run("original explicit conflict", "explicit", "skipped", FIRST, 4, 2, native)
        run("explicit conflict blocks saved claim", "valid", "explicit", FIRST, 4, 1, native)
        run("different input may confirm", "explicit", "skipped", SECOND, 5, 0, native)
        run("consistent partial sibling", "valid", "partial", FIRST, 4, 0, native)
        run("edited sibling rejected directly", "valid", "hidden", SECOND, 4, 1, native)
        failed += run("A5a fresh confirmation", "explicit", "skipped", SECOND, 4, 2, native, False)
        failed += run("A5b unlabelled conflict", "valid", "hidden", FIRST, 4, 1, native, False)
    print("\nFailed decisions", failed, "of 4. All 10 controls passed.")
    return int(bool(failed))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        sys.exit(check(Path(temp)))
