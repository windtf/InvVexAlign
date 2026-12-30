#!/usr/bin/env python3
"""Write the page for the reviewer, and the file with one row for every test and every parameter.

    python3 runner/handoff.py --code CLONE          write README.md, handoff.json and, once there are runs, attempts.md
    python3 runner/handoff.py --code CLONE --check  compare them with what the records say today

CLONE is a clone of the code with the branches of the pull requests.

handoff.toml has the commits, and what was decided in words. Everything else comes from records: the summaries of the
clean runs, the rows that ``make review`` leaves behind, and the ledgers, inventories and checks in the commits. The
packed file of each run of a comparison is read here once more, and held against the digest that the ledger has.

A decision has to follow from the records, or this program stops. A finding is PASS on a pull request only if

- every step of the workflow ended with status 0 on exactly that commit, in a clean checkout,
- no test failed and none was skipped,
- each group of the review that belongs there has a test, and each test of it passes there, and
- at least one test of each finding fails on the commit that was reviewed, while the controls pass on both.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import tomllib
from collections import Counter
from collections.abc import Iterator, Mapping

ROOT = pathlib.Path(__file__).resolve().parents[1]
PLAN = tomllib.loads((ROOT / "handoff.toml").read_text())
REPOSITORY = PLAN["repository"]
EQUIVALENT, DIFFERENT = "EQUIVALENT", "DIFFERENT"
PASS, OPEN = "PASS", "OPEN"
#: The jobs that the project itself has in its workflow. The others were added for the reviews.
WORKFLOW = ("verify", "recheck")
GROUPS = {group["id"]: group for group in PLAN["group"]}
FINDINGS = {finding["name"]: finding for finding in PLAN["finding"]}
#: The finding that the tests in a record of ``make review`` belong to.
BELONGS = {group["record"]: group["finding"] for group in PLAN["group"]}
#: What a test says about the reviewed commit. The words after them come from the plan.
SHOWS, REFUSED = "It shows the defect", "The reviewed code already refused this"
CONTROL, UNAFFECTED = "A control, which passed before, too", "It passed before, too, so it shows no defect"


class Unfounded(SystemExit):
    """A decision that the records do not bear out."""


def need(condition: object, problem: str) -> None:
    if not condition:
        raise Unfounded(f"handoff: {problem}")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------- the commits


class Code:
    """What the commits of the code have."""

    def __init__(self, clone: pathlib.Path):
        self.clone = clone

    def git(self, *words: str) -> str:
        return subprocess.run(["git", *words], cwd=self.clone, capture_output=True, text=True, check=True).stdout.strip()

    def blob(self, commit: str, path: str) -> bytes | None:
        done = subprocess.run(["git", "cat-file", "blob", f"{commit}:{path}"], cwd=self.clone, capture_output=True, check=False)
        return done.stdout if done.returncode == 0 else None

    def table(self, commit: str, path: str) -> dict:
        data = self.blob(commit, path)
        need(data is not None, f"commit {commit[:12]} has no {path}")
        return json.loads(data)  # type: ignore[arg-type]

    def names(self, commit: str, folder: str) -> list[str]:
        return self.git("ls-tree", "--name-only", commit, f"{folder}/").split()

    def is_before(self, old: str, new: str) -> bool:
        return subprocess.run(["git", "merge-base", "--is-ancestor", old, new], cwd=self.clone, check=False).returncode == 0


# ------------------------------------------------------------ the clean runs


def summary(folder: str) -> dict:
    return json.loads((ROOT / folder / "summary.json").read_text())


def environment(folder: str, job: str = "verify") -> dict[str, object]:
    """What a job ran on, as its own log says it."""
    [log] = (ROOT / folder / "logs" / job).glob("*what-this-job-ran-on.log")
    found: dict[str, object] = {"log": log.relative_to(ROOT).as_posix()}
    packages = {}
    for line in log.read_text().splitlines():
        key, colon, value = line.partition(": ")
        if key == "package":
            name, _, version = value.partition("==")
            packages[name] = version
        elif colon:
            found[key] = value
    return {**found, "packages": packages}


def workflow(pull: Mapping) -> dict:
    """The complete run of a pull request, held against its commit."""
    found = summary(pull["run"])
    need((found["revision"], found["base"]) == (pull["commit"], pull["base"]), f"{pull['run']} is not about PR {pull['number']} as it is now")
    need(found["the base is an ancestor"], f"the base of PR {pull['number']} is not in its history")
    jobs = {job["job"]: job for job in found["jobs"]}
    failed = [f"{name}: {step}" for name, job in jobs.items() for step in job["failed steps"]]
    failed += [f"the job {name} did not run" for name in (*WORKFLOW, *pull["jobs"]) if name not in jobs]
    failed += [f"{name} did not start from a clean checkout" for name, job in jobs.items() if job["checkout"]["changed files before the first step"]]
    failed += [f"{name} tested another commit" for name, job in jobs.items() if job["checkout"]["commit"] != pull["commit"]]
    tests = {key: found["tests"][key] for key in ("tests", "passed", "failure", "error", "skipped")}
    if tests["passed"] != tests["tests"]:
        failed.append(f"{tests['tests'] - tests['passed']} of {tests['tests']} tests did not pass")
    for job in jobs.values():
        for step in job["steps"]:
            need(digest((ROOT / pull["run"] / step["log"]).read_bytes()) == step["sha256"], f"{pull['run']}/{step['log']} is not the log that the runner wrote")
    return {
        "folder": pull["run"],
        "started": found["started"],
        "ended": found["ended"],
        "tests": tests,
        "not as it should be": failed,
        "environment": environment(pull["run"]),
        "jobs": {
            name: [
                {key: step[key] for key in ("step", "in the workflow", "script", "exit status", "seconds", "log", "sha256")} | {"log": f"{pull['run']}/{step['log']}"}
                for step in job["steps"]
            ]
            for name, job in jobs.items()
        },
    }


# ------------------------------------------------------------- the tests


def reviewed(pull: Mapping, name: str) -> str:
    """The commit that a finding is about. A follow-up can be about a later one than the review before it."""
    return FINDINGS[name].get("reviewed", pull["reviewed"])


def records(pull: Mapping) -> Iterator[tuple[dict, pathlib.Path, str]]:
    """What ``make review`` left behind for each finding, with the log of the step that ran it."""
    steps = [step for job in summary(pull["run"])["jobs"] for step in job["steps"] if "make review" in step["script"]]
    for path in sorted((ROOT / pull["run"] / "review").glob("*.json")):
        found = json.loads(path.read_text())
        need(found["tested commit"] == pull["commit"], f"{path.relative_to(ROOT)} is not about PR {pull['number']} as it is now")
        need(not found["changed files in the checkout"], f"{path.relative_to(ROOT)} comes from a checkout with changes")
        named = [step["log"] for step in steps if found["finding"] in re.sub("[\"']", "", step["script"].split("FINDING=")[-1]).split()]
        whole = [step["log"] for step in steps if "FINDING" not in step["script"]]
        need(named or whole, f"no step of {pull['run']} ran the tests of {found['finding']}")
        yield found, path, f"{pull['run']}/{(named or whole)[0]}"


def tests(pull: Mapping) -> Iterator[dict]:
    """The record of each test and each parameter of this review, in its words. On the reviewed commit of this pull request, and on the proposed one."""
    for found, path, log in records(pull):
        if found["finding"].partition("-")[0] not in BELONGS:
            continue
        commit = reviewed(pull, BELONGS[found["finding"].partition("-")[0]])
        need(commit in found["commits with the fault"], f"{path.name} did not run on {commit[:8]}, which was reviewed")
        for index, row in enumerate(found["tests"]):
            yield flat(pull, found, row, commit) | {
                "evidence": {
                    "record": f"{path.relative_to(ROOT).as_posix()}, tests[{index}]",
                    "sha256": digest(path.read_bytes()),
                    "log": log,
                    "digests": row["evidence"],
                }
            }


def listed(value: object) -> list:
    return value if isinstance(value, list) else [] if value is None else [value]


def observed(side: Mapping, facts: Mapping) -> dict:
    """What a commit decided: how the test ended there, how its commands ended, and what was selected and started."""
    ends = [one["exit status"] for one in commands(facts, facts) if one.get("exit status") is not None]
    rest = {key: facts[key] for key in ("selected", "launched", "uncovered") if key in facts}
    return {"test": side["ended"], **({"exit statuses": ends} if ends else {}), **rest}


def commands(facts: Mapping, invocation: Mapping) -> list[dict]:
    """Each command of a test with its exit status and what it said."""
    named = facts.get("commands")
    if isinstance(named, Mapping):
        return [{"name": name, **one} for name, one in named.items()]
    lines, statuses = listed(invocation.get("command")), listed(invocation.get("exit status"))
    said = facts.get("said") or []
    said = said if len(lines) > 1 else [said]
    return [{"command": line, "exit status": status, "said": words} for line, status, words in zip(lines, statuses, said, strict=False)]


def flat(pull: Mapping, found: Mapping, row: Mapping, commit: str) -> dict:
    decision, trigger, more = row["control and decision"], row["trigger"], row.get("more", {})
    then, now = decision["on the old code"][commit], decision["on this code"]
    test = row["identity"]["test"] + (f"[{row['identity']['parameter']}]" if row["identity"]["parameter"] else "")
    name = row["identity"]["row"].split(" ")[0]
    # A fact that is not repeated for the old side came out the same there.
    old, new = ({**more, **invocation_of(row), **facts, "said": facts.get("said")} for facts in (then, now))
    control = decision["note"].startswith("a control")
    remark = next((one for one in PLAN["remark"] if is_about(one, row["identity"])), {})
    kind, why = remark.get("kind"), f". {remark['why']}" if remark else ""
    passed_before = then["ended"] == "passed"
    need(passed_before or not control, f"{test} is a control, and it fails on {commit[:8]}")
    need(not remark or passed_before == (kind != "smaller"), f"the remark about {test} does not fit how it ended on {commit[:8]}")
    if not passed_before:
        disposition = SHOWS + why
    elif kind == "refused":
        disposition = REFUSED + why
    else:
        disposition = (CONTROL if control else UNAFFECTED) + why
    return {
        "id": name,
        "finding": GROUPS[name]["finding"] if name in GROUPS else found["finding"],
        "requirement": GROUPS[name]["requirement"] if name in GROUPS else "Appendix",
        "pull request": pull["number"],
        "reviewed commit": commit,
        "proposed commit": pull["commit"],
        "base": pull["base"],
        "test": row["identity"]["test"],
        "parameter": row["identity"]["parameter"],
        "rerun": f"make review FINDING={found['finding']}, or here alone: {row['invocation']['test']}",
        "mutation": trigger.get("changed", ""),
        "left as it was": trigger.get("fixed", ""),
        "inputs and digests": more.get("about", {}),
        "observed trigger": trigger.get("reached", ""),
        "commands": {"reviewed": commands(old, old), "proposed": commands(new, new)},
        "expected decision": decision.get("expected", ""),
        "observed decision": {"reviewed": observed(then, old), "proposed": observed(now, new)},
        **({"restored": more["restored"]} if "restored" in more else {}),
        **({"selected attempt": more["selected"]} if "selected" in more else {}),
        **({"actual launches": more["launched"]} if "launched" in more else {}),
        **({"requested comparisons": more["requested"]} if "requested" in more else {}),
        **({"known launches": more["launches"]} if "launches" in more else {}),
        **({"checked outcomes": more["judged"]} if "judged" in more else {}),
        **({"uncovered": more["uncovered"]} if "uncovered" in more else {}),
        "positive control": decision.get("control", ""),
        "files of the test": found["files of the tests"],
        "ran on": found["ran on"],
        "seconds": row["invocation"]["seconds"],
        "disposition": disposition,
        "status": decision["status"],
        **({"gap": decision["gap"]} if decision["gap"] else {}),
    }


def is_about(remark: Mapping, identity: Mapping) -> bool:
    """Whether a remark in the plan is about this test and this parameter."""
    return remark["test"] == identity["test"] and identity["parameter"].endswith(remark.get("with", ""))


def invocation_of(row: Mapping) -> dict:
    return {key: row["invocation"][key] for key in ("command", "exit status") if key in row["invocation"]}


def group(name: str, number: int, rows: list[dict]) -> dict:
    """What the tests of one group show on one pull request."""
    mine = [row for row in rows if (row["id"], row["pull request"]) == (name, number)]
    ends = Counter(row["disposition"].partition(". ")[0] for row in mine)
    gaps = [f"{row['test'].partition('::')[2]}[{row['parameter']}] is open: {', '.join(row['gap'])}" for row in mine if row["status"] != PASS]
    gaps += [] if mine else ["it has no test that ran there"]
    return {
        "tests": len(mine),
        "show the defect": ends[SHOWS],
        "already refused": ends[REFUSED],
        "controls": ends[CONTROL],
        "unaffected": ends[UNAFFECTED],
        "status": OPEN if gaps else PASS,
        "gaps": gaps,
    }


# ---------------------------------------------------------- the runs of comparisons


#: What the page keeps of each report. The packed file and the logs have the whole report.
KEPT = ("exit status", "accepted", "verdict", "claims", "queries", "reproduced", "discharged", "doubt", "problems")


def short(check: Mapping) -> dict:
    return {key: check[key] for key in KEPT if key in check}


def attempts(code: Code, series: Mapping, here: str) -> tuple[list[dict], dict]:
    """Every run of a series: what it said, what the two checks of today found, and what it is worth."""
    name = series["name"]
    ledger = code.table(here, f"parity/attempts/candidate/{name}.json")
    inventory = code.table(here, f"parity/published/{name}.json")
    frozen = code.blob(here, f"parity/series/{name}.json") or b""
    report = code.table(here, "parity/report.json")
    rules = report["now"]["checked by"]["rules sha256"]
    checks = [code.table(here, path) for path in code.names(here, "parity/validated") if pathlib.PurePath(path).name.startswith(f"{name}-{rules[:12]}")]
    need(len(checks) == 1 and checks[0]["policy sha256"] == rules, f"there is not exactly one record of a check of {name} by the rules {rules[:12]}")
    [checked] = checks
    today = {run["attempt"]: run for part in (report, *report["archive"]) for run in part["runs"]}
    found, recovered = [], []
    for row in ledger["attempts"]:
        one, place = row["attempt"], inventory["packs"]
        inside = f"{place['folder']}/{one}.tar.xz".removeprefix("./")
        data = code.blob(place["commit"], inside)
        if data is not None and (digest(data), len(data)) == (row["pack"]["sha256"], row["pack"]["bytes"]):
            recovered.append(one)
        check, now = checked["attempts"].get(one, {}), today[one]
        reports = check.get("checks", {})
        full, clean = reports.get("from the programs", {}), reports.get("without packages", {})
        replays = full.get("replays", [])
        found.append(
            {
                "attempt": one,
                "comparison": row["comparison"],
                "series": name,
                "budget": row["budget"],
                "run by": {**check.get("producer", {}), "frozen record sha256": digest(frozen)},
                "checked by": {**checked["checker"], **check.get("checker", {}), "rules sha256": checked["policy sha256"], "when": check.get("checked")},
                "packed file": {**row["pack"], "recovered": one in recovered, "command": f"git cat-file blob {place['commit']}:{inside}"},
                "said then": {key: row[key] for key in ("state", "verdict", "reason", "claims", "open", "obligations") if key in row},
                "clean check": short(clean),
                "full check": short(full),
                "witness": {
                    "confirmed": bool(replays) and not full.get("doubt"),
                    "independent runs": sorted({f"{r['side']} in {r['engine']}: {r['result']}" for r in replays if r["independent"]}),
                    "without an engine": clean.get("doubt", ""),
                    "still open": full.get("open", []),
                }
                if row.get("verdict") == DIFFERENT
                else None,
                "structure": full.get("structure", {}),
                "obligations": full.get("obligations", {}),
                "holds today": check.get("answer", {}).get("state") == "finished",
                "answer today": {key: value for key, value in check.get("answer", {}).items() if key != "reason"},
                "counts for the present version": bool(now["counts"]) and not series["old"],
                "why not": "" if now["counts"] and not series["old"] else now.get("why not") or f"the series {name} belongs to an earlier version of the tool",
            }
        )
    ids, comparisons = [row["attempt"] for row in found], [row["comparison"] for row in found]
    need(sorted(ids) == sorted(inventory["attempts"]), f"the inventory of {name} and its ledger do not name the same runs")
    paths = {path: digest(code.blob(here, path) or b"") for path in (f"parity/series/{name}.json", f"parity/attempts/candidate/{name}.json", f"parity/published/{name}.json")}
    for path, pinned in series.get("digests", {}).items():
        need(paths[path] == pinned, f"{path} is not the file that the review pins")
    account = {
        "series": name,
        "digests": paths,
        "pinned by a review": sorted(series.get("digests", {})),
        "asked for": inventory["requested"],
        "expected": ids,
        "recovered": recovered,
        "checked": checked["checked"],
        "rejected": checked["rejected"],
        "unavailable": sorted({*checked["unavailable"], *(set(ids) - set(recovered))}),
        "without an outcome": checked.get("without an outcome", {}),
        "newly run": [] if series["old"] else ids,
        "retries": {one: [row["attempt"] for row in found if row["comparison"] == one] for one, n in Counter(comparisons).items() if n > 1},
        "proved": sorted({row["comparison"] for row in found if row["holds today"] and row["answer today"]["verdict"] == EQUIVALENT}),
        "refuted": sorted({row["comparison"] for row in found if row["holds today"] and row["answer today"]["verdict"] == DIFFERENT}),
    }
    return found, account


# --------------------------------------------------------------- the pages


def link(commit: str) -> str:
    return f"[`{commit[:8]}`]({REPOSITORY}/commit/{commit})"


def told(there: Mapping) -> str:
    """How the tests of a group came out: "24 tests: 22 show the defect, 2 are controls"."""
    if not there["tests"]:
        return ""
    parts = [f"{there['show the defect']} {'fails' if there['show the defect'] == 1 else 'fail'} on the reviewed commit"] if there["show the defect"] else []
    parts += [f"{there['already refused']} were refused there already"] if there["already refused"] else []
    parts += [f"{there['controls']} {'is a control' if there['controls'] == 1 else 'are controls'}"] if there["controls"] else []
    parts += [f"{there['unaffected']} passed before, too"] if there["unaffected"] else []
    return f"{there['tests']} {'test' if there['tests'] == 1 else 'tests'}: {', '.join(parts)}"


def entry(found: dict) -> str:
    """The page that a reviewer starts from."""
    pulls = {pull["number"]: pull for pull in PLAN["pull"]}
    lines = [f"# {PLAN['title']}", "", *PLAN["introduction"].strip().splitlines(), "", "## Decisions", ""]
    lines += [f"| Finding | {' | '.join(f'PR {number}' for number in pulls)} |", f"| --- |{' --- |' * len(pulls)}"]
    for plan in PLAN["finding"]:
        cells = []
        for number in pulls:
            decision = plan["decision"].get(str(number), "")
            gap = plan.get("blocker", {}).get(str(number), "")
            cells.append(f"**{decision}**. {gap}".strip() if decision else plan["elsewhere"])
        lines.append(f"| **{plan['name']}**, {plan['title']} | {' | '.join(cells)} |")
    lines += ["", "| Pull request | Commit that you reviewed | Commit now | Its base now | Logs of the whole workflow |", "| --- | --- | --- | --- | --- |"]
    for pull in PLAN["pull"]:
        page = f"[PR {pull['number']}]({REPOSITORY}/pull/{pull['number']}), {pull['title']}"
        logs = f"[all steps]({pull['page']})" if "run" in pull else pull["blocker"]
        commit = f"`{pull['commit']}`" if "run" in pull else "not proposed yet"
        base = f"`{pull['base']}`, {pull['base is']}" if "run" in pull else "not proposed yet"
        before = ", then ".join(f"`{one}`" for one in dict.fromkeys((pull["reviewed"], *(FINDINGS[name]["reviewed"] for name in pull.get("reviewed again for", ())))))
        lines.append(f"| {page} | {before} | {commit} | {base} | {logs} |")
    lines += ["", "## The groups of tests", "", *PLAN["groups"].strip().splitlines(), ""]
    lines += [f"| Group | What changes | {' | '.join(f'PR {number}' for number in pulls)} |", f"| --- | --- |{' --- |' * len(pulls)}"]
    for name, plan in GROUPS.items():
        cells = []
        for number, pull in pulls.items():
            there = found["groups"][name].get(number)
            record = f"{pull['run']}/review/{plan['record']}.md" if "run" in pull else ""
            wanted = number in plan["pull requests"]
            cells.append("not here" if not wanted else f"**{there['status']}**. [{told(there)}]({record})" if there and there["tests"] else f"**{OPEN}**")
        lines.append(f"| **{name}**, {plan['requirement']} | {plan['title']} | {' | '.join(cells)} |")
    lines += ["", *PLAN["closing"].strip().splitlines()]
    if found["accounts"]:
        lines += ["", "## The runs of the comparisons", "", *PLAN["runs"].strip().splitlines(), ""]
        columns = ("Series", "Run by", "Checked by", "Expected", "Recovered", "Checked", "Rejected", "Unavailable", "Newly run", "Proofs that hold", "Differences that hold")
        lines += [f"| {' | '.join(columns)} |", "| --- " * len(columns) + "|"]
        for name, account in found["accounts"].items():
            mine = [row for row in found["attempts"] if row["series"] == name]
            run = sorted({row["run by"]["commit"] for row in mine if row["run by"].get("commit")})
            by = sorted({row["checked by"]["commit"] for row in mine})
            numbers = [len(account[key]) for key in ("expected", "recovered", "checked", "rejected", "unavailable", "newly run", "proved", "refuted")]
            lines.append(f"| [`{name}`](attempts.md#{name}) | {', '.join(map(link, run))} | {', '.join(map(link, by))} | {' | '.join(map(str, numbers))} |")
    lines += ["", *PLAN["commands"].strip().splitlines(), ""]
    return "\n".join(lines) + "\n"


COLUMNS = ("Attempt", "It said", "Check without packages", "Check from the programs", "Graph", "Obligations that hold", "Independent runs", "Today")


def every_attempt(found: dict) -> str:
    lines = ["# Every published run, and what it is worth today", "", *PLAN["attempts"].strip().splitlines(), ""]
    for name, account in found["accounts"].items():
        mine = [row for row in found["attempts"] if row["series"] == name]
        by = mine[0]["checked by"]
        made = f"{len(mine)} attempts, run by {link(mine[0]['run by']['commit'])}"
        lines += [f"## {name}", "", f"{made}. Checked again by {link(by['commit'])} with the rules `{by['rules sha256'][:12]}`.", ""]
        pinned = account["pinned by a review"]
        lines += [f"- `{path}`: SHA-256 `{one}`{', the one that the review pins' if path in pinned else ''}" for path, one in account["digests"].items()]
        lines += ["", f"| {' | '.join(COLUMNS)} |", "| --- " * len(COLUMNS) + "|"]
        for row in mine:
            clean, full, witness = row["clean check"], row["full check"], row["witness"]
            shape = f"{row['structure']['nodes']} nodes, {row['structure']['edges']} edges" if row["structure"] else "none"
            held = ", ".join(f"{claim} {n['discharged']} of {n['required']}" for claim, n in row["obligations"].items())
            if witness:  # A difference needs no proof. The questions of its search came up before it was found.
                held = f"no proof. {full.get('reproduced', 0)} of {full.get('queries', 0)} earlier questions got the same answer"
            engines = "<br>".join(witness["independent runs"]) if witness else ""
            today = "counts" if row["counts for the present version"] else f"{'holds' if row['holds today'] else 'does not hold'}. {row['why not']}"
            said = row["said then"].get("verdict", row["said then"]["state"])
            cells = [f"`{row['attempt']}`", said, verdict(clean, witness), verdict(full, None), shape, held, engines, today]
            lines.append(f"| {' | '.join(cells)} |")
        lines.append("")
    return "\n".join(lines) + "\n"


def verdict(check: Mapping, witness: Mapping | None) -> str:
    if not check:
        return "not checked"
    word = f"accepts {check['verdict']}" if check["accepted"] else f"rejects it: {check['problems'][0]}"
    return word + (", and leaves it unconfirmed" if witness and check["doubt"] else "")


# ----------------------------------------------------------------- together


def scripts(pulls: Mapping[int, Mapping], runs: Mapping[int, dict]) -> Iterator[dict]:
    """The reviewer's own programs: the digest of each, and what it said on each commit."""
    for review in PLAN["review"]:
        name, sha256 = review["script"], review["script sha256"]
        need(digest((ROOT / "reviewed" / name).read_bytes()) == sha256, f"{name} is not the file that the review sent")
        for number, commit, log in ((int(number), *there) for number, there in review["on the reviewed commit"].items()):
            text = (ROOT / log).read_text()
            need(commit in text and sha256 in text and text.rstrip().endswith("exit status 1"), f"{log} does not show the faults")
            yield {"script": name, "pull request": number, "commit": commit, "exit status": 1, "log": log, "sha256": digest((ROOT / log).read_bytes())}
            if number not in runs:
                continue
            # A step that runs the program on an old commit names that commit first.
            [step] = [step for steps in runs[number]["jobs"].values() for step in steps if name in step["script"] and "OLD=" not in step["script"]]
            said = (ROOT / step["log"]).read_text()
            need(sha256 in said, f"{step['log']} is about another program")
            need(step["exit status"] == 0 and "FAIL" not in said, f"the program of the review still finds a fault: {step['log']}")
            commit, there = pulls[number]["commit"], {key: step[key] for key in ("log", "sha256")}
            yield {"script": name, "pull request": number, "commit": commit, "exit status": 0, **there, "command": step["script"]}


def gather(code: Code) -> dict:
    pulls = {pull["number"]: pull for pull in PLAN["pull"]}
    runs, rows = {}, []
    for number, pull in pulls.items():
        if "run" not in pull:
            need(pull.get("blocker"), f"PR {number} has no complete run, and nobody says why")
            continue
        for one in (pull["base"], pull["reviewed"], *(FINDINGS[name]["reviewed"] for name in pull.get("reviewed again for", ()))):
            need(code.is_before(one, pull["commit"]), f"PR {number} does not follow from {one[:8]}")
        runs[number] = workflow(pull)
        rows += tests(pull)
    unknown = [one["test"] for one in PLAN["remark"] if not any(is_about(one, row) for row in rows)]
    need(not unknown or len(runs) < len(pulls), f"the plan has a remark about a test that is not there: {unknown}")
    groups = {name: {number: group(name, number, rows) for number in plan["pull requests"] if number in runs} for name, plan in GROUPS.items()}
    findings = {}
    for plan in PLAN["finding"]:
        name = plan["name"]
        for number, decision in ((int(n), d) for n, d in plan["decision"].items()):
            mine = [group for group, words in GROUPS.items() if words["finding"] == name and number in words["pull requests"]]
            gaps = [f"PR {number} has no complete run"] if number not in runs else list(runs[number]["not as it should be"])
            gaps += [f"{one}: {gap}" for one in mine for gap in groups[one].get(number, {"gaps": []})["gaps"]]
            if number in runs and not any(groups[one][number]["show the defect"] for one in mine):
                gaps.append("no test shows the defect")
            need(decision in (PASS, OPEN), f"{name} on PR {number} is called {decision}")
            need(decision == OPEN or not gaps, f"{name} is called {decision} on PR {number}, but {', '.join(gaps[:3])}")
            need(decision == PASS or plan.get("blocker", {}).get(str(number)), f"{name} is open on PR {number}, and nobody says why")
        findings[name] = {key: plan[key] for key in ("title", "decision", "reviewed") if key in plan} | {"blocker": plan.get("blocker", {})}
    every, accounts = [], {}
    for series in PLAN.get("series", []):
        found, account = attempts(code, series, pulls[series["pull request"]]["commit"])
        every += found
        accounts[series["name"]] = account
    return {
        "schema": 2,
        "reviews": PLAN["review"],
        "findings": findings,
        "pull requests": [{**pull, "clean run": runs.get(number)} for number, pull in pulls.items()],
        "groups": groups,
        "scripts of the reviews": list(scripts(pulls, runs)),
        "accounts": accounts,
        "attempts": every,
        "tests": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--code", type=pathlib.Path, required=True)
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    found = json.loads(json.dumps(gather(Code(options.code))))
    found["groups"] = {name: {int(number): there for number, there in one.items()} for name, one in found["groups"].items()}
    texts = {"README.md": entry(found), "handoff.json": json.dumps(found, indent=1, ensure_ascii=False) + "\n"}
    if found["accounts"]:
        texts["attempts.md"] = every_attempt(found)
    if options.check:
        old = [name for name, text in texts.items() if not (ROOT / name).is_file() or (ROOT / name).read_text() != text]
        print(f"handoff: {'out of date: ' + ', '.join(old) if old else 'up to date'}")
        return 1 if old else 0
    for name, text in texts.items():
        (ROOT / name).write_text(text)
    print(f"handoff: {len(found['tests'])} rows of tests, {len(found['attempts'])} attempts, {len(found['pull requests'])} pull requests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
