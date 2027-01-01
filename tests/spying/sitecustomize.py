"""Python loads this file before anything else in a process that has this folder on its path.

It writes down which commands the process starts, and it can end the process at one point, as a power cut or a full
disk would. It changes nothing else.

``INVEXALIGN_SPY``   a file that gets a line for each command that is about to start
``INVEXALIGN_STOP``  "starting WORD": the process is killed right before it starts a command that has this word.
                     "writing NAME": it is killed when the first hundred bytes of a file are written that is NAME, or a
                     scratch copy of it. "renaming NAME": it is killed when a scratch copy is complete and is about to
                     take the place of NAME. "pausing NAME" and "taking NAME": this is about the moment right before the
                     call that puts a file at the place of NAME, whichever call that is. The process stops there until
                     somebody lets it go on, or it goes on, and INVEXALIGN_OTHER has taken the place.
"""

import json
import os
import resource
import signal
import sys


def _place(event, arguments):
    """Where a call is about to put a file, if it is one that does."""
    if event in ("os.rename", "os.link"):
        return os.fsdecode(arguments[1])
    if event == "open" and isinstance(arguments[0], (str, os.PathLike)) and arguments[2] & os.O_ACCMODE:
        return os.fspath(arguments[0])
    return None


def _install(log, action, name):
    busy = []

    def kill():
        os.kill(os.getpid(), signal.SIGKILL)

    def hook(event, arguments):
        if busy:
            return
        if event == "subprocess.Popen":
            words = [os.fsdecode(word) for word in arguments[1]]
            if log:
                busy.append(event)
                with open(log, "a") as file:
                    file.write(json.dumps(words) + "\n")
                busy.clear()
            if action == "starting" and name in words:
                kill()
        elif event == "open" and action == "writing":
            path, _, flags = arguments
            if isinstance(path, (str, os.PathLike)) and name in os.path.basename(path) and flags & os.O_ACCMODE:
                signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
                resource.setrlimit(resource.RLIMIT_FSIZE, (100, resource.getrlimit(resource.RLIMIT_FSIZE)[1]))
        elif event == "os.rename" and action == "renaming" and os.path.basename(arguments[1]) == name:
            kill()
        if action in ("pausing", "taking") and (place := _place(event, arguments)) and os.path.basename(place) == name:
            busy.append(event)  # It happens once.
            if action == "pausing":
                os.kill(os.getpid(), signal.SIGSTOP)
                return
            with open(os.environ["INVEXALIGN_OTHER"], "rb") as source, open(place, "wb") as out:
                out.write(source.read())

    sys.addaudithook(hook)


if "INVEXALIGN_SPY" in os.environ or "INVEXALIGN_STOP" in os.environ:
    _install(os.environ.get("INVEXALIGN_SPY"), *(os.environ.get("INVEXALIGN_STOP", "").split(" ", 1) if os.environ.get("INVEXALIGN_STOP") else ("", "")))
