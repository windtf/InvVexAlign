"""InvVexAlign review follow-up. Run from a repository root using Python 3.12+.

PR #2 at 15078a08    python3 -BS /path/to/check_saved_evidence.py --replay-only
PR #3 at b56f3b99    python3 -BS /path/to/check_saved_evidence.py

These are negative tests on synthetic evidence, not benchmark runs. The replay test
calls the saved-output checks, not a native runner. The accounting tests call the
production check and pending CLI logic in an isolated temporary source copy. They
use the m3c comparison metadata instead of reading and rebuilding the binaries.
The timeout pack is deliberately minimal. No real proof or outcome is claimed.

Expected before repair: the controls work and the selected findings print FAIL.
Expected after repair: all controls work and the selected findings print PASS.
An exception, a missing fixture or a failed control is inconclusive. Keep independent
end-to-end tests with real bundles and actual launches in the repository as well.
"""
import argparse
import contextlib
import copy
import io
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
from unittest.mock import patch


def require(value, note):
    if not value:
        raise RuntimeError("INCONCLUSIVE. " + note)


def replay_test():
    from invexalign.confirm import AGREES, DISAGREES, SIDES, recorded, retold

    pair = {"left": {"output": {"return value": "0x7"}}, "right": {"output": {"return value": "0x8"}}}
    rows = [
        dict(engine=engine, side=side, detail="", independent=engine != "lifted",
             result=AGREES, output=dict(pair[side]["output"]))
        for side in SIDES for engine in ("lifted", "unicorn", "native")
    ]
    saved = {**pair, "replayed on": rows, "confirmed": True}
    fresh = copy.deepcopy(rows)

    def issues(native):
        return [key for old in rows for new in fresh if native or new["engine"] != "native"
                for key in retold(old, new)]

    require(not recorded(saved) and not issues(True), "Intact output control failed.")
    row = next(r for r in rows if r["side"] == "left" and r["engine"] == "native")
    row["output"]["return value"] = "0x6"
    objection = recorded(saved)
    default = issues(False)
    require("output" in issues(True), "Matching fresh native output did not expose the edit.")
    row.update(result=DISAGREES, detail="wrong return value")
    require(recorded(saved), "Explicit saved disagreement was ignored.")
    print(f"R11.5  saved objection={objection!r}, fresh comparison without native={default!r}")
    return bool(objection or default)


def accounting_tests():
    import candidate
    import history
    import judge
    import series

    places = history.USUAL
    require(places.clone.resolve() == Path.cwd().resolve(), "Expected a disposable copy.")
    case = "s000-gcc"
    catalogue = series.frozen("m3c")["comparisons"]
    # Supply only the test inputs. Keep all decisions, digests and history routines intact.
    series.comparison = catalogue.__getitem__
    series.PLAN["requested"] = [case]

    def store(path, obj):
        history.put(path, candidate._text(obj))

    def start(name):
        frozen = series.now(name)
        store(series.path_of(name), frozen)
        attempt = "20261230T000000Z-" + case + "-" + name
        launch = dict(attempt=attempt, comparison=case, budget="standard", commit="a"*64)
        history.launch(name, frozen, launch)
        return frozen, launch

    def ledger(name, frozen, row):
        store(places.ledger(name), {"schema": 2, "series": name,
                                  "frozen sha256": series.digest(frozen), "attempts": [row]})

    def cli(name, *args):
        output = io.StringIO()
        with patch.object(sys, "argv", ["candidate.py", *args, "--series", name, "--no-fetch"]):
            with contextlib.redirect_stdout(output):
                status = candidate.main()
        return status, output.getvalue()

    name = "reviewlost"
    frozen, launch = start(name)
    before, message = cli(name, "check")
    require(before == 1 and launch["attempt"] in message, "Missing-launch control failed.")
    # Same ledger representation that 'collect --lost ATTEMPT' writes.
    ledger(name, frozen, {**launch, "state": "lost", "reason": "synthetic lost attempt"})
    status, output = cli(name, "check")
    print("R12 lost-only check exit", status, *output.splitlines()[-2:], sep="\n")
    require(status in (0, 1) and "0 of 1 attempts" in output, "Lost-only check missed the test path.")
    lost_rejected = status == 1

    name = "reviewcache"
    frozen, launch = start(name)
    attempt = launch["attempt"]
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:xz") as archive:
        content = b"synthetic timeout"
        item = tarfile.TarInfo("attempts/" + attempt + "/verify.log")
        item.size = len(content)
        archive.addfile(item, io.BytesIO(content))
    pack = data.getvalue()
    pack_path = places.ledgers / (attempt + ".tar.xz")
    history.put(pack_path, pack)
    timeout = dict(state="timed_out", reason="synthetic timeout")
    row = {**launch, **timeout, "pack": {"sha256": series.sha256(pack), "bytes": len(pack)}}
    ledger(name, frozen, row)
    head = {
        "schema": 1, "series": name, "frozen sha256": series.digest(frozen),
        "policy sha256": judge.policy(),
        "checker": {"solver": frozen["solver"], "source sha256": series.source_digest(),
                    "commit": launch["commit"], "changed since": False,
                    "python": "3.12", "packages": frozen["tool"]["packages"]},
    }
    result = candidate._found(places.work / "attempts" / attempt, row, timeout, None)
    record = {**head, "attempts": {attempt: candidate._signed(result, head)}}
    path = candidate._validation_file(name, places)

    def observe(label, answer):
        record["attempts"][attempt]["answer"] = answer
        store(path, record)
        require(pack_path.read_bytes() == pack and history.ledger(name)["attempts"] == [row],
                "Pack or ledger changed.")
        count = candidate.standing(name)["decisions"][case]["counts"]
        status, message = cli(name, "run", case, "--pending", "--dry-run")
        print(f"R12 {label}: counts={count!r}, exit={status}, {message.strip()}")
        return count, status, message

    def control(label):
        count, status, message = observe(label, timeout)
        require(count is None and status == 0 and "would run" in message, "Timeout control failed.")

    control("control")
    fake = dict(state="finished", verdict="EQUIVALENT", assistance="automatic",
                claims=["equivalence"], obligations=86, reason="synthetic")
    count, status, message = observe("cached answer alone changed", fake)
    cache_rejected = count is None and ("would run" in message or status == 1)
    control("restored")
    return {"R12 cached success withheld": cache_rejected, "R12 lost-only batch rejected": lost_rejected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay-only", action="store_true")
    args = parser.parse_args()
    root = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        shutil.copytree(root / "src" / "invexalign", target / "src" / "invexalign",
                        ignore=shutil.ignore_patterns("__pycache__"))
        sys.path.insert(0, str(target / "src"))
        results = {"R11 contradictory saved output rejected": replay_test()}
        if not args.replay_only:
            for name in ("candidate.py", "history.py", "series.py", "judge.py", "contracts.py", "cases.py",
                         "benchmarks.json", "contracts.toml", "plan.toml", "series/m3c.json"):
                dest = target / "parity" / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / "parity" / name, dest)
            shutil.copyfile(root / "requirements.lock", target / "requirements.lock")
            sys.path.insert(0, str(target / "parity"))
            with contextlib.chdir(target):
                results.update(accounting_tests())
    for name, passed in results.items():
        print("PASS" if passed else "FAIL", name)
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
