"""Visual packaging test. Use only the generic test badge and a separate program directory."""
import argparse
import os
from pathlib import Path
import sys
import tempfile

def sample_png():
 import struct,zlib
 def chunk(kind,block):
  return struct.pack('>I',len(block))+kind+block+struct.pack('>I',zlib.crc32(kind+block))
 def px(x,y):
  x=x/4;y=y/4
  if (x-40)**2+(y-40)**2>39**2:return bytes((0,0,0,0))
  if (x-40)**2+(y-40)**2>35**2:return bytes((255,178,0,255))
  if (17<=x<23 and 24<=y<56) or (17<=x<38 and 24<=y<30) or (17<=x<35 and 37<=y<43):return bytes((255,255,255,255))
  if 24<=y<56 and abs(abs(x-52)-(56-y)*.32)<3.55:return bytes((255,178,0,255))
  return bytes((106,23,171,255))
 b=b''.join(b'\0'+b''.join(px(x,y) for x in range(320)) for y in range(320))
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',320,320,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(b))+chunk(b'IEND',b'')


def capture(output):
    program = Path(sys.executable).resolve().parent.parent
    if sys.executable.lower().endswith("pythonw.exe") or not (program / "runtime_offline/.offline-ready.json").is_file():
        raise RuntimeError("Use the initialized temporary program runtime")
    os.environ.update(QT_QPA_PLATFORM="offscreen", FAST_VIEWSHED_REDUCE_MOTION="1", PROJ_NETWORK="OFF")
    sys.path.insert(0, str(program))
    from PySide6 import QtWidgets, QtGui
    from desktop_customization import Preferences, REQUIRE_EMBEDDED_LOGO
    from app_resources import launcher_resource
    from studio_splash import create_splash, WIDTH, HEIGHT
    import licensing
    if not REQUIRE_EMBEDDED_LOGO or not licensing.LICENSING_REQUIRED:
        raise RuntimeError("Distribution checks must stay enabled")
    app = QtWidgets.QApplication([])
    if app.platformName() != "offscreen":
        raise RuntimeError("Use an offscreen session")
    # The offscreen Qt backend may not discover the installed Windows fonts.
    for filename in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf", "tahoma.ttf", "tahomabd.ttf"):
        font = Path(os.environ["SystemRoot"]) / "Fonts" / filename
        if font.is_file():
            QtGui.QFontDatabase.addApplicationFont(str(font))
    image = QtGui.QImage.fromData(sample_png())
    embedded = QtGui.QImage.fromData(launcher_resource(101))
    # GDI+ may add an sRGB label. Check rendered RGBA values, including alpha, pixel by pixel.
    if embedded.isNull() or embedded.size() != image.size() or any(
        image.pixel(x, y) != embedded.pixel(x, y)
        for y in range(image.height()) for x in range(image.width())
    ):
        raise RuntimeError("The launcher must contain the synthetic test badge")
    with tempfile.TemporaryDirectory(prefix="fv-screen-") as d:
        pref = Preferences(folder=Path(d))
        if not pref.logo_locked or pref.embedded_logo != launcher_resource(101):
            raise RuntimeError("The startup preference did not use the embedded logo")
        splash = create_splash(pref, program / "assets/aircraft.png", "3.7.0")
        splash.resize(WIDTH, HEIGHT)
        splash.show()
        app.processEvents()
        rendered = splash.grab().toImage()
        ok = splash.isVisible() and not splash.logo.isNull() and not rendered.isNull()
        splash.close()
        if not ok:
            raise RuntimeError("Splash was not rendered")
        frame = rendered.scaled(WIDTH, HEIGHT)
        area = [frame.pixelColor(x, y).getRgb()[:3] for y in range(43, 129) for x in range(44, 130)]
        for expected in [(106, 23, 171), (255, 178, 0)]:
            if area.count(expected) < 250:
                raise RuntimeError("Expected test colors are missing in the rendered logo area")
        if output.exists() or output.suffix.lower() != ".png" or not rendered.save(str(output), "PNG"):
            raise RuntimeError("Choose a new PNG destination")
    print("PASS RCDATA 101, locked preference, real startup widget and two logo colors")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--make-logo", type=Path)
    choice.add_argument("--capture", type=Path)
    options = parser.parse_args()
    if options.make_logo:
        with options.make_logo.open("xb") as f:
            f.write(sample_png())
    else:
        capture(options.capture)
