#!/usr/bin/env python3
"""Put the log of runner/sibling_commands.sh into tables: every replay command of the follow-up, on the reviewed commit and on the new one.

    python3 replays.py LOG LINK

LOG is what the script wrote, and LINK is where the page leads to for all of it. The program shortens what the log says
and judges nothing: the statuses that the review requires stand in the log, and so do the ones that came out.
"""

import pathlib
import re
import sys

OUTCOME = ("reproduced:", "not confirmed:", "REJECTED:")


def histories(text):
    """Each history of the log: its title, what stands in its files, and its commands with both answers."""
    for part in re.split(r"^=== ", text, flags=re.M)[1:]:
        title, _, rest = part.partition("\n")
        if title == "In short":
            continue
        about, *files = re.split(r"^--- FILE=", rest, flags=re.M)
        commands = []
        for file in files:
            head, _, body = file.partition("\n")
            name, required = re.fullmatch(r"(\S+), required exit status: (\d)", head).groups()
            answers = {}
            for who, command, said, status in re.findall(r"^\[(old|this)\] \$ (.*?)\n(.*?)^\[\1\] exit status (\d)", body, re.M | re.S):
                answers.setdefault(command, {})[who] = (int(status), said.splitlines())
            commands += [(name, command, int(required), both) for command, both in answers.items()]
        yield title, about.splitlines(), commands


def reason(lines):
    """The last word of the command, and the problems that it names before a refusal."""
    [last] = [line for line in lines if line.startswith(OUTCOME)]
    if last.startswith("REJECTED:"):
        return "REJECTED: " + "; ".join(line.strip() for line in lines if re.match(r"  (?!left  on|right on)", line))
    return last


def cell(text):
    return text.replace("|", "\\|").replace("<", "&lt;")


def main():
    log, link = sys.argv[1:]
    text = pathlib.Path(log).read_text()
    old, new = (re.search(rf"^\[{who}\] is (\w+)", text, re.M)[1] for who in ("old", "this"))
    every = list(histories(text))
    count = sum(len(commands) for _, _, commands in every)
    wrong = {who: sum(both[who][0] != required for _, _, commands in every for _, _, required, both in commands) for who in ("old", "this")}
    lines = ["# The replay commands, on the old commit and on the new one", ""]
    lines += [f"*Old* is `{old}`, the commit that was reviewed. *New* is `{new}`. Both read the same {len(every)} bundles, and each file of them with both commands. That makes {count} commands on each commit."]
    lines += [f"{wrong['old'] or 'None'} of them end in another way on the old commit than the review requires, and {wrong['this'] or 'none'} on the new one.", ""]
    lines += [f"Each table has the exit status and the reason that the command gives. [The log]({link}) has all that it prints, and before that the digests of both starts, of the manifest and of both files. After the commands it compares the digests again."]
    for title, about, commands in every:
        lines += ["", f"## {title}", ""]
        rows = [line for line in about if line.startswith(("counterexample.json:", "unconfirmed-1.json:", "    rows:"))]
        for head, told in zip(rows[::2], rows[1::2], strict=True):
            name, _, rest = head.partition(": ")
            lines.append(f"- `{name}`: {rest.replace(', word', ', and word')}. The rows say {told.removeprefix('    rows: ')}")
        same = next(line for line in about if line.startswith("the same start"))
        damaged = next(line for line in about if line.startswith("files that the manifest"))
        lines += [f"- Do both files start both functions in the same state? {'Yes' if same.endswith('True') else 'No'}. Files that the manifest does not describe: {'none' if damaged.endswith('[]') else damaged}"]
        lines += ["", "| Command | Required | Old | New |", "| --- | --- | --- | --- |"]
        for name, command, required, both in commands:
            cells = []
            for who in ("old", "this"):
                status, said = both[who]
                mark = f"**{status}**" if status != required else str(status)
                cells.append(f"{mark}. {cell(reason(said))}")
            typed = command.replace("$BUNDLE/$FILE", f"$BUNDLE/{name}")
            lines.append(f"| `{typed}` | {required} | {' | '.join(cells)} |")
    print("\n".join(lines))
    return 1 if wrong["this"] else 0


sys.exit(main())
