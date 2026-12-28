"""A run of the authors' checker counts only if its records are whole, unchanged, and fit together."""

import hashlib
import json
import lzma
import pathlib
import shlex

import checker
import contracts
import pytest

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
    refused(request(inputs=other), "the inputs that were checked are not the ones that were asked for")
    for when in ("inputs_before", "inputs_after"):
        spoiled = REAL[when.replace("_", ".")].decode().replace("bitflip.s: OK", "bitflip.s: FAILED")
        refused(changed(**{when: spoiled}), "does not confirm every input")


def test_the_run_must_be_what_the_request_says():
    command = json.loads(REAL["request.json"])["command"]
    refused(request(command=[*command, "--verify_nacl"]), "the command that ran is not the one")
    refused(changed(command=shlex.join(command[:-2])), "the command that ran is not the one")
    refused(request(core=2), "not restricted to the one core")
    refused(changed(cpus="Cpus_allowed_list:\t0-3\n"), "not restricted to the one core")
    refused(request(budget={"seconds": 3600, "kilobytes": 24_000_000}), "the address space was not limited")
    refused(changed(limits=REAL["limits"].decode().replace("12288000000", "unlimited  ")), "the address space was not limited")
    refused(changed(identity=REAL["identity"].decode().replace("2e7707b", "709ce81")), "another build of the checker")
    refused(changed(finished="2026-12-28T13:41:13Z\n"), "the times of the run contradict each other")


CUT = LOG[: LOG.index("COLLECTING DATA") + 16]


def crashed(status, stderr="", peak=35_000):
    memory = f"second pid name VmPeak VmSize VmHWM VmRSS VmSwap\n5 1 stoke {peak} 1 1 1 0\n"
    time = REAL["time"].decode().replace("Exit status: 0", f"Exit status: {status}")
    if status > 128:
        time = f"Command terminated by signal {status - 128}\n{time}"
    return checker.judge(
        changed(status=f"{status}\n", time=time, memory=memory, stdout_xz=lzma.compress(CUT.encode()), stderr_xz=lzma.compress(stderr.encode()))
    )


def test_a_run_that_ends_early_is_a_result_without_an_answer():
    assert crashed(139)["state"] == "crashed"
    assert "signal 11" in crashed(139)["reason"]
    assert crashed(139, peak=11_990_000)["state"] == "out_of_memory"
    assert crashed(134, stderr="terminate called after throwing an instance of 'std::bad_alloc'")["state"] == "out_of_memory"
    assert crashed(1, stderr="Out of memory!")["state"] == "out_of_memory"
    assert not any("answer" in crashed(status) for status in (1, 134, 139))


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


# ------------------------------------------------------------------ the ledger


def test_the_ledger_follows_from_the_sealed_runs():
    assert checker.ledger() == json.loads(checker.LEDGER.read_text())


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
        ("vpv-gcc", "early-7GB", "out_of_memory"),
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


def test_a_run_under_the_main_name_needs_the_main_budget():
    with pytest.raises(SystemExit, match="no other series"):
        checker.launch("strlen", "main", checker.Budget(3600, 24_000_000), 3)
    with pytest.raises(SystemExit, match="no other series"):
        checker.launch("strlen", "larger", checker.MAIN, 3)
