from __future__ import annotations

import hashlib
import io
import json
import re
from collections import defaultdict
from contextlib import redirect_stderr, redirect_stdout
from itertools import pairwise, product

from elftools.elf.elffile import ELFFile
from elftools.elf.sections import SymbolTableSection

from invexalign.case import load
from invexalign.cli import STATUS, UNDECIDED_STATUS, main
from invexalign.outcome import DIFFERENT

PRIVATE_SYMBOLS = {"STT_FILE", "STT_FUNC", "STT_OBJECT"}
NEUTRAL_CHARACTERS = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def _symbol_names(program):
    elf = ELFFile(io.BytesIO(program))
    spans = defaultdict(dict)
    private, retained = set(), set()
    for table in elf.iter_sections():
        if not isinstance(table, SymbolTableSection):
            continue
        strings = elf.get_section(table["sh_link"])
        for symbol in table.iter_symbols():
            if not symbol.name:
                continue
            start = strings["sh_offset"] + symbol["st_name"]
            end = program.index(b"\0", start)
            name = program[start:end]
            spans[end][start] = name
            if symbol["st_shndx"] != "SHN_UNDEF" and symbol["st_info"]["type"] in PRIVATE_SYMBOLS:
                private.add(name)
            else:
                retained.add(name)
    return spans, private, retained


def _neutral_name(name, suffix, reserved):
    for prefix in product(NEUTRAL_CHARACTERS, repeat=len(name) - len(suffix)):
        replacement = bytes(prefix) + suffix
        if replacement not in reserved:
            return replacement
    raise ValueError(f"no unused name fits the ELF symbol {name!r}")


def _suffixes(spans):
    suffixes = defaultdict(set)
    for aliases in spans.values():
        names = sorted(aliases.values(), key=len)
        for shorter, longer in pairwise(names):
            suffixes[longer].add(shorter)
    return suffixes


def _keep_suffixes(names, fixed, suffixes):
    for name in sorted(names, key=len, reverse=True):
        if name not in fixed:
            continue
        for shorter in suffixes[name]:
            ending = fixed[name][-len(shorter) :]
            if fixed.setdefault(shorter, ending) != ending:
                raise ValueError(f"the ELF names {name!r} and {shorter!r} share bytes that must differ")


def _renamed_elf(program, old, new):
    old_bytes, new_bytes = old.encode(), new.encode()
    if old == new or len(old_bytes) != len(new_bytes) or not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", new):
        raise ValueError(f"{new!r} must be a new ELF symbol name of {len(old_bytes)} bytes")

    spans, private, retained = _symbol_names(program)
    names = private | retained
    if old_bytes not in private:
        raise ValueError(f"the ELF has no defined symbol named {old}")
    if new_bytes in names:
        raise ValueError(f"the ELF already has a symbol named {new}")

    suffixes = _suffixes(spans)
    fixed = {name: name for name in retained}
    fixed[old_bytes] = new_bytes
    _keep_suffixes(names, fixed, suffixes)
    fixed_private = {fixed[name] for name in private & fixed.keys()}
    if fixed_private & names or len(fixed_private) != len(private & fixed.keys()):
        raise ValueError("the ELF shares a private name with another symbol")

    reserved = names | fixed_private
    replacements = dict(fixed)
    for name in sorted(private - fixed.keys(), key=lambda name: (len(name), name)):
        suffix = max(suffixes[name], key=len, default=b"")
        replacement = _neutral_name(name, replacements.get(suffix, b""), reserved)
        replacements[name] = replacement
        reserved.add(replacement)

    renamed = bytearray(program)
    for end, aliases in spans.items():
        start = min(aliases)
        replacement = replacements[aliases[start]]
        if any(not replacement.endswith(replacements[name]) for name in aliases.values()):
            raise ValueError(f"the ELF cannot rename all aliases of {aliases[start]!r}")
        renamed[start:end] = replacement
    return bytes(renamed)


def _toml(value):
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{_toml(key)} = {_toml(item)}" for key, item in value.items()) + " }"
    if isinstance(value, list):
        return "[" + ", ".join(map(_toml, value)) + "]"
    return json.dumps(value, ensure_ascii=False).replace("\x7f", r"\u007f")


def blind_copy(case_path, dest_dir, *, new_case_name, new_left_symbol, new_right_symbol):
    case = load(case_path)
    case.check_files()
    if new_case_name == case.name:
        raise ValueError("the blind case needs a new name")

    dest_dir.mkdir(parents=True, exist_ok=True)
    data = dict(case.source, name=new_case_name, title="Two functions")
    for side, entry, filename, symbol in (
        ("left", case.left, "alpha.bin", new_left_symbol),
        ("right", case.right, "beta.bin", new_right_symbol),
    ):
        renamed = _renamed_elf(entry.binary.read_bytes(), entry.symbol, symbol)
        (dest_dir / filename).write_bytes(renamed)
        data[side] = dict(data[side], binary=filename, sha256=hashlib.sha256(renamed).hexdigest(), symbol=symbol)
    if states := case.tests.states:
        test_data = json.loads(states.path.read_bytes())
        payload = json.dumps({"schema": 1, "states": test_data["states"]}).encode()
        (dest_dir / "inputs.json").write_bytes(payload)
        data["tests"] = dict(data["tests"], states={"file": "inputs.json", "sha256": hashlib.sha256(payload).hexdigest()})

    path = dest_dir / "case.toml"
    path.write_text("".join(f"{key} = {_toml(value)}\n" for key, value in data.items()), encoding="utf-8")
    return path


def _command(command, *args):
    with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as error:
        status = main([command, *map(str, args)])
    return status, output.getvalue(), error.getvalue()


def verify_blind(case_paths, solver, dest_dir, *, jobs=3):
    original, renamed = case_paths
    options = ["--solver-path", solver.path, "--jobs", jobs]
    verdicts = []
    for case_path, label in ((original, "original"), (renamed, "renamed")):
        bundle = dest_dir / label
        status, output, error = _command("verify", case_path, "--out", bundle, "--quiet", *options)
        verdict = output.partition(":")[0]
        if verdict not in STATUS or status != STATUS[verdict]:
            raise ValueError(f"{case_path} verification returned {status}\n{output}{error}")

        for flags in ([], ["--regenerate"]):
            status, output, error = _command("recheck", bundle, "--case", case_path, *options, *flags)
            needs_replay = verdict == DIFFERENT and not flags
            expected_status = UNDECIDED_STATUS if needs_replay else 0
            if status != expected_status or output.splitlines()[:1] != [f"ACCEPTED: {verdict}"]:
                raise ValueError(f"{case_path} recheck {flags} returned {status}\n{output}{error}")
            if verdict == DIFFERENT and flags and "the difference was run again and confirmed on both sides" not in output:
                raise ValueError(f"{case_path} did not confirm the difference on both sides\n{output}{error}")

        verdicts.append(verdict)
    if len(set(verdicts)) != 1:
        raise ValueError(f"the verdict changed from {verdicts[0]} to {verdicts[1]}")
    return verdicts[0]
