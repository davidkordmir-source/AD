"""Studio display preferences. No project, layer, account or license data is stored here."""
import os
from pathlib import Path
import re
import stat
import tempfile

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
    if name not in ('font', 'language', 'glide') or not base.is_absolute() or str(base).startswith('\\\\'):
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
    global _language, _preference, _controller
    app = W.QApplication.instance()
    if app is None or _controller is not None:
        return
    _register_fonts()
    _language, _preference = _load()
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


# These rules affect controls, never the map renderer, saved palettes or project data.
_DARK = """
QMainWindow, QDialog, QWidget#studioRoot, QTabWidget::pane, QScrollArea,
QWidget#appearanceFields {background:#171c23; color:#f3f6fa; border:0;}
QWidget {color:#f3f6fa; selection-background-color:#08796e; selection-color:white;}
QFrame#workspaceHeader, QFrame#workspaceFooter, QFrame#workspaceOptions {
    background:#222a34; border:0; color:#f3f6fa;}
QFrame#workspaceHeader {border-bottom:1px solid #3d4957;}
QFrame#workspaceFooter {border-top:1px solid #3d4957;}
QLabel#workspaceStatus, QLabel#workspaceTerrainQuality, QLabel#studioMuted {background:transparent;color:#b7c6d6;}
QLabel#title {font-size:19px; padding:1px 4px; font-weight:700; color:#f3f6fa;}
QFrame#workspaceHeader QPushButton, QFrame#workspaceHeader QToolButton {
    color:#f3f6fa; background:#2b3541; border:1px solid #424e5b; border-radius:7px;
    padding:7px 10px; font-size:13px; font-weight:500;}
QFrame#workspaceHeader QPushButton#workspaceNav {background:transparent; color:#c6d1df;
    border:1px solid transparent; padding:7px; font-size:13px; font-weight:600;}
QFrame#workspaceHeader QPushButton#workspaceNav:checked,
QFrame#workspaceHeader QToolButton:checked {background:#153f3c;border:1px solid #368878;color:#87ecd6;}
QFrame#workspaceHeader QPushButton#licenseMenu {background:#1b3939; border-color:#34635d; color:#a4f2de;}
QFrame#workspaceHeader QPushButton:hover, QFrame#workspaceHeader QToolButton:hover,
QFrame#workspaceHeader QPushButton:focus, QFrame#workspaceHeader QToolButton:focus {
    background:#36434f; border-color:#64e0c3; color:white;}
QFrame#workspaceHeader QLabel#licenseBadge {font-size:12px;color:#80e5ca;}
QFrame#workspaceMapTools {background:#222a34; border:1px solid #455061; border-radius:12px;}
QFrame#workspaceMapTools QToolButton {background:transparent; border:1px solid transparent;
    border-radius:7px; color:#ecf2f7; padding:0; font-size:18px;}
QFrame#workspaceMapTools QToolButton:checked {background:#17554d; color:#a9f5e4;}
QFrame#workspaceMapTools QToolButton:hover, QFrame#workspaceMapTools QToolButton:focus {
    background:#34424d; border-color:#64e0c3;}
QFrame#workspaceMapTools QToolButton#toolsToggle:checked {
    background:#2d3845; color:#b7c6d6;}
QFrame#workspaceMapTools QToolButton#toolsToggle:hover {background:#33444e; color:white;}
QPushButton#drawerToggle {background:#222a34;border:1px solid #637284;border-radius:10px;padding:0;}
QPushButton#drawerToggle:checked, QPushButton#drawerToggle:hover {background:#12544e;border-color:#64e0c3;}
QFrame#workspaceOptions {padding:3px;}
QFrame#workspaceOptions QToolButton {background:#313c47; color:#f3f6fa; border:1px solid #536274;
    padding:5px 8px; border-radius:6px;}
QFrame#workspaceOptions QToolButton:checked {background:#14544d; color:#c8fff3;}
QProgressBar#taskProgress {background:#303946;border:0;}
QProgressBar#taskProgress::chunk {background:#64e0c3;}
QWidget#studioQueue, QWidget#studioSummary {background:#222a34;border:1px solid #3e4b5b;border-radius:9px;}
QPushButton {background:#2c3643;color:#f3f6fa;border:1px solid #475566;padding:7px 11px;border-radius:7px;}
QPushButton:hover, QPushButton:focus {background:#3a4856;border-color:#64e0c3;}
QPushButton:disabled {background:#252d37;color:#93a3b5;border-color:#3d4650;}
QPushButton#apply, QPushButton#run {background:#08796e;color:white;border:1px solid #239e90;font-weight:600;}
QPushButton#apply:hover, QPushButton#run:hover {background:#086c64;border-color:#8fe8da;}
QPushButton#apply:focus, QPushButton#run:focus {border:2px solid #83f0d8;}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QListWidget {
    background:#191f27;color:#f3f6fa;border:1px solid #475566;border-radius:6px;padding:6px 9px;}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {border-color:#64e0c3;}
QMenu, QComboBox QAbstractItemView {background:#222a34;color:#f3f6fa;
    border:1px solid #506073; padding:5px; selection-background-color:#18544a; selection-color:white;}
QMenu::item {padding:8px 19px;border-radius:5px;}
QMenu::item:selected {background:#14544d; color:white;}
QMenu::item:disabled {color:#95a5b7;}
QMenu::separator {height:1px;background:#404f61;margin:4px 9px;}
QToolTip {background:#283543;color:#f3f6fa;border:1px solid #607282;padding:6px;}
QScrollBar:vertical {width:11px;background:#222a34;}
QScrollBar::handle:vertical {background:#55667a;border-radius:4px;min-height:22px;}
QScrollBar::handle:vertical:hover {background:#64e0c3;}
"""

DRAWER = """
QWidget#formPanel {background:#222a34;border:1px solid #506073;border-radius:12px;}
QWidget#formPanel QScrollArea, QWidget#formPanel QScrollArea>QWidget>QWidget {background:#222a34;border:0;}
QWidget#formPanel QLabel {color:#d7e0eb;background:transparent;}
QWidget#formPanel QLabel#studioMuted {color:#b7c6d6;}
QWidget#formPanel QLabel#studioSectionTitle {font-weight:700;font-size:17px;color:#f3f6fa;}
QWidget#formPanel QGroupBox {background:#222a34;color:#f3f6fa;
    border:0;padding:18px 1px 3px;margin-top:10px;}
QWidget#formPanel QGroupBox::title {color:#64e0c3;background:#222a34;padding:0 3px;}
QWidget#formPanel QPushButton {padding:6px 8px;}
QWidget#formPanel QPushButton#closeDrawer {background:transparent;border:0;padding:0;color:#d6e0ec;font-size:20px;}
QWidget#formPanel QPushButton#closeDrawer:hover {background:#394857;}
QWidget#formPanel QPushButton#sectionPill {padding:6px 4px; font-size:13px;}
QWidget#formPanel QPushButton#sectionPill:checked {background:#13534b;color:#b6ffef;border-color:#3d9687;}
QWidget#formPanel QPushButton#run {padding:8px 10px;}
QWidget#formPanel QLineEdit,QWidget#formPanel QSpinBox,QWidget#formPanel QDoubleSpinBox,
QWidget#formPanel QComboBox {padding:6px;}
QWidget#formPanel QCheckBox::indicator {background:#151b23; border:1px solid #617185; border-radius:4px;}
QWidget#formPanel QCheckBox::indicator:checked {background:#64e0c3; border:3px solid #257462;}
QWidget#formPanel QWidget#studioSummary {background:#1a2129;}
"""


def theme(original=''):
    family = font_family()
    return re.sub(r'font-family:[^;}]*;?', '', original) + _DARK + '\nQWidget {font-family:"' + family + '";}\n'


class _DisplayEvents(C.QObject):
    def eventFilter(self, obj, event):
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
    window.font_action = menu.addAction('قلم رابط…')
    window.font_action.triggered.connect(lambda: FontDialog(window).exec())
    menu.addAction('ظاهر برنامه…', window.open_personalization)
    glide = menu.addAction('حرکت نرم پس از رها کردن ماوس')
    glide.setObjectName('glidePreference')
    glide.setCheckable(True)
    glide.setChecked(_read('glide') != 'off')

    def select_motion(checked):
        if not _write('glide', 'on' if checked else 'off'):
            glide.setChecked(not checked)
            _warning(window)
            return
        window.map_view.glide.stop()
        window.map_view.glide.enabled = checked

    glide.triggered.connect(select_motion)
    button.setMenu(menu)
    window.display_settings = button
    return button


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
        self.sample.setStyleSheet('background:#222a34;border-radius:9px;padding:12px;'
                                  'font-size:19px;font-family:"' + family + '";')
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
        self.enabled = _read('glide') != 'off'
        self.timer = C.QTimer(self)
        self.timer.setTimerType(C.Qt.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._advance)
        self.time = C.QElapsedTimer()
        self.samples = []
        self.finished = None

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
        if lag > 70 or elapsed < 16 or distance < max(7, W.QApplication.startDragDistance()):
            return False
        speed = min(2.15, distance / (elapsed + lag*1.6))
        if speed < .16:
            return False
        # Cubic ease-out starts at the measured velocity and comes to rest.
        # Limit travel on small windows and cap elapsed steps after a stall.
        self.duration = min(435., 145.+142.*speed)
        travel = min(speed*self.duration/3., .42*min(self.view.viewport().width(), self.view.viewport().height()))
        self.offset = delta*(travel/distance)
        self.start = self.last = self._position()
        self.transform = self.view.transform()
        self.elapsed = 0
        self.finished = finished
        self.time.start()
        W.QApplication.instance().installEventFilter(self)
        self.timer.start()
        return True

    def eventFilter(self, obj, event):
        kind = event.type()
        E = C.QEvent
        if kind in (E.MouseButtonPress, E.MouseButtonDblClick, E.Wheel, E.KeyPress,
                    E.TabletPress, E.TouchBegin, E.DragEnter, E.NativeGesture,
                    E.ApplicationDeactivate, E.WindowDeactivate) or (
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
        if (not self._hand() or self.view.transform() != self.transform
                or self.last != self._position()):
            self.stop()
            return
        step = self.time.restart()
        if step > 95:
            self.stop()
            return
        self.elapsed += min(32, step)
        t = min(1., self.elapsed/self.duration)
        dest = self.start + (self.offset*(1.-(1.-t)**3)).toPoint()
        self.view.horizontalScrollBar().setValue(dest.x())
        self.view.verticalScrollBar().setValue(dest.y())
        self.last = self._position()
        if t == 1. or dest != self.last:
            self.stop()
