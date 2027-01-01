"""Unicorn, set up once to run many small functions from chosen registers.

Unicorn is a build of QEMU's processor emulator. It shares no code with VEX or
angr, so it can judge them.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import unicorn as uc
from unicorn import arm64_const, x86_const

from invexalign.execution.image import load

PAGE = 4096


@dataclass(frozen=True)
class After:
    """The machine when it has stopped."""

    registers: dict[str, int]
    pc: int
    memory: dict[int, bytes]
    problem: str = ""
    #: Every byte that it loaded or stored, in order. None if nobody watched.
    touched: list[tuple[bool, int]] | None = None


class Emulator:
    def __init__(self, isa: str, image: bytes, base: int, names: tuple[str, ...]):
        if isa == "x86_64":
            self.machine, constants, prefix = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64), x86_const, "UC_X86_REG_"
            self.pc, self.flags, self.free_flags = x86_const.UC_X86_REG_RIP, x86_const.UC_X86_REG_EFLAGS, 0x8D5
        else:
            self.machine, constants, prefix = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM), arm64_const, "UC_ARM64_REG_"
            self.pc, self.flags, self.free_flags = arm64_const.UC_ARM64_REG_PC, arm64_const.UC_ARM64_REG_NZCV, 0xF0000000
        self.numbers = {name: getattr(constants, prefix + name.upper()) for name in names}
        self.touched: list[tuple[bool, int]] = []
        self.machine.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, self._saw)
        self.mapped: set[int] = set()
        for segment in load(image).segments:
            self.map(base + segment.address, segment.size)
            self.machine.mem_write(base + segment.address, segment.contents)

    def _saw(self, _: object, kind: int, address: int, size: int, *__: object) -> None:
        self.touched += [(kind == uc.UC_MEM_WRITE, address + i) for i in range(size)]

    def map(self, address: int, size: int) -> None:
        for page in range(address // PAGE, (address + size - 1) // PAGE + 1):
            if page not in self.mapped:
                self.machine.mem_map(page * PAGE, PAGE)
                self.mapped.add(page)

    def run(self, start: int, stop: int, registers: Mapping[str, int], memory: Mapping[int, bytes], flags: int = 0, limit: int = 10_000) -> After:
        """Run from ``start`` until ``stop``, or until ``limit`` instructions are over.

        Bits of ``flags`` choose the condition flags on entry.
        """
        for address, data in memory.items():
            self.machine.mem_write(address, data)
        for name, number in self.numbers.items():
            self.machine.reg_write(number, registers[name])
        self.machine.reg_write(self.flags, flags & self.free_flags)
        problem, self.touched = "", []
        try:
            self.machine.emu_start(start, stop, timeout=5_000_000, count=limit)
        except uc.UcError as error:
            problem = str(error)
        return After(
            {name: self.machine.reg_read(number) for name, number in self.numbers.items()},
            self.machine.reg_read(self.pc),
            {address: bytes(self.machine.mem_read(address, len(data))) for address, data in memory.items()},
            problem,
            self.touched,
        )
