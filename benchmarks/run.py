"""Run benchmark cases and compare the results with expected.toml."""

import argparse
import contextlib
import json
import os
import signal
import subprocess
import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLI = (sys.executable, "-m", "invexalign.cli")
PROCESS_TIMEOUT = 900
VERIFY_STATUS = {"EQUIVALENT": 0, "DIFFERENT": 1, "UNKNOWN": 2}


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("use a positive integer")
    return number


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("cases", nargs="*", help="case names such as pldi19/strlen")
    parser.add_argument("--smoke", action="store_true", help="run four representative cases")
    parser.add_argument("--recheck", action="store_true", help="check the saved evidence against each case")
    parser.add_argument("--no-native", action="store_true", help="disable replay on the host processor")
    parser.add_argument("--jobs", type=positive, default=1, help="cases to run in parallel")
    parser.add_argument("--timeout", type=positive, default=60, help="seconds per initial solver query")
    parser.add_argument("--steps", type=positive, default=2, help="search steps per case")
    parser.add_argument("--solver-jobs", type=positive, default=3, help="solver processes per case")
    parser.add_argument("--out", type=Path, default=Path("runs/benchmarks"), help="output directory")
    options = parser.parse_args(argv)
    if options.smoke and options.cases:
        parser.error("cannot pass case names together with --smoke")
    return options


def mismatch(verdict, reason, expected, required):
    if verdict != expected:
        return f"expected {expected}, got {verdict}"
    if expected == "UNKNOWN" and not required:
        return "missing expected reason"
    if required and required not in reason:
        return f"expected reason containing {required!r}"
    return ""


def invoke(*args):
    command = [*CLI, *args]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        stdout, stderr = process.communicate(timeout=PROCESS_TIMEOUT)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def failure(process):
    detail = process.stderr.strip() or process.stdout.strip()
    return detail.splitlines()[-1] if detail else f"exit status {process.returncode}"


def run_case(name, path, expected, required, options):
    folder = options.out / name
    common = ["--jobs", str(options.solver_jobs)]
    if not options.no_native:
        common.append("--native")
    row = {"expected": expected, "verdict": "ERROR", "reason": ""}
    result_file = folder / "result.json"
    result_file.unlink(missing_ok=True)
    try:
        verify = invoke("verify", path, "--out", folder, "--timeout", str(options.timeout), "--steps", str(options.steps), *common)
        if verify.returncode not in VERIFY_STATUS.values() or not result_file.is_file():
            return row | {"error": failure(verify)}
        result = json.loads(result_file.read_text())
        verdict, reason = result["verdict"], result["reason"]
        if not isinstance(verdict, str) or not isinstance(reason, str) or VERIFY_STATUS.get(verdict) != verify.returncode:
            return row | {"error": "invalid result or inconsistent exit status"}
        row.update(verdict=verdict, reason=reason)
        error = mismatch(verdict, reason, expected, required)
        if options.recheck:
            check = invoke("recheck", folder, "--case", path, "--regenerate", *common)
            row["rechecked"] = check.returncode == 0
            if check.returncode:
                problem = f"recheck failed: {failure(check)}"
                error = f"{error}; {problem}" if error else problem
        return row | {"error": error}
    except subprocess.TimeoutExpired:
        return row | {"error": f"process exceeded {PROCESS_TIMEOUT} seconds"}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return row | {"error": f"cannot read result: {exc}"}


def main(argv=None):
    options = arguments(argv)
    expected = tomllib.loads((HERE / "expected.toml").read_text())
    verdicts, reasons = expected.get("verdicts", {}), expected.get("reasons", {})
    paths = {path.relative_to(HERE).with_suffix("").as_posix(): path for path in HERE.glob("*/*.toml")}
    names = expected["smoke"] if options.smoke else options.cases or sorted(paths.keys() | verdicts.keys())
    if not names:
        print("No benchmarks selected", file=sys.stderr)
        return 1
    options.out.mkdir(parents=True, exist_ok=True)

    def run(name):
        if name not in paths or name not in verdicts:
            return {"error": "missing case file" if name not in paths else "missing expected verdict"}
        return run_case(name, paths[name], verdicts[name], reasons.get(name), options)

    results = {}
    print(f"{'Case':42} {'Verdict':12} Result")
    with ThreadPoolExecutor(options.jobs) as pool:
        selected = list(dict.fromkeys(names))
        for name, row in zip(selected, pool.map(run, selected), strict=True):
            results[name] = row
            status = f"FAIL  {row['error']}" if row["error"] else "PASS"
            print(f"{name:42} {row.get('verdict', '-'):12} {status}", flush=True)
    (options.out / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    return int(any(row["error"] for row in results.values()))


if __name__ == "__main__":
    sys.exit(main())
