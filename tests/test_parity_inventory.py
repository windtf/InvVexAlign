from pathlib import Path
from subprocess import CompletedProcess

import frozen
import inventory as inv
import pytest


@pytest.fixture
def small(tmp_path, monkeypatch):
    root = tmp_path / "stoke/src/ext/x64asm/src"
    root.mkdir(parents=True)
    (root / "x86.csv").write_text("ADD")
    rows = {
        "opcode.enum": ["ADD_R32_R32", "ADD_R64_R64", "HLT"],
        "opcode.att": ['"addl"', '"addq"', '"hlt"'],
        "opcode.intel": ['"add"', '"add"', '"hlt"'],
        "type": ["Type::R_32,Type::R_32", "Type::R_64,Type::R_64", "{}"],
        "arity": ["2", "2", "0"],
        "properties": ["read,write", "read,write", "none"],
        "must_write": ["Constants::eflags_cf()", "Constants::eflags_cf()", "none"],
    }
    for key in inv.TABLES:
        path = root / (key if "." in key else key + ".table")
        path.write_text("\n".join(", " + v for v in rows.get(key, ["0"] * 3)))
    support = tmp_path / "supported.tsv"
    support.write_text("1\taddl\taddl %ecx, %edx\tbase\n2\taddq\taddq %rcx, %rdx\tbase")
    (tmp_path / "encoded.tsv").write_text("1\taddl %ecx, %edx\t01ca\n2\taddq %rcx, %rdx\t4801ca")
    monkeypatch.setattr(inv, "ENUM_SHA256", inv.sha(root / "opcode.enum"))
    monkeypatch.setattr(inv, "OPCODES", 3)
    monkeypatch.setattr(inv, "HANDLED", 2)
    monkeypatch.setattr(inv, "PINS", tmp_path / "frozen.json")
    inv.save(inv.PINS, {})
    out = tmp_path / "inventory"
    inv.extract(tmp_path / "stoke", support, out)
    return out


def test_every_opcode_has_an_id_or_a_reason(small):
    catalog = inv.read(small / "catalog.json")
    assert len(inv.validate_catalog(catalog)) == 2
    excluded = catalog["entries"].pop()
    with pytest.raises(ValueError, match="missing or duplicate"):
        inv.validate_catalog(catalog)
    catalog["entries"].append(excluded | {"excluded_reason": " "})
    with pytest.raises(ValueError, match="reason"):
        inv.validate_catalog(catalog)


def test_forms_cannot_collapse_to_a_mnemonic(small):
    catalog = inv.read(small / "catalog.json")
    left, right = inv.validate_catalog(catalog).values()
    assert left["operation"] == right["operation"] == "add"
    assert (left["width"], right["width"]) == (32, 64)
    assert left["flags"]["writes"] == ["cf"]
    right["id"] = left["id"]
    with pytest.raises(ValueError, match="form ID"):
        inv.validate_catalog(catalog)


@pytest.fixture
def measured(small, monkeypatch):
    def checker(command, **options):
        def source(role):
            return Path(command[command.index("--" + role) + 1]).read_text()

        assert command[1:5] == ["--strategy", "bounded", "--bound", "2"]
        if "lzcntq" in source("target"):
            return CompletedProcess(command, 1, b"Instruction lzcntq %rsi, %rax is unsupported.")
        answer = b"yes" if source("target") == source("rewrite") else b"no"
        return CompletedProcess(command, 0, b"Equivalent: " + answer)

    inv.build_probes(small, only_gen=True)
    assert (small / "probes.s").read_text().count(inv.FLIP) == 5
    (small / "probes.so").write_bytes(b"test")
    monkeypatch.setattr(inv, "validate_library", lambda path, probes: None)
    monkeypatch.setattr(inv.subprocess, "run", checker)
    inv.probe_reference(small / "probes.so", small, jobs=2)
    return small


def test_reference_needs_working_controls(measured):
    path = measured / "reference.json"
    inv.freeze(measured)
    data = inv.read(path)
    data["controls"]["ctrl_equal"] = data["controls"]["ctrl_different"]
    inv.save(path, data)
    with pytest.raises(ValueError, match="control"):
        inv.freeze(measured)


@pytest.mark.parametrize("filename", inv.FILES)
def test_score_requires_frozen_inputs(measured, filename):
    with pytest.raises(ValueError, match="not frozen"):
        inv.score(measured)
    inv.freeze(measured)
    inv.frozen_inputs(measured)
    path = measured / filename
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="changed"):
        inv.score(measured)


@pytest.mark.parametrize("damage", ["wrong_verdict", "replay_confirmed", "rechecked", "obligations", "column"])
def test_separate_proof_and_replay_results(measured, monkeypatch, damage):
    answer = dict(verdict="EQUIVALENT", obligations=2, rechecked=True, wrong_verdict="DIFFERENT", replay_confirmed=True, replayed_on=["unicorn"])
    monkeypatch.setattr(inv, "batch", lambda out, digest, rows: {k: answer for k, _ in rows})
    inv.freeze(measured)
    inv.score(measured)
    inv.check(measured)
    scores = inv.read(measured / "invexalign.json")
    results = scores["results"]
    if damage != "column":
        row = results["x86_64:ADD_R32_R32"]
        if damage == "wrong_verdict":
            row.pop(damage)
        elif damage == "replay_confirmed":
            row.update(replay_confirmed=False, replayed_on=[])
        else:
            row[damage] = 0
        inv.save(measured / "invexalign.json", scores)
    report = inv.report(inv.read(measured / "reference.json")["results"], results)
    if damage == "column":
        report["forms"]["x86_64:ADD_R32_R32"].pop("authors_checker")
    inv.save(measured / "report.json", report)
    with pytest.raises(ValueError, match=r"parity gaps|separate results|missing proof or replay"):
        inv.check(measured)


def test_frozen_inventory():
    assert "inventory" in frozen.PINS and not frozen.inventories()
    inv.check()
    entries = inv.read(inv.OUT / "catalog.json")["entries"]
    included = [e for e in entries if e["status"] == "included"]
    assert len(entries) == 3873 and len(included) > 1500
    for op in ("add", "mov", "shl", "cmp", "paddd", "vaddpd", "cmove", "setne"):
        assert len({tuple(e["operands"]) for e in included if e["operation"] == op}) >= 2
    assert {e["width"] for e in included if e["operation"] == "add"} == {8, 16, 32, 64}
    assert {"reg-indirect", "disp", "sib"} <= {e["addressing"] for e in included}


def test_live_inventory_sample(bitwuzla):
    probes = inv.read(inv.OUT / "probes.json")["probes"]
    digest = inv.sha(inv.OUT / "probes.so")
    with inv.cached_binaries():
        for name in ("SETNE_R8", "SHL_R16_CL", "ADD_M32_IMM8", "CMOVE_R64_M64", "PADDD_XMM_XMM"):
            probe = probes["x86_64:" + name]
            measured = inv.measure(inv.OUT, digest, probe["symbol"], bitwuzla)
            assert inv.passed(measured), (name, measured)


def test_review_pins_cover_both_gates(measured, monkeypatch):
    top = measured.parent
    monkeypatch.setattr(inv, "HERE", top)
    beyond = top / "beyond/reference.json"
    inv.save(beyond, {"example": True})
    inv.freeze(measured, update_frozen_json=True)
    monkeypatch.setattr(frozen, "HERE", top)
    monkeypatch.setattr(frozen, "PINS", inv.read(inv.PINS))
    assert frozen.inventories() == []
    for path in (beyond, measured / "frozen.json"):
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        assert frozen.inventories() == [f"{path.relative_to(top)} is not the pinned file"]
        with pytest.raises(ValueError, match="pin"):
            inv.score(measured)
        path.write_bytes(original)


def test_partial_score_is_not_a_complete_inventory(measured, monkeypatch):
    monkeypatch.setattr(inv, "batch", lambda out, digest, rows: {k: {} for k, _ in rows})
    inv.freeze(measured)
    inv.score(measured, limit=1)
    with pytest.raises(ValueError, match="missing score"):
        inv.check(measured)
