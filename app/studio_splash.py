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


# The outer pixels belong to the soft shadow. Only the card itself is opaque.
CARD = R(35, 19, 750, 398)
RADIUS = 31
EXIT_MS = 450


PRESETS = (
    ('contour', 'خطوط تراز', 'Contours'),
    ('gradient', 'گرادیان آرام', 'Soft gradient'),
    ('fade', 'محو ساده', 'Minimal fade'),
)


def selected_style():
    from studio_language import _read
    code, _, option = _read('startup').partition('/')
    if code in {key for key, *_ in PRESETS} and option in ('', 'match'):
        return code, option == 'match'
    return 'contour', False


def matching_tint(logo):
    """Pick one readable hue locally. Never persist pixels, colours or paths."""
    if logo.isNull():
        return None
    swatch = logo.scaled(28, 28, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    weights = [0] * 24
    for y in range(swatch.height()):
        for x in range(swatch.width()):
            pixel = swatch.pixelColor(x, y)
            if pixel.alpha() >= 136 and pixel.saturation() >= 58 and pixel.value() >= 56:
                weights[pixel.hue()//15] += pixel.saturation()*pixel.alpha()
    if not max(weights):
        return None  # Achromatic or transparent. Keep the original turquoise.
    return Color.fromHsl(weights.index(max(weights))*15+7, 175, 177)


def tone(accent, fallback, alpha=255):
    if accent is None:
        return Color(fallback)
    tint = Color(accent)
    tint.setAlpha(alpha)
    return tint


def static_motion():
    from studio_language import low_power
    return reduced_motion() or low_power()


def lift_frame(p, width, height, mode, alpha):
    p.setRenderHint(G.QPainter.SmoothPixmapTransform)
    p.setOpacity(alpha)
    if mode != 'fade':
        lift = 1. - alpha
        p.translate(width/2, height/2 - 9*height/HEIGHT*lift)
        p.scale(1. - .026*lift, 1. - .026*lift)
        p.translate(-width/2, -height/2)


def opacity(elapsed):
    return .5 + .5*math.cos(math.pi*min(1., elapsed/EXIT_MS))


def card_path():
    path = G.QPainterPath()
    path.addRoundedRect(CARD, RADIUS, RADIUS)
    return path


def landscape(p, logo, version, icon=None, mode='contour', accent=None):
    """Static ARGB layer, also used verbatim by the Build preview."""
    p.save()
    try:
        p.setRenderHints(G.QPainter.Antialiasing | G.QPainter.TextAntialiasing | G.QPainter.SmoothPixmapTransform)
        p.setLayoutDirection(Qt.LeftToRight)
        # Cache the soft penumbra once at monitor resolution. Leave a transparent
        # perimeter and use no platform shadow, black key colour or hard mask.
        p.setPen(Qt.NoPen)
        for spread in range(28, 0, -1):
            shadow = CARD.adjusted(-spread, -spread, spread, spread).translated(0, 10)
            p.setBrush(Color(4, 11, 22, round(16*(1-spread/29)**1.25)))
            p.drawRoundedRect(shadow, RADIUS+spread, RADIUS+spread)
        p.setBrush(Color(8, 21, 32, 208))
        p.drawRoundedRect(CARD.translated(0, 2), RADIUS, RADIUS)
        body = card_path()
        p.save()
        p.setClipPath(body)
        base = G.QLinearGradient(350, 19, 470, 417)
        base.setColorAt(0, Color('#1b3645'))
        base.setColorAt(.43, Color('#112532'))
        base.setColorAt(1, Color('#0b1925'))
        p.fillRect(CARD, base)
        for x, y, radius, tint, alpha in ((775, 30, 334, '#287ab2', 169),
                                        (54, 414, 314, '#119891', 138),
                                        (405, 100, 214, '#3e8e96', 38)):
            if mode == 'fade':
                break
            glow = G.QRadialGradient(x, y, radius)
            color = tone(accent, tint) if x == 54 else Color(tint)
            if accent is not None and x == 54:
                alpha = 95
            color.setAlpha(alpha)
            glow.setColorAt(0., color)
            color.setAlpha(0)
            glow.setColorAt(1., color)
            p.fillRect(CARD, glow)
        p.setBrush(Qt.NoBrush)
        for side in ((0, 1) if mode == 'contour' else ()):
            for i in range(-4, 26):
                color = tone(accent, '#61e6dd') if not side else Color('#85ceff')
                color.setAlpha(max(10, 61-abs(i-5)*3))
                p.setPen(G.QPen(color, 1.35 if i%5 == 0 else .85))
                p.drawPath(contours(side, i))
        p.restore()
        # A hairline of reflected light along the upper glass edge.
        edge = G.QLinearGradient(180, 19, 200, 417)
        edge.setColorAt(0., Color(212, 246, 255, 147))
        edge.setColorAt(.4, Color(173, 233, 255, 34))
        edge.setColorAt(1., Color(121, 230, 221, 69))
        p.setPen(G.QPen(edge, 1.1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(body)
        if not logo.isNull():
            p.drawImage(logo_bounds(logo), logo)
        if icon is None:
            icon = W.QApplication.windowIcon().pixmap(128, 128).toImage()
        if not icon.isNull():
            p.drawImage(R(59, 40, 48, 48), icon)
        p.setFont(font(37, 600, -1.1))
        p.setPen(Color('#f6fbff'))
        p.drawText(R(190, 260, 440, 50), Qt.AlignCenter, 'Fast Viewshed')
        p.setFont(font(13, 600, 3.8))
        p.setPen(tone(accent, '#81efdc'))
        p.drawText(R(193, 309, 438, 24), Qt.AlignCenter, 'STUDIO ULTRA')
        p.setFont(font(13, 500, .5))
        p.setPen(Color('#d4ecf7'))
        p.drawText(R(651, 36, 104, 34), Qt.AlignRight | Qt.AlignVCenter, 'v' + version)
    finally:
        p.restore()


def status_text(language, error=False):
    if language == 'en':
        return 'Startup failed. Check the installation.' if error else 'Preparing your workspace'
    return 'راه‌اندازی انجام نشد. نصب برنامه را بررسی کنید.' if error else 'در حال آماده‌سازی محیط کار'


def frame(p, phase, still=False, error=False, language='fa', mode='contour', accent=None):
    """Indeterminate light sliding along a track. No progress estimate."""
    p.save()
    try:
        p.setRenderHints(G.QPainter.Antialiasing | G.QPainter.TextAntialiasing)
        p.setClipPath(card_path())
        p.setLayoutDirection(Qt.RightToLeft if language == 'fa' else Qt.LeftToRight)
        p.setFont(font(16 if language == 'fa' else 15, 500, persian=language == 'fa'))
        p.setPen(Color('#ffb09f' if error else '#cee0ed'))
        p.drawText(R(200, 363, 420, 34), Qt.AlignCenter, status_text(language, error))
        p.setPen(Qt.NoPen)
        p.setBrush(Color('#304857'))
        track = R(259, 350, 302, 4)
        p.drawRoundedRect(track, 2, 2)
        moving = not (still or error)
        pos = .5-.5*math.cos(2*math.pi*phase) if moving else .5
        if language == 'fa':
            pos = 1.-pos
        if mode == 'fade' and moving:
            p.setOpacity(p.opacity()*(.35+.65*pos))
            pos = .5
        center = track.x()+track.width()*(.14+.72*pos)
        # The glow travels with the light, including as it eases into a turn.
        if moving:
            p.save()
            p.translate(center, track.center().y())
            p.scale(7., 1.)
            glow = G.QRadialGradient(0, 0, 13)
            glow.setColorAt(0., tone(accent, Color(94,249,234,92), 92))
            glow.setColorAt(1., tone(accent, Color(94,249,234,0), 0))
            p.setBrush(glow)
            p.drawEllipse(R(-13, -13, 26, 26))
            p.restore()
        pulse = G.QLinearGradient(center-106, 0, center+106, 0)
        pulse.setColorAt(0., Color(36,186,242,0))
        pulse.setColorAt(.31, Color('#fb8779') if error else tone(accent, '#36c6dc'))
        pulse.setColorAt(.5, Color('#ffd3bc' if error else '#d2fff5'))
        pulse.setColorAt(.69, Color('#fb8779') if error else tone(accent, '#49e6cc'))
        pulse.setColorAt(1., Color(52,242,216,0))
        p.setBrush(pulse)
        p.drawRoundedRect(track, 2, 2)
        if moving and mode == 'gradient':
            for x, y in ((60., 310+100*pos), (760., 150-100*pos)):
                wash = G.QRadialGradient(x, y, 136)
                wash.setColorAt(0., tone(accent, Color(93,225,240,60), 60))
                wash.setColorAt(1., tone(accent, Color(93,225,240,0), 0))
                p.fillRect(R(x-136,y-136,272,272), wash)
        if moving and mode == 'contour':
            for side in (0, 1):
                y = 55 + (1.-pos if side else pos)*345
                glint = G.QLinearGradient(0, y-148, 0, y+148)
                glint.setColorAt(0., Color(100,244,228,0))
                glint.setColorAt(.5, Color(100,244,228,128))
                glint.setColorAt(1., Color(100,244,228,0))
                p.setPen(G.QPen(glint, 1.35))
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
    def __init__(self, logo, version, start=None, still=None, geometry=None, *, icon=None, language=None, look=None):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                        Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        if language is None:
            from studio_language import english
            language = 'en' if english() else 'fa'
        self.language = language
        self.setLayoutDirection(Qt.RightToLeft if language == 'fa' else Qt.LeftToRight)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle('Fast Viewshed Studio Ultra')
        self.setAccessibleName(status_text(language))
        self.epoch = time.monotonic() if start is None else start
        self.still = static_motion() if still is None else still
        self.mode, match = look or ('contour', False)
        self.accent = matching_tint(logo) if match else None
        self.failed = False
        self.art = None
        self.logo = logo
        self.icon = icon
        self.version = version
        self.transition = self.ready = self.target = self.after = None
        self.retired = False
        self.alpha = 1.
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
        # Only repaint the gleams at the edges and the moving feedback track.
        sx, sy = self.width()/WIDTH, self.height()/HEIGHT
        left = G.QRegion(R(0, 0, 290*sx, self.height()).toAlignedRect())
        right = G.QRegion(R(608*sx, 0, 212*sx, self.height()).toAlignedRect())
        track = G.QRegion(R(199*sx, 337*sy, 422*sx, 30*sy).toAlignedRect())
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
        sx, sy = self.width()/WIDTH, self.height()/HEIGHT
        if self.art is None or self.art.size() != size or self.art.devicePixelRatio() != dpr:
            self.art = G.QPixmap(size)
            self.art.setDevicePixelRatio(dpr)
            self.art.fill(Qt.transparent)
            q = G.QPainter(self.art)
            try:
                q.scale(sx, sy)
                landscape(q, self.logo, self.version, self.icon, self.mode, self.accent)
            finally:
                q.end()
        p = G.QPainter(self)
        try:
            # Replace rather than accumulate translucent pixels. Rely on the
            # Qt layered backing store throughout, never toggle windowOpacity.
            p.setCompositionMode(G.QPainter.CompositionMode_Source)
            p.fillRect(self.rect(), Qt.transparent)
            p.setCompositionMode(G.QPainter.CompositionMode_SourceOver)
            if self.transition is not None:
                lift_frame(p, self.width(), self.height(), self.mode, self.alpha)
            p.drawPixmap(0, 0, self.art)
            p.scale(sx, sy)
            phase = max(0., (time.monotonic() - self.epoch) / 2.65) % 1.
            frame(p, phase, self.still, self.failed, self.language, self.mode, self.accent)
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
        if (window is None or not window.isVisible() or not self.isVisible()
                or self.failed or self.still or static_motion()):
            self.retire()
            return
        # showMaximized() returns before the first backing store is painted.
        # Keep the entire card up through that paint, then *queue* the fade.
        self.target = window
        window.installEventFilter(self)
        self.ready = C.QTimer(self)
        self.ready.setSingleShot(True)
        self.ready.timeout.connect(self._begin_exit)
        self.ready.start(1500)  # Fallback only for a surface that never paints.
        window.update()

    def eventFilter(self, watched, event):
        if watched is self.target:
            if event.type() in (C.QEvent.Hide, C.QEvent.Destroy):
                self.after = None
                self.retire()
            elif event.type() == C.QEvent.Paint and self.transition is None and self.ready.interval():
                self.ready.start(0)
        return False

    def _begin_exit(self):
        if self.retired:
            return
        if not self.isVisible() or static_motion():
            self.retire()
            return
        self.elapsed = 0.
        self.tick = time.monotonic()
        self.transition = C.QTimer(self)
        self.transition.setTimerType(Qt.PreciseTimer)
        self.transition.timeout.connect(self._step)
        self.transition.start(16)

    def _step(self):
        now = time.monotonic()
        # A busy GUI turn must not consume the whole effect in a single step.
        self.elapsed += min(42., 1000*(now-self.tick))
        self.tick = now
        if self.elapsed >= EXIT_MS or static_motion():
            self.retire()
            return
        self.alpha = opacity(self.elapsed)
        self.update()

    def when_retired(self, callback):
        """Don't put a first-run modal dialog underneath the topmost card."""
        if self.retired:
            C.QTimer.singleShot(0, callback)
        else:
            self.after = callback

    def retire(self):
        if self.retired:
            return
        self.retired = True
        for timer in (self.clock, self.ready, self.transition):
            if timer is not None:
                timer.stop()
        if self.target is not None:
            self.target.removeEventFilter(self)
            self.target = None
        self.close()
        self.art = None
        self.logo = G.QImage()
        self.icon = None
        self.deleteLater()
        if self.after is not None:
            C.QTimer.singleShot(0, self.after)
            self.after = None


def create_splash(preferences, default_logo, version):
    # This file is always the fixed application mark supplied by the launcher.
    icon = G.QImage(str(default_logo)) if default_logo else None
    return Opening(logo_image(preferences, default_logo), version, icon=icon, look=selected_style())


class _Preview(W.QWidget):
    """Play one short sample inside Settings. Paint without creating another window."""
    def __init__(self, icon, logo):
        super().__init__()
        self.icon, self.logo = icon, logo
        self.clock = C.QTimer(self)
        self.clock.setInterval(25)
        self.clock.timeout.connect(self._step)
        self.setMinimumSize(200, 112)

    def render_style(self, mode, match):
        self.mode = mode
        self.accent = matching_tint(self.logo) if match else None
        self.art = G.QPixmap(WIDTH, HEIGHT)
        self.art.fill(Qt.transparent)
        p = G.QPainter(self.art)
        try:
            landscape(p, self.logo, W.QApplication.applicationVersion(), self.icon, mode, self.accent)
        finally:
            p.end()
        self.play()

    def play(self):
        self.clock.stop()
        self.elapsed = 0.
        self.alpha = 1.
        self.still = static_motion()
        if not self.still:
            self.tick = time.monotonic()
            self.clock.start()
        self.update()

    def _step(self):
        now = time.monotonic()
        self.elapsed += min(50., 1000*(now-self.tick))
        self.tick = now
        self.alpha = opacity(max(0., self.elapsed-1750))
        if self.elapsed >= 1750 + EXIT_MS or static_motion():
            self.clock.stop()
            self.still = True
            self.alpha = 1.
        self.update()

    def paintEvent(self, event):
        from studio_language import english
        p = G.QPainter(self)
        try:
            scale = min(self.width()/WIDTH, self.height()/HEIGHT)
            p.translate((self.width()-WIDTH*scale)/2, (self.height()-HEIGHT*scale)/2)
            p.scale(scale, scale)
            lift_frame(p, WIDTH, HEIGHT, self.mode, self.alpha)
            p.drawPixmap(0, 0, self.art)
            frame(p, self.elapsed/2650., self.still, False,
                  'en' if english() else 'fa', self.mode, self.accent)
        finally:
            p.end()

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)


class SplashStudio(W.QDialog):
    def __init__(self, parent, icon, logo):
        from studio_language import direction, theme, tr
        super().__init__(parent)
        self.setObjectName('splashStudio')
        self.setLayoutDirection(direction())
        self.setStyleSheet(theme())
        self.setWindowTitle(tr('استودیوی صفحهٔ آغاز', 'Splash Studio'))
        mode, match = selected_style()
        box = W.QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 16)
        box.setSpacing(10)
        top = W.QHBoxLayout()
        title = W.QLabel(tr('سبک شروع', 'Startup style'))
        title.setStyleSheet('font-size:17px;font-weight:600;')
        top.addWidget(title)
        self.styles = W.QComboBox()
        self.styles.setObjectName('splashPreset')
        self.styles.setAccessibleName(title.text())
        title.setBuddy(self.styles)
        for key, fa, en in PRESETS:
            self.styles.addItem(tr(fa, en), key)
        self.styles.setCurrentIndex(self.styles.findData(mode))
        top.addWidget(self.styles, 1)
        self.replay = W.QPushButton(tr('پخش دوباره', 'Replay'))
        self.replay.setAutoDefault(False)
        self.replay.setVisible(not static_motion())
        top.addWidget(self.replay)
        box.addLayout(top)
        self.preview = _Preview(icon, logo)
        self.preview.setAccessibleName(tr('پیش‌نمایش صفحهٔ آغاز', 'Startup preview'))
        box.addWidget(self.preview, 1)
        self.match = W.QCheckBox(tr('هماهنگی رنگ با لوگوی آغاز', 'Match accents to the startup logo'))
        self.match.setObjectName('splashMatch')
        self.match.setChecked(match)
        box.addWidget(self.match)
        if static_motion():
            text = tr('با کاهش حرکت یا حالت کم‌مصرف، تصویر آغاز ثابت می‌ماند.',
                      'Reduced motion or low power keeps startup still.')
        else:
            text = tr('تغییر از شروع بعدی اعمال می‌شود. آیکون برنامه ثابت می‌ماند.',
                      'Applies at the next start. The application icon stays the same.')
        hint = W.QLabel(text)
        hint.setObjectName('studioMuted')
        hint.setWordWrap(True)
        box.addWidget(hint)
        bottom = W.QHBoxLayout()
        self.reset = W.QPushButton(tr('پیش‌فرض', 'Default'))
        self.reset.setAutoDefault(False)
        bottom.addWidget(self.reset)
        bottom.addStretch()
        self.buttons = W.QDialogButtonBox(W.QDialogButtonBox.Save | W.QDialogButtonBox.Cancel)
        self.buttons.button(W.QDialogButtonBox.Cancel).setText(tr('انصراف', 'Cancel'))
        save = self.buttons.button(W.QDialogButtonBox.Save)
        save.setText(tr('ذخیره', 'Save'))
        save.setObjectName('apply')
        save.setDefault(True)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        bottom.addWidget(self.buttons)
        box.addLayout(bottom)
        self.styles.currentIndexChanged.connect(self.refresh)
        self.match.toggled.connect(self.refresh)
        self.replay.clicked.connect(self.preview.play)
        self.reset.clicked.connect(self.defaults)
        self.refresh()
        available = self.screen().availableGeometry()
        self.resize(min(600, available.width()-28), min(515, available.height()-64))
        self.styles.setFocus()

    def defaults(self):
        self.styles.setCurrentIndex(0)
        self.match.setChecked(False)

    def refresh(self):
        self.preview.render_style(self.styles.currentData(), self.match.isChecked())

    def accept(self):
        from studio_language import _write, _warning
        code = self.styles.currentData()
        if not _write('startup', code + ('/match' if self.match.isChecked() else '')):
            _warning(self)
            return
        super().accept()


def choose_startup(window, icon, logo):
    if icon is None or icon.isNull():
        icon = W.QApplication.windowIcon().pixmap(256, 256).toImage()
    studio = SplashStudio(window, icon, icon if logo is None or logo.isNull() else logo)
    try:
        return studio.exec()
    finally:
        studio.deleteLater()
