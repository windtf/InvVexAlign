#!/usr/bin/env python3
"""Write a page that people can read for each finding: one line for every test and every parameter.

    python3 pages.py FOLDER...

Each folder has the files that ``make review`` leaves in runs/review, one for each finding. The page next to such a file
only shortens what it says. The file itself has the full record of each test: the command, its output, what was changed
and what was not, both results, the control, and the digests of the evidence.
"""

import json
import pathlib
import re
import sys


def short(value: object, width: int) -> str:
    """A value in one cell of a table."""
    if isinstance(value, list) and len(value) == 1:
        value = value[0]
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = re.sub(r"/tmp/[\w./-]+/", "", " ".join(text.split()))
    text = text if len(text) <= width else text[: width - 1].rstrip() + "…"
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;").replace("*", "\\*").replace("`", "'")


def ended(side: dict) -> str:
    """How a test ended, with the first words of its complaint."""
    end = side["ended"]
    if end == "passed":
        return "passes"
    kind, _, words = end.partition(": ")
    words = words.removeprefix("AssertionError: ")
    return f"{'fails' if kind == 'failure' else kind}: {short(words, 130)}" if words else end


def page(path: pathlib.Path) -> str:
    found = json.loads(path.read_text())
    rows, olds = found["tests"], found["commits with the fault"]
    failed = [sum(row["control and decision"]["on the old code"][old]["ended"] != "passed" for row in rows) for old in olds]
    passed = sum(row["control and decision"]["on this code"]["ended"] == "passed" for row in rows)
    lines = [
        f"# {found['finding']}: {found['title']}",
        "",
        *(f"On `{old}`, which has the fault, {count} of {len(rows)} tests fail.  " for old, count in zip(olds, failed, strict=True)),
        f"On `{found['tested commit']}`, which has the repair, {passed} of {len(rows)} pass.",
        "",
        f"To repeat all of it: `{found['command']}`. [{path.name}]({path.name}) has the full record of each test.",
        "",
        f"| Row | Test and parameter | What was changed | {' | '.join(f'On `{old[:8]}`' for old in olds)} | Here | Status |",
        f"| --- | --- | --- | {' | '.join('---' for _ in olds)} | --- | --- |",
    ]
    for row in rows:
        who, decision = row["identity"], row["control and decision"]
        name = who["test"].partition("::")[2]
        name = f"`{name}`" + (f"<br>{short(who['parameter'], 80)}" if who["parameter"] else "")
        note = decision["note"].partition(",")[0].replace("it passes on the old code as well", "shows no old fault")
        status = decision["status"] + (f" ({note})" if note else "") + "".join(f"<br>{short(gap, 100)}" for gap in decision["gap"])
        before = " | ".join(ended(decision["on the old code"][old]) for old in olds)
        changed = short(row["trigger"].get("changed", ""), 150)
        lines.append(f"| {who['row']} | {name} | {changed} | {before} | {ended(decision['on this code'])} | {status} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    for folder in map(pathlib.Path, sys.argv[1:]):
        for path in sorted(folder.glob("*.json")):
            path.with_suffix(".md").write_text(page(path))
            print(path.with_suffix(".md"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
