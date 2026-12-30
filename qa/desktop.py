"""Windows-only file and shell integration test using temporary known folders and in-memory app metadata."""
import argparse
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
from types import SimpleNamespace

root = Path(__file__).resolve().parents[1]
api = SimpleNamespace(**runpy.run_path(str(root / "tools/build.py")))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--setup", type=Path, required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--other-setup", type=Path)
    p.add_argument("--other-sha256")
    p.add_argument("--scratch", type=Path, required=True)
    args = p.parse_args()
    api.check()
    api.host()
    if bool(args.other_setup) != bool(args.other_sha256):
        p.error("Supply the second trusted build and its SHA-256 together")
    scratch = api.external(args.scratch)
    api.need(scratch.is_dir() and len(str(scratch)) < 78, "Use a short local scratch path")
    pairs = [(args.setup, args.sha256)]
    if args.other_setup:
        pairs.append((args.other_setup, args.other_sha256))
    params = [scratch]
    for path, digest in pairs:
        absolute = api.external(path)
        api.need(absolute.name == api.NAME and api.filehash(absolute) == digest.lower(), "Wrong setup or digest")
        params += [absolute, digest.lower()]
    with tempfile.TemporaryDirectory(prefix="test-studio-", dir=scratch) as tmp:
        cwd = Path(tmp)
        files = ["Common.cs", "Inventory.cs", "Platform.cs", "Upgrade.cs", "Branding.cs", "ShellIdentity.cs", root / "qa/windows/DesktopTests.cs"]
        exe = api.compile_cs(cwd, "DesktopTests.exe", files)
        proc = subprocess.run([exe, *params], cwd=cwd, creationflags=subprocess.CREATE_NO_WINDOW,
                              capture_output=True)
        print((proc.stdout + proc.stderr).decode("utf-8", "replace"), flush=True)
        proc.check_returncode()


if __name__ == "__main__":
    main()
