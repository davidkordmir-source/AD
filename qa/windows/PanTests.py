"""Synthetic QGraphicsView input only. Requires an absolute path to the program directory."""
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

if not __debug__ or len(sys.argv) != 2 or not Path(sys.argv[1]).is_absolute():
    raise SystemExit('Enable assertions and supply an absolute application directory.')
program = Path(sys.argv[1]).resolve(strict=True)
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

    def drag(self, step=(24, 8), modifier=Qt.NoModifier, pause=0, grab=None):
        assert not self.glide.active()
        self.finished.clear()
        self.started = None
        p = self.viewport().rect().center()
        self.mouse(Press, p, modifier)
        if grab is not None:
            assert self.scene().mouseGrabberItem() is grab
        for _ in range(4):
            wait(21)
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
            while self.glide.active() and time.monotonic() - self.released < .65:
                wait(12)
        finally:
            C.QObject.disconnect(handle_x)
            C.QObject.disconnect(handle_y)
        assert not self.glide.active() and len(self.finished) == 1
        duration = self.finished[0] - self.released
        assert 0 < duration < .600, duration
        for values, sign in zip(samples, direction):
            if sign:
                assert sign * (values[-1] - values[0]) > 0
                assert all(sign * (b-a) >= 0 for a, b in zip(values, values[1:]))
            else:
                assert min(values) == max(values)
        return round(duration * 1000)


def run(view):
    assert view.glide.enabled
    start = view.position()
    view.drag()
    assert all(a < b for a, b in zip(view.position(), start))
    elapsed = view.settle((-1, -1))
    view.drag(step=(-24, -8))
    reverse = view.settle((1, 1))
    print('PASS native hand drag, forward and reverse glide without overshoot, ms', elapsed, reverse)

    for action in ('press', 'wheel'):
        view.drag()
        assert view.started and view.glide.active()
        p = view.viewport().rect().center()
        if action == 'press':
            view.mouse(Press, p)
        else:
            wheel = G.QWheelEvent(C.QPointF(p), C.QPointF(view.viewport().mapToGlobal(p)),
                                  C.QPoint(), C.QPoint(0, 120), Qt.NoButton, Qt.NoModifier,
                                  Qt.NoScrollPhase, False)
            W.QApplication.sendEvent(view.viewport(), wheel)
        assert not view.glide.active() and len(view.finished) == 1, action
        stopped = view.position()
        wait(65)
        assert view.position() == stopped and len(view.finished) == 1
        if action == 'press':
            view.mouse(Release, p)
            assert not view.glide.active()
    print('PASS press and wheel stop immediately and complete once')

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
    view.glide.enabled = False
    start = view.position()
    view.drag()
    view.stationary()
    assert view.position() != start
    view.glide.enabled = True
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
