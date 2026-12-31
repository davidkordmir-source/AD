"""Native synthetic window captures on Windows CI. No application or customer imports."""
import hashlib
import os
from pathlib import Path
import runpy
import sys
import time

native = (os.name == 'nt' and os.getenv('HOSTED') == 'github-hosted'
          and os.getenv('GITHUB_ACTIONS') == 'true' and os.getenv('RUNNER_OS') == 'Windows')
os.environ.update(QT_QPA_PLATFORM='windows' if native else 'offscreen', PROJ_NETWORK='OFF')
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

root = Path(__file__).resolve().parents[2]
out, previous, program = (Path(arg).resolve() for arg in sys.argv[1:])
out.mkdir(parents=True, exist_ok=True)
app = W.QApplication([])
app.setQuitOnLastWindowClosed(False)
for font in ('Inter', 'Vazirmatn'):
    assert G.QFontDatabase.addApplicationFont(str(program/'fonts'/(font+'.ttf'))) >= 0
assert hashlib.sha256((previous/'app/studio_splash.py').read_bytes()).hexdigest() == 'ca59b9aecb89c236b0f0b834650b442a5d5b9ffce7359d888da0860620e7a3e1'
assert hashlib.sha256((previous/'tools/topography.py').read_bytes()).hexdigest() == '6ab878bfd0244b1aa030b1bf98408f552d1d325a0435f6992bfcc471ba1cada6'
assert (program/'studio_splash.py').read_bytes() == (root/'app/studio_splash.py').read_bytes()
Qt = C.Qt


def symbol():
    """An original, fictional owner logo. The same PNG goes to both versions."""
    img = G.QImage(768, 768, G.QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    q = G.QPainter(img)
    q.setRenderHint(G.QPainter.Antialiasing)
    q.scale(3, 3)
    q.setPen(Qt.NoPen)
    gradient = G.QLinearGradient(130, 4, 130, 240)
    gradient.setColorAt(0., G.QColor('#ffedac'))
    gradient.setColorAt(.68, G.QColor('#efae62'))
    gradient.setColorAt(1., G.QColor('#d87556'))
    q.setBrush(gradient)
    q.drawEllipse(C.QRectF(110, 7, 36, 36))
    for flip in (1, -1):
        q.save()
        q.translate(128, 0)
        q.scale(flip, 1)
        leaf = G.QPainterPath(C.QPointF(5, 207))
        leaf.cubicTo(2, 137, 36, 94, 87, 50)
        leaf.cubicTo(93, 132, 56, 151, 5, 207)
        q.drawPath(leaf)
        leaf = G.QPainterPath(C.QPointF(5, 224))
        leaf.cubicTo(40, 186, 74, 152, 121, 142)
        leaf.cubicTo(108, 199, 63, 204, 5, 224)
        q.drawPath(leaf)
        leaf = G.QPainterPath(C.QPointF(5, 237))
        leaf.quadTo(58, 218, 91, 215)
        leaf.quadTo(49, 257, 5, 237)
        q.drawPath(leaf)
        q.restore()
    path = G.QPainterPath(C.QPointF(128, 56))
    path.cubicTo(94, 86, 115, 104, 128, 143)
    path.cubicTo(141, 104, 162, 86, 128, 56)
    q.drawPath(path)
    q.end()
    data = C.QByteArray()
    buf = C.QBuffer(data)
    assert buf.open(C.QIODevice.WriteOnly) and img.save(buf, 'PNG')
    buf.close()
    return G.QImage.fromData(data)


owner = symbol()
plate = G.QImage(1080, 716, G.QImage.Format_ARGB32)
plate.fill(G.QColor('#0f1c27'))
versions = (('3.7.3',previous,previous/'app'), ('3.7.4',root,program))
for version, source, application in versions:
    art = runpy.run_path(str(source/'tools/topography.py'))
    ico = art['icon']()
    icon = G.QImage.fromData(art['png'](256,256,art['pixels'](256)))
    # Render the native pixel sizes on both light and dark backgrounds.
    row = 0 if source == previous else 1
    painter = G.QPainter(plate)
    painter.setFont(G.QFont("Inter", 12))
    painter.setPen(G.QColor('#c1d9e3'))
    painter.drawText(24, 45+352*row, "Fast Viewshed  /  "+version)
    painter.fillRect(0, 68+352*row, 1120, 272, G.QColor('#edf3f7' if row == 0 else '#172a38'))
    x = 8
    for n in art['SIZES']:
        tile = G.QImage.fromData(art['png'](n,n,art['pixels'](n)))
        assert tile.size() == C.QSize(n,n) and not tile.pixelColor(0,0).alpha()
        width = max(72,n+24)
        painter.drawImage(x+(width-n)//2, 204+352*row-n//2, tile)
        x += width
    painter.end()
    opening = runpy.run_path(str(application/'studio_splash.py'))
    if source == root:
        if native:
            assert (program/'assets/aircraft.ico').read_bytes() == ico
            assert G.QImage(str(program/'assets/aircraft.png')) == icon
        assert icon.save(str(out/'Summit.png'))
        mark = G.QIcon(str(root/'design/Summit.ico'))
        assert sorted(sz.width() for sz in mark.availableSizes()) == list(art['SIZES'])
        app.setWindowIcon(mark)
        for bounds in ((-1920,-220,1920,1080), (1810,-980,800,520), (-640,40,640,360)):
            available = C.QRect(*bounds)
            rect = opening['fitted'](available)
            assert available.contains(rect) and (rect.center()-available.center()).manhattanLength() < 2
    for lang in ('fa','en'):
        view = opening['Opening'](owner,version,geometry=(0,0,820,456),icon=icon,language=lang,still=True)
        view.show()
        app.processEvents()
        assert view.isVisible() and not view.clock.isActive()
        shot = view.grab()
        assert shot.save(str(out/('Launch-'+version+'-'+lang+'.png')))
        view.finish(None)
        assert not view.isVisible()
        app.processEvents()

assert plate.save(str(out/'Icon-sizes.png'))
# Live animated handoff uses no application data or license state.
view = opening['Opening'](owner,version,icon=icon,language='en',still=False)
view.show()
app.processEvents()
assert view.clock.isActive()
first = view.grab().toImage()
view.epoch -= 1.3
assert first != view.grab().toImage()
main = W.QMainWindow()
main.showMaximized()
reduced = opening['reduced_motion']()
view.finish(main)
assert main.isVisible() and main.isMaximized() and not view.clock.isActive()
if native and not reduced:
    assert view.transition is not None and view.transition.duration() <= 180
deadline = time.monotonic() + 3
while time.monotonic() < deadline and any(w.isVisible() and w is not main for w in app.topLevelWidgets()):
    app.processEvents()
assert [w for w in app.topLevelWidgets() if w.isVisible()] == [main]
main.showNormal()
assert not main.isMaximized()
main.close()
assert 'osgeo' not in sys.modules and 'FastViewshed_GUI' not in sys.modules
print('PASS bilingual before/after, ten ICO frames, negative and compact monitor layouts, live handoff',
      app.platformName(), 'reduced' if reduced else 'animated')
