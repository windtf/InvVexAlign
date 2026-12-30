"""R12 of the second review, for a series whose packed files are on another branch: the 64 runs of ``m4``.

They have 55 MB together, so the branch ``evidence/m4`` holds them, and no checkout of the code does. The pinned
inventory names the commit there and the digest of each file. So a check has to get the files first, and it may take
only those very bytes.

The clones here are thrown away afterwards. An empty repository on this machine is to them what GitHub is to a real
clone. It gets the genuine commit from the history of this checkout, or of the one that INVEXALIGN_HISTORY names.
"""

import json
import os
import pathlib
import subprocess

import disposable
import pytest
from disposable import LEDGERS, ROOT, clone
from records import digest
from test_r12 import commands, record, report, shown

pytest_plugins = ["telling"]
HISTORY = pathlib.Path(os.environ.get("INVEXALIGN_HISTORY", ROOT))
SERIES, BRANCH, COMMIT = "m4", "evidence/m4", "b5679c643c215b586fb3493ca1f65f14b6682d193a12e97f163cc44338c54b04"
#: The two files that the review names for this series, with their digests there.
REVIEWED = {
    "parity/series/m4.json": "1fc795b7074829d793c85ef4d773c9b99dfbcff40aacfb37029fcd0400f56a5e",
    "parity/attempts/candidate/m4.json": "67624afba7a02215a1eff90d69faf0d742793b0a52d82bed22b23f895b264e7c",
}
#: Two short comparisons. The second one is equal, and nobody could prove that its accesses stay in the memory that it may use.
DIFFERENCE, HALF = "vdotr-gcc-wrong-sum", "s122-llvm"
FIXED = "the programs, the case files, the frozen record of the series, the genuine packed files, the solver"


def git(folder, *arguments, **more):
    return subprocess.run(["git", *arguments], cwd=folder, check=True, capture_output=True, **{"text": True, **more}).stdout


@pytest.fixture(scope="module")
def github(tmp_path_factory):
    """A repository with the branch of the packed files. It borrows the objects of this one, so nothing is copied."""
    if subprocess.run(["git", "cat-file", "-e", f"{COMMIT}^{{commit}}"], cwd=HISTORY, capture_output=True, check=False).returncode:
        pytest.skip(f"this clone does not have the packed files. They come with: git fetch origin {BRANCH}")
    made = tmp_path_factory.mktemp("github") / "with"
    git(HISTORY, "clone", "--quiet", "--bare", "--shared", str(HISTORY), str(made))
    git(made, "update-ref", f"refs/heads/{BRANCH}", COMMIT)
    return made


@pytest.fixture(scope="module")
def nowhere(tmp_path_factory):
    """A repository that does not have this branch."""
    made = tmp_path_factory.mktemp("github") / "without"
    git(ROOT, "init", "--quiet", "--bare", "--object-format=sha256", str(made))
    return made


@pytest.fixture(scope="module")
def checkout(tmp_path_factory):
    """This checkout with whatever is not committed yet."""
    return clone(ROOT, tmp_path_factory.mktemp("checkout") / "whole")


@pytest.fixture
def fresh(checkout, tmp_path):
    """A clone with the last commit alone. Neither its files nor its history has a packed file of this series."""
    made = []

    def another(origin):
        made.append(clone(checkout.root.as_uri(), tmp_path / f"clone-{len(made)}", "--depth", "1"))
        made[-1].git("remote", "set-url", "origin", pathlib.Path(origin).as_uri())
        # Every test makes the checks that it needs. With those of this checkout, the report would judge all 64 runs once more.
        for path in (made[-1].root / "parity" / "validated").glob("*.json"):
            path.unlink()
        assert made[-1].local() == [] and not any(name.endswith(f"-{SERIES}.tar.xz") for name in made[-1].packs())
        return made[-1]

    yield another
    for one in made:
        one.gone()


def published():
    """The digest of each packed file, as the ledger has it."""
    return {row["attempt"]: row["pack"]["sha256"] for row in json.loads((ROOT / LEDGERS / f"{SERIES}.json").read_text())["attempts"]}


def run_of(made, comparison):
    [one] = [row["attempt"] for row in made.rows(SERIES).values() if row["comparison"] == comparison]
    return one


def line_of(made, one):
    """What the report says about a run, among those of the present series or of the earlier ones."""
    data = made.read("parity/report.json")
    return next(run for run in [*data["runs"], *(run for old in data.get("archive", []) for run in old["runs"])] if run["attempt"] == one)


def asked(made, comparison, *options):
    """Check one comparison. The reviewed tool can only check all of them."""
    case, _, wrong = comparison.partition("-wrong-")
    names = [case, *(["--variant", f"wrong-{wrong}"] if wrong else [])] if made.understands("--no-fetch") else []
    return made.spied("check", *names, "--series", SERIES, *options)


def test_r12_1_the_published_files_are_the_reviewed_ones(tell, github):
    """The digests of the review, the ledger, and the 64 files on the branch belong together."""
    here = {name: digest(ROOT / name) for name in REVIEWED}
    wanted = {f"{one}.tar.xz": sha256 for one, sha256 in published().items()}
    there = {name: disposable.sha256(disposable.blob(github, COMMIT, name)) for name in git(github, "ls-tree", "--name-only", COMMIT).split() if name in wanted}
    tell(row="R12.1", changed="nothing", fixed=FIXED, expected="the digests in section 5 of the review, and all 64 packed files", evidence={**here, **there})
    assert here == REVIEWED and there == wanted and len(wanted) == 64


def test_r12_1_collecting_in_a_clean_clone_loses_none_of_the_64_runs(tell, fresh, github):
    """The steps of the review. A check of all 64 is part of ``make parity-recheck``, and here it looks at one of them."""
    made = fresh(github)
    before = record(made, SERIES)
    collected = made.candidate("collect", "--series", SERIES)
    after = record(made, SERIES)
    checked = asked(made, DIFFERENCE)
    tell(row="R12.1", changed="nothing. The clone has the published ledger and no run of its own", fixed=FIXED, **commands(collected, checked))
    tell(records=shown(before, after), started=checked.started, expected="the ledger as it was, and a check that starts two processes for this run")
    assert before.ledger == REVIEWED[f"{LEDGERS}/{SERIES}.json"] and len(before.rows) == 64
    assert after == before, f"{len(before.rows)} runs were on record, and now there are {len(after.rows)}"
    assert not made.ledger("trial").exists() and "trial" not in collected.said
    assert checked.status == 0 and len(checked.started) == 2 and run_of(made, DIFFERENCE) in checked.said, checked.said


def test_r12_5_without_the_branch_a_run_gives_no_credit(tell, fresh, nowhere):
    made = fresh(nowhere)
    one = run_of(made, DIFFERENCE)
    offline = asked(made, DIFFERENCE, *(["--no-fetch"] if made.understands("--no-fetch") else []))
    alone = asked(made, DIFFERENCE)
    counted, _, wrote = report(made)
    tell(row="R12.5", changed=f"the branch {BRANCH} is not there, so nobody can get the packed files", fixed=FIXED, **commands(offline, alone, wrote))
    tell(counted=sorted(counted), expected="another exit status than 0 with the reason, and no credit in the report")
    assert offline.status == alone.status == 1 and offline.started == alone.started == [] and BRANCH in alone.said, alone.said
    assert counted.isdisjoint(row["comparison"] for row in made.rows(SERIES).values()), f"the report counts {len(counted)} runs without their evidence"
    assert line_of(made, one)["state"] == "unavailable"


@pytest.mark.parametrize("ahead", [False, True], ids=["the commit is the last one", "the branch went on"])
def test_r12_5_the_branch_brings_the_packed_files(tell, fresh, github, tmp_path, ahead):
    made, origin = fresh(github), github
    one = run_of(made, DIFFERENCE)
    if ahead:
        origin = tmp_path / "later"
        git(github, "clone", "--quiet", "--bare", "--shared", str(github), str(origin))
        later = git(origin, "commit-tree", f"{COMMIT}^{{tree}}", "-p", COMMIT, "-m", "Something else", env={**os.environ, **disposable.AUTHOR}).strip()
        git(origin, "update-ref", f"refs/heads/{BRANCH}", later)
        made.git("remote", "set-url", "origin", origin.as_uri())
    offline, checked = asked(made, DIFFERENCE, "--no-fetch"), asked(made, DIFFERENCE, "--record")
    _, _, wrote = report(made)
    tell(row="R12.5", changed="nothing. The clone gets the packed files from the branch", fixed=FIXED, **commands(offline, checked, wrote))
    tell(
        expected="refused without the network, and then exit status 0 after both checks of this run", started=checked.started, evidence={one: published()[one]}
    )
    assert offline.status == 1 and one in offline.said and checked.status == 0 and len(checked.started) == 2, checked.said
    assert (line_of(made, one)["state"], line_of(made, one)["verdict"]) == ("finished", "DIFFERENT")


@pytest.mark.parametrize("fitting", [False, True], ids=["the branch alone", "the branch and the inventory with its pin"])
def test_r12_5_other_bytes_on_the_branch_are_turned_down(tell, fresh, github, tmp_path, fitting):
    """Somebody replaces a packed file on the branch, and maybe lets the inventory name the new commit. The digest of the file still tells."""
    made, origin = fresh(github), tmp_path / "forged"
    one = run_of(made, DIFFERENCE)
    git(github, "clone", "--quiet", "--bare", "--shared", str(github), str(origin))
    genuine = disposable.blob(github, COMMIT, f"{one}.tar.xz")
    changed = genuine[:1000] + bytes([genuine[1000] ^ 1]) + genuine[1001:]
    around = {**os.environ, "GIT_INDEX_FILE": str(tmp_path / "index"), **disposable.AUTHOR}
    git(origin, "read-tree", COMMIT, env=around)
    blob = git(origin, "hash-object", "-w", "--stdin", input=changed, text=False).decode().strip()
    git(origin, "update-index", "--cacheinfo", f"100644,{blob},{one}.tar.xz", env=around)
    forged = git(origin, "commit-tree", git(origin, "write-tree", env=around).strip(), "-m", "Another file", env=around).strip()
    git(origin, "update-ref", f"refs/heads/{BRANCH}", forged)
    made.git("remote", "set-url", "origin", origin.as_uri())
    if fitting:
        listed, pins = made.read(f"parity/published/{SERIES}.json"), made.read("parity/frozen.json")
        listed["packs"]["commit"] = forged
        made.write(f"parity/published/{SERIES}.json", listed)
        pins["published"][SERIES] = digest(made.root / "parity" / "published" / f"{SERIES}.json")
        made.write("parity/frozen.json", pins)
    checked = asked(made, DIFFERENCE)
    counted, _, wrote = report(made)
    tell(row="R12.5", changed={"on the branch": f"one bit of {one}.tar.xz", "commit": forged, "the inventory names it": fitting}, fixed=FIXED)
    tell(**commands(checked, wrote), started=checked.started, expected="exit status 1 with the name of the run, no check of the changed file, and no credit")
    assert checked.status == 1 and one in checked.said and checked.started == [], checked.said
    assert ("is not the one on record" in checked.said) == fitting and ("cannot be had" in checked.said) != fitting, checked.said
    assert line_of(made, one)["state"] == ("invalid_evidence" if fitting else "unavailable") and DIFFERENCE not in counted


def test_r12_8_an_open_claim_stays_open(tell, fresh, github):
    """The functions are equal, and that every access stays inside the memory of the contract is open. No record can change that."""
    made = fresh(github)
    one = run_of(made, HALF)
    checked = asked(made, HALF, "--record")
    [path] = (made.root / "parity" / "validated").glob(f"{SERIES}-*.json")
    data = json.loads(path.read_text())
    answer = data["attempts"][one]["answer"]
    claims, left = list(answer["claims"]), dict(answer["open"])
    answer["claims"], answer["open"] = [*claims, "safety"], {}
    path.write_text(json.dumps(data, indent=1) + "\n")
    again = asked(made, HALF)
    tell(row="R12.8", changed={"file": path.name, "about": one, "claims": [claims, answer["claims"]], "open": [left, {}]}, fixed=FIXED)
    tell(**commands(checked, again), expected="equivalence holds and the safety of the accesses is open. A record that says more is turned down")
    assert checked.status == 0 and "equivalence" in claims and "safety" not in claims and list(left) == ["safety"], checked.said
    assert again.status == 1 and any(one in line and "claims" in line for line in again.lines), again.said
