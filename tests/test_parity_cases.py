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


def only(text, formula):
    """A change that adds one assumption about the inputs."""

    def change(case):
        case["contract"].setdefault("assume", {})[text] = formula

    return change


def stricter(case):
    case["contract"]["profile"] = "strict"


def without_a_result(case):
    del case["contract"]["returns"]


def without_memory(case):
    case["contract"]["memory"] = "ignored"


def with_a_register_in_place_of_memory(case):
    case["contract"] |= {"memory": "ignored", "returns": 32}


def with_registers_swapped(case):
    case["right"]["arguments"] |= {"Rdi": "rsi", "Rsi": "rdi"}


#: Claims that say less than the authors' one: the comparison, what is changed, the questions that notice, and what the reasons say is lost (N15).
WEAKER = {
    "fewer counts": (
        "s000-gcc",
        only("count is at most 14", "(bvule Rdi #x000000000000000e)"),
        {"domain", "admits-1"},
        [
            "ours asks for this: contract: count is at most 14. Theirs is also about other inputs, as with rdi = 0xf",
            "this is not so: their claim and ours both allow a count of 15",
        ],
    ),
    "no empty arrays": (
        "s000-gcc",
        only("count is not zero", "(not (= Rdi #x0000000000000000))"),
        {"domain", "admits-0"},
        [
            "ours asks for this: contract: count is not zero. Theirs is also about other inputs, as with rdi = 0",
            "this is not so: their claim and ours both allow a count of zero",
        ],
    ),
    "one test input for all inputs": (
        "s000-gcc",
        only("the count of a test", "(= Rdi #x0000000000000007)"),
        {"domain", "admits-0", "admits-1"},
        ["this is not so: their claim and ours both allow a count of zero", "this is not so: their claim and ours both allow a count of 15"],
    ),
    "an aligned pointer": (
        "paper_example",
        only("array is aligned", "(= ((_ extract 1 0) Rdi) #b00)"),
        {"domain"},
        ["ours asks for this: contract: array is aligned. Theirs is also about other inputs, as with rdi = 1"],
    ),
    "a buffer that never meets the image": (
        "paper_example",
        only("array is not in the image", "(or (bvult Rdi #x0000000000400000) (bvuge Rdi #x0000000000601000))"),
        {"domain"},
        ["ours asks for this: contract: array is not in the image. Theirs is also about other inputs, as with rdi = 0x"],
    ),
    "a strict profile": ("s000-gcc", stricter, {"domain"}, ["ours asks for this: L: private stack is disjoint from the code image. Theirs is also about"]),
    "no result": ("sum1d-gcc", without_a_result, {"outputs"}, ["they compare rax, and it can still differ"]),
    "another output": ("s000-gcc", with_a_register_in_place_of_memory, {"outputs"}, ["they compare all of memory, and a byte can still differ"]),
    "other argument registers": ("s000-gcc", with_registers_swapped, {"domain"}, ["ours asks for this: R.rsi = Rdi. Theirs is also about other inputs"]),
}


@pytest.mark.parametrize("name", WEAKER)
def test_a_weaker_claim_does_not_carry_over_and_the_reason_names_what_is_lost(bitwuzla, tmp_path, name):
    comparison, change, questions, words = WEAKER[name]
    case = written(comparison)
    change(case)
    path = tmp_path / f"{comparison}.toml"
    path.write_text(toml(case))
    found = transfer.examine(comparison, bitwuzla, path=path)
    assert not found["holds"]
    assert {key for key, asked in found["questions"].items() if asked["answer"] != asked["expected"]} == questions
    for text in words:
        assert any(line.startswith(text) for line in found["lost"]), found["lost"]


def test_a_contract_may_leave_out_what_cannot_differ(bitwuzla, tmp_path):
    """Neither function of sum1d writes to memory, so nothing is lost here. The solver decides, and not how a contract looks."""
    case = written("sum1d-gcc")
    without_memory(case)
    path = tmp_path / "sum1d-gcc.toml"
    path.write_text(toml(case))
    found = transfer.examine("sum1d-gcc", bitwuzla, path=path)
    assert found["holds"] and "lost" not in found


def test_a_contract_that_compares_nothing_is_not_even_read(tmp_path):
    """The proof would be about nothing at all, so there is no need to ask the solver what is lost."""
    case = written("s000-gcc")
    without_memory(case)
    (tmp_path / "s000-gcc.toml").write_text(toml(case))
    with pytest.raises(CaseError, match="the contract has no output: give it a return value, or memory that the functions may write and the caller sees"):
        load(tmp_path / "s000-gcc.toml")
    assert load(cases.CASES / "s000-gcc.toml").contract.compares_memory


def test_the_claims_keep_their_empty_inputs(record):
    """An empty array and an empty string are inputs like any other, and each has a question that needs an answer with such an input."""
    empty = {"a count of zero", "a length of zero"}
    for name, found in record.items():
        admitted = {asked["says"].removeprefix("their claim and ours both allow ") for asked in found["questions"].values() if asked["expected"] == "sat"}
        # The strings of strlen have no length in their contract. Its tests have an empty one at every alignment.
        assert admitted & empty or name == "strlen", name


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
    for region in case["contract"].get("regions", ()):
        lines += ["[[contract.regions]]", *(f"{key} = {json.dumps(value)}" for key, value in region.items())]
    return "\n".join(lines) + "\n"


def test_the_same_claim_in_another_file_does(bitwuzla, tmp_path):
    """So the ones above fail because of what they change."""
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
