"""Installed runtime preflight. Does not read licenses or open an analysis."""
import json
import os
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parent


def main():
    if os.name != "nt" or struct.calcsize("P") != 8:
        raise RuntimeError("The installed application requires 64-bit Windows")
    if Path(sys.executable).resolve().parent != ROOT / "runtime_offline":
        raise RuntimeError("The bundled Python runtime must be used")
    os.environ["PROJ_NETWORK"] = "OFF"
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6 import QtGui
    import app_resources
    import desktop_customization
    import licensing
    import professional_ui
    import FastViewshed_GUI as gui

    if gui.APP_VERSION != "3.7.3" or not hasattr(professional_ui, "UltraStudio"):
        raise RuntimeError("Incorrect application payload")
    if not licensing.LICENSING_REQUIRED or not desktop_customization.REQUIRE_EMBEDDED_LOGO:
        raise RuntimeError("The application is not the licensed distribution")
    public = json.loads(app_resources.launcher_resource(102))
    if (public.get("product") != "FastViewshed" or public.get("algorithm") != "RSA3072-SHA256"
            or set(public) != {"version", "product", "algorithm", "modulus", "exponent"}):
        raise RuntimeError("The launcher is missing the expected public verification data")
    if QtGui.QImage.fromData(app_resources.launcher_resource(101)).isNull():
        raise RuntimeError("Missing or unreadable launcher branding")
    if json.loads((ROOT / "BUILD.json").read_bytes())["startup"] != "studio-3.7.3":
        raise RuntimeError("Incorrect startup version")
    from studio_splash import create_splash
    if not callable(create_splash):
        raise RuntimeError("Missing owner startup function")
    print("3.7.3 x64 offline package preflight passed. No license was activated.")


if __name__ == "__main__":
    main()
