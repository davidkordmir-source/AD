"""Studio display preferences. No project, layer, account or license data is stored here."""
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from string import Template

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

_language = 'fa'
_preference = ''
_families = {}
_default = {}
_family = ''
_controller = None


def english():
    return _language == 'en'


def direction():
    return C.Qt.LeftToRight if english() else C.Qt.RightToLeft


def tr(fa, en):
    return en if english() else fa


def _location(name):
    base = Path(os.environ.get('LOCALAPPDATA', ''))
    if name not in ('font', 'language', 'glide', 'dock', 'theme', 'glass', 'power', 'startup') or not base.is_absolute() or str(base).startswith('\\\\'):
        raise OSError('A local display profile is required')
    product = base / 'FastViewshedStudio'
    folder = product / 'Display'
    path = folder / (name + '.txt')
    for item in (base, product, folder, path):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400
                or (item == path and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1))
                or (item != path and not stat.S_ISDIR(info.st_mode))):
            raise OSError('Unsupported display location')
    return path


def _read(name):
    try:
        with _location(name).open('rb') as stream:
            data = stream.read(513)
        if len(data) <= 512:
            return data.decode('utf-8-sig').strip()
    except (OSError, ValueError):
        pass
    return ''


def _write(name, value):
    pending = None
    try:
        path = _location(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.tmp', delete=False) as stream:
            pending = Path(stream.name)
            stream.write(value.encode('utf-8'))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(pending, path)
        return True
    except (OSError, ValueError):
        if pending:
            try:
                pending.unlink()
            except OSError:
                pass
        return False


def _available(name):
    return _families.get(name.casefold(), '')


def _supports(family, is_en):
    if not family:
        return False
    f = G.QFont(family, 12)
    f.setStyleStrategy(G.QFont.NoFontMerging)
    raw = G.QRawFont.fromFont(f)
    sample = 'Map Studio 123' if is_en else 'پیش نمایش فارسی گ چ ژ ۱۲۳'
    return raw.isValid() and all(raw.supportsCharacter(ord(c)) for c in sample if c != ' ')


def _register_fonts():
    for filename in ('Vazirmatn.ttf', 'Inter.ttf'):
        path = Path(__file__).with_name('fonts') / filename
        if path.is_file():
            G.QFontDatabase.addApplicationFont(str(path))
    for name in G.QFontDatabase.families():
        # Only installed, bounded family names are interpolated into QSS.
        if re.fullmatch(r'[^"\\;{}\x00-\x1f]{1,128}', name):
            _families[name.casefold()] = name
    system = G.QFontDatabase.systemFont(G.QFontDatabase.GeneralFont).family()
    for lang in ('fa', 'en'):
        candidates = ('Inter' if lang == 'en' else 'Vazirmatn', 'Segoe UI', 'Tahoma', 'DejaVu Sans', system)
        _default[lang] = next((_available(f) for f in candidates if _supports(_available(f), lang == 'en')),
                              _available(system) or 'Sans Serif')


def font_family():
    return _family or _default.get(_language, 'Segoe UI')


def _resolve(name):
    return name if _supports(name, english()) else _default[_language]


def _face(name, points=10):
    font = G.QFont(name, points)
    font.setFamilies(list(dict.fromkeys([name, _default['fa'], _default['en']])))
    return font


def _sync():
    global _family
    app = W.QApplication.instance()
    _family = _resolve(_preference)
    app.setLayoutDirection(direction())
    app.setFont(_face(_family))
    for widget in app.topLevelWidgets():
        if getattr(widget, '_studio_display', False):
            widget.refresh_display_style()
            refresh(widget)


def _load():
    code = _read('language')
    return ('en' if code == 'en' else 'fa'), _available(_read('font'))


def initialize():
    """Initialize only after QApplication exists. Importing this module is side-effect free."""
    global _language, _preference, _controller, _theme_code, _glass_preference, _glass_capable
    app = W.QApplication.instance()
    if app is None or _controller is not None:
        return
    _register_fonts()
    _language, _preference = _load()
    global _low_power
    _low_power = _read('power') == 'on'
    _theme_code, spec = _load_theme()
    _set_custom(spec)
    _glass_preference = _read('glass') != 'off'
    _glass_capable = _glass_supported()
    app.applicationStateChanged.connect(lambda _: _refresh_glass())
    _controller = _DisplayEvents(app)
    app.installEventFilter(_controller)
    _sync()


def set_language(language):
    global _language
    initialize()
    if language not in ('fa', 'en') or _controller is None:
        return False
    if language == _language and _read('language') == language:
        return True
    if not _write('language', language):
        return False
    _language = language
    _sync()
    return True


def set_font(name):
    global _preference
    initialize()
    if _controller is None or (name and not _available(name)):
        return False
    family = _available(name)
    if not _write('font', family):
        return False
    _preference = family
    _sync()
    return True


def reveal(window, splash):
    """Show precisely one normal, restorable maximized top-level window."""
    screen = splash.screen()
    if screen and screen != window.screen():
        if hasattr(window, 'setScreen'):
            window.setScreen(screen)
        bounds = screen.availableGeometry()
        window.setMinimumSize(window.minimumSize().boundedTo(bounds.size()))
        normal = window.geometry()
        normal.setSize(normal.size().boundedTo(bounds.size()))
        normal.moveCenter(bounds.center())
        window.setGeometry(normal)
    window.showMaximized()
    splash.finish(window)
    window.raise_()
    window.activateWindow()


# Studio chrome only. The scene, layer palette, profile and legend swatches are independent.
_THEME_NAMES = {
    'graphite': ('گرافیت تیره', 'Graphite Dark'),
    'slate': ('آبی سنگی', 'Slate Blue'),
    'cloud': ('ابری روشن', 'Cloud Light'),
    'sand': ('ماسهٔ گرم', 'Warm Sand'),
}
_PALETTES = {
    'graphite': dict(base='#171c23', panel='#222a34', field='#191f27', control='#2c3643',
                     hover='#374656', border='#4d5c6d', track='#73859a', ink='#f3f6fa',
                     muted='#bdcbda', tint='#154c48', accent='#86f1db', focus='#62d9bd',
                     solid='#08756a', pressed='#065c55'),
    'slate': dict(base='#101b30', panel='#1b2d47', field='#13223b', control='#263d5c',
                  hover='#304b70', border='#48658a', track='#7695be', ink='#f4f7ff',
                  muted='#becee7', tint='#234972', accent='#bce2ff', focus='#86c6ff',
                  solid='#245f9d', pressed='#16477b'),
    'cloud': dict(base='#eef2f8', panel='#ffffff', field='#f7f9fd', control='#eef3fb',
                  hover='#e1eaf8', border='#b9c8dd', track='#7386a2', ink='#162843',
                  muted='#405371', tint='#d8e8ff', accent='#114d95', focus='#2267b8',
                  solid='#1c5fb0', pressed='#154785'),
    'sand': dict(base='#f3eee5', panel='#fffcf4', field='#fbf7ee', control='#f5eddf',
                 hover='#eee1cc', border='#c9b9a0', track='#907d68', ink='#372e28',
                 muted='#604f44', tint='#f3dfbe', accent='#783e16', focus='#945020',
                 solid='#874816', pressed='#683410'),
}
_theme_code = 'graphite'
_glass_preference = True
_glass_capable = False


_custom = None


def _checked_theme(value):
    """Validate colors and bounded UI fields before generating any style rules."""
    if not isinstance(value, dict) or set(value) != {'name', 'surface', 'accent', 'gradient', 'transparency'}:
        return None
    if not isinstance(value['name'], str) or not re.fullmatch(r'[\w .\-\u200c]{1,32}', value['name'].strip()):
        return None
    for key in ('surface', 'accent'):
        if not isinstance(value[key], str) or not re.fullmatch(r'#[a-fA-F0-9]{6}', value[key]):
            return None
    for key, maximum in (('gradient', 100), ('transparency', 16)):
        if type(value[key]) is not int or not 0 <= value[key] <= maximum:
            return None
    return dict(value, name=value['name'].strip())


def _load_theme():
    raw = _read('theme')
    if raw in _THEME_NAMES:
        return raw, None
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            spec = _checked_theme(data.get('custom'))
            key = data.get('selected')
            if spec and isinstance(key, str) and (key == 'custom' or key in _THEME_NAMES):
                return key, spec
    except (ValueError, RecursionError):
        pass
    return 'graphite', None


def _mix(a, b, t):
    x = G.QColor(a).getRgb()
    y = G.QColor(b).getRgb()
    return G.QColor(*(round(u * (1 - t) + v * t) for u, v in zip(x, y))).name()


def _luma(color):
    def linear(v):
        return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
    rgb = G.QColor(color).getRgbF()[:3]
    return sum(linear(v) * w for v, w in zip(rgb, (.2126, .7152, .0722)))


def _ratio(a, b):
    low, high = sorted((_luma(a), _luma(b)))
    return (high + .05) / (low + .05)


def _safe_color(value, target, against, minimum):
    # Preserve the hue as far as the contrast threshold allows.
    for step in range(21):
        color = _mix(value, target, step / 20)
        if _ratio(color, against) >= minimum:
            return color
    return target


def _palette(spec):
    surface, raw = spec['surface'], spec['accent']
    light = _luma(surface) > .18
    paper, ink = ('#ffffff', '#101820') if light else ('#000000', '#f8fbff')
    panel = _safe_color(surface, paper, ink, 11)
    solid = _safe_color(raw, '#000000', '#ffffff', 4.6)
    tint = _mix(panel, raw, .14)
    control = _mix(panel, ink, .05)
    return dict(panel=panel, base=control, ink=ink, field=_mix(panel, paper, .34),
                control=control, hover=_mix(panel, ink, .1), tint=tint,
                muted=_mix(panel, ink, .84), border=_mix(panel, ink, .28),
                track=_mix(panel, ink, .62), focus=_safe_color(raw, ink, panel, 3.5),
                accent=_safe_color(raw, ink, tint, 5), solid=solid,
                pressed=_mix(solid, '#000000', .18))


def _set_custom(spec):
    global _custom
    _custom = spec
    if spec:
        _PALETTES['custom'] = _palette(spec)
    else:
        _PALETTES.pop('custom', None)


def _tinted_edge():
    p = _PALETTES['custom']
    return _mix(p['panel'], _custom['accent'], .0014 * _custom['gradient'])


def _skin(template):
    return Template(template).substitute(_PALETTES[_theme_code])


_CONTROLS = """
QFrame#studioDock {background:$panel;border:1px solid $border;border-radius:15px;}
QFrame#studioDock QToolButton {background:transparent;border:1px solid transparent;
    border-radius:10px;padding:0;color:$ink;}
QFrame#studioDock QToolButton:hover {background:$hover;}
QFrame#studioDock QToolButton:focus {background:$tint;border-color:$focus;}
QFrame#studioDock QToolButton:pressed {background:$tint;}
QFrame#studioDock QToolButton[restoring="true"] {background:$tint;color:$accent;}
QFrame#studioDock QToolButton[restoring="true"]:hover {background:$hover;}
QMainWindow, QDialog, QWidget#studioRoot, QTabWidget::pane, QTabWidget#studioTabs::pane,
QScrollArea, QScrollArea>QWidget>QWidget, QWidget#appearanceFields {
    background:$base; color:$ink; border:0;}
QWidget, QDialog QLabel {color:$ink; selection-background-color:$solid; selection-color:white;}
QFrame#workspaceHeader, QFrame#workspaceFooter, QFrame#workspaceOptions,
QFrame#workspaceMapBar {background:$panel; border:0; color:$ink;}
QFrame#workspaceHeader {border-bottom:1px solid $border;}
QFrame#workspaceFooter {border-top:1px solid $border;}
QLabel#studioMuted {background:transparent;color:$muted;}
QLabel#workspaceStatus, QLabel#workspaceTerrainQuality, QLabel#mapAttribution, QLabel#workspacePreviewNote {background:$panel;color:$muted;border-color:$border;}
QLabel#studioMetric, QLabel#workspaceMapTitle {color:$ink;}
QLabel#title {font-size:19px; padding:1px 4px; font-weight:700; color:$ink;}
QLabel#appearanceTitle {font-size:17px;font-weight:600;color:$accent;}
QLabel#startupPreviewArea {background:$base;border:1px solid $border;border-radius:8px;}
QLabel#studioLegend {background:#222a34;color:#f3f6fa;border:1px solid #455061;border-radius:7px;padding:6px;}
QFrame#workspaceHeader QPushButton, QFrame#workspaceHeader QToolButton {
    color:$ink; background:$control; border:1px solid $border; border-radius:7px;
    padding:7px 10px; font-size:13px; font-weight:500;}
QFrame#workspaceHeader QPushButton#workspaceNav {background:transparent; color:$muted;
    border:1px solid transparent; padding:7px; font-size:13px; font-weight:600;}
QFrame#workspaceHeader QPushButton#workspaceNav:checked,
QFrame#workspaceHeader QToolButton:checked,
QFrame#workspaceHeader QPushButton#licenseMenu {background:$tint;border:1px solid $focus;color:$accent;}
QFrame#workspaceHeader QPushButton:hover, QFrame#workspaceHeader QToolButton:hover,
QFrame#workspaceHeader QPushButton:focus, QFrame#workspaceHeader QToolButton:focus {
    background:$hover; border-color:$focus; color:$ink;}
QFrame#workspaceHeader QLabel#licenseBadge {font-size:12px;color:$accent;}
QFrame#workspaceMapTools {background:$panel; border:1px solid $border; border-radius:12px;}
QFrame#workspaceMapTools QToolButton {background:transparent; border:1px solid transparent;
    border-radius:7px; color:$ink; padding:0; font-size:18px;}
QFrame#workspaceMapTools QToolButton:checked {background:$tint; color:$accent;}
QFrame#workspaceMapTools QToolButton:hover, QFrame#workspaceMapTools QToolButton:focus {
    background:$hover; border-color:$focus;}
QFrame#workspaceMapTools QToolButton#toolsToggle:checked {background:$control; color:$muted;}
QFrame#workspaceMapTools QToolButton#toolsToggle:hover {background:$hover; color:$ink;}
QPushButton#drawerToggle {background:#222a34;border:1px solid #637284;border-radius:10px;padding:0;}
QPushButton#drawerToggle:checked, QPushButton#drawerToggle:hover {background:#12544e;border-color:#64e0c3;}
QFrame#workspaceOptions {padding:3px;}
QFrame#workspaceOptions QToolButton {background:$control; color:$ink; border:1px solid $border;
    padding:5px 8px; border-radius:6px;}
QFrame#workspaceOptions QToolButton:checked {background:$tint; color:$accent;}
QProgressBar#taskProgress {background:$border;border:0;}
QProgressBar#taskProgress::chunk {background:$focus;}
QWidget#studioQueue, QWidget#studioSummary {background:$panel;border:1px solid $border;border-radius:9px;}
QPushButton, QToolButton {background:$control;color:$ink;border:1px solid $border;padding:7px 11px;border-radius:7px;}
QPushButton:hover, QPushButton:focus, QToolButton:hover, QToolButton:focus {background:$hover;border-color:$focus;}
QPushButton:pressed, QToolButton:pressed, QToolButton:checked {background:$tint;color:$accent;}
QPushButton:disabled, QToolButton:disabled {background:$control;color:$muted;border-color:$border;}
QPushButton#apply, QDialog QPushButton#apply, QPushButton#run {background:$solid;color:white;border:1px solid $solid;font-weight:600;}
QPushButton#apply:hover, QDialog QPushButton#apply:hover, QPushButton#run:hover {background:$pressed;border-color:$focus;}
QPushButton#apply:focus, QDialog QPushButton:focus, QPushButton#run:focus {border:2px solid $focus;}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QListWidget {
    background:$field;color:$ink;border:1px solid $border;border-radius:6px;padding:6px 9px;
    selection-background-color:$solid;selection-color:white;alternate-background-color:$base;}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {border-color:$focus;}
QMenu, QComboBox QAbstractItemView {background:$panel;color:$ink;
    border:1px solid $border; padding:5px; selection-background-color:$solid; selection-color:white;}
QMenu::item {padding:8px 19px;border-radius:5px;}
QMenu::item:selected, QTabBar::tab:selected {background:$solid; color:white;}
QMenu::item:disabled {color:$muted;}
QMenu::separator {height:1px;background:$border;margin:4px 9px;}
QToolTip {background:$panel;color:$ink;border:1px solid $border;padding:6px;}
QScrollBar:vertical {width:11px;background:$panel;}
QScrollBar::handle:vertical {background:$track;border-radius:4px;min-height:22px;}
QScrollBar::handle:vertical:hover {background:$focus;}
QTabBar::tab, QGroupBox {background:$control;color:$ink;border-color:$border;}
QGroupBox::title {color:$accent;}
QSplitter::handle {background:$border;}
QDialog#themeSettings QTabBar::tab {padding:7px 16px;margin:0 2px 5px;border-radius:6px;
    color:$muted;background:$control;border:1px solid $border;}
QDialog#themeSettings QTabBar::tab:selected {color:$accent;background:$tint;border-color:$focus;}
QDialog#themeSettings QTabBar::tab:hover {color:$ink;border-color:$focus;}
QDialog#themeSettings QTabWidget::pane {background:transparent;border:0;}
QDialog#themeSettings QSlider::groove:horizontal {height:5px;border-radius:2px;background:$border;}
QDialog#themeSettings QSlider::sub-page:horizontal {background:$focus;border-radius:2px;}
QDialog#themeSettings QSlider::handle:horizontal {background:$accent;width:14px;margin:-5px 0;border-radius:7px;}
QDialog#themeSettings QSlider::handle:horizontal:focus {border:2px solid $focus;}
QToolButton#themeTile {background:$panel; border:2px solid $border; color:$ink; padding:8px; border-radius:11px;}
QToolButton#themeTile:hover, QToolButton#themeTile:focus {background:$hover; border-color:$focus;}
QToolButton#themeTile:checked {background:$tint; border-color:$focus; color:$accent; font-weight:600;}
QToolButton#cinemaExit {background:$panel;border:1px solid $border;color:$ink;}
QToolButton#cinemaExit:focus, QToolButton#cinemaExit:hover {background:$hover;border-color:$focus;}
QLabel#themeSample {background:$panel;color:$ink;border-radius:9px;padding:12px;}
"""

_PANEL = """
QWidget#formPanel {background:$panel;border:1px solid $border;border-radius:12px;}
QWidget#formPanel QScrollArea, QWidget#formPanel QScrollArea>QWidget>QWidget {background:$panel;border:0;}
QWidget#formPanel QLabel {color:$ink;background:transparent;}
QWidget#formPanel QLabel#studioMuted {color:$muted;}
QWidget#formPanel QLabel#studioSectionTitle {font-weight:700;font-size:17px;color:$ink;}
QWidget#formPanel QGroupBox {background:$panel;color:$ink;
    border:0;padding:18px 1px 3px;margin-top:10px;}
QWidget#formPanel QGroupBox::title {color:$accent;background:$panel;padding:0 3px;}
QWidget#formPanel QPushButton {padding:6px 8px;}
QWidget#formPanel QPushButton#closeDrawer {background:transparent;border:0;padding:0;color:$ink;font-size:20px;}
QWidget#formPanel QPushButton#closeDrawer:hover {background:$hover;}
QWidget#formPanel QPushButton#sectionPill {background:$control;color:$ink;border-color:$border;padding:6px 4px;font-size:13px;}
QWidget#formPanel QPushButton#sectionPill:checked {background:$tint;color:$accent;border-color:$focus;}
QWidget#formPanel QPushButton#run {padding:8px 10px;}
QWidget#formPanel QLineEdit,QWidget#formPanel QSpinBox,QWidget#formPanel QDoubleSpinBox,
QWidget#formPanel QComboBox {padding:6px;}
QWidget#formPanel QCheckBox::indicator {background:$field; border:1px solid $track; border-radius:4px;}
QWidget#formPanel QCheckBox::indicator:checked {background:$focus; border:3px solid $solid;}
QWidget#formPanel QWidget#studioSummary {background:$field;}
"""

DRAWER = _skin(_PANEL)


def _glass_supported():
    """Check the current session's visual effects only. Never access desktop pixels."""
    if W.QApplication.platformName() != 'windows':
        return False
    try:
        import ctypes
        import winreg

        class HighContrast(ctypes.Structure):
            _fields_ = [('size', ctypes.c_uint), ('flags', ctypes.c_uint), ('scheme', ctypes.c_void_p)]

        settings = HighContrast()
        settings.size = ctypes.sizeof(settings)
        ok = ctypes.windll.user32.SystemParametersInfoW(0x0042, settings.size, ctypes.byref(settings), 0)
        if not ok or settings.flags & 1:  # SPI_GETHIGHCONTRAST, HCF_HIGHCONTRASTON
            return False
        enabled = ctypes.c_int()
        if ctypes.windll.dwmapi.DwmIsCompositionEnabled(ctypes.byref(enabled)) or not enabled.value:
            return False
        path = r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_QUERY_VALUE) as key:
            value, kind = winreg.QueryValueEx(key, 'EnableTransparency')
            return kind == winreg.REG_DWORD and value == 1
    except (ImportError, AttributeError, OSError, ValueError):
        return False


_low_power = None


def low_power():
    return _low_power if _low_power is not None else _read('power') == 'on'


def _set_power(window, checked):
    global _low_power
    if not _write('power', 'on' if checked else 'off'):
        window.power_action.setChecked(_low_power)
        _warning(window)
        return
    _low_power = checked
    _refresh_chrome()


def glass_enabled():
    return (_glass_preference and _glass_capable and not low_power() and
            (_theme_code != 'custom' or _custom['transparency'] > 0))


def _tint():
    # Translucent fill only. Text and input controls always remain fully opaque.
    color = G.QColor(_PALETTES[_theme_code]['panel'])
    stops = []
    amount = _custom['transparency'] if _theme_code == 'custom' else 12
    for offset, fraction in ((0, .3), (.45, 1), (1, .65)):
        if offset == 1 and _theme_code == 'custom':
            color = G.QColor(_tinted_edge())
        alpha = 255 - round(2.55 * amount * fraction)
        stops.append(f'stop:{offset} rgba({color.red()},{color.green()},{color.blue()},{alpha})')
    return 'qlineargradient(x1:0, y1:0, x2:1, y2:1, ' + ', '.join(stops) + ')'


def _surfaces(window):
    panel = window.form_panel
    tools = window.findChild(W.QFrame, 'workspaceMapTools')
    sheet = _skin(_PANEL)
    if glass_enabled():
        sheet += ('QWidget#formPanel {background:' + _tint() + ';border-top-color:rgba(255,255,255,112);}'
                  'QWidget#formPanel QScrollArea, QWidget#formPanel QScrollArea>QWidget,'
                  'QWidget#formPanel QScrollArea>QWidget>QWidget, QWidget#formPanel QGroupBox,'
                  'QWidget#formPanel QGroupBox::title {background:transparent;}')
    panel.setStyleSheet(sheet)
    for widget in (panel, tools):
        if widget is None:
            continue
        effect = widget.graphicsEffect()
        if glass_enabled() and effect is None:
            effect = W.QGraphicsDropShadowEffect(widget)
            effect.setObjectName('studioShadow')
            effect.setBlurRadius(17)
            effect.setOffset(0, 4)
            effect.setColor(G.QColor(3, 11, 23, 94))
            widget.setGraphicsEffect(effect)
        elif not glass_enabled() and effect and effect.objectName() == 'studioShadow':
            widget.setGraphicsEffect(None)


def _refresh_glass():
    global _glass_capable
    before = glass_enabled()
    _glass_capable = _glass_supported()
    if before != glass_enabled():
        _refresh_chrome()


def _set_glass(window, checked):
    global _glass_preference, _glass_capable
    if not _write('glass', 'on' if checked else 'off'):
        window.glass_action.setChecked(_glass_preference)
        _warning(window)
        return
    _glass_preference = checked
    _glass_capable = _glass_supported()
    _refresh_chrome()


def _glass_hint(window, menu):
    fallback = _glass_preference and not glass_enabled()
    menu.setToolTipsVisible(fallback)
    fallback_text = tr('شفافیت در دسترس نیست. پنل‌ها به‌صورت یکدست نمایش داده می‌شوند.',
                       'Transparency is unavailable. Panels will use solid fills.')
    window.glass_action.setToolTip(fallback_text if fallback else window.glass_action.text())


def theme(original=''):
    family = font_family()
    controls = _skin(_CONTROLS)
    if _theme_code == 'custom':
        panel = _PALETTES['custom']['panel']
        gradient = f'qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {panel},stop:1 {_tinted_edge()})'
        controls += 'QFrame#workspaceHeader, QDialog#themeSettings {background:' + gradient + ';}'
    if glass_enabled():
        controls += ('QFrame#workspaceMapTools {background:' + _tint() + ';border-top-color:rgba(255,255,255,112);}')
    return re.sub(r'font-family:[^;}]*;?', '', original) + controls + '\nQWidget {font-family:"' + family + '";}\n'


def motion_allowed():
    from studio_splash import reduced_motion
    return not reduced_motion() and not low_power()


class _ExitSurface(W.QWidget):
    """Brief paint-only tail inside the workspace. Never delays a close or keeps a popup alive."""
    def __init__(self, host, popup):
        super().__init__(host)
        self.setObjectName('displayExitSurface')
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.setAttribute(C.Qt.WA_NoSystemBackground)
        self.setFocusPolicy(C.Qt.NoFocus)
        # Only the built-in settings widgets are eligible. Render in memory,
        # never read the screen, the map, an owner image or a system prompt.
        self.image = popup.grab()
        self.amount = popup.windowOpacity()
        self.setGeometry(C.QRect(host.mapFromGlobal(popup.mapToGlobal(C.QPoint())), popup.size()))
        self.clock = C.QVariantAnimation(self)
        self.clock.setStartValue(self.amount)
        self.clock.setEndValue(0.)
        self.clock.setEasingCurve(C.QEasingCurve.InOutSine)
        self.clock.setDuration(105)
        self.clock.valueChanged.connect(self._draw)
        self.clock.finished.connect(self.retire)
        self.show()
        self.raise_()
        self.clock.start()

    def _draw(self, a):
        self.amount = a
        self.update()

    def paintEvent(self, _):
        p = G.QPainter(self)
        try:
            p.setOpacity(self.amount)
            p.drawPixmap(0, round(3*(1-self.amount)), self.image)
        finally:
            p.end()

    def retire(self):
        self.clock.stop()
        self.hide()
        self.image = G.QPixmap()
        self.deleteLater()


def _popup_motion(widget, opening):
    # Leave native dialogs, data menus and every license prompt alone.
    if isinstance(widget, W.QMenu):
        owner = widget.parentWidget()
        while isinstance(owner, W.QMenu):
            owner = owner.parentWidget()
        if not isinstance(owner, W.QToolButton) or owner.objectName() != 'displaySettings':
            return
    elif isinstance(widget, (ThemeDialog, FontDialog)):
        owner = widget.parentWidget()
    else:
        return
    if owner is None or W.QApplication.closingDown():
        return
    host = owner.window()
    active = getattr(widget, '_entry_fade', None)
    if active is not None:
        active.stop()
        active.deleteLater()
        widget._entry_fade = None
    for tail in host.findChildren(_ExitSurface, options=C.Qt.FindDirectChildrenOnly):
        tail.retire()
    if not host.isVisible() or not motion_allowed():
        if active is not None:
            widget.setWindowOpacity(1.)
        return
    if opening:
        fade = widget._entry_fade = C.QPropertyAnimation(widget, b'windowOpacity', widget)
        fade.setStartValue(.62)
        fade.setEndValue(1.)
        fade.setDuration(135)
        fade.setEasingCurve(C.QEasingCurve.OutSine)
        fade.start()
    elif active is not None:
        _ExitSurface(host, widget)
        widget.setWindowOpacity(1.)


class _DisplayEvents(C.QObject):
    def eventFilter(self, obj, event):
        if event.type() in (C.QEvent.Show, C.QEvent.Hide) and isinstance(obj, (W.QMenu, W.QDialog)):
            _popup_motion(obj, event.type() == C.QEvent.Show)
        # Qt constructs standard prompts during a static getText/warning call.
        # Decorate only their own labels, never the value entered by a person.
        if event.type() == C.QEvent.Show and isinstance(obj, (W.QMessageBox, W.QInputDialog)):
            if obj.property("studioLicensePrompt") or obj.styleSheet():
                return False
            obj.setLayoutDirection(direction())
            obj.setStyleSheet(theme())
            obj.setWindowTitle(label(obj.windowTitle()))
            if isinstance(obj, W.QMessageBox):
                obj.setText(label(obj.text()))
            else:
                obj.setLabelText(label(obj.labelText()))
            if not english():
                for button in obj.findChildren(W.QPushButton):
                    text = button.text().replace('&', '')
                    translated = {'OK': 'تأیید', 'Cancel': 'انصراف', 'Yes': 'بله', 'No': 'خیر'}
                    if text in translated:
                        button.setText(translated[text])
        return False

def label(text):
    return _TEXT.get(text, text) if english() else text


_TEXT = {
    "تم رابط…": "Interface theme…",
    "پنل‌های شیشه‌ای": "Glass UI",
    "حالت کم‌مصرف": "Low power",
    "اکشن‌ها": "Actions",
    "نمایش یا بستن تنظیمات تحلیل": "Open or close analysis settings",
    "تنظیمات تحلیل": "Analysis settings",
    "تحلیل میدان دید": "Viewshed settings",
    "بستن تنظیمات": "Close settings",
    "داده‌های ورودی  ·  ۱": "1  ·  Input data",
    "فایل نقاط": "Points file",
    "افزودن به صف…": "Add to queue…",
    "حذف از صف": "Remove",
    "خواندن ستون‌های اتریبیوت": "Read attribute fields",
    "همهٔ نقاط فایل پردازش می‌شوند.": "All points in this file will be processed.",
    "آزیموت شروع و پایان": "Start and end azimuths",
    "جهت آنتن و پهنای قطاع": "Antenna direction and sector width",
    "دایرهٔ کامل": "Full circle",
    "تعریف قطاع": "Sector definition",
    "ستون آزیموت شروع": "Start azimuth field",
    "ستون آزیموت پایان": "End azimuth field",
    "نمونه: ۳۵۰٫۵، 350:30:00 یا N45E\n۳۵۰ تا ۲۰ از شمال عبور می‌کند؛ شروع و پایان برابر یعنی دایرهٔ کامل.": "Example: 350.5, 350:30:00 or N45E\n350 to 20 crosses north. Matching start and end angles mean a full circle.",
    "مدل ارتفاعی DEM": "Elevation model (DEM)",
    "واحد ارتفاع پیکسل‌های DEM": "DEM elevation unit",
    "همهٔ نقاط": "All points",
    "فقط FID؛ منفی یک = همه": "FID only (−1 for all)",
    "اعمال تنظیمات تصویر Global Mapper برای FID=1": "Apply Global Mapper image settings to FID 1",
    "شعاع و ارتفاع‌های بالای زمین": "Radius and heights above ground",
    "شعاع قطاع": "Sector radius",
    "فرستنده / ناظر در محل نقطه، بالای DEM": "Transmitter / observer above DEM at point",
    "گیرنده روی سلول‌های اطراف، بالای DEM": "Receiver above DEM on surrounding cells",
    "Transmitter Elevation → ارتفاع فرستنده در نقطه\nReceiver Elevation → ارتفاع گیرنده در هر سلول مقصد": "Transmitter elevation at the point\nReceiver elevation at each destination cell",
    "برد / شعاع از ستون": "Range / radius field",
    "فرستنده از ستون": "Transmitter field",
    "گیرنده از ستون": "Receiver field",
    "واحد هر ستون را کنار همان پارامتر انتخاب کنید. نام ستون و واحد برای فایل‌های بعدی ذخیره می‌شوند.": "Select the unit beside each parameter. Field names and units are saved for subsequent files.",
    "سرعت و تفکیک مکانی": "Speed and resolution",
    "اندازهٔ پیکسل، متر؛ صفر = خودکار": "Pixel size in meters (0 for automatic)",
    "خودکار": "Automatic",
    "تفکیک اصلی DEM": "Native DEM resolution",
    "سریع: پیکسل ۲ برابر درشت‌تر": "Fast · twice the pixel size",
    "سریع‌تر: پیکسل ۴ برابر درشت‌تر": "Faster · four times the pixel size",
    "حالت تفکیک": "Resolution",
    "Atmospheric Correction (ضریب شعاع مؤثر k)": "Atmospheric correction (effective radius factor k)",
    "سیستم مختصات شیپ‌فایل ورودی": "Input shapefile CRS",
    "EPSG خروجی؛ صفر = ورودی": "Output EPSG (0 for input)",
    "پیکسل درشت‌تر سریع‌تر است و جزئیات کمتری نگه می‌دارد. نتیجهٔ موتور GDAL ممکن است با Esri یا Global Mapper تفاوت داشته باشد.": "Larger pixels reduce detail and processing time. GDAL results may differ from Esri or Global Mapper.",
    "پیکسل خودکار برای شبکهٔ بزرگ (کاهش جزئیات)": "Automatic pixels for large grids (less detail)",
    "سقف شبکهٔ هر نقطه، میلیون سلول": "Grid limit per point in millions of cells",
    "برای حفظ پیکسل درخواستی، تنظیم خودکار را خاموش و سقف را افزایش دهید. شبکهٔ بزرگ حافظه و زمان بیشتری مصرف می‌کند؛ این عدد سقف مصرف RAM نیست.": "To retain the requested pixel size, turn off automatic sizing and increase the limit. Larger grids require more time and memory. This limit does not cap RAM usage.",
    "محاسبهٔ انحنای زمین و شکست جوی": "Earth curvature and atmospheric refraction",
    "۱٫۳۳۳۳۳ مستقیماً مانند تصویر وارد می‌شود؛ ضریب انحنای GDAL برابر ۱/k است. این مقدار با ضریب شکست ۰٫۱۳ فرق دارد.": "Enter 1.33333 as shown. The GDAL curvature coefficient is 1/k and differs from the refraction coefficient of 0.13.",
    "نامعلوم؛ مسیر خلأ DEM قابل‌دید محسوب نشود": "Unknown · exclude paths through DEM gaps",
    "Treat Missing Elevations as Ocean — ارتفاع صفر": "Treat missing elevations as ocean (zero)",
    "ارتفاع‌های ناموجود": "Missing elevations",
    "خروجی": "Output",
    "پوشهٔ ذخیره": "Save folder",
    "تولید coverage.shp با ادغام پوشش نقاط (زمان بیشتر)": "Create merged coverage.shp (slower)",
    "خروجی اصلی: visible.shp، فقط محدودهٔ قابل‌دید\nvisibility.shp: هر سه کلاس دیدپذیری\nsectors.shp: فقط مرز تحلیل؛ برای نمایش ویوشد visible.shp را باز کنید.": "visible.shp contains visible areas only.\nvisibility.shp includes all three classes.\nsectors.shp only shows boundaries. Open visible.shp to see the viewshed.",
    "نام پیش‌فرض از FID": "Default name from FID",
    "ستون نام نقطه برای name": "Point name field",
    "برای هر نقطه یک شیپ‌فایل قابل‌دید مستقل": "Separate visibility shapefile for each point",
    "بدون تیک: یک شیپ کلی با نام انتخابی شما\nبا تیک: نام فایل مرجع-نام نقطه-ارتفاع فرستنده.shp\nارتفاعِ نام فایل بر حسب متر است؛ نام تکراری با FID متمایز می‌شود. لایه‌های کمکی در details ذخیره می‌شوند.": "Unchecked: one shapefile with your chosen name.\nChecked: source-point-transmitter height.shp\nHeight in meters. FIDs distinguish duplicates. Extra layers go in details.",
    "نام پیش‌فرض: visible.shp": "Default: visible.shp",
    "ستون نام فایل خروجی مشترک": "Shared output filename field",
    "مقدار دلخواه برای نام فایل": "Custom filename",
    "برای یک شیپ کلی، ابتدا ستون و سپس یکی از مقدارهای همان ستون را انتخاب کنید. این نام فایل است؛ نام نقاط در اتریبیوت‌ها جداگانه حفظ می‌شود.": "For a single shapefile, choose a field and one of its values for the filename. Attributes keep the individual point names.",
    "داده‌ها": "Data",
    "پارامترها": "Parameters",
    "پیشرفته": "Advanced",
    "نقشهٔ پروژه": "Project map",
    "نمایش ▾": "View ▾",
    "صف پردازش": "Queue",
    "فقط محدودهٔ قابل‌دید — فیروزه‌ای": "Visible only · turquoise",
    "همهٔ کلاس‌ها — قابل‌دید، پنهان، نامعلوم": "All classes · visible, hidden, unknown",
    "پیش‌نمایش هر نقطه پس از محاسبه نمایش داده می‌شود.": "Each preview appears after processing.",
    "تمام نقشه": "Fit map",
    "نمای نقاط": "Show points",
    "بزرگ‌نمایی": "Zoom in",
    "کوچک‌نمایی": "Zoom out",
    "نمای تمام‌صفحه · F11": "Full screen · F11",
    "تمام‌صفحه": "Full screen",
    "مقایسهٔ کشویی پس از دریافت نتیجه": "Compare results with a slider",
    "مقایسهٔ کشویی": "Compare",
    "استودیو زمین": "Terrain Studio",
    "استودیو زمین • Ultra 3D": "Terrain Studio • Ultra 3D",
    "پس‌زمینه ▾": "Basemap ▾",
    "زمین برجسته از DEM…": "Relief from DEM…",
    "نقشهٔ محلی…": "Local map…",
    "نقشهٔ پیش‌فرض": "Default map",
    "پله‌های مساوی ارتفاع": "Equal elevation intervals",
    "نمایش بازه‌های ارتفاعی با مرز رنگی و فاصلهٔ مساوی بر حسب متر": "Display colored elevation bands at equal intervals in meters",
    "رنگ ارتفاع • نمای کلی و جزئیات متری…": "Elevation colors • Overview and detail…",
    "استودیو زمین • Ultra 3D…": "Terrain Studio • Ultra 3D…",
    "نقشهٔ پس‌زمینه یا زمین برجسته از DEM": "Basemap or relief from DEM",
    "پوشش دید": "Visibility",
    "نمایش یا پنهان‌کردن لایهٔ نتیجه، بدون تغییر تحلیل": "Show or hide the result layer without changing the analysis",
    "نام‌ها": "Labels",
    "نمایش نام کشورها و عوارض نقشه": "Show country and feature names",
    "جزئیات DEM هنگام زوم": "DEM detail on zoom",
    "ناحیهٔ قابل‌مشاهده با وضوح نزدیک‌تر به دادهٔ اصلی خوانده می‌شود؛ محاسبه عوض نمی‌شود.": "Zoomed areas use a resolution closer to the original data. Calculations stay the same.",
    "نمای کلی": "Overview",
    "<span style=\"color:#35e1c2\">■</span> قابل‌دید &nbsp;&nbsp; <span style=\"color:#dc6491\">■</span> پنهان &nbsp;&nbsp; <span style=\"color:#a692f2\">■</span> نامعلوم": "<span style=\"color:#35e1c2\">■</span> Visible &nbsp;&nbsp; <span style=\"color:#dc6491\">■</span> Hidden &nbsp;&nbsp; <span style=\"color:#a692f2\">■</span> Unknown",
    "نقشهٔ ارسالی کاربر: area و point • WGS 84 • آفلاین": "User map • area and point • WGS 84 • Offline",
    "نقشهٔ آفلاین و موقعیت نقاط": "Offline map and points",
    "تصویر نتیجهٔ نقطهٔ انتخابی": "Selected point preview",
    "فیروزه‌ای: قابل‌دید • بدون رنگ: سایر نواحی • خروجی: visible.shp": "Turquoise indicates visible areas. Other areas are clear. Output file: visible.shp",
    "نقشه": "Map",
    "گزارش اجرا": "Log",
    "اجرای تحلیل": "Run analysis",
    "اجرای تحلیل و تولید شیپ‌فایل": "Run analysis and create shapefile",
    "لغو": "Cancel",
    "باز کردن پوشهٔ نتیجه": "Open result folder",
    "ذخیرهٔ گزارش": "Save log",
    "باز کردن خروجی": "Open output",
    "آماده": "Ready",
    "تعیین رمز مدیر": "Set administrator password",
    "رمز دلخواه مدیر این دستگاه را وارد کنید (حداقل ۵ نویسه):": "Enter the administrator password for this device (at least 5 characters).",
    "تکرار رمز مدیر": "Confirm administrator password",
    "همان رمز را دوباره وارد کنید:": "Enter the same password again.",
    "رمزها یکسان نیستند.": "Passwords do not match.",
    "رمز مدیر": "Administrator password",
    "ورود مدیر": "Administrator sign-in",
    "برای شخصی‌سازی رابط، رمز مدیر را وارد کنید:": "Enter the administrator password to customize the interface.",
    "رمز مدیر صحیح نیست.": "Incorrect administrator password.",
    "نقشهٔ آفلاین دلخواه": "Choose offline map",
    "لایهٔ نقشه": "Map layer",
    "لایهٔ مورد نظر:": "Choose a layer",
    "فایل نقشه قابل‌خواندن نیست.": "Cannot read this map file.",
    "سیستم مختصات نقشه": "Map coordinate system",
    "فایل CRS ندارد. کد EPSG واقعی آن را وارد کنید (حدس نزنید):": "This file has no CRS. Enter its actual EPSG code. Do not guess.",
    "انتخاب GeoTIFF ارتفاعی برای نمای برجسته": "Select an elevation GeoTIFF for relief",
    "پس از پایان بارگذاری نقشه، دوباره امتحان کنید.": "Wait for the map to load, then try again.",
    "فایل باید یک GeoTIFF تک‌باندِ ارتفاعی باشد.": "Choose a single-band elevation GeoTIFF.",
    "سیستم مختصات فایل ارتفاع": "Elevation coordinate system",
    "کد EPSG واقعی این فایل را وارد کنید:": "Enter the actual EPSG code for this file.",
    "زمین برجسته": "Relief",
    "ستون جهت آنتن": "Antenna direction field",
    "ستون پهنای قطاع (درجه)": "Sector width field (degrees)",
    "آزیموت‌ها ساعت‌گرد از شمال هستند. شروع و پایان برابر یعنی دایرهٔ کامل.": "Azimuths run clockwise from north. Identical start and end angles mean a full circle.",
    "قطاع به دو سوی جهت آنتن گسترده می‌شود. پهنای ۳۶۰ درجه یعنی دایرهٔ کامل.": "The sector extends on both sides of the antenna direction. 360 degrees means a full circle.",
    "همهٔ جهت‌ها تا شعاع انتخاب‌شده محاسبه می‌شوند.": "All directions within the chosen radius will be processed.",
    "پوشهٔ خروجی": "Output folder",
    "ظاهر برنامه  •  Fast Viewshed Studio Ultra": "Appearance  •  Fast Viewshed Studio Ultra",
    "ظاهر محیط کار": "Workspace appearance",
    "عنوان نوار بالا": "Header title",
    "اندازهٔ متن": "Text size",
    "رنگ اصلی": "Accent",
    "رنگ خطوط نقشه": "Map outlines",
    "رنگ داخل محدوده‌ها": "Area fill",
    "رنگ پس‌زمینهٔ نقشه": "Map background",
    "لوگوی همراه برنامه": "Bundled logo",
    "لوگوی شروع": "Startup logo",
    "انتخاب لوگوی همراه برنامه…": "Choose a startup logo…",
    "تصویر انتخابی مالک": "Owner-selected image",
    "برای حفظ رمز فعلی خالی بگذارید": "Leave blank to keep your password",
    "رمز جدید مدیر (حداقل ۵ نویسه)": "New administrator password (at least 5 characters)",
    "تکرار رمز جدید": "Confirm new password",
    "لوگوی صفحهٔ شروع در ابزار ساخت مالک انتخاب می‌شود. آیکون برنامه ثابت است.": "The owner chooses the startup logo in the build tool. The application icon is fixed.",
    "لوگو در پوشهٔ Branding کنار برنامه ذخیره می‌شود و از اجرای بعد در صفحهٔ شروع دیده می‌شود. برای انتقال، کل پوشهٔ برنامه را کپی کنید. رمز فقط از بخش شخصی‌سازی داخل برنامه محافظت می‌کند، نه از دسترسی مستقیم به فایل‌ها.": "The logo is stored in Branding next to the program and appears on the next start. To transfer it, copy the entire program folder. The password protects in-app personalization only. It does not restrict access to files.",
    "ذخیره": "Save",
    "انصراف": "Cancel",
    "لوگوی اختصاصی": "Custom logo",
    "لوگو": "Logo",
    "این تصویر قابل‌خواندن نیست.": "Cannot read this image.",
    "رمز حداقل ۵ نویسه باشد و تکرار آن یکسان باشد.": "Enter a matching password of at least 5 characters.",
    "ذخیرهٔ تنظیمات": "Save settings",
    "تنظیمات قبلی حفظ شد. فضای خالی و اجازهٔ نوشتن در پوشهٔ تنظیمات را بررسی کنید.": "Previous settings were kept. Check available space and write permission in the settings folder.",
    "فایل اکشن‌های ذخیره‌شده معتبر نیست.": "Invalid actions file.",
    "خواندن اکشن‌های ذخیره‌شده ممکن نشد. ": "Could not read saved actions. ",
    "نام اکشن جدید": "New action name",
    "●  ضبط": "●  Record",
    "■  توقف و ذخیره": "■  Stop and save",
    "▶  اجرای اکشن و ذخیره برای فایل‌های انتخابی": "▶  Run action and save for selected files",
    "هنگام ضبط، تنظیمات و هر بار محاسبه به ترتیب ذخیره می‌شوند. اگر محاسبه‌ای ضبط نکنید، اکشن در پایان هر فایل یک بار محاسبه می‌کند.": "Recording saves settings and processing steps in sequence. Without a recorded run, the action runs once at the end of each file.",
    "فاصلهٔ نمونه‌برداری (Sample Spacing)": "Sample spacing",
    "پیکسل یکسان": "Equal pixels",
    "درجهٔ قوسی (WGS 84)": "Degrees (WGS 84)",
    "متر": "Meters",
    "واحد سیستم مختصات خروجی": "Output CRS unit",
    "روش تعیین فاصله": "Spacing method",
    "فاصلهٔ کوچک‌تر، نمونه‌های ارتفاعی بیشتر و زمان محاسبهٔ طولانی‌تری دارد. فاصلهٔ زمینی هر محور در محل نقطه محاسبه می‌شود.": "Smaller spacing samples more elevation values and takes longer. Ground distances are evaluated at each point.",
    "درجهٔ قوسی": "Degrees",
    "شیپ‌فایل یا EPSG را انتخاب کنید": "Select a shapefile or EPSG",
    "فوت": "Feet",
    "فوت نقشه‌برداری آمریکا": "US survey feet",
    "واحد نامشخص": "Unknown unit",
    "خلاصه": "Summary",
    "۰ فایل  ·  ۰ خروجی": "0 files  ·  0 outputs",
    "در صف": "Queued",
    "در حال پردازش": "Processing",
    "انجام شد": "Complete",
    "خطا": "Error",
    "لغو شد": "Canceled",
    "هنوز فایلی به صف اضافه نشده.": "No files in the queue yet.",
    "وضعیت صف پردازش": "Queue status",
    "تنظیمات ▾": "Settings ▾",
    "زبان، قلم و ظاهر": "Language, font and appearance",
    "حرکت نرم پس از رها کردن ماوس": "Glide after mouse release",
    "نوار ابزار شناور": "Dynamic Dock",
    "نمای سینمایی": "Cinematic view",
    "استودیوی آغاز…": "Splash Studio…",
    "خاموش": "Off",
    "ملایم": "Gentle",
    "متعادل": "Balanced",
    "قوی": "Strong",
    "قلم رابط…": "Interface font…",
    "ظاهر برنامه…": "Appearance…",
    "محور X": "X axis",
    "محور Y": "Y axis",
    "انتخاب یک یا چند فایل نقاط": "Select one or more point files",
    "فایل نقاط را انتخاب کنید.": "Select a points file.",
    "کیلومتر": "Kilometers",
    "مایل": "Miles",
    "حداکثر شعاع: ۵۰۰۰ کیلومتر؛ عدد بر حسب واحد انتخاب‌شده است.": "Maximum radius 5,000 km. Enter a value in the selected unit.",
    "در حال پردازش…": "Processing…",
    "درخواست لغو ثبت شد؛ در نخستین نقطهٔ امن متوقف می‌شود…": "Cancellation requested. Stopping at the next safe point…",
    "عملیات کامل نشد؛ گزارش اجرا را بررسی کنید.": "The operation was incomplete. Check the log.",
    "نقشهٔ پیش‌نمایش": "Preview map",
    "در حال خواندن نقشهٔ محلی…": "Reading local map…",
    "DEM · نمای کلی": "DEM · Overview",
    "DEM · بارگذاری جزئیات…": "DEM · Loading detail…",
    "DEM · جزئیات قبلی": "DEM · Previous detail",
    "DEM · جزئیات همین نما": "DEM · Current detail",
    "خطا در نقشهٔ جدید؛ نقشهٔ قبلی حفظ شد.": "Could not load the new map. The previous map was kept.",
    "نقشهٔ پیش‌فرض شما: area و point — فقط پس‌زمینهٔ پیش‌نمایش": "Default map • area and point • Preview only",
    "فیروزه‌ای: قابل‌دید • صورتی: پنهان • بنفش: نامعلوم • سفید: بیرون قطاع": "Turquoise = visible • Pink = hidden • Purple = unknown • White = outside the sector",
    "مرز مقایسهٔ زمین و پوشش دید": "Terrain and coverage divider",
    "مرز را بکشید یا از کلیدهای چپ و راست استفاده کنید": "Drag the divider or use the arrow keys",
    "فقط زمین": "Terrain only",
    "زمین با پوشش دید": "Terrain with coverage",
    "راهنمای ارتفاع بر حسب متر": "Elevation legend in meters",
    "انتخاب…": "Browse…",
    "پیشرفت تحلیل": "Progress",
    "برنامه آماده نشد. فایل نصب همان صادرکننده را باز کنید و «ترمیم» را بزنید.": "The application could not start. Run the installer from the same issuer and choose Repair.",
    "ویندوز اجازهٔ دسترسی نداد. پوشهٔ تنظیمات و دسترسی حساب فعلی را بررسی کنید.": "Windows denied access. Check your account and settings folder permissions.",
    "اعتبارسنجی مجوز انجام نشد. از صادرکنندهٔ اصلی کمک بگیرید. سوابق خود را حذف نکنید.": "License validation failed. Contact the original issuer. Keep your existing records.",
    "پوشهٔ تنظیمات خوانده نشد. دسترسی حساب فعلی را بررسی کنید.": "Cannot read settings. Check your account permissions.",
    "تنظیمات محلی سالم نیست. فایل قبلی نگه داشته شد. از نسخهٔ پشتیبان معتبر تنظیمات استفاده کنید.": "Local settings are damaged. The previous file was kept. Restore a trusted settings backup.",
    "برای حفظ فایل اصلی، تنظیمات از مسیر پیوندی خوانده یا نوشته نشد.": "Settings cannot be opened or saved through a link. The original file was kept.",
    "خواندن فایل تنظیمات ممکن نیست. دسترسی پوشه را بررسی کنید.": "Cannot read settings. Check folder permissions.",
    "حجم تنظیمات بیشتر از حد مجاز است. فایل قبلی حفظ شد.": "Settings exceed the size limit. The previous file was kept.",
    "تلاش‌های ناموفق زیاد است؛ پس از ۳۰ ثانیه دوباره امتحان کنید.": "Too many attempts. Try again in 30 seconds.",
    "رمز حداقل ۵ نویسه داشته باشد.": "The password must contain at least 5 characters.",
    "برای هر نقطهٔ موفق یک فایل نام‌گذاری‌شده؛ لایه‌های کمکی در details ذخیره می‌شوند.": "One named file per successful point. Additional layers are saved in details.",
    "نمایش یا بستن ابزار نقشه": "Show or hide map tools"
}


def _swap(widget, attribute):
    """Only replace known UI strings, remembering each source for an exact round trip."""
    name = 'fa_' + attribute
    current = getattr(widget, attribute)()
    if not current:
        return
    if current in _TEXT:
        source = current
        if source != widget.property(name):
            widget.setProperty(name, source)
    else:
        source = widget.property(name)
        if not source or current != _TEXT.get(source):
            return
    translated = label(source)
    if current != translated:
        getattr(widget, 'set' + attribute[0].upper() + attribute[1:])(translated)


def localize(root):
    root.setLayoutDirection(direction())
    _swap(root, 'windowTitle')
    for widget in root.findChildren(W.QWidget):
        if widget.objectName() in ('title', 'licenseBadge', 'licenseMenu', 'studioIdentity'):
            continue
        if widget is getattr(root, 'logo_label', None) and getattr(root, 'logo_path', ''):
            continue
        _swap(widget, 'toolTip')
        _swap(widget, 'accessibleName')
        if isinstance(widget, (W.QAbstractButton, W.QLabel)):
            _swap(widget, 'text')
        elif isinstance(widget, W.QGroupBox):
            _swap(widget, 'title')
        elif isinstance(widget, W.QLineEdit):
            _swap(widget, 'placeholderText')
        elif isinstance(widget, W.QAbstractSpinBox):
            _swap(widget, 'specialValueText')
    for action in root.findChildren(G.QAction):
        _swap(action, 'toolTip')
        _swap(action, 'text')


class DisplayLabel(W.QLabel):
    """Translate later status messages in place. Never modify their source."""
    def setText(self, value):
        if value in _TEXT:
            self.setProperty('fa_text', value)
        super().setText(label(value))


def _combo_labels(box):
    # Fixed choices selected by ID or index. Leave dynamic file, field, and
    # project selectors unchanged, and suppress all recordable UI events.
    if not box.property('fa_options'):
        box.setProperty('fa_options', [box.itemText(i) for i in range(box.count())])
    with C.QSignalBlocker(box):
        for i, source in enumerate(box.property('fa_options')):
            if source in _TEXT and box.itemText(i) != label(source):
                box.setItemText(i, label(source))


def refresh(window):
    _surfaces(window)
    localize(window)
    window.form_panel.setLayoutDirection(direction())
    for i, title in enumerate(('نقشه', 'گزارش اجرا', 'اکشن‌ها')):
        window.tabs.setTabText(i, label(title))
    for code, action in window.language_actions.items():
        action.setChecked(_language == code)
    for box in (window.inputs['sector_mode'], window.resolution, window.inputs['nodata_policy'],
                window.spacing_box.mode, *window.unit_boxes.values(), window.preview_mode,
                window.view_selector):
        _combo_labels(box)
    for key, title in (('name_field', 'نام پیش‌فرض از FID'),
                       ('combined_name_field', 'نام پیش‌فرض: visible.shp')):
        box = window.inputs[key]
        # Translate only the built-in placeholder, not a user's field name.
        if box.count() and box.itemData(0) == '' and box.itemText(0) in (title, _TEXT[title]):
            with C.QSignalBlocker(box):
                box.setItemText(0, label(title))
    if getattr(window, 'refresh_license_language', None):
        window.refresh_license_language()
    window.drawer_slide.stop()
    window.place_drawer()
    window.drawer_finished()
    if not hasattr(window, 'studio_dock'):
        window.studio_dock = _StudioDock(window)
    window.studio_dock.refresh()


def _warning(parent):
    W.QMessageBox.warning(parent, tr('تنظیمات', 'Settings'),
                          tr('ذخیرهٔ تنظیمات ممکن نشد. دسترسی نوشتن را بررسی کنید.',
                             'Could not save display settings. Check write access and try again.'))


def _choose(window, code):
    if not set_language(code):
        window.language_actions[_language].setChecked(True)
        _warning(window)


def tool_toggle(layout):
    tools = [layout.itemAt(i).widget() for i in range(layout.count())]
    toggle = W.QToolButton()
    toggle.setObjectName('toolsToggle')
    toggle.setToolTip('نمایش یا بستن ابزار نقشه')
    toggle.setAccessibleName(toggle.toolTip())
    toggle.setCheckable(True)
    toggle.setChecked(True)
    toggle.setFixedSize(40, 26)
    toggle.setFocusPolicy(C.Qt.StrongFocus)
    toggle.setArrowType(C.Qt.UpArrow)

    def expand(opened):
        toggle.setArrowType(C.Qt.UpArrow if opened else C.Qt.DownArrow)
        for button in tools:
            button.setVisible(opened)

    toggle.toggled.connect(expand)
    layout.insertWidget(0, toggle)
    return toggle


def _glide_level():
    # The 3.7.4 preference used "on" and "off". Leave it untouched until
    # the owner of this profile picks a level.
    value = _read('glide')
    return value if value in ('off', 'gentle', 'balanced', 'strong') else 'balanced'


def _glide_menu(menu, window):
    glide = menu.addMenu('حرکت نرم پس از رها کردن ماوس')
    glide.setObjectName('glidePreference')
    levels = G.QActionGroup(glide)
    choices = {}
    current = _glide_level()

    def select_motion(action):
        controller = window.map_view.glide
        code = action.data()
        if not _write('glide', code):
            choices[controller.level].setChecked(True)
            _warning(window)
            return
        controller.stop()
        controller.level = code

    for key, text in (('off', 'خاموش'), ('gentle', 'ملایم'), ('balanced', 'متعادل'), ('strong', 'قوی')):
        action = glide.addAction(text)
        action.setActionGroup(levels)
        action.setCheckable(True)
        action.setChecked(key == current)
        action.setData(key)
        choices[key] = action

    def motion_hint():
        from studio_splash import reduced_motion
        hint = tr('با فعال بودن کاهش حرکت ویندوز، حرکت خودکار متوقف می‌ماند.',
                  'Windows reduced motion pauses glide. Your selection is saved.')
        reduced = reduced_motion()
        glide.setToolTipsVisible(reduced)
        for action in choices.values():
            action.setToolTip(hint if reduced else action.text())

    glide.aboutToShow.connect(motion_hint)
    levels.triggered.connect(select_motion)


def _startup_picker(window):
    from studio_splash import choose_startup, logo_image
    mark = window.windowIcon().pixmap(256, 256).toImage()
    prefs = window.preferences
    logo = logo_image(prefs, None) if prefs.logo_locked else mark
    choose_startup(window, mark, logo if not logo.isNull() else mark)


class _DockButton(W.QToolButton):
    """Scalable inline strokes keep the three controls sharp at fractional DPI."""
    def __init__(self, kind, parent):
        super().__init__(parent)
        self.kind = kind
        self.setObjectName('dock' + kind.title())
        self.setFixedSize(38, 38)
        self.setFocusPolicy(C.Qt.StrongFocus)
        self.lift = C.QVariantAnimation(self)
        self.lift.setDuration(130)
        self.lift.setEasingCurve(C.QEasingCurve.OutCubic)
        self.lift.valueChanged.connect(lambda _: self.update())

    def _hover(self, up):
        value = self.lift.currentValue() or 0.
        self.lift.stop()
        if self.isVisible() and motion_allowed():
            self.lift.setStartValue(value)
            self.lift.setEndValue(1. if up else 0.)
            self.lift.start()
        else:
            self.lift.setStartValue(0.)
            self.lift.setEndValue(0.)
            self.update()

    def enterEvent(self, event):
        self._hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover(False)
        super().leaveEvent(event)

    def hideEvent(self, event):
        self._hover(False)
        super().hideEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = G.QPainter(self)
        try:
            p.setRenderHint(G.QPainter.Antialiasing)
            active = self.kind == 'cinema' and self.parentWidget().cinema
            role = 'accent' if active or self.underMouse() or self.hasFocus() else 'ink'
            rtl = self.layoutDirection() == C.Qt.RightToLeft
            if active:
                p.setPen(G.QColor(_PALETTES[_theme_code][role]))
                p.drawText(self.rect().adjusted(10 if rtl else 36, 0, -36 if rtl else -10, 0),
                           C.Qt.AlignCenter, tr('بازگشت  ·  Esc', 'Return  ·  Esc'))
            p.translate(self.width()-31 if rtl else 7., 7. - 2.*(self.lift.currentValue() or 0.))
            p.setPen(G.QPen(G.QColor(_PALETTES[_theme_code][role]), 1.8,
                            C.Qt.SolidLine, C.Qt.RoundCap, C.Qt.RoundJoin))
            if self.kind == 'settings':
                for x, y in ((8, 6), (16, 12), (10, 18)):
                    p.drawLine(3, y, x-2, y)
                    p.drawEllipse(C.QPoint(x, y), 2, 2)
                    p.drawLine(x+2, y, 21, y)
            elif self.kind == 'cinema':
                p.drawRoundedRect(C.QRectF(2, 4, 20, 16), 3, 3)
                if self.parentWidget().cinema:
                    p.drawLine(9, 5, 9, 19)
                    p.drawLine(15, 5, 15, 19)
                else:
                    p.drawPolygon(G.QPolygon([C.QPoint(10, 8), C.QPoint(16, 12), C.QPoint(10, 16)]))
            else:
                p.drawEllipse(C.QPoint(12, 12), 9, 9)
                arc = G.QPainterPath(C.QPointF(9, 10))
                arc.cubicTo(9, 5, 18, 7, 14, 11)
                arc.quadTo(12, 12, 12, 13.5)
                p.drawPath(arc)
                p.drawPoint(12, 17)
        finally:
            p.end()


class _StudioDock(W.QFrame):
    """One in-window toolbar. Only the visibility of existing chrome changes."""
    def __init__(self, window):
        super().__init__(window.centralWidget())
        self.setObjectName('studioDock')
        self.host = window
        self.cinema = False
        self.setLayout(W.QHBoxLayout())
        self.layout().setContentsMargins(6, 6, 6, 6)
        self.layout().setSpacing(4)
        self.settings = _DockButton('settings', self)
        self.toggle = _DockButton('cinema', self)
        self.help = _DockButton('help', self)
        for button in (self.settings, self.toggle, self.help):
            self.layout().addWidget(button)
        self.settings.clicked.connect(self.open_settings)
        self.toggle.clicked.connect(window.cinema_action.trigger)
        self.help.clicked.connect(self.shortcuts)
        self.escape = G.QShortcut(G.QKeySequence('Escape'), window)
        self.escape.setEnabled(False)
        self.escape.setAutoRepeat(False)
        self.escape.activated.connect(window.cinema_action.trigger)
        for widget in (window.centralWidget(), window.map_canvas, window.form_panel):
            widget.installEventFilter(self)

    def open_settings(self):
        menu = self.host.display_settings.menu()
        point = self.mapToGlobal(C.QPoint((self.width()-menu.sizeHint().width())//2,
                                          -menu.sizeHint().height()-6))
        menu.popup(point)

    def shortcuts(self):
        W.QMessageBox.information(self.host, tr('میان‌برهای نمایش', 'Display shortcuts'),
            tr('Ctrl+Shift+Space   ·   ورود یا خروج از نمای سینمایی\n'
               'Esc   ·   بازگشت به چیدمان قبلی\n'
               'برای پنهان کردن این نوار، در تنظیمات «نوار ابزار شناور» را خاموش کنید.',
               'Ctrl+Shift+Space   ·   Toggle cinematic view\n'
               'Esc   ·   Restore previous layout\n'
               'To hide this bar, turn off Dynamic Dock in Settings.'))

    def set_enabled(self, enabled):
        if not _write('dock', 'on' if enabled else 'off'):
            self.host.dock_action.setChecked(not enabled)
            _warning(self.host)
            return
        self.refresh()

    def set_cinema(self, on):
        w = self.host
        if on == self.cinema or not w.centralWidget().isEnabled():
            w.cinema_action.setChecked(self.cinema)
            return
        self.cinema = on
        w.drawer_slide.stop()
        if on:
            self.focus_before = w.focusWidget()
            self.drawer_open = w.inspector_toggle.isChecked()
            self.hidden_for_show = [item for item in (
                w.header, w.options_panel, w.preview_note, w.status_line, w.studio_queue,
                w.tools_toggle.parentWidget(), w.inspector_toggle) if not item.isHidden()]
            self.shortcuts_before = [(key, key.isEnabled()) for key in (w.escape_key, w.fullscreen_key)]
            w.setProperty('cinematic', True)
            for key, _ in self.shortcuts_before:
                key.setEnabled(False)
            self.escape.setEnabled(True)
            with C.QSignalBlocker(w.inspector_toggle):
                w.inspector_toggle.setChecked(False)
            w.form_panel.hide()
            for item in self.hidden_for_show:
                item.hide()
        else:
            self.escape.setEnabled(False)
            for key, enabled in self.shortcuts_before:
                key.setEnabled(enabled)
            for item in self.hidden_for_show:
                item.show()
            with C.QSignalBlocker(w.inspector_toggle):
                w.inspector_toggle.setChecked(self.drawer_open and w.tabs.currentIndex() == 0
                                             and w.preview_stack.currentIndex() == 0)
            w.place_drawer()
            w.drawer_finished()
            w.setProperty('cinematic', False)
        self.refresh()
        if not on:
            if self.focus_before in w.findChildren(W.QWidget) and self.focus_before.isVisible():
                self.focus_before.setFocus()
            self.focus_before = None

    def refresh(self):
        self.setLayoutDirection(direction())
        self.setAccessibleName(tr('نوار ابزار شناور', 'Dynamic Dock'))
        enabled = self.host.dock_action.isChecked()
        title = tr('بازگردانی پنل‌ها', 'Restore panels') if self.cinema else tr('نمای سینمایی', 'Cinematic view')
        for button, name in ((self.settings, tr('تنظیمات', 'Settings')),
                             (self.toggle, title + '  ·  Ctrl+Shift+Space'),
                             (self.help, tr('میان‌برهای نمایش', 'Display shortcuts'))):
            button.setToolTip(name)
            button.setAccessibleName(name)
            button.setVisible(enabled or (self.cinema and button is self.toggle))
            button.update()
        text = tr('بازگشت  ·  Esc', 'Return  ·  Esc')
        self.toggle.setFixedWidth(self.toggle.fontMetrics().horizontalAdvance(text)+54 if self.cinema else 38)
        self.toggle.setProperty('restoring', self.cinema)
        self.toggle.style().unpolish(self.toggle)
        self.toggle.style().polish(self.toggle)
        self.layout().activate()
        self.adjustSize()
        self.reposition()

    def reposition(self):
        canvas = self.host.map_canvas
        self.setVisible(self.cinema or (self.host.dock_action.isChecked() and canvas.isVisible()))
        if self.isHidden():
            return
        root = self.parentWidget()
        if canvas.isVisible():
            area = C.QRect(canvas.mapTo(root, C.QPoint()), canvas.size())
            panel = self.host.form_panel
            if panel.isVisible() and panel.x() > self.width()+28:
                area.setWidth(min(area.width(), panel.x()))
        else:
            area = root.rect()
        self.move(max(0, area.center().x()-self.width()//2), max(0, area.bottom()-self.height()-16))
        self.raise_()

    def eventFilter(self, obj, event):
        if event.type() in (C.QEvent.Show, C.QEvent.Hide, C.QEvent.Resize, C.QEvent.Move):
            self.reposition()
        return False


def settings_button(window):
    button = W.QToolButton()
    button.setObjectName('displaySettings')
    button.setText('تنظیمات ▾')
    button.setToolTip('زبان، قلم و ظاهر')
    button.setPopupMode(W.QToolButton.InstantPopup)
    button.setFocusPolicy(C.Qt.StrongFocus)
    menu = W.QMenu(button)
    menu.addAction('زبان  ·  Language').setEnabled(False)
    group = G.QActionGroup(menu)
    window.language_actions = {}
    for code, text in (('fa', 'فارسی'), ('en', 'English')):
        action = menu.addAction(text)
        action.setActionGroup(group)
        action.setCheckable(True)
        action.setChecked(_language == code)
        action.triggered.connect(lambda _, key=code: _choose(window, key))
        window.language_actions[code] = action
    menu.addSeparator()
    window.power_action = menu.addAction('حالت کم‌مصرف')
    window.power_action.setObjectName('powerPreference')
    window.power_action.setCheckable(True)
    window.power_action.setChecked(low_power())
    window.power_action.triggered.connect(lambda checked: _set_power(window, checked))
    window.glass_action = menu.addAction('پنل‌های شیشه‌ای')
    window.glass_action.setObjectName('glassPreference')
    window.glass_action.setCheckable(True)
    window.glass_action.setChecked(_glass_preference)
    window.glass_action.triggered.connect(lambda checked: _set_glass(window, checked))
    menu.aboutToShow.connect(lambda: _glass_hint(window, menu))
    window.theme_action = menu.addAction('تم رابط…')
    window.theme_action.setObjectName('themePreference')
    window.theme_action.triggered.connect(lambda: _pick_theme(window))
    window.startup_action = menu.addAction('استودیوی آغاز…')
    window.startup_action.setObjectName('startupPreference')
    window.startup_action.triggered.connect(lambda: _startup_picker(window))
    window.font_action = menu.addAction('قلم رابط…')
    window.font_action.triggered.connect(lambda: FontDialog(window).exec())
    menu.addAction('ظاهر برنامه…', window.open_personalization)
    _glide_menu(menu, window)
    menu.addSeparator()
    window.dock_action = menu.addAction('نوار ابزار شناور')
    window.dock_action.setObjectName('dockPreference')
    window.dock_action.setCheckable(True)
    window.dock_action.setChecked(_read('dock') != 'off')
    window.dock_action.triggered.connect(lambda checked: window.studio_dock.set_enabled(checked))
    window.cinema_action = menu.addAction('نمای سینمایی')
    window.cinema_action.setCheckable(True)
    window.cinema_action.setShortcut(G.QKeySequence('Ctrl+Shift+Space'))
    window.cinema_action.setAutoRepeat(False)
    window.addAction(window.cinema_action)
    window.cinema_action.triggered.connect(lambda checked: window.studio_dock.set_cinema(checked))
    button.setMenu(menu)
    window.display_settings = button
    return button


def _preview_theme(code):
    global _theme_code
    if code == _theme_code and code != 'custom':
        return
    _theme_code = code
    _refresh_chrome()


def _refresh_chrome():
    for window in W.QApplication.topLevelWidgets():
        if getattr(window, '_studio_display', False):
            # This method only changes UI appearance. Do not reapply map styles.
            window.refresh_display_style()
            _surfaces(window)
            window.glass_action.setChecked(_glass_preference)
            window.power_action.setChecked(low_power())


def _thumbnail(code):
    """Two-times resolution miniature of the toolbar, side pane and controls."""
    p = _PALETTES[code]
    size = C.QSize(168, 68)
    picture = G.QPixmap(size * 2)
    picture.setDevicePixelRatio(2)
    picture.fill(C.Qt.transparent)
    painter = G.QPainter(picture)
    try:
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.setPen(C.Qt.NoPen)
        if not english():
            painter.translate(size.width(), 0)
            painter.scale(-1, 1)

        def block(x, y, w, h, color, radius=2):
            painter.setBrush(G.QColor(p[color]))
            painter.drawRoundedRect(C.QRectF(x, y, w, h), radius, radius)

        block(0, 0, 168, 68, 'base', 6)
        block(4, 4, 160, 15, 'panel', 4)
        block(9, 8, 7, 7, 'focus', 3.5)
        block(20, 10, 28, 3, 'ink')
        block(111, 10, 17, 3, 'muted')
        block(134, 7, 24, 9, 'solid', 3)
        block(4, 22, 48, 42, 'panel', 4)
        block(8, 26, 40, 10, 'tint', 3)
        block(12, 30, 22, 2, 'accent')
        block(12, 42, 26, 2, 'muted')
        block(12, 53, 19, 2, 'muted')
        for i, color in enumerate(('border', 'track', 'focus', 'solid')):
            block(73 + i * 18, 35, 15, 15, color, 7.5)
    finally:
        painter.end()
    icon = G.QIcon(picture)
    icon.addPixmap(picture, G.QIcon.Normal, G.QIcon.On)
    return icon, size


class ThemeEditor(W.QWidget):
    """Edit a single local custom color scheme with a bounded translucent surface."""
    def __init__(self, dialog):
        super().__init__()
        self.owner = dialog
        p = _PALETTES[_theme_code]
        self.draft = dict(_custom or dict(name=tr('تم من', 'My theme'), surface=p['panel'],
                                         accent=p['focus'], gradient=50, transparency=10))
        form = W.QFormLayout(self)
        form.setContentsMargins(14, 12, 14, 10)
        form.setSpacing(10)
        self.name = W.QLineEdit(self.draft['name'])
        self.name.setMaxLength(32)
        self.name.setAccessibleName(tr('نام تم', 'Theme name'))
        self.name.textChanged.connect(self.validate)
        form.addRow(self.name.accessibleName(), self.name)
        colors = W.QHBoxLayout()
        self.swatches = {}
        for key, title in (('surface', tr('سطح', 'Surface')), ('accent', tr('تأکید', 'Accent'))):
            button = W.QPushButton(title)
            button.setAutoDefault(False)
            button.setAccessibleName(title)
            button.clicked.connect(lambda _, name=key: self._color(name))
            self.swatches[key] = button
            colors.addWidget(button)
        self._icons()
        form.addRow(tr('رنگ', 'Color'), colors)
        self.timer = C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.update_preview)
        self.sliders = {}
        self.values = {}
        for key, title, limit in (('gradient', tr('گرادیان', 'Gradient'), 100),
                                  ('transparency', tr('شفافیت', 'Transparency'), 16)):
            row = W.QHBoxLayout()
            slider = W.QSlider(C.Qt.Horizontal)
            slider.setAccessibleName(title)
            slider.setRange(0, limit)
            slider.setValue(self.draft[key])
            slider.valueChanged.connect(lambda value, k=key: self.adjust(k, value))
            self.sliders[key] = slider
            row.addWidget(slider, 1)
            value = W.QLabel(f'{self.draft[key]}%')
            value.setMinimumWidth(48)
            self.values[key] = value
            row.addWidget(value)
            form.addRow(title, row)
        self.strip = W.QFrame()
        self.strip.setObjectName('themeStrip')
        self.strip.setFixedHeight(44)
        preview = W.QHBoxLayout(self.strip)
        preview.setContentsMargins(12, 4, 9, 4)
        preview.addWidget(W.QLabel(tr('نمونهٔ متن  ·  Aa', 'Aa  ·  نمونهٔ متن')))
        preview.addStretch()
        chip = W.QLabel(tr('۱۲۳', '123'))
        chip.setObjectName('accentSample')
        chip.setAlignment(C.Qt.AlignCenter)
        preview.addWidget(chip)
        form.addRow(self.strip)
        self.message = W.QLabel()
        self.message.setWordWrap(True)
        self.message.setObjectName('studioMuted')
        form.addRow(self.message)

    def _icons(self):
        for key, button in self.swatches.items():
            chip = G.QPixmap(36, 36)
            chip.fill(G.QColor(self.draft[key]))
            button.setIcon(G.QIcon(chip))
            button.setIconSize(C.QSize(18, 18))
            button.setToolTip(self.draft[key])

    def _color(self, key):
        current = G.QColor(self.draft[key])
        color = W.QColorDialog.getColor(current, self, self.swatches[key].text())
        if color.isValid():
            self.draft[key] = color.name()
            self._icons()
            self.update_preview()

    def adjust(self, key, value):
        self.draft[key] = value
        self.values[key].setText(f'{value}%')
        self.timer.start(100 if low_power() else 45)

    def validate(self):
        self.draft['name'] = self.name.text().strip()
        valid = bool(_checked_theme(self.draft))
        if not valid:
            msg = tr('در نام تم از حروف، عدد، فاصله یا خط تیره استفاده کنید.',
                     'Use letters, numbers, spaces or hyphens in the name.')
        elif not glass_enabled():
            msg = tr('کنتراست خودکار است. شفافیت به حالت شیشه‌ای و پشتیبانی ویندوز نیاز دارد.',
                     'Contrast is automatic. Transparency requires Glass UI and Windows support.')
        else:
            msg = tr('برای خوانایی، رنگ متن و شدت رنگ‌ها خودکار تنظیم می‌شوند.',
                     'Text and shades adjust automatically for readability.')
        self.message.setText(msg)
        self._strip()
        return valid

    def _strip(self):
        palette = _palette(self.draft)
        first = palette['panel']
        last = _mix(first, self.draft['accent'], .0014 * self.draft['gradient'])
        self.strip.setStyleSheet('QFrame#themeStrip {border:1px solid ' + palette['border'] +
                                 ';border-radius:8px;background:qlineargradient(x1:0,y1:0,x2:1,y2:0,'
                                 'stop:0 ' + first + ',stop:1 ' + last + ');}'
                                 'QFrame#themeStrip QLabel {background:transparent;font-size:14px;'
                                 'font-weight:600;color:' + palette['ink'] + ';}'
                                 'QFrame#themeStrip QLabel#accentSample {background:' + palette['solid'] +
                                 ';color:white;border-radius:11px;padding:1px 13px;}')

    def update_preview(self):
        self.timer.stop()
        if self.owner.tabs.currentWidget() is self:
            spec = _checked_theme(self.draft)
            if spec:
                _set_custom(spec)
                self._strip()
                self.owner.preview('custom')


class ThemeDialog(W.QDialog):
    """Preview chrome in place, committing a single preference only on Save."""
    def __init__(self, parent):
        super().__init__(parent)
        self.original = _theme_code
        self.saved = _custom
        self.setObjectName('themeSettings')
        self.setWindowTitle(tr('تم رابط', 'Interface theme'))
        self.setLayoutDirection(direction())
        self.setStyleSheet(theme())
        column = W.QVBoxLayout(self)
        column.setContentsMargins(20, 18, 20, 18)
        column.setSpacing(12)
        self.tabs = W.QTabWidget()
        self.tabs.setAccessibleName(self.windowTitle())
        presets = W.QWidget()
        self.tabs.addTab(presets, tr('تم‌های آماده', 'Presets'))
        self.editor = ThemeEditor(self)
        self.tabs.addTab(self.editor, tr('استودیوی تم', 'Theme Studio'))
        column.addWidget(self.tabs, 1)
        preset_layout = W.QVBoxLayout(presets)
        preset_layout.setSpacing(10)
        hint = W.QLabel(tr('برای پیش‌نمایش یک تم را انتخاب کنید. رنگ‌های نقشه ثابت می‌مانند.',
                           'Choose a theme to preview it. Map colors stay the same.'))
        hint.setWordWrap(True)
        hint.setObjectName('studioMuted')
        preset_layout.addWidget(hint)
        grid = W.QGridLayout()
        grid.setSpacing(10)
        preset_layout.addLayout(grid, 1)
        self.group = W.QButtonGroup(self)
        self.choices = {}
        for index, (code, names) in enumerate(_THEME_NAMES.items()):
            button = W.QToolButton()
            button.setObjectName('themeTile')
            button.setText(tr(*names))
            button.setAccessibleName(button.text())
            button.setToolTip(names[1] if not english() else names[0])
            button.setCheckable(True)
            button.setToolButtonStyle(C.Qt.ToolButtonTextUnderIcon)
            button.setFocusPolicy(C.Qt.StrongFocus)
            button.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Expanding)
            icon, size = _thumbnail(code)
            button.setIcon(icon)
            button.setIconSize(size)
            button.setMinimumSize(button.sizeHint())
            self.group.addButton(button)
            self.choices[code] = button
            button.setChecked(('graphite' if self.original == 'custom' else self.original) == code)
            button.toggled.connect(lambda checked, name=code: self.preview(name) if checked else None)
            grid.addWidget(button, index // 2, index % 2)
        row = W.QHBoxLayout()
        self.reset = W.QPushButton(tr('پیش‌فرض', 'Default'))
        self.reset.clicked.connect(self._restore)
        row.addWidget(self.reset)
        row.addStretch()
        self.buttons = W.QDialogButtonBox(W.QDialogButtonBox.Save | W.QDialogButtonBox.Cancel)
        self.buttons.button(W.QDialogButtonBox.Cancel).setText(tr('انصراف', 'Cancel'))
        save = self.buttons.button(W.QDialogButtonBox.Save)
        save.setText(tr('ذخیره', 'Save'))
        save.setDefault(True)
        save.setObjectName('apply')
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        row.addWidget(self.buttons)
        column.addLayout(row)
        self.resize(min(510, self.screen().availableGeometry().width() - 32), 434)
        if self.original == 'custom':
            self.tabs.setCurrentWidget(self.editor)
            self.editor.validate()
        else:
            self.choices[self.original].setFocus()
        self.tabs.currentChanged.connect(self._page)

    def _page(self, index):
        if index == 0:
            self.editor.timer.stop()
            self.preview(next(code for code, button in self.choices.items() if button.isChecked()))
        else:
            self.editor.validate()
            self.editor.update_preview()

    def _restore(self):
        self.tabs.setCurrentIndex(0)
        self.choices['graphite'].click()

    def preview(self, code):
        _preview_theme(code)
        self.setStyleSheet(theme())

    def done(self, result):
        self.editor.timer.stop()
        if result == W.QDialog.Accepted:
            if self.tabs.currentWidget() is self.editor:
                if not self.editor.validate():
                    self.editor.name.setFocus()
                    return
                self.editor.update_preview()
            else:
                _set_custom(self.saved)
            payload = json.dumps(dict(selected=_theme_code, custom=_custom), ensure_ascii=False) if _custom else _theme_code
            if not _write('theme', payload):
                _warning(self)
                return
        else:
            _set_custom(self.saved)
            _preview_theme(self.original)
        super().done(result)


def _pick_theme(window):
    dialog = ThemeDialog(window)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()


class FontDialog(W.QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName('fontSettings')
        self.setWindowTitle(tr('قلم رابط', 'Interface font'))
        self.setLayoutDirection(direction())
        self.setStyleSheet(theme())
        self.resize(min(470, self.screen().availableGeometry().width() - 40), 295)
        form = W.QVBoxLayout(self)
        form.setContentsMargins(22, 20, 22, 20)
        form.setSpacing(11)
        title = W.QLabel(tr('قلم نمایش برنامه', 'Display font'))
        title.setStyleSheet('font-size:18px;font-weight:600;')
        form.addWidget(title)
        self.picker = W.QFontComboBox()
        self.picker.setLayoutDirection(C.Qt.LeftToRight)
        self.picker.setAccessibleName(title.text())
        self.picker.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.picker.setMinimumContentsLength(14)
        self.picker.setCurrentFont(G.QFont(_preference or _default[_language]))
        self.picker.setEditable(False)
        form.addWidget(self.picker)
        self.sample = W.QLabel('نمایش نقشه ۱۲۳\nMap Studio 123')
        self.sample.setObjectName('themeSample')
        self.sample.setAlignment(C.Qt.AlignCenter)
        self.sample.setWordWrap(True)
        form.addWidget(self.sample, 1)
        self.note = W.QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(C.Qt.PlainText)
        self.note.setObjectName('studioMuted')
        form.addWidget(self.note)
        row = W.QHBoxLayout()
        self.reset = W.QPushButton(tr('پیش‌فرض', 'Default'))
        self.reset.clicked.connect(self._reset)
        row.addWidget(self.reset)
        row.addStretch()
        self.buttons = W.QDialogButtonBox(W.QDialogButtonBox.Save | W.QDialogButtonBox.Cancel)
        save = self.buttons.button(W.QDialogButtonBox.Save)
        save.setText(tr('ذخیره', 'Save'))
        save.setObjectName('apply')
        save.setDefault(True)
        self.buttons.button(W.QDialogButtonBox.Cancel).setText(tr('انصراف', 'Cancel'))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        row.addWidget(self.buttons)
        form.addLayout(row)
        self.selection = _preference
        self.picker.currentFontChanged.connect(self._selected)
        self.picker.activated.connect(lambda index: self._selected(self.picker.currentFont()))
        self._preview()

    def _reset(self):
        with C.QSignalBlocker(self.picker):
            self.picker.setCurrentFont(G.QFont(_default[_language]))
        self.selection = ''
        self._preview()

    def _selected(self, font):
        self.selection = _available(font.family())
        self._preview()

    def _preview(self):
        family = _resolve(self.selection)
        self.sample.setStyleSheet('font-size:19px;font-family:"' + family + '";')
        if self.selection and family != self.selection:
            text = tr('این قلم حروف فارسی را کامل ندارد. جایگزین', 'Some letters are missing. Using')
        elif not self.selection:
            text = tr('پیش‌فرض زبان', 'Language default')
        else:
            text = tr('قلم انتخابی', 'Selected font')
        self.note.setText(text + '  ·  ' + family)

    def accept(self):
        if not set_font(self.selection):
            _warning(self)
            return
        super().accept()


class ProductMark(W.QLabel):
    """Keep one fixed application icon sharp as the window moves between screens."""

    def __init__(self, icon, side):
        super().__init__()
        self._source = G.QIcon(icon)
        self._scale = None
        self.setObjectName('studioIdentity')
        self.setAccessibleName('Fast Viewshed Studio Ultra')
        self.setFixedSize(side, side)
        self.setAlignment(C.Qt.AlignCenter)

    def event(self, event):
        kind = event.type()
        if kind in (C.QEvent.Show, C.QEvent.DevicePixelRatioChange, C.QEvent.Paint):
            # A native DPI notification may only reach the top-level window.
            # Check again on paint, without rerasterizing at the same scale.
            scale = self.devicePixelRatioF()
            if kind != C.QEvent.Paint or scale != self._scale:
                self._scale = scale
                self.setPixmap(self._source.pixmap(self.size(), scale))
        return super().event(event)


class HandGlide(C.QObject):
    """Momentum for a hand-scrolled QGraphicsView, in logical scrollbar pixels.

    Follow the displacement actually accepted by the view. Never generate
    mouse events, take over an item drag, or change the scene or transform.
    """
    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.level = _glide_level()
        self.timer = C.QTimer(self)
        self.timer.setTimerType(C.Qt.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._advance)
        self.time = C.QElapsedTimer()
        self.samples = []
        self.finished = None

    @property
    def enabled(self):
        return self.level != 'off'

    def active(self):
        return self.timer.isActive()

    def _position(self):
        return C.QPoint(self.view.horizontalScrollBar().value(), self.view.verticalScrollBar().value())

    def _hand(self):
        return (self.enabled and self.view.isEnabled() and self.view.isVisible()
                and self.view.dragMode() == W.QGraphicsView.ScrollHandDrag
                and self.view.scene() is not None and self.view.scene().mouseGrabberItem() is None)

    def press(self, event):
        self.stop()
        if (event.button() != C.Qt.LeftButton or event.buttons() != C.Qt.LeftButton
                or event.modifiers() or not self._hand()):
            return
        from studio_splash import reduced_motion
        if not reduced_motion():
            self.time.start()
            self.samples = [(0, self._position())]

    def sample(self, event):
        if not self.samples:
            return
        if event.buttons() != C.Qt.LeftButton or event.modifiers() or not self._hand():
            self.samples.clear()
            return
        now, pos = self.time.elapsed(), self._position()
        # Start a new velocity estimate after a pause or direction reversal.
        prev = self.samples[-1]
        if now-prev[0] > 85:
            self.samples = [(now, pos)]
        elif pos != prev[1]:
            if len(self.samples) > 1 and C.QPoint.dotProduct(pos-prev[1], prev[1]-self.samples[-2][1]) < 0:
                self.samples = [prev]
            self.samples.append((now, pos))
            self.samples = [(t,p) for t,p in self.samples[-30:] if now-t <= 105]

    def release(self, event, finished):
        history, self.samples = self.samples, []
        if (len(history) < 2 or event.button() != C.Qt.LeftButton or event.buttons()
                or event.modifiers() or not self._hand()):
            return False
        from studio_splash import reduced_motion
        if reduced_motion():
            return False
        t, pos = history[-1]
        lag = self.time.elapsed() - t
        elapsed = t - history[0][0]
        delta = C.QPointF(pos - history[0][1])
        distance = (delta.x()**2 + delta.y()**2)**.5
        if lag > 70 or elapsed < 8 or distance < max(7, W.QApplication.startDragDistance()):
            return False
        speed = min(2.6, distance / (elapsed + lag*1.6))
        if speed < .15:
            return False
        # Times in ms and speed in logical pixels/ms. Limit travel along the
        # actual drag direction, so a short viewport need not curb a sideways flick.
        base, slope, extent = {
            'gentle': (135., 90., .45),
            'balanced': (340., 185., .85),
            'strong': (515., 230., 1.25),
        }[self.level]
        unit = delta / distance
        rect = self.view.viewport().rect()
        if rect.isEmpty():
            return False
        limit = extent / max(abs(unit.x()) / rect.width(), abs(unit.y()) / rect.height())
        travel = min(speed * (base + slope*speed) * .5, limit)
        self.duration = 2.*travel/speed
        self.offset = unit * travel
        self.start = self.last = self._position()
        self.transform = self.view.transform()
        self.elapsed = 0
        self.finished = finished
        self.time.start()
        W.QApplication.instance().installEventFilter(self)
        self.timer.start(32 if low_power() else 16)
        return True

    def eventFilter(self, obj, event):
        kind = event.type()
        E = C.QEvent
        if kind in (E.MouseButtonPress, E.MouseButtonDblClick, E.Wheel, E.KeyPress,
                    E.TabletPress, E.TouchBegin, E.DragEnter, E.DragMove, E.NativeGesture,
                    E.ApplicationDeactivate, E.WindowDeactivate) or (
                kind == E.MouseMove and event.buttons()) or (
                kind in (E.Hide, E.Close, E.Resize, E.FocusOut) and
                obj in (self.view, self.view.viewport(), self.view.window())):
            self.stop()
        return False

    def stop(self):
        self.samples.clear()
        if not self.active():
            return
        self.timer.stop()
        W.QApplication.instance().removeEventFilter(self)
        finish, self.finished = self.finished, None
        if finish is not None:
            finish()

    def _advance(self):
        if not self.active():
            return
        from studio_splash import reduced_motion
        if (not self._hand() or reduced_motion() or self.view.transform() != self.transform
                or self.last != self._position()):
            self.stop()
            return
        step = self.time.restart()
        if step > 95:
            self.stop()
            return
        self.elapsed += min(2*self.timer.interval(), step)
        t = min(1., self.elapsed/self.duration)
        # Integral of a smoothstep velocity curve. The initial speed matches
        # the hand. Both speed and acceleration are zero at the resting point.
        fraction = 2.*t - 2.*t**3 + t**4
        dest = self.start + (self.offset * fraction).toPoint()
        self.view.horizontalScrollBar().setValue(dest.x())
        self.view.verticalScrollBar().setValue(dest.y())
        self.last = self._position()
        if t == 1. or dest != self.last:
            self.stop()
