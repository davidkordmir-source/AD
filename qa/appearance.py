"""Isolated rendering test on Windows x64, with a synthetic install action."""
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
build = runpy.run_path(str(ROOT / "tools/build.py"))


def main():
    folder = build["external"](Path(sys.argv[1]))
    if len(str(folder)) > 36:
        raise ValueError("Use a short, new folder, for example C:\\FvsQA\\Views")
    folder.mkdir(parents=True)
    mark = folder / "Terrain.ico"
    mark.write_bytes(runpy.run_path(str(ROOT / "tools/topography.py"))["icon"]())
    files = ["Common.cs", "Inventory.cs", "Platform.cs", "Upgrade.cs", "Branding.cs", "ShellIdentity.cs", "Wizard.cs", ROOT / "qa/windows/WizardTests.cs"]
    exe = build["compile_cs"](folder, "WizardTests.exe", files, ["/win32icon:" + str(mark)])
    build["run"]([exe, folder], folder)


if __name__ == "__main__":
    main()
