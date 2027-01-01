import json
import runpy
import subprocess
import sys
import tomllib
from collections import Counter
from pathlib import Path

import pytest

from invexalign.model.case import load

BENCHMARKS = Path(__file__).resolve().parents[2] / "benchmarks"
RUNNER = BENCHMARKS / "run.py"
EXPECTED = tomllib.loads((BENCHMARKS / "expected.toml").read_text())


def test_each_case_has_one_expected_result():
    paths = [path for path in BENCHMARKS.rglob("*.toml") if path != BENCHMARKS / "expected.toml"]
    assert Counter(path.parent.name for path in paths) == {"pldi19": 64, "wider": 20, "strict": 5, "beyond": 2}
    verdicts = EXPECTED["verdicts"]
    assert {path.relative_to(BENCHMARKS).with_suffix("").as_posix() for path in paths} == verdicts.keys()
    assert Counter(verdicts.values()) == {"EQUIVALENT": 71, "DIFFERENT": 18, "UNKNOWN": 2}
    assert EXPECTED["reasons"] == {name: "outside the public region" for name, verdict in verdicts.items() if verdict == "UNKNOWN"}
    assert len(set(EXPECTED["smoke"])) == 4 and set(EXPECTED["smoke"]) <= verdicts.keys()
    for path in paths:
        case = load(path)
        assert case.name == path.stem
        case.check_files()


def test_help():
    help_text = subprocess.check_output([sys.executable, RUNNER, "--help"], text=True)
    for flag in ("--smoke", "--jobs", "--recheck", "--timeout", "--steps", "--solver-jobs", "--out", "--no-native"):
        assert flag in help_text


def fake_popen(handler):
    class Process:
        def __init__(self, command, **kwargs):
            assert kwargs.get("start_new_session") is True
            self.pid = 12345
            self._command = command
            self._result = None
            self.returncode = 0

        def communicate(self, timeout=None):
            self._result = handler(self._command, timeout=timeout)
            self.returncode = self._result.returncode
            return self._result.stdout, self._result.stderr

    return Process


@pytest.mark.parametrize(("reason", "status"), [("load outside the public region", 0), ("solver timeout", 1)])
def test_unknown_requires_the_expected_reason(tmp_path, monkeypatch, reason, status):
    name = "strict/strlen-strict-no-padding"

    def verify(command, **kwargs):
        assert command[:4] == [sys.executable, "-m", "invexalign.cli", "verify"]
        assert "--native" in command and kwargs["timeout"] == 900
        folder = tmp_path / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "result.json").write_text(json.dumps({"verdict": "UNKNOWN", "reason": reason}))
        return subprocess.CompletedProcess(command, 2, "", "")

    monkeypatch.setattr(subprocess, "Popen", fake_popen(verify))
    assert runpy.run_path(str(RUNNER))["main"]([name, "--out", str(tmp_path)]) == status
    result = json.loads((tmp_path / "results.json").read_text())[name]
    assert bool(result["error"]) == bool(status)


def test_stale_result_cannot_mask_a_startup_crash(tmp_path, monkeypatch):
    name = "strict/strlen-strict-one-short"
    folder = tmp_path / name
    folder.mkdir(parents=True)
    (folder / "result.json").write_text(json.dumps({"verdict": "DIFFERENT", "reason": "stale"}))

    def crash(command, **kwargs):
        return subprocess.CompletedProcess(command, 1, "", "ModuleNotFoundError: No module named 'invexalign'")

    monkeypatch.setattr(subprocess, "Popen", fake_popen(crash))
    assert runpy.run_path(str(RUNNER))["main"]([name, "--out", str(tmp_path)]) == 1
    result = json.loads((tmp_path / "results.json").read_text())[name]
    assert "No module named 'invexalign'" in result["error"]


def test_missing_expected_verdict_fails(tmp_path):
    runner = tmp_path / "run.py"
    runner.write_bytes(RUNNER.read_bytes())
    (tmp_path / "expected.toml").write_text("[verdicts]\n[reasons]\n")
    (tmp_path / "extra").mkdir()
    (tmp_path / "extra/new.toml").touch()
    assert runpy.run_path(str(runner))["main"](["--out", str(tmp_path)]) == 1
    assert "missing expected verdict" in (tmp_path / "results.json").read_text()


def test_smoke_checks_each_result_and_reports_a_failed_recheck(tmp_path, monkeypatch):
    commands = []
    failed = "pldi19/strlen"

    def invoke(command, **kwargs):
        commands.append(command)
        assert "--native" not in command
        if command[3] == "recheck":
            assert "--case" in command
            return subprocess.CompletedProcess(command, int(command[4] == tmp_path / failed), "", "rejected")
        folder = command[command.index("--out") + 1]
        folder.mkdir(parents=True, exist_ok=True)
        name = folder.relative_to(tmp_path).as_posix()
        verdict = EXPECTED["verdicts"][name]
        reason = EXPECTED["reasons"].get(name, "")
        (folder / "result.json").write_text(json.dumps({"verdict": verdict, "reason": reason}))
        return subprocess.CompletedProcess(command, ("EQUIVALENT", "DIFFERENT", "UNKNOWN").index(verdict), "", "")

    monkeypatch.setattr(subprocess, "Popen", fake_popen(invoke))
    assert runpy.run_path(str(RUNNER))["main"](["--smoke", "--recheck", "--no-native", "--out", str(tmp_path)]) == 1
    results = json.loads((tmp_path / "results.json").read_text())
    assert list(results) == EXPECTED["smoke"]
    assert [name for name, result in results.items() if result["error"]] == [failed]
    assert [command[3] for command in commands] == ["verify", "recheck"] * 4
