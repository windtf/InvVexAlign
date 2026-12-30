"""A run of the authors' checker counts only if its records are whole, unchanged, and fit together."""

import hashlib
import json
import lzma
import pathlib
import re
import shlex
import shutil
import sys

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
