"""An independent judge of what the fixtures should do and what they do.

Nothing here touches the verifier. The expected results come from a plain
Python reading of the specification, and the actual results come from running
the built machine code: natively on the host's own ISA, and under qemu-user
otherwise.
"""

from __future__ import annotations

import os
import pathlib
import platform
import shutil
import struct
import subprocess

BUILD = pathlib.Path(__file__).resolve().parents[2] / "fixtures" / "build"
ISAS = ("x86_64", "aarch64")

# The order of the tables in fixtures/src/harness.c.
BUFFER_FUNCTIONS = [
    "flip_words",
    "flip_pairs",
    "flip_pairs_low_half",
    "flip_pairs_skip_odd",
    "flip_pairs_magic",
    "flip_pairs_past_end",
    "flip_pairs_syscall",
    "flip_pairs_dead_syscall",
]
VALUE_FUNCTIONS = ["mix_xor", "mix_add", "mix_one_bit", "mix_one_bit_rare"]
GUARD = 16
MAGIC = 0x1BADB002


def runner(isa: str) -> list[str] | None:
    """The command prefix that runs a binary for this ISA, or None."""
    if platform.machine() == isa:
        return []
    named = os.environ.get(f"QEMU_{isa.upper()}")
    emulator = named or shutil.which(f"qemu-{isa}") or shutil.which(f"qemu-{isa}-static")
    if emulator is None:
        return None
    # With address randomisation on, qemu-user itself crashes about once in a
    # thousand runs on recent kernels (11 of 8000 here, against 0 of 8000 without).
    steady = shutil.which("setarch")
    return [steady, "-R", emulator] if steady else [emulator]


def _harness(isa: str, request: bytes) -> tuple[int, bytes]:
    prefix = runner(isa)
    if prefix is None:
        raise LookupError(f"no way to run {isa} code here")
    command = [*prefix, str(BUILD / isa / "harness")]
    reply = subprocess.run(command, input=request, capture_output=True, check=True, timeout=60).stdout
    return struct.unpack_from("<I", reply)[0], reply[4:]


def run_buffer(isa: str, name: str, words: list[int], residue: int) -> tuple[list[int], bytes, bytes]:
    """Run on a buffer whose address is ``residue`` modulo 8.

    Returns the words afterwards and the guard bytes on either side.
    """
    before = bytes(0xA5 ^ i for i in range(GUARD + residue))
    after = bytes(0x5A ^ i for i in range(GUARD))
    image = before + struct.pack(f"<{len(words)}I", *words) + after
    header = struct.pack("<6I", 0, BUFFER_FUNCTIONS.index(name), len(words), 0, len(before), len(image))
    _, result = _harness(isa, header + image)
    split = len(before) + 4 * len(words)
    return list(struct.unpack(f"<{len(words)}I", result[len(before) : split])), result[: len(before)], result[split:]


def run_value(isa: str, name: str, a: int, b: int) -> int:
    return _harness(isa, struct.pack("<6I", 1, VALUE_FUNCTIONS.index(name), a, b, 0, 0))[0]


# ------------------------------------------------------------- specifications


def flipped(words: list[int]) -> list[int]:
    return [w ^ 0xFFFFFFFF for w in words]


def expected_buffer(name: str, words: list[int]) -> list[int]:
    result = flipped(words)
    odd = len(words) % 2
    if name == "flip_pairs_low_half":
        for i in range(odd + 1, len(words), 2):
            result[i] = words[i]
    elif name == "flip_pairs_skip_odd" and odd:
        result[0] = words[0]
    elif name == "flip_pairs_magic":
        for i in range(odd, len(words), 2):
            if words[i] == words[i + 1] == MAGIC:
                result[i : i + 2] = words[i : i + 2]
    return result


def expected_value(name: str, a: int, b: int) -> int:
    value = a ^ b
    if name == "mix_one_bit":
        value ^= 0x00020000
    elif name == "mix_one_bit_rare" and a == MAGIC:
        value ^= 1
    return value
