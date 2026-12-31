import beyond
import inventory
import pytest

from invexalign import bundle, image, instructions
from invexalign.case import load
from invexalign.confirm import doubt
from invexalign.lift import IMAGE_BASES, lift_again
from invexalign.recheck import recheck
from invexalign.run import run


def test_beyond_machine_code_and_reference():
    binary = image.load(beyond.BINARY.read_bytes())
    insn, ret = inventory.decoder().disasm(binary.code(binary.symbol("clz64_lzcnt")), 0)
    assert ret.mnemonic == "ret" and insn.mnemonic == "lzcnt"
    assert instructions.form("x86_64", insn) == "r64, r64 [f3 0fbd]"
    assert instructions.refusal("x86_64", insn) is None
    beyond.check()


def test_refusal_requires_the_instruction_and_a_control(tmp_path, monkeypatch):
    monkeypatch.setattr(beyond, "CASES", tmp_path)
    monkeypatch.setattr(beyond, "BINARY", tmp_path / "beyond.so")
    monkeypatch.setattr(inventory, "PINS", tmp_path / "pins.json")
    inventory.save(inventory.PINS, {})
    beyond.BINARY.write_bytes(b"test")
    probes = {name: inventory.comparison(name, [line]) for name, line in ((beyond.TARGET, "lzcntq %rdi, %rax"), (beyond.SCALAR, "movq %rdi, %rax"))}
    monkeypatch.setattr(beyond, "programs", lambda: probes)
    success = dict(status="supported", exit_code=0, diagnostic="Equivalent: yes")
    refusal = dict(status="unsupported", exit_code=1, diagnostic="Instruction lzcntq %rdi, %rax is unsupported.")
    monkeypatch.setattr(inventory, "reference_run", lambda binary, probe: refusal if probe == probes[beyond.TARGET] else success)
    beyond.cases(write=True)
    with pytest.raises(ValueError, match="checker digest"):
        beyond.probe_reference(beyond.BINARY)
    monkeypatch.setattr(inventory, "pinned_checker_sha256", lambda: inventory.sha(beyond.BINARY))
    beyond.probe_reference(beyond.BINARY)
    beyond.check()
    path = tmp_path / "reference.json"
    reference = inventory.read(path)
    inventory.save(path, reference | {"stoke_bin_sha256": "0" * 64})
    with pytest.raises(ValueError, match="checker digest"):
        beyond.check()
    reference["results"][beyond.TARGET]["diagnostic"] = "Instruction popcntq %rdi, %rax is unsupported."
    inventory.save(path, reference)
    with pytest.raises(ValueError, match="lzcntq"):
        beyond.check()
    reference["results"].pop(beyond.SCALAR)
    inventory.save(path, reference)
    with pytest.raises(ValueError, match="control"):
        beyond.check()


def test_live_beyond_proof_and_regeneration(bitwuzla, tmp_path):
    def regenerate(saved, side):
        entry = getattr(saved.case, side)
        right = side == "right"
        return lift_again(
            saved.folder / "functions" / f"{side}.bin", entry.symbol, entry.abi, IMAGE_BASES[right], saved.case.contract, saved.problem.parties[right].function
        )

    case = load(beyond.CASES / "beyond-lzcnt.toml")
    proof = run(case, bitwuzla)
    assert proof.verdict == "EQUIVALENT", proof.reason
    bundle.write(proof, case, tmp_path)
    for lifter in (None, regenerate):
        result = recheck(tmp_path, bitwuzla, case=case, lifter=lifter)
        assert result.accepted, result.problems


def test_live_beyond_wrong_at_zero(bitwuzla):
    case = load(beyond.CASES / "beyond-lzcnt-wrong.toml")
    result = run(case, bitwuzla, engines=("unicorn", "native"))
    assert result.verdict == "DIFFERENT", result.reason
    example = result.counterexample
    assert example.pair.sample.inputs == {"X": 0}
    assert not doubt(result.problem, example.pair.sample, example.mismatch, example.replays)
    assert {(r.engine, r.side) for r in example.replays if r.result == "agrees"} == {
        (engine, side) for engine in ("unicorn", "native") for side in ("left", "right")
    }
