import hashlib
import os
import pathlib
import shutil
import subprocess
import sys
import tomllib

import pytest
from blind import blind_copy, verify_blind
from elftools.elf.elffile import ELFFile
from elftools.elf.sections import SymbolTableSection

from invexalign.case import load
from invexalign.outcome import DIFFERENT, EQUIVALENT

ROOT = pathlib.Path(__file__).resolve().parents[1]
PARITY_CASE = "parity/cases/s000-gcc.toml"
STEP_CASE = "cases/step-x86.toml"
WRONG_MASK_CASE = "cases/wrong-mask.toml"


def local_names(binary):
    with binary.open("rb") as program:
        return {
            symbol.name
            for table in ELFFile(program).iter_sections()
            if isinstance(table, SymbolTableSection)
            for symbol in table.iter_symbols()
            if symbol.name and symbol["st_info"]["type"] in {"STT_FILE", "STT_FUNC", "STT_OBJECT"} and symbol["st_shndx"] != "SHN_UNDEF"
        }


def renamed_case(original, directory, symbols):
    renamed = blind_copy(original, directory, new_case_name="orchard", new_left_symbol=symbols[0], new_right_symbol=symbols[1])
    case = load(original)
    new_text = renamed.read_text()
    old_identifiers = {case.name, case.title, *(part for side in (case.left, case.right) for part in (side.symbol, side.sha256, side.binary.name))}
    assert all(value not in new_text for value in old_identifiers)
    data = tomllib.loads(new_text)
    assert set(data) == set(case.source)
    assert all(verdict not in new_text for verdict in (EQUIVALENT, DIFFERENT))
    assert data["name"] == "orchard"
    assert (data["left"]["binary"], data["right"]["binary"]) == ("alpha.bin", "beta.bin")
    assert (data["left"]["symbol"], data["right"]["symbol"]) == symbols
    names = local_names(case.left.binary) | local_names(case.right.binary)
    identifying_bytes = {name.lower().encode() for name in names if len(name) >= 4} | {b"bitflip", b"mutant", b"flip_pairs", b"s000"}
    for blind_file in (renamed, directory / "alpha.bin", directory / "beta.bin"):
        payload = blind_file.read_bytes().lower()
        assert not {name for name in identifying_bytes if name in payload}, blind_file
    for binary in (directory / "alpha.bin", directory / "beta.bin"):
        assert not local_names(binary) & names
    return renamed


def test_bitflip_copy_hides_both_targets_and_source_file(tmp_path):
    renamed_case(ROOT / "cases/bitflip-x86.toml", tmp_path, ("north_gate", "south_gate"))


@pytest.mark.parametrize(
    ("case_file", "symbols"),
    [
        (STEP_CASE, ("northwind", "southwind")),
        (PARITY_CASE, ("kilo", "lima")),
    ],
)
def test_blind_equivalence_keeps_verdict_under_new_names_paths_and_symbols(bitwuzla, tmp_path, case_file, symbols):
    original = ROOT / case_file
    renamed = renamed_case(original, tmp_path / "elsewhere", symbols)
    assert verify_blind((original, renamed), bitwuzla, tmp_path) == EQUIVALENT


def test_blind_difference_keeps_verdict_under_new_names_paths_and_symbols(bitwuzla, tmp_path):
    original = ROOT / WRONG_MASK_CASE
    renamed = renamed_case(original, tmp_path / "elsewhere", ("north_gate", "secondary_routine_x"))
    assert verify_blind((original, renamed), bitwuzla, tmp_path) == DIFFERENT


@pytest.mark.parametrize(("right_symbol", "status", "verdict"), [("mix_add", 0, EQUIVALENT), ("mix_one_bit", 1, DIFFERENT)])
def test_external_reviewer_new_case_on_command_line(bitwuzla, tmp_path, right_symbol, status, verdict):
    assert not tmp_path.resolve().is_relative_to(ROOT)
    binary = ROOT / "fixtures" / "build" / "x86_64" / "mix.so"
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    for filename in ("first.elf", "second.elf"):
        shutil.copyfile(binary, tmp_path / filename)
    case = tmp_path / "review.toml"
    case.write_text(
        f'''schema = 1
name = "review"

[left]
binary = "first.elf"
sha256 = "{digest}"
symbol = "mix_xor"
isa = "x86_64"
abi = "sysv"
arguments = {{ A = "edi", B = "esi" }}

[right]
binary = "second.elf"
sha256 = "{digest}"
symbol = "{right_symbol}"
isa = "x86_64"
abi = "sysv"
arguments = {{ A = "edi", B = "esi" }}

[contract]
inputs = {{ A = 32, B = 32 }}
returns = 32

[contract.assume]
"first input is at most 31" = "(bvule A #x0000001f)"

[contract.must_admit]
"first input may be 31" = "(= A #x0000001f)"

[tests]
samples = 6
values = {{ A = [0, 3, 31], B = [0, 17, 2147483648] }}
'''
    )
    bundle = tmp_path / "evidence"
    command = [sys.executable, "-m", "invexalign.cli"]
    options = ["--solver-path", bitwuzla.path, "--jobs", "3"]
    invocation = dict(cwd=tmp_path, env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True)
    result = subprocess.run([*command, "verify", str(case), "--out", str(bundle), *options], **invocation)
    assert result.returncode == status, result.stdout + result.stderr
    assert result.stdout.startswith(f"{verdict}: ")

    for flags in ([], ["--regenerate"]):
        checked = subprocess.run([*command, "recheck", str(bundle), "--case", str(case), *flags, *options], **invocation)
        assert checked.returncode == (2 if verdict == DIFFERENT and not flags else 0), checked.stdout + checked.stderr
        assert checked.stdout.splitlines()[0] == f"ACCEPTED: {verdict}"
        if verdict == DIFFERENT and flags:
            assert "the difference was run again and confirmed on both sides" in checked.stdout
