"""Rebuild or check the public offline kit using only the manifest and pinned redistribution list."""
import argparse
import hashlib
from pathlib import Path
import runpy
import shutil
import stat
import tempfile
from types import SimpleNamespace
import zipfile

ROOT = Path(__file__).resolve().parents[1]
api = SimpleNamespace(**runpy.run_path(str(ROOT / "tools/build.py")))
NAME = "FastViewshed-Studio-Ultra-3.7.5-Windows-x64.zip"
PREFIX = "FVS-Studio/"
EXTRA = {"README_FA.txt": "docs/OFFLINE_FA.txt"}
BLOCKED = {"ownerpin.cs", "inputpins.cs", "ownerform.cs", "builder.cs", "public_key.json",
           "admin_default.json", "license_owner", "license_ownerdata", "issued", "activation",
           "logo.png", "fastviewshed.exe", "build.exe", "issue_license.bat", "private_key.json"}


def sources(deps, builder):
    manifest = ROOT / "MANIFEST.json"
    refs = api.read(manifest)["files"]
    refs["MANIFEST.json"] = {"size": manifest.stat().st_size, "sha256": api.filehash(manifest)}
    items = {"Source/" + n: ref for n, ref in refs.items()}
    items.update({"Dependencies/" + n: ref for n, ref in deps["files"].items()})
    items.update({n: refs[src] for n, src in EXTRA.items()})
    for name in items:
        parts = api.safe(name).casefold().split("/")
        api.need(not BLOCKED.intersection(parts) and not name.casefold().endswith(
            (".fvlicense", ".fvrequest", ".pfx", ".pem", ".key", ".dpapi", ".saved", ".rar", ".7z")),
            "Unexpected private file in release inventory")
        if name.startswith("Source/"):
            source = Path(name.removeprefix("Source/"))
            api.need(source.name in (".gitignore", ".gitattributes") or
                     name in {"Source/design/Summit.ico", "Source/design/Summit.svg",
                              "Source/packaging/offline/Startup.png.b64", "Source/packaging/offline/Opening.en.b64",
                              "Source/app/fonts/Inter.ttf", "Source/app/fonts/Vazirmatn.ttf"} or
                     source.suffix in {".bat", ".cs", ".json", ".md", ".ps1", ".py", ".txt"},
                     "Only approved public files may be shipped")
    items["Build.exe"] = {"size": builder.stat().st_size, "sha256": api.filehash(builder)}
    api.need(len(items) == len({n.casefold() for n in items}), "Duplicate path")
    return items


def checksums(items):
    return "".join(f"{v['sha256']}  {n}\n" for n, v in sorted(items.items())).encode("utf-8")


def metadata(name):
    z = zipfile.ZipInfo(PREFIX + name, (2026, 12, 31, 0, 0, 0))
    z.create_system = 3
    z.external_attr = (stat.S_IFREG | 0o644) << 16
    z.compress_type = zipfile.ZIP_STORED
    z.create_version = z.extract_version = 20
    return z


def verify(path, items):
    with zipfile.ZipFile(path) as archive:
        expected = [PREFIX + n for n in sorted(items)] + [PREFIX + "SHA256SUMS.txt"]
        api.need(not archive.comment and archive.namelist() == expected, "Wrong offline kit inventory")
        for item in archive.infolist():
            name = item.filename[len(PREFIX):]
            api.need(item.external_attr == metadata(name).external_attr and not item.extra and not item.comment
                     and item.compress_type == zipfile.ZIP_STORED, "Invalid archive member")
            if name == "SHA256SUMS.txt":
                api.need(archive.read(item) == checksums(items), "Unexpected checksum index")
                continue
            with archive.open(item) as stream:
                ref = items[name]
                api.need(item.file_size == ref["size"] and
                         hashlib.file_digest(stream, "sha256").hexdigest() == ref["sha256"], "Mismatch: " + name)
    print("PASS", len(expected), "kit members, names, sizes, SHA-256, CRC and redistribution list")
    print(api.filehash(path), " " + path.name)


def pack(path, deps, bundle, items, builder):
    out = api.external(path)
    target = out / NAME
    sumfile = out / (NAME + ".sha256")
    api.need(not out.exists(), "Select a new output directory outside the checkout")
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="fvs-dist-", dir=out) as folder:
        stage = Path(folder)
        dependencies = stage / "Dependencies"
        api.unpack_dependencies(deps, dependencies, bundle)
        api.verify_runtime(dependencies / "runtime_win64.zip")
        raw = stage / NAME
        with zipfile.ZipFile(raw, "x") as archive:
            for name in sorted(items):
                if name.startswith("Dependencies/"):
                    file = stage / name
                elif name == "Build.exe":
                    file = builder
                elif name in EXTRA:
                    file = ROOT / EXTRA[name]
                else:
                    file = ROOT / name.removeprefix("Source/")
                api.match(file, items[name])
                with file.open("rb") as src, archive.open(metadata(name), "w") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
            archive.writestr(metadata("SHA256SUMS.txt"), checksums(items))
        verify(raw, items)
        api.need(not target.exists(), "Archive path is already taken")
        raw.rename(target)
        with sumfile.open("xb") as f:
            f.write((api.filehash(target) + "  " + NAME + "\n").encode("ascii"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dependencies", type=Path, help="Offline dependency directory or original pinned ZIP")
    mode.add_argument("--verify", type=Path, help="Read and compare an existing public kit")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--cache", type=Path, required=True, help="Pinned development tools from builder.py")
    args = parser.parse_args()
    if bool(args.out) != bool(args.dependencies):
        parser.error("Use --out only with --dependencies")
    _, deps = api.check()
    compiler = runpy.run_path(str(ROOT / "tools/builder.py"))
    with tempfile.TemporaryDirectory(prefix="fvs-offline-") as temp:
        builder = Path(temp) / "Build.exe"
        compiler["compile_builder"](args.cache, builder)
        items = sources(deps, builder)
        if args.verify:
            verify(api.external(args.verify), items)
        else:
            pack(args.out, deps, args.dependencies, items, builder)


if __name__ == "__main__":
    main()
