"""R12 again: whatever is at the place of a packed file stays there.

The second review of PR 5 found that collecting the launches of the authors' checker could write over an archive that is
there already. Collecting the runs of our own tool had the same fault. ``parity/candidate.py`` wrote a scratch copy and
renamed it, and a renaming replaces whatever has the name by then. So the evidence of another run could disappear
without a word, and the command returned success.

As in ``test_r12.py``, every test works in a throwaway clone and types the commands that a user would. ``places`` is a
small series there. It asks for one comparison, and has two published runs. Two more runs wait for ``collect``: one that
was out of time after a second, and one with the answer DIFFERENT. The archives of the other writer are made here and
not by the tool. Nothing from here goes into a score.
"""

import dataclasses
import io
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tarfile

import disposable
import pytest
from disposable import LEDGERS, LOCAL, ROOT, clone, sha256

pytest_plugins = ["telling"]

SERIES, COMPARISON = "places", ["vdotr-gcc", "--variant", "wrong-sum"]
COLLECT = ["collect", "--series", SERIES, "--packs", LEDGERS]


def build(folder):
    made = clone(ROOT, folder)
    disposable.freeze(made, SERIES, ["vdotr-gcc-wrong-sum"], ["short", "standard"])
    for last in (False, True):
        done = made.candidate("run", *COMPARISON)
        assert done.status == 0, done
        if not last:
            disposable.publish(made, SERIES)
    made.commit("Two more runs have started")


@pytest.fixture(scope="session")
def ran(tmp_path_factory):
    return disposable.shared(tmp_path_factory, SERIES, build)


@pytest.fixture
def made(ran, tmp_path):
    """A clone with two runs that wait. Everything else in it is committed."""
    found = clone(ran, tmp_path / "clone")
    for one in waiting(disposable.Clone(ran)):
        shutil.copytree(ran / LOCAL / one, found.root / LOCAL / one)
    yield found
    found.gone()


def waiting(made):
    """The run that was out of time, and the one with an answer."""
    return sorted(set(made.local()) - made.rows(SERIES).keys())


def files(folder, inside):
    """The files of a run, under the names that they have in a packed file."""
    return {f"{inside}/{path.relative_to(folder).as_posix()}": path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def archive(contents):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:xz", format=tarfile.PAX_FORMAT) as out:
        for name, content in contents.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(content)
            out.addfile(entry, io.BytesIO(content))
    return data.getvalue()


def another_answer(made, early, late):
    """Somebody else says that the run was out of time."""
    return archive(files(made.root / LOCAL / early, f"attempts/{late}"))


def the_same_run(made, late):
    """Somebody else has packed this very run, without a check of it."""
    return archive(files(made.root / LOCAL / late, f"attempts/{late}"))


def records(made):
    """Everything on record in the clone: a digest for each file, and what each link leads to."""
    found = {}
    for path in sorted((made.root / "parity").rglob("*")):
        if "__pycache__" not in path.parts and (path.is_symlink() or path.is_file()):
            found[path.relative_to(made.root).as_posix()] = f"to {path.readlink()}" if path.is_symlink() else sha256(path.read_bytes())
    return found


def complete(made, early, late):
    """Both runs are on record with their answers, and each row names the archive that is at its place."""
    rows = made.rows(SERIES)
    answers = [(rows.get(one, {}).get("state"), rows.get(one, {}).get("verdict")) for one in (early, late)]
    fits = [rows[one]["pack"]["sha256"] == sha256((made.root / LEDGERS / f"{one}.tar.xz").read_bytes()) for one in (early, late) if one in rows]
    return len(rows) == 4 and answers == [("timed_out", None), ("finished", "DIFFERENT")] and fits == [True, True]


THERE = {
    "another answer": lambda made, early, late: another_answer(made, early, late),
    "one more file": lambda made, early, late: archive(files(made.root / LOCAL / late, f"attempts/{late}") | {f"attempts/{late}/note": b"it was me\n"}),
    "a published archive": lambda made, early, late: (made.root / LEDGERS / f"{min(made.rows(SERIES))}.tar.xz").read_bytes(),
    "a part of the same archive": lambda made, early, late: the_same_run(made, late)[:-100],
    "an empty file": lambda made, early, late: b"",
    "a link to a published archive": lambda made, early, late: f"{min(made.rows(SERIES))}.tar.xz",
    "a link to nothing": lambda made, early, late: "nothing.tar.xz",
    "a folder": lambda made, early, late: None,
}


@pytest.mark.parametrize("what", THERE)
def test_a_place_that_is_taken_stays_as_it_is(tell, made, what):
    """The place of the second run is taken before ``collect`` starts. The place of the first one is free, and stays free."""
    early, late = waiting(made)
    path, there = made.root / LEDGERS / f"{late}.tar.xz", THERE[what](made, early, late)
    if isinstance(there, bytes):
        path.write_bytes(there)
    elif there:
        path.symlink_to(there)
    else:
        path.mkdir()
    before = records(made)
    done, again = made.candidate(*COLLECT), made.candidate(*COLLECT)
    after = records(made)
    tell(changed=f"at the place of {late} there is {what}", command=[done.command, again.command], exit_status=[done.status, again.status])
    tell(said=[done.lines, again.lines], expected="both times exit status 3 with the name of the run, and no file is written, changed or gone")
    assert after == before, sorted({*before.items()} ^ {*after.items()})
    assert path.is_dir() == (there is None)
    for one in (done, again):
        assert one.status == 3 and "nothing was written" in one.said and f"{late} is not packed, because its place is taken" in one.said, one
        assert early not in one.said and "Traceback" not in one.said


def test_when_the_place_is_free_again_both_runs_are_collected(tell, made):
    """The way out. The other archive goes, and nothing else has to be mended."""
    early, late = waiting(made)
    path = made.root / LEDGERS / f"{late}.tar.xz"
    path.write_bytes(another_answer(made, early, late))
    refused = made.candidate(*COLLECT)
    path.unlink()
    done, checked = made.candidate(*COLLECT), made.candidate("check", "--series", SERIES)
    tell(changed="another archive was at the place of a run, and it is gone", command=[refused.command, done.command, checked.command])
    tell(exit_status=[refused.status, done.status, checked.status], expected="a refusal, and then both runs on record, and a check that passes")
    assert done.status == checked.status == 0 and complete(made, early, late), done.said + checked.said
    assert refused.status == 3


@pytest.mark.parametrize("which", ["the first run", "the second run"])
def test_somebody_takes_the_place_at_the_last_moment(tell, made, tmp_path, which):
    """The other archive comes right before the call that puts ours there, whichever call that is. So no look can find it."""
    early, late = waiting(made)
    one, other = (early, late) if which == "the first run" else (late, early)
    data = another_answer(made, other, one)
    (tmp_path / "other").write_bytes(data)
    before = records(made)
    done = spied(made, tmp_path / "other", one)
    after = records(made)
    path = (LEDGERS / f"{one}.tar.xz").as_posix()
    new = {name: value for name, value in after.items() if before.get(name) != value}
    tell(changed=f"another archive of {one} appears after collect has looked", command=done.command, exit_status=done.status, said=done.lines)
    tell(expected="exit status 3 with the name of the run, the other archive byte for byte, and no change of the ledger", new=new)
    assert (made.root / path).read_bytes() == data, "the other archive is gone"
    assert new.keys() - {(LEDGERS / f"{early}.tar.xz").as_posix()} == {path} - {(LEDGERS / f"{early}.tar.xz").as_posix()} and before.items() <= after.items()
    assert done.status == 3 and "the ledger stays as it was" in done.said and f"{one} is not packed, because its place is taken" in done.said, done


def spied(made, other, one):
    """``collect``, and right before it puts the packed file of a run at its place, another file is there."""
    path = f"{made.root / 'src'}:{made.root / 'tests' / 'spying'}"
    around = {"PYTHONPATH": path, "INVEXALIGN_STOP": f"taking {one}.tar.xz", "INVEXALIGN_OTHER": str(other)}
    done = made.do(sys.executable, "parity/candidate.py", *COLLECT, **around)
    return dataclasses.replace(done, command=done.command.replace(path, "src:tests/spying").replace(str(other), "OTHER"))


def test_somebody_else_has_packed_the_same_run_at_the_last_moment(tell, made, tmp_path):
    """Then there is no contradiction. The ledger names the archive that is there, and it stays."""
    early, late = waiting(made)
    data = the_same_run(made, late)
    (tmp_path / "other").write_bytes(data)
    done = spied(made, tmp_path / "other", late)
    checked = made.candidate("check", "--series", SERIES)
    tell(changed=f"somebody else has packed {late}, after collect has looked", command=[done.command, checked.command])
    tell(exit_status=[done.status, checked.status])
    tell(expected="the other archive byte for byte, its digest in the ledger, and a check that passes")
    assert (made.root / LEDGERS / f"{late}.tar.xz").read_bytes() == data, "the other archive is gone"
    assert done.status == checked.status == 0 and complete(made, early, late), done.said + checked.said


def test_after_a_stop_the_archives_that_are_there_stay(tell, made):
    """The process is killed after it has packed both runs, and before the ledger has them. The next try finds both archives."""
    early, late = waiting(made)
    cut = made.spied(*COLLECT, stop=f"renaming {SERIES}.json")
    packs = made.packs()
    again, checked = made.candidate(*COLLECT), made.candidate("check", "--series", SERIES)
    tell(changed="the process was killed before it wrote the ledger", command=[cut.command, again.command, checked.command])
    tell(exit_status=[cut.status, again.status, checked.status], expected="the next try takes the archives as they are, and the check passes")
    assert cut.status < 0 and {f"{early}.tar.xz", f"{late}.tar.xz"} <= packs.keys(), cut
    assert made.packs() == packs, "an archive was written over"
    assert again.status == checked.status == 0 and complete(made, early, late), again.said + checked.said


def test_two_collect_at_once_and_agree(tell, made):
    """Both pack the same runs at the same time. Whoever is second takes the archive of the first."""
    early, late = waiting(made)
    crew = [started(made, PYTHONPATH=str(made.root / "src")) for _ in range(2)]
    said = [one.communicate()[0] for one in crew]
    checked = made.candidate("check", "--series", SERIES)
    tell(changed="two processes collect the same runs at once", exit_status=[one.returncode for one in crew], said=[one.splitlines() for one in said])
    tell(expected="both end well, each row of the ledger names the archive that is there, and the check passes", check=checked.lines)
    assert [one.returncode for one in crew] == [0, 0] and complete(made, early, late), said
    assert checked.status == 0, checked.said


def test_a_run_that_is_collected_meanwhile_stays_on_record(tell, made, tmp_path):
    """One ``collect`` has read the ledger and is about to write the new one. Then another one adds a run that has just ended."""
    early, late = waiting(made)
    (made.root / LOCAL / late).rename(tmp_path / late)
    path = f"{made.root / 'src'}:{made.root / 'tests' / 'spying'}"
    slow = started(made, PYTHONPATH=path, INVEXALIGN_STOP=f"pausing {SERIES}.json")
    assert os.WIFSTOPPED(os.waitpid(slow.pid, os.WUNTRACED)[1])
    (tmp_path / late).rename(made.root / LOCAL / late)
    fast = started(made, PYTHONPATH=str(made.root / "src"))
    try:
        said = [fast.communicate(timeout=20)[0]]
    except subprocess.TimeoutExpired:
        said = []  # It waits for the other one.
    os.kill(slow.pid, signal.SIGCONT)
    said += [one.communicate()[0] for one in ([slow] if said else [slow, fast])]
    checked = made.candidate("check", "--series", SERIES)
    tell(changed=f"{late} ends and is collected while another collect is about to write the ledger", said=[one.splitlines() for one in said])
    tell(expected="both runs on record, and a check that passes", check=checked.lines, exit_status=[slow.returncode, fast.returncode, checked.status])
    assert complete(made, early, late), f"on record are {sorted(made.rows(SERIES))}"
    assert fast.returncode == checked.status == 0, checked.said


def started(made, **around):
    """``collect`` in a process of its own, next to whatever else happens in the clone."""
    words = [sys.executable, "parity/candidate.py", *map(str, COLLECT)]
    env = {**os.environ, **disposable.AUTHOR, "INVEXALIGN_BITWUZLA": disposable.find_bitwuzla().path, **around}
    return subprocess.Popen(words, cwd=made.root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def test_the_clone_has_two_runs_that_wait(tell, made):
    """The control: with free places both are packed, and a second ``collect`` changes nothing."""
    early, late = waiting(made)
    before = records(made)
    first, once = made.candidate(*COLLECT), records(made)
    second, twice = made.candidate(*COLLECT), records(made)
    tell(changed="nothing", command=[first.command, second.command], exit_status=[first.status, second.status], expected="four runs on record, both times")
    assert first.status == second.status == 0 and complete(made, early, late), first.said + second.said
    changed = {name for name, value in before.items() if once.get(name) != value}
    validated = {name for name in changed if pathlib.PurePath(name).parent.name == "validated"}
    assert changed - validated == {(LEDGERS / f"{SERIES}.json").as_posix()} and once == twice
    assert json.loads((made.root / "parity" / "frozen.json").read_text())["published"][SERIES]
