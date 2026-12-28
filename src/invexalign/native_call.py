"""Calls one function of a shared library on given memory. Run as a script.

Reads a JSON request on stdin and writes a JSON reply on stdout. It maps the
buffer at exactly the requested address, so behaviour that depends on the
address is reproduced, and it checks the rest of the mapped pages afterwards.
"""

import ctypes
import json
import mmap
import sys

PAGE = mmap.PAGESIZE
FIXED_NOREPLACE = 0x100000


def main() -> None:
    request = json.load(sys.stdin)
    base, contents = request["base"], bytes.fromhex(request["contents"])
    start = base - base % PAGE
    length = (base + len(contents) - start + PAGE - 1) // PAGE * PAGE if contents else 0
    if contents:
        libc = ctypes.CDLL(None, use_errno=True)
        libc.mmap.restype = ctypes.c_void_p
        libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]
        flags = mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS | FIXED_NOREPLACE
        if libc.mmap(start, length, mmap.PROT_READ | mmap.PROT_WRITE, flags, -1, 0) != start:
            sys.exit(f"cannot place the buffer at {base:#x}")
        before = bytes((7 * i + 1) & 0xFF for i in range(length))
        offset = base - start
        ctypes.memmove(start, before[:offset] + contents + before[offset + len(contents) :], length)
    function = getattr(ctypes.CDLL(request["library"]), request["symbol"])
    function.restype = ctypes.c_uint64
    result = function(*(ctypes.c_uint64(a) for a in request["arguments"]))
    after, intact = b"", True
    if contents:
        page = ctypes.string_at(start, length)
        after = page[offset : offset + len(contents)]
        intact = page[:offset] == before[:offset] and page[offset + len(contents) :] == before[offset + len(contents) :]
    json.dump({"contents": after.hex(), "result": result, "guards intact": intact}, sys.stdout)


if __name__ == "__main__":
    main()
