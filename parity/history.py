"""Which attempts there have to be, whatever a ledger says.

A ledger is written from the attempts that somebody found. So it can never tell which ones are missing.
Three records can, and ``collect`` rewrites none of them:

* ``attempts/candidate/SERIES.launches`` gets a line before each attempt starts. Every line has the
  digest of the one before it. So a line that is changed or taken out leaves a trace.
* ``published/SERIES.json`` is the inventory of a series that was published: which comparisons were asked
  for, every attempt with its outcome and the digest of its packed file, and the commit that has these
  files. ``frozen.json`` has the digest of each inventory.
* The attempts in the work folder of this machine.

``gather`` puts all of them next to the ledger. An attempt that one of them knows cannot disappear: it is
in the ledger as it was, or the answer says what is wrong with it. Nothing here says what an attempt
shows. That is for judge.py, and which attempt counts is for candidate.py.

A series is closed once the tool has changed, or once the plan has gone on to a series with other limits,
contracts or programs. No attempt of today can belong to it. Its ledger then stays byte for byte as it was
published.
"""

from __future__ import annotations

import contextlib
import dataclasses
import fcntl
import io
import json
import os
import pathlib
import re
import secrets
import subprocess
import tarfile
from collections.abc import Iterable, Iterator, Mapping, Sequence

import judge
import series
from series import ROOT, TRIAL, sha256

from invexalign.bundle import load_json, read_json

HERE = pathlib.Path(__file__).resolve().parent


class HistoryError(ValueError):
    """A record of the past is missing or damaged, or something wants to change it."""


@dataclasses.dataclass(frozen=True)
class Places:
    """Where everything about the attempts is."""

    #: Attempts of this machine, their checks, and packed files that nobody has published yet.
    work: pathlib.Path = ROOT / ".tools" / "parity" / "candidate"
    #: Ledgers, launches, and the packed files of small series.
    ledgers: pathlib.Path = HERE / "attempts" / "candidate"
    published: pathlib.Path = HERE / "published"
    validated: pathlib.Path = HERE / "validated"
    pins: pathlib.Path = HERE / "frozen.json"
    #: The clone whose history has the published files.
    clone: pathlib.Path = ROOT

    def ledger(self, name: str) -> pathlib.Path:
        return self.ledgers / f"{name}.json"

    def launches(self, name: str) -> pathlib.Path:
        return self.ledgers / f"{name}.launches"

    def inventory(self, name: str) -> pathlib.Path:
        return self.published / f"{name}.json"

    @property
    def packs(self) -> tuple[pathlib.Path, pathlib.Path]:
        return self.ledgers, self.work / "packs"


USUAL = Places()


@dataclasses.dataclass
class Entry:
    """One attempt, as far as anybody knows about it."""

    attempt: str
    comparison: str
    budget: str
    #: What the ledger, the inventory and the launches say about it.
    row: Mapping | None = None
    published: Mapping | None = None
    launch: Mapping | None = None
    #: Its folder on this machine.
    folder: pathlib.Path | None = None
    problems: list[str] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class History:
    series: str
    frozen: Mapping
    #: The comparisons that somebody asked for before the first attempt.
    requested: list[str]
    #: No attempt of today can belong to it.
    closed: bool
    entries: dict[str, Entry]
    #: What is wrong with the records themselves.
    problems: list[str]
    inventory: Mapping | None = None
    ledger: Mapping | None = None
    #: Where this checkout has something else than an open series was frozen for.
    apart: list[str] = dataclasses.field(default_factory=list)

    def of(self, comparison: str) -> list[Entry]:
        return [entry for entry in self.entries.values() if entry.comparison == comparison]


# ----------------------------------------------------------------- the files


def table(path: pathlib.Path) -> dict:
    """One JSON file with one table. An entry that is there twice is an error."""
    data = load_json(path)
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} is not a table")
    return data


@contextlib.contextmanager
def _complete(path: pathlib.Path, data: bytes) -> Iterator[pathlib.Path]:
    """All of a new file, under a name of its own next to its place. That name is gone afterwards."""
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_name(f".{path.name}.{secrets.token_hex(8)}")
    try:
        with scratch.open("xb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        yield scratch
    finally:
        scratch.unlink(missing_ok=True)


def put(path: pathlib.Path, data: bytes) -> None:
    """Write a file so that a reader finds the old one or the new one, and never a part of it."""
    with _complete(path, data) as scratch:
        os.replace(scratch, path)


def create(path: pathlib.Path, data: bytes) -> None:
    """Write a file where there is none. A reader finds all of it or nothing.

    If the place is taken, the answer is FileExistsError, and whatever is there stays as it is. That holds however late
    it came there, because the file system itself refuses a second file of the same name. A renaming, as in ``put``,
    would replace it.
    """
    with _complete(path, data) as scratch:
        os.link(scratch, path)


@contextlib.contextmanager
def locked(path: pathlib.Path) -> Iterator[io.BufferedRandom]:
    """A file that nobody else writes at the same time."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        file.seek(0)
        yield file


# --------------------------------------------------------------- the launches

LAUNCH = {"attempt": str, "comparison": str, "budget": str, "commit": str, "frozen sha256": str, "after": str}


def launch(name: str, frozen: Mapping, entry: Mapping[str, str], places: Places = USUAL) -> None:
    """Write down that an attempt is about to start. This comes before its process, so nothing can start without a line.

    If the name is taken, the answer is FileExistsError, and nothing is written. Nobody can take a line back, so a second
    one with the same name would stay a contradiction for good.
    """
    with locked(places.launches(name)) as log:
        written = log.read()
        if json.dumps(entry["attempt"]).encode() in written:
            raise FileExistsError(f"{entry['attempt']} was started already")
        lines = written.splitlines()
        line = {**entry, "frozen sha256": series.digest(frozen), "after": sha256(lines[-1]) if lines else series.digest(frozen)}
        log.write(json.dumps(line).encode() + b"\n")
        log.flush()
        os.fsync(log.fileno())


def launches(name: str, frozen: Mapping, places: Places = USUAL) -> tuple[list[dict], list[str], list[str]]:
    """The attempts that were started, in their order, the digest of each line, and what is wrong with them."""
    path = places.launches(name)
    if not path.is_file():
        return [], [], []
    found, digests, problems, before = [], [], [], series.digest(frozen)
    for number, line in enumerate(path.read_bytes().splitlines(), 1):
        try:
            entry = read_json(line.decode(), f"line {number} of {path.name}")
            judge.shaped(entry, LAUNCH, f"line {number} of {path.name}")
        except ValueError as problem:
            problems.append(str(problem))
        else:
            if entry["after"] != before:
                problems.append(f"line {number} of {path.name} ({entry['attempt']}) does not follow from the one before it")
            found.append(entry)
        before = sha256(line)
        digests.append(before)
    return found, digests, problems


# -------------------------------------------------------------- the inventory

INVENTORY = {
    "schema": int, "series": str, "record": dict, "ledger": dict, "requested": list, "launches": (dict, type(None)), "packs": dict, "attempts": dict,
}  # fmt: skip
#: What the inventory keeps of an attempt. The ledger has to say the same, today and always.
KEPT = ("comparison", "budget", "state", "verdict", "commit", "pack")


def names(places: Places = USUAL) -> list[str]:
    """Every series that any record has a run of, published or not. So nobody can dislike its answers and go on to the next one without a word."""
    pinned = table(places.pins).get("published", {}) if places.pins.is_file() else {}
    files = [*places.published.glob("*.json"), *places.ledgers.glob("*.json"), *places.ledgers.glob("*.launches")]
    return sorted({*pinned, *(p.stem for p in files)})


def pin(name: str, places: Places = USUAL) -> str | None:
    """The digest of the inventory that a series was published with, if it was."""
    return table(places.pins).get("published", {}).get(name) if places.pins.is_file() else None


def inventory(name: str, places: Places = USUAL) -> dict | None:
    """What was published of a series, if anything was. It has to be the file whose digest is in frozen.json."""
    path, pinned = places.inventory(name), pin(name, places)
    if pinned is None and not path.is_file():
        return None
    if not path.is_file():
        raise HistoryError(f"published/{name}.json is gone, and {places.pins.name} says that there was one")
    if sha256(path.read_bytes()) != pinned:
        raise HistoryError(f"published/{name}.json is not the one that {places.pins.name} names. If publishing was cut off, do it again")
    found = table(path)
    judge.shaped(found, INVENTORY, f"published/{name}.json")
    if found["schema"] != 1 or found["series"] != name:
        raise HistoryError(f"published/{name}.json is not the inventory of the series {name}")
    return found


# ----------------------------------------------------------------- the ledger


def ledger(name: str, places: Places = USUAL) -> dict | None:
    """The ledger of a series, if there is one."""
    path = places.ledger(name)
    if not path.is_file():
        return None
    found = table(path)
    if found.get("schema") not in (1, 2) or found.get("series") != name or not isinstance(found.get("attempts"), list):
        raise HistoryError(f"{path.name} is not the ledger of the series {name}")
    return found


def kept(row: Mapping) -> dict:
    """What never changes about an attempt."""
    return {key: row[key] for key in KEPT if row.get(key) is not None}


def comparison_of(attempt: str) -> str:
    """The comparison in the name of an attempt: 20270101T000000Z-s000-gcc-m3 is about s000-gcc."""
    return judge.name_of(pathlib.PurePath(attempt))


def _entry(entries: dict[str, Entry], attempt: str, said: Mapping) -> Entry:
    return entries.setdefault(attempt, Entry(attempt, comparison_of(attempt), str(said.get("budget", ""))))


def gather(name: str, places: Places = USUAL) -> History:
    """Every attempt of a series that any record knows, and what does not fit together."""
    if name == TRIAL:
        frozen = series.now(TRIAL)
        entries = {p.name: Entry(p.name, judge.name_of(p), "", folder=p) for p in folders(TRIAL, places)}
        return History(name, frozen, [], False, entries, [])
    frozen, problems = series.frozen(name), []
    closed = series.closed(frozen)
    try:
        listed = inventory(name, places)
    except ValueError as problem:
        listed, problems = None, [str(problem)]
    entries: dict[str, Entry] = {}
    if listed:
        for attempt, said in listed["attempts"].items():
            _entry(entries, attempt, said).published = said
        record = series.path_of(name)
        if sha256(record.read_bytes()) != listed["record"]["sha256"]:
            problems.append(f"series/{name}.json is not the one that was published")
    started, digests, broken = launches(name, frozen, places)
    problems += broken
    for line in started:
        entry = _entry(entries, line["attempt"], line)
        if entry.launch is not None:
            entry.problems.append(f"{line['attempt']} was started twice")
        entry.launch = line
    if listed and (there := listed["launches"]) and (len(digests) < there["lines"] or digests[there["lines"] - 1] != there["last sha256"]):
        problems.append(f"{places.launches(name).name} does not begin with the {there['lines']} launches that were published")
    found, wrong = _rows(name, frozen, listed, entries, places, closed)
    problems += wrong
    for folder in folders(name, places):
        _entry(entries, folder.name, {}).folder = folder
    for path in sorted(places.ledgers.glob(f"*-{name}.tar.xz")):
        _entry(entries, path.name.removesuffix(".tar.xz"), {})  # Every other record of it can be gone.
    # A record of the first kind does not say who started what, or which comparisons were asked for. Then the inventory has to.
    logged = frozen["schema"] >= 2
    for entry in entries.values():
        problems_of(entry, frozen, logged, done=closed and (listed is not None or not logged), name=name)
    requested = list(frozen["requested"] if logged else listed["requested"] if listed else [])
    apart = [] if closed else series.differences(frozen, series.now(name))
    return History(name, frozen, requested, closed, dict(sorted(entries.items())), problems, listed, found, apart)


def _rows(name: str, frozen: Mapping, listed: Mapping | None, entries: dict[str, Entry], places: Places, closed: bool) -> tuple[Mapping | None, list[str]]:
    """Put the rows of the ledger to the other records. The answer is the ledger, if it can be read, and what is wrong with it."""
    path, problems = places.ledger(name), []
    try:
        found = ledger(name, places)
    except ValueError as problem:
        return None, [f"the ledger cannot be read: {problem}"]
    if found is None:
        return None, [f"there is no {path.name}, and {len(listed['attempts'])} attempts were published"] if listed and listed["attempts"] else []
    if found.get("frozen sha256") != series.digest(frozen):
        problems.append(f"{path.name} was written for another frozen record")
    if closed and listed and sha256(path.read_bytes()) != listed["ledger"]["sha256"]:
        problems.append(f"{path.name} is not the one that was published. The series is closed, so it never changes")
    for row in found["attempts"]:
        if not isinstance(row, dict) or not isinstance(row.get("attempt"), str):
            problems.append(f"{path.name} has a row without an attempt")
            continue
        entry = _entry(entries, row["attempt"], row)
        if entry.row is not None:
            entry.problems.append(f"{row['attempt']} is in {path.name} twice")
        entry.row = row
    return found, problems


def problems_of(entry: Entry, frozen: Mapping, logged: bool, done: bool, name: str) -> None:
    """Hold what the records say about one attempt against each other. Nothing can be added to a series that is done."""
    one, said = entry.attempt, entry.problems
    if not re.fullmatch(rf"\d{{8}}T\d{{6}}Z-.+-{re.escape(name)}", one):
        said.append(f"{one} does not have the name of an attempt of the series {name}")
    if entry.comparison not in series.entries(frozen):
        said.append(f"{one} is about {entry.comparison!r}, and there is no such comparison")
    if entry.row is None and entry.published is not None:
        said.append(f"{one} was published, and it is gone from the ledger")
    for record in (entry.row, entry.published, entry.launch):
        if record is not None and record.get("comparison") != entry.comparison:
            said.append(f"{one} is about {entry.comparison}, and a record says {record.get('comparison')}")
    if entry.row is not None and entry.published is not None and (other := series.differences(kept(entry.row), kept(entry.published))):
        said.append(f"{one} is not in the ledger as it was published: {', '.join(other)}")
    if entry.published is not None:
        return
    if done:
        said.append(f"{one} was never published, and the series {name} is closed")
    elif logged and entry.launch is None:
        said.append(f"{one} is not among the launches of the series, so nobody knows how it came about")
    elif logged and entry.launch is not None and entry.row is not None:
        for key in ("budget", "commit"):
            if entry.row.get(key) not in (None, entry.launch[key]):
                said.append(f"{one} was started with another {key} than its row in the ledger says")


def folders(name: str | None = None, places: Places = USUAL) -> list[pathlib.Path]:
    """The attempts on this machine in the order of their start, also those that were cut off."""
    folder = places.work / "attempts"
    there = sorted(p for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []
    return [p for p in there if name is None or p.name.endswith(f"-{name}")]


# ----------------------------------------------------------- the packed files


class Missing(HistoryError):
    """A packed file is not here."""


def blob(commit: str, path: str, clone: pathlib.Path) -> bytes | None:
    """A file of one commit, if this clone has it. The commit is a digest, so its files are what they were."""
    done = subprocess.run(["git", "cat-file", "blob", f"{commit}:{path}"], capture_output=True, cwd=clone)
    return done.stdout if done.returncode == 0 else None


def where(entry: Entry, listed: Mapping | None) -> tuple[str, str] | None:
    """The commit and the path at which a packed file was published."""
    if entry.published is None or listed is None or entry.published.get("pack") is None:
        return None
    place = listed["packs"]
    return place["commit"], str(pathlib.PurePosixPath(place["folder"]) / f"{entry.attempt}.tar.xz")


def packed(entry: Entry, listed: Mapping | None = None, places: Places = USUAL) -> bytes:
    """The packed file of an attempt, with exactly the digest and the length on record."""
    said = (entry.row or entry.published or {}).get("pack")
    if not said:
        raise Missing(f"there is no packed file of {entry.attempt}")
    for folder in places.packs:
        if (path := folder / f"{entry.attempt}.tar.xz").is_file():
            data, source = path.read_bytes(), str(path)
            break
    else:
        place = where(entry, listed)
        data = blob(*place, places.clone) if place else None
        if data is None:
            raise Missing(f"the packed file of {entry.attempt} is not here" + (f". Commit {place[0]} has it" if place else ""))
        source = f"commit {place[0]}" if place else ""
    if (sha256(data), len(data)) != (said["sha256"], said["bytes"]):
        raise HistoryError(f"the packed file of {entry.attempt} in {source} is not the one on record{_genuine(entry, listed, places)}")
    return data


def _genuine(entry: Entry, listed: Mapping | None, places: Places) -> str:
    """Where to get the file that was published, for somebody who has met another one. Nothing if that place has the other one, too."""
    if (place := where(entry, listed)) is None:
        return ""
    if (data := blob(*place, places.clone)) is None:
        return f". It was published in commit {place[0]}"
    return f". Commit {place[0]} has the genuine one" if sha256(data) == entry.published["pack"]["sha256"] else ""  # type: ignore[index]


def fetch(history: History, places: Places = USUAL, remote: str = "origin", only: Iterable[str] | None = None) -> list[str]:
    """Bring the commit with the packed files here, if this clone does not have it. The answer says what cannot be had.

    ``only`` names the attempts that somebody needs. Then nothing is said about the others.
    """
    listed = history.inventory
    missing = []
    for entry in history.entries.values() if only is None else [history.entries[one] for one in only]:
        try:
            packed(entry, listed, places)
        except Missing:
            if where(entry, listed):
                missing.append(entry)
        except HistoryError:
            continue  # A changed file is for the check to report. Nothing here replaces it.
    if not missing or listed is None:
        return []
    place = listed["packs"]
    done = subprocess.run(["git", "fetch", "--quiet", remote, place.get("branch") or place["commit"]], capture_output=True, text=True, cwd=places.clone)
    left = [entry for entry in missing if blob(*(where(entry, listed) or ("", "")), places.clone) is None]
    why = f": {done.stderr.strip().splitlines()[-1]}" if done.returncode and done.stderr.strip() else ""
    return [f"the packed file of {entry.attempt} cannot be had from {place.get('branch') or place['commit']}{why}" for entry in left]


def members(data: bytes, attempt: str) -> dict[str, bytes]:
    """The files in a packed attempt. It holds the attempt and one check of it, as plain files, and nothing else."""
    found = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as contents:
        for member in contents:
            path = pathlib.PurePosixPath(member.name)
            fits = member.isfile() and path.parts[:2] in (("attempts", attempt), ("checks", attempt)) and ".." not in path.parts and len(path.parts) > 2
            if not fits or member.name in found:
                raise HistoryError(f"the packed file of {attempt} has something that does not belong there: {member.name}")
            found[member.name] = contents.extractfile(member).read()  # type: ignore[union-attr]
    return found


def unpack(data: bytes, attempt: str, work: pathlib.Path) -> pathlib.Path:
    """Put a packed attempt into a work folder.

    The check in the packed file is there to be read. It stays packed, because the judge makes its own.
    """
    for name, content in members(data, attempt).items():
        if name.startswith("attempts/"):
            path = work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
    folder = work / "attempts" / attempt
    if not folder.is_dir():
        raise HistoryError(f"the packed file of {attempt} does not have the attempt")
    return folder


def same(folder: pathlib.Path, data: bytes) -> bool:
    """Whether a folder on this machine is, byte for byte, the attempt in a packed file."""
    there = {name: sha256(content) for name, content in members(data, folder.name).items() if name.startswith("attempts/")}
    here = {f"attempts/{folder.name}/{p.relative_to(folder).as_posix()}": sha256(p.read_bytes()) for p in folder.rglob("*") if p.is_file()}
    return there == here


def pack(attempt: pathlib.Path, check: pathlib.Path | None, work: pathlib.Path) -> bytes:
    """An attempt and a check of it as one file. The same files give the same bytes."""
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:xz", format=tarfile.PAX_FORMAT, preset=6) as out:
        for path in sorted(p for folder in (attempt, check) if folder for p in folder.rglob("*") if p.is_file()):
            entry = tarfile.TarInfo(path.relative_to(work).as_posix())
            entry.size, entry.mode = path.stat().st_size, 0o644
            with path.open("rb") as content:
                out.addfile(entry, content)
    return data.getvalue()


# ----------------------------------------------------------------- publishing


def _pinned(name: str, places: Places) -> dict | None:
    """The inventory that the pin names. If something stopped an earlier ``publish`` halfway, the file is a new one, and the last commit has this."""
    path, pinned = places.inventory(name), pin(name, places)
    if pinned is None:
        return None
    here = path.read_bytes() if path.is_file() else b""
    for data in (here, blob("HEAD", path.resolve().relative_to(places.clone.resolve()).as_posix(), places.clone) or b""):
        if sha256(data) == pinned:
            return read_json(data.decode(), path.name)
    raise HistoryError(f"neither published/{name}.json nor the one in the last commit is the one that {places.pins.name} names")


def publish(name: str, ledger_at: str, packs_at: str, folder: str, branch: str | None, requested: Sequence[str] = (), places: Places = USUAL) -> dict:
    """Write the inventory of a series from commits that have its ledger and its packed files, and pin it.

    From then on an attempt that is gone, or that changed, is noticed. An older inventory of the same series
    has to be part of the new one.
    """
    frozen = series.frozen(name)
    record, path = series.path_of(name), places.ledger(name)
    files = {}
    for what, file in (("record", record), ("ledger", path)):
        inside = file.resolve().relative_to(places.clone.resolve()).as_posix()
        data = blob(ledger_at, inside, places.clone)
        if data is None:
            raise HistoryError(f"commit {ledger_at} has no {inside}")
        if data != file.read_bytes():
            raise HistoryError(f"{inside} is not the one in commit {ledger_at}")
        files[what] = {"commit": ledger_at, "path": inside, "sha256": sha256(data)}
    found = ledger(name, places)
    assert found is not None
    started, digests, broken = launches(name, frozen, places)
    if broken:
        raise HistoryError(broken[0])
    attempts = {row["attempt"]: kept(row) for row in found["attempts"]}
    if len(attempts) < len(found["attempts"]):
        raise HistoryError(f"{path.name} has an attempt twice")
    if lost := [line["attempt"] for line in started if line["attempt"] not in attempts]:
        raise HistoryError(f"{lost[0]} was started, and the ledger does not have it")
    place = {"commit": packs_at, "folder": folder, "branch": branch}
    for attempt, said in attempts.items():
        if "pack" in said:
            data = blob(packs_at, str(pathlib.PurePosixPath(folder) / f"{attempt}.tar.xz"), places.clone)
            if data is None or (sha256(data), len(data)) != (said["pack"]["sha256"], said["pack"]["bytes"]):
                raise HistoryError(f"commit {packs_at} does not have the packed file of {attempt} that is on record")
    if (before := _pinned(name, places)) and (gone := series.differences({k: attempts.get(k) for k in before["attempts"]}, before["attempts"])):
        raise HistoryError(f"the series was published with something else: {gone[0]}")
    new = {
        "schema": 1,
        "series": name,
        "record": files["record"],
        "ledger": files["ledger"],
        "requested": list(frozen["requested"] if frozen["schema"] >= 2 else requested),
        "launches": {"lines": len(digests), "last sha256": digests[-1]} if digests else None,
        "packs": place,
        "attempts": attempts,
    }
    if not new["requested"]:
        raise HistoryError(f"the record of the series {name} does not say which comparisons were asked for")
    data = (json.dumps(new, indent=1) + "\n").encode()
    pins = table(places.pins) if places.pins.is_file() else {}
    put(places.inventory(name), data)
    put(places.pins, (json.dumps({**pins, "published": {**pins.get("published", {}), name: sha256(data)}}, indent=1) + "\n").encode())
    return new
