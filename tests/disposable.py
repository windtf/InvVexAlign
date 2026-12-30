"""Throwaway clones of this repository, where a test may damage whatever it likes.

A clone has the files of this checkout as they are now, in a commit of its own if they were changed. The commands
in it are those that a user types, each as a new process. Nothing goes back from a clone to this checkout.
"""

import dataclasses
import fcntl
import hashlib
import io
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tomllib

from invexalign.solver import find_bitwuzla

ROOT = pathlib.Path(__file__).resolve().parents[1]
LEDGERS = pathlib.PurePath("parity/attempts/candidate")
LOCAL = pathlib.PurePath(".tools/parity/candidate/attempts")
#: Who makes the commits in a clone. It has no other settings of git.
AUTHOR = {"GIT_AUTHOR_NAME": "a test", "GIT_AUTHOR_EMAIL": "test@localhost", "GIT_COMMITTER_NAME": "a test", "GIT_COMMITTER_EMAIL": "test@localhost"}


@dataclasses.dataclass(frozen=True)
class Did:
    """A command that has ended in a clone."""

    command: str
    status: int
    said: str
    #: The runs of the verifier and the checker that it started, if somebody kept a list.
    started: list = dataclasses.field(default_factory=list)

    @property
    def lines(self):
        return self.said.splitlines()

    def shown(self):
        """What a record of the test keeps of it."""
        return {"command": self.command, "exit status": self.status, "said": self.lines}


@dataclasses.dataclass(frozen=True)
class Clone:
    root: pathlib.Path

    def do(self, *command, **around):
        words = [str(word) for word in command]
        env = {**os.environ, **AUTHOR, "PYTHONPATH": str(self.root / "src"), "INVEXALIGN_BITWUZLA": find_bitwuzla().path, **around}
        done = subprocess.run(words, cwd=self.root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL)
        shown = shlex.join(["python" if word == sys.executable else word for word in words])
        return Did(" ".join([*(f"{key}={value}" for key, value in around.items()), shown]), done.returncode, done.stdout.replace(f"{self.root}/", ""))

    def candidate(self, *arguments, **around):
        return self.do(sys.executable, "parity/candidate.py", *arguments, **around)

    def spied(self, *arguments, stop="", said=None):
        """The same with a list of the commands that it started. ``spying/sitecustomize.py`` says where it can be cut off."""
        log = self.root.with_name(f"{self.root.name}.spied")
        log.unlink(missing_ok=True)
        path = os.pathsep.join([str(self.root / "src"), str(self.root / "tests" / "spying")])
        around = {"PYTHONPATH": path, "INVEXALIGN_SPY": str(log), **({"INVEXALIGN_STOP": stop} if stop else {})}
        program = ["parity/candidate.py"] if said is None else ["tests/contrary.py", *said]
        done = self.do(sys.executable, *program, *arguments, **around)
        commands = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        shown = done.command.replace(path, "src:tests/spying").replace(str(log), "FILE")
        return dataclasses.replace(done, command=shown, started=[c for c in commands if {"verify", "recheck"} & set(c)])

    def make(self, target, *variables):
        """A target of the Makefile. ``setup`` finds the packages of the tests, so it has nothing to do."""
        for name in ("requirements.lock", "pyproject.toml"):
            os.utime(self.root / name, (0, 0))
        (self.root / ".tools").mkdir(exist_ok=True)
        if not (self.root / ".tools" / "bitwuzla").exists():
            (self.root / ".tools" / "bitwuzla").symlink_to(pathlib.Path(find_bitwuzla().path).resolve().parents[1])
        return self.do("make", "--silent", target, f"VENV={sys.prefix}", *variables)

    def git(self, *arguments):
        done = self.do("git", *arguments)
        assert done.status == 0, done
        return done.said.strip()

    def commit(self, message):
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", "--message", message)
        return self.git("rev-parse", "HEAD")

    def read(self, path):
        return json.loads((self.root / path).read_text())

    def write(self, path, data):
        (self.root / path).write_text(json.dumps(data, indent=1) + "\n")

    def ledger(self, series):
        return self.root / LEDGERS / f"{series}.json"

    def rows(self, series):
        """The attempts in a ledger, by their IDs. An empty or broken ledger has none."""
        try:
            return {row["attempt"]: row for row in json.loads(self.ledger(series).read_text())["attempts"]}
        except (OSError, ValueError, KeyError):
            return {}

    def packs(self):
        return {path.name: path.read_bytes() for path in sorted((self.root / LEDGERS).glob("*.tar.xz"))}

    def local(self):
        """The attempts in the work folder, which no clone has."""
        return sorted(path.name for path in (self.root / LOCAL).iterdir()) if (self.root / LOCAL).is_dir() else []

    def bring(self, attempt):
        """Unpack an attempt into the work folder, as if it had run here."""
        unpacked(self.root / LEDGERS / f"{attempt}.tar.xz", self.root / LOCAL.parent, attempt)
        return self.root / LOCAL / attempt

    def withdraw(self, series, attempt):
        """Undo the start of a run that was cut off: its folder, and its line in the list of launches, which has to be the last one."""
        shutil.rmtree(self.root / LOCAL / attempt)
        log = self.root / LEDGERS / f"{series}.launches"
        if log.exists():
            lines = log.read_text().splitlines()
            assert json.loads(lines[-1])["attempt"] == attempt
            log.write_text("".join(f"{line}\n" for line in lines[:-1]))

    def forget(self, series):
        """Take everything about a series out of the clone: its record, its runs, its inventory with the pin, and what a check wrote down."""
        for path in (
            f"series/{series}.json",
            f"published/{series}.json",
            f"validated/{series}.json",
            *(f"attempts/candidate/{series}{end}" for end in (".json", ".launches")),
        ):
            (self.root / "parity" / path).unlink(missing_ok=True)
        pins = self.read("parity/frozen.json")
        if series in pins.get("published", {}):  # The reviewed code had no inventories.
            del pins["published"][series]
            self.write("parity/frozen.json", pins)

    def start_over(self, commit="HEAD"):
        """Go back to a commit, and forget every run of this clone since then."""
        self.git("reset", "--quiet", "--hard", commit)
        shutil.rmtree(self.root / LOCAL, ignore_errors=True)

    def understands(self, option):
        """Whether the version of the tool in this clone has an option. The old one lacks some of them."""
        return option in self.candidate("--help").said

    def gone(self):
        shutil.rmtree(self.root, ignore_errors=True)


def unpacked(pack, work, attempt):
    with tarfile.open(fileobj=io.BytesIO(pathlib.Path(pack).read_bytes())) as contents:
        contents.extractall(work, [member for member in contents if member.name.startswith(f"attempts/{attempt}/")], filter="data")


def _here(*arguments):
    return subprocess.run(["git", *arguments], cwd=ROOT, check=True, capture_output=True, text=True).stdout


#: What a checkout has besides its files.
LEFTOVERS = (".git", ".tools", ".venv", "runs", "__pycache__", ".pytest_cache", ".ruff_cache")


def clone(source, folder, *options):
    """A clone of another one, or of this checkout with whatever is not committed yet.

    ``tools/review.py`` runs the tests in an unpacked archive of an old commit, which has no history. Then the clone has none either.
    """
    if pathlib.Path(source) == ROOT and not (ROOT / ".git").exists():
        shutil.copytree(ROOT, folder, ignore=shutil.ignore_patterns(*LEFTOVERS))
        made = Clone(pathlib.Path(folder))
        # The names of commits are as long as in the real repository, or git would not fetch from a branch of that one.
        made.git("init", "--quiet", "--object-format=sha256")
        made.commit("An old commit, without its history")
        return made
    subprocess.run(["git", "clone", "--quiet", *options, str(source), str(folder)], check=True, capture_output=True)
    made = Clone(pathlib.Path(folder))
    if pathlib.Path(source) == ROOT:
        made.git("checkout", "--quiet", "--detach", _here("rev-parse", "HEAD").strip())
        for name in (entry[3:] for entry in _here("status", "--porcelain", "-z", "--untracked-files=all", "--no-renames").split("\0") if entry):
            (made.root / name).parent.mkdir(parents=True, exist_ok=True)
            if (ROOT / name).is_file():
                shutil.copy2(ROOT / name, made.root / name)
            else:
                (made.root / name).unlink(missing_ok=True)
        if made.git("status", "--porcelain"):
            made.commit("What is not committed yet")
    return made


def with_short(plan):
    """The plan with one more budget. It is the first one, but with so little time that no attempt can end in it."""
    first = {**tomllib.loads(plan)["profiles"]["standard"], "seconds": 1}
    plan = re.sub(r"(?s)\n\[profiles\.short\]\n.*?(?=\n\[|\Z)", "", plan)
    return plan + "\n[profiles.short]\n" + "".join(f"{key} = {json.dumps(value)}\n" for key, value in first.items())


#: A series with more attempts than this is about all 59 comparisons. To judge them again takes minutes.
FEW = 10


def freeze(made, name, requested, order=("standard",)):
    """A new series for the tool in a clone. It is frozen and committed before its first attempt, as always.

    The clone forgets every large series, because its report would judge all of their attempts. ``test_r12_elsewhere.py`` is about those.
    """
    for ledger in sorted((made.root / LEDGERS).glob("*.json")):
        if len(made.rows(ledger.stem)) > FEW:
            made.forget(ledger.stem)
    path = made.root / "parity" / "plan.toml"
    text = re.sub(r"(?m)^requested = .*\n", "", path.read_text())
    text = re.sub(r"(?m)^series = .*$", f"series = {json.dumps(name)}\nrequested = {json.dumps(list(requested))}", text)
    path.write_text(with_short(re.sub(r"(?m)^order = .*$", f"order = {json.dumps(list(order))}", text)))
    done = made.do(sys.executable, "parity/series.py", "freeze", name)
    assert done.status == 0, done
    return made.commit(f"Freeze the series {name}")


def publish(made, name):
    """Put what ran in a clone on record, as for the real series. The old tool had no inventory, so there the commit has to do."""
    done = made.candidate("collect", "--series", name, "--packs", LEDGERS)
    assert done.status == 0, done
    commit = made.commit(f"The attempts of the series {name}")
    if made.understands("publish"):
        done = made.candidate("publish", "--series", name, "--ledger-at", commit, "--packs-at", commit)
        assert done.status == 0, done
        made.commit(f"The inventory of the series {name}")
    return commit


def shared(factory, name, build):
    """Something that takes a while to build, once for all processes of a test run."""
    top = factory.getbasetemp().parent if os.environ.get("PYTEST_XDIST_WORKER") else factory.getbasetemp()
    folder, done = top / name, top / f"{name}.done"
    with (top / f"{name}.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not done.exists():
            shutil.rmtree(folder, ignore_errors=True)
            build(folder)
            done.touch()
    return folder


# ------------------------------------------------------- what a forger needs


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def seal(folder):
    """Make the seal of an attempt fit its files again."""
    files = sorted(p for p in folder.rglob("*") if p.is_file() and p != folder / "complete")
    (folder / "complete").write_text("".join(f"{sha256(p.read_bytes())}  {p.relative_to(folder).as_posix()}\n" for p in files))


def packed(pack, work, attempt):
    """Pack an attempt again with the files in the work folder. The answer is what a ledger says about the packed file."""
    data = io.BytesIO()
    with tarfile.open(pack) as old, tarfile.open(fileobj=data, mode="w:xz", format=tarfile.PAX_FORMAT, preset=6) as new:
        for member in old.getmembers():
            path = work / member.name
            content = path.read_bytes() if member.name.startswith("attempts/") else old.extractfile(member).read()
            entry = tarfile.TarInfo(member.name)
            entry.size, entry.mode = len(content), 0o644
            new.addfile(entry, io.BytesIO(content))
    pathlib.Path(pack).write_bytes(data.getvalue())
    return {"sha256": sha256(data.getvalue()), "bytes": len(data.getvalue())}


def blob(root, commit, path):
    return subprocess.run(["git", "cat-file", "blob", f"{commit}:{path}"], cwd=root, check=True, capture_output=True).stdout


def fit(folder):
    """Make everything around the evidence of an attempt fit it: the manifest, the log, the record and the seal."""
    inside = folder / "bundle"
    manifest, record = inside / "manifest.json", folder / "record.json"
    data = json.loads(manifest.read_text())
    data["files"] = {p.relative_to(inside).as_posix(): sha256(p.read_bytes()) for p in sorted(inside.rglob("*")) if p.is_file() and p != manifest}
    manifest.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    result, log = json.loads((inside / "result.json").read_text()), folder / "verify.log"
    log.write_text(re.sub(rf"(?m)^{result['verdict']}: .*$", lambda _: f"{result['verdict']}: {result['reason']}", log.read_text()))
    data = json.loads(record.read_text())
    data["run"]["manifest sha256"] = sha256(manifest.read_bytes())
    record.write_text(json.dumps(data, indent=1) + "\n")
    seal(folder)


def do_python(made, program):
    """What a few lines of Python print that use the modules of the benchmark in a clone."""
    done = made.do(sys.executable, "-c", f"import sys; sys.path.insert(0, 'parity'); {program}")
    assert done.status == 0, done
    return done.said
