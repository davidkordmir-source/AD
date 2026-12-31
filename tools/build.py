"""Build Fast Viewshed Studio Ultra from the public source snapshot.

Python 3.11+, standard library. No previous installation, issuer secret or user data
is used. Only 'download' uses the network. 'setup' requires the original *public*
verification resources and never runs an install or the licensed application.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import runpy
import stat
import struct
import subprocess
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "packaging/windows"
VERSION = "3.7.4"
BASE = "8820f15df5355231181696bde7d5482d67c0d2f9"
RUNTIME = "84a3990ce3075c79a257f829defda063a23338bc57ceca78641c53ad45f39b38"
ARCHIVE = "29cdb0a64ae4322dbfd233262e94903d32d243cc6d3959754d57146a40838628"
DEP_LOCK = "dependencies/windows-x64.json"
NAME = "FastViewshed-Setup.exe"
PROTECTED = ("licensing.py", "desktop_customization.py")
CHUNK = 1024 * 1024


def need(ok, why):
    if not ok:
        raise ValueError(why)


def filehash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(value, out, ensure_ascii=False, indent=2, sort_keys=True)
        out.write("\n")


def safe(name):
    p = PurePosixPath(name)
    need(name and not p.is_absolute() and p.as_posix() == name and ".." not in p.parts
         and "\\" not in name and ":" not in name and not any(c in name for c in "\r\n\0")
         and not any(part.endswith((".", " ")) for part in p.parts), "Invalid relative path")
    return name


def external(path):
    p = path.expanduser().resolve()
    need(not p.is_relative_to(ROOT), "Keep build inputs and outputs outside the source checkout")
    return p


def match(path, ref):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size == ref["size"]
         and filehash(path) == ref["sha256"], "Size or SHA-256 mismatch: " + path.name)


def check():
    need(sys.version_info >= (3, 11), "Use Python 3.11 or newer")
    manifest = read(ROOT / "MANIFEST.json")
    need(manifest["version"] == VERSION and manifest["base_commit"] == BASE, "Wrong version")
    files = manifest["files"]
    seen = set()
    for name, ref in files.items():
        file = ROOT / safe(name)
        need(file.resolve() == file and name.casefold() not in seen, "Link or name conflict")
        seen.add(name.casefold())
        match(file, ref)
    app = {n[4:]: ref for n, ref in files.items() if n.startswith("app/")}
    need(len(app) == 29 and "assets/admin_default.json" not in app, "Unexpected program inventory")
    info = read(ROOT / "app/BUILD.json")
    need(info["version"] == VERSION and info["base"] == BASE and info["licensing_required"] is True
         and info["startup"] == "studio-3.7.4", "Wrong application metadata")
    need((ROOT / "app/VERSION.txt").read_text().strip() == VERSION, "Wrong version file")
    launcher = (WIN / "FastViewshedLauncher.cs").read_text(encoding="utf-8")
    for name, ref in app.items():
        pin = '{"' + name + '","' + ref["sha256"] + '"}'
        need(launcher.count(pin) == 1, "Launcher startup pin differs: " + name)
    modules = {Path(name).stem for name in app if name.endswith(".py") and "/" not in name}
    allowed = modules | set(sys.stdlib_module_names) | {"numpy", "PySide6", "osgeo"}
    for name in app:
        if not name.endswith(".py"):
            continue
        raw = (ROOT / "app" / name).read_bytes()
        compile(raw, name, "exec")
        for node in ast.walk(ast.parse(raw, filename=name)):
            if isinstance(node, ast.Import):
                names = [v.name for v in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for mod in names:
                need(mod.split(".")[0] in allowed, "Unlisted dependency in " + name)
    for name, flag in zip(PROTECTED, ("LICENSING_REQUIRED", "REQUIRE_EMBEDDED_LOGO")):
        tree = ast.parse((ROOT / "app" / name).read_bytes())
        flags = [x.value for x in tree.body if isinstance(x, ast.Assign)
                 and any(isinstance(t, ast.Name) and t.id == flag for t in x.targets)]
        need(len(flags) == 1 and ast.literal_eval(flags[0]) is True, "Distribution flag must remain enabled")
    dep = read(ROOT / DEP_LOCK)
    need(dep["version"] == VERSION and dep["source"]["sha256"] == ARCHIVE
         and dep["source"]["asset_id"] == 976183872 and dep["source"]["bytes"] == 577444502
         and dep["source"]["prefix"] == "FVS-Studio/Dependencies/",
         "Unexpected dependency source")
    lock = dep["files"]
    for n in lock:
        safe(n)
        need(n == "runtime_win64.zip" or n.startswith(("assets/", "THIRD_PARTY_LICENSES/")),
             "Unexpected external dependency")
    need("assets/admin_default.json" not in lock and len(lock) == 116 and not {"assets/aircraft.ico", "assets/aircraft.png"}.intersection(lock)
         and len(set(x.casefold() for x in lock)) == len(lock)
         and lock["runtime_win64.zip"]["sha256"] == RUNTIME, "Unexpected dependency list")
    runtime = read(ROOT / "app/RUNTIME_MANIFEST.json")
    need(runtime["sha256"] == RUNTIME and runtime["dependencies"] == read(ROOT / "app/DEPENDENCIES.json"),
         "Runtime and package lists differ")
    print("PASS source manifest, version, syntax, imports, distribution flags and dependency locks")
    return app, dep


def transfer(src, dst, expected):
    h = hashlib.sha256()
    remaining = expected["size"]
    with dst.open("xb") as target:
        while remaining:
            chunk = src.read(min(CHUNK, remaining))
            need(chunk, "Truncated dependency: " + dst.name)
            remaining -= len(chunk)
            h.update(chunk)
            target.write(chunk)
        need(not src.read(1), "Unexpected extra bytes")
    need(h.hexdigest() == expected["sha256"], "Wrong digest for " + dst.name)


def download(source, destination):
    target = external(destination)
    need(not target.exists(), "Choose a new archive file")
    url = source["url"]
    need(url == "https://github.com/davidkordmir-source/AD/releases/download/v3.7.3/FastViewshed-Studio-Ultra-3.7.3-Windows-x64.zip",
         "Unexpected download location")
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".partial")
    with urllib.request.urlopen(url, timeout=180) as response:
        need(response.geturl().startswith("https://"), "HTTPS required")
        transfer(response, temp, {"size": source["bytes"], "sha256": ARCHIVE})
    need(not target.exists(), "Destination already exists")
    temp.rename(target)
    print("PASS official archive SHA-256, no archived program was executed")


def unpack_dependencies(dep, target, path):
    pin = dep["source"]
    path = external(path)
    # A verified offline cache can be generated separately. Only pinned files are read.
    if path.is_dir():
        for n, ref in dep["files"].items():
            incoming = path / n
            need(incoming.resolve() == incoming and incoming.is_file(), "Missing or linked item: " + n)
            output = target / n
            output.parent.mkdir(exist_ok=True, parents=True)
            with incoming.open("rb") as stream:
                transfer(stream, output, ref)
        return
    match(path, {"sha256": ARCHIVE, "size": pin["bytes"]})
    with zipfile.ZipFile(path) as z:
        names = Counter(z.namelist())
        for n, ref in dep["files"].items():
            source = pin["prefix"] + n
            need(names[source] == 1, "Absent or ambiguous dependency: " + n)
            info = z.getinfo(source)
            need(info.file_size == ref["size"] and not stat.S_ISLNK(info.external_attr >> 16),
                 "Invalid dependency: " + n)
            output = target / n
            output.parent.mkdir(exist_ok=True, parents=True)
            with z.open(info) as stream:
                transfer(stream, output, ref)


def verify_runtime(path):
    need(filehash(path) == RUNTIME, "Runtime identity mismatch")
    with zipfile.ZipFile(path) as archive:
        items = archive.infolist()
        need(len(items) == 22844 and sum(x.file_size for x in items) == 1715497927,
             "Unexpected runtime inventory")
        seen = set()
        for item in items:
            name = safe(item.filename.rstrip("/")).casefold()
            need(name not in seen and not stat.S_ISLNK(item.external_attr >> 16), "Unsafe runtime path")
            seen.add(name)
        for name in ("python.exe", "pythonw.exe", "python312.dll", "Library/bin/Qt6Core.dll",
                     "Library/lib/qt6/plugins/platforms/qwindows.dll"):
            with archive.open(name) as f:
                header = f.read(4096)
            pos = struct.unpack_from("<I", header, 60)[0]
            need(header[:2] == b"MZ" and header[pos:pos+6] == b"PE\x00\x00\x64\x86", "Expected AMD64")
        need(archive.testzip() is None, "Damaged runtime ZIP")
    print("PASS all 22,844 bundled runtime entries and AMD64 headers")


def make_archive(target, files):
    archive_path = target / "Payload.zip"
    with zipfile.ZipFile(archive_path, "x") as z:
        for name, ref in sorted(files.items()):
            f = target / "Payload" / name
            match(f, ref)
            info = zipfile.ZipInfo(name, (2026, 12, 29, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED if name.endswith(".zip") else zipfile.ZIP_DEFLATED
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            with f.open("rb") as src, z.open(info, "w") as dst:
                shutil.copyfileobj(src, dst, CHUNK)
    with zipfile.ZipFile(archive_path) as z:
        need(z.namelist() == sorted(files), "Unexpected ZIP inventory")
        for name, ref in files.items():
            with z.open(name) as f:
                need(hashlib.file_digest(f, "sha256").hexdigest() == ref["sha256"], "Damaged file: " + name)
    return archive_path


def prepare(out, dependency, app, dep):
    out = external(out)
    need(not out.exists(), "Use a fresh output directory")
    folder = out / "Payload"
    folder.mkdir(parents=True, exist_ok=False)
    for n, ref in app.items():
        source = ROOT / "app" / n
        dest = folder / n
        dest.parent.mkdir(exist_ok=True, parents=True)
        with source.open("rb") as stream:
            transfer(stream, dest, ref)
    unpack_dependencies(dep, folder, dependency)
    verify_runtime(folder / "runtime_win64.zip")
    # The old file name is retained for Qt compatibility. Artwork is compiled from source.
    icon = folder / "assets/aircraft.ico"
    mark = runpy.run_path(str(ROOT / "tools/topography.py"))
    with icon.open("xb") as target:
        target.write(mark["icon"]())
    png = icon.with_suffix(".png")
    with png.open("xb") as target:
        target.write(mark["png"](256, 256, mark["pixels"](256)))
    need(filehash(icon) == "c8c31cc3d76a6d8bb493a86154092a1e3d8c677e0e2ce51521eb822a8387cf94", "Terrain artwork differs from the pinned source")
    inventory = {**app, **dep["files"]}
    for f in (icon, png):
        inventory["assets/" + f.name] = {"size": f.stat().st_size, "sha256": filehash(f)}
    need(len(inventory) == 147, "Duplicate or missing package input")
    body = make_archive(out, inventory)
    write(out / "inventory.json", {"version": VERSION, "files": inventory, "payload_sha256": filehash(body)})
    print("PASS 147 verified public payload files. This stage contains no issuer resources.")
    return out


def host():
    need(os.name == "nt" and struct.calcsize("P") == 8, "Run the Windows build with x64 Python")
    csc = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    need(csc.is_file(), "Missing Windows .NET Framework x64 C# compiler")
    return csc


def run(cmd, cwd):
    # CREATE_NO_WINDOW otherwise discards compiler and test diagnostics on Windows.
    result = subprocess.run([str(x) for x in cmd], cwd=cwd, creationflags=subprocess.CREATE_NO_WINDOW,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.stdout:
        print(result.stdout.decode("utf-8", errors="replace").strip(), flush=True)
    result.check_returncode()


def compile_cs(directory, name, files, options=(), gui=False):
    cmd = [host(), "/nologo", "/platform:x64", "/optimize+", "/warnaserror+", "/codepage:65001",
           "/target:" + ("winexe" if gui else "exe"), "/out:" + name]
    for library in ("System", "System.Core", "System.Windows.Forms", "System.Drawing",
                    "System.IO.Compression", "System.Web.Extensions"):
        cmd.append("/reference:" + library + ".dll")
    run([*cmd, *options, *[WIN / f for f in files]], directory)
    return directory / name


def public_tools(out):
    work = out / "Tools"
    work.mkdir()
    icon = out / "Payload/assets/aircraft.ico"
    compile_cs(work, "ExportResources.exe", ["Common.cs", "Branding.cs", "ExportResources.cs"])
    compile_cs(work, "Maintenance.exe", ["Common.cs", "Inventory.cs", "Platform.cs", "Upgrade.cs", "Branding.cs", "ShellIdentity.cs", "Maintenance.cs"],
               ["/win32icon:" + str(icon)], gui=True)
    print("PASS Windows x64 resource and maintenance tools built without issuer inputs")
    return work


def setup(out, work, public_args):
    icon = out / "Payload/assets/aircraft.ico"
    resource = work / "ExportResources.exe"
    print("FVS resource", flush=True)
    run([resource, public_args[0], icon, work / "Launcher.res", *public_args[1:]], work)
    print("FVS launcher", flush=True)
    launcher = compile_cs(work, "FastViewshed.exe", ["FastViewshedLauncher.cs"],
                          ["/win32res:Launcher.res"], gui=True)
    run([resource, "verify", launcher, icon], work)
    # /resource uses a comma separator. No user-selected folder is placed in
    # that option. The compiler resolves these paths in its own work directory.
    manager = work / "Manage.ps1"
    manager_ref = read(ROOT / "MANIFEST.json")["files"]["packaging/windows/Manage.ps1"]
    with (WIN / "Manage.ps1").open("rb") as stream:
        transfer(stream, manager, manager_ref)
    embedded = {"Payload": out / "Payload.zip", "Launcher": launcher,
                "Maintenance": work / "Maintenance.exe", "Manager": manager}
    inputs = {**embedded, "License": out / "Payload/licensing.py",
              "Brand": out / "Payload/desktop_customization.py", "Gui": out / "Payload/FastViewshed_GUI.py",
              "Ui": out / "Payload/professional_ui.py"}
    lines = ["namespace Studio { internal static class Pins {"]
    for name, file in inputs.items():
        lines.append('public const string ' + name + ' = "' + filehash(file) + '";')
    lines.append("} }")
    pins = work / "Pins.cs"
    pins.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    options = ["/win32icon:" + str(icon)]
    options.extend("/resource:" + os.path.relpath(path, work) + "," + name for name, path in embedded.items())
    print("FVS installer", flush=True)
    exe = compile_cs(work, NAME, ["Common.cs", "Platform.cs", "Upgrade.cs", "Branding.cs", "ShellIdentity.cs", "Inventory.cs", "Wizard.cs", "Setup.cs", pins],
                     options, gui=True)
    print("FVS verification", flush=True)
    run([exe, "--verify"], work)
    package = out / "Customer"
    package.mkdir()
    install = package / NAME
    checksum = filehash(exe)
    with exe.open("rb") as src:
        transfer(src, install, {"size": exe.stat().st_size, "sha256": checksum})
    print("FVS output", flush=True)
    run([install, "--verify"], package)
    with (package / (NAME + ".sha256")).open("xb") as f:
        f.write((checksum + "  " + NAME + "\r\n").encode("ascii"))
    print("PASS customer copy verified. No installation or activation was performed.")
    print("SHA-256", checksum)


def require_public_inputs(cli):
    if cli.launcher:
        need(not cli.public_key, "Select only one public identity source")
        path = external(cli.launcher)
        need(path.name.lower() == "fastviewshed.exe" and path.is_file(), "Use an approved FastViewshed.exe")
        if cli.logo:
            logo = external(cli.logo)
            need(logo.suffix.lower() == ".png" and logo.is_file(), "Choose a PNG for the startup screen")
            return ["launcher-logo", path, logo]
        return ["launcher", path]
    need(cli.public_key and cli.logo, "The original public_key.json and a PNG are required")
    key = external(cli.public_key)
    logo = external(cli.logo)
    need(key.name.lower() == "public_key.json" and logo.suffix.lower() == ".png"
         and key.is_file() and logo.is_file(), "Missing public inputs")
    return ["public", logo, key]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("check", help="Verify the committed source and license distribution flags")
    get = sub.add_parser("download", help="Fetch the pinned public archive over HTTPS")
    get.add_argument("--to", type=Path, required=True)
    for mode in ("prepare", "setup"):
        p = sub.add_parser(mode)
        p.add_argument("--dependencies", required=True, type=Path, help="Official ZIP or verified offline cache")
        p.add_argument("--out", required=True, type=Path, help="New directory outside the checkout")
        if mode == "setup":
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument("--launcher", type=Path)
            group.add_argument("--public-key", type=Path)
            p.add_argument("--logo", type=Path)
    args = parser.parse_args()
    app, dep = check()
    if args.action == "check":
        return
    if args.action == "download":
        download(dep["source"], args.to)
        return
    if args.action == "setup":
        host()
        public_args = require_public_inputs(args)
    out = prepare(args.out, args.dependencies, app, dep)
    if os.name == "nt":
        work = public_tools(out)
        if args.action == "setup":
            setup(out, work, public_args)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        print("FVS child-error", flush=True)
        sys.exit("Build step failed, exit code " + str(exc.returncode))
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as exc:
        if isinstance(exc, OSError):
            print("FVS io-" + str(getattr(exc, "winerror", 0) or 0), flush=True)
        else:
            print("FVS data-error", flush=True)
        sys.exit("Build stopped: " + str(exc))
