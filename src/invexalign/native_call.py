"""Calls one function of a shared library on given memory. Run as a script.

Reads a JSON request on stdin and writes a JSON reply on stdout. It maps every
region at exactly the requested address, so behaviour that depends on the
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
    contents = {region["base"]: bytes.fromhex(region["contents"]) for region in request["regions"].values()}
    pages = sorted({page for base, data in contents.items() if data for page in range(base // PAGE, (base + len(data) - 1) // PAGE + 1)})
    libc = ctypes.CDLL(None, use_errno=True)
    libc.mmap.restype = ctypes.c_void_p
    libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]
    flags = mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS | FIXED_NOREPLACE
    noise = bytes((7 * i + 1) & 0xFF for i in range(PAGE))
    for page in pages:
        if libc.mmap(page * PAGE, PAGE, mmap.PROT_READ | mmap.PROT_WRITE, flags, -1, 0) != page * PAGE:
            sys.exit(f"cannot place memory at {page * PAGE:#x}")
        ctypes.memmove(page * PAGE, noise, PAGE)
    for base, data in contents.items():
        ctypes.memmove(base, data, len(data))
    function = getattr(ctypes.CDLL(request["library"]), request["symbol"])
    function.restype = ctypes.c_uint64
    result = function(*(ctypes.c_uint64(a) for a in request["arguments"]))
    after = {name: ctypes.string_at(r["base"], len(r["contents"]) // 2) if r["contents"] else b"" for name, r in request["regions"].items()}
    for base, data in contents.items():  # what is left is what nobody may touch
        for i in range(len(data)):
            ctypes.c_uint8.from_address(base + i).value = noise[(base + i) % PAGE]
    intact = all(ctypes.string_at(page * PAGE, PAGE) == noise for page in pages)
    json.dump({"regions": {name: data.hex() for name, data in after.items()}, "result": result, "guards intact": intact}, sys.stdout)


if __name__ == "__main__":
    main()
