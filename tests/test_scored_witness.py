"""A6 of the third review: a witness that contradicts itself counts for nothing in the benchmark, even if all digests around it fit.

``tests/test_saved_witness.py`` has the other rows of finding A, which are about the commands of the verifier. The judge of the
benchmark believes these commands, and at the time of the review it never asked for the processor. So a saved run on the processor
that says "agrees" next to another result passed there, and the mutant was settled by it.

The series here has one comparison, a variant with a wrong sum. Its frozen command has ``--native``, so its witness has a row of
Unicorn and one of the processor for each function. A test submits it as it is, or with one bit of a saved result changed and
everything around it made to fit: the manifest, the log, the record of the run, its seal, the ledger, the packed file and the
inventory. Nothing from here goes into a score.
"""

import json
import shutil

import disposable
import oracle
import pytest
from disposable import LEDGERS, LOCAL, ROOT, clone
from records import digest
from test_r12 import DIFFERENCE, commands, named
from test_saved_answers import CONSUMERS, identity
from test_saved_witness import INDEPENDENT, SIDE, SIDES, row_of

pytest_plugins = ["telling"]
pytestmark = pytest.mark.skipif(oracle.runner("x86_64") != [], reason="this needs an x86-64 processor")

SERIES = "witnessed"
WITNESS = "bundle/counterexample.json"
INTACT = "test_a6_the_intact_witness_counts"


def witnessed(folder):
    """One genuine run of the comparison. It is not on record yet."""
    made, end = clone(ROOT, folder), '"--jobs", "{jobs}"]'
    plan = made.root / "parity" / "plan.toml"
    # The plan has the word since the series m5c. The versions of the review did not have it yet.
    plan.write_text(plan.read_text().replace(end, end.replace("]", ', "--native"]')))
    disposable.freeze(made, SERIES, [DIFFERENCE])
    assert made.read(f"parity/series/{SERIES}.json")["commands"]["verify"][-1] == "--native"
    ran = made.candidate("run", *named(DIFFERENCE))
    assert ran.status == 0, ran


@pytest.fixture
def submitted(tmp_path_factory, tmp_path):
    """Publish the run, with or without a change in its witness, and give a new clone of that. Its work folder is empty."""

    def give(change=None):
        shutil.copytree(disposable.shared(tmp_path_factory, SERIES, witnessed), tmp_path / "submitted", symlinks=True)
        made = disposable.Clone(tmp_path / "submitted")
        [one] = made.local()
        path = made.root / LOCAL / one / WITNESS
        saved = json.loads(path.read_text())
        if change:
            change(saved)
            path.write_text(json.dumps(saved, indent=1) + "\n")
            disposable.fit(made.root / LOCAL / one)
        disposable.publish(made, SERIES)
        fresh = clone(made.root, tmp_path / "clone")
        assert fresh.local() == [] and list(fresh.rows(SERIES)) == [one]
        return fresh, one, saved

    yield give
    for name in ("submitted", "clone"):
        shutil.rmtree(tmp_path / name, ignore_errors=True)


def decided(tell, made, one, saved, **facts):
    """What every consumer makes of the run, one after the other, each from the published files alone."""
    seen, fixed = {}, identity(made, SERIES)
    for name, use in CONSUMERS.items():
        seen[name] = use(made, SERIES, DIFFERENCE)
        made.start_over()
    rows = [[r["engine"], r["side"], r["result"], r["output"]["return value"]] for r in saved["replayed on"]]
    tell(
        row="A6",
        fixed=fixed | {"the frozen command of the run": made.read(f"parity/series/{SERIES}.json")["commands"]["verify"]},
        reached={"rows of the witness": rows, "outputs": {side: saved[side]["output"]["return value"] for side in SIDES}},
        evidence={"ledger row": made.rows(SERIES)[one], "packed file": digest(made.root / LEDGERS / f"{one}.tar.xz")},
        selected={name: did.selected for name, did in seen.items() if name != "the audit"},
        launched={name: list(did.launched) for name, did in seen.items() if did.launched},
        **commands(*(did.did for did in seen.values())),
        **facts,
    )
    return seen


def test_a6_the_intact_witness_counts(tell, submitted):
    """The control. Both engines have confirmed the difference on both sides, and the judge finds no fault with that."""
    made, one, saved = submitted()
    seen = decided(
        tell, made, one, saved, changed="nothing", control="itself", expected=f"{one} settles the comparison, nothing runs again, and the audit passes"
    )
    assert [row_of(saved, engine, side)["result"] for engine in INDEPENDENT for side in SIDES] == ["agrees"] * 4
    audit = seen.pop("the audit")
    assert audit.did.status == 0 and f"{one}: finished, DIFFERENT" in audit.did.said, audit.did.said
    assert {name: (did.selected, did.pending, did.launched) for name, did in seen.items()} == dict.fromkeys(seen, (one, False, ()))


@pytest.mark.parametrize("engine", INDEPENDENT)
@SIDE
def test_a6_a_witness_that_contradicts_itself_counts_for_nothing(tell, submitted, side, engine):
    """One bit of what one engine returned for one function. Its row still says that it agrees, and all other rows are as they were."""
    then = now = ""

    def change(saved):
        nonlocal then, now
        output = row_of(saved, engine, side)["output"]
        then = output["return value"]
        now = output["return value"] = hex(int(then, 16) ^ 1)

    made, one, saved = submitted(change)
    changed = f"one bit of what {engine} returned for the {side} function: {then} is now {now}"
    expected = f"{one} settles nothing, a new run starts, and the audit turns the evidence down"
    seen = decided(tell, made, one, saved, changed=changed, control=INTACT, expected=expected)
    audit = seen.pop("the audit")
    assert audit.did.status == 1 and f"{one}: finished" not in audit.did.said, audit.did.said
    assert {name: (did.selected, did.pending) for name, did in seen.items()} == dict.fromkeys(seen, (None, True))
    assert len(seen["the start of the next run"].launched) == 1
    # The ledger still has what the run said about itself. The judge says something else.
    assert made.rows(SERIES)[one]["verdict"] == "DIFFERENT" and seen["the decision that all share"].says[one]["state"] == "invalid_evidence"
    if engine == "native":  # A row of Unicorn was held against a new run already, so the reviewed code turns that one down in other words.
        words = (engine, f"the {side} function", "return value", now, then)
        assert all(word in audit.did.said for word in words), audit.did.said
