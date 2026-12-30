"""Offline packaging tests. No installation, activation, profile access or GIS jobs."""
from __future__ import annotations

import argparse
import hashlib
from io import BytesIO
import os
from pathlib import Path
import runpy
from types import SimpleNamespace
import tempfile

ROOT = Path(__file__).resolve().parents[1]
build = SimpleNamespace(**runpy.run_path(str(ROOT / "tools/build.py")))
WINDOWS = ROOT / "qa/windows"
ORIGINAL_UI = {
    "FastViewshed_GUI.py": "29bf73451e771a9101ed8566795004de1bf939df3f0f71e01c8d0ce430c144bc",
    "professional_ui.py": "f86932970debd1a9fef1ea24c4288128d911bda8a2bec25e55ede46345dea573",
}


def reject(action):
    try:
        action()
    except (ValueError, FileExistsError):
        return
    raise AssertionError("Expected the operation to be rejected")


def guards(tmp):
    for name in ("../a", "/b", "a//b", "a\\b", "ab:c", "./foo", "a/.", "b. ", "a\0x"):
        reject(lambda: build.safe(name))
    reject(lambda: build.external(ROOT / "output"))
    empty = SimpleNamespace(launcher=None, public_key=None, logo=None)
    reject(lambda: build.require_public_inputs(empty))
    wrong = SimpleNamespace(launcher=None, public_key=tmp / "other.json", logo=tmp / "sample.png")
    reject(lambda: build.require_public_inputs(wrong))
    double = SimpleNamespace(launcher=tmp / "FastViewshed.exe", public_key=tmp / "public_key.json", logo=tmp / "a.png")
    reject(lambda: build.require_public_inputs(double))
    ref = {"size": 4, "sha256": hashlib.sha256(b"test").hexdigest()}
    for i, case in enumerate((b"tes", b"test+", b"fail")):
        reject(lambda: build.transfer(BytesIO(case), tmp / f"invalid-{i}", ref))
    f = tmp / "sample"
    build.transfer(BytesIO(b"test"), f, ref)
    reject(lambda: build.transfer(BytesIO(b"oops"), f, ref))
    build.match(f, ref)
    print("PASS 17 packaging rejection checks plus valid copy", flush=True)


def previous_ui_fixture(work, legacy):
    # Recreate two inert text fixtures from unchanged code and the previous version string.
    folder = work / "fixture"
    folder.mkdir()
    for name, expected in ORIGINAL_UI.items():
        text = (legacy / "app" / name).read_text(encoding="utf-8-sig")
        build.need(text.count("3.7.1") == 1, "Unexpected UI version")
        data = text.replace("3.7.1", "3.6.15").encode("utf-8")
        build.need(hashlib.sha256(data).hexdigest() == expected, "Previous UI identity differs")
        (folder / name).write_bytes(data)
    return folder


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--windows", action="store_true", help="Compile and run filesystem tests on Windows x64")
    ap.add_argument("--setup", type=Path, help="Optional locally built, trusted Setup executable")
    ap.add_argument("--sha256", help="Independently verified digest for the same executable")
    ap.add_argument("--scratch", type=Path, help="Existing short local folder with at least 6 GiB free")
    ap.add_argument("--baseline", type=Path, help="Verified 3.7.1 source folder to repeat the archived UI backup fixture")
    args = ap.parse_args()
    full = any((args.setup, args.sha256, args.scratch))
    if full and not all((args.windows, args.setup, args.sha256, args.scratch)):
        ap.error("Use --windows --setup <exe> --sha256 <digest> --scratch <short-folder> together")
    build.check()
    if args.windows:
        build.host()
    if full:
        exe = build.external(args.setup)
        scratch = build.external(args.scratch)
        build.need(scratch.is_dir() and len(str(scratch)) <= 39, "Choose a shorter local scratch folder")
        build.need(exe.name == build.NAME and build.filehash(exe) == args.sha256.lower(),
                   "Unexpected Setup name or SHA-256")
    with tempfile.TemporaryDirectory(prefix="fvs-studio-") as d:
        work = build.external(Path(d))
        guards(work)
        if not args.windows:
            return
        files = ["Common.cs", "Inventory.cs", "Platform.cs", "Upgrade.cs", "Branding.cs", "ShellIdentity.cs"]
        tests = build.compile_cs(work, "FileTests.exe", [*files, WINDOWS / "FileTests.cs"])
        fixtures = [previous_ui_fixture(work, args.baseline.resolve())] if args.baseline else []
        build.run([tests, *fixtures], work)
        if full:
            test = build.compile_cs(work, "FullPayload.exe", [*files, WINDOWS / "FullPayload.cs"])
            build.run([test, exe, args.sha256.lower(), scratch], work)
    print("PASS offline checks completed without registration or activation")


if __name__ == "__main__":
    main()
