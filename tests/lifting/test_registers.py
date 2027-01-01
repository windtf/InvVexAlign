import copy
import importlib.metadata

import archinfo
import pytest
import registers

from invexalign.model import registers as layouts
from invexalign.model.isa import SYSV


def test_the_register_table_is_what_archinfo_says():
    assert registers.TARGET.read_text() == registers.text()
    assert f"archinfo {importlib.metadata.version('archinfo')}" == layouts.SOURCE
    # The names that people use have the widths that the processor manuals give them.
    assert [layouts.REGISTERS["x86_64"]["rax"][2][part] for part in ("eax", "ax", "al", "ah")] == [(0, 4), (0, 2), (0, 1), (1, 1)]
    assert [SYSV.view(name) for name in ("esi", "sil", "xmm3")] == [("rsi", 32), ("rsi", 8), ("ymm3", 128)]


def gone(register):
    return []


def moved(register):
    register.vex_offset += 4
    return [register]


def other_part(register):
    register.subregisters = [("esi", 0, 2), *register.subregisters[1:]]
    return [register]


def part_outside(register):
    register.subregisters = [("esi", 6, 4), *register.subregisters[1:]]
    return [register]


@pytest.mark.parametrize("change", [gone, moved, other_part, part_outside])
def test_other_metadata_makes_another_table_or_none(change, monkeypatch):
    """A register that is gone, that lies over another one, or that has other parts: a check of the table notices each."""
    real = archinfo.ArchAMD64.__init__

    def changed(self, *arguments, **named):
        real(self, *arguments, **named)
        self.register_list = [new for old in self.register_list for new in (change(copy.copy(old)) if old.name == "rsi" else [old])]

    monkeypatch.setattr(archinfo.ArchAMD64, "__init__", changed)
    if change is other_part:
        assert registers.text() != registers.TARGET.read_text()
    else:
        with pytest.raises(registers.Conflict, match=r"rsi|sih"):
            registers.text()
