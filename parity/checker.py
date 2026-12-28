#!/usr/bin/env python3
"""Run the authors' own checker on the imported cases.

    python3 parity/checker.py prepare              start their image and build the checker (3 minutes)
    python3 parity/checker.py run CASE...          one after another, each under a budget
    python3 parity/checker.py collect [FOLDER]     read the runs into baseline/checker.json

The checker reads the binaries in binaries/, and gets the options that the
authors' demo scripts pass. Its logs stay outside the repository, in
.tools/parity/checker. Their hashes and what they say go into checker.json.
"""

from __future__ import annotations

import argparse
import json
import lzma
import pathlib
import re
import shlex
import subprocess
import sys

import importer
import rebuild

HERE = pathlib.Path(__file__).resolve().parent
WORK = HERE.parent / ".tools" / "parity" / "checker"
RESULTS = HERE / "baseline" / "checker.json"
CONTAINER = "invexalign-checker"
SECONDS, KILOBYTES = 3600, 12_000_000


def _docker(*arguments: str) -> int:
    return subprocess.run(["docker", *arguments]).returncode


def prepare() -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    WORK.chmod(0o777)  # the image has its own user
    mounts = ("--volume", f"{WORK}:/work", "--volume", f"{HERE / 'checker'}:/scripts:ro", "--volume", f"{rebuild.BINARIES}:/binaries:ro")
    image = rebuild.TOOLCHAIN["clang"]["image"]
    if _docker("run", "--detach", "--init", "--name", CONTAINER, "--network", "none", *mounts, "--entrypoint", "sleep", image, "infinity"):
        return 1
    return _docker("exec", CONTAINER, "su", "equivalence", "-c", "bash /scripts/prepare.sh")


def run(names: list[str], seconds: int, kilobytes: int) -> int:
    for name in names:
        if _docker("exec", CONTAINER, "su", "equivalence", "-c", shlex.join(["bash", "/scripts/run_case.sh", name, str(seconds), str(kilobytes)])):
            return 1
    return 0


# ---------------------------------------------------------------- collecting

_TIME = {
    "Elapsed (wall clock) time (h:mm:ss or m:ss)": "wall seconds",
    "User time (seconds)": "user seconds",
    "System time (seconds)": "system seconds",
    "Maximum resident set size (kbytes)": "peak memory MB",
}


def _usage(text: str) -> dict:
    """The lines we want from ``/usr/bin/time -v``."""
    found = {}
    for line in text.splitlines():
        name, _, value = line.strip().rpartition(": ")
        if name in _TIME:
            total = 0.0
            for part in value.split(":"):
                total = 60 * total + float(part)
            found[_TIME[name]] = round(total / 1024) if "memory" in _TIME[name] else round(total, 1)
    return found


def _ending(log: str, complaint: str, status: int) -> str:
    if status == 124:
        return "timed out"
    if match := re.findall(r"^Equivalent: (\w+)", log, re.MULTILINE):
        return "proved" if match[-1] == "yes" else "not proved"
    last = [line for line in (log + complaint).splitlines() if line.strip()]
    if any("out of memory" in line.lower() or "bad_alloc" in line for line in last[-50:]):
        return "out of memory"
    return f"failed: {last[-1].strip()[:200] if last else 'no output'}"


def collect(folder: pathlib.Path) -> dict:
    """One entry per finished run, by case. A second run of a case has a suffix, as in ``strlen-7GB``."""
    runs = {}
    for path in sorted(p for p in folder.iterdir() if (p / "status").exists()):
        log = lzma.decompress((path / "log.xz").read_bytes()).decode(errors="replace")
        graph = importer.read_log(log.splitlines())
        status = int((path / "status").read_text())
        runs[path.name] = {
            "outcome": _ending(log, (path / "stderr").read_text(errors="replace"), status),
            **_usage((path / "time").read_text(errors="replace")),
            **({"automaton": graph["automaton"]} if "automaton" in graph else {}),
            "exit status": status,
            "started": (path / "started").read_text().strip(),
            "command": (path / "command").read_text().strip(),
            "log sha256": (path / "log.sha256").read_text().strip(),
        }
    inputs = dict(reversed(line.split(maxsplit=1)) for line in (folder / "inputs.sha256").read_text().splitlines())
    order = {name: n for n, name in enumerate([*importer.SEED["examples"], *importer.pairs()])}
    ordered = sorted(runs, key=lambda name: (order.get(name, order.get(name.rsplit("-", 1)[0], len(order))), name))
    return {
        "checker": {"repository": importer.REPOSITORY, "revision": importer.REVISION, "image": rebuild.TOOLCHAIN["clang"]["image"]},
        "budget": {"seconds": SECONDS, "address space kB": KILOBYTES, "cores": 1},
        "inputs": inputs,
        "runs": {name: runs[name] for name in ordered},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("prepare", "run", "collect"))
    parser.add_argument("names", nargs="*", metavar="CASE")
    parser.add_argument("--seconds", type=int, default=SECONDS)
    parser.add_argument("--memory", type=int, default=KILOBYTES, metavar="KB", help="address space for one run")
    options = parser.parse_args()
    if options.action == "prepare":
        return prepare()
    if options.action == "run":
        return run(options.names or importer.SEED["examples"] + importer.SEED["public"], options.seconds, options.memory)
    found = collect(pathlib.Path(options.names[0]) if options.names else WORK / "out")
    RESULTS.parent.mkdir(exist_ok=True)
    RESULTS.write_text(json.dumps(found, indent=2) + "\n")
    for name, entry in found["runs"].items():
        print(f"checker: {name:16} {entry['outcome']:14} {entry.get('wall seconds', '?')} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
