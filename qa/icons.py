"""Inspect Windows PE resources as data only. Supply two trusted builds with different synthetic logos."""
import argparse
from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import struct

ROOT = Path(__file__).resolve().parents[1]
if os.name != "nt":
    raise SystemExit("Windows is required for GetResource APIs.")
dll = c.WinDLL("kernel32", use_last_error=True)
ptr = c.c_void_p
callback = c.WINFUNCTYPE(w.BOOL, ptr, ptr, ptr, ptr)


def api(name, ret, *args):
    f = getattr(dll, name)
    f.argtypes = args
    f.restype = ret
    return f


load = api("LoadLibraryExW", ptr, w.LPCWSTR, ptr, w.DWORD)
enum = api("EnumResourceNamesW", w.BOOL, ptr, ptr, callback, ptr)
find = api("FindResourceW", ptr, ptr, ptr, ptr)
resource = api("LoadResource", ptr, ptr, ptr)
size = api("SizeofResource", w.DWORD, ptr, ptr)
lock = api("LockResource", ptr, ptr)
release = api("FreeLibrary", w.BOOL, ptr)


def require(ok, error):
    if not ok:
        raise ValueError(error)


@contextmanager
def opened(path):
    absolute = path.resolve(strict=True)
    # LOAD_LIBRARY_AS_IMAGE_RESOURCE | LOAD_LIBRARY_AS_DATAFILE. No code execution.
    handle = load(str(absolute), None, 0x22)
    if not handle:
        raise c.WinError(c.get_last_error())
    try:
        yield handle
    finally:
        release(handle)


def blob(h, kind, index):
    entry = find(h, index, kind)
    require(entry, "Missing PE resource")
    length = size(h, entry)
    require(0 < length <= 32 * 1024 * 1024, "Unexpected PE resource length")
    value = lock(resource(h, entry))
    require(value, "Cannot lock PE resource")
    return c.string_at(value, length)


def check_icons(h, ico):
    ids = []

    @callback
    def add(module, kind, index, state):
        ids.append(index)
        return True

    require(enum(h, 14, add, None) and len(ids) == 1 and 0 < ids[0] <= 65535,
            "Expected one application icon group")
    group = blob(h, 14, ids[0])
    require(group[:6] == ico[:6] and len(group) == 6 + 14 * 10, "Unexpected icon group")
    sizes = []
    for j in range(10):
        src, dst = 6 + 16*j, 6 + 14*j
        length, offset = struct.unpack_from("<II", ico, src + 8)
        number = struct.unpack_from("<H", group, dst + 12)[0]
        require(group[dst:dst+2] == ico[src:src+2], "Dimensions changed")
        require(blob(h, 3, number) == ico[offset:offset+length], "Application icon pixels changed")
        sizes.append(ico[src] or 256)
    return sizes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher", type=Path, action="append", required=True)
    parser.add_argument("--program", type=Path, action="append", default=[], help="Additional installer or maintenance EXE")
    args = parser.parse_args()
    ico = runpy.run_path(str(ROOT / "tools" / "topography.py"))["icon"]()
    require(sha256(ico).hexdigest() == "2561300a259dbc325e43d2e52a9250a98abb81d768af0fc2688475821d68b295",
            "Unexpected product artwork")
    logos = set()
    issuer = None
    for path in args.launcher:
        with opened(path) as h:
            sizes = check_icons(h, ico)
            logo = blob(h, 10, 101)
            key = blob(h, 10, 102)
            require(logo.startswith(b"\x89PNG\r\n\x1a\n"), "Startup image is missing")
            require(set(json.loads(key)) == {"version", "product", "algorithm", "exponent", "modulus"},
                    "Unexpected verification fields")
            require(issuer is None or key == issuer, "Issuer verification resource changed")
            issuer = key
            logos.add(sha256(logo).digest())
    require(len(logos) == len(args.launcher), "Supply distinct test artwork for each launcher")
    for path in args.program:
        with opened(path) as h:
            check_icons(h, ico)
    print("PASS fixed topographic icon in", len(args.launcher)+len(args.program), "PE files at sizes", sizes)
    print("PASS", len(logos), "distinct startup images and a consistent public verifier")


if __name__ == "__main__":
    main()
