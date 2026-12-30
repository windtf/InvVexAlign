#!/usr/bin/env python3
"""Write the entry page for the reviewer, the page about every attempt, and the file that a program can read.

    python3 runner/handoff.py --code CLONE          write README.md, attempts.md and handoff.json
    python3 runner/handoff.py --code CLONE --check  compare them with what the records say today

CLONE is a clone of the code with the branches of the pull requests and of the packed files.

handoff.toml has the commits, and what was decided in words. Everything else comes from records: the summaries of the
clean runs, the rows of the tests, and the ledgers, inventories and checks that are in the commits themselves. The packed
file of each attempt is read here once more and held against the digest that the reviewed ledger has.

A decision has to follow from the records, or this program stops. A pull request is READY, or MERGED, only if every step of its
workflow ended with status 0 on that very commit, in a clean checkout, and no test failed or was skipped. A finding is
CLOSED only if each row of the review has a test, and each test of it passes on every pull request that has the repair.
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
WORKFLOW = ("verify", "recheck")


class Unfounded(SystemExit):
    """A decision that the records do not bear out."""


#: The decisions about a pull request that need a complete run without a fault.
PASSED = ("READY", "MERGED")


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

    def blob(self, commit: str, path: str) -> bytes | None:
        done = subprocess.run(["git", "cat-file", "blob", f"{commit}:{path}"], cwd=self.clone, capture_output=True, check=False)
        return done.stdout if done.returncode == 0 else None

    def table(self, commit: str, path: str) -> dict:
        data = self.blob(commit, path)
        need(data is not None, f"commit {commit[:12]} has no {path}")
        return json.loads(data)  # type: ignore[arg-type]

    def names(self, commit: str, folder: str) -> list[str]:
        done = subprocess.run(["git", "ls-tree", "--name-only", commit, f"{folder}/"], cwd=self.clone, capture_output=True, text=True, check=True)
        return done.stdout.split()

    def files(self, commit: str) -> str:
        """The name of the whole tree of files. Two commits with one name have the same files."""
        return subprocess.run(["git", "rev-parse", f"{commit}^{{tree}}"], cwd=self.clone, capture_output=True, text=True, check=True).stdout.strip()

    def parents(self, commit: str) -> str:
        return subprocess.run(["git", "log", "-1", "--format=%P", commit], cwd=self.clone, capture_output=True, text=True, check=True).stdout.strip()


# ----------------------------------------------------- the pull requests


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
    failed += [f"the job {name} did not run" for name in WORKFLOW if name not in jobs]
    failed += [f"{name} did not start from a clean checkout" for name, job in jobs.items() if job["checkout"]["changed files before the first step"]]
    failed += [f"{name} tested another commit" for name, job in jobs.items() if job["checkout"]["commit"] != pull["commit"]]
    tests = {key: found["tests"][key] for key in ("tests", "passed", "failure", "error", "skipped")}
    if tests["passed"] != tests["tests"]:
        failed.append(f"{tests['tests'] - tests['passed']} of {tests['tests']} tests did not pass")
    return {
        "folder": pull["run"],
        "started": found["started"],
        "ended": found["ended"],
        "tests": tests,
        "not as it should be": failed,
        "environment": environment(pull["run"]),
        "jobs": {
            name: [{key: step[key] for key in ("step", "in the workflow", "script", "exit status", "seconds", "log", "sha256")} for step in job["steps"]]
            for name, job in jobs.items()
        },
    }


# ------------------------------------------------------------- the tests


def rows(pull: Mapping, code: Code) -> Iterator[dict]:
    """The record of each test and each parameter that shows a finding, on one pull request.

    A finding that was repaired earlier names the commit that has the repair and the tests as they were, and its tests are
    compared there. Such a record says nothing about this pull request, and it does not count here.
    """
    plan = tomllib.loads((code.blob(pull["commit"], "docs/review.toml") or b"").decode())
    for folder in pull.get("review", []):
        logs = [step for job in summary(str(pathlib.PurePath(folder).parent))["jobs"] for step in job["steps"] if "make review" in step["script"]]
        for path in sorted((ROOT / folder).glob("*.json")):
            found = json.loads(path.read_text())
            if found["tested commit"] != pull["commit"]:
                elsewhere = plan.get(found["finding"], {}).get("at")
                need(found["tested commit"] == elsewhere, f"{path.relative_to(ROOT)} is not about PR {pull['number']} as it is now")
                continue
            need(not found["changed files in the checkout"], f"{path.relative_to(ROOT)} comes from a checkout with changes")
            log = next((step["log"] for step in logs if found["finding"] in re.sub("[\"']", "", step["script"].split("FINDING=")[-1]).split()), None)
            log = log or next((step["log"] for step in logs if "FINDING" not in step["script"]), None)
            for row in found["tests"]:
                yield {
                    "identity": {
                        "finding": found["finding"],
                        **row["identity"],
                        "pull request": pull["number"],
                        "commits with the fault": found["commits with the fault"],
                        "commits with the repair": found["commits with the repair"],
                        "tested commit": found["tested commit"],
                        "files of the tests": found["files of the tests"],
                    },
                    "invocation": {
                        "folder": found["folder"],
                        **row["invocation"],
                        "environment": found["ran on"],
                        "log": f"{pathlib.PurePath(folder).parent.as_posix()}/{log}" if log else None,
                    },
                    **{key: value for key, value in row.items() if key not in ("identity", "invocation")},
                    "full record": path.relative_to(ROOT).as_posix(),
                }


def finding(plan: Mapping, tests: list[dict]) -> dict:
    """What the tests show about one finding, for each pull request that has the repair."""
    found = {}
    for number in plan["pull requests"]:
        mine = [row for row in tests if (row["identity"]["pull request"], row["identity"]["finding"].partition("-")[0]) == (number, plan["name"])]
        there = {row["identity"]["row"].split(" ")[0] for row in mine}
        gaps = [f"{plan['name']}.{n} has no test" for n in range(1, plan["rows"] + 1) if f"{plan['name']}.{n}" not in there]
        gaps += [f"{row['identity']['test']}[{row['identity']['parameter']}] is open" for row in mine if row["control and decision"]["status"] != "PASS"]
        failed = [(commit, row) for row in mine for commit, was in row["control and decision"]["on the old code"].items() if was["ended"] != "passed"]
        old = Counter(commit for commit, _ in failed)
        other = Counter(commit for commit, row in failed if "remark" in row["control and decision"])
        found[number] = {"tests": len(mine), "fail on the old code": dict(old), "of these for another reason": dict(other), "gaps": gaps if mine else ["no test ran"]}
    return found


# ---------------------------------------------------------- the attempts


def attempts(code: Code, series: Mapping, commits: Mapping[int, str]) -> tuple[list[dict], dict]:
    """Every attempt of a series: what it said, what the two checks of today found, and what it is worth."""
    name, here = series["name"], commits[series["pull request"]]
    ledger = code.table(series["ledger at"], f"parity/attempts/candidate/{name}.json")
    listed = code.table(here, f"parity/published/{name}.json")
    frozen = code.blob(series["ledger at"], f"parity/series/{name}.json")
    report = code.table(here, "parity/report.json")
    # A commit keeps the records of earlier checks. The one that counts was made by the rules that the report was made by.
    rules = report["now"]["checked by"]["rules sha256"]
    checks = [code.table(here, p) for p in code.names(here, "parity/validated") if pathlib.PurePath(p).name.startswith(f"{name}-{rules[:12]}")]
    need(len(checks) == 1 and checks[0]["policy sha256"] == rules, f"there is not exactly one record of a check of {name} by the rules {rules[:12]}")
    [checked] = checks
    today = {run["attempt"]: run for part in (report, *report["archive"]) for run in part["runs"]}
    then = {run["attempt"]: run for run in code.table(series["ledger at"], "parity/report.json")["runs"]} if series["old"] else {}
    found, recovered = [], []
    for row in ledger["attempts"]:
        one, place = row["attempt"], listed["packs"]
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
                "run by": {**check.get("producer", {}), "frozen record sha256": digest(frozen or b"")},
                "checked by": {**checked["checker"], **check.get("checker", {}), "rules sha256": checked["policy sha256"], "when": check.get("checked")},
                "packed file": {
                    **row["pack"],
                    "recovered": one in recovered,
                    "command": (f"git fetch origin {place['branch']} && " if place.get("branch") else "") + f"git cat-file blob {place['commit']}:{inside}",
                },
                "said then": {key: row[key] for key in ("state", "verdict", "reason", "claims", "open", "obligations") if key in row},
                "clean check": _short(clean),
                "full check": _short(full),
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
                "open obligations": full.get("lacking", {}),
                "conflicts": sorted({r["conflict"] for r in replays if r["conflict"]}),
                "eligible then": then[one]["counts"] if one in then else None,
                "holds today": check.get("answer", {}).get("state") == "finished",
                "answer today": {key: value for key, value in check.get("answer", {}).items() if key != "reason"},
                "counts for the present version": bool(now["counts"]) and not series["old"],
                "why not": "" if now["counts"] and not series["old"] else now.get("why not") or f"the series {name} belongs to an earlier version of the tool",
            }
        )
    ids, comparisons = [row["attempt"] for row in found], [row["comparison"] for row in found]
    need(sorted(ids) == sorted(listed["attempts"]), f"the inventory of {name} and its ledger do not name the same attempts")
    account = {
        "series": name,
        "digests": {
            f"parity/series/{name}.json": digest(frozen or b""),
            f"parity/attempts/candidate/{name}.json": digest(code.blob(series["ledger at"], f"parity/attempts/candidate/{name}.json") or b""),
        },
        "asked for": listed["requested"],
        "expected": ids,
        "recovered": recovered,
        "checked": checked["checked"],
        "rejected": checked["rejected"],
        "unavailable": sorted({*checked["unavailable"], *(set(ids) - set(recovered))}),
        "newly run": [] if series["old"] else ids,
        "retries": {one: [row["attempt"] for row in found if row["comparison"] == one] for one, n in Counter(comparisons).items() if n > 1},
        "proved": sorted({row["comparison"] for row in found if row["holds today"] and row["answer today"]["verdict"] == EQUIVALENT}),
        "refuted": sorted({row["comparison"] for row in found if row["holds today"] and row["answer today"]["verdict"] == DIFFERENT}),
    }
    for key, pinned in series.get("digests", {}).items():
        need(account["digests"][key] == pinned, f"{key} is not the file that the review pins")
    return found, account


#: What the page keeps of each report. The packed file and the logs have the whole report.
KEPT = ("exit status", "accepted", "verdict", "claims", "queries", "reproduced", "discharged", "doubt", "problems")


def _short(check: Mapping) -> dict:
    return {key: check[key] for key in KEPT if key in check}


# --------------------------------------------------------------- the pages


def link(commit: str, path: str = "", text: str = "") -> str:
    where = f"{REPOSITORY}/blob/{commit}/{path}" if path else f"{REPOSITORY}/commit/{commit}"
    return f"[{text or f'`{commit[:8]}`'}]({where})"


def entry(found: dict) -> str:
    """The page that a reviewer starts from."""
    pulls = {pull["number"]: pull for pull in PLAN["pull"]}
    lines = [f"# {PLAN['title']}", "", *PLAN["introduction"].strip().splitlines(), "", "## Decisions", ""]
    lines += ["| Finding | Decision | What the tests show |", "| --- | --- | --- |"]
    for plan in PLAN["finding"]:
        parts = [
            f"PR {number}: {_failing(there)}, and all {there['tests']} pass now" if not there["gaps"] else f"PR {number}: {there['gaps'][0]}"
            for number, there in found["findings"][plan["name"]]["tests"].items()
        ]
        lines.append(f"| **{plan['name']}**, {plan['title']} | {_decided(plan)} | {'. '.join(parts)} |")
    lines += ["", "| Pull request | Commit that was reviewed | Commit now | Base now | Decision |", "| --- | --- | --- | --- | --- |"]
    for pull in PLAN["pull"]:
        page = f"[PR {pull['number']}]({REPOSITORY}/pull/{pull['number']}), {pull['title']}"
        old = "the same" if pull["reviewed"] == pull["commit"] else f"`{pull['reviewed']}`"
        logs = f". [All logs]({pull['page']})" if "page" in pull else ""
        lines.append(f"| {page} | {old} | `{pull['commit']}` | `{pull['base'][:8]}`, {pull['base is']} | {_decided(pull)}{logs} |")
    lines += ["", "| Gate | Decision | First thing in the way | Conditions with a test | Comparisons proved |", "| --- | --- | --- | --- | --- |"]
    for name, gate in found["gates"].items():
        tested = f"{gate['conditions'] - len(gate['without a test'])} of {gate['conditions']}"
        proved = f"{gate['comparisons'] - len(gate['pending']) - len(gate['attempted, not proved'])} of {gate['comparisons']}" if "comparisons" in gate else ""
        lines.append(f"| {name}, {gate['title']} | {gate['decision']} | {gate['blocker']} | {tested} | {proved} |")
    lines += ["", f"The last two columns come from `parity/report.json` in PR {max(pulls)}, and count what is in that commit."]
    lines += ["", "## Every test and every attempt", ""]
    lines += ["| | R10 | R11 | R12 |", "| --- | --- | --- | --- |"]
    for number, pull in pulls.items():
        pages = {path.stem.partition("-")[0]: path for folder in pull.get("review", []) for path in sorted((ROOT / folder).glob("R1[012]*.md"))}
        if pages:
            cells = [f"[{pages[name].stem}]({pages[name].relative_to(ROOT).as_posix()})" if name in pages else "" for name in ("R10", "R11", "R12")]
            lines.append(f"| PR {number} | {' | '.join(cells)} |")
    lines += ["", *PLAN["records"].strip().splitlines(), ""]
    columns = ("Series", "Run by", "Expected", "Recovered", "Checked", "Rejected", "Unavailable", "Newly run", "Proofs that hold", "Differences that hold")
    if found["accounts"]:
        lines += [f"| {' | '.join(columns)} |", "| --- " * len(columns) + "|"]
    else:
        lines.append("There is none here yet, because the runs belong to the pull requests that are still open above.")
    for name, account in found["accounts"].items():
        run = sorted({row["run by"]["commit"][:8] for row in found["attempts"] if row["series"] == name and row["run by"].get("commit")})
        numbers = [len(account[key]) for key in ("expected", "recovered", "checked", "rejected", "unavailable", "newly run", "proved", "refuted")]
        lines.append(f"| [`{name}`](attempts.md#{name}) | {', '.join(f'`{one}`' for one in run)} | {' | '.join(map(str, numbers))} |")
    for pair, change in found["compared"].items():
        new, lost = (", ".join(f"`{one}` ({kind})" for kind, one in change[what]) or "none" for what in ("new", "lost"))
        lines += ["", f"**From {pair.replace(' and ', ' to ')}.** Answers that are new: {new}. Answers that are lost: {lost}."]
    lines += ["", *PLAN["commands"].strip().splitlines(), ""]
    return "\n".join(lines) + "\n"


def _failing(there: Mapping) -> str:
    """How many tests fail on each old commit: "31 of 65 tests fail on `b49470e3`, 31 of 65 tests fail on `61b8c05b`"."""
    other = there["of these for another reason"]
    told = [
        f"{number} of {there['tests']} tests fail on `{commit[:8]}`" + (f" ({other[commit]} of them for another reason than the fault)" if commit in other else "")
        for commit, number in there["fail on the old code"].items()
    ]
    return ", ".join(told) or "none fails on the old code"


def _decided(one: Mapping) -> str:
    merged = f" as {link(one['merged'])}, with the same files" if "merged" in one else ""
    return f"**{one['decision']}**{merged}" + (f". {one['blocker']}" if one.get("blocker") else "")


COLUMNS = (
    *("Attempt", "It said", "Check without packages", "Check from the programs", "Graph", "Obligations that hold"),
    *("Independent runs", "Counted then", "Today"),
)


def every_attempt(found: dict) -> str:
    lines = ["# Every attempt, and what it is worth today", "", *PLAN["attempts"].strip().splitlines(), ""]
    for name, account in found["accounts"].items():
        mine = [row for row in found["attempts"] if row["series"] == name]
        by = mine[0]["checked by"]
        made = f"{len(mine)} attempts, run by {link(mine[0]['run by']['commit'])}"
        lines += [f"## {name}", "", f"{made}. Checked again by {link(by['commit'])} with the rules `{by['rules sha256'][:12]}`.", ""]
        lines += [f"- `{path}`: SHA-256 `{one}`" for path, one in account["digests"].items()]
        lines += ["", f"| {' | '.join(COLUMNS)} |", "| --- " * len(COLUMNS) + "|"]
        for row in mine:
            clean, full, witness = row["clean check"], row["full check"], row["witness"]
            shape = f"{row['structure']['nodes']} nodes, {row['structure']['edges']} edges" if row["structure"] else "none"
            shown = {claim: (n["discharged"], n["required"]) for claim, n in row["obligations"].items()}
            # A claim can lack what a question would need, such as a measure that falls. Then nobody could ask it, and it is open all the same.
            shown |= {claim: (0, n) for claim, n in row["open obligations"].items() if n and claim not in shown}
            held = ", ".join(f"{claim} {holds} of {required}" for claim, (holds, required) in shown.items())
            if witness:  # A difference needs no proof. The questions of its search came up before it was found.
                held = f"no proof. {full.get('reproduced', 0)} of {full.get('queries', 0)} earlier questions got the same answer"
            told = "<br>".join(witness["independent runs"]) if witness else ""
            before = {True: "yes", False: "no", None: ""}[row["eligible then"]]
            today = "counts" if row["counts for the present version"] else f"{'holds' if row['holds today'] else 'does not hold'}. {row['why not']}"
            said = row["said then"].get("verdict", row["said then"]["state"])
            cells = [f"`{row['attempt']}`", said, _verdict(clean, witness), _verdict(full, None), shape, held, told, before, today]
            lines.append(f"| {' | '.join(cells)} |")
        lines.append("")
    return "\n".join(lines) + "\n"


def _verdict(check: Mapping, witness: Mapping | None) -> str:
    if not check:
        return "not checked"
    word = f"accepts {check['verdict']}" if check["accepted"] else f"rejects it: {check['problems'][0]}"
    return word + (", and leaves it unconfirmed" if witness and check["doubt"] else "")


# ----------------------------------------------------------------- together


def gather(code: Code) -> dict:
    pulls = {pull["number"]: pull for pull in PLAN["pull"]}
    runs, tests = {}, []
    for number, pull in pulls.items():
        if "run" in pull:
            runs[number] = workflow(pull)
            tests += rows(pull, code)
        wrong = runs[number]["not as it should be"] if number in runs else ["it has no complete run"]
        need(pull["decision"] not in PASSED or not wrong, f"PR {number} is called {pull['decision']}, but {', '.join(wrong)}")
        need(pull["decision"] in PASSED or pull.get("blocker"), f"PR {number} is {pull['decision']}, and nobody says why")
        need(("merged" in pull) == (pull["decision"] == "MERGED"), f"PR {number} is {pull['decision']}, and its merge does not fit that")
        if "merged" in pull:
            need(pull["commit"] in code.parents(pull["merged"]).split(), f"{pull['merged'][:8]} is not the merge of PR {number}")
            need(code.files(pull["merged"]) == code.files(pull["commit"]), f"the merge of PR {number} has other files than the commit with the logs")
    # A test can fail on the old code for another reason than the fault. Then the plan says so, and the test does not pass for a sign of the fault.
    for name, remarks in PLAN.get("remarks", {}).items():
        for test, remark in remarks.items():
            path, bracket, parameter = test.partition("[")
            about = [row for row in tests if (row["identity"]["finding"], row["identity"]["test"]) == (name, path)]
            mine = [row for row in about if not bracket or row["identity"]["parameter"] == parameter.removesuffix("]")]
            need(mine, f"{name} has no test {test}, and the plan has a remark about it")
            for row in mine:
                row["control and decision"]["remark"] = remark
    findings = {}
    for plan in PLAN["finding"]:
        shown = finding(plan, tests)
        gaps = [f"PR {number}: {gap}" for number, there in shown.items() for gap in there["gaps"]]
        need(plan["decision"] != "CLOSED" or not gaps, f"{plan['name']} is called closed, but {', '.join(gaps[:3])}")
        need(plan["decision"] == "CLOSED" or plan.get("blocker"), f"{plan['name']} is {plan['decision']}, and nobody says why")
        findings[plan["name"]] = {**{key: plan[key] for key in ("title", "decision")}, "blocker": plan.get("blocker", ""), "tests": shown}
    commits = {number: pull["commit"] for number, pull in pulls.items()}
    counted = code.table(commits[max(commits)], "parity/report.json")["gates"]
    need([gate["name"] for gate in PLAN["gate"]] == list(counted), "the gates here are not the ones of the report")
    need(all(gate["decision"] == "OPEN" for gate in PLAN["gate"]), "nothing decides a gate yet, so none can be passed")
    every, accounts = [], {}
    for series in PLAN.get("series", []):
        found, account = attempts(code, series, commits)
        every += found
        accounts[series["name"]] = account
    compared = {}
    for old, new in PLAN.get("compared", []):
        before, after = ({(kind, one) for kind in ("proved", "refuted") for one in accounts[name][kind]} for name in (old, new))
        compared[f"{old} and {new}"] = {"new": sorted(map(list, after - before)), "lost": sorted(map(list, before - after))}
    return {
        "schema": 1,
        "review": PLAN["review"],
        "pull requests": [{**pull, "run": runs.get(number)} for number, pull in pulls.items()],
        "findings": findings,
        "gates": {gate["name"]: {**gate, **counted[gate["name"]]} for gate in PLAN["gate"]},
        "accounts": accounts,
        "compared": compared,
        "attempts": every,
        "tests": tests,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--code", type=pathlib.Path, required=True)
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    found = json.loads(json.dumps(gather(Code(options.code))))
    found["findings"] = {name: {**one, "tests": {int(n): t for n, t in one["tests"].items()}} for name, one in found["findings"].items()}
    texts = {
        "README.md": entry(found),
        "attempts.md": every_attempt(found),
        "handoff.json": json.dumps(found, indent=1, ensure_ascii=False) + "\n",
    }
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
