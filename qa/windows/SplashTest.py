"""Validate the startup artwork with generated, non-personal test patterns only."""
import argparse
import os
from pathlib import Path
import sys
import time
import tempfile

os.environ.update(QT_QPA_PLATFORM="offscreen", FAST_VIEWSHED_REDUCE_MOTION="1", PROJ_NETWORK="OFF")
ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory", type=Path)
parser.add_argument("--program", type=Path, help="A disposable app directory with a test launcher")
parser.add_argument("--format", choices=("square", "wide", "tall"), default="square")
parser.add_argument("--art", type=Path, help="Directory containing the padded synthetic PNGs")
parser.add_argument("--preview", type=Path, help="Full-size preview from the owner window")
ns = parser.parse_args()
directory = ns.directory.resolve()
directory.mkdir(parents=True, exist_ok=True)
program = (ns.program or ROOT / "app").resolve()
sys.path.insert(0, str(program))
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from studio_splash import WIDTH, HEIGHT, Opening, logo_bounds, landscape, frame, create_splash, status_text
import licensing

app = W.QApplication([])
app.setQuitOnLastWindowClosed(False)
assert app.platformName() == "offscreen" and licensing.LICENSING_REQUIRED
if ns.program:
    from desktop_customization import Preferences, REQUIRE_EMBEDDED_LOGO
    from app_resources import launcher_resource
    assert REQUIRE_EMBEDDED_LOGO
    icon = G.QImage(str(program / "assets" / "aircraft.png"))
else:
    import runpy
    art = runpy.run_path(str(ROOT / "tools" / "topography.py"))
    icon = G.QImage.fromData(art["png"](128, 128, art["pixels"](128)))
assert not icon.isNull()
app.setWindowIcon(G.QIcon(G.QPixmap.fromImage(icon)))
for filename in ("Inter.ttf", "Vazirmatn.ttf"):
    path = program / "fonts" / filename
    if path.is_file():
        assert G.QFontDatabase.addApplicationFont(str(path)) >= 0
for name in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf", "tahoma.ttf", "tahomabd.ttf"):
    font = Path(os.environ.get("SystemRoot", str(directory))) / "Fonts" / name
    if font.is_file():
        G.QFontDatabase.addApplicationFont(str(font))


def save(img, name):
    p = directory / (name + ".png")
    if p.exists() or img.isNull() or not img.save(str(p), "PNG"):
        raise ValueError("Select a new output path")


def fixture(shape):
    w, h = {"square": (300, 300), "wide": (580, 174), "tall": (168, 396)}[shape]
    image = G.QImage(w, h, G.QImage.Format_ARGB32)
    image.fill(C.Qt.transparent)
    q = G.QPainter(image)
    q.setRenderHint(G.QPainter.Antialiasing)
    q.setPen(C.Qt.NoPen)
    q.setBrush(G.QColor("#feb43f"))
    q.drawRoundedRect(C.QRectF(0, 0, w, h), min(w, h)*.22, min(w, h)*.22)
    q.setBrush(G.QColor("#5833ac"))
    q.drawRoundedRect(C.QRectF(9, 9, w-18, h-18), min(w, h)*.20, min(w, h)*.20)
    f = G.QFont("Segoe UI")
    f.setBold(True)
    f.setPixelSize(int(min(h*.62, w*.49)))
    q.setFont(f)
    q.setPen(G.QColor("#ffffff"))
    q.drawText(image.rect(), C.Qt.AlignCenter, "FV")
    q.end()
    return image


def background(factor, image):
    size = C.QSize(round(WIDTH*factor), round(HEIGHT*factor))
    out = G.QImage(size, G.QImage.Format_ARGB32_Premultiplied)
    out.fill(C.Qt.transparent)
    out.setDevicePixelRatio(factor)
    painter = G.QPainter(out)
    landscape(painter, image, "3.7.5", icon)
    frame(painter, 0, True, False)
    painter.end()
    return out


def validate(image, result, shape, size):
    area = logo_bounds(image)
    assert max(area.width()/364, area.height()/206) > .9999
    assert abs(area.width()/area.height() - image.width()/image.height()) < .001
    assert area.top() >= 46 and area.bottom() <= 252 and area.right() <= 592
    # Read the rendered logo bounds, not just its input file dimensions.
    import numpy as np
    converted = result.convertToFormat(G.QImage.Format_RGBA8888)
    arr = np.frombuffer(converted.constBits(), dtype=np.uint8).reshape(result.height(), result.width(), 4)
    section = arr[:round(262*size), :round(616*size)]
    gold = ((section[:, :, 0] > 245) & (section[:, :, 1] > 165)
            & (section[:, :, 1] < 196) & (section[:, :, 2] < 89))
    purple = (section[:, :, 0] == 88) & (section[:, :, 1] == 51) & (section[:, :, 2] == 172)
    y, x = np.where(gold)
    assert x.size > 500 and purple.sum() > 500
    observed = ((x.max()-x.min()+1)/size, (y.max()-y.min()+1)/size)
    assert abs(observed[0]-area.width()) < 3 and abs(observed[1]-area.height()) < 3
    assert abs((x.max()+x.min()+1)/2/size - 410) < 2 and abs((y.max()+y.min()+1)/2/size - 149) < 2
    print("PASS", shape, round(100*size), "percent:", round(observed[0], 1), "x", round(observed[1], 1))


def startup_modes():
    # Reduced motion and continuous indeterminate feedback are distinct modes.
    messages, headers, footers = [], [], []
    for language, direction in (("fa", C.Qt.RightToLeft), ("en", C.Qt.LeftToRight)):
        logo = fixture("wide")
        widget = Opening(logo, "3.7.5", geometry=(0, 0, WIDTH, HEIGHT), icon=icon, language=language)
        widget.show()
        app.processEvents()
        assert widget.still and not widget.clock.isActive()
        assert widget.layoutDirection() == direction
        assert [w for w in app.topLevelWidgets() if w.isVisible()] == [widget]
        messages.append(widget.accessibleName())
        assert messages[-1] == status_text(language)
        shot = widget.grab().toImage().scaled(WIDTH, HEIGHT)
        assert sum(shot.pixelColor(x, y).green() > 155 for x in range(59, 107) for y in range(40, 88)) > 275
        assert shot.pixelColor(0, 0).alpha() == 0 and shot.pixelColor(819, 455).alpha() == 0
        assert 0 < shot.pixelColor(410, 429).alpha() < 190
        assert shot.pixelColor(410, 340).alpha() == 255
        assert shot.pixelColor(36, 20).alpha() < 140
        headers.append(shot.copy(0, 0, 820, 335))
        footers.append(shot.copy(190, 363, 440, 34))
        widget.fail()
        assert widget.accessibleName() == status_text(language, True) != messages[-1]
        assert not widget.clock.isActive()
        widget.finish(None)
        assert not widget.isVisible()
        app.processEvents()
    assert headers[0] == headers[1] and footers[0] != footers[1] and messages[0] != messages[1]
    widget = Opening(G.QImage(), "3.7.5", start=time.monotonic() - 2, still=False, icon=icon)
    widget.show()
    app.processEvents()
    assert widget.isVisible() and widget.clock.isActive()
    snapshot = widget.grab().toImage()
    first = widget.art.cacheKey()
    widget.epoch -= .75
    assert snapshot != widget.grab().toImage() and first == widget.art.cacheKey()
    widget.hide()
    assert not widget.clock.isActive()
    widget.show()
    assert widget.clock.isActive()
    widget.finish(None)
    assert not widget.isVisible()
    print("PASS fixed application mark, bilingual startup and errors, reduced motion, single window and immediate close")


startup_modes()
if not ns.program:
    save(background(2.0, G.QImage()), "PreviewBase")
    for shape in ("square", "wide", "tall"):
        original = fixture(shape)
        source = G.QImage(2200, 1860, G.QImage.Format_ARGB32)
        source.fill(C.Qt.transparent)
        q = G.QPainter(source)
        q.drawImage(917, 327, original)
        q.end()
        save(source, shape)
        for dpi in (1., 1.25, 1.5, 2.):
            result = background(dpi, original)
            validate(original, result, shape, dpi)
            save(result, shape+"-"+str(round(dpi*100)))
    empty = G.QImage(256, 256, G.QImage.Format_ARGB32)
    empty.fill(C.Qt.transparent)
    save(empty, "empty")
else:
    assert (program/"FastViewshed.exe").is_file()
    embedded = G.QImage.fromData(launcher_resource(101))
    expected = fixture(ns.format)
    if ns.art:
        import numpy as np
        source = G.QImage(str(ns.art / (ns.format + ".png"))).convertToFormat(G.QImage.Format_RGBA8888)
        assert source.size() == C.QSize(2200, 1860)
        pixels = np.frombuffer(source.constBits(), dtype=np.uint8).reshape(1860, 2200, 4)
        y, x = np.where(pixels[:, :, 3] != 0)
        clipped = source.copy(int(x.min()), int(y.min()), int(x.max()-x.min()+1), int(y.max()-y.min()+1))
        assert clipped.size() == expected.size()
        expected = clipped
    if ns.preview:
        preview = G.QImage(str(ns.preview))
        assert preview.size() == C.QSize(WIDTH, HEIGHT)
        validate(embedded, preview, ns.format, 1.)
        print("PASS matching owner preview and runtime logo bounds")
    assert embedded.size() == expected.size()
    for x in range(expected.width()):
        for y in range(expected.height()):
            if expected.pixelColor(x, y).alpha() == 255:
                assert embedded.pixel(x, y) == expected.pixel(x, y)
    with tempfile.TemporaryDirectory(prefix="fvs-splash-") as tmp:
        prefs = Preferences(folder=Path(tmp))
        assert prefs.logo_locked and prefs.embedded_logo == launcher_resource(101)
        widget = create_splash(prefs, program/"assets/aircraft.png", "3.7.5")
        widget.setFixedSize(WIDTH, HEIGHT)
        widget.show()
        app.processEvents()
        rendered = widget.grab().toImage()
        assert widget.isVisible() and not rendered.isNull()
        validate(widget.logo, rendered, ns.format, rendered.devicePixelRatio())
        save(rendered, "Startup-"+ns.format+"-"+str(round(100*rendered.devicePixelRatio())))
        widget.close()
        print("PASS real startup widget, actual launcher's resource 101, padded test PNG cropped")
