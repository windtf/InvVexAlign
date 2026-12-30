#!/usr/bin/env python3
"""Run the workflow of one revision from a new clone in new containers, and keep all that it says.

    python3 clean_run.py REVISION BASE FOLDER [--jobs verify,recheck] [--extra extra.json]

The steps come from the revision's own .github/workflows/*.yml. Nothing in them is changed or left out. What GitHub's
actions do is done here in the plainest way: a checkout is a new clone from GitHub, and an artifact is a folder that is
copied from one job to the next. Each job has its own container, made from an image that holds only what the first
lines of the Dockerfile say. Every step runs with ``bash -e``, as on GitHub, and leaves a log, its exit status and its
times. When a step fails, the later ones still run, and the job counts as failed.

``--extra`` names further jobs in a JSON file. They are not part of the workflow, and the summary says so.

Each job leaves a record of its own when it ends. If the machine goes down, the same command does the jobs that have
no record from their beginning, each in a new container, and the summary names what was interrupted. A job that says
"go on with" some folders gets what its interrupted run had in them. So no run of a comparison is ever lost.

``--again`` does a job that has failed once more, from a new clone, in a new container, and with every step and every
test of it. GitHub does the jobs that need its results again, too, and they have to be named here. All that the first run
left is kept under FOLDER/failed, and the summary says what failed in it.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ElementTree

import yaml

REPOSITORY = "https://github.com/windtf/invexalign.git"
IMAGES = {"verify": "invexalign-runner:24.04-ruby", "recheck": "invexalign-plain:24.04-mpfr"}
BUNDLE = "/opt/runner/ca-bundle.crt"
#: Where GitHub's runner puts a checkout of this repository.
PLACE = "/home/runner/work/InvVexAlign/InvVexAlign"
CORES = os.environ.get("CLEAN_RUN_CORES", "0-2")
GIT = ["git", "-c", "safe.directory=*"]

ENVIRONMENT = r"""
echo "system: $(. /etc/os-release; echo "$PRETTY_NAME")"
echo "kernel: $(uname -srm)"
echo "processor: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | xargs), $(nproc) of $(grep -c ^processor /proc/cpuinfo) cores for this job"
echo "processor features: $(grep -m1 ^flags /proc/cpuinfo | cut -d: -f2 | tr ' ' '\n' | grep -x -E 'sse4_2|popcnt|avx|avx2|bmi1|bmi2|fma|f16c|avx512f' | tr '\n' ' ')"
echo "memory: $(grep MemTotal /proc/meminfo | awk '{print $2, $3}')"
echo "virtualisation: $(cat /sys/class/dmi/id/sys_vendor 2>/dev/null) $(grep -q hypervisor /proc/cpuinfo && echo hypervisor), in a container"
echo "ptrace_scope: $(cat /proc/sys/kernel/yama/ptrace_scope 2>/dev/null || echo 'no yama')"
echo "seccomp: $(grep Seccomp: /proc/self/status | awk '{print $2}')"
echo "user: $(id)"
echo "python: $(python3 --version 2>&1)"
for tool in git make gcc clang-18 ld.lld-18 llvm-objdump-18 qemu-aarch64 qemu-x86_64; do
  command -v $tool >/dev/null && echo "$tool: $($tool --version 2>/dev/null | head -1)"
done
if [ -x .venv/bin/python ]; then
  echo "python of the tests: $(.venv/bin/python --version)"
  .venv/bin/python -m pip list --format=freeze --disable-pip-version-check | sed 's/^/package: /'
fi
echo "requirements.lock: $(sha256sum requirements.lock | cut -d' ' -f1)"
if [ -x .tools/bitwuzla/bin/bitwuzla ]; then
  echo "bitwuzla: $(.tools/bitwuzla/bin/bitwuzla --version)"
  echo "bitwuzla program: $(sha256sum .tools/bitwuzla/bin/bitwuzla | cut -d' ' -f1)"
fi
"""

TRACING = r"""
if [ -x .venv/bin/python ] && [ -f src/invexalign/tracing.py ]; then
  PYTHONPATH=src .venv/bin/python - <<'PYTHON'
import ctypes, os, signal
# A child that stops itself, and an execution breakpoint in a debug register of that child.
libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long] * 4
libc.ptrace.restype = ctypes.c_long
child = os.fork()
if child == 0:
    libc.ptrace(0, 0, 0, 0)
    os.kill(os.getpid(), signal.SIGSTOP)
    os._exit(0)
os.waitpid(child, 0)
print("ptrace: works")
OFFSET = 848  # offsetof(struct user, u_debugreg)
wrote = libc.ptrace(6, child, OFFSET, 0x1000), libc.ptrace(6, child, OFFSET + 56, 1)
print("debug registers:", "work" if wrote == (0, 0) else f"refused, errno {ctypes.get_errno()}")
os.kill(child, signal.SIGKILL)
os.waitpid(child, 0)
PYTHON
fi
"""


def now() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def digest(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def said(*command: str, **more: object) -> str:
    return subprocess.run(command, check=True, capture_output=True, text=True, **more).stdout.strip()


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60]


def workflow(repository: pathlib.Path) -> dict:
    files = sorted((repository / ".github" / "workflows").glob("*.yml"))
    if len(files) != 1:
        raise SystemExit(f"clean run: {len(files)} workflows, and one is expected")
    return yaml.safe_load(files[0].read_text())["jobs"]


class Job:
    """One job: its own clone, its own container, and a log of every step.

    The clone is copied into the container and goes away with it. A job that starts containers of its own gets the
    clone as a mounted folder instead, because Docker has to find it under the same name outside. So does a job that has
    to keep what it did when the machine goes down.
    """

    def __init__(self, name: str, image: str, revision: str, folder: pathlib.Path, docker: bool = False, survives: bool = False) -> None:
        self.name, self.revision, self.folder = name, revision, folder
        self.tree, self.logs = folder / "work" / name / "repo", folder / "logs" / name
        self.steps: list[dict] = []
        self.started = now()
        self.logs.mkdir(parents=True)
        self.tree.parent.mkdir(parents=True)
        subprocess.run([*GIT, "clone", "--quiet", "--no-checkout", REPOSITORY, str(self.tree)], check=True)
        subprocess.run([*GIT, "-C", str(self.tree), "checkout", "--quiet", "--detach", revision], check=True)
        self.checkout = {
            "commit": said(*GIT, "-C", str(self.tree), "rev-parse", "HEAD"),
            "changed files before the first step": said(*GIT, "-C", str(self.tree), "status", "--porcelain", "--ignored").splitlines(),
        }
        mounted = docker or survives
        for kept in sorted((folder / "interrupted").glob(f"{name}-*-kept")):
            shutil.copytree(kept, self.tree, dirs_exist_ok=True)
            self.checkout["taken over from an interrupted run"] = kept.relative_to(folder).as_posix()
        self.place = str(self.tree) if mounted else PLACE
        self.container = f"clean-{folder.name}-{name}"
        around = {name: os.environ[name] for name in ("HTTPS_PROXY", "https_proxy", "NO_PROXY", "no_proxy") if name in os.environ}
        around |= dict.fromkeys(("SSL_CERT_FILE", "PIP_CERT", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "GIT_SSL_CAINFO"), BUNDLE)
        around |= {"CI": "true"}
        command = ["docker", "run", "--detach", "--rm", "--name", self.container, "--network", "host", "--init"]
        command += ["--security-opt", "seccomp=unconfined", "--cap-add", "SYS_PTRACE", "--cpuset-cpus", CORES]
        for key, value in around.items():
            command += ["--env", f"{key}={value}"]
        if mounted:
            scratch = self.tree.parent / "tmp"
            scratch.mkdir()
            subprocess.run(["chown", "-R", "1001:1001", str(self.tree), str(scratch)], check=True)
            command += ["--volume", f"{self.tree}:{self.tree}", "--volume", f"{scratch}:{scratch}"]
        if docker:
            socket = pathlib.Path("/var/run/docker.sock")
            command += ["--volume", f"{socket}:{socket}", "--volume", f"{shutil.which('docker')}:/usr/bin/docker:ro"]
            command += ["--group-add", str(socket.stat().st_gid), "--env", f"TMPDIR={scratch}"]
        self.image = said("docker", "image", "inspect", image, "--format", "{{.Id}}")
        subprocess.run([*command, image, "sleep", "infinity"], check=True, capture_output=True)
        # sudo drops the variables above, so the way to the network has to stand in a file for apt.
        self.inside("sh", "-c", f"""echo 'Acquire::https::Proxy "{os.environ["HTTPS_PROXY"]}";' > /etc/apt/apt.conf.d/90proxy""", user="root")
        if not mounted:
            self.put(self.tree, PLACE)

    def inside(self, *command: str, user: str = "runner") -> subprocess.CompletedProcess:
        return subprocess.run(["docker", "exec", "--user", user, self.container, *command], check=True, capture_output=True, text=True)

    def put(self, source: pathlib.Path, target: str) -> None:
        """Copy a folder into the container, for the user that runs the steps."""
        self.inside("mkdir", "-p", target, user="root")
        subprocess.run(["docker", "cp", "--quiet", f"{source}/.", f"{self.container}:{target}"], check=True)
        self.inside("chown", "-R", "runner:runner", "/home/runner" if target.startswith(PLACE) else target, user="root")

    def take(self, source: str, target: pathlib.Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(target, ignore_errors=True)  # an interrupted job may have left a part of it
        subprocess.run(["docker", "cp", "--quiet", f"{self.container}:{self.place}/{source.rstrip('/')}", str(target)], check=True)

    def step(self, name: str, script: str, part_of_the_workflow: bool = True) -> int:
        number = len(self.steps) + 1
        log = self.logs / f"{number:02}-{slug(name)}.log"
        file = f"/tmp/step-{number:02}.sh"
        subprocess.run(["docker", "exec", "--interactive", self.container, "tee", file], input=script.encode(), check=True, capture_output=True)
        row = {"step": name, "in the workflow": part_of_the_workflow, "script": script.strip(), "started": now()}
        begun = datetime.datetime.now(datetime.UTC)
        with log.open("wb") as out:
            command = ["docker", "exec", "--user", "runner", "--workdir", self.place, self.container, "bash", "-e", file]
            row["exit status"] = subprocess.run(command, stdout=out, stderr=subprocess.STDOUT, check=False).returncode
        row["seconds"] = round((datetime.datetime.now(datetime.UTC) - begun).total_seconds(), 1)
        row |= {"log": log.relative_to(self.folder).as_posix(), "sha256": digest(log)}
        self.steps.append(row)
        print(f"{now()} {self.name} {number:02} {name}: exit status {row['exit status']}, {row['seconds']} s", flush=True)
        return row["exit status"]

    def close(self) -> dict:
        changed = self.inside("git", "-C", self.place, "status", "--porcelain").stdout.splitlines()
        subprocess.run(["docker", "stop", "--time", "2", self.container], check=False, capture_output=True)
        failed = [row["step"] for row in self.steps if row["exit status"]]
        record = {
            "job": self.name,
            "started": self.started,
            "ended": now(),
            "passed": not failed,
            "failed steps": failed,
            "image": self.image,
            "checkout": self.checkout | {"changed files after the last step": changed},
            "steps": self.steps,
        }
        record_of(self.folder, self.name).write_text(json.dumps(record, indent=1) + "\n")
        shutil.rmtree(self.tree.parent, ignore_errors=True)
        return record


def record_of(folder: pathlib.Path, name: str) -> pathlib.Path:
    return folder / "jobs" / f"{name}.json"


def once(run, name: str, plan: dict, revision: str, folder: pathlib.Path) -> dict:
    """Do a job, unless its record is there. What an interrupted one has left is set aside."""
    if (record := record_of(folder, name)).exists():
        return json.loads(record.read_text())
    subprocess.run(["docker", "rm", "--force", f"clean-{folder.name}-{name}"], check=False, capture_output=True)
    if (logs := folder / "logs" / name).exists():
        number = len([p for p in (folder / "interrupted").glob(f"{name}-*") if not p.name.endswith("-kept")]) + 1
        (folder / "interrupted").mkdir(exist_ok=True)
        logs.rename(folder / "interrupted" / f"{name}-{number}")
        for path in plan.get("go on with", []):
            if (left := folder / "work" / name / "repo" / path).exists():
                shutil.copytree(left, folder / "interrupted" / f"{name}-{number}-kept" / path)
    shutil.rmtree(folder / "work" / name, ignore_errors=True)
    return run(name, plan, revision, folder)


def set_aside(names: list[str], plan: dict, folder: pathlib.Path) -> None:
    """Make room for jobs that are to be done again. Their records, logs and artifacts are kept, and one of them has to have failed."""
    records = {name: json.loads(record_of(folder, name).read_text()) for name in names}
    if all(record["passed"] for record in records.values()):
        raise SystemExit(f"clean run: {', '.join(names)} passed, so there is no reason to do this again")
    for name in names:
        kept = folder / "failed" / f"{name}-{1 + len(list((folder / 'failed').glob(f'{name}-*')))}"
        kept.mkdir(parents=True)
        record_of(folder, name).rename(kept / "record.json")
        (folder / "logs" / name).rename(kept / "logs")
        for step in plan.get(name, {}).get("steps", []):
            if isinstance(step, dict) and step.get("uses", "").startswith("actions/upload-artifact"):
                (folder / "artifacts" / step["with"]["name"]).rename(kept / step["with"]["name"])


def done_before(folder: pathlib.Path) -> list[dict]:
    """The jobs that were done again, and what had failed in them."""
    rows = []
    for kept in sorted((folder / "failed").glob("*")):
        record = json.loads((kept / "record.json").read_text())
        row = {"job": record["job"], "kept": kept.relative_to(folder).as_posix()}
        row |= {key: record[key] for key in ("started", "ended", "passed", "failed steps")}
        if (report := kept / "evidence" / "tests.xml").exists():
            row["tests"] = {key: value for key, value in tests(report).items() if key != "rows"}
        rows.append(row)
    return rows


def tests(report: pathlib.Path) -> dict:
    """What a JUnit report says, test by test."""
    rows = []
    for case in ElementTree.parse(report).getroot().iter("testcase"):
        end, words = "passed", ""
        for child in case:
            if child.tag in ("failure", "error", "skipped"):
                end, words = child.tag, " ".join((child.get("message") or "").split())[:400]
        name = case.get("classname", "").replace(".", "/") + ".py::" + case.get("name", "")
        rows.append({"test": name, "end": end, "seconds": float(case.get("time", 0))} | ({"message": words} if words else {}))
    counts = {end: sum(row["end"] == end for row in rows) for end in ("passed", "failure", "error", "skipped")}
    return {"tests": len(rows), **counts, "not passed": [row for row in rows if row["end"] != "passed"], "rows": rows}


def of_the_workflow(name: str, plan: dict, revision: str, folder: pathlib.Path) -> dict:
    """One job of the workflow, step by step."""
    job = Job(name, IMAGES[name], revision, folder)
    try:
        for step in plan["steps"]:
            if "run" in step:
                job.step(step.get("name", step["run"].splitlines()[0]), step["run"])
                continue
            action = step["uses"].split("@")[0]
            if action == "actions/checkout":
                continue
            place = folder / "artifacts" / step["with"]["name"]
            if action == "actions/upload-artifact":
                job.take(step["with"]["path"], place)
            elif action == "actions/download-artifact":
                job.put(place, f"{PLACE}/{step['with']['path'].rstrip('/')}")
            else:
                raise SystemExit(f"clean run: nothing here does what {action} does")
        job.step("What this job ran on", ENVIRONMENT + (TRACING if name == "verify" else ""), False)
        if name == "verify":
            job.step("The names of all tests", ".venv/bin/python -m pytest --collect-only -q -o addopts=", False)
    finally:
        found = job.close()
    return found


def beside_the_workflow(name: str, plan: dict, revision: str, folder: pathlib.Path) -> dict:
    job = Job(name, IMAGES["verify"], revision, folder, docker=plan.get("docker", False), survives="go on with" in plan)
    try:
        for title, script in plan["steps"]:
            job.step(title, script, False)
        for source in plan.get("keep", []):
            job.take(source, folder / "artifacts" / name / source)
    finally:
        found = job.close()
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("revision")
    parser.add_argument("base")
    parser.add_argument("folder", type=pathlib.Path)
    parser.add_argument("--extra", type=pathlib.Path)
    parser.add_argument("--only", nargs="+", metavar="JOB", help="run some of the jobs, and leave the others out")
    parser.add_argument("--again", nargs="+", metavar="JOB", default=[], help="do a job that has failed, and the ones that need its results, once more")
    parser.add_argument("--artifacts", type=pathlib.Path, help="what an earlier run of the same revision handed on, for a job that needs it")
    options = parser.parse_args()
    folder = options.folder.resolve()
    (folder / "jobs").mkdir(parents=True, exist_ok=True)
    if options.artifacts:
        shutil.copytree(options.artifacts, folder / "artifacts", dirs_exist_ok=True)
    peek = folder / "work" / "peek"
    shutil.rmtree(peek, ignore_errors=True)
    subprocess.run([*GIT, "clone", "--quiet", "--no-checkout", REPOSITORY, str(peek)], check=True)
    subprocess.run([*GIT, "-C", str(peek), "checkout", "--quiet", "--detach", options.revision], check=True)
    revision, base = (said(*GIT, "-C", str(peek), "rev-parse", f"{name}^{{commit}}") for name in (options.revision, options.base))
    summary = {
        "revision": revision,
        "base": base,
        "the base is an ancestor": subprocess.run([*GIT, "-C", str(peek), "merge-base", "--is-ancestor", base, revision], check=False).returncode == 0,
        "runner": digest(pathlib.Path(__file__)),
        "started": now(),
    }
    plan = workflow_plan = workflow(peek)
    extra = json.loads(options.extra.read_text()) if options.extra else {}
    if options.only:
        summary["left out"] = sorted((plan.keys() | extra.keys()) - set(options.only))
        plan, extra = ({name: job for name, job in jobs.items() if name in options.only} for jobs in (plan, extra))
    shutil.rmtree(peek, ignore_errors=True)
    if options.again:
        set_aside(options.again, workflow_plan, folder)
    done = [json.loads(record.read_text())["checkout"]["commit"] for record in (folder / "jobs").glob("*.json")]
    if set(done) - {revision}:
        raise SystemExit(f"clean run: {folder} has records of another revision")
    with concurrent.futures.ThreadPoolExecutor(1 + len(extra)) as pool:
        first = pool.submit(lambda: [once(of_the_workflow, name, job, revision, folder) for name, job in plan.items()])
        others = [pool.submit(once, beside_the_workflow, name, job, revision, folder) for name, job in extra.items()]
        summary["jobs"] = first.result() + [other.result() for other in others]
    summary["started"] = min([summary["started"], *(job["started"] for job in summary["jobs"])])
    summary["ended"] = now()
    summary["interrupted"] = [
        {"job": logs.name.rpartition("-")[0], "logs": logs.relative_to(folder).as_posix(), "steps begun": len(list(logs.iterdir()))}
        for logs in sorted((folder / "interrupted").glob("*"))
        if not logs.name.endswith("-kept")
    ]
    summary["done again"] = done_before(folder)
    report = folder / "artifacts" / "evidence" / "tests.xml"
    if report.exists():
        found = tests(report)
        (folder / "tests.json").write_text(json.dumps(found.pop("rows"), indent=1) + "\n")
        summary["tests"] = found
    (folder / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    for job in summary["jobs"]:
        print(f"{job['job']}: {'passed' if job['passed'] else 'FAILED in ' + ', '.join(job['failed steps'])}")
    return 0 if all(job["passed"] for job in summary["jobs"]) else 1


if __name__ == "__main__":
    sys.exit(main())
