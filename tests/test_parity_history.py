"""The records that say which attempts there have to be. SYNTHETIC: every attempt here is made up, and no score counts one.

These are quick tests of one rule at a time. test_r12.py asks the same of the production commands, with genuine runs.
"""

import dataclasses
import io
import json
import subprocess
import tarfile

import candidate
import history
import pytest
import series
from history import HistoryError, Places

NAME = "one"
RECORD = series.now(NAME)
#: Three attempts of two comparisons.
FIRST, SECOND, THIRD = (f"20270101T00000{n}Z-{case}-{NAME}" for n, case in ((1, "s000-gcc"), (2, "s000-gcc"), (3, "strlen")))


class Book:
    """A repository of its own with a frozen series, its launches, its ledger and the packed files."""

    def __init__(self, top, monkeypatch):
        self.top, self.places = top, Places(top / "work", top / "ledgers", top / "published", top / "validated", top / "frozen.json", top)
        (top / "series").mkdir()
        monkeypatch.setattr(series, "SERIES", top / "series")
        (top / "series" / f"{NAME}.json").write_text(json.dumps(RECORD))
        self.git("init", "--quiet", "--initial-branch=main")
        for attempt in (FIRST, SECOND, THIRD):
            history.launch(NAME, RECORD, self.launched(attempt), self.places)
        self.keep([self.row(attempt) for attempt in (FIRST, SECOND, THIRD)])

    def git(self, *words):
        who = ["-c", "user.name=Nobody", "-c", "user.email=nobody@example.invalid", "-c", "commit.gpgsign=false"]
        return subprocess.run(["git", *who, *words], cwd=self.top, check=True, capture_output=True, text=True).stdout.strip()

    def launched(self, attempt, **changed):
        return {"attempt": attempt, "comparison": history.comparison_of(attempt), "budget": "standard", "commit": "c" * 40, **changed}

    def row(self, attempt, **changed):
        """A row of the ledger, and the packed file that goes with it."""
        folder = self.places.work / "attempts" / attempt
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "record.json").write_text(json.dumps({"attempt": attempt}))
        data = history.pack(folder, None, self.places.work)
        history.put(self.places.ledgers / f"{attempt}.tar.xz", data)
        said = {"state": "finished", "verdict": "EQUIVALENT", "pack": {"sha256": series.sha256(data), "bytes": len(data)}}
        return {**self.launched(attempt), **said, **changed}

    def keep(self, rows, **changed):
        record = {"schema": 2, "series": NAME, "frozen sha256": series.digest(RECORD), "attempts": rows, **changed}
        self.places.ledger(NAME).write_text(json.dumps(record))

    def commit(self):
        self.git("add", "ledgers", "series")
        self.git("commit", "--quiet", "--allow-empty", "--message=records")
        return self.git("rev-parse", "HEAD")

    def publish(self, **options):
        commit = self.commit()
        return history.publish(NAME, commit, commit, "ledgers", None, places=self.places, **options)

    def problems(self):
        found = history.gather(NAME, self.places)
        return found.problems + [problem for entry in found.entries.values() for problem in entry.problems]


@pytest.fixture
def book(tmp_path, monkeypatch):
    return Book(tmp_path, monkeypatch)


def test_records_that_fit_together_have_no_problem(book):
    assert book.problems() == []
    book.publish()
    assert book.problems() == [] and list(history.gather(NAME, book.places).entries) == [FIRST, SECOND, THIRD]


# ------------------------------------------------------------ the launches


def _changed(lines):
    return [lines[0], lines[1].replace(b"standard", b"long"), lines[2]]


@pytest.mark.parametrize(
    ("change", "words"),
    [
        (lambda lines: [lines[0], lines[2]], [f"line 2 of one.launches ({THIRD}) does not follow", f"{SECOND} is not among the launches"]),
        (lambda lines: [lines[1], lines[0], lines[2]], [f"line 1 of one.launches ({SECOND}) does not follow"]),
        (_changed, [f"line 3 of one.launches ({THIRD}) does not follow", f"{SECOND} was started with another budget"]),
        (lambda lines: [*lines[:2], lines[2][:40]], [f"{THIRD} is not among the launches"]),
        (lambda lines: [*lines[:2], lines[2].replace(b'"budget"', b'"attempt"')], ["line 3 of one.launches", f"{THIRD} is not among the launches"]),
    ],
    ids=["one is gone", "another order", "one is changed", "one is cut off", "a key twice"],
)
def test_a_log_of_launches_that_somebody_changed_is_noticed(book, change, words):
    path = book.places.launches(NAME)
    path.write_bytes(b"\n".join(change(path.read_bytes().splitlines())) + b"\n")
    said = book.problems()
    assert all(any(line.startswith(word) for line in said) for word in words), said


def test_an_attempt_that_starts_twice_is_noticed(book):
    """The second line is made here, because ``launch`` refuses to write it."""
    path = book.places.launches(NAME)
    lines = path.read_bytes().splitlines()
    again = {**book.launched(FIRST), "frozen sha256": series.digest(RECORD), "after": series.sha256(lines[-1])}
    path.write_bytes(b"\n".join([*lines, json.dumps(again).encode()]) + b"\n")
    assert book.problems() == [f"{FIRST} was started twice"]


def test_nothing_starts_under_a_name_that_is_taken(book):
    before = book.places.launches(NAME).read_bytes()
    with pytest.raises(FileExistsError, match=f"^{FIRST} was started already$"):
        history.launch(NAME, RECORD, book.launched(FIRST), book.places)
    assert book.places.launches(NAME).read_bytes() == before and book.problems() == []


def test_two_that_start_in_the_same_second_get_two_names(book, monkeypatch):
    """The name of an attempt has the time to the second. Another process takes it right before this one writes its line."""
    seconds, first, real = iter(["20270101T000009Z", "20270101T000010Z"]), [], history.launch

    def later(name, frozen, entry, places):
        if not first:
            first.append(entry["attempt"])
            real(name, frozen, entry, places)
            (places.work / "attempts" / entry["attempt"]).mkdir()
        real(name, frozen, entry, places)

    def run(command, log, environment, limit):
        log.write_text("UNKNOWN: nobody has looked\n")
        return {"command": command, "wall seconds": 0.0, "exit status": 2}

    for name, stand_in in (("_stamp", lambda: next(seconds)), ("measured", run)):
        monkeypatch.setattr(candidate, name, stand_in)
    monkeypatch.setattr(history, "launch", later)
    folder = candidate.attempt("strlen", "standard", RECORD, book.places, say=lambda _: None)
    assert [*first, folder.name] == [f"20270101T0000{second}Z-strlen-{NAME}" for second in ("09", "10")]
    assert book.problems() == [] and [p.name for p in history.folders(NAME, book.places)][-2:] == [*first, folder.name]


def test_the_end_of_a_log_is_protected_once_the_series_is_published(book):
    """Taking lines off the end breaks no chain. The inventory knows how many there were, and the last of them."""
    book.publish()
    path = book.places.launches(NAME)
    path.write_bytes(b"\n".join(path.read_bytes().splitlines()[:2]) + b"\n")
    assert book.problems() == ["one.launches does not begin with the 3 launches that were published"]


# --------------------------------------------------- the ledger and the inventory


@pytest.mark.parametrize(
    ("rows", "words"),
    [
        (lambda book, rows: rows[:2], f"{THIRD} was published, and it is gone from the ledger"),
        (lambda book, rows: [], f"{FIRST} was published, and it is gone from the ledger"),
        (lambda book, rows: [{**rows[0], "state": "timed_out"}, *rows[1:]], f"{FIRST} is not in the ledger as it was published: state"),
        (lambda book, rows: [{**rows[0], "pack": {"sha256": "0" * 64, "bytes": 1}}, *rows[1:]], f"{FIRST} is not in the ledger as it was published: pack"),
        (lambda book, rows: [*rows, rows[0]], f"{FIRST} is in one.json twice"),
        (lambda book, rows: [*rows, {"comparison": "strlen"}], "one.json has a row without an attempt"),
        (
            lambda book, rows: [*rows, book.row(f"20270101T000004Z-strlen-{NAME}")],
            f"20270101T000004Z-strlen-{NAME} is not among the launches of the series, so nobody knows how it came about",
        ),
        (lambda book, rows: [*rows, book.row("20270101T000004Z-strlen-two")], "20270101T000004Z-strlen-two does not have the name of an attempt"),
        (lambda book, rows: [*rows, book.row(f"20270101T000004Z-s999-gcc-{NAME}")], f"20270101T000004Z-s999-gcc-{NAME} is about 's999-gcc', and there is"),
        (lambda book, rows: [{**rows[0], "comparison": "strlen"}, *rows[1:]], f"{FIRST} is about s000-gcc, and a record says strlen"),
        (lambda book, rows: [{**rows[0], "commit": "d" * 40}, *rows[1:]], f"{FIRST} is not in the ledger as it was published: commit"),
    ],
    ids="one gone,all gone,another outcome,another file,twice,no name,never started,of another series,no such case,about another,another commit".split(","),
)
def test_a_ledger_that_does_not_fit_the_published_attempts_is_noticed(book, rows, words):
    book.publish()
    book.keep(rows(book, history.ledger(NAME, book.places)["attempts"]))
    said = book.problems()
    assert any(line.startswith(words) for line in said), said


def test_a_ledger_that_is_gone_or_for_another_series_is_noticed(book):
    book.publish()
    book.keep([], series="two")
    assert book.problems()[0].startswith("the ledger cannot be read: one.json is not the ledger of the series one")
    book.places.ledger(NAME).unlink()
    assert book.problems()[0] == "there is no one.json, and 3 attempts were published"


def test_a_packed_file_that_no_record_knows_is_noticed(book):
    """Somebody has taken a run off the ledger and off the log, and left its packed file."""
    extra = f"20270101T000004Z-strlen-{NAME}"
    (book.places.ledgers / f"{extra}.tar.xz").write_bytes(b"")
    assert book.problems() == [f"{extra} is not among the launches of the series, so nobody knows how it came about"]
    (book.places.ledgers / f"{extra}.tar.xz").unlink()
    book.publish()
    (book.places.ledgers / f"{extra[:-3]}two.tar.xz").write_bytes(b"")
    assert book.problems() == []


def test_a_series_is_on_the_list_as_long_as_any_record_has_a_run_of_it(book):
    """Nobody has to publish a series that went badly. But nobody can leave it out in silence, either."""
    assert history.names(book.places) == [NAME]
    book.places.ledger(NAME).unlink()
    assert history.names(book.places) == [NAME]
    book.places.launches(NAME).unlink()
    assert history.names(book.places) == []


@pytest.mark.parametrize("what", ["the file", "the pin", "both"])
def test_an_inventory_and_its_pin_go_together(book, what):
    """Whoever takes both away makes the series look as if nobody had published it. frozen.py checks the pins against the review and the commits."""
    book.publish()
    if what != "the pin":
        book.places.inventory(NAME).unlink()
    if what != "the file":
        book.places.pins.write_text(json.dumps({"published": {}}))
    words = {"the file": "published/one.json is gone, and frozen.json says", "the pin": "published/one.json is not the one that frozen.json names"}
    if what == "both":
        assert history.names(book.places) == [NAME] and book.problems() == []
        return
    assert history.names(book.places) == [NAME] and book.problems()[0].startswith(words[what])


def test_a_closed_series_never_changes(book, monkeypatch):
    """Once the tool is another one, no attempt can be added, and the ledger stays as it is to the last byte."""
    book.publish()
    monkeypatch.setattr(series, "source_digest", lambda *_: "0" * 64)
    assert history.gather(NAME, book.places).closed and book.problems() == []
    path = book.places.ledger(NAME)
    path.write_text(path.read_text() + "\n")
    assert book.problems() == ["one.json is not the one that was published. The series is closed, so it never changes"]
    extra = f"20270101T000004Z-strlen-{NAME}"
    history.launch(NAME, RECORD, book.launched(extra), book.places)
    book.keep([*history.ledger(NAME, book.places)["attempts"], book.row(extra)])
    assert f"{extra} was never published, and the series one is closed" in book.problems()


# --------------------------------------------------------- the packed files


def _pack(*members):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:xz") as out:
        for name, kind in members:
            entry = tarfile.TarInfo(name)
            entry.type, entry.linkname = kind, "/etc/hostname"
            out.addfile(entry, io.BytesIO())
    return data.getvalue()


@pytest.mark.parametrize(
    "member",
    [
        (f"attempts/{SECOND}/record.json", tarfile.REGTYPE),
        (f"attempts/{FIRST}/../{SECOND}/record.json", tarfile.REGTYPE),
        (f"/attempts/{FIRST}/record.json", tarfile.REGTYPE),
        (f"attempts/{FIRST}/record.json", tarfile.SYMTYPE),
        (f"attempts/{FIRST}/record.json", tarfile.LNKTYPE),
        (f"attempts/{FIRST}", tarfile.REGTYPE),
        ("notes.txt", tarfile.REGTYPE),
        (f"attempts/{FIRST}/verify.json", tarfile.REGTYPE),
    ],
    ids=["of another attempt", "a way out", "from the root", "a link", "a hard link", "in place of the folder", "beside it", "twice"],
)
def test_a_packed_file_has_one_attempt_and_nothing_else(tmp_path, member):
    data = _pack((f"attempts/{FIRST}/verify.json", tarfile.REGTYPE), member)
    with pytest.raises(HistoryError, match="has something that does not belong there"):
        history.unpack(data, FIRST, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_packed_file_without_the_attempt_is_refused(tmp_path):
    with pytest.raises(HistoryError, match="does not have the attempt"):
        history.unpack(_pack((f"checks/{FIRST}/clean.json", tarfile.REGTYPE)), FIRST, tmp_path)


def test_the_same_files_give_the_same_packed_file(book, tmp_path):
    folder = book.places.work / "attempts" / FIRST
    data = history.pack(folder, None, book.places.work)
    assert data == history.pack(folder, None, book.places.work) and history.same(folder, data)
    (folder / "more").write_text("")
    assert not history.same(folder, data)


def test_a_packed_file_comes_from_the_commit_that_the_inventory_names(book, tmp_path):
    """A clone that has neither the file nor the commit gets the commit, and the file still has to have its digest."""
    entries = book.publish() and history.gather(NAME, book.places)
    path = book.places.ledgers / f"{FIRST}.tar.xz"
    genuine = path.read_bytes()
    path.unlink()
    assert history.packed(entries.entries[FIRST], entries.inventory, book.places) == genuine
    other = tmp_path / "other"
    subprocess.run(["git", "init", "--quiet", other], check=True)
    subprocess.run(["git", "remote", "add", "origin", book.top], cwd=other, check=True)
    there = Places(other / "work", other / "ledgers", book.places.published, book.places.validated, book.places.pins, other)
    with pytest.raises(history.Missing, match=r"is not here\. Commit [0-9a-f]+ has it"):
        history.packed(entries.entries[FIRST], entries.inventory, there)
    assert history.fetch(entries, there) == [] and history.packed(entries.entries[FIRST], entries.inventory, there) == genuine
    entries.entries[FIRST].row["pack"]["sha256"] = "0" * 64
    with pytest.raises(HistoryError, match="is not the one on record"):
        history.packed(entries.entries[FIRST], entries.inventory, there)


def test_only_a_commit_with_the_genuine_file_is_named(book, tmp_path):
    """Whoever meets another file wants to know where the genuine one is. That is not always the commit in the inventory."""
    path = book.places.ledgers / f"{FIRST}.tar.xz"
    genuine, published = path.read_bytes(), book.publish()["packs"]["commit"]
    path.write_bytes(genuine + b"0")
    forged = book.commit()

    def said(places):
        entries = history.gather(NAME, places)
        with pytest.raises(HistoryError, match="is not the one on record") as problem:
            history.packed(entries.entries[FIRST], entries.inventory, places)
        return str(problem.value).partition(" is not the one on record")[2]

    assert said(book.places) == f". Commit {published} has the genuine one"
    # A clone without this commit cannot look.
    subprocess.run(["git", "init", "--quiet", tmp_path / "other"], check=True)
    assert said(dataclasses.replace(book.places, clone=tmp_path / "other")) == f". It was published in commit {published}"
    # The inventory names a commit that has the other file as well.
    inventory = json.loads(book.places.inventory(NAME).read_text())
    inventory["packs"]["commit"] = forged
    book.places.inventory(NAME).write_text(json.dumps(inventory))
    book.places.pins.write_text(json.dumps({"published": {NAME: series.sha256(book.places.inventory(NAME).read_bytes())}}))
    assert said(book.places) == ""


def test_a_packed_file_that_nobody_can_get_is_named(book, tmp_path):
    entries = book.publish() and history.gather(NAME, book.places)
    other = tmp_path / "other"
    subprocess.run(["git", "init", "--quiet", other], check=True)
    subprocess.run(["git", "remote", "add", "origin", tmp_path / "nowhere"], cwd=other, check=True)
    there = Places(other / "work", other / "ledgers", book.places.published, book.places.validated, book.places.pins, other)
    said = history.fetch(entries, there)
    assert [line.split(" cannot be had from ")[0] for line in said] == [f"the packed file of {one}" for one in (FIRST, SECOND, THIRD)]
    assert history.fetch(entries, there, only=[SECOND]) == [said[1]], "whoever needs one of them hears nothing about the others"


# -------------------------------------------------------------- publishing


def _lose(book):
    book.keep(history.ledger(NAME, book.places)["attempts"][:2])


def _alter(book):
    rows = history.ledger(NAME, book.places)["attempts"]
    book.keep([{**rows[0], "verdict": "DIFFERENT"}, *rows[1:]])


def _repack(book):
    (book.places.ledgers / f"{SECOND}.tar.xz").write_bytes(b"something else")


def _unlist(book):
    """Take the last attempt off the ledger and the launches as well."""
    _lose(book)
    path = book.places.launches(NAME)
    path.write_bytes(b"".join(path.read_bytes().splitlines(keepends=True)[:2]))


@pytest.mark.parametrize(
    ("before", "change", "words"),
    [
        (False, _lose, f"{THIRD} was started, and the ledger does not have it"),
        (True, _unlist, f"the series was published with something else: {THIRD}"),
        (True, _alter, f"the series was published with something else: {FIRST} / verdict"),
        (False, _repack, f"does not have the packed file of {SECOND} that is on record"),
    ],
    ids=["a started attempt", "a published attempt", "a changed outcome", "a changed file"],
)
def test_nothing_can_be_published_over_what_was_there(book, before, change, words):
    if before:
        book.publish()
    was = [path.read_bytes() if path.is_file() else b"" for path in (book.places.inventory(NAME), book.places.pins)]
    change(book)
    with pytest.raises(HistoryError, match=words):
        book.publish()
    assert [path.read_bytes() if path.is_file() else b"" for path in (book.places.inventory(NAME), book.places.pins)] == was


def test_a_ledger_is_published_only_as_a_commit_has_it(book):
    commit = book.commit()
    _alter(book)
    with pytest.raises(HistoryError, match=r"ledgers/one\.json is not the one in commit"):
        history.publish(NAME, commit, commit, "ledgers", None, places=book.places)


def test_an_attempt_can_be_added_and_published_again(book):
    book.publish()
    extra = f"20270101T000004Z-strlen-{NAME}"
    history.launch(NAME, RECORD, book.launched(extra), book.places)
    book.keep([*history.ledger(NAME, book.places)["attempts"], book.row(extra)])
    assert book.problems() == []
    assert list(book.publish()["attempts"]) == [FIRST, SECOND, THIRD, extra] and book.problems() == []


# --------------------------------------------------------------- one file


def test_a_reader_never_finds_half_a_file(tmp_path, monkeypatch):
    path = tmp_path / "ledger.json"
    history.put(path, b"before")
    with monkeypatch.context() as patch:
        patch.setattr(history.os, "replace", lambda *_: (_ for _ in ()).throw(OSError("no more")))
        with pytest.raises(OSError, match="no more"):
            history.put(path, b"after")
    assert path.read_bytes() == b"before"
    history.put(path, b"after")
    assert path.read_bytes() == b"after"


@pytest.mark.parametrize("text", ['{"attempts": [], "attempts": []}', '{"a": NaN}', "[]", "{"], ids=["a key twice", "not a number", "no table", "cut off"])
def test_a_record_has_one_meaning_or_none(tmp_path, text):
    path = tmp_path / "ledger.json"
    path.write_text(text)
    with pytest.raises(ValueError, match=r"ledger\.json "):
        history.table(path)
