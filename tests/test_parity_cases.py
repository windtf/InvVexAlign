"""The case files for the paper's comparisons, and why a proof of one is a proof of the authors' claim (4.1, 4.2)."""

import json
import pathlib
import re
import tomllib

import contracts
import pytest
import states
import transfer

import cases
from invexalign.case import CaseError, from_mapping, load

NAMES = [*contracts.names(), *contracts.variants()]


def written(name):
    return tomllib.loads((cases.CASES / f"{name}.toml").read_text())


# --------------------------------------------------------------- the files


def test_the_files_are_what_the_records_say(capsys):
    assert {path.stem for path in cases.CASES.glob("*.toml")} == set(NAMES) and len(contracts.names()) == 59
    for name in NAMES:
        assert (cases.CASES / f"{name}.toml").read_text() == cases.case(name), name


@pytest.mark.parametrize("name", NAMES)
def test_a_case_says_what_is_compared_and_nothing_about_how(name):
    """No answer, alignment, ratio, invariant or budget. The claim has a profile that somebody chose."""
    case = written(name)
    assert case.keys() <= {"schema", "name", "title", "left", "right", "contract", "tests"}
    assert case["contract"]["profile"] == contracts.contract(name).profile == "historical"
    assert case["contract"].keys() <= {"profile", "inputs", "returns", "assume", "must_admit", "regions"}
    assert case.get("tests", {}).keys() <= {"states", "samples", "values"}
    assert not re.search(r"EQUIVALENT|DIFFERENT|align(ment)?\s*=\s*\"|invariant|ratio", (cases.CASES / f"{name}.toml").read_text())


@pytest.mark.parametrize("hint", ["expected", "verdict", "alignment", "invariants", "assisted"])
def test_a_hint_in_a_case_is_an_error(hint):
    case = {**written("s000-gcc"), hint: "EQUIVALENT"}
    with pytest.raises(CaseError, match=hint):
        from_mapping(case, cases.CASES)


def test_a_case_that_does_not_choose_a_profile_gets_the_strict_one():
    case = written("s000-gcc")
    del case["contract"]["profile"]
    assert from_mapping(case, cases.CASES).contract.profile == "strict"
    case["contract"]["profile"] = "relaxed"
    with pytest.raises(CaseError, match="profile"):
        from_mapping(case, cases.CASES)


def test_the_entry_states_are_a_fixed_choice_from_those_of_the_authors():
    """The ones that are in this repository are taken again from the authors' file, and all have a digest in the case."""
    kept = states.selection("tsvc", None)
    assert kept == (states.STATES / "tsvc.json").read_text()
    for family in states.FILES:
        data = json.loads((states.STATES / f"{family}.json").read_text())
        path, wanted = states.FILES[family]
        assert data["from"]["file"] == path and len(data["states"]) == min(wanted, data["from"]["tests"])
        names = [state["name"] for state in data["states"]]
        assert len(set(names)) == len(names)
    for name in NAMES:
        if chosen := written(name).get("tests", {}).get("states"):
            assert cases.sha256(cases.CASES / chosen["file"]) == chosen["sha256"]


# ------------------------------------------------------ from our claim to theirs


@pytest.fixture(scope="module")
def record():
    return json.loads(transfer.RECORD.read_text())["comparisons"]


def test_every_claim_carries_over(capsys):
    """All questions once more, and the record says the same."""
    assert transfer.main(["--check", "--jobs", "3"]) == 0
    assert "59 of 59 claims carry over" in capsys.readouterr().out


def test_the_record_shows_what_was_asked(record):
    for name, found in record.items():
        contract = contracts.contract(name)
        assert (found["contract"], found["case"]) == (contract.digest, cases.sha256(cases.CASES / f"{name}.toml"))
        assert found["questions"].keys() == {"domain", "outputs", *(f"admits-{n}" for n in range(len(contract.must_admit)))}
        # Every class of inputs that must be there has a satisfiable question of its own.
        assert {q["expected"] for key, q in found["questions"].items() if key.startswith("admits-")} <= {"sat"} and contract.must_admit
        assert found["code"].keys() == {"stack", "constants", "direction"}


def smaller(case):
    case["contract"]["assume"] = {"count is at most 14": "(bvule Rdi #x000000000000000e)"}


def stricter(case):
    case["contract"]["profile"] = "strict"


def without_a_result(case):
    del case["contract"]["returns"]


def with_registers_swapped(case):
    case["right"]["arguments"] |= {"Rdi": "rsi", "Rsi": "rdi"}


#: Claims that say less than the authors' one: the comparison, what is changed, and the question that notices.
WEAKER = {
    "fewer counts": ("s000-gcc", smaller, "domain"),
    "a strict profile": ("s000-gcc", stricter, "domain"),
    "no result": ("sum1d-gcc", without_a_result, "outputs"),
    "other argument registers": ("s000-gcc", with_registers_swapped, "domain"),
}


@pytest.mark.parametrize("name", WEAKER)
def test_a_weaker_claim_does_not_carry_over(bitwuzla, tmp_path, name):
    comparison, change, question = WEAKER[name]
    case = written(comparison)
    change(case)
    path = tmp_path / f"{comparison}.toml"
    path.write_text(toml(case))
    found = transfer.examine(comparison, bitwuzla, path=path)
    assert not found["holds"]
    assert {key for key, asked in found["questions"].items() if asked["answer"] != asked["expected"]} >= {question}


def toml(case):
    """A case file with the same content, from another folder."""
    for side in ("left", "right"):
        case[side]["binary"] = str((cases.CASES / case[side]["binary"]).resolve())
    case.pop("tests", None)
    lines = [f"{key} = {json.dumps(value)}" for key, value in case.items() if not isinstance(value, dict)]
    for table in ("left", "right", "contract"):
        lines.append(f"[{table}]")
        for key, value in case[table].items():
            if key != "regions":
                inner = ", ".join(f"{json.dumps(k)} = {json.dumps(v)}" for k, v in value.items()) if isinstance(value, dict) else ""
                lines.append(f"{key} = {{ {inner} }}" if inner else f"{key} = {json.dumps(value)}")
    for region in case["contract"]["regions"]:
        lines += ["[[contract.regions]]", *(f"{key} = {json.dumps(value)}" for key, value in region.items())]
    return "\n".join(lines) + "\n"


def test_the_same_claim_in_another_file_does(bitwuzla, tmp_path):
    """So the four above fail because of what they change."""
    path = tmp_path / "s000-gcc.toml"
    path.write_text(toml(written("s000-gcc")))
    assert load(path).contract == load(cases.CASES / "s000-gcc.toml").contract
    assert transfer.examine("s000-gcc", bitwuzla, path=path)["holds"]


def test_questions_can_be_kept_and_asked_by_hand(bitwuzla, tmp_path):
    transfer.examine("paper_example", bitwuzla, files=tmp_path)
    kept = sorted(pathlib.Path(tmp_path / "paper_example").glob("*.smt2"))
    assert {"domain.smt2", "outputs.smt2"} < {path.name for path in kept}
    for path in kept:
        expected = re.search(r"^; expected: (\w+)$", path.read_text(), re.M)[1]
        assert bitwuzla.run_file(path, transfer.BUDGET).status == expected
