"""Python loads this file before anything else in a process that has this folder on its path.

It changes one observation of the native engine there: what the watched run of one side returned. If a signal ended that
run, it now says that the function returned. The run itself is real. Each change goes into a file, with the process, the
side, the input and both values, so that a test can tell that it reached the process that came to the verdict.

``INVEXALIGN_CONTRADICT`` is "left" or "right" for every input, or "left first" for the first input only.
"""

import dataclasses
import json
import os

from invexalign import tracing
from invexalign.lift import IMAGE_BASES


def _install(side, only_first, log):
    follow, inputs = tracing.follow, []

    def contradicting(isa, areas, registers, start, stop, **options):
        end, steps = follow(isa, areas, registers, start, stop, **options)
        here = "right" if start >= IMAGE_BASES[1] else "left"
        given = {name: hex(registers[name]) for name in ("rdi", "rsi")}
        if here != side or (only_first and inputs and given not in inputs):
            return end, steps
        inputs.append(given)
        told = {"process": os.getpid(), "side": here, "input": given}
        if end.signal:
            told |= {"signal": end.signal, "changed to": "returned"}
            other = dataclasses.replace(end, signal=0, at=0, trap=-1, missing=0)
        else:
            told |= {"returned": hex(end.registers["rax"]), "changed to": hex(end.registers["rax"] ^ 1)}
            other = dataclasses.replace(end, registers={**end.registers, "rax": end.registers["rax"] ^ 1})
        with open(log, "a") as file:
            file.write(json.dumps(told) + "\n")
        return other, steps

    tracing.follow = contradicting


if wanted := os.environ.get("INVEXALIGN_CONTRADICT", ""):
    _install(wanted.split()[0], wanted.endswith("first"), os.environ["INVEXALIGN_CONTRADICT_LOG"])
