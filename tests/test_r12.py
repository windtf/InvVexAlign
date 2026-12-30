"""R12 of the second review: a ledger must not lose a run, and an empty recheck must not pass for a complete one.

The fault was in how ``parity/candidate.py`` wrote its ledger. ``collect`` listed the runs that it found on this
machine and wrote them over the published ones, and ``check`` compared what was left with itself.

Every test here works in a throwaway clone (``disposable.py``) and types the commands that a user would. ``control`` is
a small series that is frozen, run, collected and published in such a clone, by the tool of this checkout. It asks for two
comparisons. Each of them gets a genuine run that is out of time after a second, and then a genuine answer: a proof for
``s000-gcc``, and a difference for the variant of ``vdotr-gcc`` with a wrong sum. ``m3b`` is the series that was
published with pull request 3. Nothing from here goes into a score.
"""

import collections
import json
import re
import shutil

import disposable
import pytest
from disposable import LEDGERS, ROOT, clone
from records import digest

from invexalign import bundle

pytest_plugins = ["telling"]

PROOF, DIFFERENCE = "s000-gcc", "vdotr-gcc-wrong-sum"
#: The digests in section 5 of the review.
REVIEWED = {
    "parity/series/m3b.json": "6d4c0fdec69996692e5af825bfaaaa3935f53e36873b24afbc9bb02c76c5ab51",
    "parity/attempts/candidate/m3b.json": "7706e834c7ac41575964e3861584f242d83bf11d30e6eff31eae649d36c9e7a3",
}
FIXED = "the frozen series, the comparisons and their contracts, the programs, the solver, the limits, the packed files and the tool"
SERIES = pytest.mark.parametrize("series", ["control", "m3b"])


def named(comparison):
    """A comparison as the command line names it."""
    case, wrong, rest = comparison.partition("-wrong-")
    return [case, "--variant", f"wrong-{rest}"] if wrong else [case]


def build(folder):
    made = clone(ROOT, folder)
    disposable.freeze(made, "control", [PROOF, DIFFERENCE], ["short", "standard"])
    for one in (PROOF, DIFFERENCE):
        done = made.candidate("run", *named(one))
        assert done.status == 0, done
    disposable.publish(made, "control")


@pytest.fixture(scope="session")
def published(tmp_path_factory):
    """A clone in which ``control`` was run and published. Its work folder still has the runs."""
    return disposable.shared(tmp_path_factory, "control", build)


@pytest.fixture
def fresh(published, tmp_path):
    """Clones of it. A clone has everything that was committed, and an empty work folder."""
    made = []

    def another(*options, of=published):
        made.append(clone(of, tmp_path / f"clone-{len(made)}", *options))
        assert made[-1].local() == []
        return made[-1]

    yield another
    for one in made:
        one.gone()


Record = collections.namedtuple("Record", "ledger rows packs")


def record(made, series):
    """Everything that a clone has on record about a series."""
    path, rows = made.ledger(series), made.rows(series)
    packs = {one: digest(made.root / LEDGERS / f"{one}.tar.xz") for one in rows if (made.root / LEDGERS / f"{one}.tar.xz").is_file()}
    return Record(digest(path) if path.is_file() else None, rows, packs)


def shown(before, after=None):
    """The same for the record of the test."""
    said = {"ledger sha256": before.ledger, "runs": sorted(before.rows), "packed files": before.packs}
    return {"before": said, "after": shown(after)} if after else said


def answers(made, series, comparison):
    """The runs of one comparison on record, the failed ones first."""
    rows = [row for row in made.rows(series).values() if row["comparison"] == comparison]
    return [row["attempt"] for row in sorted(rows, key=lambda row: row["state"] == "finished")]


def finished(rows):
    return [one for one, row in rows.items() if row["state"] == "finished"]


def commands(*did):
    """What several commands did, in their order."""
    return {"command": [one.command for one in did], "exit_status": [one.status for one in did], "said": [one.lines for one in did]}


def report(made):
    """Write the report. The answer has the comparisons that it counts, its line for each run, and the command."""
    before = digest(made.root / "parity" / "report.json")
    done = made.do(disposable.sys.executable, "parity/report.py")
    data = made.read("parity/report.json")
    assert done.status == 0 or digest(made.root / "parity" / "report.json") != before or "nothing was written" in done.said, done
    rows = {row["id"]: row["now"] for row in data["rows"]} | data["variants"]
    return {one for one, row in rows.items() if row.get("counts")}, {run["attempt"]: run for run in data["runs"]}, done


def starts(made, comparison, *options):
    """The runs that ``run --pending`` would start for one comparison. The process is stopped right before the first one."""
    done = made.spied("run", *named(comparison), "--pending", *options, stop="starting verify")
    return [command for command in done.started if "verify" in command], done


# --------------------------------------------------------------------- R12.1


@SERIES
def test_r12_1_collecting_nothing_loses_nothing(tell, fresh, series):
    """The steps of the review, in a clone that has no runs of its own."""
    made = fresh()
    before = record(made, series)
    collected = made.candidate("collect", "--series", series)
    after = record(made, series)
    checked = made.spied("check", "--series", series)
    tell(row="R12.1", changed="nothing. The clone has the published ledger and no run of its own", fixed=FIXED)
    tell(**commands(collected, checked), records=shown(before, after), started=len(checked.started))
    tell(expected="the ledger as it was, and a check that names every published run and starts two processes for each answer")
    assert len(before.rows) == {"control": 4, "m3b": 2}[series]
    assert after == before, f"{len(before.rows)} runs were on record, and now there are {len(after.rows)}"
    assert not made.ledger("trial").exists() and "trial" not in collected.said
    assert checked.status == 0 and len(checked.started) == 2 * len(finished(before.rows)), checked.said
    assert [one for one in before.rows if one not in checked.said] == []


def test_r12_1_the_published_series_is_the_reviewed_one(tell, fresh):
    """The check says which files it goes by. They are the ones that the review names."""
    made = fresh()
    checked = made.candidate("check", "--series", "m3b")
    here = {path: digest(made.root / path) for path in REVIEWED}
    tell(row="R12.1", changed="nothing", fixed=FIXED, **commands(checked), evidence=here, expected="the digests in section 5 of the review")
    assert here == REVIEWED and checked.status == 0, checked.said
    if made.understands("publish"):  # The reviewed tool does not say which files it reads.
        assert all(f"{value}  {path}" in checked.said for path, value in REVIEWED.items()), checked.said


def test_r12_1_the_make_commands_do_the_same(tell, fresh):
    """``make parity-recheck`` after ``collect``. It checks every published series and the current one."""
    made = fresh()
    # A series about all 59 comparisons would take a quarter of an hour. test_r12_elsewhere.py is about those.
    large = [path.stem for path in sorted((made.root / LEDGERS).glob("*.json")) if len(made.rows(path.stem)) > 10]
    for series in large:
        made.forget(series)
    made.commit("Leave out the large series")
    before = {series: record(made, series) for series in ("control", "m3b")}
    collected = made.candidate("collect")
    checked = made.make("parity-recheck")
    after = {series: record(made, series) for series in before}
    changed = f"nothing. The clone has the published ledgers and no run of its own, and nothing about {' and '.join(large) or 'a large series'}"
    tell(row="R12.1", changed=changed, fixed=FIXED, **commands(collected, checked))
    tell(records={series: shown(before[series], after[series]) for series in before}, expected="exit status 0, with every published run in the list")
    missed = [one for old in before.values() for one in old.rows if one not in checked.said]
    assert after == before and checked.status == 0 and missed == [], checked.said


# --------------------------------------------------------------------- R12.2


@pytest.mark.parametrize("which", ["the failed run", "the proof"])
def test_r12_2_a_few_runs_on_this_machine_replace_nothing(tell, fresh, which):
    made = fresh()
    before = record(made, "control")
    made.bring(answers(made, "control", PROOF)[which == "the proof"])
    first, after = made.candidate("collect", "--series", "control"), record(made, "control")
    second, again = made.candidate("collect", "--series", "control"), record(made, "control")
    tell(row="R12.2", changed=f"the work folder has {which}, one of the four published runs", fixed=FIXED, **commands(first, second))
    tell(records=shown(before, after), expected="the ledger and the packed files as they were, both times")
    assert after == again == before, f"{sorted(before.rows.keys() - after.rows.keys())} are gone from the ledger"


def test_r12_2_a_new_run_is_added_once(tell, fresh):
    made = fresh()
    before = record(made, "control")
    made.bring(answers(made, "control", DIFFERENCE)[1])
    ran = made.candidate("run", *named(DIFFERENCE))
    new = sorted(set(made.local()) - before.rows.keys())
    first, after = made.candidate("collect", "--series", "control", "--packs", LEDGERS), record(made, "control")
    second, again = made.candidate("collect", "--series", "control", "--packs", LEDGERS), record(made, "control")
    checked = made.candidate("check", "--series", "control")
    tell(row="R12.2", changed=f"the work folder has one of the four published runs, and new ones: {', '.join(new)}", fixed=FIXED)
    tell(**commands(ran, first, second, checked), records=shown(before, after), expected="the four published runs as they were, and each new one once")
    assert ran.status == 0 and len(new) == 2, ran.said
    assert {one: after.rows.get(one) for one in before.rows} == before.rows, f"{sorted(before.rows.keys() - after.rows.keys())} are gone from the ledger"
    assert after.rows.keys() - before.rows.keys() == set(new) and before.packs.items() <= after.packs.items()
    assert again == after and first.status == second.status == checked.status == 0, checked.said
    assert all(one in checked.said for one in after.rows)


def test_r12_2_an_old_series_takes_no_new_run(tell, fresh):
    """After a change of the tool, a run for the old series is refused. It does not end up in the trials without a word."""
    made = fresh()
    before = record(made, "control")
    with (made.root / "src" / "invexalign" / "graph.py").open("a") as source:
        source.write("\n# The tool has changed.\n")
    made.commit("Another version of the tool")
    done = made.spied("run", *named(DIFFERENCE), "--series", "control", stop="starting verify")
    tell(row="R12.2", changed="one comment in src/invexalign/graph.py, after the series was published", fixed=FIXED, **commands(done))
    tell(records=shown(before, record(made, "control")), expected="a refusal that names the series, and no run at all")
    assert done.started == [] and made.local() == [], f"it started {done.started}"
    assert done.status == 3 and "the series control was frozen for another version of the tool" in done.said
    assert record(made, "control") == before


# --------------------------------------------------------------------- R12.3


def forget(made, series, lost):
    """Take some runs off the record, as somebody would who does not want them to be seen: every list and every digest fits again."""
    path = made.ledger(series).relative_to(made.root)
    data = made.read(path)
    data["attempts"] = [row for row in data["attempts"] if row["attempt"] not in lost]
    for name, entry in data.get("decisions", {}).items():  # The ledgers of the reviewed tool had them.
        entry["excluded"] = {one: why for one, why in entry["excluded"].items() if one not in lost}
        if entry["counts"] in lost or not any(row["comparison"] == name for row in data["attempts"]):
            entry.update(counts=None, why="no attempt")
    made.write(path, data)
    for one in lost:
        (made.root / LEDGERS / f"{one}.tar.xz").unlink()
    if (log := made.root / LEDGERS / f"{series}.launches").exists():
        kept, before = [], json.loads(log.read_text().splitlines()[0])["after"]
        for line in map(json.loads, log.read_text().splitlines()):
            if line["attempt"] not in lost:
                kept.append(json.dumps({**line, "after": before}))
                before = disposable.sha256(kept[-1].encode())
        log.write_text("".join(f"{line}\n" for line in kept))
    for validation in (made.root / "parity" / "validated").glob(f"{series}-*.json"):
        data = json.loads(validation.read_text())
        data["attempts"] = {one: row for one, row in data["attempts"].items() if one not in lost}
        validation.write_text(json.dumps(data, indent=1) + "\n")
    return made.commit("Nothing to see here")


@pytest.mark.parametrize("gone", ["every run", "both runs of a comparison", "one failed run"])
def test_r12_3_a_check_names_what_is_gone(tell, fresh, gone):
    made = fresh()
    before = record(made, "control")
    lost = {"every run": sorted(before.rows), "both runs of a comparison": answers(made, "control", DIFFERENCE)}.get(gone, answers(made, "control", PROOF)[:1])
    forget(made, "control", lost)
    checked = made.candidate("check", "--series", "control")
    tell(row="R12.3", changed=f"{gone} is off the record: {', '.join(lost)}. All lists, summaries and digests around it were made again")
    tell(fixed=f"the inventory of the published runs, and {FIXED}", **commands(checked), records=shown(before, record(made, "control")))
    tell(expected=f"another exit status than 0, and the name of each run that is gone: {', '.join(lost)}")
    assert checked.status == 1, f"exit status {checked.status}: {checked.lines[-1]}"
    assert [one for one in lost if one not in checked.said] == []


# --------------------------------------------------------------------- R12.4


def test_r12_4_another_variant_in_its_place(tell, fresh):
    """The new run is a genuine one of the same series. So every row holds, and there are as many of them as before."""
    made = fresh()
    before = record(made, "control")
    made.candidate("run", PROOF, "--variant", "wrong-lane")
    for one in before.rows:
        made.bring(one)
    collected = made.candidate("collect", "--series", "control", "--packs", LEDGERS)
    new = sorted(record(made, "control").rows.keys() - before.rows.keys())
    lost = answers(made, "control", DIFFERENCE)
    forget(made, "control", lost)
    after = record(made, "control")
    checked = made.candidate("check", "--series", "control")
    tell(row="R12.4", changed=f"the runs of {PROOF}-wrong-lane, {', '.join(new)}, are there in place of the ones of {DIFFERENCE}", fixed=FIXED)
    tell(**commands(collected, checked), records=shown(before, after), expected=f"another exit status than 0, and the names {', '.join(lost)}")
    assert len(new) == 2 and len(after.rows) == len(before.rows) and new == sorted(after.rows.keys() - before.rows.keys())
    assert checked.status == 1, f"exit status {checked.status}: {checked.lines[-1]}"
    assert [one for one in lost if one not in checked.said] == []


@pytest.mark.parametrize("key", ["attempts", "attempt"])
def test_r12_4_a_key_that_is_there_twice(tell, fresh, key):
    """Most readers take the last one without a word. So the file would say one thing to a person, and another to a program."""
    made = fresh()
    path, before = made.ledger("control"), record(made, "control")
    text, one = path.read_text(), answers(made, "control", PROOF)[0]
    if key == "attempts":
        head, brace, _ = text.rpartition("}")
        path.write_text(f'{head.rstrip()},\n "attempts": []\n{brace}\n')
    else:
        path.write_text(text.replace(f'"attempt": "{one}"', f'"attempt": "{one}", "attempt": "{one.replace("Z-", "Z-x")}"', 1))
    checked = made.candidate("check", "--series", "control")
    tell(row="R12.4", changed=f"the ledger has the key {key!r} twice", fixed=FIXED, **commands(checked), records=shown(before, record(made, "control")))
    tell(expected=f"exit status 1, and the name of the key, {key!r}")
    assert checked.status == 1, f"exit status {checked.status}: {checked.lines[-1]}"
    assert f"control.json has two entries called {key}" in checked.said, checked.said


def test_r12_4_a_row_that_is_there_twice(tell, fresh):
    made = fresh()
    path, one = made.ledger("control").relative_to(made.root), answers(made, "control", PROOF)[1]
    data = made.read(path)
    data["attempts"].append(next(row for row in data["attempts"] if row["attempt"] == one))
    made.write(path, data)
    checked = made.candidate("check", "--series", "control")
    tell(row="R12.4", changed=f"the ledger has the row of {one} twice", fixed=FIXED, **commands(checked), expected=f"exit status 1, and the name {one}")
    assert checked.status == 1, f"exit status {checked.status}: {checked.lines[-1]}"
    assert f"{one} is in control.json twice" in checked.said


def altered(folder):
    """Change one number that nothing depends on in the record of a run, and seal the folder again."""
    path = folder / "record.json"
    data = json.loads(path.read_text())
    data["machine"]["load at the start"] += 1
    path.write_text(json.dumps(data, indent=1) + "\n")
    disposable.seal(folder)


@pytest.mark.parametrize("where", ["in the work folder", "in the packed file"])
def test_r12_4_an_id_with_other_bytes(tell, fresh, where):
    made = fresh()
    before, one = record(made, "control"), answers(made, "control", PROOF)[1]
    altered(made.bring(one))
    if where == "in the work folder":
        done = made.candidate("collect", "--series", "control", "--packs", LEDGERS)
    else:
        path = made.ledger("control").relative_to(made.root)
        data = made.read(path)
        row = next(row for row in data["attempts"] if row["attempt"] == one)
        row["pack"] = disposable.packed(made.root / LEDGERS / f"{one}.tar.xz", made.root / disposable.LOCAL.parent, one)
        made.write(path, data)
        done = made.candidate("check", "--series", "control")
    after = record(made, "control")
    tell(row="R12.4", changed=f"{one} has another number in its record {where}. All digests around it fit", fixed=FIXED, **commands(done))
    tell(records=shown(before, after), expected=f"another exit status than 0, and the name {one}")
    assert done.status != 0 and one in done.said, f"exit status {done.status}: {done.lines[-1]}"
    if where == "in the work folder":
        assert after == before, "the changed run has taken the place of the published one"


def test_r12_4_the_same_bytes_are_one_run(tell, fresh):
    made = fresh()
    before = record(made, "control")
    for one in before.rows:
        made.bring(one)
    collected, after = made.candidate("collect", "--series", "control", "--packs", LEDGERS), record(made, "control")
    checked = made.candidate("check", "--series", "control")
    tell(row="R12.4", changed="the work folder has an exact copy of each published run", fixed=FIXED, **commands(collected, checked))
    tell(records=shown(before, after), expected="each run once, with exit status 0 from both commands")
    assert collected.status == checked.status == 0 and after.rows.keys() == before.rows.keys(), checked.said
    assert len(after.rows) == len(made.read(LEDGERS / "control.json")["attempts"])


# --------------------------------------------------------------------- R12.5


def test_r12_5_without_its_packed_file_a_run_gives_no_credit(tell, fresh):
    """The clone is a shallow one. So neither its files nor its history has the file, until somebody gets it."""
    source = fresh()
    one = answers(source, "control", PROOF)[1]
    (source.root / LEDGERS / f"{one}.tar.xz").unlink()
    source.commit("Without one packed file")
    made = fresh("--depth", "1", of=source.root.as_uri())
    before = record(made, "control")
    checked = made.candidate("check", "--series", "control", *(["--no-fetch"] if made.understands("--no-fetch") else []))
    counted, runs, wrote = report(made)
    started, pending = starts(made, PROOF, *(["--no-fetch"] if made.understands("--no-fetch") else []))
    tell(row="R12.5", changed=f"the packed file of {one} is gone, and getting it is switched off", fixed=FIXED, **commands(checked, wrote, pending))
    tell(records=shown(before, record(made, "control")), counted=sorted(counted), would_start=started)
    tell(expected=f"another exit status than 0 with the name {one}, no credit for {PROOF}, and {PROOF} among the pending ones")
    assert checked.status == 1 and one in checked.said, checked.said
    assert PROOF not in counted and DIFFERENCE in counted, f"the report counts {one} without its evidence"
    assert started and runs[one]["state"] == "unavailable"


def test_r12_5_the_genuine_file_brings_the_credit_back(tell, fresh):
    """The same clone, and the command may get the file. It comes from the commit that the inventory names, and has to have the digest there."""
    source = fresh()
    one = answers(source, "control", PROOF)[1]
    (source.root / LEDGERS / f"{one}.tar.xz").unlink()
    source.commit("Without one packed file")
    made = fresh("--depth", "1", of=source.root.as_uri())
    if made.understands("--no-fetch"):
        got = made.candidate("fetch", "--series", "control")
    else:  # The reviewed tool cannot get a file, so somebody has to put it there.
        got = made.do("git", "fetch", "--quiet", "--unshallow")
        (made.root / LEDGERS / f"{one}.tar.xz").write_bytes(disposable.blob(made.root, "HEAD~1", LEDGERS / f"{one}.tar.xz"))
    checked = made.candidate("check", "--series", "control")
    counted, _, wrote = report(made)
    tell(row="R12.5", changed=f"the packed file of {one} was gone, and it is back", fixed=FIXED, **commands(got, checked, wrote), counted=sorted(counted))
    tell(expected="exit status 0 and credit for both comparisons")
    assert got.status == checked.status == wrote.status == 0, checked.said
    assert counted == {PROOF, DIFFERENCE}


def test_r12_5_a_damaged_packed_file_is_noticed(tell, fresh):
    made = fresh()
    one = answers(made, "control", PROOF)[1]
    pack = made.root / LEDGERS / f"{one}.tar.xz"
    genuine = pack.read_bytes()
    pack.write_bytes(genuine[:1000] + bytes([genuine[1000] ^ 1]) + genuine[1001:])
    checked = made.candidate("check", "--series", "control")
    counted, runs, wrote = report(made)
    made.git("checkout", "--", str(LEDGERS))
    restored = made.candidate("check", "--series", "control")
    tell(row="R12.5", changed=f"one bit of the packed file of {one}, and later the file is put back", fixed=FIXED, **commands(checked, wrote, restored))
    tell(counted=sorted(counted), expected=f"another exit status than 0 with the name {one}, no credit for {PROOF}, and later exit status 0")
    assert checked.status == 1 and one in checked.said and restored.status == 0, checked.said
    assert PROOF not in counted and runs[one]["state"] == "invalid_evidence"


@pytest.mark.parametrize("point", ["writing the packed file", "writing the ledger", "renaming the ledger"])
def test_r12_5_collecting_is_cut_off(tell, fresh, point):
    made = fresh()
    before = record(made, "control")
    for one in before.rows:
        made.bring(one)
    made.candidate("run", *named(DIFFERENCE))
    new = sorted(set(made.local()) - before.rows.keys())
    act, what = point.split(" the ")
    stop = f"{act} {'control.json' if what == 'ledger' else f'{new[1]}.tar.xz'}"
    cut, after = made.spied("collect", "--series", "control", "--packs", LEDGERS, stop=stop), record(made, "control")
    again, later = made.candidate("collect", "--series", "control", "--packs", LEDGERS), record(made, "control")
    checked = made.candidate("check", "--series", "control")
    tell(row="R12.5", changed=f"the process was killed while it was {point}", fixed=FIXED, **commands(cut, again, checked), records=shown(before, after))
    tell(expected="every published run is still on record after that, and the next try completes the ledger")
    if cut.status >= 0 and act == "renaming":
        assert not made.understands("publish"), cut.said  # The reviewed tool never renames, so nothing stopped it.
    else:
        assert cut.status < 0, cut.said
    assert {one: after.rows.get(one) for one in before.rows} == before.rows and before.packs.items() <= after.packs.items(), (
        "the published runs are not on record"
    )
    assert again.status == checked.status == 0 and later.rows.keys() == before.rows.keys() | set(new), checked.said


@pytest.mark.parametrize("left", ["the folder of the run", "nothing but its launch"])
def test_r12_5_a_run_that_was_cut_off_stays_known(tell, fresh, left):
    """The runner dies after the start of a run is on record, and before the run has any result."""
    made = fresh()
    before = record(made, "control")
    cut = made.spied("run", *named(DIFFERENCE), stop="starting verify")
    [new] = made.local()
    if left != "the folder of the run":
        shutil.rmtree(made.root / disposable.LOCAL / new)
    collected = made.candidate("collect", "--series", "control", "--packs", LEDGERS)
    checked, after = made.candidate("check", "--series", "control"), record(made, "control")
    tell(row="R12.5", changed=f"the runner was killed when {new} started. What is left of it: {left}", fixed=FIXED, **commands(cut, collected, checked))
    tell(records=shown(before, after), expected=f"{new} is named by both commands, and it is no proof and no difference")
    assert cut.status < 0 and before.rows.items() <= after.rows.items(), "the published runs are not on record"
    assert new in checked.said and (new in collected.said or new in after.rows), checked.said
    if left == "the folder of the run":
        assert (after.rows[new]["state"], checked.status) == ("crashed", 0) and "verdict" not in after.rows[new], checked.said
    else:
        assert collected.status == checked.status == 1 and before.rows == after.rows, checked.said


def test_r12_5_publishing_is_cut_off(tell, fresh):
    """Between the new inventory and its pin. Then the two do not fit, everything says so, and the next try repairs it."""
    made = fresh()
    made.candidate("run", *named(DIFFERENCE))
    made.candidate("collect", "--series", "control", "--packs", LEDGERS)
    commit = made.commit("Two more runs")
    words = ["publish", "--series", "control", "--ledger-at", commit, "--packs-at", commit]
    cut, checked = made.spied(*words, stop="renaming frozen.json"), made.candidate("check", "--series", "control")
    again, later = made.candidate(*words), made.candidate("check", "--series", "control")
    tell(row="R12.5", changed="the process was killed after it had written the new inventory, and before the pin", fixed=FIXED)
    tell(**commands(cut, checked, again, later), expected="the check says that the inventory is not the pinned one, and after a second try it passes")
    assert cut.status < 0 and checked.status == 1 and "published/control.json is not the one that frozen.json names" in checked.said, checked.said
    assert again.status == later.status == 0 and "6 of 6 attempts" in later.said, later.said


# --------------------------------------------------------------------- R12.6


def test_r12_6_the_first_run_that_counts_is_the_answer(tell, fresh):
    """The run that was out of time comes first in the plan. It stays on record, and the proof after it counts."""
    made = fresh()
    failed, proof = answers(made, "control", PROOF)
    checked = made.candidate("check", "--series", "control")
    counted, runs, wrote = report(made)
    tell(row="R12.6", changed=f"nothing. {PROOF} has an old failure, {failed}, and a proof, {proof}", fixed=FIXED, **commands(checked, wrote))
    tell(expected="both are on record, and the proof counts", counted=sorted(counted))
    assert checked.status == 0 and {failed, proof} <= made.rows("control").keys()
    assert (runs[failed]["counts"], runs[proof]["counts"]) == (False, True) and runs[failed]["state"] == "timed_out"
    assert counted == {PROOF, DIFFERENCE}


@pytest.mark.parametrize("order", ["first", "last"])
def test_r12_6_contrary_answers_settle_nothing(tell, fresh, order):
    """SYNTHETIC: the answer of the judge about the new run is replaced. A sound tool cannot give a genuine pair."""
    made = fresh()
    archived = answers(made, "control", DIFFERENCE)[1]
    made.candidate("run", *named(DIFFERENCE))
    local = made.local()[-1]
    said = json.dumps({local: "EQUIVALENT"}), order
    started = made.spied("run", *named(DIFFERENCE), "--pending", stop="starting verify", said=said)
    if "verify" in str(started.started):  # What this run left behind is not part of the test.
        for one in set(made.local()) - {local}:
            if not (made.root / disposable.LOCAL / one / "complete").exists():
                made.withdraw("control", one)
    collected = made.spied("collect", "--series", "control", "--packs", LEDGERS, said=said)
    counted, runs, wrote = report(made)
    checked = made.spied("check", "--series", "control", said=said)
    tell(row="R12.6", changed=f"SYNTHETIC: the judge says EQUIVALENT about {local}, and {archived} is on record as DIFFERENT", fixed=FIXED)
    tell(order=f"every folder lists its files with the {order} name first", **commands(started, collected, wrote, checked), counted=sorted(counted))
    tell(expected=f"{DIFFERENCE} is pending and gets no credit, the check fails, and both names are given as the reason: {archived} and {local}")
    assert DIFFERENCE not in counted, f"the report counts {DIFFERENCE} although two runs contradict each other"
    assert {archived, local} <= runs.keys() and any("verify" in command for command in started.started)
    why = runs[archived]["why not"]
    assert "contradict each other" in why and archived in why and local in why, why
    assert checked.status == 1 and f"{DIFFERENCE} is open, because {why}" in checked.said, checked.said


# --------------------------------------------------------------------- R12.7


def test_r12_7_report_plan_and_launches_agree(tell, fresh):
    """All three look at the same published evidence. The clone has no run of its own, so nothing else can settle a comparison."""
    made = fresh()
    counted, _, wrote = report(made)
    listed = made.make("parity-paper", "ARGS=--dry-run") if made.understands("--dry-run") else None
    started = {one: starts(made, one) for one in (PROOF, DIFFERENCE, "sum1d-gcc")}
    launched = {one: [" ".join(command[2:5]) for command in commands_] for one, (commands_, _) in started.items()}
    tell(row="R12.7", changed="nothing", fixed=FIXED, counted=sorted(counted), launched=launched)
    tell(**commands(wrote, *([listed] if listed else []), *(done for _, done in started.values())))
    tell(expected=f"the report counts {PROOF} and {DIFFERENCE}, and nothing starts for them. sum1d-gcc has no run, so one starts")
    assert counted == {PROOF, DIFFERENCE}
    assert {one for one, there in launched.items() if there} == {"sum1d-gcc"}, f"it would run again what the report counts: {launched}"
    if listed:
        would = set(re.findall(r"candidate: (\S+) would run", listed.said))
        assert len(would) == 58 and PROOF not in would, listed.said


def comment(path):
    def change(made):
        with (made.root / path).open("a") as file:
            file.write("\n# Another version.\n")

    return change


def replaced(path, old, new):
    def change(made):
        text = (made.root / path).read_text()
        assert old in text
        (made.root / path).write_text(text.replace(old, new, 1))

    return change


def another_contract(made):
    """Another assumption in the contract of the control's proof, with the case file that goes with it."""
    text = (made.root / "parity" / "contracts.toml").read_text()
    (made.root / "parity" / "contracts.toml").write_text(re.sub(r"(?m)^version = (\d+)$", lambda found: f"version = {int(found[1]) + 1}", text, count=1))
    done = made.do(disposable.sys.executable, "parity/cases.py")
    assert done.status == 0, done


def another_program(made):
    """One bit in the padding behind the function, so that the program does the same and is another file."""
    entry = made.read("parity/series/control.json")["comparisons"][PROOF]["left"]
    [path] = [p for p in (made.root / "parity").rglob("*") if p.is_file() and digest(p) == entry["sha256"]]
    data = bytearray(path.read_bytes())
    data[-1] ^= 1
    path.write_bytes(data)


def another_digest(made):
    path = made.ledger("control").relative_to(made.root)
    data = made.read(path)
    row = next(row for row in data["attempts"] if row["attempt"] == answers(made, "control", PROOF)[1])
    row["pack"]["sha256"] = row["pack"]["sha256"][:-1] + ("0" if row["pack"]["sha256"][-1] != "0" else "1")
    made.write(path, data)


CHANGES = {
    "the code that judges a run": comment("parity/judge.py"),
    "the code that collects and counts": comment("parity/candidate.py"),
    "the source of the tool": comment("src/invexalign/graph.py"),
    "a limit in the plan": replaced("parity/plan.toml", "query_seconds = 60\n", "query_seconds = 61\n"),
    "the contract": another_contract,
    "a program": another_program,
    "a digest in the ledger": another_digest,
}


@pytest.mark.parametrize("what", CHANGES)
def test_r12_7_after_a_change_old_evidence_settles_nothing(tell, fresh, what):
    made = fresh()
    CHANGES[what](made)
    made.commit(f"Another version of {what}")
    counted, _, wrote = report(made)
    started, done = starts(made, PROOF)
    tell(row="R12.7", changed=what, fixed=f"everything else: {FIXED}", **commands(wrote, done), counted=sorted(counted), launched=started)
    tell(expected=f"the report does not count {PROOF}, and nothing says that it is settled: a new run starts, or the old series is refused with the reason")
    assert PROOF not in counted, f"the report still counts {PROOF}"
    assert "is settled by" not in done.said and (started or done.status == 3), f"exit status {done.status}: {done.said}"
    if not started:
        assert "frozen for another version of the tool" in done.said or "frozen for something else than what is here" in done.said, done.said


def test_r12_7_a_new_check_under_new_rules_counts_again(tell, fresh):
    """The runs are still valid, and only the rules changed. So a check by the new rules is enough, and nothing has to run again."""
    made = fresh()
    comment("parity/candidate.py")(made)
    made.commit("Other rules")
    before, _, _ = report(made)
    checked = made.candidate("check", "--series", "control", *(["--record"] if made.understands("--record") else []))
    after, _, wrote = report(made)
    started, done = starts(made, PROOF)
    tell(row="R12.7", changed="the code that collects and counts. Then every published run was checked by it", fixed=FIXED, **commands(checked, wrote, done))
    tell(expected="no credit before the check, and credit after it without a new run", counted={"before": sorted(before), "after": sorted(after)})
    assert before == set() and after == {PROOF, DIFFERENCE}, f"before the check it counted {sorted(before)}"
    assert started == [] and "is settled by" in done.said


def test_r12_7_a_new_check_does_not_make_old_runs_current(tell, fresh):
    """A later version of the tool accepts the evidence of an earlier one. It has not proved anything itself by that."""
    made = fresh()
    CHANGES["the source of the tool"](made)
    made.commit("Another version of the tool")
    checked = made.candidate("check", "--series", "control", *(["--record"] if made.understands("--record") else []))
    counted, _, wrote = report(made)
    started, done = starts(made, PROOF)
    tell(row="R12.7", changed="the source of the tool. Then every published run was checked by it", fixed=FIXED, **commands(checked, wrote, done))
    tell(expected="the check passes, and nothing counts or is settled for the present version", counted=sorted(counted), launched=started)
    assert checked.status == 0, checked.said
    assert counted == set(), f"the report counts {sorted(counted)}"
    assert "is settled by" not in done.said and (started or done.status == 3), f"exit status {done.status}: {done.said}"


def test_r12_7_a_cold_run_is_always_possible(tell, fresh):
    made = fresh()
    done = made.spied("run", *named(DIFFERENCE))
    launched = [command for command in done.started if "verify" in command]
    tell(row="R12.7", changed="nothing. The comparison is settled, and somebody runs it again", fixed=FIXED, **commands(done), launched=launched)
    tell(expected="a new run with an answer of its own")
    assert done.status == 0 and len(launched) == 2 and len(made.local()) == 2, done.said


# --------------------------------------------------------------------- R12.8


@pytest.mark.parametrize("series", ["m3b", "control"])
def test_r12_8_a_part_does_not_pass_for_the_whole(tell, fresh, series):
    """The records of a series answer both questions that it asked. They do not answer the twenty public ones."""
    made = fresh()
    asked = json.loads(disposable.do_python(made, "import contracts, json; print(json.dumps([*contracts.SEED['examples'], *contracts.SEED['public']]))"))
    small, large = made.candidate("check", "--series", series), made.candidate("check", "--series", series, "--public")
    missing = [one for one in asked if one != PROOF]
    tell(row="R12.8", changed="the check is asked for the twenty public comparisons", fixed=FIXED, **commands(small, large), requested=asked)
    tell(expected=f"exit status 0 for the two that the series has, and 1 for the twenty, with the names of the missing: {', '.join(missing)}")
    assert small.status == 0 and len(asked) == 20
    assert large.status == 1, f"exit status {large.status}: {large.lines[-1]}"
    assert [one for one in missing if f"{one} has no attempt" not in large.said] == []


def test_r12_8_a_run_without_an_answer_is_no_proof(tell, fresh):
    """A series of its own, whose only run has a limit of one second. It is documented completely, and it proves nothing."""
    made = fresh()
    disposable.freeze(made, "unanswered", [PROOF], ["short"])
    ran = made.candidate("run", PROOF)
    disposable.publish(made, "unanswered")
    other = fresh(of=made.root)
    [one] = other.rows("unanswered")
    checked = other.candidate("check", "--series", "unanswered")
    counted, runs, wrote = report(other)
    started, done = starts(other, PROOF)
    tell(row="R12.8", changed=f"the only run, {one}, is a genuine one that was out of time", fixed=FIXED, **commands(ran, checked, wrote, done))
    tell(expected="the check passes and finds no proof, the report counts nothing, and the comparison is pending", counted=sorted(counted))
    assert checked.status == 0 and runs[one]["state"] == "timed_out"
    assert counted == set() and started
    if made.understands("publish"):  # The reviewed tool had no words for it.
        assert one in checked.said and "0 proofs" in checked.said, checked.said


#: What somebody writes into the saved answer about the control's proof.
MORE = {"a claim": ("claims", ["equivalence", "safety", "termination", "no data race"]), "a number": ("obligations", 1000)}


@pytest.mark.parametrize("what", MORE)
def test_r12_8_a_saved_answer_that_says_more_than_the_evidence(tell, fresh, what):
    """The verdict is right, so nobody gets another score. But the report prints the rest as well, and a full check must not pass over it.

    The present tool keeps the answers next to its rules, and the reviewed one kept them in the ledger.
    """
    made, (key, more) = fresh(), MORE[what]
    one = answers(made, "control", PROOF)[1]
    saved = [*(made.root / "parity" / "validated").glob("control-*.json"), made.ledger("control")][0]
    data = json.loads(saved.read_text())
    answer = data["attempts"][one]["answer"] if saved != made.ledger("control") else next(row for row in data["attempts"] if row["attempt"] == one)
    was, answer[key] = answer[key], more
    saved.write_text(json.dumps(data, indent=1) + "\n")
    made.commit("One word more than was shown")
    checked = made.candidate("check", "--series", "control")
    tell(row="R12.8", changed={"file": saved.name, "about": one, "field": key, "was": was, "is": more}, fixed=FIXED, **commands(checked))
    tell(expected=f"another exit status than 0, with the name {one}")
    assert was != more and checked.status == 1 and any(one in line for line in checked.lines if line.startswith("candidate: ")), checked.said


# --------------------------------------------------------------------- R12.9


def empty(folder):
    """R10: the evidence of a proof without any alignment. The reviewed tool wrote it for the same comparison."""
    shutil.rmtree(folder / "bundle")
    shutil.copytree(ROOT / "tests" / "unaligned" / "parity" / "s000-gcc-no-graph-third", folder / "bundle")
    # The newest format says one thing more. Without it the judge would refuse the evidence for its age, and not for the fault.
    path = folder / "bundle" / "result.json"
    newest = {"schema": bundle.SCHEMA, "unconfirmed": []}
    path.write_text(json.dumps(json.loads(path.read_text()) | newest, indent=1, ensure_ascii=False) + "\n")


def contradicted(folder):
    """R11: the record of the difference has a native run that contradicts itself about the right program."""
    path = folder / "bundle" / "counterexample.json"
    saved = json.loads(path.read_text())
    [row] = [row for row in saved["replayed on"] if (row["engine"], row["side"]) == ("unicorn", "right")]
    said = "rax was 0x1 the first time and 0x2 the second time"
    first, second = ({"registers": {"rax": value}, "signal": 0} for value in ("0x1", "0x2"))
    conflict = {"between": "a run that nobody watched, and a watched one", "difference": said, "first": first, "second": second}
    saved["replayed on"].append({**row, "engine": "native", "result": "disagrees", "detail": said, "conflict": conflict})
    path.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")


PLANTED = {
    "R10": (PROOF, empty, "the graph has no edge from the start"),
    "R11": (f"{PROOF}-wrong-lane", contradicted, "native contradicts itself about the right function"),
}


@pytest.mark.parametrize("finding", PLANTED)
def test_r12_9_bad_evidence_is_turned_down_for_its_own_defect(tell, fresh, finding):
    """A series of its own. The run is a genuine one, and then its evidence is replaced. Every digest, log and record around it fits again."""
    comparison, plant, reason = PLANTED[finding]
    made = fresh()
    disposable.freeze(made, "planted", [comparison])
    ran = made.candidate("run", *named(comparison))
    assert ran.status == 0, ran.said
    [one] = made.local()
    folder = made.root / disposable.LOCAL / one
    plant(folder)
    disposable.fit(folder)
    disposable.publish(made, "planted")
    other = fresh(of=made.root)
    checked = other.candidate("check", "--series", "planted")
    counted, runs, wrote = report(other)
    started, done = starts(other, comparison)
    first = next((line for line in checked.lines if reason in line), "")
    tell(row=f"R12.9, {finding}.5", changed=f"the evidence of {one}: {plant.__doc__}", fixed=FIXED, **commands(checked, wrote, done))
    tell(first_rejecting_check=first)
    tell(expected=f"exit status 1 because {reason}, no credit in the report, and the comparison is pending", counted=sorted(counted))
    assert checked.status == 1, f"exit status {checked.status}: {checked.lines[-1]}"
    assert one in first and counted == set() and started, checked.said
    assert reason in runs[one]["why not"]


@SERIES
def test_r12_9_a_complete_series_holds_in_a_fresh_checkout(tell, fresh, series):
    made = fresh()
    checked, rows = made.spied("check", "--series", series), made.rows(series)
    how = collections.Counter("clean" if "-S" in command else "from the programs" for command in checked.started)
    tell(row="R12.9", changed="nothing", fixed=FIXED, **commands(checked), started=checked.started, evidence=record(made, series).packs)
    tell(expected="exit status 0, after both checks of each answer have run as new processes")
    assert checked.status == 0 and how == {"clean": len(finished(rows)), "from the programs": len(finished(rows))}, checked.said
