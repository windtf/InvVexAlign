"""Attempts that look right and show nothing (R4 of the review of PRs 1 to 4).

Every test takes a genuine attempt and changes one thing. Then it makes everything else fit: the
digests in the evidence, the numbers in the logs, the record and the seal. So only the thing itself
can give the forgery away. The genuine attempt goes through the same hands, and has to count.

``make review FINDING=R4`` runs these tests on the old runner, too. There, the checks of the evidence
were logs in the folder of the attempt, so a forger writes them as well.
"""

import json
import pathlib
import re
import shutil
import tomllib

import candidate
import pytest

import cases
from invexalign import bundle

CASE = "sum1d-gcc"
OLD = not hasattr(candidate, "decided")


def attempt(name, work):
    """A genuine attempt, by the runner that is there."""
    if OLD:
        return candidate.attempt(name, candidate.budgets()[0], "trial", work, say=lambda _: None)
    return candidate.attempt(name, "standard", candidate.chosen("trial"), candidate.Places(work=work), say=lambda _: None)


def settled(name, work):
    """Whether ``run --pending`` would leave out this case, and why it would not."""
    if OLD:
        return name in candidate.settled("trial", work), ""
    found = candidate.decided([name], candidate.chosen("trial"), candidate.Places(work=work))[name]
    return found["counts"] is not None, found["why"]


class Forger:
    """Changes an attempt, and makes the rest of it fit."""

    def __init__(self, folder):
        self.folder, self.bundle = folder, folder / "bundle"

    def edit(self, name, change):
        path = self.folder / name
        data = json.loads(path.read_text())
        change(data)
        path.write_text(json.dumps(data, indent=1) + "\n")

    def record(self, change):
        self.edit("record.json", change)

    def run(self, change):
        """Change what the record says about the process that looked for the proof."""
        self.record(lambda record: change(record["steps"]["verify"] if "steps" in record else record["run"]))

    def fit(self):
        manifest, digest = self.bundle / "manifest.json", None
        if manifest.is_file():
            files = [p for p in sorted(self.bundle.rglob("*")) if p.is_file() and p != manifest]
            self.edit("bundle/manifest.json", lambda m: m.update(files={p.relative_to(self.bundle).as_posix(): bundle.digest(p) for p in files}))
            digest = bundle.digest(manifest)
        result = json.loads((self.bundle / "result.json").read_text())
        log = self.folder / "verify.log"
        log.write_text(re.sub(r"(?m)^EQUIVALENT: .*$", f"EQUIVALENT: {result['reason']}", log.read_text()))
        number = sum(result["counters"]["obligations"].values())
        for path in self.folder.glob("recheck *.log"):
            path.write_text(re.sub(r"\d+ of \d+ saved queries", f"{number} of {number} saved queries", path.read_text()))

        def digests(record):
            for step in record.get("steps", {}).values():
                step["bundle afterwards"] = digest
            if "run" in record:
                record["run"]["manifest sha256"] = digest

        self.record(digests)
        seal = self.folder / candidate.SEAL if OLD else self.folder / "complete"
        seal.unlink()
        files = [p for p in sorted(self.folder.rglob("*")) if p.is_file()]
        seal.write_text("".join(f"{bundle.digest(p)}  {p.relative_to(self.folder).as_posix()}\n" for p in files))


@pytest.fixture(scope="module")
def genuine(tmp_path_factory):
    work = tmp_path_factory.mktemp("candidate")
    attempt(CASE, work)
    return work


@pytest.fixture
def copy(genuine, tmp_path):
    """A work folder with a copy of the genuine attempt, for a forger."""
    shutil.copytree(genuine / "attempts", tmp_path / "attempts")
    (folder,) = (tmp_path / "attempts").iterdir()
    return tmp_path, Forger(folder)


def test_the_genuine_attempt_counts(copy):
    work, forger = copy
    forger.fit()
    assert settled(CASE, work) == (True, "")


# ---------------------------------------------------------------- what to change


def without_manifest(forger):
    (forger.bundle / "manifest.json").unlink()


def _claims(forger, number):
    def change(result):
        result["counters"].update({"obligations": {"entry": number} if number else {}, "obligations that hold": number})
        result["reason"] = f"all {number} obligations hold"

    forger.edit("bundle/result.json", change)


def without_obligations(forger, claimed=0):
    for path in (forger.bundle / "obligations").glob("*.smt2"):
        path.unlink()
    forger.edit("bundle/obligations/index.json", lambda index: index.update(obligations=[]))
    _claims(forger, claimed)


def with_made_up_numbers(forger):
    without_obligations(forger, claimed=62)


def with_questions_about_nothing(forger):
    """As many questions as before, with their names, and each gets the right answer. Only they ask nothing."""

    def change(index):
        for row in index["obligations"]:
            path = forger.bundle / "obligations" / row["file"]
            path.write_text("(set-logic QF_ABV)\n(assert {})\n(check-sat)\n".format("true" if row["expected"] == "sat" else "false"))
            row.update({"sha256": bundle.digest(path), "logic": "QF_ABV"})

    forger.edit("bundle/obligations/index.json", change)


def without_the_claim(forger):
    forger.edit("bundle/result.json", lambda result: result["claims"].pop(0))


def with_an_open_claim(forger):
    forger.edit("bundle/result.json", lambda result: result["claims"][0].update(status="not proved"))


def with_help(forger):
    forger.record(lambda record: record.get("comparison", record).update(assistance="assisted"))


def with_another_solver(forger):
    forger.record(lambda record: record["solver"].update(sha256="0" * 64))


def with_another_version_of_the_solver(forger):
    forger.edit("bundle/obligations/index.json", lambda index: index["solver"].update(version="0.10.0"))
    forger.edit("bundle/result.json", lambda result: result["versions"].update(bitwuzla="0.10.0"))


def _option(forger, name, value):
    def change(run):
        for command in (run["command"], run.get("process", [])):
            if command:
                command[command.index(name) + 1] = value

    forger.run(change)


def with_another_command(forger):
    """The questions had ten times as long, and everything says so."""
    _option(forger, "--timeout", "600")
    forger.edit("bundle/obligations/index.json", lambda index: index["budget"].update(timeout_ms=600_000))


def with_another_budget(forger):
    forger.run(lambda run: run.update({"limit seconds": 90_000}))


def with_another_contract(forger):
    forger.record(lambda record: record.get("comparison", record)["contract"].update(sha256="0" * 64))


def with_an_older_tool(forger):
    forger.record(lambda record: record.get("tool", record.get("candidate")).update({"source sha256": "0" * 64}))


#: What a forger changes, and what the judge says about it.
FORGED = {
    "no manifest": (without_manifest, "the evidence has no manifest"),
    "no obligation": (without_obligations, "the check without packages says: the obligation entry-contract is missing"),
    "made-up numbers": (with_made_up_numbers, "the check without packages says: the obligation entry-contract is missing"),
    "questions about nothing": (with_questions_about_nothing, "is not the query that the graph and invariants call for"),
    "a claim left out": (without_the_claim, "the claims in result.json are not the ones that follow from the answers in the index"),
    "a claim that is open": (with_an_open_claim, "the claims in result.json are not the ones that follow from the answers in the index"),
    "help with the search": (with_help, "the comparison is not the one that was frozen: assistance"),
    "another solver": (with_another_solver, "the solver is not the one that was frozen: sha256"),
    "another version of the solver": (with_another_version_of_the_solver, "the evidence names another solver"),
    "another command": (with_another_command, "the command is not the one that was frozen"),
    "another budget": (with_another_budget, "the run had another time limit than its budget"),
    "another contract": (with_another_contract, "the comparison is not the one that was frozen: contract / sha256"),
    "an older tool": (with_an_older_tool, "the tool is not the one that was frozen: source sha256"),
}


@pytest.mark.parametrize("name", FORGED)
def test_a_forged_attempt_settles_nothing(copy, name):
    work, forger = copy
    change, words = FORGED[name]
    change(forger)
    forger.fit()
    counts, why = settled(CASE, work)
    assert not counts, f"{CASE} counts as settled, although its attempt has {name}"
    assert OLD or (why.startswith("invalid_evidence: ") and words in why)


def test_the_record_of_the_review_settles_nothing(tmp_path):
    """The programs of s000-gcc with the right hashes, a verdict, two logs, and nothing else. It even says that it was assisted."""
    name = "s000-gcc"
    wanted = tomllib.loads((cases.CASES / f"{name}.toml").read_text())
    folder = tmp_path / "attempts" / f"20261229T000000Z-{name}-trial"
    (folder / "bundle" / "functions").mkdir(parents=True)
    (folder / "bundle" / "case.json").write_text(json.dumps(wanted))
    for side in ("left", "right"):
        shutil.copyfile(cases.CASES / pathlib.Path(wanted[side]["binary"]), folder / "bundle" / "functions" / f"{side}.bin")
    result = {"verdict": "EQUIVALENT", "contract profile": "historical", "reason": "all fine", "claims": [], "counters": {"obligations": {}}}
    (folder / "bundle" / "result.json").write_text(json.dumps(result))
    steps = {title: {"exit status": 0, "bundle afterwards": None} for title in ("verify", "recheck without packages", "recheck from the programs")}
    steps["verify"] |= {"command": ["python", "-m", "invexalign.cli", "verify"], "stopped at the limit": False}
    for title in steps:
        said = "EQUIVALENT: all fine" if title == "verify" else "ACCEPTED: EQUIVALENT, 0 of 0 saved queries\nlifted again and gave the same semantics"
        (folder / f"{title}.log").write_text(said)
    source = candidate.source_digest() if OLD else candidate.series.source_digest()
    record = {"case": name, "variant": None, "profile": "historical", "assistance": "assisted", "candidate": {"source sha256": source}, "steps": steps}
    (folder / "record.json").write_text(json.dumps(record))
    files = [p for p in sorted(folder.rglob("*")) if p.is_file()]
    (folder / "complete").write_text("".join(f"{bundle.digest(p)}  {p.relative_to(folder).as_posix()}\n" for p in files))
    counts, why = settled(name, tmp_path)
    assert not counts, "a case without a single obligation counts as settled"
    assert OLD or why.startswith("invalid_evidence: the record does not say: ")
