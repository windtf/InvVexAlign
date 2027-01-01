import subprocess
import sys

import discrepancies
import pytest


def check(*args):
    return subprocess.run(
        [sys.executable, discrepancies.__file__, "--check", *args],
        cwd=discrepancies.ROOT,
        capture_output=True,
        text=True,
    )


def test_committed_ledger_passes():
    entries = discrepancies.load()
    assert {entry["id"] for entry in entries} >= {"D01", "D02", "D03", "D04"}
    assert discrepancies.problems(entries) == []
    assert discrepancies.open_items(entries) == []
    result = check()
    assert result.returncode == 0, result.stdout + result.stderr


def test_open_discrepancy_blocks_release(tmp_path):
    ledger = tmp_path / "ledger.toml"
    original = discrepancies.LEDGER.read_text()
    ledger.write_text(original)
    assert check("--ledger", str(ledger)).returncode == 0

    ledger.write_text(original.replace('status = "resolved"', 'status = "open"', 1))
    entries = discrepancies.load(ledger)
    assert discrepancies.problems(entries) == []
    assert [entry["id"] for entry in discrepancies.open_items(entries)] == ["D01"]
    result = check("--ledger", str(ledger))
    assert result.returncode == 1
    assert "D01 is still open" in result.stdout


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("evidence", None),
        ("reproducer", None),
        ("resolution", None),
        ("evidence", ["parity/missing-evidence.txt"]),
        ("reproducer", "parity/missing-reproducer.py"),
        ("reproducer", "python3 parity/missing.py"),
        ("reproducer", "python3 parity/erratum.py --input=parity/missing.txt"),
        ("reproducer", "."),
        ("reproducer", "echo hello"),
        ("reproducer", "make missing-target"),
        ("status", "closed"),
        ("title", " "),
    ],
)
def test_invalid_discrepancy_is_reported(field, value):
    entry = discrepancies.load()[0]
    assert discrepancies.problems([entry]) == []
    if value is None:
        del entry[field]
    else:
        entry[field] = value
    errors = discrepancies.problems([entry])
    assert len(errors) == 1
    assert entry["id"] in errors[0] and field in errors[0]


def test_duplicate_id_is_reported():
    entries = discrepancies.load()
    assert discrepancies.problems(entries) == []
    assert discrepancies.problems([*entries, entries[0]]) == ["D01 occurs more than once"]


@pytest.mark.parametrize("command", ["python3 parity/erratum.py check", "make parity-recheck", "python3 -m pytest tests/test_parity_erratum.py"])
def test_reproducer_command_names_an_existing_file_or_target(command):
    entry = dict(discrepancies.load()[0], reproducer=command)
    assert discrepancies.problems([entry]) == []
