#!/usr/bin/env python3
"""A flaw in the authors' comparison of memory, and which of their runs it may touch.

    python3 parity/erratum.py run        build both versions of their checker, compare the pairs, save the logs (needs Docker)
    python3 parity/erratum.py check      judge the saved logs again

Their README, under "Post Publication Erata", credits Nikhil Durgam of IIT Bombay with finding
it on 31 March 2020: "Our tool would generate incorrect constraints to check that the final
memory states were equal." A store changed the memory but did not mark it as changed. Whatever
asked for the memory after that still got the initial one. The initial memories are equal by
assumption, so the final comparison held for any two programs.

checker/erratum/pair.S has two versions of ``bitflip_vec``. One is right. The other leaves another
byte behind if the array has 1,024 words or more, which no test of the authors has. The version
from before the fix calls both equivalent to ``bitflip``. The pinned version accepts only the
right one.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

import checker
import importer
import listing

HERE = pathlib.Path(__file__).resolve().parent
FOLDER = HERE / "checker" / "erratum"
RECORD, LOGS = FOLDER / "record.json", FOLDER / "logs.tar.xz"
WORK = HERE.parent / ".tools" / "parity" / "erratum"
#: The last public version with the flaw, and the version that everything here uses.
BEFORE = "2226da851c357245879771033c77a7d92a2f7cd4"
PINNED = importer.REVISION
BUILDS = {"before": BEFORE, "checked": PINNED}
EXPECTED = {("before", "same"): "yes", ("before", "wrong"): "yes", ("checked", "same"): "yes", ("checked", "wrong"): "no"}


def standing(revision: str) -> str:
    """Whether a version of their checker really compared memory at the end.

    The first public version is from 21 February 2019 and has the flaw, like every one until the
    fix on 1 April 2020. The versions that made the archived logs are not public, so nothing is
    known about them.
    """
    if revision.startswith(PINNED):
        return "patched"
    return "original" if revision.startswith(BEFORE) else "uncertain"


def run() -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    WORK.chmod(0o777)  # the image has its own user
    mounts = ("--volume", f"{WORK}:/work", "--volume", f"{HERE / 'checker'}:/scripts:ro")
    script = f"bash /scripts/erratum.sh {BEFORE} {PINNED}"
    command = ["docker", "run", "--rm", "--init", "--network", "none", *mounts, "--entrypoint", "su", checker.IMAGE, "equivalence", "-c", script]
    if subprocess.run(command).returncode:
        return 1
    return collect(WORK / "erratum")


def collect(done: pathlib.Path) -> int:
    """Save what a run left behind: the logs, and a record of what ran."""
    logs = {f"{build}-{other}.log": (done / f"{build}-{other}.log").read_bytes() for build, other in EXPECTED}
    LOGS.write_bytes(checker.pack(logs))
    for name in ("bitflip_same", "bitflip_wrong"):
        (FOLDER / f"{name}.s").write_bytes((done / "inputs" / "pair" / f"{name}.s").read_bytes())
    (FOLDER / "pair").write_bytes((done / "inputs" / "pair.elf").read_bytes())
    rows = []
    for line in (done / "results").read_text().splitlines():
        build, revision, digest, other, status, _, answer = line.split()
        rows.append({"build": build, "revision": revision, "executable sha256": digest, "pair": other, "exit status": int(status), "answer": answer})
    for row in rows:
        row["log sha256"] = hashlib.sha256(logs[f"{row['build']}-{row['pair']}.log"]).hexdigest()
    RECORD.write_text(json.dumps({"image": checker.IMAGE, "runs": rows}, indent=1) + "\n")
    return check()


def problems(record: dict, logs: dict[str, bytes]) -> list[str]:
    """Whatever keeps the saved logs from showing the flaw and its fix."""
    found = []
    if {(row["build"], row["pair"]) for row in record["runs"]} != EXPECTED.keys() or len(record["runs"]) != len(EXPECTED):
        return ["the record does not have exactly the four runs"]
    for row in record["runs"]:
        name = f"{row['build']}-{row['pair']}.log"
        text = logs.get(name, b"")
        facts = importer.read_log(text.decode(errors="replace").splitlines())
        code = {
            "left": listing.read_extracted((checker.INPUTS / "paper_example" / "opt1" / "bitflip.s").read_text()),
            "right": listing.read_extracted((FOLDER / f"bitflip_{row['pair']}.s").read_text()),
        }
        for good, what in (
            (hashlib.sha256(text).hexdigest() == row["log sha256"], "is not the log that was recorded"),
            (row["revision"] == BUILDS[row["build"]] and facts.get("checker revision", "").startswith(row["revision"]), "is from another version"),
            (all(facts.get(side) == list(found_.rows) for side, found_ in code.items()), "is about other programs"),
            (row["exit status"] == 0 and facts["outcome"] == f"Equivalent: {row['answer']}", "has another ending than the record"),
            (row["answer"] == EXPECTED[row["build"], row["pair"]], f"says {row['answer']}, expected {EXPECTED[row['build'], row['pair']]}"),
        ):
            if not good:
                found.append(f"{name} {what}")
    return found


def check() -> int:
    record = json.loads(RECORD.read_text())
    found = problems(record, checker.unpack(LOGS.read_bytes()))
    for row in record["runs"]:
        print(f"erratum: version {row['revision'][:7]} on the {row['pair']} pair: Equivalent: {row['answer']}")
    for problem in found:
        print(f"erratum: {problem}")
    return 1 if found else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("run", "check"))
    return run() if parser.parse_args().action == "run" else check()


if __name__ == "__main__":
    sys.exit(main())
