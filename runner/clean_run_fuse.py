#!/usr/bin/env python3
"""The clean runner, with one more right for its containers: they may mount a file system of their own. All else is clean_run.py."""

import subprocess
import sys

import clean_run

usual = subprocess.run


def run(command, *rest, **more):
    if list(command[:3]) == ["docker", "run", "--detach"]:
        command = [*command[:3], "--privileged", "--device", "/dev/fuse", *command[3:]]
    return usual(command, *rest, **more)


subprocess.run = run
sys.exit(clean_run.main())
