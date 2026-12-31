"""Synthetic QGraphicsView input only. Requires an absolute path to the program directory."""
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

if not __debug__ or len(sys.argv) not in (2, 3) or not Path(sys.argv[1]).is_absolute():
    raise SystemExit('Enable assertions and supply an absolute application directory.')
program = Path(sys.argv[1]).resolve(strict=True)
out = Path(sys.argv[2]).resolve() if len(sys.argv) == 3 else None
native = (os.name == 'nt' and os.getenv('HOSTED') == 'github-hosted'
          and os.getenv('GITHUB_ACTIONS') == 'true' and os.getenv('RUNNER_OS') == 'Windows')
backend = 'windows' if native else 'offscreen'
os.environ.update(QT_QPA_PLATFORM=backend, PROJ_NETWORK='OFF')
sys.path.insert(0, str(program))

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
import studio_language as display
import studio_splash

Qt = C.Qt
Press, Move, Release = C.QEvent.MouseButtonPress, C.QEvent.MouseMove, C.QEvent.MouseButtonRelease


def wait(ms):
    loop = C.QEventLoop()
    C.QTimer.singleShot(ms, loop.quit)
    loop.exec()


class Canvas(W.QGraphicsView):
    def __init__(self):
        super().__init__()
        self.setScene(W.QGraphicsScene(0, 0, 6000, 4000, self))
        self.setLayoutDirection(Qt.LeftToRight)
        self.setDragMode(W.QGraphicsView.ScrollHandDrag)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.resize(440, 248)
        self.glide = display.HandGlide(self)
        self.finished = []
        self.started = None
        self.show()
        wait(35)
        self.centerOn(3000, 2000)

    def mousePressEvent(self, event):
        self.glide.stop()
        super().mousePressEvent(event)
        self.glide.press(event)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self.glide.sample(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.released = time.monotonic()
        self.started = self.glide.release(event, self.complete)
        if not self.started:
            self.complete()

    def wheelEvent(self, event):
        self.glide.stop()
        super().wheelEvent(event)

    def complete(self):
        self.finished.append(time.monotonic())

    def position(self):
        return self.horizontalScrollBar().value(), self.verticalScrollBar().value()

    def mouse(self, kind, point, modifier=Qt.NoModifier):
        button = Qt.NoButton if kind == Move else Qt.LeftButton
        buttons = Qt.NoButton if kind == Release else Qt.LeftButton
        event = G.QMouseEvent(kind, C.QPointF(point), C.QPointF(self.viewport().mapToGlobal(point)),
                              button, buttons, modifier)
        W.QApplication.sendEvent(self.viewport(), event)

    def drag(self, step=(24, 8), modifier=Qt.NoModifier, pause=0, grab=None, paced=False):
        assert not self.glide.active()
        self.finished.clear()
        self.started = None
        p = self.viewport().rect().center()
        self.mouse(Press, p, modifier)
        if grab is not None:
            assert self.scene().mouseGrabberItem() is grab
        start = time.monotonic()
        anchor = C.QPoint(p)
        for _ in range(4):
            wait(21)
            if paced:
                # Same nominal input velocity at different Windows timer resolutions.
                p = anchor - C.QPoint(round(800 * (time.monotonic()-start)), 0)
            else:
                p += C.QPoint(*step)
            self.mouse(Move, p, modifier)
        if pause:
            wait(pause)
        self.mouse(Release, p, modifier)
        assert self.started is not None

    def stationary(self):
        assert not self.started and not self.glide.active()
        before = self.position()
        wait(48)
        assert self.position() == before and len(self.finished) == 1

    def settle(self, direction):
        assert self.started and self.glide.active() and not self.finished
        at_release = self.position()
        samples = [[at_release[0]], [at_release[1]]]
        horizontal, vertical = self.horizontalScrollBar(), self.verticalScrollBar()
        handle_x = horizontal.valueChanged.connect(samples[0].append)
        handle_y = vertical.valueChanged.connect(samples[1].append)
        try:
            while self.glide.active() and time.monotonic() - self.released < 1.75:
                wait(12)
        finally:
            C.QObject.disconnect(handle_x)
            C.QObject.disconnect(handle_y)
        assert not self.glide.active() and len(self.finished) == 1
        duration = self.finished[0] - self.released
        assert 0 < duration < 1.6, duration
        for values, sign in zip(samples, direction):
            if sign:
                assert sign * (values[-1] - values[0]) > 0
                assert all(sign * (b-a) >= 0 for a, b in zip(values, values[1:]))
            else:
                assert min(values) == max(values)
        return round(duration * 1000)


def evidence(view, out):
    """Capture only our own Qt viewport, with a disposable abstract track."""
    view.setFrameShape(W.QFrame.NoFrame)
    view.resize(440, 152)
    wait(30)
    view.centerOn(3000, 2000)
    origin = view.position()
    G.QFontDatabase.addApplicationFont(str(program / 'fonts' / 'Inter.ttf'))

    def font(size, weight=500):
        result = G.QFont('Inter')
        result.setPixelSize(size)
        result.setWeight(G.QFont.Weight(weight))
        return result

    # No map image, files or platform screens. Every marker moves with the view.
    strip = G.QPixmap(1280, 152)
    strip.fill(G.QColor('#152a39'))
    pen = G.QPainter(strip)
    pen.setRenderHint(G.QPainter.Antialiasing)
    pen.setPen(G.QColor('#355161'))
    for x in range(0, strip.width(), 20):
        for y in range(16, 152, 20):
            pen.drawPoint(x, y)
    pen.drawLine(0, 76, 1279, 76)
    pen.setFont(font(19, 600))
    for i in range(12):
        center = C.QPoint(40 + i*104, 76)
        color = G.QColor('#ffcc80' if i == 4 else '#54ded1')
        pen.setPen(Qt.NoPen)
        pen.setBrush(color)
        pen.drawEllipse(center, 28, 28)
        pen.setPen(G.QColor('#102333'))
        pen.drawText(C.QRect(center.x()-30, 46, 60, 60), Qt.AlignCenter, f'{i+1:02d}')
    pen.end()
    item = view.scene().addPixmap(strip)
    item.setAcceptedMouseButtons(Qt.NoButton)
    item.setPos(*origin)

    sheet = G.QImage(1384, 818, G.QImage.Format_RGB32)
    sheet.fill(G.QColor('#091723'))
    paint = G.QPainter(sheet)

    def text(x, y, value, size, color, weight=500):
        paint.setPen(G.QColor(color))
        paint.setFont(font(size, weight))
        paint.drawText(x, y, value)

    text(22, 38, 'Fast Viewshed    /    3.7.5', 20, '#64dfd4', 600)
    text(22, 75, 'Hand scrolling after release', 28, '#f5f9fd', 600)
    text(1030, 73, 'Qt canvas     /     synthetic input', 18, '#9bb4c6')
    for col, label in enumerate(('Release', 'In motion', 'Stopped')):
        text(20+col*452, 116, label, 17, '#a7c3d6')

    def sample():
        view.centerOn(3000, 2000)
        # Initialize backing-store and font caches before measuring a short drag.
        assert not view.viewport().grab().isNull()
        view.drag(paced=True)
        assert view.started and view.glide.active()
        frames = []
        ticks = [view.released]

        def capture():
            frames.append((round((time.monotonic()-view.released)*1000),
                           view.position()[0], view.viewport().grab().toImage()))

        def tick():
            ticks.append(time.monotonic())
            if len(frames) == 1 and view.glide.active() and view.glide.elapsed >= 80:
                capture()

        # Capture during an actual animation pulse. A separate fixed sleep can
        # miss the middle frame when a loaded runner temporarily stalls.
        handle = view.glide.timer.timeout.connect(tick)
        try:
            capture()
            while view.glide.active() and time.monotonic() - view.released < 2.:
                wait(10)
        finally:
            C.QObject.disconnect(handle)
        assert not view.glide.active() and len(view.finished) == 1
        capture()
        elapsed = round((view.finished[0] - view.released)*1000)
        gap = max((b-a for a, b in zip(ticks, ticks[1:])), default=0.) * 1000
        return frames, elapsed, gap

    results = []
    try:
        for i, level in enumerate(('gentle', 'balanced', 'strong')):
            view.glide.level = level
            frames, elapsed, gap = sample()
            if gap > 95 and view.glide.elapsed < view.glide.duration:
                # The UI intentionally cancels a coast on a long frame. A cancelled
                # gesture is not a measurement. Start one new real gesture.
                print('Interrupted', level, 'after Qt frame gap in ms', round(gap))
                frames, elapsed, gap = sample()
            assert len(frames) == 3 and view.glide.elapsed >= view.glide.duration, (
                level, 'frame count', len(frames), 'elapsed', elapsed, 'longest Qt gap', gap)
            travel = frames[-1][1]-frames[0][1]
            results.append(travel)
            print('PASS synthetic Qt viewport', level, 'ms', elapsed, 'logical pixels', travel)
            assert all(a[1] < b[1] and a[2] != b[2] for a, b in zip(frames, frames[1:]))
            y = 137 + i*226
            for col, (ms, position, image) in enumerate(frames):
                x = 20 + col*452
                paint.drawImage(C.QRect(x, y, 440, 152), image)
                title = level.title() if not col else '+' + str(position-frames[0][1]) + ' px'
                text(x, y+182, title, 19, '#ffcc80' if not col else '#d7e6ef', 600)
                text(x+340, y+182, f'{ms:>4} ms', 16, '#a7c3d6')
        assert 0 < results[0] < results[1] < results[2], results
    finally:
        paint.end()
        view.scene().removeItem(item)
        view.glide.level = 'balanced'
    if out:
        out.mkdir(parents=True, exist_ok=True)
        assert sheet.save(str(out / 'Pan.png'))


def preferences():
    for value, expected in (('off', 'off'), ('on', 'balanced'), ('unknown', 'balanced'),
                            ('gentle', 'gentle'), ('strong', 'strong'), ('balanced', 'balanced')):
        assert display._write('glide', value)
        trial = Canvas()
        try:
            assert trial.glide.level == expected and trial.glide.enabled == (expected != 'off')
            assert display._read('glide') == value
        finally:
            trial.close()
    print('PASS old on/off, invalid fallback and level reload')


def run(view):
    assert view.glide.enabled
    start = view.position()
    view.drag()
    assert all(a < b for a, b in zip(view.position(), start))
    elapsed = view.settle((-1, -1))
    view.drag(step=(-24, -8))
    reverse = view.settle((1, 1))
    print('PASS native hand drag, forward and reverse glide without overshoot, ms', elapsed, reverse)

    for action in ('press', 'wheel', 'drag', 'disable', 'key'):
        view.drag()
        assert view.started and view.glide.active()
        p = view.viewport().rect().center()
        if action in ('press', 'drag'):
            view.mouse(Press, p)
            if action == 'drag':
                assert not view.glide.active()
                start = view.position()
                p -= C.QPoint(20, 6)
                view.mouse(Move, p)
                assert view.position() != start
        elif action == 'disable':
            with patch.object(studio_splash, 'reduced_motion', return_value=True):
                wait(48)
        elif action == 'key':
            W.QApplication.sendEvent(view, G.QKeyEvent(C.QEvent.KeyPress, Qt.Key_Shift, Qt.ShiftModifier))
        else:
            wheel = G.QWheelEvent(C.QPointF(p), C.QPointF(view.viewport().mapToGlobal(p)),
                                  C.QPoint(), C.QPoint(0, 120), Qt.NoButton, Qt.NoModifier,
                                  Qt.NoScrollPhase, False)
            W.QApplication.sendEvent(view.viewport(), wheel)
        assert not view.glide.active() and len(view.finished) == 1, action
        stopped = view.position()
        wait(65)
        assert view.position() == stopped and len(view.finished) == 1
        if action in ('press', 'drag'):
            view.mouse(Release, p)
            assert not view.glide.active()
    print('PASS press, new drag, wheel, key and reduced motion interrupt coast once')
    with patch.object(display, 'low_power', return_value=True):
        view.drag()
        assert view.glide.timer.interval() == 32
        view.settle((-1, -1))
    print('PASS reduced frequency mode preserves motion')
    evidence(view, out)

    bar = view.horizontalScrollBar()
    for edge, step in ((bar.minimum(), 24), (bar.maximum(), -24)):
        bar.setValue(edge + (1 if step > 0 else -1) * (4 * abs(step) + 12))
        view.drag(step=(step, 0))
        assert abs(bar.value() - edge) == 12
        view.settle((-1 if step > 0 else 1, 0))
        assert bar.value() == edge
        view.drag(step=(step, 0))
        view.stationary()
        assert bar.value() == edge
    view.centerOn(3000, 2000)
    print('PASS clamp and stop at both edges')

    for options in (dict(step=(1, 0)), dict(pause=120), dict(modifier=Qt.ControlModifier)):
        view.drag(**options)
        view.stationary()
    view.glide.level = 'off'
    start = view.position()
    view.drag()
    view.stationary()
    assert view.position() != start
    view.glide.level = 'balanced'
    for mode in (W.QGraphicsView.NoDrag, W.QGraphicsView.RubberBandDrag):
        view.setDragMode(mode)
        view.drag()
        view.stationary()
    view.setDragMode(W.QGraphicsView.ScrollHandDrag)
    item = view.scene().addRect(-40, -40, 80, 80)
    item.setFlag(W.QGraphicsItem.ItemIsMovable)
    item.setPos(view.mapToScene(view.viewport().rect().center()))
    before = item.pos()
    view.drag(grab=item)
    view.stationary()
    assert item.pos() != before
    print('PASS slow, stale, modified, disabled, non-hand modes and grabbed item')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='fvs-pan-') as local, patch.dict(os.environ, LOCALAPPDATA=local):
        app = W.QApplication([])
        app.setQuitOnLastWindowClosed(False)
        assert app.platformName() == backend
        with patch.dict(os.environ, FAST_VIEWSHED_REDUCE_MOTION='0'), \
                patch.object(studio_splash, 'reduced_motion', return_value=False):
            canvas = Canvas()
            try:
                run(canvas)
                preferences()
            finally:
                canvas.glide.stop()
                canvas.close()
        with patch.dict(os.environ, FAST_VIEWSHED_REDUCE_MOTION='1'):
            assert studio_splash.reduced_motion()
            reduced = Canvas()
            try:
                before = reduced.position()
                reduced.drag()
                reduced.stationary()
                assert reduced.position() != before
            finally:
                reduced.glide.stop()
                reduced.close()
        print('PASS reduced motion preserves hand drag', backend)
        assert 'osgeo' not in sys.modules and 'FastViewshed_GUI' not in sys.modules
