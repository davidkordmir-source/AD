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
assert hashlib.sha256((previous/'app/studio_splash.py').read_bytes()).hexdigest() == 'd9cc27d7fc521f44dc584a9b4702a75fb272b1324e5d52785f756beb5ba5bf65'
assert hashlib.sha256((previous/'tools/topography.py').read_bytes()).hexdigest() == '627ad650d8d5a19896b1c1918c27fc4e5e2b416b4e0a6a274461883a31cdab20'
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
versions = (('3.7.4',previous,previous/'app'), ('3.7.5',root,program))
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
# Render the installed Qt window, never capture a desktop or other process.
from unittest.mock import patch
sys.path.insert(0, str(program))
import studio_splash as startup
import studio_language as display
assert (program/'studio_language.py').read_bytes() == (root/'app/studio_language.py').read_bytes()


class Backdrop(W.QMainWindow):
    """A deliberately plain test surface underneath the card, not an app screen."""
    first_paint = None

    def paintEvent(self, event):
        if self.first_paint is None and self.busy:
            time.sleep(.17)  # Only in QA. The previous 145 ms fade could expire here.
        p = G.QPainter(self)
        p.fillRect(self.rect(), G.QColor('#dce6ee'))
        p.setPen(G.QColor('#becfdd'))
        for x in range(0, self.width(), 52):
            p.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), 52):
            p.drawLine(0, y, self.width(), y)
        p.end()
        if self.first_paint is None:
            self.first_paint = now()


def now():
    return round(time.monotonic()*1000)


def sheet(language, surface, captured):
    # A contact sheet from native widget grabs. The final empty background is
    # the frame after the splash is gone. Alpha is read directly from Qt pixels.
    w, h = 410, 228
    img = G.QImage(2*w, 3*(h+36), G.QImage.Format_RGB32)
    img.fill(G.QColor('#15202b'))
    painter = G.QPainter(img)
    try:
        painter.setRenderHint(G.QPainter.SmoothPixmapTransform)
        painter.setPen(G.QColor('#cce8ee'))
        painter.setFont(startup.font(14, 500))
        for i, desired in enumerate((255, 211, 166, 100, 50, 0)):
            t, alpha, frame = captured[-1] if not desired else min(captured, key=lambda s: abs(s[1]-desired))
            x, y = (i%2)*w, (i//2)*(h+36)
            painter.drawText(x+15, y+23, f'{t:>3} ms    ·    alpha {alpha}/255')
            target = C.QRect(x, y+36, w, h)
            painter.drawImage(target, surface)
            if frame is not None:
                painter.drawImage(target, frame)
    finally:
        painter.end()
    assert img.save(str(out/('Fade-'+language+'.png')))


def measure(language, still):
    # Simulate both system settings even on Windows Server where animations
    # are normally suppressed. No machine setting is read or written here.
    main = Backdrop()
    main.busy = (language == 'en' and not still)
    preview = startup.Opening(owner, version, icon=icon, language=language)
    preview.show()
    app.processEvents()
    image = preview.grab().toImage()
    assert image.pixelColor(0, 0).alpha() == 0
    assert preview.clock.isActive() != still
    preview.epoch -= .75
    assert (image == preview.grab().toImage()) == still
    disposed, ready = [], []
    preview.destroyed.connect(lambda *_: disposed.append(now()))
    begin = now()
    display.reveal(main, preview)
    preview.when_retired(lambda: ready.append(now()))
    assert main.isVisible() and main.isMaximized() and not main.isFullScreen()
    assert not preview.clock.isActive()
    if still:
        assert preview.transition is None and preview.retired
    else:
        assert not preview.retired and preview.alpha == 1.
    samples = []
    last = None
    while not (disposed and ready and main.first_paint is not None) and now()-begin < 6000:
        app.processEvents()
        C.QCoreApplication.sendPostedEvents(None, C.QEvent.DeferredDelete)
        if not preview.retired and preview.alpha != last:
            last = preview.alpha
            assert last == 1. or main.first_paint is not None
            stamp = now()
            grab = preview.grab().toImage()
            # Read an opaque, flat interior away from text and the progress light.
            alpha = grab.pixelColor(round(grab.width()*.67), grab.height()//2).alpha()
            assert abs(alpha - round(last*255)) <= 3
            samples.append((stamp, alpha, grab))
        time.sleep(.003)
    assert len(disposed) == len(ready) == 1 and preview.retired
    assert [w for w in app.topLevelWidgets() if w.isVisible()] == [main]
    assert main.first_paint is not None
    if not still:
        assert disposed[0] >= main.first_paint + startup.EXIT_MS - 4
        assert ready[0] >= main.first_paint + startup.EXIT_MS - 4
        assert len(samples) >= 8 and samples[0][1] >= 250 and samples[-1][1] < 20
        assert all(b[1] <= a[1] for a, b in zip(samples, samples[1:]))
        assert any(105 < a < 150 for _, a, _ in samples)
        # The reference origin for the sheet is the first observed paint of
        # the synthetic window, excluding any time spent starting it.
        samples = [(max(0,t-main.first_paint), a, f) for t,a,f in samples]
        end = disposed[0]-main.first_paint
        samples.append((end, 0, None))
        sheet(language, main.grab().toImage(), samples)
        print('PASS native pixel fade', language, 'paint ms', main.first_paint-begin,
              'exit ms', end, 'frames', len(samples), 'alpha', [a for _,a,_ in samples])
    else:
        assert not samples
        print('PASS reduced motion closes immediately', language)
    main.showNormal()
    app.processEvents()
    assert not main.isMaximized()
    main.close()
    main.deleteLater()
    C.QCoreApplication.sendPostedEvents(None, C.QEvent.DeferredDelete)


def test_picker(lang):
    import tempfile
    from types import SimpleNamespace
    db = W.QDialogButtonBox
    owner_data = C.QByteArray()
    buffer = C.QBuffer(owner_data)
    assert buffer.open(C.QIODevice.WriteOnly) and owner.save(buffer, 'PNG')
    buffer.close()
    main = W.QMainWindow()
    main.preferences = SimpleNamespace(logo_locked=True, embedded_logo=bytes(owner_data))
    main.open_personalization = lambda: None
    main.setWindowIcon(mark)
    main.setCentralWidget(display.settings_button(main))
    main.show()
    app.processEvents()
    choice = 'gradient' if lang == 'fa' else 'fade'
    events = []

    def interact():
        dialog = app.activeModalWidget()
        try:
            assert isinstance(dialog, startup.SplashStudio)
            assert dialog.layoutDirection() == display.direction()
            assert dialog.styles.count() == 3
            views = []
            for index in range(dialog.styles.count()):
                dialog.styles.setCurrentIndex(index)
                views.append(dialog.preview.art.toImage())
            assert all(a != b for i,a in enumerate(views) for b in views[i+1:])
            dialog.styles.setCurrentIndex(dialog.styles.findData(choice))
            dialog.match.click()
            assert dialog.preview.accent is not None
            dialog.replay.click()
            assert dialog.preview.clock.isActive()
            assert dialog.preview.logo.size() == owner.size()
            assert app.windowIcon().cacheKey() == mark.cacheKey()
            assert dialog.grab().save(str(out/('SplashStudio-'+lang+'.png')))
            dialog.buttons.button(db.Save).click()
            assert dialog.result() == W.QDialog.Accepted and not dialog.preview.clock.isActive()
            events.append(True)
        except Exception as exc:
            events.append(exc)
            if dialog:
                dialog.reject()

    with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, LOCALAPPDATA=temp), \
            patch.object(display, '_language', lang), patch.object(startup, 'reduced_motion', return_value=False):
        assert display._write('startup', 'unknown/match')
        assert startup.selected_style() == ('contour', False)
        C.QTimer.singleShot(50, interact)
        main.startup_action.trigger()
        if events and isinstance(events[0], Exception):
            raise events[0]
        assert events == [True]
        assert display._location('startup').read_bytes() == (choice+'/match').encode()
        launch = startup.create_splash(main.preferences, None, version)
        assert launch.mode == choice and launch.accent == startup.matching_tint(owner)
        launch.finish(None)
        for cancel in (True, False):
            dialog = startup.SplashStudio(main, icon, owner)
            assert dialog.styles.currentData() == choice and dialog.match.isChecked()
            dialog.reset.click()
            assert dialog.styles.currentData() == 'contour' and not dialog.match.isChecked()
            dialog.buttons.button(db.Cancel if cancel else db.Save).click()
            assert startup.selected_style() == ((choice, True) if cancel else ('contour', False))
            dialog.deleteLater()
        with patch.object(display, 'low_power', return_value=True):
            launch = startup.create_splash(main.preferences, None, version)
            launch.show()
            assert launch.still and not launch.clock.isActive()
            launch.finish(None)
            dialog = startup.SplashStudio(main, icon, owner)
            dialog.show()
            assert not dialog.preview.clock.isActive() and not dialog.replay.isVisible()
            dialog.close()
            dialog.deleteLater()
    main.close()
    main.deleteLater()
    C.QCoreApplication.sendPostedEvents(None, C.QEvent.DeferredDelete)
    print('PASS Splash Studio menu, three presets, local accent, persistence, defaults and low power', lang)


app.setApplicationVersion(version)
with patch.object(display, '_low_power', False):
    for lang in ('fa','en'):
        for reduced in (True, False):
            with patch.object(startup, 'reduced_motion', return_value=reduced):
                measure(lang, reduced)
        test_picker(lang)
assert 'osgeo' not in sys.modules and 'FastViewshed_GUI' not in sys.modules
print('PASS bilingual before/after, ten ICO frames, negative and compact monitor layouts, live handoff',
      app.platformName(), 'animated and reduced')
