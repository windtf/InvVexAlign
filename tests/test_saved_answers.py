"""B of the third review: an answer that somebody saved is no reason to give credit, and none to skip a run.

``parity/validated/SERIES-RULES.json`` keeps what a check by today's rules has found about each run. The reviewed code compared the
digests in it with the packed file, and then believed the answer that stood beside them. So whoever edited that answer gave a run
that was out of time the credit of a proof, and the next ``run --pending`` left the comparison out.

Every series here was frozen, run, collected and published in a throwaway clone, by the commands that a user types. A test changes the
record of the checks in a clone of its own, and commits the change there, so that no uncommitted file decides anything. Then one
consumer looks at it, as the first command in that clone. After that the original record comes back, and the consumer looks again.
The same consumer in an untouched clone is the control. B1 to B5 are rows of the review. Nothing from here goes into a score.
"""

import dataclasses
import functools
import json
import shutil
import sys

import disposable
import pytest
from disposable import LEDGERS, LOCAL, ROOT, clone
from records import digest
from test_r12 import CHANGES, DIFFERENCE, PROOF, answers, build, commands, empty, named

pytest_plugins = ["telling"]

#: The reviewer's own script, byte for byte.
SCRIPT, SHA256 = ROOT / "tests" / "witness" / "check_saved_evidence.py", "9607bc737942a0b16cbee0c649203dabdda405c62783e6b50877f65dd744f7f3"
#: What decides about a run, and stays as it is while the record of the checks changes.
KEPT = {
    "source": "src",
    "plan": "parity/plan.toml",
    "frozen series": "parity/series/{}.json",
    "pins": "parity/frozen.json",
    "inventory": "parity/published/{}.json",
    "ledger": f"{LEDGERS}/{{}}.json",
    "launches": f"{LEDGERS}/{{}}.launches",
    "rules of the judge": "parity/judge.py",
    "rules of the series": "parity/series.py",
    "rules of the history": "parity/history.py",
    "rules of the decision": "parity/candidate.py",
}
EXPECTED = "the consumer selects and starts exactly what it does with the original record"
NOTHING = "no credit for this comparison, which stays pending"
CONTROL = "the same consumer in an untouched clone"


# ------------------------------------------------------------- the three series


def unanswered(folder):
    """The control of the second review: one comparison, whose only run has a limit of one second. It proves nothing."""
    made = clone(ROOT, folder)
    disposable.freeze(made, "unanswered", [PROOF], ["short"])
    ran = made.candidate("run", PROOF)
    assert ran.status == 1 and "timed_out" in ran.said, ran
    disposable.publish(made, "unanswered")


def doubtful(folder):
    """A run that says EQUIVALENT, and whose evidence is the proof without an alignment from the second review. Every digest around it fits."""
    made = clone(ROOT, folder)
    disposable.freeze(made, "doubtful", [PROOF])
    ran = made.candidate("run", PROOF)
    assert ran.status == 0, ran
    [one] = made.local()
    empty(made.root / LOCAL / one)
    disposable.fit(made.root / LOCAL / one)
    shutil.copytree(folder, folder.with_name("doubtful-before-it-was-collected"), symlinks=True)
    disposable.publish(made, "doubtful")
    assert made.rows("doubtful")[one]["verdict"] == "EQUIVALENT"


SERIES = {"control": build, "unanswered": unanswered, "doubtful": doubtful}


@pytest.fixture(scope="session")
def origin(tmp_path_factory):
    """The clone in which a series ran and was published."""
    return lambda series: disposable.shared(tmp_path_factory, series, SERIES[series])


@pytest.fixture
def another(origin, tmp_path):
    """New clones of it, with everything that was committed and an empty work folder."""
    made = []

    def give(series, *options, of=None):
        made.append(clone(of or origin(series), tmp_path / f"clone-{len(made)}", *options))
        assert made[-1].local() == []
        return made[-1]

    yield give
    for one in made:
        one.gone()


# --------------------------------------------------------------- the consumers


@dataclasses.dataclass(frozen=True)
class Saw:
    """What a consumer made of one comparison."""

    did: disposable.Did
    #: The run that it goes by, if any.
    selected: str | None
    #: The comparison is not settled for it, so it asks for a run or starts one.
    pending: bool
    #: What it says about each run.
    says: dict = dataclasses.field(default_factory=dict)
    launched: tuple = ()

    def shown(self):
        return {"selected": self.selected, "pending": self.pending, "launched": list(self.launched), "says": self.says}


def _rows(rows):
    """What was said about each run, but for the day of an earlier check."""
    return {row["attempt"]: {key: value for key, value in row.items() if key != "checked"} for row in rows}


def shared(made, series, comparison):
    """``candidate.standing``, which every other consumer asks."""
    code = f"import candidate, json; found = candidate.standing({series!r}); print(json.dumps([found['decisions'], found['attempts']]))"
    done = made.do(sys.executable, "-c", f"import sys; sys.path.insert(0, 'parity'); {code}")
    assert done.status == 0, done
    decisions, rows = json.loads(done.lines[-1])
    selected = decisions[comparison]["counts"]
    return Saw(done, selected, selected is None, _rows(rows))


def reported(made, series, comparison, *make):
    """``report.py`` in a checkout without the old page and the old data, so that nothing old can pass for its result."""
    page, data = made.root / "docs" / "parity.md", made.root / "parity" / "report.json"
    page.unlink()
    data.unlink()
    done = made.make("parity-report") if make else made.do(sys.executable, "parity/report.py")
    found, text = json.loads(data.read_text()), page.read_text()
    assert found["now"]["series"] == series and f"The series is `{series}`" in text, "the report is about another series"
    rows = {row["id"]: row["now"] for row in found["rows"]} | found["variants"]
    [selected] = [run["attempt"] for run in found["runs"] if run["comparison"] == comparison and run["counts"]] or [None]
    # The table for all comparisons, the list of the runs and the line on the terminal have to say the same.
    assert bool(rows[comparison].get("counts")) == (selected is not None)
    for run in found["runs"]:
        [line] = [line for line in text.splitlines() if line.startswith(f"| `{run['attempt']}` |")]
        assert line.endswith("| yes |") == run["counts"] == (f"report: {run['attempt']} counts: " in done.said), line
    return Saw(done, selected, selected is None, {**_rows(found["runs"]), "pages": _pages(found, text)})


def _pages(found, text):
    """What both files say about the comparisons, apart from what they say about wrong records and about who checked them when."""
    gone = {"problems": None, "checked by": None}
    kept = {**found, "now": {**found["now"], **gone}, "archive": [{**one, **gone} for one in found["archive"]], "runs": _rows(found["runs"])}
    lines = [line for line in text.splitlines() if line and "**Something is wrong with" not in line]
    return {"docs/parity.md": disposable.sha256("\n".join(lines).encode()), "parity/report.json": disposable.sha256(json.dumps(kept).encode())}


def _settled(done, comparison):
    """The run that a plan says it goes by."""
    words = f"candidate: {comparison} is settled by "
    return next((line.removeprefix(words) for line in done.lines if line.startswith(words)), None)


def planned(made, series, comparison, *more):
    """``run --pending --dry-run``."""
    done = made.candidate("run", *named(comparison), "--series", series, "--pending", "--dry-run", *more)
    return Saw(done, _settled(done, comparison), f"candidate: {comparison} would run" in done.lines)


def started(made, series, comparison, *more):
    """``run --pending`` itself. It is stopped right before the first start of the verifier, which is on the list of its commands."""
    done = made.spied("run", *named(comparison), "--series", series, "--pending", *more, stop="starting verify")
    launched = tuple(" ".join(command[2:5]) for command in done.started if "verify" in command)
    return Saw(done, _settled(done, comparison), bool(launched), launched=launched)


def audited(made, series, comparison, *make):
    """``check``, which judges every run on record afresh."""
    done = made.make("parity-recheck", f"SERIES={series}") if make else made.candidate("check", "--series", series)
    settled = next((line for line in done.lines if "comparisons are settled" in line), "")
    return Saw(done, None, True, {"settled": settled.partition(", and there are")[0]})


CONSUMERS = {
    "the decision that all share": shared,
    "the report": reported,
    "the plan of the next runs": planned,
    "the start of the next run": started,
    "the audit": audited,
}
#: The same by the names that a user types. ``make parity-paper`` speaks of all 59 comparisons, and the others of the series.
MADE = {
    "make parity-report": lambda made, series, comparison: reported(made, series, comparison, "make"),
    "make parity-paper ARGS=--dry-run": lambda made, series, comparison: paper(made, series, comparison),
    "make parity-case ARGS=--pending": lambda made, series, comparison: case(made, series, comparison),
    "make parity-recheck": lambda made, series, comparison: audited(made, series, comparison, "make"),
}


def paper(made, series, comparison):
    done = made.make("parity-paper", f"SERIES={series}", "ARGS=--dry-run")
    would = [line for line in done.lines if line.endswith(" would run")]
    assert len(would) == 59 - (_settled(done, comparison) is not None), done
    return Saw(done, _settled(done, comparison), f"candidate: {comparison} would run" in would)


def case(made, series, comparison):
    """This one runs to its end, because a limit of one second is all that the series has."""
    before = set(made.rows(series)) | set(made.local())
    done = made.make("parity-case", f"CASE={comparison}", f"SERIES={series}", "ARGS=--pending")
    return Saw(done, _settled(done, comparison), bool(new := sorted(set(made.local()) - before)), launched=tuple(one.partition("-")[2] for one in new))


# ----------------------------------------------------------------- the changes


def record_of(made, series):
    """The record of the checks of a series by the rules of this clone."""
    [path] = (made.root / "parity" / "validated").glob(f"{series}-*.json")
    return path


def identity(made, series):
    """What the review wants left alone, by the names that git has for its contents."""
    paths = {what: path.format(series) for what, path in KEPT.items()}
    names = made.git("rev-parse", *(f"HEAD:{path}" for path in paths.values())).splitlines()
    packs = {name: digest(made.root / LEDGERS / name) for name in sorted(made.packs()) if name.endswith(f"-{series}.tar.xz")}
    return {**dict(zip(paths, names, strict=True)), "packed files": packs}


@pytest.fixture
def genuine(origin):
    """What a check has found about the proof of ``control``. It is a plausible answer for another run as well."""
    made = disposable.Clone(origin("control"))
    return json.loads(record_of(made, "control").read_text())["attempts"][answers(made, "control", PROOF)[1]]


@functools.cache
def _intact(series, comparison, consumer, folder, scratch):
    made = clone(folder, scratch / f"intact-{len(list(scratch.iterdir()))}")
    try:
        return {**CONSUMERS, **MADE}[consumer](made, series, comparison)
    finally:
        made.gone()


@pytest.fixture(scope="session")
def intact(origin, tmp_path_factory):
    """What a consumer does in an untouched clone. Every process of the test run finds that out once."""
    scratch = tmp_path_factory.mktemp("intact")
    return lambda series, comparison, consumer: _intact(series, comparison, consumer, origin(series), scratch)


def held(tell, another, intact, row, series, comparison, consumer, change, field, *, same=True, audit=1, more=()):
    """A consumer meets the changed record as the first command in a clone, and the original one after that.

    ``change`` edits the table of the runs in the record, and says what it did. ``field`` is what the audit has to name about which runs.
    Unless ``same`` is false, what the consumer selects, starts and says has to be the same as with the original record.
    """
    usual, use = intact(series, comparison, consumer), {**CONSUMERS, **MADE}[consumer]
    made = another(series)
    path, before = record_of(made, series), identity(made, series)
    original = path.read_bytes()
    data = json.loads(original)
    changed = {"file": f"parity/validated/{path.name}", "digest before": digest(path), **change(data, data["attempts"])}
    path.write_text(json.dumps(data, indent=1) + "\n")
    first = made.git("rev-parse", "HEAD")
    commit = made.commit("Somebody edited a saved answer")
    files, after = made.git("diff", "--name-only", first, commit).splitlines(), identity(made, series)
    seen = use(made, series, comparison)
    made.start_over()
    path.write_bytes(original)
    made.commit("The original answer")
    restored = use(made, series, comparison)
    tell(row=row, changed={**changed, "digest after": disposable.sha256((json.dumps(data, indent=1) + "\n").encode())}, fixed=before)
    tell(
        reached={"series": series, "comparison": comparison, "consumer": consumer, "files in the commit": files},
        control=CONTROL,
    )
    tell(
        command=seen.did.command,
        exit_status=seen.did.status,
        said=seen.did.lines,
        expected=EXPECTED if same else NOTHING,
    )
    tell(selected={"intact": usual.selected, "changed": seen.selected, "restored": restored.selected})
    tell(launched={"intact": list(usual.launched), "changed": list(seen.launched), "restored": list(restored.launched)})
    tell(exit_statuses={"intact": usual.did.status, "changed": seen.did.status, "restored": restored.did.status}, **dict(more))
    assert files == [changed["file"]] and after == before, "something else has changed"
    assert (restored.selected, restored.pending, restored.launched, restored.did.status) == (usual.selected, usual.pending, usual.launched, usual.did.status)
    if use is audited or consumer == "make parity-recheck":
        lines = [line for line in seen.did.lines if line.startswith("candidate: ")]
        assert seen.did.status == audit or (consumer in MADE and seen.did.status), seen.did.said
        for attempt, words in field(data["attempts"]):
            assert any(attempt in line and all(word in line for word in words) for line in lines), f"{attempt} {words}: {seen.did.said}"
        assert seen.says["settled"] == usual.says["settled"] or not same, seen.did.said
        return seen
    if same:
        assert (seen.selected, seen.pending, seen.launched) == (usual.selected, usual.pending, usual.launched), seen.did.said
        assert seen.says == usual.says, "it repeats something from the changed record"
    else:
        assert seen.selected is None and seen.pending, seen.did.said
    return seen


def everything(consumers):
    return pytest.mark.parametrize("consumer", list(consumers))


# -------------------------------------------------------------------------- B1


@everything({**CONSUMERS, **MADE})
def test_b1_a_run_that_was_out_of_time_gets_no_credit(tell, another, intact, genuine, consumer):
    """The table in the review. Only the saved answer changes, from a timeout to a plausible automatic proof."""
    seen = {}

    def change(data, rows):
        [seen["run"]] = rows
        was, rows[seen["run"]]["answer"] = rows[seen["run"]]["answer"], dict(genuine["answer"])
        return {"about": seen["run"], "field": "answer", "was": was, "is": genuine["answer"]}

    held(tell, another, intact, "B1", "unanswered", PROOF, consumer, change, lambda rows: [(one, ["timed_out", "EQUIVALENT"]) for one in rows])
    usual = intact("unanswered", PROOF, consumer)
    if consumer in ("the audit", "make parity-recheck"):
        assert usual.did.status == 0 and "0 proofs" in usual.did.said, usual.did.said
    else:
        assert usual.selected is None and usual.pending


def test_b1_the_retry_really_runs(tell, another, genuine):
    """Nothing is stopped here. With the changed record the next run starts, ends after its second and gets a name of its own."""
    made = another("unanswered")
    path = record_of(made, "unanswered")
    data = json.loads(path.read_text())
    [old] = data["attempts"]
    data["attempts"][old]["answer"] = dict(genuine["answer"])
    path.write_text(json.dumps(data, indent=1) + "\n")
    made.commit("Somebody edited a saved answer")
    done = made.spied("run", PROOF, "--series", "unanswered", "--pending")
    verified = [" ".join(command[2:5]) for command in done.started if "verify" in command]
    new = made.local()
    tell(row="B1", changed={"file": f"parity/validated/{path.name}", "about": old, "field": "answer"}, fixed=identity(made, "unanswered"), **commands(done))
    tell(
        launched=verified,
        reached={"new run": new},
        control="test_b1_a_run_that_was_out_of_time_gets_no_credit",
        expected="one new run, which is out of time as well",
    )
    assert len(verified) == len(new) == 1 and new != [old], done.said
    launches = [json.loads(line)["attempt"] for line in made.ledger("unanswered").with_suffix(".launches").read_text().splitlines()]
    assert launches == [old, *new] and done.status == 1, done.said


# -------------------------------------------------------------------------- B2


def more_claims(row):
    row["answer"]["claims"] = [*row["answer"]["claims"], "no data race"]
    return "answer / claims", "claims"


def more_discharged(row):
    for said in row["checks"].values():
        said["discharged"] += 1000
    return "checks / from the programs / discharged and checks / without packages / discharged", "discharged"


def more_obligations(row):
    row["answer"]["obligations"] += 1000
    return "answer / obligations", "obligations"


@everything(CONSUMERS)
@pytest.mark.parametrize("inflate", [more_claims, more_discharged, more_obligations], ids=lambda change: change.__name__.replace("_", " "))
def test_b2_a_proof_is_worth_only_what_it_shows(tell, another, intact, origin, inflate, consumer):
    """The verdict is right, and one number or claim beside it is not. The proof keeps its credit, and nobody repeats the invention."""
    proof = answers(disposable.Clone(origin("control")), "control", PROOF)[1]
    names = {}

    def change(data, rows):
        was = json.loads(json.dumps(rows[proof]))
        field, names["it"] = inflate(rows[proof])
        return {"about": proof, "field": field, "was": was["answer"] if "answer" in field else was["checks"], "is": rows[proof]}

    seen = held(tell, another, intact, "B2", "control", PROOF, consumer, change, lambda rows: [(proof, [names["it"]])])
    if consumer != "the audit":
        assert seen.selected == proof and not seen.pending


# -------------------------------------------------------------------------- B3


@everything(CONSUMERS)
def test_b3_a_verdict_whose_check_failed_gets_no_credit(tell, another, intact, genuine, consumer):
    """The run says EQUIVALENT, the ledger says it, and so does the edited record. Only the independent check of the evidence does not.

    Whoever holds the record against the ledger finds no fault here.
    """
    seen = {}

    def change(data, rows):
        [one] = rows
        was, rows[one]["answer"] = rows[one]["answer"], dict(genuine["answer"])
        seen["was"] = was
        return {"about": one, "field": "answer", "was": was, "is": genuine["answer"]}

    more = {"established": "the judge has turned this evidence down when the run was collected, and the original record says so"}
    held(tell, another, intact, "B3", "doubtful", PROOF, consumer, change, lambda rows: [(one, ["invalid_evidence", "EQUIVALENT"]) for one in rows], more=more)
    assert (seen["was"]["state"], "no edge from the start" in seen["was"]["reason"]) == ("invalid_evidence", True), seen["was"]
    usual = intact("doubtful", PROOF, consumer)
    if consumer == "the audit":
        assert usual.did.status == 1 and "the graph has no edge from the start" in usual.did.said, usual.did.said
    else:
        assert usual.selected is None and usual.pending


SWAPS = {
    "the failed run and the proof": ((PROOF, 0), (PROOF, 1), PROOF),
    "the failed run and the difference": ((DIFFERENCE, 0), (DIFFERENCE, 1), DIFFERENCE),
    "the proof and the difference": ((PROOF, 1), (DIFFERENCE, 1), PROOF),
}


@everything(CONSUMERS)
@pytest.mark.parametrize("which", SWAPS)
def test_b3_swapped_judgments_help_nobody(tell, another, intact, origin, which, consumer):
    """The answers and the reports of two runs change places. Each row keeps the name of its run, its comparison, its packed file and its versions."""
    *pair, comparison = SWAPS[which]
    a, b = (answers(disposable.Clone(origin("control")), "control", one)[place] for one, place in pair)

    def change(data, rows):
        for field in ("answer", "checks"):
            rows[a][field], rows[b][field] = rows[b][field], rows[a][field]
        return {"about": [a, b], "field": "answer and checks", "was": {a: rows[b]["answer"], b: rows[a]["answer"]}, "is": "the other one's"}

    # Two opposite verdicts about the same run are a contradiction. Then it is better to have no answer.
    same = which != "the proof and the difference"
    held(tell, another, intact, "B3", "control", comparison, consumer, change, lambda rows: [(a, []), (b, [])], same=same)


# -------------------------------------------------------------------------- B4


@everything(CONSUMERS)
@pytest.mark.parametrize("series", ["unanswered", "doubtful"])
def test_b4_a_record_that_agrees_with_itself_is_not_enough(tell, another, intact, genuine, series, consumer):
    """The answer, both reports, their verdicts, numbers and exit statuses, and the lists of the whole record are all changed to fit each other."""

    def change(data, rows):
        [one] = rows
        was = {key: rows[one][key] for key in ("answer", "checks")}
        rows[one].update({key: json.loads(json.dumps(genuine[key])) for key in was})
        data.update({"checked": [one], "rejected": [], "problems": []})
        return {"about": one, "field": "answer, checks, and the lists of the record", "was": was, "is": {key: genuine[key] for key in was}}

    then = {"unanswered": "timed_out", "doubtful": "invalid_evidence"}[series]
    held(tell, another, intact, "B4", series, PROOF, consumer, change, lambda rows: [(one, [then, "EQUIVALENT"]) for one in rows])


LOCAL_CONSUMERS = {name: CONSUMERS[name] for name in ("the decision that all share", "the plan of the next runs", "the start of the next run")}


@everything(LOCAL_CONSUMERS)
def test_b4_a_kept_report_with_a_seal_that_fits_is_not_enough(tell, origin, tmp_path, consumer):
    """A run that is not in the ledger yet has the reports of its check in the work folder, with a seal over them. Somebody edits both, and renews the seal."""
    source = origin("doubtful").with_name("doubtful-before-it-was-collected")
    shutil.copytree(source, tmp_path / "work", symlinks=True)
    made, use = disposable.Clone(tmp_path / "work"), LOCAL_CONSUMERS[consumer]
    [one] = made.local()
    kept, run = LOCAL.with_name("checks") / one, digest(made.root / LOCAL / one / "complete")
    assert use(made, "doubtful", PROOF).selected is None
    # Now there is a report of a genuine check, which turned this evidence down. The one next to it is about the proof that stood here before.
    [folder] = [path for path in (made.root / kept).iterdir() if json.loads((path / "check.json").read_text())["identity"]["seal"] == run]
    report = folder / "check.json"
    original, seal = report.read_bytes(), (folder / "complete").read_bytes()
    data = json.loads(original)
    assert all(not said["accepted"] and said["problems"] for said in data["checks"].values()), original
    for said in data["checks"].values():
        was = {key: said[key] for key in ("accepted", "problems", "exit status", "claims", "queries", "discharged")}
        said.update({"accepted": True, "problems": [], "exit status": 0, "claims": ["equivalence", "safety", "termination"], "queries": 86, "discharged": 86})
    report.write_text(json.dumps(data, indent=1) + "\n")
    disposable.seal(folder)
    if consumer == "the start of the next run":  # The control has started one, which is no part of this.
        for extra in set(made.local()) - {one}:
            made.withdraw("doubtful", extra)
    seen = use(made, "doubtful", PROOF)
    tell(row="B4", changed={"file": f"{kept}/{folder.name}/check.json", "about": one, "field": "both reports, and the seal over them", "was": was})
    tell(
        fixed={
            "the run": run,
            "original report": disposable.sha256(original),
            "original seal": disposable.sha256(seal),
        }
    )
    tell(
        command=seen.did.command,
        exit_status=seen.did.status,
        said=seen.did.lines,
        selected={"changed": seen.selected},
        launched={"changed": list(seen.launched)},
    )
    tell(
        reached={"consumer": consumer},
        control="the same consumer before the change",
        expected="no credit, because every process makes its own check of the evidence",
    )
    assert seen.selected is None and seen.pending, seen.did.said


# -------------------------------------------------------------------------- B5


def without_pack(made, attempt):
    (made.root / LEDGERS / f"{attempt}.tar.xz").unlink()


def another_pack(made, attempt):
    path = made.root / LEDGERS / f"{attempt}.tar.xz"
    data = bytearray(path.read_bytes())
    data[len(data) // 2] ^= 1
    path.write_bytes(data)


def other_rules(made, attempt):
    CHANGES["the code that judges a run"](made)


STATES = {"its packed file is missing": without_pack, "its packed file was changed": another_pack, "the rules are others than on record": other_rules}
COUNTED = pytest.mark.parametrize("comparison", [PROOF, DIFFERENCE])
FOUR = {name: use for name, use in CONSUMERS.items() if use is not audited}


@COUNTED
def test_b5_evidence_that_fits_settles_a_comparison(tell, another, intact, origin, comparison):
    """A proof, and a difference that two engines have confirmed. Nothing runs again for them."""
    [_, good] = answers(disposable.Clone(origin("control")), "control", comparison)
    seen = {name: intact("control", comparison, name) for name in CONSUMERS}
    tell(row="B5", changed="nothing", fixed=identity(another("control"), "control"), reached={name: one.shown() for name, one in seen.items() if name in FOUR})
    tell(**commands(*(one.did for one in seen.values())), control="itself", expected=f"all go by {good}, nothing starts, and the audit passes")
    assert {name: (one.selected, one.pending, one.launched) for name, one in seen.items() if name in FOUR} == dict.fromkeys(FOUR, (good, False, ()))
    assert seen["the audit"].did.status == 0, seen["the audit"].did.said


@pytest.mark.parametrize("state", STATES)
@COUNTED
def test_b5_evidence_that_does_not_fit_settles_nothing(tell, another, origin, comparison, state):
    """Every consumer is the first command in a clone of its own. Then the evidence comes back, and it looks again.

    These are shallow clones. So a file that is gone is not in their history either, and nobody may get it from elsewhere.
    """
    [_, good] = answers(disposable.Clone(origin("control")), "control", comparison)
    source = another("control")
    first = source.git("rev-parse", "HEAD")
    STATES[state](source, good)
    [changed] = source.git("diff", "--name-only", first, source.commit(f"For {good}, {state}")).splitlines()
    seen, again = {}, {}
    for name, use in FOUR.items():
        made = another("control", "--depth", "1", of=source.root.as_uri())
        away = ["--no-fetch"] if use in (planned, started) else []
        seen[name] = use(made, "control", comparison, *away)
        made.start_over()
        (made.root / changed).write_bytes(disposable.blob(source.root, first, changed))
        made.commit("As it was")
        again[name] = use(made, "control", comparison, *away)
    tell(row="B5", changed=f"for {good}, {state}: {changed}", fixed="every other file, with the frozen series, the ledger and the record of the checks")
    tell(**commands(*(one.did for one in seen.values())), control="test_b5_evidence_that_fits_settles_a_comparison")
    tell(
        selected={name: {"changed": seen[name].selected, "restored": again[name].selected} for name in FOUR},
        expected=f"nobody goes by {good}, and a new run starts",
    )
    tell(launched={name: {"changed": list(seen[name].launched), "restored": list(again[name].launched)} for name in FOUR})
    assert {name: (one.selected, one.pending) for name, one in seen.items()} == dict.fromkeys(FOUR, (None, True))
    assert len(seen["the start of the next run"].launched) == 1
    assert {name: (one.selected, one.pending, one.launched) for name, one in again.items()} == dict.fromkeys(FOUR, (good, False, ()))


@COUNTED
def test_b5_a_cold_run_is_always_possible(tell, another, comparison):
    """Without ``--pending`` nobody asks for old evidence."""
    made = another("control")
    done = made.spied("run", *named(comparison), "--series", "control", stop="starting verify")
    launched = [" ".join(command[2:5]) for command in done.started if "verify" in command]
    tell(row="B5", changed="nothing. The comparison is settled, and somebody runs it all the same", fixed=identity(made, "control"), **commands(done))
    tell(launched=launched, control="test_b5_evidence_that_fits_settles_a_comparison", expected="the verifier starts")
    assert len(launched) == 1, done.said


# -------------------------------------------------------- after a wrong record


def test_a_wrong_record_stays_and_a_right_one_comes_beside_it(tell, another, genuine):
    """The audit names the fault and fails, also when it writes down what it has found. The wrong record stays as it is, byte for byte."""
    made = another("unanswered")
    path = record_of(made, "unanswered")
    data = json.loads(path.read_text())
    [one] = data["attempts"]
    data["attempts"][one]["answer"] = dict(genuine["answer"])
    path.write_text(json.dumps(data, indent=1) + "\n")
    made.commit("Somebody edited a saved answer")
    wrong = digest(path)
    first = made.candidate("check", "--series", "unanswered", "--record")
    beside = path.with_name(f"{path.stem}.2.json")
    kept, new = digest(path), json.loads(beside.read_text()) if beside.exists() else {}
    made.commit("What the audit has found")
    second = made.candidate("check", "--series", "unanswered")
    seen = planned(made, "unanswered", PROOF)
    tell(row="B, recovery", changed={"file": f"parity/validated/{path.name}", "about": one, "field": "answer"}, fixed=identity(made, "unanswered"))
    tell(**commands(first, second, seen.did), evidence={"wrong record": {"before": wrong, "after": kept}, "the new one corrects": new.get("corrects")})
    tell(
        control="test_b1_a_run_that_was_out_of_time_gets_no_credit",
        expected="exit status 1 and a second record, then exit status 0, and the comparison is pending",
    )
    assert first.status == 1 and any(one in line and "EQUIVALENT" in line for line in first.lines), first.said
    assert kept == wrong and new["corrects"]["sha256"] == wrong and one in " ".join(new["corrects"]["because"])
    assert new["attempts"][one]["answer"]["state"] == "timed_out"
    assert second.status == 0 and seen.selected is None and seen.pending, second.said


# ---------------------------------------------------------- the reviewer's script


def test_the_script_of_the_review_finds_none_of_the_three_faults(tell):
    """Byte for byte as it came, in a checkout like this one. A, B and C are separate lines of its answer.

    Its small copy of the repository lacks the programs that came later, and on_this_version.py adds them.
    """
    paths = (path.relative_to(ROOT).as_posix() for path in (SCRIPT.with_name("on_this_version.py"), SCRIPT))
    done = disposable.Clone(ROOT).do(sys.executable, "-BS", *paths, PYTHONPATH="")
    tell(row="appendix", changed="nothing. The script makes its own inputs", fixed={SCRIPT.relative_to(ROOT).as_posix(): digest(SCRIPT)}, **commands(done))
    tell(expected="exit status 0 and three lines that begin with PASS", control="the lines of the script about unchanged inputs")
    assert digest(SCRIPT) == SHA256
    assert done.status == 0 and [line[:4] for line in done.lines if line.startswith(("PASS", "FAIL"))] == ["PASS"] * 3, done.said
