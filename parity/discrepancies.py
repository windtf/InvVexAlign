from __future__ import annotations

import argparse
import pathlib
import re
import shlex
import shutil
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
LEDGER = ROOT / "parity" / "discrepancies.toml"


def _read(path):
    data = tomllib.loads(path.read_text())
    if type(data.get("schema")) is not int or data["schema"] != 1:
        raise ValueError("the discrepancy ledger must use schema 1")
    entries = data.get("discrepancies")
    if not isinstance(entries, list) or not entries or not all(isinstance(entry, dict) for entry in entries):
        raise ValueError("the ledger must list discrepancy tables")
    return entries


def load(path=LEDGER):
    entries = _read(path)
    if errors := _problems(entries, root=None):
        raise ValueError("\n".join(errors))
    return entries


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _repository_path(value, root, *, regular_file=False):
    try:
        path = (root / value).resolve()
    except (OSError, ValueError):
        return False
    return path.is_relative_to(root.resolve()) and (path.is_file() if regular_file else path.exists())


def _reproducer_exists(value, root):
    if _repository_path(value, root, regular_file=True):
        return True
    try:
        command = shlex.split(value)
    except ValueError:
        return False
    if not command:
        return False
    executable, *arguments = command
    if executable == "make":
        makefile = root / "Makefile"
        if not makefile.is_file():
            return False
        targets = re.findall(r"^([a-zA-Z0-9_][a-zA-Z0-9_.-]*):(?!=)", makefile.read_text(), re.MULTILINE)
        return bool(arguments) and all(target in targets for target in arguments)

    values = (argument.partition("=")[2] if argument.startswith("-") else argument for argument in arguments)
    paths = [value.partition("::")[0] for value in values if value]
    files = [path for path in paths if "/" in path or pathlib.Path(path).suffix or _repository_path(path, root, regular_file=True)]
    local_executable = _repository_path(executable, root, regular_file=True)
    if not local_executable and not (files and shutil.which(executable)):
        return False
    return all(_repository_path(path, root, regular_file=True) for path in files)


def _problems(entries, root):
    errors = []
    seen = set()
    for number, entry in enumerate(entries, start=1):
        identifier = entry.get("id")
        label = identifier if _text(identifier) else f"entry {number}"
        if _text(identifier):
            if identifier in seen:
                errors.append(f"{label} occurs more than once")
            seen.add(identifier)
        for field in ("id", "title", "reproducer"):
            if not _text(entry.get(field)):
                errors.append(f"{label} needs a {field}")
        status = entry.get("status")
        if status not in ("open", "resolved"):
            errors.append(f"{label} status must be open or resolved")
        if status == "resolved" and not _text(entry.get("resolution")):
            errors.append(f"{label} needs a resolution")

        evidence = entry.get("evidence")
        if not isinstance(evidence, list) or not evidence or not all(map(_text, evidence)):
            errors.append(f"{label} needs a list of evidence paths")
        elif root is not None:
            errors.extend(f"{label} evidence path does not exist in the repository: {path}" for path in evidence if not _repository_path(path, root))

        reproducer = entry.get("reproducer")
        if root is not None and _text(reproducer) and not _reproducer_exists(reproducer, root):
            errors.append(f"{label} reproducer does not exist: {reproducer}")
    return errors


def problems(entries, root=ROOT):
    return _problems(entries, root)


def open_items(entries):
    return [entry for entry in entries if entry.get("status") != "resolved"]


def main():
    parser = argparse.ArgumentParser(description="Check the discrepancy ledger.")
    parser.add_argument("--check", action="store_true", required=True, help="check the ledger for errors and open items")
    parser.add_argument("--ledger", type=pathlib.Path, default=LEDGER, help="read a different ledger file")
    options = parser.parse_args()
    try:
        entries = _read(options.ledger)
    except (OSError, ValueError) as error:
        print(error)
        return 1
    errors = problems(entries)
    errors.extend(f"{entry.get('id', 'Unnamed discrepancy')} is still open" for entry in open_items(entries))
    for error in errors:
        print(error)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
