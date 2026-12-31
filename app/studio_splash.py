"""Single-window startup artwork. Only the owner image uses the optional PNG region."""
import math
import os
from pathlib import Path
import sys
import time

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

WIDTH, HEIGHT = 820, 456
Qt = C.Qt
R = C.QRectF
Color = G.QColor


def reduced_motion():
    flag = os.environ.get('FAST_VIEWSHED_REDUCE_MOTION', '').strip().lower()
    if flag in ('1', 'yes', 'true', 'on'):
        return True
    hints = W.QApplication.styleHints()
    if callable(getattr(hints, 'reducedMotion', None)) and hints.reducedMotion():
        return True
    if sys.platform == 'win32':
        try:
            import ctypes
            enabled = ctypes.c_int(1)
            if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0):
                return not enabled.value
        except (AttributeError, OSError):
            return True
    return False


def logo_image(preferences, default_logo):
    image = G.QImage()
    if preferences.logo_locked:
        image.loadFromData(preferences.embedded_logo)
    else:
        selected = preferences.ui.get('logo') or default_logo
        if selected and Path(selected).is_file():
            image.load(str(selected))
    # Alpha padding is removed once at build time, before resource 101 is embedded.
    if image.width() > 1456 or image.height() > 824:
        image = image.scaled(1456, 824, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return image


def font(size, weight=400, spacing=0, persian=False):
    f = G.QFont()
    f.setFamilies(['Vazirmatn', 'Tahoma', 'Noto Sans Arabic', 'DejaVu Sans'] if persian else
                  ['Inter', 'Segoe UI', 'DejaVu Sans'])
    f.setPixelSize(size)
    f.setWeight(G.QFont.Weight(weight))
    if spacing:
        f.setLetterSpacing(G.QFont.AbsoluteSpacing, spacing)
    return f


def logo_bounds(image):
    """Logical pixels, shared with the owner's preview at any device scale."""
    if image.isNull():
        return R()
    scale = min(364.0 / image.width(), 206.0 / image.height())
    w, h = image.width()*scale, image.height()*scale
    return R(410-w/2, 149-h/2, w, h)


def contours(side, index):
    """Nested cubic isolines. Coordinates are original artwork, in logical pixels."""
    path = G.QPainterPath()
    if side == 0:
        path.moveTo(-80, 3)
        path.cubicTo(87, 53, 13, 168, 140, 221)
        path.cubicTo(258, 271, 159, 370, 318, 426)
        path.cubicTo(390, 452, 400, 479, 410, 560)
        path.translate(-56-6*index, 7*index)
    else:
        path.moveTo(392, -158)
        path.cubicTo(444, 46, 572, -34, 589, 101)
        path.cubicTo(607, 246, 738, 131, 771, 291)
        path.cubicTo(789, 390, 917, 325, 976, 436)
        path.translate(24+7*index, -6*index)
    return path


def landscape(p, logo, version, icon=None):
    """The Build preview uses the same static layer as the application."""
    p.save()
    try:
        p.setRenderHints(G.QPainter.Antialiasing | G.QPainter.TextAntialiasing | G.QPainter.SmoothPixmapTransform)
        p.setLayoutDirection(Qt.LeftToRight)
        area = R(0, 0, WIDTH, HEIGHT)
        p.fillRect(area, Color('#101c27'))
        for cx, cy, radius, color in ((795, 34, 320, '#17445a'), (35, 436, 306, '#104248')):
            glow = G.QRadialGradient(cx, cy, radius)
            glow.setColorAt(0., Color(color))
            glow.setColorAt(1., Color('#101c27'))
            p.fillRect(area.intersected(R(cx-radius,cy-radius,2*radius,2*radius)), glow)
        for side in (0, 1):
            for i in range(-4, 26):
                color = Color('#52d4d2' if not side else '#5ec3fa')
                color.setAlpha(max(9, 50-abs(i-5)*3))
                p.setPen(G.QPen(color, 1.35 if i%5 == 0 else .85))
                p.drawPath(contours(side, i))
        if not logo.isNull():
            p.drawImage(logo_bounds(logo), logo)
        if icon is None:
            icon = W.QApplication.windowIcon().pixmap(128, 128).toImage()
        if not icon.isNull():
            p.drawImage(R(21, 19, 52, 52), icon)
        p.setFont(font(39, 600, -1.25))
        p.setPen(Color('#f6fbff'))
        p.drawText(R(190, 266, 440, 54), Qt.AlignCenter, 'Fast Viewshed')
        p.setFont(font(14, 600, 3.8))
        p.setPen(Color('#7ceadb'))
        p.drawText(R(193, 318, 438, 27), Qt.AlignCenter, 'STUDIO ULTRA')
        p.setFont(font(13, 500, .5))
        p.setPen(Color('#c3d9e4'))
        p.drawText(R(684, 28, 104, 34), Qt.AlignRight | Qt.AlignVCenter, 'v' + version)
    finally:
        p.restore()


def status_text(language, error=False):
    if language == 'en':
        return 'Startup failed. Check the installation.' if error else 'Preparing your workspace'
    return 'راه‌اندازی انجام نشد. نصب برنامه را بررسی کنید.' if error else 'در حال آماده‌سازی محیط کار'


def frame(p, phase, still=False, error=False, language='fa'):
    """A travelling highlight, never a percentage. No timer in reduced motion."""
    p.save()
    try:
        p.setRenderHints(G.QPainter.Antialiasing | G.QPainter.TextAntialiasing)
        p.setLayoutDirection(Qt.RightToLeft if language == 'fa' else Qt.LeftToRight)
        p.setFont(font(16 if language == 'fa' else 15, 500, persian=language == 'fa'))
        p.setPen(Color('#ffb09f' if error else '#c6d8e3'))
        p.drawText(R(200, 380, 420, 34), Qt.AlignCenter, status_text(language, error))
        p.setPen(Qt.NoPen)
        p.setBrush(Color('#2b4252'))
        track = R(266, 366, 288, 3)
        p.drawRoundedRect(track, 1.5, 1.5)
        pos = .5 if still or error else .5-.5*math.cos(2*math.pi*phase)
        if language == 'fa':
            pos = 1.-pos
        g = G.QLinearGradient(266, 0, 554, 0)
        for offset in (0., 1.):
            g.setColorAt(offset, Color('#2b4252'))
        g.setColorAt(.15+.7*pos, Color('#ffb09f' if error else '#66ebd8'))
        p.setBrush(g)
        p.drawRoundedRect(track, 1.5, 1.5)
        if not (still or error):
            # A narrow, soft highlight travels over the broader gradient.
            center = 266 + 288*(.15+.7*pos)
            pulse = G.QLinearGradient(center-55, 0, center+55, 0)
            pulse.setColorAt(0., Color(128,255,240,0))
            pulse.setColorAt(.5, Color(196,255,243,232))
            pulse.setColorAt(1., Color(128,255,240,0))
            p.setBrush(pulse)
            p.drawRoundedRect(track, 1.5, 1.5)
            for side in (0, 1):
                y = 55 + (1.-pos if side else pos)*345
                glint = G.QLinearGradient(0, y-148, 0, y+148)
                glint.setColorAt(0., Color(100,244,228,0))
                glint.setColorAt(.5, Color(100,244,228,112))
                glint.setColorAt(1., Color(100,244,228,0))
                p.setPen(G.QPen(glint, 1.25))
                p.setBrush(Qt.NoBrush)
                p.drawPath(contours(side, 5))
    finally:
        p.restore()


def fitted(bounds):
    factor = min(1., bounds.width()*.92/WIDTH, bounds.height()*.92/HEIGHT)
    rect = C.QRect(0, 0, max(1,round(WIDTH*factor)), max(1,round(HEIGHT*factor)))
    rect.moveCenter(bounds.center())
    return rect


class Opening(W.QWidget):
    def __init__(self, logo, version, start=None, still=None, geometry=None, *, icon=None, language=None):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                        Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        if language is None:
            from studio_language import english
            language = 'en' if english() else 'fa'
        self.language = language
        self.setLayoutDirection(Qt.RightToLeft if language == 'fa' else Qt.LeftToRight)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setWindowTitle('Fast Viewshed Studio Ultra')
        self.setAccessibleName(status_text(language))
        self.epoch = time.monotonic() if start is None else start
        self.still = reduced_motion() if still is None else still
        self.failed = False
        self.art = None
        self.logo = logo
        self.icon = icon
        self.version = version
        self.transition = None
        self.done = False
        self.monitor = None
        if geometry is None:
            screen = G.QGuiApplication.screenAt(G.QCursor.pos()) or self.screen()
            if hasattr(self, "setScreen"):
                self.setScreen(screen)
            self.follow(screen)
        else:
            self.setGeometry(C.QRect(*geometry))
        self.clock = C.QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.animate)

    def animate(self):
        # Keep the central logo and title out of the moving region.
        sx, sy = self.width()/WIDTH, self.height()/HEIGHT
        left = G.QRegion(R(0, 0, 290*sx, self.height()).toAlignedRect())
        right = G.QRegion(R(608*sx, 0, 212*sx, self.height()).toAlignedRect())
        track = G.QRegion(R(262*sx, 362*sy, 296*sx, 10*sy).toAlignedRect())
        self.update(left | right | track)

    def follow(self, screen):
        if screen is None or self.done:
            return
        if self.monitor is not screen:
            if self.monitor is not None:
                try:
                    self.monitor.availableGeometryChanged.disconnect(self.fit)
                except (RuntimeError, TypeError):
                    pass
            self.monitor = screen
            screen.availableGeometryChanged.connect(self.fit)
        self.fit(screen.availableGeometry())

    def fit(self, bounds):
        if not self.done:
            self.setGeometry(fitted(bounds))

    def paintEvent(self, event):
        dpr = self.devicePixelRatioF()
        size = C.QSize(round(self.width()*dpr), round(self.height()*dpr))
        if self.art is None or self.art.size() != size or self.art.devicePixelRatio() != dpr:
            self.art = G.QPixmap(size)
            self.art.setDevicePixelRatio(dpr)
            q = G.QPainter(self.art)
            try:
                q.scale(self.width()/WIDTH, self.height()/HEIGHT)
                landscape(q, self.logo, self.version, self.icon)
            finally:
                q.end()
        p = G.QPainter(self)
        try:
            p.drawPixmap(0, 0, self.art)
            p.scale(self.width()/WIDTH, self.height()/HEIGHT)
            phase = max(0., (time.monotonic() - self.epoch) / 3.6) % 1.
            frame(p, phase, self.still, self.failed, self.language)
        finally:
            p.end()

    def showEvent(self, event):
        super().showEvent(event)
        if self.monitor and self.windowHandle() and not getattr(self, "_tracking", False):
            self.windowHandle().screenChanged.connect(self.follow)
            self._tracking = True
        self.keep_moving()

    def keep_moving(self):
        if not self.done and self.isVisible() and not self.still and not self.failed and not self.clock.isActive():
            self.clock.start()

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def fail(self):
        self.clock.stop()
        self.failed = True
        self.setAccessibleName(status_text(self.language, True))
        self.repaint()

    def finish(self, window):
        if self.done:
            return
        self.done = True
        self.clock.stop()
        # The maximized application is already live underneath. Never block
        # keyboard input, a native paint or the event loop to finish a fade.
        if (window is not None and window.isVisible() and self.isVisible()
                and not self.failed and not self.still and not reduced_motion()
                and G.QGuiApplication.platformName() == 'windows'):
            fade = self.transition = C.QPropertyAnimation(self, b'windowOpacity', self)
            fade.setStartValue(1.)
            fade.setEndValue(0.)
            fade.setEasingCurve(C.QEasingCurve.OutCubic)
            fade.setDuration(145)
            fade.finished.connect(self.retire)
            fade.start()
        else:
            self.retire()

    def retire(self):
        self.close()
        self.art = None
        self.logo = G.QImage()
        self.icon = None
        self.deleteLater()


def create_splash(preferences, default_logo, version):
    # This file is always the fixed application mark supplied by the launcher.
    icon = G.QImage(str(default_logo)) if default_logo else None
    return Opening(logo_image(preferences, default_logo), version, icon=icon)
