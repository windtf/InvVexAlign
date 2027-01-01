#!/usr/bin/env python3
"""The state of all 59 comparisons, worked out from recorded evidence.

    python3 parity/report.py              write docs/parity.md and parity/report.json
    python3 parity/report.py --check      change nothing, fail if either is out of date
    python3 parity/report.py --at-once 3  judge three runs at a time

No comparison runs here, and nothing here decides whether a gate passes. The page and the data come
from the same rows, and the rows from the manifest, the ledger of the authors' checker, the
record of the old tool, the ledger of today's tool, and the acceptance matrix. What has not run
is called pending. It is not a failure, and never counts as one.

Which attempts of today's tool count is not for this program to say. ``candidate.standing``
says it, and gives the reason for each one that does not. ``run --pending`` asks the same
question, so it runs exactly the comparisons that are unsettled here. For the current series it
judges every packed file again, so writing this page takes a few seconds for each run. What an
earlier check has written down is only compared with that. If the two do not agree, the page
says so and has the new answer, and the exit status is 1. Closed historical series are read from
their validated records for today's rules unless ``--recheck-archive`` is passed.

The tables speak of the current series alone. Runs of earlier versions of the tool have a
section of their own, with what each one said then and what a check by today's rules found.
An attempt that is on this machine and in no ledger would make a page that nobody else can
write. So this program refuses, and says which one to collect first.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from collections import Counter

import acceptance
import candidate
import checker
import contracts
import erratum

import cases
from invexalign.bundle import SAFETY, TERMINATION

HERE = pathlib.Path(__file__).resolve().parent
PAGE = HERE.parent / "docs" / "parity.md"
DATA = HERE / "report.json"
NOT_RUN = {"state": "not_run"}
#: What a proof can show besides the theorem, and the head of its column.
BESIDES = {SAFETY: "Memory", TERMINATION: "Return"}


class NotRecorded(RuntimeError):
    """There is an attempt that no ledger has, so a report would leave something out."""


GATES = {
    "A": "existing behaviour",
    "B": "the 20 public comparisons",
    "C": "the 59 comparisons of the paper",
    "D": "everything that the original supports",
    "E": "wider coverage",
    "R": "reliability and maintenance",
}


def _load(name: str) -> dict:
    return json.loads((HERE / name).read_text())


def rows(ledger: dict, standing: dict) -> list[dict]:
    """One record for each comparison. Every table comes from these."""
    manifest, before = _load("manifest.json"), _load("baseline/before.json")
    main = ledger["summary"]["main"]
    found = []
    for name, case in manifest["cases"].items():
        claim = contracts.contract(name)
        attempts = [row for row in ledger["attempts"] if row["case"] == name]
        counted = next((row for row in attempts if name in main and row["attempt"] == main[name]["attempt"]), None)
        old = before["cases"][name]
        found.append(
            {
                "id": name,
                "gates": case["gates"],
                "required": case["required"],
                "contract": {
                    **case["contract"],
                    "profile": claim.profile,
                    "assumption": claim.assume,
                    "registers compared": list(claim.exit),
                    "memory compared": True,
                },
                "programs": {
                    side: {
                        "image sha256": manifest["images"][case[side]["image"]]["sha256"],
                        "function": case[side]["function"],
                        "provenance": manifest["images"][case[side]["image"]]["provenance"],
                    }
                    for side in ("left", "right")
                },
                "paper": case["paper"]["outcome"],
                "archived run": _archived(case.get("archived run")),
                "reference": _measured(counted) if counted else NOT_RUN,
                "reference attempts": [row["attempt"] for row in attempts],
                "before": {key: old[key] for key in ("outcome", "reason", "scope") if key in old},
                "now": _today(name, standing),
                "now attempts": [row["attempt"] for row in standing["attempts"] if row["comparison"] == name],
            }
        )
    return found


def _today(name: str, standing: dict) -> dict:
    """What today's tool has to show for a comparison: the attempt that counts, or the last one with the reason why it does not."""
    mine = [row for row in standing["attempts"] if row["comparison"] == name]
    if not mine:
        return NOT_RUN
    decision = standing["decisions"][name]
    shown = next((row for row in mine if row["attempt"] == decision["counts"]), mine[-1])
    keys = ("attempt", "state", "verdict", "reported", "reason", "claims", "open", "assistance", "abstract operations")
    keys += ("obligations", "counters", "budget", "commit", "used")
    return {**{key: shown[key] for key in keys if key in shown}, "counts": decision["counts"] is not None, "why not": decision["why"]}


def _archived(run: dict | None) -> dict:
    if run is None:
        return {"outcome": "the artifact has no log of this comparison"}
    kept = {key: run.get(key, "not in the log") for key in ("outcome", "checker revision", "started")}
    return {**kept, "comparison of memory": erratum.standing(run["checker revision"])}


def _measured(row: dict) -> dict:
    keys = ("attempt", "contract", "contract today", "reworded since", "state", "answer", "reason", "suspected", "proof", "seed")
    keys += ("wall seconds", "user seconds", "peak resident kB", "peak resident kB, sampled", "peak address space kB, sampled", "limits")
    return {key: row[key] for key in keys if key in row}


def proved(row: dict, column: str) -> bool:
    """Whether a column of a row holds a proof of the theorem of that row. A proof about fewer inputs is not one."""
    run = row[column]
    if column == "reference":
        return run.get("answer") == "equivalent"
    if column == "before":
        return run["outcome"] == "EQUIVALENT" and "scope" not in run
    return run.get("counts", False) and run["verdict"] == candidate.EQUIVALENT


def _besides(found: list[dict], claim: str) -> dict:
    """The proofs that count and also show a claim that no theorem of the paper makes, and those that leave it open."""
    mine = [row for row in found if proved(row, "now")]
    return {
        "shown": [row["id"] for row in mine if claim in row["now"]["claims"]],
        "open": {row["id"]: row["now"]["open"][claim] for row in mine if claim not in row["now"]["claims"]},
    }


def gates(found: list[dict]) -> dict[str, dict]:
    """What keeps each gate open, as far as these records show it."""
    state = {}
    matrix = acceptance.conditions().values()
    for gate, name in GATES.items():
        mine = [entry for entry in matrix if entry.gate == gate]
        state[gate] = {"name": name, "conditions": len(mine), "without a test": [entry.id for entry in mine if not entry.checks]}
        if members := [row for row in found if gate in row["gates"]]:
            state[gate] |= {
                "comparisons": len(members),
                "pending": [row["id"] for row in members if row["now"] == NOT_RUN],
                "attempted, not proved": [row["id"] for row in members if row["now"] != NOT_RUN and not proved(row, "now")],
            }
    return state


def _complete(standing: dict) -> dict:
    """The same, if every attempt in it is on record."""
    for row in standing["attempts"]:
        if not row["on record"] and row["state"] != candidate.MISSING:
            raise NotRecorded(f"{row['attempt']} is on this machine and in no ledger. `candidate.py collect --series {standing['series']}` adds it")
    return standing


def series_now() -> dict:
    """What the attempts of the current series come to. A series that nobody has frozen yet has none."""
    name = candidate.PLAN["series"]
    if name in candidate.series.names():
        return _complete(candidate.standing(name))
    empty = {"counts": None, "why": "no attempt", "excluded": {}}
    names = (*contracts.names(), *contracts.variants(), *cases.FURTHER)
    head = {"series": name, "requested": candidate.series.members(candidate.PLAN["requested"]), "published in": None, "checked by": None}
    return {**head, "problems": [f"the series {name} is not frozen yet"], "attempts": [], "decisions": dict.fromkeys(names, empty)}


RECHECK_ARCHIVE = False


def _archived_standing(name: str) -> dict | None:
    """Verify pins, ledger, and validated record for a closed archived series without re-solving every bundle."""
    if RECHECK_ARCHIVE:
        return None
    past = candidate.history.gather(name)
    record = candidate.record_of(name, past.frozen)
    if not past.closed or not past.inventory or past.problems or record.problems:
        return None
    if set(record.rows) != set(past.entries) or (record.table or {}).get("problems"):
        return None
    if any(one not in record.rows for one in (record.table or {}).get("checked", ())):
        return None
    every = candidate.series.entries(past.frozen)
    mine = list(past.entries.values())
    rows, answers = [], {}
    for entry in mine:
        row = entry.row
        if row is None or entry.problems or row["state"] == candidate.LOST:
            return None
        validated = record.rows.get(entry.attempt)
        pack = row.get("pack") or {}
        if validated is None or validated.get("pack sha256") != pack.get("sha256") or validated.get("comparison") != entry.comparison:
            return None
        answer = dict(validated["answer"])
        if "state" not in answer:
            return None
        budget = entry.budget or ""
        rows.append(
            {
                "attempt": entry.attempt,
                "comparison": entry.comparison,
                "budget": budget,
                **candidate._record(entry),
                **answer,
                "checked": validated["checked"],
            }
        )
        answers.setdefault(entry.comparison, []).append((entry.attempt, budget, candidate._with_the_past(answer, entry, record)))
    stale = candidate._stale(name, past)
    decisions = {one: candidate.decision(one, past.frozen, answers.get(one, [])) for one in every}
    if stale:
        decisions = {one: {**row, "counts": None, "why": stale} for one, row in decisions.items()}
    return {
        "series": name,
        "requested": past.requested,
        "published in": past.inventory["ledger"]["commit"],
        "checked by": record.checkers(),
        "problems": [stale] if stale else [],
        "attempts": rows,
        "decisions": decisions,
    }


def archive() -> list[dict]:
    """The series of the past. They are worth what a check by today's rules finds, and no table counts them."""
    found = []
    for name in candidate.history.names():
        if name == candidate.PLAN["series"]:
            continue
        standing = _archived_standing(name) or _complete(candidate.standing(name))
        runs = [{**_run(row, standing["decisions"].get(row["comparison"])), "its run said": row.get("its run said")} for row in standing["attempts"]]
        head = {key: standing[key] for key in ("series", "requested", "published in", "checked by", "problems")}
        found.append({**head, "settled": sorted(n for n, row in standing["decisions"].items() if row["counts"]), "runs": runs})
    return found


def data() -> dict:
    ledger, standing = checker.ledger(), series_now()
    found, counts = rows(ledger, standing), ledger["summary"]
    return {
        "schema": 7,
        "contracts": contracts.contract("s000-gcc").version,
        "now": {
            **{key: standing[key] for key in ("series", "requested", "published in", "checked by", "problems")},
            "attempted": sum(row["now"] != NOT_RUN for row in found),
            "proved": [row["id"] for row in found if proved(row, "now")],
            # Nobody has run these.
            "pending": [row["id"] for row in found if row["now"] == NOT_RUN],
            # `candidate.py run --pending` would run these: every comparison, every variant and every further case that has no run that counts.
            "unsettled": [name for name, row in standing["decisions"].items() if row["counts"] is None],
            "besides": {claim: _besides(found, claim) for claim in BESIDES},
            "abstract": {row["id"]: kept for row in found if proved(row, "now") and (kept := row["now"]["abstract operations"])},
        },
        "archive": archive(),
        "variants": {name: _today(name, standing) for name in contracts.variants()},
        "further": {name: {"for": row["for"], "needs": row["verdict"], "now": _today(name, standing)} for name, row in cases.FURTHER.items()},
        "runs": [_run(row, standing["decisions"].get(row["comparison"])) for row in standing["attempts"]],
        "before": {
            "proved": [row["id"] for row in found if proved(row, "before")],
            "proved under the old contract": [row["id"] for row in found if "scope" in row["before"]],
        },
        "reference": {"attempted": counts["attempted"], "proved": [row["id"] for row in found if proved(row, "reference")], "pending": counts["pending"]},
        "gates": gates(found),
        "rows": found,
        "launches": [_measured(row) for row in ledger["attempts"]],
    }


def _run(row: dict, decision: dict | None) -> dict:
    """One attempt of today's tool, and whether it counts."""
    keys = ("attempt", "comparison", "budget", "state", "verdict", "reported", "claims", "open", "obligations", "commit", "used", "pack", "checked")
    if decision is None:
        return {**{key: row[key] for key in keys if key in row}, "counts": False, "why not": "nobody has defined such a comparison"}
    first = row["attempt"] == decision["counts"]
    why = "" if first else decision["excluded"].get(row["attempt"]) or decision["why"] or "another run of this comparison counts already"
    return {**{key: row[key] for key in keys if key in row}, "counts": first, "why not": why}


# ------------------------------------------------------------------- the page


def _time(seconds: float) -> str:
    return f"{seconds / 60:.0f} min" if seconds >= 60 else f"{seconds:.0f} s"


def _ended(run: dict) -> str:
    """How a run of the authors' checker ended, in a few words."""
    words = {
        "not_run": "not run yet",
        "timed_out": "no answer in time",
        "out_of_memory": "out of memory",
        "crashed": "crashed",
        "interrupted": "cut off",
        "invalid_evidence": "records do not fit",
        "blocked_before_start": "did not start",
    }
    ending = {"equivalent": "proved", "not_proved": "not proved"}.get(run.get("answer", "")) or words[run["state"]]
    if "suspected" in run:
        ending += " close to its memory limit"
    return ending + (f", {_time(run['wall seconds'])}" if "wall seconds" in run else "")


def _without_an_answer(rows: list[dict]) -> list[str]:
    """How the runs of the authors' checker ended that proved nothing, in the words of the table, the most frequent first."""
    runs = [row["reference"] for row in rows if row["reference"]["state"] != "not_run" and row["reference"].get("answer") != "equivalent"]
    endings = Counter(_ended({key: value for key, value in run.items() if key != "wall seconds"}) for run in runs)
    if not endings:
        return []
    return [f"  How the other {len(runs)} ended: " + ", ".join(f"*{ending}* {count}" for ending, count in endings.most_common()) + "."]


def _shown(run: dict) -> str:
    """What today's tool has to show for a comparison, in a few words."""
    if run == NOT_RUN:
        return "not run yet"
    if not run["counts"]:
        return f"does not count: {run['why not']}"
    answer = {candidate.EQUIVALENT: "proved", candidate.DIFFERENT: "different", candidate.UNKNOWN: "unknown, as it should be"}[run["verdict"]]
    return f"{answer}, {_time(run['used']['wall seconds'])}"


def _also(run: dict, claim: str) -> str:
    """Whether the proof that counts also shows a claim that the theorem does not make."""
    if not run.get("counts") or run["verdict"] != candidate.EQUIVALENT:
        return ""
    return "yes" if claim in run["claims"] else f"open: {run['open'][claim]}"


def _gate(state: dict) -> str:
    parts = []
    if state.get("pending"):
        parts.append(f"{len(state['pending'])} of {state['comparisons']} comparisons have not been run")
    if state.get("attempted, not proved"):
        parts.append(f"{len(state['attempted, not proved'])} of {state['comparisons']} have been run without a proof that counts")
    if state["without a test"]:
        parts.append(f"{len(state['without a test'])} of {state['conditions']} conditions have no test yet")
    return ", ".join(parts) or "its tests have to pass on the release"


def page(found: dict) -> str:
    total, reference, now, before = len(found["rows"]), found["reference"], found["now"], found["before"]
    [old] = [row for row in found["rows"] if row["id"] in before["proved under the old contract"]]
    outside = " and ".join(f"{name} = {value if value < 10 else hex(value)}" for name, value in old["before"]["scope"]["leaves out"].items())
    logs = [row["archived run"] for row in found["rows"] if "checker revision" in row["archived run"]]
    positive = [run for run in logs if run["outcome"] == "Equivalent: yes"]
    unknown = sum(run["comparison of memory"] == "uncertain" for run in positive)
    lines = [
        "# Parity with the PLDI 2019 checker",
        "",
        "This page is written by `parity/report.py` from recorded runs. Do not edit it. The same records are in [report.json](../parity/report.json).",
        "",
        f"- **InvVexAlign now:** {now['attempted']} of {total} attempted, {len(now['proved'])} proved, {len(now['pending'])} pending.",
        *_apart(now),
        f"- **InvVexAlign before this work:** proved {len(before['proved'])} of these theorems. It proved `{old['id']}` under its old contract,",
        f"  which keeps the buffer away from the image of the program. The theorem has no such condition: {outside} is one of its inputs,",
        f"  and the old proof leaves it out. Its contracts could not state the other {total - 1} at all.",
        f"- **The authors' checker, run here:** {reference['attempted']} of {total} attempted, "
        f"{len(reference['proved'])} proved, {len(reference['pending'])} pending.",
        *_without_an_answer(found["rows"]),
        "",
        "## The six decisions",
        "",
        "Every gate is open. The program that decides them does not exist yet, and this page only says what is missing.",
        "",
        "| Gate | What is missing |",
        "| --- | --- |",
        *(f"| {gate}, {state['name']} | {_gate(state)} |" for gate, state in found["gates"].items()),
        "",
        "The conditions are in [acceptance.toml](../parity/acceptance.toml), each with the tests that show it.",
        "",
        "## Every comparison",
        "",
        "*Paper* is Figure 10. *Authors' checker* is the public version of their tool, run here on one core for up to an hour with at most",
        "12,000,000 KiB of address space. *Close to its memory limit* means that it crashed there without a reason, so the limit is only a guess.",
        "*Before* is InvVexAlign at the start of this work. *Fixed arrays* means that its contracts had no way to speak of several arrays",
        "at fixed addresses, and *reads anywhere* that they only allowed reads from a buffer.",
        "*Now* is the present version. A proof counts if it is automatic, if two fresh checks accept it, and if the solver has just said that",
        "the authors' claim follows from it.",
        "",
        "The last two columns are claims of our own, and no theorem of the paper makes them. *Memory* says that every access stays in the memory",
        "that the contract names, and that nothing faults. *Return* says that both functions return. *Open* is the number of obligations without",
        "a proof. Such a gap is a gap in that claim. It says nothing against the theorem, which compares the results of runs that return.",
        "",
        "| Comparison | Paper | Authors' checker | Before | Now | Memory | Return |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in found["rows"]:
        name = row["id"] + (" \\*" if "B" in row["gates"] else "")
        cells = (name, row["paper"], _ended(row["reference"]), _before(row), _shown(row["now"]), *(_also(row["now"], claim) for claim in BESIDES))
        lines.append(f"| {' | '.join(cells)} |")
    lines += [
        "",
        "\\* one of the authors' 20 public comparisons.",
        "",
        *_further(found["further"]),
        *_runs(found),
        "## What the archived logs show",
        "",
        f"The authors published the logs of {len(logs)} runs, and {len(positive)} end with *Equivalent: yes*.",
        "They identify the programs, and `parity/manifest.json` compares our binaries with them.",
        "They are weaker evidence for the outcome. In April 2020 the authors fixed a flaw:",
        "with it, the final comparison of memory compared the two *initial* memories.",
        f"The versions that made {unknown} of these logs were never published, and the oldest public version has the flaw.",
        "So nobody can tell whether these runs compared memory. The runs in the table above use the fixed version.",
        "[erratum.py](../parity/erratum.py) shows the difference on a small pair of programs.",
        "",
        "## What the proofs of the authors' checker show",
        "",
        '"Equivalent: yes" is only the last line of a log. `parity/success.py` follows the whole log: the alignment that it ends with, whether every',
        "edge leads through the two programs, whether the entry and the exit say what the theorem says, and whether the solver said yes to",
        "every step. The tool goes on without a yes in two cases, after an error of its solver, and when a fact takes the place of a failed one.",
        "*Open* counts these steps. *Seed* is the one that the tool chose, as it was asked to.",
        "",
        "| Launch | Nodes | Edges | Steps | Open | Seed |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        *(_proof(row) for row in found["launches"] if "proof" in row),
        "",
        "## Every launch of the authors' checker",
        "",
        "Only the series `main` counts. The *early* launches came before the limits were enforced and recorded,",
        "and the *trial* ones tested the recording itself. [published.json](../parity/attempts/published.json) names every",
        "launch of this table, and `parity/frozen.json` has its digest, so none of them can go missing or change without a word.",
        "",
        *_older_contracts(found["launches"]),
        "| Launch | How it ended | Peak resident memory |",
        "| --- | --- | ---: |",
    ]
    for row in found["launches"]:
        memory = max(row.get("peak resident kB", 0), row.get("peak resident kB, sampled", 0))
        lines.append(f"| `{row['attempt']}` | {_ended(row)} | {f'{memory / 1024:,.0f} MiB' if memory else ''} |")
    return "\n".join([*lines, ""])


def _apart(now: dict) -> list[str]:
    """What the proofs that count leave open besides their theorems, and which of them do not know what an operation does."""
    if not now["proved"]:
        return []
    texts = {SAFETY: "stay in the memory of their contract", TERMINATION: "always return"}
    lines = []
    for claim, found in now["besides"].items():
        rest = " and ".join(f"`{name}`" for name in found["open"])
        lines.append(f"  In {len(found['shown'])} of these proofs, both functions also {texts[claim]}{f'. This is open for {rest}' if rest else ''}.")
    abstract = " and ".join(f"`{name}`" for name in now["abstract"])
    lines.append(f"  In {len(now['proved']) - len(now['abstract'])} of these proofs, every operation has its exact meaning.")
    if abstract:
        lines.append(f"  {abstract} compute with floating-point numbers. There a proof only knows that equal operands give equal results,")
        lines.append("  as in the authors' tool.")
    return lines


def _older_contracts(launches: list[dict]) -> list[str]:
    """What it means that a launch was made for an earlier version of its contract."""
    lines = []
    for version in sorted({row["contract"]["version"] for row in launches if "reworded since" in row}):
        rows = [row for row in launches if "reworded since" in row and row["contract"]["version"] == version]
        rules = sorted({rule for row in rows for rule in row["reworded since"]})
        [today] = {row["contract today"]["version"] for row in rows}
        lines += [
            f"Of these launches, {len(rows)} name version {version} of the contracts. Today's is version {today}. The two differ in what they say",
            f"about {' and '.join(rules)}. {contracts.why(version)} These are words about that tool, and they do not steer it.",
            "The programs, the lists of registers, the conditions, the settings and so the command are the same in both versions.",
            "`parity/checker.py` compares each of them with what the run was asked, so these runs answer today's question.",
            "",
        ]
    return lines


def _further(found: dict) -> list[str]:
    """The comparisons beyond the 59, with the answer that each one needs."""
    good = sum(row["now"] != NOT_RUN and row["now"]["counts"] for row in found.values())
    lines = [
        "## Beyond the 59",
        "",
        f"These {len(found)} comparisons are not in the paper, so none of them counts as one of the 59. {good} of them have a run with the right answer.",
        "[further.toml](../parity/further.toml) says what each one is for and which answer it needs. The tool sees neither. Where a function can read",
        "outside its memory, `UNKNOWN` is right. Then the run has to give that as its reason, and the tool has to say it again to the judge.",
        "",
        "| Comparison | For | It needs | Now |",
        "| --- | --- | --- | --- |",
    ]
    return [*lines, *(f"| {name} | {', '.join(row['for'])} | `{row['needs']}` | {_shown(row['now'])} |" for name, row in found.items()), ""]


def _runs(found: dict) -> list[str]:
    """Every attempt of today's tool, with the exact names of those that count, and a reason for each of the others."""
    lines = [
        "## Every run of InvVexAlign",
        "",
        f"The series is `{found['now']['series']}`. Before its first run, a file in `parity/series` said what each run has to be: the comparison and its",
        "contract, the two programs, the source of the tool, the solver, the limits and the whole command. `parity/judge.py` holds every run against that",
        "file, and lets two new processes check the evidence, one without any installed package and one from the programs themselves.",
        "It believes nothing that a run says about itself. This page was written from the packed files, and each of them was judged once more for it.",
        "What earlier checks have found stands in `parity/validated`. It is only compared with that, and gives no run any credit.",
        "`parity/history.py` knows every run that was started or published, so none of them can disappear from this list.",
        "",
        *(f"**Something is wrong with the records:** {problem}.\n" for problem in found["now"]["problems"]),
    ]
    if not found["runs"]:
        return [*lines, "There is no run yet.", "", *_archive(found)]
    lines += ["| Run | Answer | Obligations | Time | Counts |", "| --- | --- | ---: | ---: | --- |"]
    for run in found["runs"]:
        seconds = f"{run['used']['wall seconds']:.0f} s" if "used" in run else ""
        lines.append(f"| `{run['attempt']}` | {run.get('verdict', run['state'])} | {run.get('obligations', '')} | {seconds} | {run['why not'] or 'yes'} |")
    others = found["variants"] | {name: row["now"] for name, row in found["further"].items()}
    wrong = [f"`{name}`" for name, row in others.items() if row != NOT_RUN and row["counts"] and row["verdict"] == candidate.DIFFERENT]
    proofs = [f"`{name}`" for name in (*found["now"]["proved"], *(n for n, row in others.items() if row != NOT_RUN and proved({"now": row}, "now")))]
    return [
        *lines,
        "",
        f"Proofs that count: {', '.join(proofs) or 'none'}.",
        f"Mistakes that were found and confirmed on both programs: {', '.join(wrong) or 'none'}.",
        "",
        *_archive(found),
    ]


def _archive(found: dict) -> list[str]:
    """The runs of earlier series, with what they said then and what they are worth today."""
    if not found["archive"]:
        return []
    lines = [
        "## Runs of earlier versions",
        "",
        "These runs belong to earlier series. Since then the tool or its plan has changed. They stay as they were, and none counts in the tables above. *It",
        "said* is only what the run itself put on record on that day. *Today's check* comes from the recorded check under today's rules (re-verified from the",
        "packed files with `--recheck-archive` or `make parity-recheck`).",
        "",
    ]
    for one in found["archive"]:
        made = sorted({run["commit"][:12] for run in one["runs"] if "commit" in run})
        place = f"published in {one['published in'][:12]}" if one["published in"] else "never published"
        lines += [f"**`{one['series']}`**, run by commit {' and '.join(made)}, {place}. {_checked_by(one)}", ""]
        lines += [f"**Something is wrong with its records:** {problem}.\n" for problem in one["problems"]]
        lines += ["| Run | It said | Today's check |", "| --- | --- | --- |"]
        for run in one["runs"]:
            said = run["its run said"] or {}
            today = f"holds, {run['verdict']}" if run["state"] == candidate.FINISHED else f"{run['state']}: {run['why not'].partition(': ')[2]}"
            lines.append(f"| `{run['attempt']}` | {said.get('verdict') or said.get('state', '')} | {today} |")
        lines.append("")
    return lines


def _checked_by(one: dict) -> str:
    """Who checked an old series by today's rules, and when."""
    if not (by := one["checked by"]) or not by["versions"]:
        return "Nobody has checked it by today's rules yet."
    days = sorted({run["checked"][:10] for run in one["runs"] if "checked" in run})
    commits = sorted({version["commit"][:12] for version in by["versions"]})
    dirty = ", with changes that are in no commit" if any(version["changed since"] for version in by["versions"]) else ""
    return f"Checked again on {' and '.join(days)} by commit {' and '.join(commits)}{dirty}, with the rules {by['rules sha256'][:12]}."


def _proof(row: dict) -> str:
    proof = row["proof"]
    numbers = (proof["nodes"], proof["edges"], proof["steps"], proof["steps"] - proof["shown"], row["seed"]["used"])
    return f"| `{row['attempt']}` | {' | '.join(map(str, numbers))} |"


def _before(row: dict) -> str:
    if row["before"]["outcome"] == "EQUIVALENT":
        return "proved" if proved(row, "before") else "proved under the old contract"
    return "cannot state it: " + ("reads anywhere" if "reads" in row["before"]["reason"] else "fixed arrays")


def texts() -> dict[pathlib.Path, str]:
    found = data()
    return {PAGE: page(found), DATA: json.dumps(found, indent=1) + "\n"}


def stale(written: dict[pathlib.Path, str] | None = None) -> list[str]:
    """The files that do not say what the records say."""
    return [str(path.relative_to(HERE.parent)) for path, text in (written or texts()).items() if not path.exists() or path.read_text() != text]


def main() -> int:
    global RECHECK_ARCHIVE
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--at-once", type=int, default=candidate.AT_ONCE, metavar="N", help="judge this many runs at a time")
    parser.add_argument("--recheck-archive", action="store_true", help="also unpack and re-solve every archived historical series")
    options = parser.parse_args()
    candidate.AT_ONCE = options.at_once
    previous = RECHECK_ARCHIVE
    RECHECK_ARCHIVE = options.recheck_archive
    try:
        written = texts()
    except NotRecorded as problem:
        print(f"report: nothing was {'compared' if options.check else 'written'}. {problem}", file=sys.stderr)
        return 1
    finally:
        RECHECK_ARCHIVE = previous
    found = json.loads(written[DATA])
    problems = [problem for one in (found["now"], *found["archive"]) for problem in one["problems"]]
    if away := [run["attempt"] for one in (found, *found["archive"]) for run in one["runs"] if run["state"] == candidate.UNAVAILABLE]:
        print(f"report: the packed files of {len(away)} runs are not here, so they do not count. `candidate.py fetch` gets them")
    if options.check:
        old = stale(written)
        for problem in problems:
            print(f"report: {problem}")
        print(f"report: {'out of date: ' + ', '.join(old) if old else 'up to date'}")
        return 1 if old or problems else 0
    for path, text in written.items():
        path.write_text(text)
    total, now, reference = len(found["rows"]), found["now"], found["reference"]
    print(f"report: authors' checker {reference['attempted']} of {total} attempted, {len(reference['proved'])} proved")
    print(f"report: InvVexAlign {now['attempted']} of {total} attempted, {len(now['proved'])} proved")
    for run in found["runs"]:
        print(f"report: {run['attempt']} {'counts: ' + run['verdict'] if run['counts'] else 'does not count. ' + run['why not']}")
    for one in found["archive"]:
        held = sum(run["state"] == candidate.FINISHED for run in one["runs"])
        print(f"report: of the {len(one['runs'])} runs of the earlier series {one['series']}, {held} hold by today's rules. They do not count for this version")
    for problem in problems:
        print(f"report: {problem}")
    print("report: all six gates are open")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
