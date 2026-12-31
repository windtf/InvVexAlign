"""A run of the authors' checker counts only if its records are whole, unchanged, and fit together."""

import errno
import functools
import hashlib
import io
import json
import lzma
import os
import pathlib
import random
import re
import resource
import shlex
import shutil
import subprocess
import sys
import tarfile
import time
from collections import Counter

import checker
import contracts
import pytest
import report
import success

PACK = next(checker.PACKS.glob("*-paper_example-main.tar.xz"))
REAL = checker.unpack(PACK.read_bytes())
LOG = lzma.decompress(REAL["stdout.xz"]).decode()


def sealed(files):
    """The records with a seal that fits them, as if the script had written them this way."""
    files = {name: data for name, data in files.items() if name != "complete" and data is not None}
    seal = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items()))
    return {**files, "complete": seal.encode()}


def changed(**records):
    """The real run with some records replaced. An underscore stands for a dot, ``None`` drops the record."""
    fresh = {name.replace("_", "."): data.encode() if isinstance(data, str) else data for name, data in records.items()}
    return sealed({**REAL, **fresh})


def with_log(log):
    return changed(stdout_xz=lzma.compress(log.encode()))


def request(**facts):
    return changed(request_json=json.dumps({**json.loads(REAL["request.json"]), **facts}))


def test_the_real_run_counts():
    found = checker.judge(REAL)
    assert (found["state"], found["answer"]) == ("finished", "equivalent")
    assert found["limits"] == {"address space kB": 12_000_000, "seconds": 3600, "core": 3}
    # The seal that the script wrote is the same as the one that these tests write.
    assert checker.judge(sealed(REAL)) == found
    assert checker.eligible(checker.entry(REAL, PACK.read_bytes()))


def refused(files, reason):
    found = checker.judge(files)
    assert found["state"] == "invalid_evidence", found
    assert reason in found["reason"], found["reason"]
    assert "answer" not in found


@pytest.mark.parametrize("name", sorted(REAL.keys() - {"complete"}))
def test_a_record_that_is_changed_later_or_missing_spoils_the_run(name):
    refused({**REAL, name: REAL[name] + b" "}, "was changed after the run" if name != "request.json" else "")
    refused({key: data for key, data in REAL.items() if key != name}, "" if name == "request.json" else "the seal does not list exactly")


def test_a_record_that_nobody_sealed_spoils_the_run():
    refused({**REAL, "note": b"equivalent"}, "the seal does not list exactly")
    refused({name: data for name, data in REAL.items() if name != "complete"}, "no record 'complete'")


LAST = "Equivalent: yes"


@pytest.mark.parametrize(
    "log, reason",
    [
        (LOG.replace(LAST, ""), "does not end with one answer"),
        (LOG[: len(LOG) // 2], "does not end with one answer"),
        (LOG + "\nstill working\n", "does not end with one answer"),
        (LOG + "\nEquivalent: no\n", "does not end with one answer"),
        (LOG.replace(LAST, "Equivalent: maybe"), "unknown answer 'maybe'"),
        (LOG.replace("VERSION: 2e7707b", "VERSION: 709ce81"), "another revision of the checker"),
        (LOG.replace("notl", "negl"), "shows other code than opt1/bitflip"),
        (LOG.replace("Rewrite", "Another", 1), "shows other code than opt1/bitflip"),
    ],
    ids=["no answer", "cut in half", "goes on after the answer", "two answers", "unknown answer", "stale", "other code", "no listing"],
)
def test_a_log_that_is_cut_stale_or_contradictory_gives_no_answer(log, reason):
    assert log != LOG
    refused(with_log(log), reason)


def test_a_success_marker_does_not_outweigh_the_exit_status():
    refused(changed(status="1\n"), "has an answer, but the exit status is 1")
    refused(changed(status="139\n"), "has an answer, but the exit status is 139")
    late = REAL["time"].decode().replace("0:08.56", "1:00:00").replace("Exit status: 0", "Exit status: 124")
    late_end = changed(status="124\n", time=late, finished="2026-12-28T13:41:04.600Z\n")
    refused(late_end, "has an answer, but the run was stopped at its limit")
    refused(changed(time=REAL["time"].decode().replace("Exit status: 0", "Exit status: 1")), "the exit status is recorded in two ways")


def test_the_run_must_be_of_the_right_files():
    inputs = json.loads(REAL["request.json"])["inputs"]
    other = {**inputs, "opt1/bitflip.s": "0" * 64}
    listed = "".join(f"{digest}  {path}\n" for path, digest in other.items())
    refused(changed(request_json=json.dumps({**json.loads(REAL["request.json"]), "inputs": other}), inputs_sha256=listed), "loaded other files")
    refused(changed(inputs_sha256=listed), "the inputs that were checked are not the ones that were asked for")
    for when in ("inputs_before", "inputs_after"):
        spoiled = REAL[when.replace("_", ".")].decode().replace("bitflip.s: OK", "bitflip.s: FAILED")
        refused(changed(**{when: spoiled}), "does not confirm every input")


def test_the_run_must_be_what_the_request_says():
    command = json.loads(REAL["request.json"])["command"]
    refused(request(command=[*command, "--verify_nacl"]), "the command that ran is not the one")
    refused(changed(command=shlex.join(command[:-2])), "the command that ran is not the one")
    refused(request(core=2), "not restricted to the one core")
    refused(changed(cpus="Cpus_allowed_list:\t0-3\n"), "not restricted to the one core")
    larger = {"budget": {"seconds": 3600, "kilobytes": 24_000_000}, "series": "larger", "attempt": "20261228T124103Z-paper_example-larger"}
    refused(request(**larger), "the address space was not limited")
    refused(changed(limits=REAL["limits"].decode().replace("12288000000", "unlimited  ")), "the address space was not limited")
    refused(changed(identity=REAL["identity"].decode().replace("2e7707b", "709ce81")), "another build of the checker")
    refused(changed(finished="2026-12-28T13:41:13Z\n"), "the times of the run contradict each other")


CUT = LOG[: LOG.index("COLLECTING DATA") + 16]


def crashed(status, stderr="", peak=35_000):
    memory = f"second pid name VmPeak VmSize VmHWM VmRSS VmSwap\n5 {REAL['pid'].decode().strip()} stoke_debug_ver {peak} 1 1 1 0\n"
    time = REAL["time"].decode().replace("Exit status: 0", f"Exit status: {status}")
    if status > 128:
        time = f"Command terminated by signal {status - 128}\n{time}"
    return checker.judge(
        changed(status=f"{status}\n", time=time, memory=memory, stdout_xz=lzma.compress(CUT.encode()), stderr_xz=lzma.compress(stderr.encode()))
    )


def test_a_run_that_ends_early_is_a_result_without_an_answer():
    assert crashed(139)["state"] == "crashed"
    assert "signal 11" in crashed(139)["reason"]
    assert "suspected" not in crashed(139)
    assert crashed(134, stderr="terminate called after throwing an instance of 'std::bad_alloc'")["state"] == "out_of_memory"
    assert crashed(1, stderr="Out of memory!")["state"] == "out_of_memory"
    assert not any("answer" in crashed(status) for status in (1, 134, 139))


def test_a_crash_next_to_the_memory_limit_is_a_crash_with_its_signal():
    """What the process had in use is a hint, and not a reason. Only the tool itself can say that its memory ran out."""
    near = crashed(139, peak=11_990_000)
    assert near["state"] == "crashed"
    assert near["reason"].startswith("signal 11, at most 11,990,000 of 12,000,000 kB in use.")
    assert near["suspected"].startswith("no memory left")
    # The samples can miss the last growth. The peak of the resident memory does not.
    grown = REAL["time"].decode().replace("Exit status: 0", "Exit status: 139")
    grown = re.sub(r"(Maximum resident set size \(kbytes\): )\d+", r"\g<1>11850000", f"Command terminated by signal 11\n{grown}")
    late = checker.judge(changed(status="139\n", time=grown, stdout_xz=lzma.compress(CUT.encode())))
    assert (late["state"], late["reason"][:51]) == ("crashed", "signal 11, at most 11,850,000 of 12,000,000 kB in u")
    assert "suspected" in late
    said = crashed(134, peak=11_990_000, stderr="terminate called after throwing an instance of 'std::bad_alloc'")
    assert said["state"] == "out_of_memory"
    assert "suspected" not in said


def test_only_the_time_limit_makes_a_timeout():
    time = REAL["time"].decode().replace("0:08.56", "1:00:00").replace("Exit status: 0", "Exit status: 124")
    late = changed(status="124\n", time=time, finished="2026-12-28T13:41:04.600Z\n", stdout_xz=lzma.compress(CUT.encode()))
    assert checker.judge(late)["state"] == "timed_out"
    # A run that somebody stopped after a few seconds has the same status, and has not used up its time.
    early = changed(status="124\n", time=REAL["time"].decode().replace("Exit status: 0", "Exit status: 124"), stdout_xz=lzma.compress(CUT.encode()))
    assert checker.judge(early)["state"] == "crashed"


def test_a_run_that_never_started_is_not_an_attempt():
    kept = {name: REAL[name] for name in ("request.json", "command", "inputs.sha256")}
    files = sealed({**kept, "blocked": b"an input is not the one that was asked for\n"})
    row = checker.entry(files, b"")
    assert row["state"] == "blocked_before_start"
    assert not checker.eligible(row)
    assert checker.summary([row])["attempted"] == 0
    refused(sealed({**files, "started": b"2026-12-28T12:41:04Z\n"}), "an input is not the one")


# --------------------------------- records that fit together, about something else

COMMAND = json.loads(REAL["request.json"])["command"]
NARROW = [word.replace("268435455", "1") for word in COMMAND]
SHOWN = "(t_%rsi<268435455&t_%rdi<1152921504606846975)"


def timed(command=None, seconds=3600, core=3):
    """The record of GNU time, with another command."""
    was, now = "--kill-after=60 3600 taskset -c 3 ", f"--kill-after=60 {seconds} taskset -c {core} "
    text = REAL["time"].decode().replace(was, now)
    return text.replace(" ".join(COMMAND), " ".join(command or COMMAND))


def test_the_copies_change_what_they_say_they_change():
    assert NARROW != COMMAND
    assert LOG.count(SHOWN) >= 2
    assert timed() == REAL["time"].decode()
    assert len({timed(), timed(NARROW), timed(seconds=3), timed(core=2)}) == 4


def test_a_log_without_its_trace_shows_no_proof():
    """The listings and the last line are not enough. This is the copy of 1,075 bytes from the review."""
    listing = LOG[: LOG.index("COLLECTING DATA")]
    short = f"{listing}\n{LAST}\n"
    assert len(LOG) > 400 * len(short)
    refused(with_log(short), "says that the programs are equivalent, but it shows no finished proof")
    # With the alignment, but without the answers of the solver:
    whole = listing + LOG[LOG.rindex(success.DONE) :]
    refused(with_log(whole), "but nothing shows that (0, 0) leads to")


def test_a_narrower_theorem_is_not_the_one_that_was_asked_for():
    asked = {**json.loads(REAL["request.json"]), "command": NARROW}
    both = {"request_json": json.dumps(asked), "command": shlex.join(NARROW)}
    refused(changed(**both), "the command is not the one that the contract calls for")
    refused(changed(**both, time=timed(NARROW), stdout_xz=lzma.compress(LOG.replace("268435455", "1").encode())), "not the one that the contract calls for")
    # One copy alone contradicts the others, wherever it is.
    refused(request(command=NARROW), "the command that ran is not the one that was asked for")
    refused(changed(command=shlex.join(NARROW)), "the command that ran is not the one that was asked for")
    refused(changed(time=timed(NARROW)), "the command that was measured is not the one that was asked for")
    refused(with_log(LOG.replace("268435455", "1")), "its proof does not start from the assumption")


@pytest.mark.parametrize(
    "facts, reason",
    [
        ({"contract": {"version": 1, "sha256": contracts.contract("strlen").digest}}, "about another contract"),
        ({"contract": {"version": 7, "sha256": contracts.contract("paper_example").digest}}, "about another contract"),
        ({"case": "s000-gcc"}, "about another contract"),
        ({"case": "s999-gcc"}, "there is no comparison 's999-gcc'"),
        ({"search": {**contracts.search("paper_example").effective(), "seed": 7}}, "the settings of the search"),
        ({"image": "0" * 64}, "in another image"),
        ({"series": "larger"}, "has a budget that does not belong to it"),
        ({"budget": {"seconds": 7200, "kilobytes": 12_000_000}}, "has a budget that does not belong to it"),
        ({"attempt": "20261228T124103Z-strlen-main"}, "has the name of another one"),
        ({"attempt": "20261228T124103Z-paper_example-early"}, "has the name of another one"),
    ],
    ids=["contract", "version", "case", "unknown case", "seed", "image", "series", "budget", "name", "name of the series"],
)
def test_the_request_is_held_against_what_is_known_outside_the_run(facts, reason):
    refused(request(**facts), reason)


def test_a_run_for_an_earlier_version_keeps_its_identity():
    """The real run was made for version 1. Only words about the authors' tool have changed since then."""
    row, today = checker.entry(REAL, PACK.read_bytes()), contracts.contract("paper_example")
    assert row["contract"] == json.loads(REAL["request.json"])["contract"] == {"version": 1, "sha256": contracts.earlier("paper_example")[1].digest}
    assert row["contract today"] == {"version": today.version, "sha256": today.digest}
    assert row["reworded since"] == ["addresses"]
    assert checker.eligible(row)


def test_a_run_for_today_s_version_needs_no_remark():
    today = contracts.contract("paper_example")
    row = checker.entry(request(contract={"version": today.version, "sha256": today.digest}), b"")
    assert row["state"] == "finished" and not {"contract today", "reworded since"} & row.keys()


def test_what_was_measured_has_to_be_what_was_asked_for():
    refused(changed(time=timed(seconds=3)), "the command that was measured is not the one that was asked for")
    refused(changed(time=timed(core=2)), "the command that was measured is not the one that was asked for")
    refused(changed(time=REAL["time"].decode().replace("; exec ", "; sleep 1; exec ")), "the command that was measured is not the one that was asked for")
    # The samples name the program of the process that wrote its number down.
    refused(changed(memory=REAL["memory"].decode().replace("stoke_debug_ver", "true")), "the process that was measured ran true")
    refused(changed(pid="1\n"), "the process that was measured ran nothing")
    late = REAL["time"].decode().replace("0:08.56", "2:00:00")
    refused(changed(time=late, finished="2026-12-28T14:41:04.600Z\n"), "the run took longer than its limit allows")


def test_the_seed_that_was_drawn_is_kept_beside_the_one_that_was_asked_for():
    found = checker.judge(REAL)
    assert found["seed"] == {"asked": 0, "used": 18446744073705752361}
    row = next(line for line in LOG.splitlines() if line.startswith("Seeding with "))
    refused(with_log(LOG.replace(row + "\n", "")), "does not say with which seed it began")


def test_what_a_proof_shows_is_kept_with_its_answer():
    proof = checker.judge(REAL)["proof"]
    assert (proof["nodes"], proof["edges"], proof["nodes on a loop"]) == (4, 11, 1)
    assert proof["steps"] == proof["shown"] == 128
    assert "proof" not in crashed(139)


# ------------------------------------------------------------------ the ledger


def test_the_ledger_follows_from_the_sealed_runs():
    assert checker.ledger() == json.loads(checker.LEDGER.read_text())


def test_every_comparison_has_a_measured_run():
    """3.4.4: each run ended by itself or at one of its two limits. Whatever cut a launch off from outside measured nothing."""
    found = json.loads(checker.LEDGER.read_text())
    chosen, rows = found["summary"]["main"], {row["attempt"]: row for row in found["attempts"]}
    assert len(chosen) == 59 and list(chosen) == contracts.names() and found["summary"]["pending"] == []
    for name, one in chosen.items():
        row = rows[one["attempt"]]
        assert (row["case"], row["series"], row["state"]) == (name, "main", one["state"])
        assert (row["limits"]["seconds"], row["limits"]["address space kB"]) == (3600, 12_000_000)
        assert one["state"] in ("finished", "crashed", "out_of_memory", "timed_out") and (one["answer"] == "equivalent") == (one["state"] == "finished")
        assert (one["state"] == "timed_out") == (row["wall seconds"] >= 3600) and row["user seconds"] > 0 and row["peak resident kB"] > 0
    assert [name for name, one in chosen.items() if one["answer"]] == ["paper_example", "strlen", "aplas17"]


def test_a_launch_that_was_cut_off_does_not_stand_in_for_a_run():
    rows = json.loads(checker.LEDGER.read_text())["attempts"]
    cut = {row["case"] for row in rows if row["series"] == "main" and row["state"] == "interrupted"}
    assert cut == {"s162-llvm", "sum1d-gcc", "vdotr-gcc", "vdotr-llvm"}
    for name in cut:
        found = checker.summary([row for row in rows if row["case"] != name or row["state"] == "interrupted"])
        assert (found["attempted"], found["pending"]) == (58, [name])


def test_only_whole_runs_in_the_main_series_count():
    real = checker.entry(REAL, PACK.read_bytes())
    assert checker.summary([real])["main"] == {"paper_example": {"attempt": real["attempt"], "state": "finished", "answer": "equivalent"}}
    others = [
        {**real, "series": "larger"},
        {**real, "limits": {**real["limits"], "address space kB": 24_000_000}},
        {**real, "inputs": {**real["inputs"], "testcases": "0" * 64}},
        {**real, "state": "invalid_evidence"},
        {**real, "state": "interrupted"},
    ]
    for row in others:
        assert not checker.eligible(row), row
    found = checker.summary(others)
    assert (found["attempted"], found["pending"]) == (0, contracts.names())


def test_the_first_run_that_counts_is_reported_and_later_ones_are_not_picked():
    real = checker.entry(REAL, PACK.read_bytes())
    first = {**real, "attempt": "20260101T000000Z-paper_example-main", "state": "timed_out"}
    del first["answer"]
    assert checker.summary([real, first])["main"]["paper_example"] == {"attempt": first["attempt"], "state": "timed_out", "answer": None}


def test_runs_from_before_the_limits_were_enforced_never_count():
    early = [row for row in json.loads(checker.LEDGER.read_text())["attempts"] if "not recorded" in row]
    # Under their cases, not under the names of their folders at the time.
    assert {(row["case"], row["series"], row["state"]) for row in early} >= {
        ("strlen", "early-7GB", "out_of_memory"),
        ("vpv-gcc", "early-7GB", "crashed"),
        ("vpv-gcc", "early-24GB", "finished"),
    }
    assert not any(row["series"] == "main" for row in early)
    assert not any(checker.eligible({**row, "series": "main"}) for row in early)


def test_a_sealed_run_cannot_be_exchanged(tmp_path: pathlib.Path, monkeypatch):
    packs, attempts = tmp_path / "packs", tmp_path / "work" / "attempts"
    packs.mkdir()
    attempts.mkdir(parents=True)
    for name, place in (("PACKS", packs), ("LEDGER", packs / "ledger.json"), ("WORK", tmp_path / "work")):
        monkeypatch.setattr(checker, name, place)
    folder = attempts / json.loads(REAL["request.json"])["attempt"]
    folder.mkdir()
    for name, data in REAL.items():
        (folder / name).write_bytes(data)
    assert checker.collect() == 0
    (pack,) = packs.glob("*.tar.xz")
    assert pack.read_bytes() == PACK.read_bytes()
    pack.write_bytes(checker.pack(sealed({**REAL, "status": b"1\n"})))
    with pytest.raises(SystemExit, match="were changed or removed"):
        checker.collect()


def test_a_launch_that_was_cut_off_stays_visible_and_has_no_answer(tmp_path: pathlib.Path, monkeypatch, capsys):
    packs, attempts = tmp_path / "packs", tmp_path / "work" / "attempts"
    attempts.mkdir(parents=True)
    for name, place in (("PACKS", packs), ("LEDGER", packs / "ledger.json"), ("WORK", tmp_path / "work")):
        monkeypatch.setattr(checker, name, place)
    launch = json.loads(REAL["request.json"])["attempt"]
    folder = attempts / launch
    folder.mkdir()
    for name in ("request.json", "command", "started", "memory"):
        (folder / name).write_bytes(REAL[name])
    assert checker.collect() == 0
    assert f"{launch:44} has not ended" in capsys.readouterr().out
    assert not list(packs.glob("*.tar.xz"))
    assert checker.lost(launch, "the machine restarted") == 0
    assert checker.collect() == 0
    [row] = checker.ledger()["attempts"]
    assert (row["state"], row["reason"]) == ("interrupted", "the machine restarted")
    assert not checker.eligible(row)
    assert checker.ledger()["summary"]["pending"] == contracts.names()
    # Nobody can take back a run that has ended.
    (folder / "complete").write_bytes(REAL["complete"])
    with pytest.raises(SystemExit, match="has ended, and its records say how"):
        checker.lost(launch, "its answer was not the right one")
    refused({**REAL, "lost": b"its answer was not the right one\n"}, "the launch has a seal, so nothing cut it off")


# --------------------------------------------------------------- the inventory

EARLY, CUT_OFF = "20261228T104841Z-paper_example-early", "20261229T110923Z-sum1d-gcc-main"
THREE = (EARLY, json.loads(REAL["request.json"])["attempt"], CUT_OFF)


def named(launch, **records):
    """The real run under another name, with some records replaced."""
    facts = {**json.loads(REAL["request.json"]), "attempt": launch}
    return checker.pack(changed(request_json=json.dumps(facts), **records))


@pytest.fixture
def small(tmp_path, monkeypatch):
    """Three launches of this repository in a place of their own: collected, published, and without a problem."""
    packs = tmp_path / "attempts"
    packs.mkdir()
    (tmp_path / "work" / "attempts").mkdir(parents=True)
    for name in THREE:
        shutil.copy(checker.PACKS / f"{name}.tar.xz", packs)
    for name, place in (("PACKS", packs), ("LEDGER", packs / "ledger.json"), ("WORK", tmp_path / "work")):
        monkeypatch.setattr(checker, name, place)
    assert checker.collect() == 0 and checker.publish() == 0 and said("check") == 0
    return packs


def said(*words):
    """What the command ends with."""
    before, sys.argv = sys.argv, ["checker.py", *words]
    try:
        return checker.main()
    finally:
        sys.argv = before


def rewrite(packs):
    """Write the ledger as somebody would who does not want anybody to notice: from the packs that are there, and nothing else."""
    rows = [checker.entry(checker.unpack(data), data) for data in (path.read_bytes() for path in sorted(packs.glob("*.tar.xz")))]
    (packs / "ledger.json").write_text(json.dumps({"schema": 1, "summary": checker.summary(rows), "attempts": rows}, indent=2) + "\n")


def test_every_launch_of_this_repository_is_published():
    listed, rows = checker.published(), json.loads(checker.LEDGER.read_text())["attempts"]
    assert len(rows) == len(list(checker.PACKS.glob("*.tar.xz"))) == 76
    assert listed == {row["attempt"]: checker.kept(row) for row in rows} and checker.changed(rows, listed) == []


@pytest.mark.parametrize("name", THREE)
def test_a_launch_that_was_published_cannot_go(small, name):
    (small / f"{name}.tar.xz").unlink()
    rewrite(small)
    for words in (["check"], ["collect"], ["publish"], ["run", "--pending"]):
        with pytest.raises(SystemExit, match=f"^checker: {name} was published, and its pack is gone$"):
            said(*words)
    with pytest.raises(SystemExit, match=f"^checker: {name} was published, and its pack is gone$"):
        report.data()


def test_a_launch_that_was_published_cannot_change(small):
    """The other record has a seal that fits it, and the ledger follows from it."""
    path = small / f"{THREE[1]}.tar.xz"
    path.write_bytes(named(THREE[1], status="1\n"))
    rewrite(small)
    for words in (["check"], ["collect"], ["publish"]):
        with pytest.raises(SystemExit, match=f"^checker: {THREE[1]} is not what was published: answer, record sha256, state$"):
            said(*words)


def test_the_rules_cannot_change_how_a_published_launch_ended(small, monkeypatch):
    judge = checker.judge
    monkeypatch.setattr(checker, "judge", lambda files: {**judge(files), "state": "timed_out"})
    with pytest.raises(SystemExit) as wrong:
        said("check")
    assert str(wrong.value).splitlines() == [f"checker: {name} is not what was published: state" for name in THREE]


def test_the_inventory_itself_has_a_pin(small):
    path = small / "published.json"
    listed = json.loads(path.read_text())
    del listed["attempts"][CUT_OFF]
    (small / f"{CUT_OFF}.tar.xz").unlink()
    rewrite(small)
    path.write_text(json.dumps(listed, indent=1) + "\n")
    with pytest.raises(SystemExit, match=r"published.json is not the file that frozen.json names"):
        said("check")
    path.unlink()
    with pytest.raises(SystemExit, match=r"published.json is not the file that frozen.json names"):
        said("check")


def test_a_launch_that_turns_up_later_does_not_come_before_a_published_one(small, capsys):
    """It has an earlier time, so it would be the first that counts. Nobody can tell where it was when the others were published."""
    late = "20261228T100000Z-paper_example-main"
    (small / f"{late}.tar.xz").write_bytes(named(late))
    assert said("collect") == 0
    [row] = [row for row in checker.ledger()["attempts"] if row["attempt"] == late]
    assert checker.eligible(row) and late < THREE[1], "it would count"
    assert checker.ledger()["summary"]["main"]["paper_example"]["attempt"] == THREE[1]
    assert said("check") == 1 and f"not published yet: {late}" in capsys.readouterr().out
    with pytest.raises(SystemExit, match=f"^checker: {late} began before the last launch that was published"):
        said("publish")


def test_a_new_launch_is_added_and_nothing_else_changes(small, capsys):
    before, new = checker.published(), "20270101T000000Z-paper_example-main"
    (small / f"{new}.tar.xz").write_bytes(named(new))
    assert said("collect") == 0
    assert said("check") == 1 and f"not published yet: {new}" in capsys.readouterr().out
    assert said("publish") == 0 and said("check") == 0
    after = checker.published()
    assert {name: after[name] for name in before} == before and set(after) - set(before) == {new}
    assert checker.ledger()["summary"]["main"]["paper_example"]["attempt"] == THREE[1], "the first one still counts"


def test_the_ledger_has_to_be_right_before_anything_is_published(small):
    new = "20270101T000000Z-paper_example-main"
    (small / f"{new}.tar.xz").write_bytes(named(new))
    with pytest.raises(SystemExit, match="does not follow from the sealed launches"):
        said("publish")
    assert set(checker.published()) == set(THREE)


# -------------------------------------------------------------------- the budget


def test_a_run_under_the_main_name_needs_the_main_budget():
    with pytest.raises(SystemExit, match="no other series"):
        checker.launch("strlen", "main", checker.Budget(3600, 24_000_000), 3)
    with pytest.raises(SystemExit, match="no other series"):
        checker.launch("strlen", "larger", checker.MAIN, 3)


# ------------------------------------------------------- two archives of one launch

IDENTITY_READERS = ("ledger", "collect", "check", "publish", "pending", "report")
IDENTITY_CASES = (
    "conflict-first",
    "conflict-last",
    "identical",
    "unpublished",
    "renamed",
    "neither-name-matches",
    "early",
    "interrupted",
)


def identity_files(folder):
    return {path.relative_to(folder): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def identity_input(packs, case):
    original_id = {"early": EARLY, "interrupted": CUT_OFF}.get(case, THREE[1])
    if case == "unpublished":
        original_id = "20270101T000001Z-paper_example-main"
        (packs / f"{original_id}.tar.xz").write_bytes(named(original_id))
        assert original_id not in checker.published()
    original = packs / f"{original_id}.tar.xz"
    earlier = packs / "20261228T100001Z-paper_example-main.tar.xz"
    later = packs / "20270102T000001Z-paper_example-main.tar.xz"
    assert earlier.name < original.name < later.name
    if case == "renamed":
        original.rename(earlier)
        return "archive filename mismatch", original_id, original.name, earlier.name
    copy = later if case == "conflict-last" else earlier
    if case in ("conflict-first", "conflict-last"):
        conflicting = with_log(LOG.replace("Equivalent: yes", "Equivalent: no"))
        assert json.loads(conflicting["request.json"])["attempt"] == original_id
        assert checker.judge(conflicting)["answer"] == "not_proved"
        assert checker.published()[original_id]["answer"] == "equivalent"
        copy.write_bytes(checker.pack(conflicting))
    else:
        copy.write_bytes(original.read_bytes())
    if case == "neither-name-matches":
        original = original.rename(later)
    return "duplicate attempt ID", original_id, original.name, copy.name


@pytest.mark.parametrize("reader", IDENTITY_READERS)
@pytest.mark.parametrize("case", IDENTITY_CASES)
@pytest.mark.parametrize("rebuild", [True, False], ids=["rebuilt", "untouched"])
def test_archive_identity(small, monkeypatch, reader, case, rebuild):
    reason, attempt, first, second = identity_input(small, case)
    if rebuild:
        rewrite(small)
    before = identity_files(small.parent)

    def unexpected_work(*args, **kwargs):
        pytest.fail("Started a launch or candidate evaluation before rejecting bad archives")

    monkeypatch.setattr(checker, "launch", unexpected_work)
    monkeypatch.setattr(report, "series_now", unexpected_work)
    try:
        with pytest.raises(SystemExit) as stopped:
            if reader == "ledger":
                checker.ledger()
            elif reader == "report":
                report.data()
            elif reader == "pending":
                said("run", "--pending")
            else:
                said(reader)
    finally:
        assert identity_files(small.parent) == before
    message = str(stopped.value.code)
    assert isinstance(stopped.value.code, str)
    assert all(part in message for part in (reason, attempt, first, second)), message


def test_archive_identity_valid_retry(small):
    original = checker.published()
    retry = "20270101T000001Z-paper_example-main"
    (small / f"{retry}.tar.xz").write_bytes(named(retry))
    assert said("collect") == 0
    assert said("check") == 1
    assert said("publish") == 0
    assert said("check") == 0
    current = checker.published()
    assert set(current) == set(original) | {retry}
    assert {key: current[key] for key in original} == original
    ledger = checker.ledger()
    assert sorted(row["attempt"] for row in ledger["attempts"]) == sorted(current)
    assert ledger["summary"]["main"]["paper_example"]["attempt"] == THREE[1]
    row = next(row for row in report.rows(ledger, {"attempts": []}) if row["id"] == "paper_example")
    assert row["reference"]["attempt"] == THREE[1]
    assert row["reference"]["answer"] == "equivalent"


# The block above came with the review of 7c97046b, and stays as it came. What follows are its neighbours.
COMMANDS = (["collect"], ["check"], ["publish"], ["run", "--pending"], ["run", "strlen"], ["report"])


@pytest.fixture
def idle(small, monkeypatch):
    """The same three launches, at a place where nobody may start another one or judge the runs of today's tool."""

    def work(*args, **kwargs):
        pytest.fail("work began next to archives that do not hold")

    monkeypatch.setattr(checker, "launch", work)
    monkeypatch.setattr(report, "series_now", work)
    return small


def refused_by_all(packs):
    """What every command and the report say when they stop. All of them say the same, and none changes a file."""
    before, answers = identity_files(packs.parent), set()
    for words in COMMANDS:
        with pytest.raises(SystemExit) as stopped:
            report.data() if words == ["report"] else said(*words)
        answers.add(stopped.value.code)
        assert identity_files(packs.parent) == before, words
    [answer] = answers
    return answer


def test_every_file_that_claims_a_launch_is_named(idle):
    """Three files say that they are of one launch, and two that they are of another."""
    whole = {name: (idle / f"{name}.tar.xz").read_bytes() for name in THREE}
    for name, source in (("a", THREE[1]), ("b", CUT_OFF), ("c", THREE[1])):
        (idle / f"{name}.tar.xz").write_bytes(whole[source])
    assert refused_by_all(idle).splitlines() == [
        f"checker: duplicate attempt ID {THREE[1]} in {THREE[1]}.tar.xz and a.tar.xz and c.tar.xz",
        f"checker: duplicate attempt ID {CUT_OFF} in {CUT_OFF}.tar.xz and b.tar.xz",
    ]


def test_two_claims_to_a_launch_come_before_a_wrong_name(idle):
    (idle / f"{CUT_OFF}.tar.xz").rename(idle / "another.tar.xz")
    copy = idle / "copy.tar.xz"
    copy.write_bytes((idle / f"{EARLY}.tar.xz").read_bytes())
    assert refused_by_all(idle) == f"checker: duplicate attempt ID {EARLY} in {EARLY}.tar.xz and copy.tar.xz"
    copy.unlink()
    assert refused_by_all(idle) == f"checker: archive filename mismatch: another.tar.xz holds the launch {CUT_OFF}, so it has to be {CUT_OFF}.tar.xz"


SPELLED = {
    "all capitals": str.upper,
    "one capital": lambda name: name.replace("paper", "Paper"),
    "capitals in the ending": lambda name: name.replace(".tar.xz", ".TAR.XZ"),
    "a dot in front": lambda name: f".{name}",
    "a space": lambda name: name.replace(".tar.xz", " .tar.xz"),
    "a number": lambda name: name.replace(".tar.xz", " (1).tar.xz"),
    "the name of another launch": lambda name: f"{CUT_OFF}.tar.xz",
}


@pytest.mark.parametrize("spelled", SPELLED.values(), ids=SPELLED)
def test_a_file_is_called_after_its_launch_letter_by_letter(idle, spelled):
    file = idle / f"{THREE[1]}.tar.xz"
    if spelled(file.name) == f"{CUT_OFF}.tar.xz":
        (idle / f"{CUT_OFF}.tar.xz").unlink()
    wrong = file.rename(idle / spelled(file.name)).name
    assert refused_by_all(idle) == f"checker: archive filename mismatch: {wrong} holds the launch {THREE[1]}, so it has to be {THREE[1]}.tar.xz"


def archive(*members):
    """An archive of these files, also if two of them have one name."""
    whole = io.BytesIO()
    with tarfile.open(fileobj=whole, mode="w") as tar:
        for name, data in members:
            member = tarfile.TarInfo(name)
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
    return lzma.compress(whole.getvalue())


def asking(text):
    return archive(*{**REAL, "request.json": text}.items())


REQUEST = REAL["request.json"]
OTHER = "20270101T000001Z-paper_example-main"
UNCLEAR = {
    "no request": (archive(*(row for row in REAL.items() if row[0] != "request.json")), "KeyError('request.json')"),
    "no JSON": (asking(REQUEST[:-3]), "request.json is not JSON"),
    "no table": (asking(b"[]"), "TypeError("),
    "no attempt": (asking(REQUEST.replace(b'"attempt"', b'"launch"')), "KeyError('attempt')"),
    "a number": (asking(b'{"attempt": 20270101}'), "the attempt in request.json is not a name"),
    "an empty name": (asking(b'{"attempt": ""}'), "the attempt in request.json is not a name"),
    "two names": (asking(REQUEST.replace(b"{", b'{"attempt": "20261228T100001Z-paper_example-main", ', 1)), "request.json has two entries called attempt"),
    "two requests": (archive(*REAL.items(), ("request.json", REQUEST)), "the pack holds an unexpected member 'request.json'"),
    "a request further down": (archive(*REAL.items(), ("more/request.json", REQUEST)), "the pack holds an unexpected member 'more/request.json'"),
    "cut off": (named(OTHER)[:-40], "LZMAError("),
    "cut off before it was packed": (lzma.compress(lzma.decompress(named(OTHER))[:20000]), "ReadError("),
    "empty": (b"", "LZMAError("),
    "something else": (lzma.compress(REQUEST), "ReadError("),
}


@pytest.mark.parametrize("contents, reason", UNCLEAR.values(), ids=UNCLEAR)
def test_an_archive_that_does_not_say_which_launch_it_is_of_stops_everything(idle, contents, reason):
    (idle / f"{OTHER}.tar.xz").write_bytes(contents)
    answer = refused_by_all(idle)
    assert answer.startswith(f"checker: {OTHER}.tar.xz does not say which launch it is of: ") and reason in answer and "\n" not in answer


def test_such_an_archive_does_not_hide_two_claims(idle):
    (idle / f"{OTHER}.tar.xz").write_bytes(UNCLEAR["two names"][0])
    (idle / "copy.tar.xz").write_bytes((idle / f"{CUT_OFF}.tar.xz").read_bytes())
    first, second = refused_by_all(idle).splitlines()
    assert f"{OTHER}.tar.xz does not say" in first
    assert second == f"checker: duplicate attempt ID {CUT_OFF} in {CUT_OFF}.tar.xz and copy.tar.xz"


@pytest.mark.parametrize("inside", [THREE[1], OTHER], ids=["a launch that is sealed already", "a new launch"])
def test_a_folder_becomes_an_archive_only_under_the_name_of_its_launch(idle, inside):
    """Somebody has copied or renamed a folder of this machine. An archive of it would spoil the set."""
    folder = checker.WORK / "attempts" / "20270102T000001Z-paper_example-main"
    folder.mkdir()
    for name, data in checker.unpack(named(inside)).items():
        (folder / name).write_bytes(data)
    before = identity_files(idle.parent)
    with pytest.raises(SystemExit) as stopped:
        said("collect")
    same = f"checker: duplicate attempt ID {inside} in {inside}.tar.xz and {folder.name}.tar.xz"
    renamed = f"checker: archive filename mismatch: {folder.name}.tar.xz holds the launch {inside}, so it has to be {inside}.tar.xz"
    assert stopped.value.code == (same if inside in THREE else renamed)
    assert identity_files(idle.parent) == before
    folder.rename(folder.with_name(inside))
    assert said("collect") == 0
    assert {path.name for path in idle.glob("*.tar.xz")} == {f"{name}.tar.xz" for name in (*THREE, inside)}


def test_a_renamed_archive_is_the_fault_even_if_its_folder_is_still_here(idle):
    """On the machine that made the launch, ``collect`` finds no archive with its name. It does not make a second one."""
    folder = checker.WORK / "attempts" / THREE[1]
    folder.mkdir()
    for name, data in REAL.items():
        (folder / name).write_bytes(data)
    (idle / f"{THREE[1]}.tar.xz").rename(idle / "another.tar.xz")
    assert refused_by_all(idle) == f"checker: archive filename mismatch: another.tar.xz holds the launch {THREE[1]}, so it has to be {THREE[1]}.tar.xz"


def test_a_case_that_somebody_names_starts_only_next_to_sound_archives(small, monkeypatch):
    folder, started = small.parent / "started", []
    folder.mkdir()
    for name, data in REAL.items():
        (folder / name).write_bytes(data)
    monkeypatch.setattr(checker, "launch", lambda name, *rest: started.append(name) or folder)
    assert said("run", "strlen") == 0
    assert started == ["strlen"]
    (small / "copy.tar.xz").write_bytes(PACK.read_bytes())
    with pytest.raises(SystemExit, match=f"^checker: duplicate attempt ID {THREE[1]} in "):
        said("run", "strlen")
    assert started == ["strlen"]


@pytest.mark.parametrize("copy", ["20261228T100001Z-paper_example-main", "20270102T000001Z-paper_example-main"], ids=["first", "last"])
def test_a_ledger_with_two_rows_of_one_launch_is_not_written_over(small, copy):
    """Both files were in it, and then one of them went. Where the last row won, only one of the two orders was noticed."""
    second = small / f"{copy}.tar.xz"
    second.write_bytes(checker.pack(with_log(LOG.replace("Equivalent: yes", "Equivalent: no"))))
    rewrite(small)
    second.unlink()
    before = identity_files(small.parent)
    with pytest.raises(SystemExit, match=f"^checker: sealed launches were changed or removed: {THREE[1]}$"):
        said("collect")
    assert identity_files(small.parent) == before


@pytest.mark.parametrize("name", ["published.json", "ledger.json", "frozen.json"])
def test_what_a_file_about_the_launches_says_twice_it_does_not_say(small, name):
    """The entry that comes first is wrong, and the last one is right. Python takes the last, and a person reads the first."""
    path = small.parent / name if name == "frozen.json" else small / name
    pins = small.parent / "frozen.json"
    text, key = path.read_text(), "summary" if name == "ledger.json" else "attempts"
    path.write_text(text.replace(f'"{key}": ', f'"{key}": {{}}, "{key}": ', 1))
    if name == "published.json":
        pins.write_text(json.dumps({"attempts": hashlib.sha256(path.read_bytes()).hexdigest()}))
    with pytest.raises(SystemExit) as stopped:
        said("check")
    assert stopped.value.code == f"checker: {name} has two entries called {key}"


def test_sets_of_archives_at_random(tmp_path, monkeypatch):
    """Up to five files, each with some name and some launch, against a second opinion. A sound set has one row for each file."""
    packs, dice, seen = tmp_path / "attempts", random.Random(5), Counter()
    for name, place in (("PACKS", packs), ("LEDGER", packs / "ledger.json")):
        monkeypatch.setattr(checker, name, place)
    cases = ("paper_example", "strlen", "s000-gcc", "vtv-llvm")
    launches = [f"2027010{day}T00000{day}Z-{case}-{series}" for day, case in enumerate(cases, 1) for series in ("main", "early", "larger")]
    whole = functools.cache(named)
    for _ in range(250):
        shutil.rmtree(packs, ignore_errors=True)
        packs.mkdir()
        held = dice.sample(launches, dice.randrange(1, 6))
        # Most files get their own name and launch. Some get the launch or the name of another one.
        files = {f"{dice.choice(launches) if dice.random() < 0.1 else launch}.tar.xz": launch for launch in held}
        files = {file: dice.choice(held) if dice.random() < 0.1 else launch for file, launch in files.items()}
        for file, launch in files.items():
            (packs / file).write_bytes(whole(launch))
        twice = {launch: sorted(file for file, other in files.items() if other == launch) for launch in files.values()}
        twice = {launch: claims for launch, claims in twice.items() if len(claims) > 1}
        wrong = {file: launch for file, launch in files.items() if file.removesuffix(".tar.xz") != launch}
        if not twice and not wrong:
            assert [row["attempt"] for row in checker.ledger()["attempts"]] == sorted(files.values())
            seen["sound"] += 1
            continue
        with pytest.raises(SystemExit) as stopped:
            checker.ledger()
        lines = stopped.value.code.splitlines()
        if twice:
            assert sorted(lines) == sorted(f"checker: duplicate attempt ID {launch} in {' and '.join(claims)}" for launch, claims in twice.items())
        else:
            assert len(lines) == len(wrong)
            assert all(any(f": {file} holds the launch {launch}, so it has to be {launch}.tar.xz" in line for line in lines) for file, launch in wrong.items())
        seen["two claims" if twice else "a wrong name"] += 1
    assert min(seen[kind] for kind in ("sound", "two claims", "a wrong name")) >= 25, seen


def test_every_launch_of_this_repository_says_its_own_name():
    """Read with nothing from checker.py: 76 launches, each in the file with its name, and the main series with 59 results and three proofs."""
    names = {}
    for path in checker.PACKS.glob("*.tar.xz"):
        with tarfile.open(path) as tar:
            [member] = [member for member in tar if pathlib.PurePath(member.name).name == "request.json"]
            names[path.name] = json.load(tar.extractfile(member))["attempt"]
    assert len(names) == len(set(names.values())) == 76
    assert all(file == f"{attempt}.tar.xz" for file, attempt in names.items())
    summary = json.loads((checker.PACKS / "ledger.json").read_text())["summary"]
    assert (summary["attempted"], len(summary["main"]), summary["pending"]) == (59, 59, [])
    assert {name for name, row in summary["main"].items() if row["answer"] == "equivalent"} == {"paper_example", "strlen", "aplas17"}


def trial_folder(records, attempt):
    folder = checker.WORK / "attempts" / attempt
    folder.mkdir()
    for name, data in records.items():
        (folder / name).write_bytes(data)
    return folder


def test_collect_preserves_published_archive_on_case_collision(small):
    trial = "20270101T000000Z-paper_example-trial"
    original = small / f"{trial}.tar.xz"
    alternate = trial.replace("-trial", "-TRIAL")
    other = small / f"{alternate}.tar.xz"
    source = PACK.parent / "20261228T124045Z-paper_example-trial.tar.xz"
    files = checker.unpack(source.read_bytes())
    request = json.loads(files["request.json"])
    request["attempt"] = trial
    first = checker.pack(sealed({**files, "request.json": json.dumps(request).encode()}))
    original.write_bytes(first)
    assert said("collect") == 0
    assert said("publish") == 0
    assert said("check") == 0
    assert checker.published()[trial]["state"] == "timed_out"
    records = checker.unpack(original.read_bytes())
    request = json.loads(records["request.json"])
    request.update(attempt=alternate, series="TRIAL")
    fresh = sealed({**records, "request.json": json.dumps(request).encode()})
    assert checker.judge(fresh)["state"] == "timed_out"
    trial_folder(fresh, alternate)
    before = identity_files(small.parent)
    if other.exists():
        assert other.samefile(original)
        try:
            with pytest.raises(SystemExit) as stopped:
                said("collect")
        finally:
            assert identity_files(small.parent) == before
        assert alternate in str(stopped.value)
    else:
        assert said("collect") == 0
        assert original.read_bytes() == first
        assert other.read_bytes() == checker.pack(fresh)


def test_collect_preserves_archive_created_after_scan(small, monkeypatch):
    attempt = "20270102T000000Z-paper_example-main"
    first = named(attempt)
    second = named(attempt, stdout_xz=lzma.compress(LOG.replace("Equivalent: yes", "Equivalent: no").encode()))
    assert checker.judge(checker.unpack(first))["answer"] == "equivalent"
    assert checker.judge(checker.unpack(second))["answer"] == "not_proved"
    pending = trial_folder(checker.unpack(second), attempt)
    target = small / f"{attempt}.tar.xz"
    read = checker.read_folder
    inserted = []

    def competing_writer(folder):
        records = read(folder)
        if folder == pending and not inserted:
            with target.open("xb") as output:
                output.write(first)
            inserted.append(target)
        return records

    monkeypatch.setattr(checker, "read_folder", competing_writer)
    before = identity_files(small.parent)
    try:
        with pytest.raises(SystemExit) as stopped:
            said("collect")
    finally:
        assert inserted == [target]
        assert target.read_bytes() == first
        assert identity_files(small.parent) == {**before, target.relative_to(small.parent): first}
    assert attempt in str(stopped.value)


# The two tests above came with the review of e0bf1912, and stay as they came. What follows are their neighbours.
NOT_PROVED = lzma.compress(LOG.replace("Equivalent: yes", "Equivalent: no").encode())


def everything(folder):
    """What lies in a folder: every file, every folder, and every link with the place that it leads to."""
    return {path: (os.readlink(path) if path.is_symlink() else "", path.read_bytes() if path.is_file() else None) for path in folder.rglob("*")}


def touched(before, folder):
    """The names of all that is new, gone or different since then."""
    after = everything(folder)
    return sorted(str(path.relative_to(folder)) for path in {*before, *after} if before.get(path) != after.get(path))


def after_the_scan(monkeypatch, folder, act):
    """Do something once, after collect has seen which packs are there, and before it writes a new one."""
    read, done = checker.read_folder, []

    def reading(one):
        records = read(one)
        if one == folder and not done:
            done.append(act())
        return records

    monkeypatch.setattr(checker, "read_folder", reading)


def waiting(attempt, **records):
    """A launch that has ended on this machine and has no pack."""
    return trial_folder(checker.unpack(named(attempt, **records)), attempt)


TAKEN = {
    "the file of a published launch": lambda place, pack: os.link(pack, place),
    "a link to a published launch": lambda place, pack: place.symlink_to(pack.name),
    "a link to nothing": lambda place, pack: place.symlink_to("nowhere"),
    "a folder": lambda place, pack: place.mkdir(),
    "an empty file": lambda place, pack: place.touch(),
    "the same pack": lambda place, pack: place.write_bytes(named(OTHER)),
}


@pytest.mark.parametrize("take", TAKEN.values(), ids=TAKEN)
def test_a_place_that_is_taken_stays_as_it_is(small, monkeypatch, take):
    """The first of these is what a Mac does with two names that differ only in capitals: both are one file. This works on every file system."""
    place, before = small / f"{OTHER}.tar.xz", {}

    def somebody():
        take(place, small / f"{THREE[1]}.tar.xz")
        before.update(everything(small.parent))

    after_the_scan(monkeypatch, waiting(OTHER), somebody)
    try:
        with pytest.raises(SystemExit) as stopped:
            said("collect")
    finally:
        assert touched(before, small.parent) == []
    assert stopped.value.code == f"checker: {OTHER} is not packed, because its place is taken. Whatever is at {place.name} stays as it is"


def test_a_write_that_is_cut_off_is_no_pack(small):
    """A full disk does the same. A part of a pack counts for nothing, every command names it, and only a person may remove it."""
    waiting(OTHER)
    place, before = small / f"{OTHER}.tar.xz", everything(small.parent)
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (4096, hard))
    try:
        with pytest.raises(SystemExit) as stopped:
            said("collect")
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
    problem = f"[Errno {errno.EFBIG}] {os.strerror(errno.EFBIG)}"
    assert stopped.value.code == f"checker: {OTHER} is not packed: {problem}. If {place.name} is there now, it is a part of a pack, and has to go first"
    assert touched(before, small.parent) == [f"attempts/{place.name}"]
    for words in (["collect"], ["check"], ["publish"], ["run", "--pending"]):
        with pytest.raises(SystemExit, match=f"^checker: {place.name} does not say which launch it is of: LZMAError"):
            said(*words)
    assert touched(before, small.parent) == [f"attempts/{place.name}"]
    place.unlink()
    assert said("collect") == 0
    assert place.read_bytes() == named(OTHER)


def test_one_place_is_taken_and_two_are_free(small, monkeypatch):
    """The launch before it is packed for good, and the one after it later. The ledger waits until all of them are."""
    first, second, third = (f"2027010{day}T000001Z-paper_example-main" for day in "123")
    folders, place = [waiting(name) for name in (first, second, third)], small / f"{second}.tar.xz"
    before = everything(small.parent)
    after_the_scan(monkeypatch, folders[-1], lambda: place.write_bytes(b"somebody else needs this place"))
    with pytest.raises(SystemExit, match=f"^checker: {second} is not packed, because its place is taken"):
        said("collect")
    assert touched(before, small.parent) == [f"attempts/{name}.tar.xz" for name in (first, second)]
    assert (small / f"{first}.tar.xz").read_bytes() == named(first)
    assert place.read_bytes() == b"somebody else needs this place"
    place.unlink()
    assert said("collect") == 0
    assert touched(before, small.parent) == [f"attempts/{name}.tar.xz" for name in (first, second, third)] + ["attempts/ledger.json"]
    assert {row["attempt"] for row in checker.ledger()["attempts"]} == {*THREE, first, second, third}
    assert said("publish") == 0 and said("check") == 0


CONTRARY = {
    "another answer": (THREE[1], {"stdout.xz": NOT_PROVED}, "answer, automaton, proof"),
    "another reason": (CUT_OFF, {"lost": b"its answer was not the right one\n"}, "reason"),
    "another launch": (THREE[1], {"request.json": REQUEST.replace(THREE[1].encode(), OTHER.encode())}, "attempt"),
    "no request": (THREE[1], {"request.json": b"{}"}, "what was asked for"),
}


@pytest.mark.parametrize("launch, records, about", CONTRARY.values(), ids=CONTRARY)
def test_a_folder_that_contradicts_its_pack_stops_every_collect(small, launch, records, about):
    """So it is after somebody else was faster with another pack. Later, too, nobody may take the one and forget the other."""
    files = {**checker.unpack((small / f"{launch}.tar.xz").read_bytes()), **records}
    folder = trial_folder(sealed(files) if "complete" in files else files, launch)
    waiting(OTHER)  # Before this is settled, no other launch is packed.
    before = everything(small.parent)
    for _ in range(2):
        with pytest.raises(SystemExit) as stopped:
            said("collect")
        assert stopped.value.code == f"checker: {launch} has a pack already, and its folder on this machine says something else about {about}"
        assert touched(before, small.parent) == []
    folder.rename(small.parent / "set aside")
    assert said("collect") == 0
    assert (small / f"{OTHER}.tar.xz").read_bytes() == named(OTHER)
    assert all((small / f"{name}.tar.xz").read_bytes() == before[small / f"{name}.tar.xz"][1] for name in THREE)


def test_a_pack_that_somebody_exchanged_stops_collect_before_it_writes(small):
    (small / f"{THREE[1]}.tar.xz").write_bytes(named(THREE[1], stdout_xz=NOT_PROVED))
    waiting(OTHER)
    before = everything(small.parent)
    with pytest.raises(SystemExit) as stopped:
        said("collect")
    assert touched(before, small.parent) == []
    assert stopped.value.code == f"checker: sealed launches were changed or removed: {THREE[1]}"


SAME = {
    "as it was": {},
    "with a file of the Finder": {".DS_Store": b"\0"},
    "without one of its records": {"memory": None},
    "with its request written in another way": checker.unpack(named(THREE[1])),
}


@pytest.mark.parametrize("records", SAME.values(), ids=SAME)
def test_a_folder_that_agrees_with_its_pack_changes_nothing(small, records):
    trial_folder({name: data for name, data in {**REAL, **records}.items() if data is not None}, THREE[1])
    before = everything(small.parent)
    assert said("collect") == 0 and said("collect") == 0 and said("check") == 0
    assert touched(before, small.parent) == []


COLLECTOR = """
import os, pathlib, sys, time
import checker
checker.PACKS, checker.WORK, *rest = map(pathlib.Path, sys.argv[1:])
checker.LEDGER = checker.PACKS / "ledger.json"
"""


def collector(program, *places):
    """A process of its own that collects. The program says what happens meanwhile, and knows the places from the third one on as ``rest``."""
    around = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, sys.path))}
    words = [sys.executable, "-c", f"{COLLECTOR}{program}sys.exit(checker.collect())\n", *places]
    return subprocess.Popen(words, env=around, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


LAST_MOMENT = """
place, other = rest
taken = []
def somebody(event, details):
    asked = {"open": details[:1], "os.link": details[1:2], "os.rename": details[1:2]}.get(event, ())
    if place in map(pathlib.Path, map(str, asked)) and not taken and (event != "open" or details[2] & (os.O_WRONLY | os.O_RDWR)):
        taken.append(event)
        place.write_bytes(other.read_bytes())
        print("somebody else was here")
sys.addaudithook(somebody)
"""


def test_somebody_takes_the_place_at_the_very_last_moment(small, tmp_path):
    """Right before the call that gives a new file its name, whichever call that is. No look beforehand is late enough for this."""
    waiting(OTHER)
    place, other = small / f"{OTHER}.tar.xz", tmp_path / "of somebody else"
    other.write_bytes(named(OTHER, stdout_xz=NOT_PROVED))
    before = {**everything(tmp_path), place: ("", other.read_bytes())}
    running = collector(LAST_MOMENT, small, checker.WORK, place, other)
    shown, message = running.communicate(timeout=120)
    assert "somebody else was here" in shown
    assert touched(before, tmp_path) == []
    assert (message, running.returncode) == (f"checker: {OTHER} is not packed, because its place is taken. Whatever is at {place.name} stays as it is\n", 1)


AT_ONCE = """
ready, start = rest
read = checker.read_folder
def wait(folder):
    records = read(folder)
    ready.touch()
    while not start.exists():
        time.sleep(0.001)
    return records
checker.read_folder = wait
"""


def test_several_collect_at_once_and_one_gets_the_place(small, tmp_path, monkeypatch):
    """Each of them has seen that the place is free. They have different records of one launch."""
    start, running, packs = tmp_path / "start", [], []
    for number in range(4):
        monkeypatch.setattr(checker, "WORK", tmp_path / f"machine {number}")
        (checker.WORK / "attempts").mkdir(parents=True)
        records = checker.unpack(named(OTHER, stderr_xz=lzma.compress(f"machine {number}\n".encode())))
        trial_folder(records, OTHER)
        packs.append(checker.pack(records))
        running.append(collector(AT_ONCE, small, checker.WORK, tmp_path / f"ready {number}", start))
    try:
        while len(list(tmp_path.glob("ready *"))) < 4:
            assert not any(one.poll() for one in running), "it ended before the others were there"
            time.sleep(0.01)
    finally:
        start.touch()
        ended = [(*one.communicate(timeout=120), one.returncode) for one in running]
    [winner] = [number for number, (_, _, status) in enumerate(ended) if status == 0]
    assert (small / f"{OTHER}.tar.xz").read_bytes() == packs[winner]
    refusal = f"checker: {OTHER} is not packed, because its place is taken. Whatever is at {OTHER}.tar.xz stays as it is\n"
    assert all((message, status) == (refusal, 1) for number, (_, message, status) in enumerate(ended) if number != winner)
    assert checker.ledger() == json.loads(checker.LEDGER.read_text())
