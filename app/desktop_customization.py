"""Offline map import, local administrator preferences and branded startup UI."""
import hashlib
from functools import lru_cache
import hmac
import json
import math
import os
from pathlib import Path
import secrets
import shutil
import tempfile
import time
import uuid

import numpy as np
from osgeo import gdal, ogr, osr
from PySide6 import QtCore, QtGui, QtWidgets
from professional_ui import MAP_DEFAULTS
from studio_profile import display_settings, location, read_profile, save_profile, validate_admin

DEFAULTS = dict(title='Fast Viewshed', font_size=12,
                **MAP_DEFAULTS, logo='')
REQUIRE_EMBEDDED_LOGO = True  # Enabled in locally built private distributions.


@lru_cache(maxsize=1)
def read_embedded_logo():
    """Read PNG resource 101 from the launcher as data, without executing it."""
    executable = Path(__file__).resolve().parent / 'FastViewshed.exe'
    if os.name != 'nt' or not executable.is_file():
        return b''
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
    kernel.LoadLibraryExW.restype = wintypes.HMODULE
    kernel.FindResourceW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p]
    kernel.FindResourceW.restype = ctypes.c_void_p
    kernel.SizeofResource.argtypes = [wintypes.HMODULE, ctypes.c_void_p]
    kernel.SizeofResource.restype = wintypes.DWORD
    kernel.LoadResource.argtypes = [wintypes.HMODULE, ctypes.c_void_p]
    kernel.LoadResource.restype = ctypes.c_void_p
    kernel.LockResource.argtypes = [ctypes.c_void_p]
    kernel.LockResource.restype = ctypes.c_void_p
    kernel.FreeLibrary.argtypes = [wintypes.HMODULE]
    module = kernel.LoadLibraryExW(str(executable), None, 0x22)
    if not module:
        raise OSError(ctypes.get_last_error(), 'Unable to read the launcher branding resource.')
    try:
        resource = kernel.FindResourceW(module, ctypes.c_void_p(101), ctypes.c_void_p(10))
        if not resource:
            return b''
        size = kernel.SizeofResource(module, resource)
        data = kernel.LockResource(kernel.LoadResource(module, resource))
        if not data or not 0 < size <= 32 * 1024 * 1024:
            raise ValueError('The embedded startup logo is damaged.')
        return ctypes.string_at(data, size)
    finally:
        kernel.FreeLibrary(module)


class Preferences:
    """Per-user local settings. Passwords are never stored as plaintext."""
    def __init__(self, folder=None, branding_folder=None, embedded_logo=None):
        self.embedded_logo = (read_embedded_logo() if branding_folder is None else b'') if embedded_logo is None else embedded_logo
        if self.embedded_logo and QtGui.QImage.fromData(self.embedded_logo).isNull():
            raise ValueError('لوگوی داخلی برنامه آسیب دیده است؛ برنامه را دوباره نصب کنید.')
        if REQUIRE_EMBEDDED_LOGO and branding_folder is None and not self.embedded_logo:
            raise ValueError('لوگوی داخلی برنامه پیدا نشد؛ پوشهٔ کامل برنامه را منتقل یا دوباره نصب کنید.')
        self.branding_folder = Path(branding_folder) if branding_folder is not None else Path(__file__).resolve().parent / 'Branding'
        self.folder = Path(folder or os.environ.get('FAST_VIEWSHED_PROFILE') or
                           (Path(QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.GenericDataLocation)) / 'FastViewshed'))
        self.path = location(self.folder)
        inherited = location(self.folder, inherit=folder is None)
        self.data = read_profile(inherited)
        default_admin = Path(__file__).parent / 'assets' / 'admin_default.json'
        if not self.configured and default_admin.is_file():
            self.data['admin'] = validate_admin(json.loads(default_admin.read_text(encoding='utf-8-sig')))
            self.save()
        self.failures = 0
        self.locked_until = 0

    def save(self):
        save_profile(self.path, self.data)

    @property
    def configured(self):
        return 'admin' in self.data

    def set_password(self, password):
        if len(password) < 5:
            raise ValueError('رمز حداقل ۵ نویسه داشته باشد.')
        salt = secrets.token_bytes(32)
        record = dict(salt=salt.hex(), iterations=600000,
                      hash=hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 600000).hex())
        updated = {**self.data, 'admin': record}
        save_profile(self.path, updated)
        self.data = updated

    def verify(self, password):
        if time.monotonic() < self.locked_until:
            raise ValueError('تلاش‌های ناموفق زیاد است؛ پس از ۳۰ ثانیه دوباره امتحان کنید.')
        record = self.data.get('admin')
        if not record:
            return False
        calculated = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(record['salt']), record['iterations']).hex()
        matched = hmac.compare_digest(calculated, record['hash'])
        if matched:
            self.failures = 0
        else:
            self.failures += 1
            if self.failures >= 5:
                self.locked_until = time.monotonic() + 30
                self.failures = 0
        return matched

    @property
    def logo_locked(self):
        return bool(self.embedded_logo)

    @property
    def ui(self):
        ui = display_settings(DEFAULTS, self.data.get('ui', {}))
        for key, previous in dict(accent='#146e87', map_line='#7c97a6',
                                  map_fill='#fafcfd', map_background='#eaf2f6').items():
            if ui.get(key) == previous:
                ui[key] = DEFAULTS[key]
        if self.logo_locked:
            ui['logo'] = ''
            return ui
        # Resolve against the application, never the working directory or the
        # old computer's user profile. The shipped logo takes precedence.
        for name in ('logo.png', 'logo.jpg', 'logo.jpeg', 'logo.bmp', 'logo.ico'):
            candidate = self.branding_folder / name
            if candidate.is_file() and not QtGui.QImage(str(candidate)).isNull():
                ui['logo'] = str(candidate)
                break
        return ui

    def install_brand_logo(self, filename):
        """Atomically install a portable PNG beside the application."""
        if self.logo_locked:
            raise ValueError('لوگوی این نسخه داخل برنامه ثابت شده و قابل تعویض نیست.')
        image = QtGui.QImage(str(filename))
        if image.isNull():
            raise ValueError('لوگو باید تصویر معتبر PNG، JPG، BMP یا ICO باشد.')
        self.branding_folder.mkdir(parents=True, exist_ok=True)
        target = self.branding_folder / 'logo.png'
        fd, name = tempfile.mkstemp(prefix='logo_', suffix='.tmp', dir=self.branding_folder)
        os.close(fd)
        try:
            if not image.save(name, 'PNG'):
                raise ValueError('ذخیرهٔ لوگو ممکن نشد.')
            os.replace(name, target)
        finally:
            if os.path.exists(name):
                os.unlink(name)
        return str(target)

    def copy_logo(self, filename):
        image = QtGui.QImage(str(filename))
        if image.isNull():
            raise ValueError('لوگو باید تصویر معتبر PNG، JPG، BMP یا ICO باشد.')
        self.folder.mkdir(parents=True, exist_ok=True)
        target = self.folder / ('logo_' + uuid.uuid4().hex + '.png')
        if not image.save(str(target), 'PNG'):
            raise ValueError('ذخیرهٔ لوگو ممکن نشد.')
        return str(target)


def traditional(reference):
    reference.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return reference


def map_layers(filename):
    ds = ogr.Open(str(filename))
    if ds is None:
        return []
    return [(ds.GetLayer(i).GetName(), ds.GetLayer(i).GetSpatialRef() is not None)
            for i in range(ds.GetLayerCount())]


def load_map_file(filename, layer_name=None, source_epsg=None):
    """Read local vectors without simplification, or a bounded raster preview."""
    filename = Path(filename)
    if not filename.is_file():
        raise ValueError('فایل نقشه پیدا نشد: ' + str(filename))
    if filename.suffix.lower() in ('.tif', '.tiff', '.vrt'):
        return load_raster_map(filename, source_epsg)
    ds = ogr.Open(str(filename))
    if ds is None:
        raise ValueError('نقشهٔ برداری خوانده نشد؛ فایل‌های همراه Shapefile را هم بررسی کنید.')
    layer = ds.GetLayerByName(layer_name) if layer_name else ds.GetLayer(0)
    if layer is None:
        raise ValueError('لایهٔ انتخاب‌شده در فایل موجود نیست.')
    source = layer.GetSpatialRef()
    if source_epsg:
        source = osr.SpatialReference()
        source.ImportFromEPSG(int(source_epsg))
    if source is None:
        raise ValueError('سیستم مختصات نقشه مشخص نیست؛ کد EPSG صحیح را وارد کنید.')
    source = traditional(source.Clone())
    target = osr.SpatialReference()
    target.ImportFromEPSG(3857)
    geographic = osr.SpatialReference()
    geographic.ImportFromEPSG(4326)
    traditional(geographic)
    to_geographic = osr.CoordinateTransformation(source, geographic)
    transform = osr.CoordinateTransformation(geographic, traditional(target))
    paths, count, vertices = [], 0, 0
    labels = []
    bounds = None

    def add_geometry(geom, label):
        nonlocal bounds, vertices
        kind = ogr.GT_Flatten(geom.GetGeometryType())
        if kind not in (ogr.wkbPoint, ogr.wkbLineString, ogr.wkbLinearRing, ogr.wkbPolygon):
            for i in range(geom.GetGeometryCount()):
                add_geometry(geom.GetGeometryRef(i), label)
            return
        if kind == ogr.wkbPoint:
            x, y, *_ = geom.GetPoint()
            if math.isfinite(x) and math.isfinite(y):
                paths.append(('point', (x, -y), label))
                rect = QtCore.QRectF(x, -y, 0.001, 0.001)
                bounds = rect if bounds is None else bounds.united(rect)
            return
        path = QtGui.QPainterPath()
        path.setFillRule(QtCore.Qt.OddEvenFill)
        rings = [geom.GetGeometryRef(i) for i in range(geom.GetGeometryCount())] if kind == ogr.wkbPolygon else [geom]
        for ring in rings:
            previous = None
            for i in range(ring.GetPointCount()):
                vertices += 1
                if vertices > 5000000:
                    raise ValueError('نقشه بیش از ۵ میلیون رأس دارد؛ یک لایهٔ کوچک‌تر برای پیش‌نمایش انتخاب کنید.')
                x, y, *_ = ring.GetPoint(i)
                if not (math.isfinite(x) and math.isfinite(y)):
                    raise ValueError('مختصات نامعتبر پس از تبدیل سیستم مختصات نقشه.')
                if previous is None or abs(x - previous) > 20037508.35:
                    path.moveTo(x, -y)
                else:
                    path.lineTo(x, -y)
                previous = x
        if not path.isEmpty():
            paths.append(('polygon' if kind == ogr.wkbPolygon else 'line', path, label))
            rect = path.boundingRect()
            bounds = rect if bounds is None else bounds.united(rect)

    def clamp_latitudes(geometry):
        for i in range(geometry.GetPointCount()):
            x, y, *_ = geometry.GetPoint(i)
            geometry.SetPoint_2D(i, x, max(-85.05112878, min(85.05112878, y)))
        for i in range(geometry.GetGeometryCount()):
            clamp_latitudes(geometry.GetGeometryRef(i))

    name_field = next((name for name in ('NAME_FA', 'نام', 'NAME', 'name', 'NAME_LONG', 'ADMIN', 'LABEL') if layer.GetLayerDefn().GetFieldIndex(name) >= 0), None)
    for feature in layer:
        geometry = feature.GetGeometryRef()
        if geometry is None or geometry.IsEmpty():
            continue
        geometry = geometry.Clone()
        if geometry.Transform(to_geographic) != 0:
            raise ValueError(f'تبدیل مختصات عارضهٔ {feature.GetFID()} ممکن نشد.')
        clamp_latitudes(geometry)
        if geometry.Transform(transform) != 0:
            raise ValueError(f'تبدیل مختصات عارضهٔ {feature.GetFID()} ممکن نشد.')
        label = str(feature.GetField(name_field) or '') if name_field else ''
        add_geometry(geometry, label or f'{layer.GetName()} | FID={feature.GetFID()}')
        if label.strip():
            anchor_geom = geometry
            if ogr.GT_Flatten(geometry.GetGeometryType()) == ogr.wkbMultiPolygon:
                anchor_geom = max((geometry.GetGeometryRef(i) for i in range(geometry.GetGeometryCount())),
                                  key=lambda g: abs(g.GetArea()))
            kind = ogr.GT_Flatten(anchor_geom.GetGeometryType())
            anchor = anchor_geom if kind == ogr.wkbPoint else anchor_geom.PointOnSurface() if kind == ogr.wkbPolygon else anchor_geom.Centroid()
            if anchor is not None and not anchor.IsEmpty():
                x, y, *_ = anchor.GetPoint()
                if math.isfinite(x) and math.isfinite(y):
                    labels.append(dict(text=label.strip(), position=(x, -y),
                                       priority=abs(anchor_geom.GetArea()) if kind == ogr.wkbPolygon else 0))
        count += 1
        if count > 250000:
            raise ValueError('نقشه بیش از ۲۵۰ هزار عارضه دارد؛ لایهٔ کوچک‌تری انتخاب کنید.')
    if not paths:
        raise ValueError('نقشه هیچ هندسهٔ قابل‌نمایشی ندارد.')
    return dict(kind='vector', paths=paths, bounds=bounds, count=count,
                filename=str(filename), layer=layer.GetName(), source_epsg=source_epsg, labels=labels)


def load_raster_map(filename, source_epsg=None):
    source = gdal.Open(str(filename))
    if source is None or source.RasterCount < 1:
        raise ValueError('نقشهٔ رستری خوانده نشد.')
    if not source.GetProjection() and not source_epsg:
        raise ValueError('رستر سیستم مختصات ندارد؛ کد EPSG آن را مشخص کنید.')
    options = dict(format='MEM', dstSRS='EPSG:3857', resampleAlg='bilinear', dstAlpha=True,
                   width=1400 if source.RasterXSize >= source.RasterYSize else 0,
                   height=1400 if source.RasterYSize > source.RasterXSize else 0)
    if source_epsg:
        options['srcSRS'] = f'EPSG:{source_epsg}'
    warped = gdal.Warp('', source, **options)
    if warped is None or max(warped.RasterXSize, warped.RasterYSize) > 4096:
        raise ValueError('تولید پیش‌نمایش رستر با این محدوده ممکن نشد.')
    channels = []
    rgb = source.RasterCount >= 3
    for index in (1, 2, 3) if rgb else (1,):
        band = warped.GetRasterBand(index)
        data = band.ReadAsArray()
        if band.DataType != gdal.GDT_Byte:
            valid = data[np.isfinite(data)]
            low, high = np.percentile(valid, [2, 98]) if valid.size else (0, 1)
            data = np.nan_to_num(np.clip((data - low) * 255 / max(float(high - low), 1e-12), 0, 255)).astype(np.uint8)
        channels.append(data.astype(np.uint8))
    if not rgb:
        channels *= 3
    channels.append(warped.GetRasterBand(warped.RasterCount).ReadAsArray().astype(np.uint8))
    rgba = np.ascontiguousarray(np.stack(channels, axis=2))
    height, width = rgba.shape[:2]
    image = QtGui.QImage(rgba.data, width, height, width * 4, QtGui.QImage.Format_RGBA8888).copy()
    gt = warped.GetGeoTransform()
    bounds = QtCore.QRectF(gt[0], -gt[3], width * gt[1], -height * gt[5])
    return dict(kind='raster', image=image, transform=gt, bounds=bounds, count=1,
                filename=str(filename), layer=None, source_epsg=source_epsg)


def copy_map_files(filename, folder):
    """Keep an offline private copy, including shapefile sidecars."""
    filename, folder = Path(filename), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / ('map_' + uuid.uuid4().hex)
    destination.mkdir()
    try:
        if filename.suffix.lower() == '.shp':
            for suffix in ('.shp', '.shx', '.dbf'):
                if not any(p.stem.lower() == filename.stem.lower() and p.suffix.lower() == suffix for p in filename.parent.iterdir()):
                    raise ValueError('فایل همراه Shapefile موجود نیست: ' + suffix)
            files = [p for p in filename.parent.iterdir() if p.is_file() and
                     ((p.stem.lower() == filename.stem.lower() and p.suffix.lower() in {'.shp', '.shx', '.dbf', '.prj', '.cpg', '.qpj', '.sbn', '.sbx'}) or p.name.lower() == filename.name.lower() + '.xml')]
        else:
            files = [filename]
        for path in files:
            shutil.copy2(path, destination / path.name)
        return str(destination / filename.name)
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise


class MapLoader(QtCore.QObject):
    ready = QtCore.Signal(object, object)
    failed = QtCore.Signal(str)
    finished = QtCore.Signal()

    def __init__(self, filename, layer, epsg, destination=None):
        super().__init__()
        self.filename, self.layer, self.epsg, self.destination = filename, layer, epsg, destination

    @QtCore.Slot()
    def run(self):
        try:
            data = load_map_file(self.filename, self.layer, self.epsg)
            path = copy_map_files(self.filename, self.destination) if self.destination else self.filename
            self.ready.emit(data, dict(path=str(path), layer=self.layer, source_epsg=self.epsg))
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.finished.emit()


class PersonalizationDialog(QtWidgets.QDialog):
    def __init__(self, preferences, parent=None):
        super().__init__(parent)
        self.preferences = preferences
        from professional_ui import STYLE
        import studio_language as display
        display.initialize()
        self.setWindowTitle('ظاهر برنامه  •  Fast Viewshed Studio Ultra')
        self.setLayoutDirection(display.direction())
        self.setStyleSheet(display.theme(STYLE + '''
            QDialog {background:#171c23}
            QDialog QLabel {color:#dbecf4}
            QDialog QLineEdit, QDialog QSpinBox, QDialog QPushButton {padding:4px 9px;min-height:23px}
            QScrollArea, QWidget#appearanceFields {background:#171c23; border:0}
            QDialog QPushButton#apply {background:#08796e;color:#ffffff;border:1px solid #94ebdc;font-weight:600}
            QDialog QPushButton#apply:hover {background:#086c64}
            QDialog QPushButton:focus {border:2px solid #f6be67}
        '''))
        screen = self.screen().availableGeometry()
        self.resize(min(568, screen.width()-28), min(540, screen.height()-72))
        panel = QtWidgets.QVBoxLayout(self)
        panel.setContentsMargins(18, 14, 18, 14)
        panel.setSpacing(12)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        fields = QtWidgets.QWidget()
        fields.setObjectName('appearanceFields')
        form = QtWidgets.QFormLayout(fields)
        form.setRowWrapPolicy(QtWidgets.QFormLayout.WrapLongRows)
        form.setContentsMargins(4, 1, 4, 2)
        scroll.setWidget(fields)
        panel.addWidget(scroll, 1)
        form.setVerticalSpacing(8)
        form.setHorizontalSpacing(20)
        header = QtWidgets.QLabel('ظاهر محیط کار')
        header.setStyleSheet('font-size:17px; font-weight:600; color:#83e0cf;')
        panel.insertWidget(0, header)
        ui = preferences.ui
        self.title = QtWidgets.QLineEdit(ui['title'])
        self.title.setMaxLength(160)
        self.font_size = QtWidgets.QSpinBox()
        self.font_size.setRange(11, 20)
        self.font_size.setValue(ui['font_size'])
        form.addRow('عنوان نوار بالا', self.title)
        form.addRow('اندازهٔ متن', self.font_size)
        def swatch(button):
            image = QtGui.QPixmap(44, 28)
            image.fill(QtCore.Qt.transparent)
            brush = QtGui.QPainter(image)
            brush.setRenderHint(QtGui.QPainter.Antialiasing)
            brush.setPen(QtGui.QPen(QtGui.QColor('#8fa9b7'), 2))
            brush.setBrush(QtGui.QColor(button.text()))
            brush.drawRoundedRect(1, 1, 42, 26, 6, 6)
            brush.end()
            button.setIcon(QtGui.QIcon(image))
            button.setIconSize(QtCore.QSize(22, 14))

        self.swatch = swatch
        self.colors = {}
        for key, label in [('accent', 'رنگ اصلی'), ('map_line', 'رنگ خطوط نقشه'),
                           ('map_fill', 'رنگ داخل محدوده‌ها'), ('map_background', 'رنگ پس‌زمینهٔ نقشه')]:
            button = QtWidgets.QPushButton(ui[key])
            button.setAccessibleName(label)
            swatch(button)
            button.setLayoutDirection(QtCore.Qt.LeftToRight)
            button.clicked.connect(lambda checked=False, k=key: self.choose_color(k))
            self.colors[key] = button
            form.addRow(label, button)
        self.logo_path = ui['logo']
        self.new_logo = None
        self.logo_label = QtWidgets.QLabel(Path(self.logo_path).name if self.logo_path else 'لوگوی همراه برنامه')
        form.addRow('لوگوی شروع', self.logo_label)
        logo = QtWidgets.QPushButton('انتخاب لوگوی همراه برنامه…')
        self.logo_button = logo
        if preferences.logo_locked:
            self.logo_label.setText('تصویر انتخابی مالک')
            logo.setParent(self)
            logo.setEnabled(False)
            logo.hide()
        else:
            logo.clicked.connect(self.choose_logo)
            form.addRow(logo)
        self.new_password = QtWidgets.QLineEdit()
        self.new_password.setEchoMode(QtWidgets.QLineEdit.Password)
        self.new_password.setPlaceholderText('برای حفظ رمز فعلی خالی بگذارید')
        self.confirm_password = QtWidgets.QLineEdit()
        self.confirm_password.setEchoMode(QtWidgets.QLineEdit.Password)
        form.addRow('رمز جدید مدیر (حداقل ۵ نویسه)', self.new_password)
        form.addRow('تکرار رمز جدید', self.confirm_password)
        note = QtWidgets.QLabel('لوگوی صفحهٔ شروع در ابزار ساخت مالک انتخاب می‌شود. آیکون برنامه ثابت است.' if preferences.logo_locked else 'لوگو در پوشهٔ Branding کنار برنامه ذخیره می‌شود و از اجرای بعد در صفحهٔ شروع دیده می‌شود. برای انتقال، کل پوشهٔ برنامه را کپی کنید. رمز فقط از بخش شخصی‌سازی داخل برنامه محافظت می‌کند، نه از دسترسی مستقیم به فایل‌ها.')
        note.setWordWrap(True)
        form.addRow(note)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.Save).setText('ذخیره')
        buttons.button(QtWidgets.QDialogButtonBox.Save).setObjectName('apply')
        buttons.button(QtWidgets.QDialogButtonBox.Cancel).setText('انصراف')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        panel.addWidget(buttons)
        display.localize(self)

    def choose_color(self, key):
        color = QtWidgets.QColorDialog.getColor(QtGui.QColor(self.colors[key].text()), self)
        if color.isValid():
            self.colors[key].setText(color.name())
            self.swatch(self.colors[key])

    def choose_logo(self):
        if self.preferences.logo_locked:
            return
        from studio_language import label
        name, _ = QtWidgets.QFileDialog.getOpenFileName(self, label('لوگوی اختصاصی'), '', 'Images (*.png *.jpg *.jpeg *.bmp *.ico)')
        if name:
            if QtGui.QImage(name).isNull():
                QtWidgets.QMessageBox.warning(self, 'لوگو', 'این تصویر قابل‌خواندن نیست.')
                return
            self.new_logo = name
            self.logo_label.setText(Path(name).name)

    def accept(self):
        password = self.new_password.text()
        if (password or self.confirm_password.text()) and (len(password) < 5 or password != self.confirm_password.text()):
            QtWidgets.QMessageBox.warning(self, 'رمز مدیر', 'رمز حداقل ۵ نویسه باشد و تکرار آن یکسان باشد.')
            return
        previous = self.preferences.data
        try:
            logo = self.preferences.install_brand_logo(self.new_logo) if self.new_logo else self.logo_path
            selected = dict(title=self.title.text().strip() or DEFAULTS['title'],
                font_size=self.font_size.value(), logo=logo, **{k: b.text() for k, b in self.colors.items()})
            self.preferences.data = dict(previous, ui=selected)
            if password:
                self.preferences.set_password(password)
            else:
                self.preferences.save()
        except (OSError, ValueError, RecursionError):
            # A later successful save must not include changes from a failed attempt.
            self.preferences.data = previous
            QtWidgets.QMessageBox.warning(self, 'ذخیرهٔ تنظیمات',
                'تنظیمات قبلی حفظ شد. فضای خالی و اجازهٔ نوشتن در پوشهٔ تنظیمات را بررسی کنید.')
            return
        super().accept()


def create_splash(preferences, default_logo=None):
    """Compatibility entry point. Use the same opening as the installed program."""
    from studio_splash import create_splash as opening
    return opening(preferences, default_logo, QtWidgets.QApplication.applicationVersion() or '3.7.4')
