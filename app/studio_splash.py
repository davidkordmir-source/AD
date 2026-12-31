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
    return R(226-w/2, 132-h/2, w, h)


def landscape(p, logo, version, icon=None):
    """Paint the same fixed geometry for the preview and the installed app."""
    p.save()
    try:
        p.setRenderHints(G.QPainter.Antialiasing | G.QPainter.TextAntialiasing | G.QPainter.SmoothPixmapTransform)
        p.setLayoutDirection(Qt.LeftToRight)
        p.fillRect(R(0, 0, WIDTH, HEIGHT), Color('#171C23'))
        p.fillRect(R(0, 0, WIDTH, 264), Color('#222A34'))
        if not logo.isNull():
            p.drawImage(logo_bounds(logo), logo)
        p.fillRect(R(442, 60, 1, 144), Color('#414D5A'))
        if icon is None:
            icon = W.QApplication.windowIcon().pixmap(128, 128).toImage()
        if not icon.isNull():
            p.drawImage(R(585, 46, 80, 80), icon)
        p.setFont(font(36, 700, -.9))
        p.setPen(Color('#F3F6FA'))
        p.drawText(R(454, 136, 342, 54), Qt.AlignCenter, 'Fast Viewshed')
        p.setFont(font(14, 600, 3.2))
        p.setPen(Color('#64E0C3'))
        p.drawText(R(454, 189, 342, 28), Qt.AlignCenter, 'STUDIO ULTRA')
        p.setFont(font(15, 500, .4))
        p.setPen(Color('#B7C6D6'))
        p.drawText(R(48, 317, 116, 42), Qt.AlignLeft | Qt.AlignVCenter, 'v' + version)
    finally:
        p.restore()


def status_text(language, error=False):
    if language == 'en':
        return 'Startup failed. Check the installation.' if error else 'Preparing your workspace'
    return 'راه‌اندازی انجام نشد. نصب برنامه را بررسی کنید.' if error else 'در حال آماده‌سازی محیط کار'


def frame(p, phase, still=False, error=False, language='fa'):
    p.save()
    try:
        p.setRenderHints(G.QPainter.Antialiasing | G.QPainter.TextAntialiasing)
        p.setLayoutDirection(Qt.RightToLeft if language == 'fa' else Qt.LeftToRight)
        p.setFont(font(18, 500, persian=language == 'fa'))
        p.setPen(Color('#FFAC9E' if error else '#F3F6FA'))
        p.drawText(R(174, 317, 598, 42), Qt.AlignVCenter | Qt.AlignAbsolute | Qt.AlignRight,
                   status_text(language, error))
        p.setPen(Qt.NoPen)
        p.setBrush(Color('#36424F'))
        p.drawRoundedRect(R(48, 379, 724, 4), 2, 2)
        # One gentle pass, independent of load progress. Never hold back the app.
        x = 48 if still or error else 48 + 548 * (.5 - .5 * math.cos(math.pi * min(1., phase)))
        if language == 'fa' and not (still or error):
            x = WIDTH - x - 176
        p.setBrush(Color('#FFAC9E' if error else '#64E0C3'))
        p.drawRoundedRect(R(x, 379, 724 if still or error else 176, 4), 2, 2)
    finally:
        p.restore()


class Opening(W.QWidget):
    def __init__(self, logo, version, start=None, still=None, geometry=None, *, icon=None, language=None):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                        Qt.WindowDoesNotAcceptFocus)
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
        if geometry is None:
            bounds = self.screen().availableGeometry()
            factor = min(1., bounds.width()*.92/WIDTH, bounds.height()*.92/HEIGHT)
            rect = C.QRect(0, 0, round(WIDTH*factor), round(HEIGHT*factor))
            rect.moveCenter(bounds.center())
        else:
            rect = C.QRect(*geometry)
        self.setGeometry(rect)
        self.clock = C.QTimer(self)
        self.clock.setInterval(25)
        self.clock.timeout.connect(self.update)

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
            phase = max(0., (time.monotonic() - self.epoch) / 1.3)
            if phase >= 1:
                self.clock.stop()
            frame(p, phase, self.still, self.failed, self.language)
        finally:
            p.end()

    def showEvent(self, event):
        super().showEvent(event)
        self.keep_moving()

    def keep_moving(self):
        if self.isVisible() and not self.still and not self.failed and not self.clock.isActive():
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
        self.clock.stop()
        self.close()
        self.art = None
        self.logo = G.QImage()
        self.deleteLater()


def create_splash(preferences, default_logo, version):
    # This file is always the fixed application mark supplied by the launcher.
    icon = G.QImage(str(default_logo)) if default_logo else None
    return Opening(logo_image(preferences, default_logo), version, icon=icon)
