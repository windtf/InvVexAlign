#!/usr/bin/env python3
"""Write the current checksum of each binary into the case files.

    python3 tools/bind_cases.py            update all cases that use the fixtures
    python3 tools/bind_cases.py --check    only say which ones are out of date

A case names its binaries by SHA-256, so that a proof is about exact bytes. Run
this after rebuilding the fixtures. Everything else in a case stays untouched.
"""

import argparse
import hashlib
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
FOLDERS = (ROOT / "cases", ROOT / "benchmarks/wider", ROOT / "benchmarks/beyond")
BOUND = re.compile(r'^binary = "(?P<path>[^"]+)"\nsha256 = "(?P<digest>[0-9a-f]{64})"$', re.MULTILINE)


def bind(path: pathlib.Path) -> str:
    def renew(match: re.Match[str]) -> str:
        contents = (path.parent / match["path"]).read_bytes()
        return f'binary = "{match["path"]}"\nsha256 = "{hashlib.sha256(contents).hexdigest()}"'

    return BOUND.sub(renew, path.read_text())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="change nothing, fail if a case is out of date")
    check = parser.parse_args().check
    stale = {path: text for folder in FOLDERS for path in sorted(folder.glob("*.toml")) if (text := bind(path)) != path.read_text()}
    for path, text in stale.items():
        print(f"cases: {path.name} {'does not name the current binaries' if check else 'updated'}")
        if not check:
            path.write_text(text)
    if not stale:
        print("cases: every case names the current binaries")
    return 1 if stale and check else 0


if __name__ == "__main__":
    sys.exit(main())
