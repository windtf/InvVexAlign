from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace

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
    inv.save(tmp_path / "beyond/reference.json", {})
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
    fake = small / "probes.so"
    monkeypatch.setattr(inv, "pinned_checker_sha256", lambda: inv.sha(fake))
    monkeypatch.setattr(inv, "find_bitwuzla", lambda: SimpleNamespace(version=inv.PINNED_BITWUZLA, path=fake))
    with monkeypatch.context() as patch:
        patch.setattr(inv.subprocess, "run", checker)
        inv.probe_reference(fake, small, jobs=2)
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
    inv.freeze(measured, update_frozen_json=True)
    inv.frozen_inputs(measured)
    path = measured / filename
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="changed"):
        inv.score(measured)


def test_checkout_and_query_identity(small, monkeypatch):
    checkout = small.parent / "stoke"
    (checkout / ".git").mkdir()
    revisions = inv.revisions()
    monkeypatch.setattr(inv.subprocess, "check_output", lambda args, **kw: revisions["stoke_revision" if args[2] == str(checkout) else "x64asm_revision"])
    inv.verify_checkout(checkout)
    for name in revisions:
        with monkeypatch.context() as patch, pytest.raises(ValueError, match=name):
            patch.setattr(inv, "revisions", lambda name=name: revisions | {name: "0" * 40})
            inv.verify_checkout(checkout)
    assert inv.read(small / "catalog.json")["inputs"]["supported.tsv"] == inv.sha(small.parent / "supported.tsv")
    for kind in ("MOFFS_64", "MM", "ST"):
        assert inv.unhandled({"operands": [kind]}) == "operand kind not queried"


def test_memory_forms_and_flag_outputs(small):
    catalog = inv.read(small / "catalog.json")
    first = catalog["entries"][0]
    first.update(
        opcode="SHR_M16_ONE",
        operation="shr",
        att="shrw",
        width=16,
        operands=["M_16", "ONE"],
        immediate="const-1",
        addressing="reg-indirect",
        encoding="66d12f",
        asm="shrw $0x1, (%rdi)",
        flags={"reads": [], "writes": ["cf", "of", "sf", "zf", "pf"], "undef": ["pf"]},
        maybe_undef=["sf"],
    )
    catalog["entries"][:1] = inv.forms(first)
    probes = inv.probes_for(catalog)
    for mode in inv.MEMORY_MODES:
        row = probes["x86_64:SHR_M16_ONE:" + mode]
        assert row["after"] == ["sete 0x13(%rdi)"]
        assert ("movl $0x10, %esi" in row["before"]) == (mode == "sib")
    catalog["entries"].pop(1)
    with pytest.raises(ValueError, match="addressing"):
        inv.validate_catalog(catalog)


@pytest.mark.parametrize(
    "opcode,asm,encoding,setup",
    [
        ("bsr", "bsrq (%rdi), %rdx", "480fbd17", "orb $0x1, (%rdi)"),
        ("bsf", "bsfq %rcx, %rdx", "480fbcd1", "orq $0x1, %rcx"),
        ("shld", "shldq %cl, %rsi, %rdx", "480fa5f2", "andl $0x7, %ecx"),
        ("shrd", "shrdq %cl, %rsi, %rdx", "480fadf2", "andl $0x7, %ecx"),
    ],
)
def test_bit_scans_and_double_shifts_observe_destination(small, opcode, asm, encoding, setup):
    entry = inv.read(small / "catalog.json")["entries"][1]
    operands = ["R_64", "R_64", "CL"] if opcode in ("shld", "shrd") else entry["operands"]
    entry.update(operation=opcode, att=opcode + "q", asm=asm, encoding=encoding, operands=operands)
    probe = inv.probe(entry, inv.decoder())
    assert setup in probe["before"]
    assert ", %rdx # OPC=" in probe["stoke_target"]
    assert "movq %rdx, %rax" in probe["after"]
    (target,) = inv.decoder().disasm(bytes.fromhex(probe["target"]), 0)
    assert target.op_str.startswith("rdx, ")
    inv.validate_answer(dict(status="undef_refused", exit_code=1, diagnostic=f"FATAL ERROR: (f) {inv.UNDEF_REFUSAL}."), target_att=opcode + "q")
    with pytest.raises(ValueError, match="unexpected undef refusal"):
        inv.validate_answer(dict(status="undef_refused", exit_code=1, diagnostic=f"FATAL ERROR: (f) {inv.UNDEF_REFUSAL}."), target_att="addl")


def test_reference_needs_pinned_checker(measured):
    assert inv.pinned_checker_sha256() != inv.sha(measured / "probes.s")
    with pytest.raises(ValueError, match="checker digest"):
        inv.probe_reference(measured / "probes.s", measured)
    path = measured / "reference.json"
    inv.verified_inputs(measured)
    inv.save(path, inv.read(path) | {"stoke_bin_sha256": "0" * 64})
    with pytest.raises(ValueError, match="checker digest"):
        inv.freeze(measured)


TIMEOUT = dict(status="timeout", exit_code=None, diagnostic="", timeout_seconds=10)
REFUSED = dict(status="unsupported", exit_code=1, diagnostic="Instruction addl %ecx, %edx is unsupported.")


@pytest.mark.parametrize(
    "bad",
    [
        dict(status="error", exit_code=0, diagnostic="Equivalent: no"),
        dict(status="error", exit_code=1, diagnostic="FATAL ERROR: Reads from an undefined location"),
        REFUSED | {"diagnostic": "Instruction movdqu (%rdi), %xmm0 is unsupported."},
        {k: v for k, v in TIMEOUT.items() if k != "timeout_seconds"},
        TIMEOUT | {"timeout_seconds": 0},
    ],
)
def test_reference_must_measure_the_target(measured, bad):
    path = measured / "reference.json"
    inv.verified_inputs(measured)
    data = inv.read(path)
    data["results"]["x86_64:ADD_R32_R32"] = bad
    inv.save(path, data)
    with pytest.raises(ValueError, match=r"reference error|addl|timeout budget"):
        inv.freeze(measured)


def test_inventory_pin_is_mandatory(measured):
    inv.freeze(measured)
    for action in (inv.score, inv.check):
        with pytest.raises(ValueError, match="inventory pin"):
            action(measured)
    inv.freeze(measured, update_frozen_json=True)
    inv.frozen_inputs(measured)
    path = measured / "reference.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="replace frozen"):
        inv.freeze(measured)


@pytest.fixture
def ready(measured, monkeypatch):
    answer = dict(verdict="EQUIVALENT", obligations=2, rechecked=True, wrong_verdict="DIFFERENT", replay_confirmed=True, replayed_on=["unicorn"])
    monkeypatch.setattr(inv, "batch", lambda out, digest, rows: {k: answer for k, _ in rows})
    inv.freeze(measured, update_frozen_json=True)
    return measured


@pytest.fixture
def scored(ready):
    inv.score(ready)
    return ready


@pytest.mark.parametrize("name", inv.SCORES)
def test_no_freeze_after_scoring(scored, name):
    (scored / name).unlink()
    with pytest.raises(ValueError, match="after scoring"):
        inv.freeze(scored)


def test_review_pins_cover_both_gates(scored, monkeypatch):
    with pytest.raises(ValueError, match="score pin"):
        inv.check(scored)
    inv.pin_scores(scored)
    inv.check(scored)
    monkeypatch.setattr(frozen, "HERE", scored.parent)
    monkeypatch.setattr(frozen, "PINS", inv.read(inv.PINS))
    assert frozen.inventories() == []
    for name in frozen.PINS["inventory"]:
        path = scored.parent / name
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        assert frozen.inventories() == [f"{name} is not the pinned file"]
        with pytest.raises(ValueError, match="pin"):
            inv.check(scored)
        path.write_bytes(original)


@pytest.mark.parametrize(
    "damage", ["wrong_verdict", "replay_confirmed", "rechecked", "obligations", "column", "solver_sha256", "solver_version", "source_digest"]
)
def test_separate_proof_and_replay_results(scored, damage):
    scores = inv.read(scored / "invexalign.json")
    results = scores.pop("results")
    row = results["x86_64:ADD_R32_R32"]
    if damage == "wrong_verdict":
        row.pop(damage)
    elif damage == "replay_confirmed":
        row.update(replay_confirmed=False, replayed_on=[])
    elif damage in scores:
        scores[damage] = "0" * 64
    elif damage != "column":
        row[damage] = 0
    inv.save(scored / "invexalign.json", dict(**scores, results=results))
    report = inv.report(inv.read(scored / "reference.json")["results"], results, scores)
    if damage == "column":
        report["forms"]["x86_64:ADD_R32_R32"].pop("authors_checker")
    inv.save(scored / "report.json", report)
    with pytest.raises(ValueError, match=r"parity gaps|separate results|missing proof or replay|solver|verifier"):
        inv.pin_scores(scored)


@pytest.mark.parametrize("reference", [TIMEOUT, REFUSED])
def test_every_form_needs_proof_even_without_reference_support(measured, monkeypatch, reference):
    path = measured / "reference.json"
    data = inv.read(path)
    data["results"]["x86_64:ADD_R32_R32"] = reference
    inv.save(path, data)
    inv.freeze(measured, update_frozen_json=True)
    answer = dict(verdict="EQUIVALENT", obligations=2, rechecked=True, wrong_verdict="DIFFERENT", replay_confirmed=True, replayed_on=["unicorn"])
    monkeypatch.setattr(inv, "batch", lambda out, digest, rows: {k: answer | {"verdict": "UNKNOWN"} if "R32" in k else answer for k, _ in rows})
    inv.score(measured)
    with pytest.raises(ValueError, match="parity gaps"):
        inv.pin_scores(measured)


def test_partial_score_is_not_a_complete_inventory(ready):
    inv.score(ready, limit=1)
    with pytest.raises(ValueError, match="missing score"):
        inv.pin_scores(ready)


def test_frozen_inventory():
    assert "inventory" in frozen.PINS and not frozen.inventories()
    inv.check()
    entries = inv.read(inv.OUT / "catalog.json")["entries"]
    included = [e for e in entries if e["status"] == "included"]
    assert len({e["opcode"] for e in entries}) == 3873 and len(included) > 1500
    for op in ("add", "mov", "shl", "cmp", "paddd", "vaddpd", "cmove", "setne"):
        assert len({tuple(e["operands"]) for e in included if e["operation"] == op}) >= 2
    assert {e["width"] for e in included if e["operation"] == "add"} == {8, 16, 32, 64}
    probes = inv.read(inv.OUT / "probes.json")["probes"]
    memory = {}
    for entry in included:
        if any(kind.startswith("M_") for kind in entry["operands"]):
            memory.setdefault(entry["opcode"], set()).add(entry["addressing"])
        if entry["addressing"] == "sib":
            before = probes[entry["id"]]["before"]
            assert "movl $0x10, %esi" in before and "xorl %esi, %esi" not in before
    assert memory and all(modes == {"reg-indirect", "disp", "sib"} for modes in memory.values())


def live(bitwuzla, names):
    probes = inv.read(inv.OUT / "probes.json")["probes"]
    digest = inv.sha(inv.OUT / "probes.so")
    with inv.cached_binaries():
        for name in names:
            probe = probes["x86_64:" + name]
            measured = inv.measure(inv.OUT, digest, probe["symbol"], bitwuzla, probe["engines"], jobs=4)
            assert inv.passed(measured), (name, measured)


def test_live_inventory_sample(bitwuzla):
    live(bitwuzla, ("SETNE_R8", "SHL_R16_CL", "ADD_M32_IMM8:sib", "CMOVE_R64_M64:disp", "PADDD_XMM_XMM"))


@pytest.mark.slow
def test_live_inventory_across_modes_and_extensions(bitwuzla):
    live(
        bitwuzla,
        (
            "SHR_M16_ONE:reg-indirect",
            "SAR_RH_ONE",
            "BSR_R64_M64:sib",
            "RCL_RH_ONE",
            "XADD_M32_R32:disp",
            "PSLLD_XMM_M128:sib",
            "PUNPCKLWD_XMM_M128:reg-indirect",
            "VADDPD_YMM_YMM_M256:disp",
            "VPADDD_YMM_YMM_YMM",
            "BEXTR_R32_M32_R32:sib",
            "SHLX_R64_R64_R64",
        ),
    )
