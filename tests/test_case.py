"""Case files are read strictly: a misspelt assumption must not vanish."""

import copy
import hashlib
import json

import pytest

from invexalign.case import CaseError, from_mapping, load
from invexalign.isa import AAPCS64, SYSV

GOOD = """
schema = 1
name = "bitflip"

[left]
binary = "left.so"
sha256 = "{digest}"
symbol = "flip_words"
isa = "x86_64"
abi = "sysv"
arguments = {{ B = "rdi", N = "esi" }}

[right]
binary = "left.so"
sha256 = "{digest}"
symbol = "flip_pairs"
isa = "aarch64"
abi = "aapcs64"
arguments = {{ B = "x0", N = "w1" }}

[contract]
inputs = {{ B = 64, N = 32 }}

[contract.buffer]
base = "B"
count = "N"
stride = 4
align = 4
"""


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "left.so").write_bytes(b"code")
    (tmp_path / "case.toml").write_text(GOOD.format(digest=hashlib.sha256(b"code").hexdigest()))
    return tmp_path


def test_a_minimal_case_and_its_defaults(folder):
    case = load(folder / "case.toml")
    assert (case.left.abi, case.right.abi) == (SYSV, AAPCS64)
    assert case.left.binary == folder / "left.so"
    case.left.check_binary()
    assert [(r.name, r.writable, r.observable) for r in case.contract.regions] == [("buffer", True, True)]
    assert case.contract.returns is None
    assert (case.memory.mode, case.memory.max_targets) == ("symbolic", 256)
    assert (case.tests.seed, case.solver.timeout_ms) == (20190622, 60_000)


def test_the_binary_must_be_the_one_the_case_names(folder):
    case = load(folder / "case.toml")
    (folder / "left.so").write_bytes(b"other code")
    with pytest.raises(CaseError, match="SHA-256"):
        case.left.check_binary()
    (folder / "left.so").unlink()
    with pytest.raises(CaseError, match="cannot read"):
        case.left.check_binary()


def put(path, value):
    def change(data):
        *parents, last = path.split(".")
        for key in parents:
            data = data.setdefault(key, {})
        if value is None:
            del data[last]
        else:
            data[last] = value

    return change


BAD = {
    "a newer schema": (put("schema", 3), "schema 3 is not supported"),
    "no schema": (put("schema", None), "schema is missing"),
    "a name with spaces": (put("name", "Bit flip"), "name must be"),
    "an unknown top-level key": (put("contracts", {}), "unknown setting: contracts"),
    "a misspelt assumption": (put("contract.asume", {"x": "true"}), "unknown setting: contract.asume"),
    "a misspelt buffer setting": (put("contract.buffer.alignment", 4), "unknown setting: contract.buffer.alignment"),
    "an unknown ISA": (put("left.isa", "riscv64"), "no support for ABI"),
    "an ABI of another ISA": (put("left.abi", "aapcs64"), "no support for ABI"),
    "a short digest": (put("left.sha256", "abc"), "64 lower-case hex digits"),
    "a missing argument": (put("left.arguments", {"B": "rdi"}), "must name a register for each of B, N"),
    "a register of the other ISA": (put("left.arguments.B", "x0"), "not a register of x86_64"),
    "half a register for a 64-bit input": (put("left.arguments.B", "edi"), "holds 32 bits"),
    "a register that carries no argument": (put("left.arguments.B", "rbx"), "not a free argument register"),
    "one register for two inputs": (put("left.arguments", {"B": "rdi", "N": "edi"}), "not a free argument register"),
    "an odd width": (put("contract.inputs.N", 31), "8, 16, 32 or 64 bits"),
    "an input that shadows a side": (put("contract.inputs", {"L": 64}), "not called L or R"),
    "a lower-case input": (put("contract.inputs", {"b": 64}), "capital letter"),
    "an unaligned test address": (put("tests.residues", [0, 2]), "4-byte alignment"),
    "an unknown pattern": (put("tests.patterns", ["stripes"]), "unknown pattern 'stripes'"),
    "test values for the buffer address": (put("tests.values", {"B": [4096]}), "tests.values.B"),
    "test values that do not fit": (put("tests.values", {"M": [1]}), "tests.values.M"),
    "a condition with a syntax error": (put("contract.assume", {"x": "(bvult N"}), "assume"),
    "a condition on an unknown name": (put("contract.assume", {"x": "(= M N)"}), "assume"),
    "a condition of mixed widths": (put("contract.assume", {"x": "(bvult N B)"}), "assume"),
    "a term that is not a condition": (put("contract.assume", {"x": "(bvadd N N)"}), "not a condition"),
    "no output at all": (put("contract.buffer", None), "no output"),
    "a buffer that the caller does not see": (put("contract.buffer.observable", False), "no output"),
    "a buffer that nobody may write": (put("contract.buffer.access", "read-only"), "no output"),
    "a negative budget": (put("solver.timeout_ms", -1), "at least 1"),
    "a budget of the wrong type": (put("solver.timeout_ms", "1000"), "must be an integer"),
    "true where a number belongs": (put("search.candidates", True), "must be an integer"),
    "an unknown memory mode": (put("memory.mode", "fast"), "symbolic or bounded"),
}


@pytest.mark.parametrize("name", BAD)
def test_a_wrong_case_is_refused_with_a_useful_message(folder, name):
    good = load(folder / "case.toml").source
    data = copy.deepcopy(dict(good))
    change, message = BAD[name]
    change(data)
    with pytest.raises(CaseError, match=message.replace("(", r"\(")):
        from_mapping(data, folder)


def test_an_input_that_no_function_gets(folder):
    """Only the contract speaks about it. Each function takes the others, and no more."""
    good = {**load(folder / "case.toml").source, "schema": 2}
    contract = {**good["contract"], "unseen": ["N"], "assume": {"the last word is zero": "(= (select memory (bvadd B (_ bv8 64))) #x00)"}}
    sides = {side: {**good[side], "arguments": {"B": register}} for side, register in (("left", "rdi"), ("right", "x0"))}
    case = from_mapping({**good, **sides, "contract": {**contract, "must_admit": {"a zero at once": "(= (select memory B) #x00)"}}}, folder)
    assert ([i.name for i in case.contract.inputs], [i.name for i in case.contract.passed]) == (["B", "N"], ["B"])
    with pytest.raises(CaseError, match=r"left.arguments must name a register for each of B$"):
        from_mapping({**good, "contract": contract}, folder)
    with pytest.raises(CaseError, match=r"contract.unseen: there is no input M$"):
        from_mapping({**good, **sides, "contract": {**contract, "unseen": ["N", "M"]}}, folder)
    with pytest.raises(CaseError, match=r"unknown setting: contract.unseen$"):
        from_mapping({**good, "schema": 1, "contract": {**good["contract"], "unseen": []}}, folder)


def test_a_broken_file_names_itself(folder):
    (folder / "case.toml").write_text("schema = ")
    with pytest.raises(CaseError, match=r"case\.toml is not valid TOML"):
        load(folder / "case.toml")
    with pytest.raises(CaseError, match="cannot read"):
        load(folder / "absent.toml")


# ------------------------------------------------------- entry states in a file

STATE = {"name": "one", "inputs": {"B": "0x1000", "N": "0x1"}, "memory": {"0x1000": "01020304"}}


def with_states(folder, digest):
    """The good case, with the file states.json next to it."""
    text = (folder / "case.toml").read_text()
    (folder / "case.toml").write_text(f'{text}\n[tests]\nstates = {{ file = "states.json", sha256 = "{digest}" }}\n')
    return load(folder / "case.toml")


@pytest.mark.parametrize(
    ("states", "words"),
    [
        ([STATE, {**STATE, "name": "two"}], ""),
        ([STATE, STATE], "more than one state called 'one'"),
        ([{**STATE, "inputs": {"B": "0x1000"}}], "one gives no value for N"),
        ([{**STATE, "inputs": {"B": "zero", "N": "0x1"}}], "invalid literal"),
        ([{"name": "one", "inputs": {}}], "memory"),
    ],
    ids=["good", "the same name twice", "an input too few", "no number", "no memory"],
)
def test_entry_states_from_a_file_are_read_strictly(folder, states, words):
    data = json.dumps({"states": states}).encode()
    (folder / "states.json").write_bytes(data)
    case = with_states(folder, hashlib.sha256(data).hexdigest())
    if not words:
        case.check_files()
        assert [state.name for state in case.tests.states.read()] == ["one", "two"]
        return
    with pytest.raises(CaseError, match=rf"^tests\.states: .*{words}"):
        case.check_files()


def test_entry_states_are_those_that_the_case_names(folder):
    case = with_states(folder, "0" * 64)
    with pytest.raises(CaseError, match=r"cannot read .*states\.json"):
        case.check_files()
    (folder / "states.json").write_text('{"states": []}')
    with pytest.raises(CaseError, match=r"but the case asks for 0{64}"):
        case.check_files()
