"""Shared desktop palette and readable map annotations; no network resources."""
import hashlib
import math
from osgeo import osr
from sample_spacing import horizontal_reference
from PySide6 import QtCore, QtGui, QtWidgets

MAP_DEFAULTS = dict(accent='#20b8d6', map_line='#477d96', map_fill='#1b3b52',
                    map_background='#0b1c2c')
STYLE = '''
QWidget {font-family:"Segoe UI","Tahoma";font-size:12px;color:#deedf7;}
QMainWindow,QDialog {background:#0b1524;}
QWidget#formPanel,QScrollArea,QScrollArea>QWidget>QWidget {background:#0b1524;}
QLabel {background:transparent;}
QLabel#title {font-size:25px;font-weight:800;color:#f4fbff;padding:6px 0;}
QGroupBox {font-weight:600;border:1px solid #29455c;border-radius:12px;margin-top:17px;
 padding:19px 10px 10px;background:#12263a;}
QGroupBox::title {subcontrol-origin:margin;padding:2px 9px;color:#a9e9ff;}
QGroupBox[priority="true"] {border-width:2px;font-size:14px;font-weight:800;}
QGroupBox#inputSection {border-color:#358cdb;background:#102b45;}
QGroupBox#dimensionSection {border-color:#22b8b0;background:#103236;}
QGroupBox#outputSection {border-color:#9980ef;background:#28233f;}
QGroupBox#inputSection::title {color:#a5d7ff;background:#173b5c;border-radius:5px;}
QGroupBox#dimensionSection::title {color:#8ff3db;background:#174440;border-radius:5px;}
QGroupBox#outputSection::title {color:#d9c8ff;background:#3b315a;border-radius:5px;}
QLineEdit,QComboBox,QDoubleSpinBox,QSpinBox {padding:8px;border:1px solid #416079;
 border-radius:7px;background:#0c1e30;selection-background-color:#147cb0;color:#f3faff;}
QLineEdit:focus,QComboBox:focus,QDoubleSpinBox:focus,QSpinBox:focus {border:2px solid #2bc6e2;}
QComboBox QAbstractItemView {background:#122d43;color:#f1f8ff;selection-background-color:#176b93;}
QListWidget {background:#0c1e30;alternate-background-color:#132b40;color:#f1f8ff;
 border:1px solid #416079;border-radius:7px;padding:3px;}
QListWidget::item {padding:4px;}
QListWidget::item:selected {background:#235775;color:white;}
QPushButton {padding:9px 13px;border:1px solid #436680;border-radius:8px;background:#1a3b54;font-weight:600;}
QPushButton:hover {background:#235775;border-color:#47c4e0;}
QPushButton:pressed {background:#117d9e;}
QPushButton#run {background:#20b8d6;color:#041824;font-weight:800;border-color:#75e3ed;}
QPushButton#run:hover {background:#5cdaeb;}
QPushButton:disabled {color:#73899c;background:#1b2a3a;border-color:#2c4052;}
QCheckBox,QRadioButton {spacing:7px;padding:3px;}
QCheckBox::indicator {width:17px;height:17px;border:1px solid #678ca5;border-radius:4px;background:#0b2033;}
QCheckBox::indicator:checked {background:#20b8d6;border:3px solid #a0eff7;}
QRadioButton::indicator:checked {background:#20b8d6;}
QTabWidget::pane {border:1px solid #36556c;border-radius:9px;background:#102338;}
QTabBar::tab {background:#122b40;color:#b2cbdd;padding:10px 16px;border-radius:6px;margin:2px;}
QTabBar::tab:selected {background:#1d617e;color:#ffffff;border-bottom:3px solid #2cd6db;}
QScrollBar:vertical {background:#102338;width:15px;border-radius:7px;margin:0;}
QScrollBar::handle:vertical {background:#426e89;min-height:38px;border-radius:7px;}
QScrollBar::handle:vertical:hover {background:#2fc1d7;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QLabel#mapAttribution {font-size:10px;color:#9abbd0;padding:5px;}
QGraphicsView {border:1px solid #375d76;border-radius:9px;background:#0b1c2c;}
QProgressBar {border:1px solid #406179;border-radius:6px;text-align:center;height:19px;background:#0a1a2a;}
QProgressBar::chunk {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #348de1,stop:1 #23d2b1);border-radius:5px;}
QPlainTextEdit {background:#081420;color:#c9edf5;font-family:Consolas;border:1px solid #36556c;border-radius:8px;}
QToolTip {color:#f0f8ff;background:#1a3c54;border:1px solid #65cce0;padding:5px;}
'''


class SampleSpacingBox(QtWidgets.QGroupBox):
    def __init__(self, combo_type, spin_type, epsg, legacy_cell, resolution):
        super().__init__('فاصلهٔ نمونه‌برداری (Sample Spacing)')
        layout = QtWidgets.QGridLayout(self)
        self.epsg = epsg
        self.legacy_cell = legacy_cell
        self.resolution = resolution
        self.source_wkt = ''
        self.saved_values = {}
        self.unit_key = None
        self.mode = combo_type()
        for label, mode in (('پیکسل یکسان', 'square'), ('درجهٔ قوسی (WGS 84)', 'degrees'),
                            ('متر', 'meters'), ('واحد سیستم مختصات خروجی', 'projection')):
            self.mode.addItem(label, mode)
        layout.addWidget(QtWidgets.QLabel('روش تعیین فاصله'), 0, 0)
        layout.addWidget(self.mode, 0, 1, 1, 2)
        self.x, self.y = spin_type(), spin_type()
        self.unit_labels = []
        for row, (axis, widget) in enumerate((('X', self.x), ('Y', self.y)), 1):
            widget.setLocale(QtCore.QLocale.c())
            widget.setLayoutDirection(QtCore.Qt.LeftToRight)
            widget.setDecimals(14)
            widget.setRange(1e-14, 100_000_000)
            widget.setKeyboardTracking(False)
            widget.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
            widget.setMinimumWidth(110)
            label = QtWidgets.QLabel()
            self.unit_labels.append(label)
            layout.addWidget(QtWidgets.QLabel('محور ' + axis), row, 0)
            layout.addWidget(widget, row, 1)
            layout.addWidget(label, row, 2)
        note = QtWidgets.QLabel('فاصلهٔ کوچک‌تر، نمونه‌های ارتفاعی بیشتر و زمان محاسبهٔ طولانی‌تری دارد. فاصلهٔ زمینی هر محور در محل نقطه محاسبه می‌شود.')
        note.setWordWrap(True)
        layout.addWidget(note, 3, 0, 1, 3)
        layout.setColumnStretch(1, 1)
        self.mode.currentIndexChanged.connect(self.refresh)
        epsg.valueChanged.connect(self.refresh)
        self.refresh()

    def set_source_crs(self, wkt):
        self.source_wkt = wkt
        if self.mode.currentData() == 'projection' and not self.epsg.value():
            self.refresh()

    def selected_unit(self, mode):
        if mode == 'degrees':
            return 'angular', math.pi / 180, 'درجهٔ قوسی'
        if mode in ('square', 'meters'):
            return 'linear', 1.0, 'متر'
        ref = osr.SpatialReference()
        try:
            if self.epsg.value():
                ref.ImportFromEPSG(self.epsg.value())
            elif self.source_wkt:
                ref.ImportFromWkt(self.source_wkt)
            else:
                return 'pending', 1.0, 'شیپ‌فایل یا EPSG را انتخاب کنید'
            ref = horizontal_reference(ref)
            if ref.IsGeographic():
                name = ref.GetAngularUnitsName()
                label = 'درجهٔ قوسی' if name.casefold() in ('degree', 'degrees') else name
                return 'angular', ref.GetAngularUnits(), label
            if ref.IsProjected():
                name = ref.GetLinearUnitsName()
                label = {'metre': 'متر', 'meter': 'متر', 'foot': 'فوت',
                         'us survey foot': 'فوت نقشه‌برداری آمریکا'}.get(name.casefold(), name)
                return 'linear', ref.GetLinearUnits(), label
        except RuntimeError:
            pass
        return 'pending', 1.0, 'واحد نامشخص'

    def refresh(self):
        mode = self.mode.currentData()
        manual = mode != 'square'
        kind, factor, label = self.selected_unit(mode)
        default = math.radians(0.000113044104) / factor if kind == 'angular' else 10 / factor
        step = math.radians(0.00001) / factor if kind == 'angular' else 1 / factor
        key = (kind, factor)
        if key != self.unit_key:
            if self.unit_key is not None:
                self.saved_values[self.unit_key] = (self.x.value(), self.y.value())
            values = self.saved_values.get(key, (default, default))
            for widget, value in zip((self.x, self.y), values):
                with QtCore.QSignalBlocker(widget):
                    widget.setSingleStep(step)
                    widget.setValue(value)
            self.unit_key = key
        for widget, unit_label in zip((self.x, self.y), self.unit_labels):
            widget.setEnabled(manual and kind != 'pending')
            unit_label.setText(label)
        self.legacy_cell.setEnabled(not manual)
        self.resolution.setEnabled(not manual)


def ground_preview_size(shape, dx, dy):
    """Fit the physical footprint to the preview, including rectangular cells."""
    rows, columns = shape
    width, height = columns * dx, rows * dy
    scale = min(1400, max(shape)) / max(width, height)
    return QtCore.QSize(max(1, round(width * scale)), max(1, round(height * scale)))


class ProfessionalMapMixin:
    """Screen-space labels stay readable on zoom and do not cover each other."""
    def replace_background(self, data):
        super().replace_background(data)
        best = {}
        for label in data.get('labels', []):
            text = label['text'].strip()
            if text and (text not in best or label['priority'] > best[text]['priority']):
                best[text] = label
        self.country_labels = sorted(best.values(), key=lambda x: x['priority'], reverse=True)
        self.labels_visible = getattr(self, 'labels_visible', True)
        self.viewport().update()

    def apply_map_style(self, ui):
        super().apply_map_style(ui)
        base = QtGui.QColor(ui.get('map_fill', MAP_DEFAULTS['map_fill']))
        for item in self.background_items:
            if isinstance(item, QtWidgets.QGraphicsPathItem) and item.data(0) != 'line':
                shade = hashlib.sha256(item.toolTip().encode('utf-8')).digest()[0]
                item.setBrush(QtGui.QBrush(base.lighter(92 + shade % 32)))
        self.viewport().update()

    def set_observers(self, observers, radius=100000):
        super().set_observers(observers, radius)
        for item in self.point_items:
            item.setRect(-7, -7, 14, 14)
            item.setBrush(QtGui.QBrush(QtGui.QColor('#ff304d')))
            item.setPen(QtGui.QPen(QtGui.QColor('#ffffff'), 2.3))
            halo = QtWidgets.QGraphicsEllipseItem(-11, -11, 22, 22, item)
            halo.setPen(QtGui.QPen(QtGui.QColor('#ff304d'), 2))
            halo.setBrush(QtGui.QColor(255, 48, 77, 45))
            halo.setZValue(-1)
        self.viewport().update()

    def update_map_details(self):
        super().update_map_details()
        self.viewport().update()

    def set_labels_visible(self, visible):
        self.labels_visible = visible
        self.viewport().update()

    def drawForeground(self, painter, rect):
        super().drawForeground(painter, rect)
        self.visible_country_labels = []
        if not getattr(self, 'labels_visible', True):
            return
        painter.save()
        painter.resetTransform()
        font = QtGui.QFont('Segoe UI', 9)
        font.setWeight(QtGui.QFont.DemiBold)
        painter.setFont(font)
        metrics = QtGui.QFontMetricsF(font)
        viewport = self.viewport().rect().adjusted(3, 3, -3, -3)
        buckets = {}
        def cells_for(box):
            return [(x, y) for x in range(int(box.left()//80), int(box.right()//80)+1)
                    for y in range(int(box.top()//30), int(box.bottom()//30)+1)]
        for item in self.point_items:
            point = self.mapFromScene(item.pos())
            if viewport.contains(point):
                box = QtCore.QRectF(point.x()-14, point.y()-14, 28, 28)
                for cell in cells_for(box):
                    buckets.setdefault(cell, []).append(box)
        for candidate in getattr(self, 'country_labels', []):
            point = self.mapFromScene(QtCore.QPointF(*candidate['position']))
            if not viewport.contains(point):
                continue
            text = metrics.elidedText(candidate['text'], QtCore.Qt.ElideRight, 170)
            box = QtCore.QRectF(point.x()-metrics.horizontalAdvance(text)/2-5,
                                point.y()-metrics.height()/2-3,
                                metrics.horizontalAdvance(text)+10, metrics.height()+6)
            cells = cells_for(box)
            if not QtCore.QRectF(viewport).contains(box):
                continue
            if any(box.intersects(r) for cell in cells for r in buckets.get(cell, [])):
                continue
            for cell in cells:
                buckets.setdefault(cell, []).append(box.adjusted(-2, -2, 2, 2))
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QColor(5, 18, 31, 200))
            painter.drawRoundedRect(box, 4, 4)
            painter.setPen(QtGui.QColor('#eefaff'))
            painter.drawText(box, QtCore.Qt.AlignCenter, text)
            self.visible_country_labels.append((candidate['text'], box))
        painter.restore()

# Studio chrome is kept separate from all geometry/preview rendering.
STYLE += '''
QMainWindow,QDialog,QWidget#studioRoot {background:#0b1120;}
QWidget#studioHeader {border:1px solid #374464;border-radius:12px;}
QLabel#title {font-size:23px;font-weight:800;color:#f8faff;padding:1px 5px;}
QLabel#licenseBadge {color:#b4cbe0;font-size:11px;}
QLabel#studioSectionTitle {color:#edf4ff;font-size:18px;font-weight:800;padding:3px 4px;}
QWidget#formPanel {background:#111b2e;border:1px solid #425071;border-radius:13px;}
QGroupBox[priority="true"] {border-width:1px;}
QGroupBox#inputSection {border-color:#5965a5;background:#192641;}
QGroupBox#dimensionSection {border-color:#3a777d;background:#172b3b;}
QGroupBox#outputSection {border-color:#6a5795;background:#201e3a;}
QGroupBox#inputSection::title {color:#d8d6ff;background:#29365b;}
QGroupBox#dimensionSection::title {color:#9df4e9;background:#244454;}
QGroupBox#outputSection::title {color:#e2d4ff;background:#382e54;}
QPushButton {background:#1b2b48;border-color:#485c81;}
QPushButton:hover {background:#243d5c;border-color:#78bbef;}
QTabWidget::pane {background:#0f1b2d;border:1px solid #3c4b6c;border-radius:11px;}
QTabBar::tab {background:#18233a;color:#c3d2e8;padding:8px 15px;}
QTabBar::tab:selected {background:#17475a;border-bottom:3px solid #43e6de;color:#f2ffff;}
QWidget#studioQueue,QWidget#studioSummary {
    background:#152037;border:1px solid #465476;border-radius:12px;
}
QListWidget#studioCards {background:transparent;border:0;padding:0;}
QListWidget#studioCards::item {padding:0;}
QListWidget#studioCards::item:selected {background:transparent;}
QLabel#studioMuted {color:#a5bbd5;}
QLabel#studioMetric {color:#daeeff;font-weight:700;font-size:13px;}
QSplitter::handle {background:#0b1120;}
'''

def studio_run_style(accent):
    color = QtGui.QColor(accent)
    if not color.isValid():
        color = QtGui.QColor('#20b8d6')
    if color.name() == '#20b8d6':
        start, end, border, ink = '#46ffe0', '#608cff', '#a2edfd', '#081628'
    else:
        start, end = color.lighter(155).name(), color.lighter(125).name()
        border = color.name()
        lightness = min(QtGui.QColor(start).lightnessF(), QtGui.QColor(end).lightnessF())
        ink = '#f9f8ff' if lightness < .53 else '#081628'
    return (
        'QPushButton#run {min-height:36px;border-radius:10px;font-size:17px;font-weight:800;'
        f'color:{ink};border:1px solid {border};'
        f'background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {end},stop:1 {start});'
        '} QPushButton#run:hover {border:2px solid #ecf8ff;}'
        'QPushButton#run:disabled {background:#25354e;color:#b1c2d7;border:1px solid #4d5e7b;}'
    )


class StudioHeader(QtWidgets.QWidget):
    """Quiet contour artwork behind the native title and controls."""
    def __init__(self):
        super().__init__()
        self.setObjectName('studioHeader')
        self.setMinimumHeight(52)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        r = QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        bound = QtGui.QPainterPath()
        bound.addRoundedRect(r, 12, 12)
        background = QtGui.QLinearGradient(0, 0, self.width(), self.height())
        background.setColorAt(0, QtGui.QColor('#141a35'))
        background.setColorAt(.5, QtGui.QColor('#101c30'))
        background.setColorAt(1, QtGui.QColor('#142f43'))
        painter.fillPath(bound, background)
        painter.setClipPath(bound)
        width = self.width()
        for i in range(7):
            line = QtGui.QPainterPath(QtCore.QPointF(width * .32, -4 + 8*i))
            line.cubicTo(width*.43, 61 + 8*i, width*.54, -44 + 8*i, width*.65, 16 + 8*i)
            line.cubicTo(width*.72, 49 + 8*i, width*.79, -8 + 8*i, width*.86, 15 + 8*i)
            painter.setPen(QtGui.QPen(QtGui.QColor(126, 111, 237, 36 + i*4), 1))
            painter.drawPath(line)
        painter.setClipping(False)
        painter.setPen(QtGui.QPen(QtGui.QColor('#465378'), 1))
        painter.drawPath(bound)
        painter.end()


class StudioSummary(QtWidgets.QWidget):
    def __init__(self, progress):
        super().__init__()
        self.setObjectName('studioSummary')
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(10, 7, 10, 8)
        layout.setSpacing(4)
        head = QtWidgets.QHBoxLayout()
        label = QtWidgets.QLabel('خلاصه')
        label.setObjectName('studioMetric')
        self.ring = StudioRing()
        self.totals = QtWidgets.QLabel('۰ فایل  ·  ۰ خروجی')
        self.totals.setObjectName('studioMuted')
        head.addWidget(label)
        head.addWidget(self.totals, 1)
        head.addWidget(self.ring)
        layout.addLayout(head)
        layout.addWidget(progress)
        self.set_progress(0)

    @staticmethod
    def persian(value):
        return str(value).translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹'))

    def set_progress(self, percent):
        self.ring.set_value(percent)

    def set_counts(self, inputs, outputs):
        self.totals.setText(f'{self.persian(inputs)} فایل  ·  {self.persian(outputs)} خروجی')


class StudioQueue(QtWidgets.QWidget):
    """Read-only cards mirror the real processing queue and never drive it."""
    STATE = {
        'pending': ('در صف', '#c4b5fd'), 'running': ('در حال پردازش', '#77ebf0'),
        'done': ('انجام شد', '#7ce9c7'), 'error': ('خطا', '#ffadb6'),
        'cancelled': ('لغو شد', '#c7d3e2'),
    }

    def __init__(self):
        super().__init__()
        self.setObjectName('studioQueue')
        self.paths = []
        self.labels = {}
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 5)
        layout.setSpacing(3)
        title = QtWidgets.QLabel('صف پردازش')
        title.setObjectName('studioMetric')
        layout.addWidget(title)
        self.empty = QtWidgets.QLabel('هنوز فایلی به صف اضافه نشده.')
        self.empty.setObjectName('studioMuted')
        layout.addWidget(self.empty)
        self.cards = QtWidgets.QListWidget()
        self.cards.setObjectName('studioCards')
        self.cards.setAccessibleName('وضعیت صف پردازش')
        self.cards.setFlow(QtWidgets.QListView.LeftToRight)
        self.cards.setWrapping(False)
        self.cards.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.cards.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.cards.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.cards.setFixedHeight(56)
        self.cards.setSpacing(4)
        layout.addWidget(self.cards)
        self.cards.hide()

    def set_paths(self, paths):
        from pathlib import Path
        self.paths = list(paths)
        self.labels.clear()
        self.cards.clear()
        self.cards.setVisible(bool(self.paths))
        self.empty.setVisible(not self.paths)
        if len(self.paths) > 250:  # Bound widget count for unusually large input queues.
            self.empty.setText(f'{StudioSummary.persian(len(self.paths))} فایل در صف؛ جزئیات کامل در گزارش اجرا.')
            self.empty.show()
        else:
            self.empty.setText('هنوز فایلی به صف اضافه نشده.')
        for path in self.paths[:250]:
            item = QtWidgets.QListWidgetItem()
            item.setSizeHint(QtCore.QSize(184, 37))
            self.cards.addItem(item)
            card = QtWidgets.QWidget()
            card.setObjectName('queueCard')
            card.setStyleSheet('QWidget#queueCard{border:1px solid #53688f;border-radius:8px;background:#1c2a43;}')
            row = QtWidgets.QHBoxLayout(card)
            row.setContentsMargins(6, 1, 6, 1)
            label = QtWidgets.QLabel(QtGui.QFontMetrics(card.font()).elidedText(Path(path).name, QtCore.Qt.ElideMiddle, 83))
            label.setLayoutDirection(QtCore.Qt.LeftToRight)
            label.setToolTip(str(path))
            label.setAccessibleName(Path(path).name)
            badge = QtWidgets.QLabel()
            row.addWidget(badge)
            row.addWidget(label, 1)
            self.cards.setItemWidget(item, card)
            self.labels[path] = badge, item
            self.mark(path, 'pending')

    def mark(self, path, state):
        if path not in self.labels:
            return
        badge, item = self.labels[path]
        label, color = self.STATE[state]
        badge.setText(label)
        badge.setAccessibleName(label)
        badge.setStyleSheet(f'color:{color};background:#222e48;border-radius:5px;padding:3px;')
        if state == 'running':
            self.cards.scrollToItem(item)

class StudioRing(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.percent = 0
        self.setFixedSize(53, 53)
        self.setAccessibleName('پیشرفت تحلیل')

    def set_value(self, value):
        self.percent = max(0, min(100, value))
        self.setAccessibleDescription(f'{self.percent}%')
        self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        r = QtCore.QRectF(self.rect()).adjusted(5, 5, -5, -5)
        painter.setPen(QtGui.QPen(QtGui.QColor('#314464'), 5))
        painter.drawEllipse(r)
        gradient = QtGui.QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QtGui.QColor('#617bf9'))
        gradient.setColorAt(1, QtGui.QColor('#39ebce'))
        pen = QtGui.QPen(QtGui.QBrush(gradient), 5)
        pen.setCapStyle(QtCore.Qt.RoundCap)
        painter.setPen(pen)
        painter.drawArc(r, 90*16, int(-360*16*self.percent/100))
        painter.setPen(QtGui.QColor('#f2faff'))
        font = painter.font()
        font.setBold(True)
        font.setPixelSize(13)
        painter.setFont(font)
        painter.drawText(r, QtCore.Qt.AlignCenter, StudioSummary.persian(self.percent)+'٪')
        painter.end()


def load_local_relief(filename, source_epsg=None):
    """Turn a local elevation raster into a bounded, georeferenced display image."""
    from pathlib import Path
    import numpy as np
    from osgeo import gdal

    path = Path(filename)
    if path.suffix.casefold() not in ('.tif', '.tiff') or not path.is_file():
        raise ValueError('برای نمای برجسته، یک فایل ارتفاعی GeoTIFF محلی انتخاب کنید.')
    source = gdal.OpenEx(str(path), gdal.OF_RASTER | gdal.OF_READONLY, allowed_drivers=['GTiff'])
    if source is None or source.RasterCount != 1:
        raise ValueError('نمای برجسته به GeoTIFF تک‌باندِ ارتفاع نیاز دارد؛ تصویر رنگی یا شیپ‌فایل کافی نیست.')
    band = source.GetRasterBand(1)
    if band.GetColorTable() is not None or gdal.DataTypeIsComplex(band.DataType):
        raise ValueError('فایل باید ارتفاع عددی داشته باشد، نه رنگ‌های طبقه‌بندی‌شده.')
    scale = band.GetScale()
    offset = band.GetOffset()
    raw_unit = band.GetUnitType().strip().casefold()
    units = {'': 1.0, 'm': 1.0, 'metre': 1.0, 'meter': 1.0, 'metres': 1.0,
             'meters': 1.0, 'ft': .3048, 'foot': .3048, 'feet': .3048,
             'us survey foot': 1200/3937, 'us-ft': 1200/3937}
    if raw_unit not in units:
        raise ValueError('واحد ارتفاع فایل شناخته نشد. GeoTIFF ارتفاعی با واحد متر یا فوت انتخاب کنید.')
    if not source.GetProjection() and not source_epsg:
        raise ValueError('سیستم مختصات GeoTIFF مشخص نیست؛ کد EPSG صحیح را وارد کنید.')
    options = dict(format='MEM', dstSRS='EPSG:3857', resampleAlg='bilinear', dstAlpha=True,
                   outputType=gdal.GDT_Float32, dstNodata=float('nan'), errorThreshold=0,
                   width=1400 if source.RasterXSize >= source.RasterYSize else 0,
                   height=1400 if source.RasterYSize > source.RasterXSize else 0)
    if source_epsg:
        options['srcSRS'] = f'EPSG:{source_epsg}'
    warped = gdal.Warp('', source, **options)
    if warped is None or max(warped.RasterXSize, warped.RasterYSize) > 4000:
        raise ValueError('تولید نمای برجسته برای محدودهٔ این فایل ممکن نشد.')
    raw = warped.GetRasterBand(1).ReadAsArray()
    alpha = warped.GetRasterBand(warped.RasterCount).ReadAsArray()
    valid = np.isfinite(raw) & (alpha > 0)
    if not valid.any():
        raise ValueError('فایل در محدودهٔ نمایش هیچ مقدار ارتفاع معتبری ندارد.')
    gt = warped.GetGeoTransform()
    h, w = raw.shape
    # In Web Mercator the coordinate step differs from local ground spacing.
    # The latitude factor is evaluated on each row for shading only.
    row_y = gt[3] + (np.arange(h, dtype=np.float64) + .5) * gt[5]
    ground = np.maximum(1 / np.cosh(row_y / 6378137.0), .04).astype(np.float32)[:, None]
    dx = max(abs(gt[1]), 1e-8) * ground
    dy = max(abs(gt[5]), 1e-8) * ground
    z = ((np.where(valid, raw, 0) * (1 if scale is None else scale))
         + (0 if offset is None else offset)).astype(np.float32) * units[raw_unit]

    # A short, NoData-aware display filter removes pixel stair-steps without
    # resampling on disk or changing the elevation input used for analysis.
    def display_smooth(values, passes):
        weights = valid.astype(np.float32)
        values = values * weights
        for _ in range(passes):
            for axis in (0, 1):
                def neighbors(a):
                    pads = [(0, 0), (0, 0)]
                    pads[axis] = (1, 1)
                    padded = np.moveaxis(np.pad(a, pads, mode='edge'), axis, 0)
                    return np.moveaxis((padded[:-2] + 2*padded[1:-1] + padded[2:])*.25, 0, axis)
                values = neighbors(values)
                weights = neighbors(weights)
        return np.divide(values, weights, out=z.copy(), where=weights > 1e-6)

    z = display_smooth(z, 2)
    def derivative(axis):
        a = np.roll(z, 1, axis=axis)
        b = np.roll(z, -1, axis=axis)
        a_valid = np.roll(valid, 1, axis=axis)
        b_valid = np.roll(valid, -1, axis=axis)
        if axis == 1:
            a_valid[:, 0] = False
            b_valid[:, -1] = False
        else:
            a_valid[0, :] = False
            b_valid[-1, :] = False
        # One-sided differences next to NoData; do not make a false cliff at an edge.
        diff = np.where(a_valid & b_valid, (b-a)*.5,
                        np.where(b_valid, b-z, np.where(a_valid, z-a, 0)))
        return diff / (dx if axis == 1 else dy)

    north, east = -derivative(0)*1.45, derivative(1)*1.45
    normal = np.sqrt(1 + east*east + north*north)
    def light(azimuth, elevation):
        az, el = math.radians(azimuth), math.radians(elevation)
        return np.maximum(0, (math.sin(el) - math.cos(el)*(math.sin(az)*east + math.cos(az)*north))/normal)
    shade = .78*light(315, 29) + .16*light(8, 48) + .06*light(260, 42)
    low, high = np.percentile(z[valid], [2, 98])
    height_range = float(high-low)
    elevation = np.clip((z-low)/max(height_range, 1.0), 0, 1)
    contours = 0
    if height_range >= 2.0:
        ideal = height_range / 25
        magnitude = 10 ** math.floor(math.log10(ideal))
        interval = min((magnitude, 2*magnitude, 5*magnitude, 10*magnitude),
                       key=lambda candidate: abs(candidate-ideal))
        phase = np.abs((z/interval + .5) % 1 - .5)
        slopes = np.maximum(np.abs(east*dx), np.abs(north*dy))/max(interval*1.45, 1e-8)
        line_width = np.clip(slopes*.88, .012, .16)
        levels = np.rint(z/interval).astype(np.int32)
        strength = np.where(levels % 5 == 0, 47, 28)
        contours = np.where((slopes > .008) & (slopes < .56),
                            np.maximum(0, 1-phase/line_width) * strength, 0)
    rgba = np.empty((h,w,4), dtype=np.uint8)
    for i, (base, strength, tint) in enumerate(((9,53,7), (22,68,11), (35,84,15))):
        rgba[:,:,i] = np.clip(base + shade*strength + elevation*tint + contours, 0, 255)
    rgba[:,:,3] = np.where(valid, 255, 0)
    image = QtGui.QImage(rgba.data, w, h, w*4, QtGui.QImage.Format_RGBA8888).copy()
    bounds = QtCore.QRectF(gt[0], -gt[3], w*gt[1], -h*gt[5])
    return dict(kind='raster', image=image, transform=gt, bounds=bounds, count=1,
                filename=str(path), layer=None, source_epsg=source_epsg, relief=True)
