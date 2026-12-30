"""Shared desktop palette and readable map annotations; no network resources."""
import hashlib
import logging
from collections import OrderedDict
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


class _PaintTile(QtCore.QRunnable):
    """Worker owns its painter and image. Never touch a scene, widget or pixmap here."""
    def __init__(self, channel, revision, key, spec, paths, background):
        super().__init__()
        self.channel, self.revision = channel, revision
        self.key, self.spec = key, spec
        self.paths, self.background = paths, background

    def run(self):
        image = None
        try:
            x, y, scale, width, height = self.spec
            image = QtGui.QImage(width + 4, height + 4, QtGui.QImage.Format_ARGB32_Premultiplied)
            image.fill(self.background)
            clip = QtCore.QRectF(x-3/scale, y-3/scale, (width+6)/scale, (height+6)/scale)
            with QtGui.QPainter(image) as painter:
                painter.setRenderHint(QtGui.QPainter.Antialiasing)
                painter.setTransform(QtGui.QTransform(scale, 0, 0, scale, 2-scale*x, 2-scale*y))
                for bounds, path, pen, brush in self.paths:
                    if clip.intersects(bounds):
                        painter.setPen(pen)
                        painter.setBrush(brush)
                        painter.drawPath(path)
        except Exception:
            logging.exception("Vector tile rendering failed")
            image = None
        try:
            self.channel.emit((self.revision, self.key, self.spec, image))
        except RuntimeError:
            pass  # View already destroyed.


class VectorTiles(QtCore.QObject):
    """One overview, bounded LRU of pixel-aligned tiles and one job in flight."""
    completed = QtCore.Signal(object)
    TILE = 768
    BUDGET = 48 * 1024 * 1024

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.revision = 0
        self.running = False
        self.paths = ()
        self.overview = None
        self.bytes = 0
        self.tiles = OrderedDict()
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._request)
        self.completed.connect(self._complete, QtCore.Qt.QueuedConnection)

    def reset(self, items):
        self.revision += 1
        self.timer.stop()
        self.tiles = OrderedDict()
        self.overview = None
        self.bytes = 0
        self.background = self.view.backgroundBrush().color()
        paths = []
        bounds = QtCore.QRectF()
        for item in items:
            if not isinstance(item, QtWidgets.QGraphicsPathItem):
                continue
            # Keep the original scene items available for tooltips and hit-testing.
            item.setFlag(QtWidgets.QGraphicsItem.ItemHasNoContents, False)
            path = QtGui.QPainterPath(item.path())
            rect = path.boundingRect().adjusted(-.001, -.001, .001, .001)
            paths.append((rect, path, item.pen(), item.brush()))
            bounds = bounds.united(rect)
        self.paths = tuple(paths)
        self.bounds = bounds
        if self.paths:
            # Defer until startup personalization has been applied.
            self.timer.start(0)

    def moved(self):
        if self.paths and self.overview:
            self.timer.start(85)

    def _visible(self, scale):
        view = self.view
        rect = view.mapToScene(view.viewport().rect()).boundingRect().intersected(self.bounds)
        if rect.isEmpty():
            return []
        step = self.TILE / scale
        x0, y0 = self.bounds.x(), self.bounds.y()
        keys = [(scale, x, y)
                for y in range(math.floor((rect.top()-y0)/step), math.ceil((rect.bottom()-y0)/step))
                for x in range(math.floor((rect.left()-x0)/step), math.ceil((rect.right()-x0)/step))]
        center = rect.center()
        keys.sort(key=lambda k: abs(x0+(k[1]+.5)*step-center.x()) + abs(y0+(k[2]+.5)*step-center.y()))
        return keys

    def _request(self):
        if self.running or not self.paths:
            return
        b = self.bounds
        if not self.overview:
            scale = 1440 / max(b.width(), b.height(), .001)
            key = None
            spec = (b.x(), b.y(), scale, math.ceil(b.width()*scale), math.ceil(b.height()*scale))
        else:
            if self.timer.isActive() or self.view.moving():
                return
            scale = self.view.transform().m11() * self.view.viewport().devicePixelRatioF()
            visible = self._visible(scale)
            # Never churn when the viewport alone exceeds the cache budget.
            limit = (self.BUDGET - self.overview[1].sizeInBytes()) // (4*(self.TILE+4)**2)
            for k in visible[:limit]:
                if k in self.tiles:
                    self.tiles.move_to_end(k)
            key = next((k for k in visible[:limit] if k not in self.tiles), None)
            if key is None:
                return
            spec = (b.x()+key[1]*self.TILE/scale, b.y()+key[2]*self.TILE/scale,
                    scale, self.TILE, self.TILE)
        self.running = True
        job = _PaintTile(self.completed, self.revision, key, spec, self.paths, self.background)
        QtCore.QThreadPool.globalInstance().start(job)

    @QtCore.Slot(object)
    def _complete(self, result):
        self.running = False
        revision, key, spec, image = result
        if revision == self.revision:
            if image is None or image.isNull():
                # Return to native Qt vector painting rather than lose a layer.
                self.paths = ()
                for item in self.view.background_items:
                    if isinstance(item, QtWidgets.QGraphicsPathItem):
                        item.setFlag(QtWidgets.QGraphicsItem.ItemHasNoContents, False)
            elif key is None:
                self.overview = spec, image
                for item in self.view.background_items:
                    if isinstance(item, QtWidgets.QGraphicsPathItem):
                        item.setFlag(QtWidgets.QGraphicsItem.ItemHasNoContents, True)
                self.bytes = image.sizeInBytes()
            elif key[0] == self.view.transform().m11() * self.view.viewport().devicePixelRatioF() and key in self._visible(key[0]):
                if key in self.tiles:
                    self.bytes -= self.tiles.pop(key)[1].sizeInBytes()
                self.tiles[key] = spec, image
                self.bytes += image.sizeInBytes()
                while self.bytes > self.BUDGET:
                    self.bytes -= self.tiles.popitem(last=False)[1][1].sizeInBytes()
            if key is None or not self.view.moving():
                self.view.viewport().update()
        self._request()

    def draw(self, painter, exposed):
        if not self.paths:
            return
        if not self.overview:
            return
        painter.save()
        painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
        def draw_image(entry):
            (x, y, scale, w, h), image = entry
            target = QtCore.QRectF(x, y, w/scale, h/scale).intersected(exposed)
            if not target.isEmpty():
                source = QtCore.QRectF(2+(target.x()-x)*scale, 2+(target.y()-y)*scale,
                                       target.width()*scale, target.height()*scale)
                painter.drawImage(target, image, source)
        draw_image(self.overview)
        if self.tiles:
            scale = self.view.transform().m11() * self.view.viewport().devicePixelRatioF()
            # Coarse cached tiles remain usable where sharper ones are still
            # pending. Iterate only the bounded cache, even after extreme zoom-out.
            for key in sorted(self.tiles, key=lambda k: abs(math.log(k[0]/scale)), reverse=True):
                if math.isclose(key[0], scale) or (self.overview[0][2] < key[0] < 4*scale):
                    draw_image(self.tiles[key])
        painter.restore()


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
        self._label_metrics = {}
        self._metric_key = None
        self._label_images = OrderedDict()
        self._label_bytes = 0
        self._layout_key = None
        if not hasattr(self, '_label_idle'):
            self._label_idle = QtCore.QTimer(self)
            self._label_idle.setSingleShot(True)
            self._label_idle.setInterval(100)
            self._label_idle.timeout.connect(self.viewport().update)
        self._label_positions = None
        if self.country_labels:
            import numpy as np
            self._label_positions = np.array([item['position'] for item in self.country_labels]).T
        self.viewport().update()

    def apply_map_style(self, ui):
        super().apply_map_style(ui)
        base = QtGui.QColor(ui.get('map_fill', MAP_DEFAULTS['map_fill']))
        for item in self.background_items:
            if isinstance(item, QtWidgets.QGraphicsPathItem) and item.data(0) != 'line':
                shade = hashlib.sha256(item.toolTip().encode('utf-8')).digest()[0]
                item.setBrush(QtGui.QBrush(base.lighter(92 + shade % 32)))
        self.tiles.reset(self.background_items)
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

    def _labels_in_motion(self):
        if getattr(self, 'country_labels', None):
            self._label_idle.start()

    def _draw_label(self, painter, box, text, font, dpr):
        # Render each label once per font and display scale. The cache holds
        # screen pixels only; the label position is always computed in this view.
        cached = self._label_images.get(text)
        if cached is None:
            w, h = math.ceil(box.width()+2), math.ceil(box.height()+2)
            image = QtGui.QPixmap(math.ceil(w*dpr), math.ceil(h*dpr))
            image.setDevicePixelRatio(dpr)
            image.fill(QtCore.Qt.transparent)
            with QtGui.QPainter(image) as p:
                p.setRenderHint(QtGui.QPainter.Antialiasing)
                p.setFont(font)
                p.setPen(QtCore.Qt.NoPen)
                p.setBrush(QtGui.QColor(5, 18, 31, 200))
                local = QtCore.QRectF(1, 1, box.width(), box.height())
                p.drawRoundedRect(local, 4, 4)
                p.setPen(QtGui.QColor('#eefaff'))
                p.drawText(local, QtCore.Qt.AlignCenter, text)
            size = image.width()*image.height()*4
            self._label_images[text] = (image, size)
            self._label_bytes += size
            while self._label_bytes > 8*1024*1024:
                self._label_bytes -= self._label_images.popitem(last=False)[1][1]
        else:
            image = cached[0]
            self._label_images.move_to_end(text)
        painter.drawPixmap(QtCore.QPointF(box.x()-1, box.y()-1), image)

    def drawForeground(self, painter, rect):
        super().drawForeground(painter, rect)
        if not getattr(self, 'labels_visible', True) or not getattr(self, 'country_labels', []):
            self.visible_country_labels = []
            self._layout_key = None
            return
        painter.save()
        painter.resetTransform()
        font = QtGui.QFont('Segoe UI', 9)
        font.setWeight(QtGui.QFont.DemiBold)
        painter.setFont(font)
        metrics = QtGui.QFontMetricsF(font, painter.device())
        dpr = painter.device().devicePixelRatioF()
        key = (font.key(), painter.device().logicalDpiX(), painter.device().logicalDpiY(), dpr)
        if key != self._metric_key:
            self._label_metrics.clear()
            self._label_images.clear()
            self._label_bytes = 0
            self._metric_key = key
        viewport = self.viewport().rect().adjusted(3, 3, -3, -3)
        fast = self.moving() or self._label_idle.isActive()
        layout = (key, self.viewportTransform(), viewport, fast, tuple(item.pos() for item in self.point_items))
        if self._layout_key == layout:
            for name, box in self.visible_country_labels:
                self._draw_label(painter, box, self._label_metrics[name][0], font, dpr)
            painter.restore()
            return
        self._layout_key = layout
        self.visible_country_labels = []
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
        import numpy as np
        area = self.mapToScene(viewport).boundingRect()
        xs, ys = self._label_positions
        indices = np.flatnonzero((xs >= area.left()) & (xs <= area.right()) &
                                 (ys >= area.top()) & (ys <= area.bottom()))
        for i in (indices[:104] if fast else indices):
            candidate = self.country_labels[i]
            point = self.mapFromScene(QtCore.QPointF(*candidate['position']))
            name = candidate['text']
            if name not in self._label_metrics:
                text = metrics.elidedText(name, QtCore.Qt.ElideRight, 170)
                self._label_metrics[name] = (text, metrics.horizontalAdvance(text)+10, metrics.height()+6)
            text, width, height = self._label_metrics[name]
            box = QtCore.QRectF(point.x()-width/2, point.y()-height/2, width, height)
            cells = cells_for(box)
            if not QtCore.QRectF(viewport).contains(box):
                continue
            if any(box.intersects(r) for cell in cells for r in buckets.get(cell, [])):
                continue
            for cell in cells:
                buckets.setdefault(cell, []).append(box.adjusted(-2, -2, 2, 2))
            self._draw_label(painter, box, text, font, dpr)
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
    if not color.isValid() or color.name() == '#20b8d6':
        color = QtGui.QColor('#c1dfd9')
    rgb = [color.redF(), color.greenF(), color.blueF()]
    linear = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in rgb]
    luminance = sum(v*w for v,w in zip(linear,(.2126,.7152,.0722)))
    ink = '#111c21' if luminance >= .2 else '#ffffff'
    return (
        'QPushButton#run {min-height:32px;border-radius:5px;font-size:15px;font-weight:800;'
        f'color:{ink};background:{color.name()};border:1px solid {color.name()};'
        '} QPushButton#run:hover {border:2px solid #ecf8ff;}'
        'QPushButton#run:disabled {background:#334144;color:#b1c2c2;border:1px solid #515e61;}'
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


# BEGIN ELEVATION DISPLAY (standalone Qt + NumPy, no GIS imports)
# Continuous blue–teal–gold scale, with ordered lightness. The map and key
# always use the same swatches. For small discrete keys the hue progresses
# from cool to warm with alternating lightness for neighbouring steps.
ELEVATION_COLORS = tuple(tuple(bytes.fromhex(s)) for s in
    '191338 252864 244882 075f92 007b8a 279579 75a952 b6b746 edbd59 ffd590 fff8dc'.split())
_BAND_SWATCHES = tuple(tuple(bytes.fromhex(s)) for s in
    '251358 467ff2 033f84 47d5f5 00594f 8adf79 68620c ffea50 ad4005 ffa579 931443 ffc8ec'.split())
_BAND_LAYOUTS = {
    2: (0, 7),
    3: (0, 3, 8),
    4: (0, 3, 4, 7),
    5: (0, 3, 4, 7, 10),
    6: (0, 3, 4, 7, 10, 11),
    7: (0, 3, 4, 5, 6, 7, 10),
    8: (0, 3, 4, 5, 6, 7, 10, 11),
    9: (0, 1, 2, 3, 4, 5, 6, 7, 10),
    10: (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    11: tuple(range(11)),
    12: tuple(range(12)),
}
BELOW_COLOR = (72, 79, 91)
ABOVE_COLOR = (205, 209, 215)
MAX_ELEVATION_BANDS = 401  # 400 full steps plus an inclusive upper endpoint


def elevation_band_count(limits, step):
    if not step:
        return 1
    ratio = (limits[1] - limits[0]) / step
    return max(1, math.floor(ratio + 1e-10) + 1)


def elevation_band_step(limits, requested=None):
    low, high = limits
    if not (math.isfinite(low) and math.isfinite(high)) or high < low:
        raise ValueError('بازهٔ ارتفاع معتبر نیست.')
    if high == low:
        return None
    if requested is None:
        # An overview should remain legible even for a continental elevation range.
        target = (high-low)/10
        power = 10.0 ** math.floor(math.log10(target))
        requested = min((power,2*power,5*power,10*power), key=lambda x: abs(x-target))
    step = float(requested)
    if not math.isfinite(step) or step <= 0 or (high-low)/step > 400.0000000001:
        raise ValueError('برای این گام، بازه را کوچک‌تر کنید یا نمای کلی را بزنید. حداکثر ۴۰۰ گام مجاز است.')
    return step


def _elevation_table(limits, mode, step, contrast):
    import numpy as np
    if mode not in ('smooth', 'bands'):
        raise ValueError('حالت رنگ ارتفاع نامعتبر است.')
    if not 0 <= contrast <= 100:
        raise ValueError('کنتراست باید بین صفر و صد باشد.')
    constant = limits[0] == limits[1]
    if mode == 'bands':
        step = elevation_band_step(limits,step)
    count = 1 if constant else elevation_band_count(limits,step) if mode == 'bands' else 4096
    layout = _BAND_LAYOUTS.get(count) if mode == 'bands' else None
    colors = tuple(_BAND_SWATCHES[k] for k in layout) if layout else ELEVATION_COLORS
    ramp = np.asarray(colors, dtype=np.float32)
    indexes = np.linspace(0,1,len(ramp))
    u = np.linspace(0,1,count) if count>1 else np.array([.30])
    table = np.stack([np.interp(u, indexes, channel) for channel in ramp.T],axis=1)
    # Lower the chroma and light/dark range together at low contrast.
    amount = contrast/100
    table = 128 + (table-128)*(.55+.45*amount)
    if mode=='bands' and count>12:
        # Additional brightness separation for closely spaced consecutive bins.
        odd = np.arange(count)%2 == 1
        table[odd] += (255-table[odd])*(.07 + .14*amount)
        table[~odd] *= 1-(.09 + .17*amount)
    return np.clip(np.rint(table),0,255).astype(np.uint8)


def elevation_rgb(heights, limits, *, color_mode='smooth', band_step=None, contrast=100):
    """Lower-inclusive bins anchored to the chosen minimum. Never modify input samples."""
    import numpy as np
    a=np.asarray(heights)
    lo, hi=limits
    table=_elevation_table(limits,color_mode,band_step,contrast)
    if hi==lo:
        return np.broadcast_to(table[0],(*a.shape,3)).copy()
    values=np.array(a,dtype=np.float64,copy=True)
    np.nan_to_num(values,copy=False,nan=lo,posinf=hi,neginf=lo)
    np.clip(values,lo,hi,out=values)
    values -= lo
    if color_mode=='bands':
        values /= elevation_band_step(limits,band_step)
        values += 1e-10
        np.floor(values,out=values)
    else:
        values *= (len(table)-1)/(hi-lo)
        np.rint(values,out=values)
    indices=np.clip(values,0,len(table)-1,out=values).astype(np.uint16)
    return table[indices]


def height_rgba(z, valid, limits, mode, step, contrast, lightness=None, difference=None, focused=False):
    """Display only. Clipping greys are invariant to hillshade. Voids are transparent."""
    import numpy as np
    shape=z.shape
    rgba=np.empty((*shape,4),dtype=np.uint8)
    for first in range(0,shape[0],128):
        rows=slice(first,first+128)
        block=z[rows]
        out=rgba[rows]
        rgb=elevation_rgb(block,limits,color_mode=mode,band_step=step,contrast=contrast)
        if lightness is None:
            out[...,:3]=rgb
        else:
            # Restrict shading in the local key, so hues remain recognisable.
            gain=lightness[rows]
            if focused:
                gain=np.clip(1+.28*(gain-1),.86,1.12)
            for channel,tint in enumerate((9,3,-7)):
                v=rgb[...,channel]*gain
                if not focused:
                    v+=tint*difference[rows]
                out[...,channel]=np.clip(v,0,255)
        if focused:
            out[block<limits[0],:3]=BELOW_COLOR
            out[block>limits[1],:3]=ABOVE_COLOR
        out[...,3]=np.where(valid[rows]&np.isfinite(block),255,0)
    return rgba


def _metres(value):
    return f'{value:,.3f}'.rstrip('0').rstrip('.')


class ElevationLegend(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(354,110)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self._limits=None
        self._reading=None
        self._cache=None
        self.setAccessibleName('راهنمای ارتفاع بر حسب متر')

    def set_limits(self, limits, color_mode='smooth', band_step=None, focus_range=False,
                   contrast=100, hillshade=False):
        self._limits=limits
        self._reading=None
        self._focus_range=focus_range
        self._mode=color_mode
        self._shade=hillshade
        self._cache=None
        if limits is not None:
            self._step=elevation_band_step(limits,band_step) if color_mode=='bands' else None
            self._table=_elevation_table(limits,color_mode,self._step,contrast)
            self.setAccessibleDescription(
                f'از {_metres(limits[0])} تا {_metres(limits[1])} متر' +
                (f'، گام {_metres(self._step)} متر' if self._step else ''))
        self.setVisible(limits is not None)
        self.update()

    def set_reading(self,value):
        value=float(value) if value is not None and math.isfinite(value) else None
        if value!=self._reading:
            self._reading=value
            self.update()

    def _draw_key(self,p):
        C=QtCore
        Q=QtGui.QColor
        p.setLayoutDirection(C.Qt.LeftToRight)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setPen(Q('#415661'))
        p.setBrush(Q('#12222c'))
        p.drawRoundedRect(self.rect().adjusted(0,0,-1,-1),10,10)
        lo,hi=self._limits
        span=hi-lo
        count=len(self._table)
        f=p.font()
        f.setPixelSize(12)
        f.setBold(True)
        p.setFont(f)
        p.setPen(Q('#f2f8fc'))
        title='جزئیات محلی' if self._focus_range else 'نمای کلی'
        detail=f'گام {_metres(self._step)} متر' if self._step else ('ثابت' if not span else 'پیوسته')
        caption=title+'  ·  '+detail
        p.drawText(C.QRect(145,3,self.width()-157,22),C.Qt.AlignRight|C.Qt.AlignVCenter,
                   '\u200f'+p.fontMetrics().elidedText(caption,C.Qt.ElideRight,self.width()-157))
        f.setPixelSize(11)
        f.setBold(False)
        p.setFont(f)
        x,y,width=13,31,self.width()-26
        p.setRenderHint(QtGui.QPainter.Antialiasing,False)
        n=min(width,count)
        for k in range(n):
            # Never draw thousands of subpixel rectangles for the continuous key.
            left=round(k*width/n)
            right=round((k+1)*width/n)
            idx=min(count-1, int((k+.5)*count/n))
            rgb=self._table[idx]
            p.fillRect(C.QRect(x+left,y,right-left,17),Q(*map(int,rgb)))
        if self._step and 1 < count <= width//6:
            # A fine boundary reinforces differences without changing map data.
            for k in range(1,count):
                p.fillRect(x+round(k*width/count),y,1,17,Q(15,23,34,210))
        p.setPen(Q('#deebf2'))
        if count==1:
            ticks=[(0.5,lo)]
        elif self._step:
            ticks=[((k+.5)/count, min(hi,lo+k*self._step)) for k in range(count)]
        else:
            ticks=[(i/4,lo+span*i/4) for i in range(5)]
        taken=[]
        for j in [0]+([len(ticks)-1] if len(ticks)>1 else [])+list(range(1,len(ticks)-1)):
            frac,level=ticks[j]
            label=_metres(level)
            w=p.fontMetrics().horizontalAdvance(label)+3
            pos=round(x+frac*width)
            left=max(5,min(self.width()-w-5,pos-w//2))
            if any(left+w+2>l and left<r+2 for l,r in taken):
                continue
            p.drawLine(pos,49,pos,52)
            p.drawText(C.QRect(left,53,w,16),C.Qt.AlignCenter,label)
            taken.append((left,left+w))
        p.setPen(Q('#bcdae7'))
        align=C.Qt.AlignVCenter|C.Qt.AlignRight
        bounds='\u200e'+_metres(lo)+'  –  '+_metres(hi)+' m'
        p.drawText(C.QRect(12,69,190,18),C.Qt.AlignLeft|C.Qt.AlignVCenter,bounds)
        p.drawText(C.QRect(188,69,self.width()-201,18),align,'با سایه‌روشن' if self._shade else 'رنگ خالص')
        if self._focus_range:
            for xx,col,text in [(13,BELOW_COLOR,'پایین‌تر'),(82,ABOVE_COLOR,'بالاتر')]:
                p.fillRect(C.QRect(xx,92,13,10),Q(*col))
                p.drawText(C.QRect(xx+17,88,51,18),C.Qt.AlignLeft|C.Qt.AlignVCenter,text)
        p.drawText(C.QRect(140,88,self.width()-152,18),align,
                   'رنگ نسبی • بدون داده شفاف' if self._focus_range else 'ارتفاع به متر • بدون داده شفاف')

    def paintEvent(self,event):
        if self._limits is None:
            return
        dpr=self.devicePixelRatioF()
        if self._cache is None or self._cache.devicePixelRatio()!=dpr:
            self._cache=QtGui.QPixmap(round(self.width()*dpr),round(self.height()*dpr))
            self._cache.setDevicePixelRatio(dpr)
            self._cache.fill(QtCore.Qt.transparent)
            q=QtGui.QPainter(self._cache)
            try:
                self._draw_key(q)
            finally:
                q.end()
        p=QtGui.QPainter(self)
        try:
            p.setLayoutDirection(QtCore.Qt.LeftToRight)
            p.drawPixmap(0,0,self._cache)
            f=p.font()
            f.setPixelSize(12)
            f.setBold(True)
            p.setFont(f)
            lo,hi=self._limits
            reading=self._reading
            p.setPen(QtGui.QColor('#a1f9e7'))
            value='—' if reading is None else _metres(reading)+' m'
            if reading is not None and not lo<=reading<=hi:
                value+='  ·  خارج'
            p.drawText(QtCore.QRect(12,3,132,22),QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter,'\u200e'+value)
            if reading is None or not lo<=reading<=hi or lo==hi:
                return
            if self._step:
                index=min(len(self._table)-1,math.floor((reading-lo)/self._step+1e-10))
                ratio=(index+.5)/len(self._table)
            else:
                ratio=(reading-lo)/(hi-lo)
            x=round(13+ratio*(self.width()-26))
            if self._step and len(self._table) <= (self.width()-26)//6:
                left=13+round(index*(self.width()-26)/len(self._table))
                right=13+round((index+1)*(self.width()-26)/len(self._table))
                p.setBrush(QtCore.Qt.NoBrush)
                p.setPen(QtGui.QPen(QtGui.QColor('#0b121c'),3))
                p.drawRect(left,31,right-left-1,16)
                p.setPen(QtGui.QPen(QtGui.QColor('#ffffff'),1))
                p.drawRect(left,31,right-left-1,16)
            p.setPen(QtCore.Qt.NoPen)
            p.setBrush(QtGui.QColor('#ffffff'))
            p.drawPolygon(QtGui.QPolygon([QtCore.QPoint(x-4,24),QtCore.QPoint(x+4,24),QtCore.QPoint(x,30)]))
        finally:
            p.end()


class HeightDisplayDialog(QtWidgets.QDialog):
    """Preview only the small color table until the user explicitly applies it."""
    def __init__(self,parent,actual,mode,options):
        super().__init__(parent)
        self.setWindowTitle('رنگ‌بندی ارتفاع')
        self.setLayoutDirection(QtCore.Qt.RightToLeft)
        self.setMinimumWidth(432)
        self.setStyleSheet("""
            QDialog{background:#12202b;color:#e8f6fb}
            QLabel,QCheckBox{color:#deeff5;font-size:13px}
            QComboBox,QDoubleSpinBox{background:#233845;color:#fff;border:1px solid #476477;border-radius:5px;padding:5px}
            QPushButton{color:#e8f6fb;background:#2b4554;padding:6px 11px;border-radius:6px}
            QPushButton:hover,QPushButton:focus{background:#396277}
            QPushButton#applyHeight{color:#112f32;background:#79e3ce;font-weight:700}
            QPushButton:disabled{color:#89969a;background:#3b4e55}
            QLabel#heightNote{font-size:12px;color:#b8d0d9}
        """)
        self.actual=tuple(map(float,actual))
        step,focus,contrast,shade=options
        page=QtWidgets.QVBoxLayout(self)
        page.setContentsMargins(18,16,18,14)
        page.setSpacing(9)
        form=QtWidgets.QFormLayout()
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        page.addLayout(form)
        self.mode=QtWidgets.QComboBox()
        self.mode.setObjectName('heightMode')
        self.mode.addItem('نمای کلی • دامنهٔ پیش‌نمایش','overview')
        self.mode.addItem('جزئیات محلی • پله‌های متری','local')
        self.mode.setCurrentIndex(int(focus is not None))
        form.addRow('شیوهٔ نمایش',self.mode)
        lo,hi=self.actual
        bottom,top=focus if focus is not None else (math.floor(lo), math.floor(lo)+10)
        def metres(name,value,minimum=-1e8):
            spin=QtWidgets.QDoubleSpinBox()
            spin.setObjectName(name)
            spin.setLayoutDirection(QtCore.Qt.LeftToRight)
            spin.setDecimals(2)
            spin.setRange(minimum,1e8)
            spin.setSingleStep(1)
            spin.setValue(value)
            spin.setSuffix(' m')
            spin.setKeyboardTracking(False)
            return spin
        self.lower=metres('elevationLower',bottom)
        self.upper=metres('elevationUpper',top)
        self.step=metres('elevationStep',step if focus and step else 1,.01)
        self.step.setAccessibleName('گام ارتفاع به متر')
        self.settings=QtWidgets.QWidget()
        local=QtWidgets.QFormLayout(self.settings)
        local.setContentsMargins(0,0,0,0)
        pair=QtWidgets.QHBoxLayout()
        pair.addWidget(self.lower)
        pair.addWidget(QtWidgets.QLabel('تا'))
        pair.addWidget(self.upper)
        local.addRow('بازهٔ رنگ (متر)',pair)
        self.lower.setAccessibleName('حد پایین')
        self.upper.setAccessibleName('حد بالا')
        presets=QtWidgets.QHBoxLayout()
        presets.addWidget(self.step)
        for n,label in zip((1,2,5,10),('۱','۲','۵','۱۰')):
            b=QtWidgets.QPushButton(label)
            b.setAutoDefault(False)
            b.setObjectName('step'+str(n))
            b.setAccessibleName('گام '+label+' متر')
            b.clicked.connect(lambda checked=False,n=n:self.step.setValue(n))
            presets.addWidget(b)
        local.addRow('گام (متر)',presets)
        page.addWidget(self.settings)
        self.overview=QtWidgets.QCheckBox('پله‌های خودکار برای نمای کلی')
        self.overview.setChecked(mode=='bands')
        page.addWidget(self.overview)
        line=QtWidgets.QHBoxLayout()
        self.contrast=QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.contrast.setAccessibleName('کنتراست رنگ')
        self.contrast.setLayoutDirection(QtCore.Qt.LeftToRight)
        self.contrast.setRange(0,100)
        self.contrast.setValue(contrast)
        self.amount=QtWidgets.QLabel()
        self.amount.setMinimumWidth(42)
        line.addWidget(QtWidgets.QLabel('کنتراست'))
        line.addWidget(self.contrast)
        line.addWidget(self.amount)
        page.addLayout(line)
        self.shade=QtWidgets.QCheckBox('نمایش سایه‌روشن زمین')
        self.shade.setChecked(shade)
        page.addWidget(self.shade)
        self.preview=ElevationLegend(self)
        page.addWidget(self.preview,0,QtCore.Qt.AlignHCenter)
        self.note=QtWidgets.QLabel()
        self.note.setObjectName('heightNote')
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(53)
        page.addWidget(self.note)
        buttons=QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok|QtWidgets.QDialogButtonBox.Cancel)
        self.apply=buttons.button(QtWidgets.QDialogButtonBox.Ok)
        self.apply.setObjectName('applyHeight')
        self.apply.setText('اعمال رنگ')
        buttons.button(QtWidgets.QDialogButtonBox.Cancel).setText('انصراف')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        page.addWidget(buttons)
        self.mode.currentIndexChanged.connect(self.change_mode)
        for field in (self.lower,self.upper,self.step,self.contrast):
            field.valueChanged.connect(self.refresh)
        for box in (self.shade,self.overview):
            box.toggled.connect(self.refresh)
        self.refresh()

    def change_mode(self):
        self.shade.setChecked(self.mode.currentData()!='local')
        self.refresh()
        QtCore.QTimer.singleShot(0,self.adjustSize)

    def selection(self):
        local=self.mode.currentData()=='local'
        mode='bands' if local or self.overview.isChecked() else 'smooth'
        limits=(self.lower.value(),self.upper.value()) if local else None
        return mode,(self.step.value() if local else None, limits,self.contrast.value(),self.shade.isChecked())

    def refresh(self):
        mode,(step,limits,contrast,shade)=self.selection()
        self.amount.setText(f'{contrast}%')
        self.settings.setVisible(limits is not None)
        self.overview.setVisible(limits is None)
        warning=''
        try:
            if limits and limits[0]>=limits[1]:
                raise ValueError('حد پایین باید کمتر از حد بالا باشد.')
            self.preview.set_limits(limits or self.actual,mode,step,limits is not None,contrast,shade)
            if limits and elevation_band_count(limits,step)>16:
                warning='برای تشخیص بهتر، بازه را به حدود ۱۰ گام محدود کنید. '
            if limits and (limits[0]>self.actual[1] or limits[1]<self.actual[0]):
                warning='این بازه بیرون دامنهٔ نمونه‌های نمای کلی است. '
        except ValueError as exc:
            self.preview.hide()
            self.note.setText(str(exc))
            self.apply.setEnabled(False)
            return
        self.apply.setEnabled(True)
        lo,hi=self.actual
        caption=f'دامنهٔ پیش‌نمایش از {_metres(lo)} تا {_metres(hi)} متر است. '
        caption+=('هر برچسب، ابتدای یک پله است. رنگ‌های محلی بین بازه‌های متفاوت قابل مقایسه نیستند. ' if limits else
                  'برای دیدن اختلاف یک‌متری، جزئیات محلی را انتخاب کنید. ')
        self.note.setText(warning+caption+'رنگ‌بندی دقت ارتفاع را افزایش نمی‌دهد.')

# END ELEVATION DISPLAY


def paint_elevation_contours(image, heights, valid, gt, height_range):
    """Trace real elevation isolines then draw continuous antialiased curves."""
    import numpy as np
    from osgeo import gdal, ogr
    if height_range < 2.0:
        return 0
    ideal = height_range / 32
    power = 10 ** math.floor(math.log10(ideal))
    interval = min((power, 2*power, 2.5*power, 5*power, 10*power),
                   key=lambda step: abs(step - ideal))
    # Bound contour count even if the source has extreme outliers.
    low, high = np.percentile(heights[valid], [.2, 99.8])
    first, last = math.ceil(low/interval), math.floor(high/interval)
    if first > last or last-first >= 160:
        return 0
    limits = list(np.arange(first, last+1)*interval)
    nodata = -1.e20
    h, w = heights.shape
    dem = gdal.GetDriverByName('MEM').Create('', w, h, 1, gdal.GDT_Float64)
    dem.SetGeoTransform(gt)
    band = dem.GetRasterBand(1)
    band.SetNoDataValue(nodata)
    band.WriteArray(np.where(valid, heights, nodata).astype(np.float64))
    vectors = ogr.GetDriverByName('Memory').CreateDataSource('')
    layer = vectors.CreateLayer('elevation', geom_type=ogr.wkbLineString)
    layer.CreateField(ogr.FieldDefn('height', ogr.OFTReal))
    if gdal.ContourGenerate(band, 0.0, 0.0, limits, 1, nodata, layer, -1, 0) != 0:
        raise ValueError('ترسیم خطوط تراز از این فایل ارتفاعی ممکن نشد.')
    # Draw each polyline independently rather than passing all levels in two giant paths.
    count = 0
    painter = QtGui.QPainter(image)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        factor = max(1.0, max(w,h)/1460)
        pens = []
        for hue, weight in [(QtGui.QColor(19,31,34,32),.75),(QtGui.QColor(246,230,192,82),1.0)]:
            pen = QtGui.QPen(hue,weight*factor)
            pen.setJoinStyle(QtCore.Qt.RoundJoin)
            pen.setCapStyle(QtCore.Qt.RoundCap)
            pens.append(pen)
        for feature in layer:
            geometry = feature.GetGeometryRef()
            if geometry is None or geometry.GetPointCount() < 3 or geometry.Length() < 4*abs(gt[1]):
                continue
            path = QtGui.QPolygonF([QtCore.QPointF((x-gt[0])/gt[1],(y-gt[3])/gt[5])
                                    for x,y,*_ in geometry.GetPoints()])
            painter.setPen(pens[1 if round(feature.GetFieldAsDouble(0)/interval) % 5 == 0 else 0])
            painter.drawPolyline(path)
            count += 1
    finally:
        painter.end()
    # Mask any subpixel stroke that crosses a NoData boundary.
    pixels = np.frombuffer(image.bits(),dtype=np.uint8).reshape((h,w,4))
    pixels[~valid,3] = 0
    return count


def load_local_relief(filename, source_epsg=None, *, region=None, target=1800, tonal_range=None, color_mode='smooth',
                      band_step=None, display_range=None, contrast=100, hillshade=True):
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
    source_crs = source.GetProjection()
    if source_epsg:
        override = osr.SpatialReference()
        if override.ImportFromEPSG(int(source_epsg)) != 0:
            raise ValueError('کد EPSG فایل ارتفاعی معتبر نیست.')
        source_crs = override.ExportToWkt()
    dest = osr.SpatialReference()
    dest.ImportFromEPSG(3857)
    suggested = gdal.AutoCreateWarpedVRT(source, source_crs, dest.ExportToWkt(), gdal.GRA_Bilinear)
    if suggested is None:
        raise ValueError('ابعاد قابل‌نمایش فایل ارتفاعی مشخص نشد.')
    native = abs(suggested.GetGeoTransform()[1])
    options = dict(format='MEM', dstSRS='EPSG:3857', srcSRS=source_crs, resampleAlg='bilinear', dstAlpha=True,
                   outputType=gdal.GDT_Float32, dstNodata=float('nan'), errorThreshold=0)
    if region is not None:
        west, south, east, north = region
        extent = max(east-west, north-south)
        spacing = max(native*.85, extent/max(640,min(2200,int(target))))
        options.update(outputBounds=region, xRes=spacing, yRes=spacing)
    else:
        # Small and medium datasets can be shown at their native scale. For a
        # large source, reserve finer sampling for the asynchronous zoom tile.
        sx, sy = suggested.RasterXSize, suggested.RasterYSize
        longest = max(sx, sy)
        cap = longest if longest <= 2304 and sx*sy <= 3_100_000 else min(longest, 1600)
        # Preserve the input dimension on small, unrotated rasters (e.g. UTM).
        if max(source.RasterXSize, source.RasterYSize) <= 1600 and not any(source.GetGeoTransform()[i] for i in (2, 4)):
            cap = max(source.RasterXSize, source.RasterYSize)
        options.update(width=cap if sx >= sy else 0,
                       height=cap if sx < sy else 0)
    suggested = None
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

    del raw, alpha, warped, band, source
    valid &= np.isfinite(z)
    if not valid.any():
        raise ValueError('فایل در محدودهٔ نمایش هیچ مقدار ارتفاع معتبری ندارد.')
    z[~valid] = 0
    if tonal_range is None:
        z_valid = z[valid]
        tonal_range = (float(z_valid.min()), float(z_valid.max()))
        del z_valid
    low, high = tonal_range
    if display_range is not None:
        display_range = tuple(float(v) for v in display_range)
        if len(display_range) != 2 or not all(math.isfinite(v) for v in display_range) or display_range[0] >= display_range[1]:
            raise ValueError('حد پایین بازهٔ رنگ باید کمتر از حد بالای آن باشد.')
    color_limits = display_range if display_range is not None else tonal_range
    actual_step = elevation_band_step(color_limits, band_step) if color_mode == 'bands' else None


    # Two light scales model fine gullies and broad slopes independently. The
    # separable kernels are NumPy-only so offline installations need no SciPy.
    has_voids = not valid.all()
    def convolve(values, broad):
        if broad:
            # Three dilated binomial passes approximate sigma 3.8 (sqrt(14)).
            strides, weights = (1, 2, 3), (.375, .25, .0625)
        else:
            strides = (1,)
            weights = np.exp(-.5 * (np.arange(3) / .55)**2)
            weights = (weights/(2*weights.sum()-1)).astype(np.float32)
        for stride in strides:
            for axis in (0, 1):
                pads = [(0, 0), (0, 0)]
                pads[axis] = (2*stride, 2*stride)
                t = np.moveaxis(np.pad(values, pads, mode='symmetric'), axis, 0)
                c = t[2*stride:-2*stride]*weights[0]
                c += (t[stride:-3*stride]+t[3*stride:-stride])*weights[1]
                c += (t[:-4*stride]+t[4*stride:])*weights[2]
                values = np.moveaxis(c, 0, axis)
        return values

    def shade(broad):
        surface = convolve(z, broad)
        if has_voids:
            density = convolve(valid.astype(np.float32), broad)
            np.divide(surface, density, out=surface, where=density > 1e-6)
            del density

        def derivative(axis):
            a = np.roll(surface, 1, axis=axis)
            b = np.roll(surface, -1, axis=axis)
            a_valid = np.roll(valid, 1, axis=axis)
            b_valid = np.roll(valid, -1, axis=axis)
            if axis == 1:
                a_valid[:, 0] = False
                b_valid[:, -1] = False
            else:
                a_valid[0, :] = False
                b_valid[-1, :] = False
            # Never light a NoData edge as though it were a cliff.
            diff = np.where(a_valid & b_valid, (b-a)*.5,
                            np.where(b_valid, b-surface, np.where(a_valid, surface-a, 0)))
            return diff / (dx if axis == 1 else dy)

        north, east = -derivative(0)*1.32, derivative(1)*1.32
        normal = np.sqrt(1 + east*east + north*north)
        def light(azimuth, elevation):
            az, el = math.radians(azimuth), math.radians(elevation)
            return np.maximum(0, (math.sin(el) - math.cos(el)*(math.sin(az)*east + math.cos(az)*north))/normal)
        return .74*light(315, 32) + .18*light(35, 48) + .08*light(255, 43)

    lightness = difference = None
    if hillshade:
        fine, broad = shade(False), shade(True)
        difference = fine-broad
        lightness = .49 + .69*(fine*.65+broad*.35) + .16*difference
        del fine, broad
        if color_mode == 'bands':
            lightness = .68*lightness + .30
            difference *= .75
    height_range = float(high-low)
    rgba = height_rgba(z, valid, color_limits, color_mode, actual_step, contrast,
                       lightness, difference, focused=display_range is not None)
    del lightness, difference
    image = QtGui.QImage(rgba.data, w, h, w*4, QtGui.QImage.Format_RGBA8888).copy()
    del rgba
    contour_count = paint_elevation_contours(image, z, valid, gt, height_range) if hillshade else 0
    # Expose only the unsmoothed display samples, never lighting/contour values.
    z[~valid] = np.nan
    if region is not None:
        # Softly transition between native-detail and overview at the overscan edge.
        y = np.minimum(np.arange(h), np.arange(h-1,-1,-1))[:,None]
        x = np.minimum(np.arange(w), np.arange(w-1,-1,-1))[None,:]
        overlay = np.frombuffer(image.bits(),dtype=np.uint8).reshape((h,w,4))
        overlay[:,:,3] = np.where(valid, np.clip(np.minimum(x,y)/18,0,1)*255, 0)
    bounds = QtCore.QRectF(gt[0], -gt[3], w*gt[1], -h*gt[5])
    return dict(kind='raster', image=image, transform=gt, bounds=bounds, count=1,
                filename=str(path), layer=None, source_epsg=source_epsg, relief=True,
                contour_count=contour_count, native_spacing=native, elevation_m=z,
                base_spacing=abs(gt[1]), tonal_range=(float(low),float(high)), color_mode=color_mode,
                color_limits=tuple(map(float,color_limits)), band_step=actual_step)

# Quiet desktop-workspace palette: visible hierarchy, no decorative glow.
STYLE += '''
QWidget#studioRoot {background:#151a20;}
QFrame#workspaceHeader {background:#1d252c;border:0;border-bottom:1px solid #35404a;}
QLabel#workspaceMonogram {border-radius:8px;background:#a5dbd2;color:#132723;font-size:13px;font-weight:800;}
QLabel#title {font-size:16px;font-weight:700;color:#eaf1f2;padding:0 3px;}
QLabel#workspaceKicker {font-size:11px;color:#8ca5ac;padding:8px 3px 1px;}
QLabel#studioSectionTitle {font-size:22px;font-weight:700;padding:1px 3px 5px;}
QPushButton#workspaceNav,QPushButton#quietButton {background:transparent;border:1px solid transparent;padding:8px 10px;color:#b9c9cc;}
QPushButton#workspaceNav:checked,QPushButton#quietButton:checked {background:#2b3d42;color:#d7f0eb;border-color:#516b6d;}
QWidget#formPanel {border:0;border-left:1px solid #35404a;background:#20282e;border-radius:0;}
QScrollArea,QScrollArea>QWidget>QWidget {background:#20282e;}
QPushButton#sectionPill {background:#282f35;border:1px solid #3c4850;border-radius:5px;padding:7px 4px;min-width:0;}
QPushButton#sectionPill:checked {background:#c1dfd9;color:#152924;border-color:#c1dfd9;}
QGroupBox[priority="true"],QGroupBox#inputSection,QGroupBox#dimensionSection,QGroupBox#outputSection {background:#242d34;border:1px solid #48555c;border-radius:5px;}
QGroupBox#inputSection::title,QGroupBox#dimensionSection::title,QGroupBox#outputSection::title {background:#20282e;color:#b7d5d3;}
QPushButton,QToolButton {background:#2a353d;color:#e6edef;border:1px solid #43505a;border-radius:5px;padding:7px 9px;}
QPushButton:hover,QToolButton:hover {background:#354a50;border-color:#78a29f;}
QToolButton:checked {background:#364d4d;}
QMenu {background:#232d34;color:#e4eded;border:1px solid #465761;}
QMenu::item {padding:8px 15px;}
QMenu::item:selected {background:#35584f;}
QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox {background:#182126;border-color:#4a5862;border-radius:5px;}
QFrame#workspaceMapBar,QFrame#workspaceOptions {background:#242d34;border-bottom:1px solid #3e4a53;}
QLabel#workspaceMapTitle {font-size:15px;font-weight:700;color:#eaf3f3;}
QFrame#workspaceMapTools {background:#202a33;border:1px solid #566772;border-radius:7px;}
QGraphicsView#workspaceCanvas {border:0;border-radius:0;}
QTabWidget#studioTabs::pane {border:0;border-radius:0;background:#1a2228;}
QLabel#mapAttribution {background:#1d252c;color:#a8bfc3;padding:4px 10px;}
QLabel#workspaceStatus {background:#1d252c;border-top:1px solid #3b4952;padding:5px 12px;color:#b5cbc9;}
QLabel#workspacePreviewNote {background:#1d252c;padding:5px 10px;color:#b5cbc9;}
QWidget#studioSummary,QWidget#studioQueue {background:#20282e;border-color:#3a4950;border-radius:5px;}
'''
QWORKSPACE_TERRAIN_STYLE = '''
QLabel#workspaceTerrainQuality {border:1px solid #536b68;border-radius:4px;padding:3px 6px;color:#c5e1d8;font-size:11px;}
'''
STYLE += QWORKSPACE_TERRAIN_STYLE

# BEGIN ULTRA TERRAIN DISPLAY. This module uses independent, read-only display
# arrays only. All painting is on owned QImages, safe on a render worker.
import math as _ultra_math
from threading import Lock as _UltraLock
from weakref import ref as _ultra_ref
import numpy as _ultra_np
from PySide6 import QtCore as _UltraCore, QtGui as _UltraGui

_ultra_light_cache = []
_ultra_light_lock = _UltraLock()
_ultra_paint_lock = _UltraLock()


def _ultra_shadow(z, spacing, sun, exaggeration):
    """Soft contact shadows in texture space, independent of the camera."""
    np = _ultra_np
    rows, cols = z.shape
    dx, dy = spacing
    um, vm = sun[0]/dx, sun[1]/dy
    unit = max(abs(um), abs(vm))
    shade = np.zeros_like(z, dtype=np.float32)
    if unit < 1e-12:
        return shade
    # A fixed number of terrain samples keeps memory/work independent of
    # the shadow length. NoData carries no surface and cannot cast a shadow.
    for offset in (2, 4, 8, 16, 32, 64, 128, 256):
        if offset >= max(rows, cols):
            break
        i, j = round(vm*offset/unit), round(um*offset/unit)
        if abs(i) >= rows or abs(j) >= cols:
            continue
        src = (slice(max(0, i), rows+min(0, i)), slice(max(0, j), cols+min(0, j)))
        dst = (slice(max(0, -i), rows-max(0, i)), slice(max(0, -j), cols-max(0, j)))
        distance = _ultra_math.hypot(i*dy, j*dx)
        slope = z[src] - z[dst]
        slope *= exaggeration/distance
        slope -= sun[2]/_ultra_math.hypot(sun[0], sun[1])
        np.fmax(shade[dst], slope, out=shade[dst])
    return np.minimum(shade*2.7, 1.0)


def _ultra_lighting(z, rgb, spacing, azimuth, strength, exaggeration):
    """Directional light on metric normals, with an immutable packed texture."""
    np = _ultra_np
    key = (spacing, azimuth, strength, exaggeration)
    with _ultra_light_lock:
        for item in _ultra_light_cache:
            if item[0]() is z and item[1]() is rgb and item[2] == key:
                return item[3]
    az = _ultra_math.radians(azimuth)
    altitude = _ultra_math.radians(32)
    c = _ultra_math.cos(altitude)
    sun = (_ultra_math.sin(az)*c, -_ultra_math.cos(az)*c, _ultra_math.sin(altitude))
    dx, dy = spacing
    h, w = z.shape
    texture = np.empty((h,w), np.uint32)
    original_z = z
    valid = np.isfinite(z)
    if not valid.any():
        raise ValueError('دادهٔ ارتفاعی معتبر برای نمایش وجود ندارد.')
    zmin = float(np.min(z, where=valid, initial=np.inf))
    zmax = float(np.max(z, where=valid, initial=-np.inf))
    complete = bool(valid.all())
    if not complete:
        z = np.where(valid, z, np.nan)
    shadow = _ultra_shadow(z, spacing, sun, exaggeration) if strength else None
    # Row strips keep temporary normal and lighting buffers bounded.
    for top in range(0,h,192):
        rows = slice(top,min(top+192,h))
        if strength:
            padded = np.pad(z[max(0,top-1):min(h,rows.stop+1)],
                            ((int(top==0),int(rows.stop==h)),(1,1)),mode='edge')
            middle = z[rows]
            west,east = padded[1:-1,:-2],padded[1:-1,2:]
            north,south = padded[:-2,1:-1],padded[2:,1:-1]
            if not complete:
                west,east,north,south = [np.where(np.isfinite(a), a, middle)
                                          for a in (west,east,north,south)]
            gx = (west-east)*(exaggeration/(2*dx))
            gy = (north-south)*(exaggeration/(2*dy))
            lambert = (gx*sun[0] + gy*sun[1] + sun[2])/np.sqrt(1+gx*gx+gy*gy)
            lit = np.maximum(lambert,0)*(1-shadow[rows]*.74)
            gain = 1 + strength*(1.04*lit - .52)
            warm = (lit-.50)*strength
            if not complete:
                gain[~valid[rows]] = 1
                warm[~valid[rows]] = 0
        tile = texture[rows]
        tile.fill(0xff000000)
        for channel, shift, temperature in ((0,16,18.),(1,8,0.),(2,0,-24.)):
            band = rgb[rows,:,channel]
            if strength:
                band = np.clip(band*gain + warm*temperature,0,255)
            tile |= band.astype(np.uint32) << shift
    texture.setflags(write=False)
    # Bounding cylinders for blocks of the original surface. The projected
    # upper envelope then fits every orbit angle without camera breathing.
    step = max(1,max(h,w)//32)
    r0, c0 = np.arange(0,h,step),np.arange(0,w,step)
    ry = np.maximum(h*.5-r0,np.minimum(h,r0+step)-h*.5)*dy
    rx = np.maximum(w*.5-c0,np.minimum(w,c0+step)-w*.5)*dx
    radius = np.hypot(ry[:,None],rx[None,:])
    peaks = np.fmax.reduceat(np.fmax.reduceat(z,r0,axis=0),c0,axis=1)
    result = (texture.reshape(-1), zmin, zmax, complete, radius, peaks)
    budget = 64*1024*1024
    if texture.nbytes <= budget:
        with _ultra_light_lock:
            _ultra_light_cache.insert(0, (_ultra_ref(original_z), _ultra_ref(rgb), key, result))
            del _ultra_light_cache[2:]
            if sum(e[3][0].nbytes for e in _ultra_light_cache)>budget:
                del _ultra_light_cache[1:]
    return result


def _ultra_background(width, height):
    Q = _UltraGui
    image = Q.QImage(width,height,Q.QImage.Format_RGB32)
    if image.isNull():
        raise MemoryError('حافظه برای ترسیم کافی نیست.')
    with Q.QPainter(image) as painter:
        sky = Q.QLinearGradient(0,0,0,height)
        sky.setColorAt(0, Q.QColor('#091322'))
        sky.setColorAt(.40, Q.QColor('#203448'))
        sky.setColorAt(1, Q.QColor('#080f1b'))
        painter.fillRect(image.rect(),sky)
        glow = Q.QRadialGradient(width*.46,height*.39,width*.68)
        glow.setColorAt(0,Q.QColor(55,118,144,110))
        glow.setColorAt(1,Q.QColor(6,13,26,80))
        painter.fillRect(image.rect(),glow)
    return image


def _ultra_ray_bounds(origin, direction, extent):
    """Clip parallel rays through a centred rectangular sheet."""
    np = _ultra_np
    if abs(direction) < 1e-8:
        return np.where(np.abs(origin) <= extent, np.inf, -np.inf), -np.inf
    a = (-extent-origin)/direction
    b = (extent-origin)/direction
    return np.maximum(a,b), np.minimum(a,b)


def _ultra_intervals(top, bottom):
    """Yield pixel destinations and owners for nonempty half-open spans."""
    np = _ultra_np
    spans = (bottom-top).reshape(-1)
    ids = np.flatnonzero(spans>0)
    if not len(ids):
        return
    lengths = spans[ids]
    # Bound scratch buffers even for highly exaggerated discontinuous data.
    ends = np.cumsum(lengths)
    start = 0
    while start < len(ids):
        offset = 0 if not start else ends[start-1]
        stop = int(np.searchsorted(ends,offset+500000,side='right'))
        repeat = lengths[start:stop]
        owners = np.repeat(ids[start:stop],repeat)
        ys = np.arange(offset,ends[stop-1]) + np.repeat(bottom.reshape(-1)[ids[start:stop]]-ends[start:stop],repeat)
        yield ys, owners
        start = stop


def _ultra_strip(pixels, columns, near, far, q, args):
    """Intersect one screen strip with the rotated heightfield front-to-back."""
    np = _ultra_np
    (z, colors, complete, dx, dy, yaw_c, yaw_s, sin_el, cos_el, scale,
     center_y, z_mid, z_min, vertical, step, motion, photo) = args
    h,w = z.shape
    n = len(columns)
    height = pixels.shape[0]
    # Inverse rotation maps each column to a fixed ray on the source DEM.
    # Include both endpoints so the outline follows the real data boundary.
    depth = max(2,int(_ultra_math.ceil(float((near-far).max())/step))+1)
    t = np.linspace(0,1,depth,dtype=np.float32)[:,None]
    r = near + (far-near)*t
    u = (q*yaw_c + r*yaw_s)/dx + .5*(w-1)
    v = (r*yaw_c - q*yaw_s)/dy + .5*(h-1)
    np.clip(u,0,w-1,out=u)
    np.clip(v,0,h-1,out=v)
    source = (v+.5).astype(np.int32)*w + (u+.5).astype(np.int32)
    z_flat = z.reshape(-1)
    samples = z_flat[source]
    if not motion or max(dx,dy)*scale>1.35:
        # Interpolate geometry, never the elevation-band indices. An invalid
        # corner must not make an invalid centre valid, or bridge a void.
        i,j = u.astype(np.int32),v.astype(np.int32)
        np.minimum(i,w-2,out=i)
        np.minimum(j,h-2,out=j)
        u -= i
        v -= j
        cell = j*w+i
        left = z_flat[cell]
        right = z_flat[cell+w]
        upper = left + (z_flat[cell+1]-left)*u
        lower = right + (z_flat[cell+w+1]-right)*u
        interp = upper+(lower-upper)*v
        samples = interp if complete else np.where(np.isfinite(interp)&np.isfinite(samples),interp,samples)
    valid = None if complete else np.isfinite(samples)
    if valid is not None:
        samples[~valid] = z_mid
    y_float = center_y + scale*(r*sin_el-(samples-z_mid)*vertical*cos_el)
    y = np.clip(np.ceil(y_float),0,height).astype(np.int32)
    # The dark cutaway at the outside edge is a display border, never an
    # elevation sample. A void does not acquire a made-up wall or a cap.
    edge = y[0]
    lip = max(1, int(min(pixels.shape)*.012))
    base = np.clip(np.ceil(center_y+scale*(near*sin_el-(z_min-z_mid)*vertical*cos_el))+lip,0,height).astype(np.int32)
    if not complete:
        base[~valid[0]] = 0
    for ys, ix in _ultra_intervals(edge,base):
        amount = ((base[ix]-ys)*23//np.maximum(1,base[ix]-edge[ix])).astype(np.uint32)
        pixels[ys,columns[ix]] = np.uint32(0xff0c1721) + amount*np.uint32(0x010102)
    if complete:
        # For an opaque sheet only new silhouettes can be visible. Cumulative
        # clipping conserves the closest depth across overlapping ridges.
        envelope = np.minimum.accumulate(y,axis=0)
        top,bottom = envelope[1:], envelope[:-1]
    else:
        # Open holes expose any independently visible surface behind them.
        top,bottom = y[1:],np.where(valid[1:]&valid[:-1],y[:-1],0)
    flat_y = y_float.ravel()
    flat_color = source.ravel()
    if not complete:
        front = np.full(height*n,depth*n,np.int32)
        for ys, owner in _ultra_intervals(top,bottom):
            np.minimum.at(front,ys*n+owner%n,owner)
        seen = np.flatnonzero(front<depth*n)
        runs = [(seen//n,front[seen])]
    else:
        runs = _ultra_intervals(top,bottom)
    for ys, owner in runs:
        col = owner%n
        key = owner + (flat_y[owner]+flat_y[owner+n] > 2*ys)*n
        if not photo or motion:
            # Keep categorical colours discrete, including at band edges.
            pixels[ys,columns[col]] = colors[flat_color[key]]
            continue
        # Recover the exact position of each visible ray hit, then sample
        # photographic imagery bilinearly. Do not blend across missing data.
        f = (flat_y[owner]-ys.astype(np.float32))/(flat_y[owner]-flat_y[owner+n])
        rr = r.reshape(-1)
        rr = rr[owner]*(1-f)+rr[owner+n]*f
        u = np.clip((q[col]*yaw_c+rr*yaw_s)/dx+.5*(w-1),0,w-1)
        v = np.clip((rr*yaw_c-q[col]*yaw_s)/dy+.5*(h-1),0,h-1)
        i,j = np.minimum(u.astype(np.int32),w-2),np.minimum(v.astype(np.int32),h-2)
        u -= i
        v -= j
        idx = j*w+i
        mixed = np.full(len(ys),0xff000000,np.uint32)
        samples = colors[idx],colors[idx+1],colors[idx+w],colors[idx+w+1]
        for shift in (0,8,16):
            a,b,c,d = (((part>>shift)&255).astype(np.float32) for part in samples)
            upper = a+(b-a)*u
            lower = c+(d-c)*u
            mixed |= (upper+(lower-upper)*v+.5).astype(np.uint32)<<shift
        if not complete:
            missing = ~(np.isfinite(z_flat[idx]) & np.isfinite(z_flat[idx+1]) &
                        np.isfinite(z_flat[idx+w]) & np.isfinite(z_flat[idx+w+1]))
            mixed[missing] = colors[flat_color[key[missing]]]
        pixels[ys,columns[col]] = mixed


def ultra_render(scene,width,height,camera,quality):
    """Render an offline orthographic view. Camera angles are in degrees.

    The scene holds immutable display arrays. Replace the arrays to update
    imagery or elevation. No GDAL I/O, QPixmap, widgets or application state.
    """
    np = _ultra_np
    width,height = int(width),int(height)
    if not (1<=width<=8192 and 1<=height<=8192 and width*height<=16777216):
        raise ValueError('اندازهٔ تصویر پشتیبانی نمی‌شود.')
    if quality not in ('motion','still','export'):
        raise ValueError('کیفیت تصویر پشتیبانی نمی‌شود.')
    z = np.asarray(scene['z'],dtype=np.float32,order='C')
    rgb = np.asarray(scene['rgb'])
    if z.ndim!=2 or min(z.shape)<2 or rgb.shape!=(*z.shape,3) or rgb.dtype!=np.uint8:
        raise ValueError('ابعاد رنگ و ارتفاع هم‌خوان نیست.')
    dyx = tuple(map(float,scene['spacing']))
    dx,dy = dyx
    if not all(_ultra_math.isfinite(value) and value>0 for value in dyx):
        raise ValueError('فاصلهٔ سلول‌ها معتبر نیست.')
    def number(k,default):
        value = float(camera.get(k,default))
        if not _ultra_math.isfinite(value):
            raise ValueError('پارامتر دوربین معتبر نیست.')
        return value
    yaw = _ultra_math.radians(number('yaw',0)%360)
    angle = _ultra_math.radians(min(89.9,max(5.,number('pitch',40))))
    tilt,up = _ultra_math.sin(angle),_ultra_math.cos(angle)
    a,b = _ultra_math.cos(yaw),_ultra_math.sin(yaw)
    vertical = min(16.,max(.1,number('exaggeration',1)))
    zoom = min(64.,max(.05,number('zoom',1)))
    azimuth = number('azimuth',315)%360
    strength = min(1.,max(0.,number('strength',.85)))
    motion = quality=='motion'
    # Render a bounded interactive preview, then the full resolution at rest.
    factor = min(1.,_ultra_math.sqrt(164000/(width*height))) if motion else 1.
    W,H = max(1,round(width*factor)),max(1,round(height*factor))
    cx = W*(.5+number('x',0))-.5
    cy = H*(.5+number('y',0))-.5
    colors,lo,hi,complete,radius,peaks = _ultra_lighting(z,rgb,dyx,azimuth,strength,vertical)
    h,w = z.shape
    span = _ultra_math.hypot(w*dx,h*dy)
    upper = float(np.nanmax(radius*tilt + (peaks-lo)*vertical*up))
    lower = span*.5*tilt
    scale = .935*min(W/span,H/(upper+lower))*zoom
    center = lo
    cy += .5*(upper-lower)*scale
    # Serialize PySide's lazy creation of gradient and brush enum wrappers
    # if the first preview and the first export start at the same time.
    with _ultra_paint_lock:
        image = _ultra_background(W,H)
    pixels = np.frombuffer(image.bits(),dtype=np.uint32).reshape(H,W)
    q = (np.arange(W,dtype=np.float32)-cx)/scale
    ex,xx = _ultra_ray_bounds(q*a,b,w*dx*.5)
    ey,yy = _ultra_ray_bounds(-q*b,a,h*dy*.5)
    near = np.minimum(ex,ey)
    far = np.maximum(xx,yy)
    # Restrict ray length at high zoom, including the full height envelope.
    near = np.minimum(near,((H-cy+1)/scale+(hi-center)*vertical*up)/tilt)
    far = np.maximum(far,((-1-cy)/scale+(lo-center)*vertical*up)/tilt)
    columns = np.flatnonzero(near>far)
    if columns.size:
        # Limit the number of samples on each ray. Export takes extra samples
        # along depth, while preserving the original horizontal pixel centres.
        step = (1.3 if motion else .68 if quality=='export' else .86)/scale
        length = float((near[columns]-far[columns]).max())
        step = max(step,length/(800 if motion else 8192))
        batch = max(1,min(int(400000/(length/step+2)),900000//H))
        args = (z,colors,complete,dx,dy,a,b,tilt,up,scale,cy,center,lo,vertical,step,motion,scene.get("photo",False))
        for i in range(0,len(columns),batch):
            cols = columns[i:i+batch]
            _ultra_strip(pixels,cols,near[cols],far[cols],q[cols],args)
    if (W,H)!=(width,height):
        image = image.scaled(width,height,_UltraCore.Qt.IgnoreAspectRatio,_UltraCore.Qt.SmoothTransformation)
    return image
# END ULTRA TERRAIN DISPLAY

# Ultra presentation exports. All image buffers and the RIFF writer stay off the GUI thread.
import math as _ultra_math
import operator as _ultra_operator
import os as _ultra_os
import struct as _ultra_struct
from fractions import Fraction as _UltraFraction
from types import MappingProxyType as _UltraFrozen
from PySide6 import QtCore, QtGui


class _UltraExportInterrupted(Exception):
    pass


def _ultra_export_snapshot(value):
    """Detach camera, display pixels and height samples before a background export."""
    if isinstance(value, dict):
        return _UltraFrozen({k: _ultra_export_snapshot(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_ultra_export_snapshot(v) for v in value)
    if isinstance(value, QtGui.QImage):
        return value.copy()
    if hasattr(value, '__array_interface__') and hasattr(value, 'setflags'):
        clone = value.copy()
        clone.setflags(write=False)
        return clone
    return value


def _ultra_riff_chunk(tag, payload):
    return (_ultra_struct.pack('<4sI', tag, len(payload)) + payload +
            (b'\0' if len(payload) & 1 else b''))


def _ultra_avi_header(width, height, frames, rate, largest, media_size):
    # Classic AVI, one MJPG video stream. No audio stream or external encoder.
    main = _ultra_struct.pack(
        '<14I', round(1000000 / rate), min(0xffffffff, _ultra_math.ceil((largest + 9) * rate)),
        0, 0x10, frames, 0, 1, largest, width, height, 0, 0, 0, 0)
    stream = _ultra_struct.pack(
        '<4s4sIHH8I4h', b'vids', b'MJPG', 0, 0, 0, 0, rate.denominator,
        rate.numerator, 0, frames, largest, 0xffffffff, 0, 0, 0, width, height)
    bitmap = _ultra_struct.pack(
        '<IiiHH4sIiiII', 40, width, height, 1, 24, b'MJPG',
        ((width * 3 + 3) & ~3) * height, 0, 0, 0, 0)
    strl = _ultra_riff_chunk(b'LIST', b'strl' + _ultra_riff_chunk(b'strh', stream) +
                             _ultra_riff_chunk(b'strf', bitmap))
    hdrl = _ultra_riff_chunk(b'LIST', b'hdrl' + _ultra_riff_chunk(b'avih', main) + strl)
    file_size = 12 + len(hdrl) + 12 + media_size + 8 + 16 * frames
    return (_ultra_struct.pack('<4sI4s', b'RIFF', file_size - 8, b'AVI ') + hdrl +
            _ultra_struct.pack('<4sI4s', b'LIST', media_size + 4, b'movi'))


def _ultra_write(target, data):
    if target.write(data) != len(data):
        raise OSError(target.errorString())


def _ultra_encode_image(image, video):
    buffer = QtCore.QBuffer()
    if not buffer.open(QtCore.QIODevice.WriteOnly):
        raise OSError(buffer.errorString())
    if not image.save(buffer, 'JPEG' if video else 'PNG', 95 if video else -1):
        raise ValueError('رمزگذاری تصویر در این نسخه از Qt امکان‌پذیر نیست.')
    payload = bytes(buffer.data())
    if video:
        valid = payload.startswith(b'\xff\xd8') and payload.endswith(b'\xff\xd9')
    else:
        valid = (payload.startswith(b'\x89PNG\r\n\x1a\n') and
                 payload.endswith(b'IEND\xae\x42\x60\x82'))
    if not valid:
        raise ValueError('رمزگذاری تصویر کامل نشد.')
    return payload


class UltraExport(QtCore.QThread):
    """Render a lossless PNG or a seekable silent Motion JPEG AVI, atomically."""
    progress = QtCore.Signal(int, int)
    succeeded = QtCore.Signal(str)
    failed = QtCore.Signal(str)
    cancelled = QtCore.Signal()
    _AVI_LIMIT = (1 << 31) - 1  # Classic AVI compatibility, including its index.

    def __init__(self, scene, camera, path, width, height, frames, fps, sweep, parent=None):
        super().__init__(parent)
        self._scene = _ultra_export_snapshot(dict(scene))
        self._camera = _ultra_export_snapshot(dict(camera))
        self._export_args = (path, width, height, frames, fps, sweep)

    def _checkpoint(self):
        if self.isInterruptionRequested():
            raise _UltraExportInterrupted()

    def _write_frames(self, target, w, h, frames, rate, sweep):
        video = frames > 1
        yaw = float(self._camera.get('yaw', 0))
        if not _ultra_math.isfinite(yaw) or not _ultra_math.isfinite(yaw + sweep):
            raise ValueError('زاویهٔ دوربین معتبر نیست.')
        if video:
            header = _ultra_avi_header(w, h, frames, rate, 0, 0)
            _ultra_write(target, header)
            index, largest = bytearray(), 0
            # Full turns loop without duplicating the first frame. Ease shorter arcs.
            loop = sweep != 0 and abs(sweep) % 360 == 0
        for i in range(frames):
            self._checkpoint()
            camera = dict(self._camera)
            if video:
                t = i / frames if loop else (1 - _ultra_math.cos(_ultra_math.pi * i / (frames - 1))) / 2
                camera['yaw'] = yaw + sweep * t
            image = ultra_render(self._scene, w, h, camera, 'export')
            self._checkpoint()
            if (not isinstance(image, QtGui.QImage) or image.isNull() or
                    image.width() != w or image.height() != h):
                raise ValueError('ابعاد تصویر خروجی با اندازهٔ انتخابی همخوانی ندارد.')
            data = _ultra_encode_image(image, video)
            self._checkpoint()
            if video:
                pos = target.pos()
                if pos + 8 + len(data) + (len(data) & 1) + 8 + 16 * frames > self._AVI_LIMIT:
                    raise ValueError('حجم ویدیو از حد ۲ گیگابایت گذشت. زمان یا ابعاد را کاهش دهید.')
                # idx1 offsets are relative to the movi FOURCC. Each JPEG is a keyframe.
                index.extend(_ultra_struct.pack('<4sIII', b'00dc', 0x10, pos - len(header) + 4, len(data)))
                largest = max(largest, len(data))
                _ultra_write(target, _ultra_riff_chunk(b'00dc', data))
            else:
                _ultra_write(target, data)
            self.progress.emit(i + 1, frames)
        self._checkpoint()
        if video:
            media_size = target.pos() - len(header)
            _ultra_write(target, _ultra_riff_chunk(b'idx1', bytes(index)))
            expected = len(header) + media_size + 8 + 16 * frames
            if target.pos() != expected or not target.seek(0):
                raise OSError('ساخت فهرست فریم‌های ویدیو کامل نشد.')
            _ultra_write(target, _ultra_avi_header(w, h, frames, rate, largest, media_size))
        else:
            expected = len(data)
        if not target.flush() or target.size() != expected:
            raise OSError('فایل خروجی کامل نوشته نشد. فضای خالی دیسک را بررسی کنید.')

    def run(self):
        target = None
        try:
            self._checkpoint()
            path, w, h, frames, fps, sweep = self._export_args
            path = _ultra_os.fsdecode(path)
            w, h, frames = map(_ultra_operator.index, (w, h, frames))
            if not (1 <= w <= 4096 and 1 <= h <= 4096 and w * h <= 4096 * 2160):
                raise ValueError('اندازهٔ تصویر خروجی خارج از محدوده است.')
            if not 1 <= frames <= 100000:
                raise ValueError('تعداد فریم‌های خروجی معتبر نیست.')
            suffix = '.avi' if frames > 1 else '.png'
            if not path.lower().endswith(suffix) or _ultra_os.path.islink(path):
                raise ValueError('مسیر خروجی باید فایل عادی با پسوند ' + suffix + ' باشد.')
            rate = _UltraFraction(str(fps)).limit_denominator(1001) if frames > 1 else 1
            if not 1 <= rate <= 120:
                raise ValueError('نرخ ویدیو باید بین ۱ تا ۱۲۰ فریم در ثانیه باشد.')
            sweep = float(sweep) if frames > 1 else 0.0
            target = QtCore.QSaveFile(path)
            target.setDirectWriteFallback(False)
            if not target.open(QtCore.QIODevice.WriteOnly):
                raise OSError(target.errorString())
            self._write_frames(target, w, h, frames, rate, sweep)
            self._checkpoint()
            if not target.commit():
                raise OSError(target.errorString())
        except _UltraExportInterrupted:
            if target is not None and target.isOpen():
                target.cancelWriting()
            self.cancelled.emit()
        except Exception as error:
            if target is not None and target.isOpen():
                target.cancelWriting()
            self.failed.emit(str(error) or 'ذخیرهٔ خروجی کامل نشد.')
        else:
            self.succeeded.emit(path)


# Ultra | Independent, offline presentation of the loaded terrain preview.
# These widgets receive a snapshot. Nothing here writes to the analysis model.
import time as _ultra_time
from pathlib import Path as _UltraPath
import numpy as _ultra_np

_ULTRA_CSS = """
QDialog#ultraRoot, QDialog#ultraSave {background:#08111b;color:#eef5f9;}
QDialog#ultraRoot QWidget, QDialog#ultraSave QWidget {font-size:13px;color:#deecf3;}
QDialog#ultraRoot QLabel, QDialog#ultraSave QLabel {background:transparent;border:0;}
QDialog#ultraRoot QLabel#headline {font-size:18px;font-weight:bold;color:white}
QDialog#ultraRoot QLabel#quiet, QDialog#ultraSave QLabel#quiet {color:#9cb4c6;font-size:12px;}
QDialog#ultraRoot QLabel#reading {font-family:"Consolas","DejaVu Sans Mono";color:#78e4c5;font-size:12px;font-weight:bold}
QDialog#ultraRoot QLabel#section {font-weight:bold;font-size:14px;color:#f5fafc}
QDialog#ultraRoot QFrame#bar {background:#0d1925;border-bottom:1px solid #203242;}
QDialog#ultraRoot QFrame#dock {background:#11212f;border:1px solid #324554;border-radius:16px;}
QDialog#ultraRoot QFrame#group {background:#0a1520;border:1px solid #263c4b;border-radius:11px;}
QDialog#ultraRoot QFrame#hair {background:#293d4d;max-height:1px;}
QDialog#ultraRoot QPushButton, QDialog#ultraSave QPushButton, QDialog#ultraSave QComboBox {
 border:1px solid #2d4456;border-radius:9px;padding:6px 11px;background:#162937;color:#dae9f2;min-height:22px;}
QDialog#ultraRoot QPushButton:hover, QDialog#ultraSave QPushButton:hover {background:#244255;color:white;}
QDialog#ultraRoot QPushButton#mode {border:0;background:transparent;padding:4px 9px;min-height:24px;color:#a0bccc;}
QDialog#ultraRoot QPushButton#mode:hover {background:#142838;color:white;}
QDialog#ultraRoot QPushButton:checked, QDialog#ultraRoot QPushButton#mode:checked {
 background:#234239;color:#88f5d2;font-weight:bold;}
QDialog#ultraRoot QPushButton#cta, QDialog#ultraSave QPushButton#cta {
 background:#78eac7;border-color:#78eac7;color:#092524;font-weight:bold;}
QDialog#ultraRoot QPushButton#cta:hover, QDialog#ultraSave QPushButton#cta:hover {background:#acffe1;}
QDialog#ultraRoot QPushButton:disabled,QDialog#ultraRoot QPushButton#cta:disabled {color:#78929f;border-color:#273747;background:#162432;}
QDialog#ultraRoot QPushButton:focus, QDialog#ultraSave QPushButton:focus {border:1px solid #68debe}
QDialog#ultraRoot QSlider::groove:horizontal {height:4px;background:#2c4556;border-radius:2px;}
QDialog#ultraRoot QSlider::sub-page:horizontal {background:#62d9b7;border-radius:2px;}
QDialog#ultraRoot QSlider::handle:horizontal {background:#b8ffe7;border:2px solid #438979;width:12px;margin:-6px 0;border-radius:8px;}
QDialog#ultraRoot QScrollArea,QDialog#ultraRoot QWidget#dockBody {background:transparent;border:0;}
QDialog#ultraRoot QScrollBar:vertical {background:transparent;width:5px;}
QDialog#ultraRoot QScrollBar::handle:vertical {background:#385365;}
QDialog#ultraRoot QScrollBar::add-line:vertical,QDialog#ultraRoot QScrollBar::sub-line:vertical {height:0;}
QDialog#ultraSave QComboBox QAbstractItemView {background:#102333;selection-background-color:#226358;color:white;}
"""
def _ultra_icon(kind, color='#bde9e1'):
    pm=QtGui.QPixmap(48,48)
    pm.fill(QtCore.Qt.transparent)
    pm.setDevicePixelRatio(2)
    with QtGui.QPainter(pm) as p:
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setPen(QtGui.QPen(QtGui.QColor(color),1.7,QtCore.Qt.SolidLine,
                           QtCore.Qt.RoundCap,QtCore.Qt.RoundJoin))
        shapes={
            'open': [[(2,19),(9,5),(14,14),(17,9),(22,19),(2,19)],[(7,10),(10,12),(12,10)]],
            'image':[[(3,4),(21,4),(21,20),(3,20),(3,4)],[(3,17),(10,10),(15,15),(18,12),(21,15)]],
            'export':[[(4,14),(4,20),(20,20),(20,14)],[(12,3),(12,14)],[(7,9),(12,14),(17,9)]],
            'sliders':[[(3,7),(6,7)],[(12,7),(21,7)],[(3,17),(12,17)],[(18,17),(21,17)]],
            'home':[[(5,9),(5,4),(1,8)],[(5,4),(12,4),(18,7),(20,13),(17,19),(10,21),(5,18),(3,14)]],
            'play':[[(7,4),(20,12),(7,20),(7,4)]],
            'pause':[[(8,5),(8,19)],[(16,5),(16,19)]],
            'close':[[(6,6),(18,18)],[(6,18),(18,6)]],
            'cube':[[(12,2),(22,7),(22,17),(12,22),(2,17),(2,7),(12,2)],[(2,7),(12,12),(22,7)],[(12,12),(12,22)]]}
        for line in shapes[kind]:
            p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(*pt) for pt in line]))
        if kind=='image':p.drawEllipse(QtCore.QPointF(16,8),1.3,1.3)
        if kind=='sliders':
            for x,y in ((9,7),(15,17)):p.drawEllipse(QtCore.QPointF(x,y),3,3)
    return QtGui.QIcon(pm)

def _ultra_label(text,style=''):
    q=QtWidgets.QLabel(text)
    q.setTextFormat(QtCore.Qt.PlainText)
    q.setObjectName(style)
    q.setAlignment(QtCore.Qt.AlignRight|QtCore.Qt.AlignVCenter)
    return q

def _ultra_button(text,kind=None,style='',hint=None):
    b=QtWidgets.QPushButton(text)
    b.setObjectName(style)
    b.setAutoDefault(False)
    b.setCursor(QtCore.Qt.PointingHandCursor)
    if kind:
        b.setIcon(_ultra_icon(kind,'#092524' if style=='cta' else '#bae9dd'))
        b.setIconSize(QtCore.QSize(19,19))
    if hint:b.setToolTip(hint)
    b.setAccessibleName(hint or text)
    return b

def _ultra_group(labels,index,callback):
    box=QtWidgets.QFrame()
    box.setObjectName('group')
    row=QtWidgets.QHBoxLayout(box)
    row.setContentsMargins(4,4,4,4)
    row.setSpacing(1)
    buttons=QtWidgets.QButtonGroup(box)
    for i,text in enumerate(labels):
        b=_ultra_button(text,style='mode')
        b.setCheckable(True)
        buttons.addButton(b,i)
        b.setChecked(i==index)
        row.addWidget(b,1)
    buttons.idClicked.connect(callback)
    return box,buttons

def _ultra_elevations(values, transform, name):
    # Display-only, projected preview with local scale at the centre latitude.
    np=_ultra_np
    z=np.array(values,dtype=np.float32,copy=True,order='C')
    if z.ndim!=2 or min(z.shape)<2 or max(z.shape)>4000 or not np.isfinite(z).any():
        raise ValueError('برای نمایش سه‌بعدی، یک شبکهٔ ارتفاعی معتبر انتخاب کنید.')
    gt=tuple(transform)
    if not all(math.isfinite(x) for x in gt) or min(gt[1],-gt[5])<=0 or gt[2] or gt[4]:
        raise ValueError('مختصات نمای زمین معتبر نیست.')
    z[~np.isfinite(z)]=np.nan
    low,high=float(np.nanmin(z)),float(np.nanmax(z))
    valid=np.isfinite(z)
    index=np.zeros(z.shape,dtype=np.uint8)
    if high>low:
        index[valid]=np.clip((z[valid].astype(float)-low)*(255/(high-low)),0,255).astype(np.uint8)
    # The hypsometric and discrete colour maps use the same true metre extent.
    stops=np.array([[16,62,74],[23,96,91],[67,132,96],[127,158,98],[182,177,115],
                    [186,145,96],[161,109,81],[144,114,108],[187,179,169],[247,249,244]])
    table=np.stack([np.interp(np.arange(256),np.linspace(0,255,len(stops)),col)
                    for col in stops.T],axis=1).round().astype(np.uint8)
    # Equal intervals cover the displayed terrain. The last includes the maximum.
    count=10 if high>low else 1
    bands=(np.asarray([_BAND_SWATCHES[i] for i in _BAND_LAYOUTS[10]],dtype=np.uint8)
           if count>1 else _elevation_table((low,high),'bands',None,100))
    bins=np.zeros(z.shape,dtype=np.uint8)
    edges=np.linspace(low,high,count+1)
    if count>1:bins[valid]=np.searchsorted(edges[1:-1],z[valid],side='right')
    bins[~valid]=255
    scale=max(.04,1/math.cosh(min(20.,abs((gt[3]+gt[5]*z.shape[0]/2)/6378137.))))
    z.setflags(write=False)
    return dict(z=z,gt=gt,name=name,spacing=(gt[1]*scale,-gt[5]*scale),edges=edges,
                valid=valid,bins=bins,land=table[index],ramp=table,bands=bands,
                steps=bands[np.minimum(bins,count-1)],texture=None)

def _ultra_file(path):
    p=_UltraPath(path)
    if p.suffix.lower() not in ('.tif','.tiff') or str(p).startswith(('//','\\\\','/vsi')) or not p.is_file():
        raise ValueError('فقط یک فایل محلی GeoTIFF انتخاب کنید.')
    return str(p.resolve())

def _ultra_read(path, epsg=None):
    # Reuse the reviewed 3.6.14 display path, including NoData and vertical units.
    data=load_local_relief(_ultra_file(path),source_epsg=epsg,hillshade=False)
    return _ultra_elevations(data['elevation_m'],data['transform'],_UltraPath(path).name)

def _ultra_imagery(path, source):
    from osgeo import gdal
    np=_ultra_np
    ds=gdal.OpenEx(_ultra_file(path),gdal.OF_RASTER|gdal.OF_READONLY,allowed_drivers=['GTiff'])
    if ds is None or not ds.GetProjection() or ds.GetGeoTransform(can_return_null=True) is None:
        raise ValueError('تصویر باید GeoTIFF با مختصات و موقعیت جغرافیایی مشخص باشد.')
    if ds.RasterCount not in (3,4) or any(ds.GetRasterBand(i).DataType!=gdal.GDT_Byte
                                         for i in range(1,ds.RasterCount+1)):
        raise ValueError('تصویر سه‌رنگ RGB هشت‌بیتی با کانال شفافیت اختیاری لازم است.')
    channels=[ds.GetRasterBand(i).GetColorInterpretation() for i in range(1,ds.RasterCount+1)]
    if channels[:3]!=[gdal.GCI_RedBand,gdal.GCI_GreenBand,gdal.GCI_BlueBand] or (
            len(channels)==4 and channels[3]!=gdal.GCI_AlphaBand):
        raise ValueError('ترتیب باندها باید قرمز، سبز، آبی و در صورت وجود، شفافیت باشد.')
    gt=source['gt']
    h,w=source['z'].shape
    dest=gdal.Warp('',ds,format='MEM',dstSRS='EPSG:3857',
                   outputBounds=(gt[0],gt[3]+h*gt[5],gt[0]+w*gt[1],gt[3]),
                   width=w,height=h,resampleAlg='bilinear',dstAlpha=True,errorThreshold=0)
    if not dest or dest.RasterCount!=4:
        raise ValueError('تطبیق تصویر با زمین ممکن نشد.')
    rgba=dest.ReadAsArray()
    mask=(rgba[3]>0)&source['valid']
    if not mask.any():
        raise ValueError('این تصویر با محدودهٔ ارتفاعی هم‌پوشانی معتبر ندارد.')
    pixels=source['land'].copy()
    alpha=rgba[3][mask].astype(np.uint16)[:,None]
    color=rgba[:3].transpose(1,2,0)[mask].astype(np.uint16)
    pixels[mask]=(color*alpha+pixels[mask]*(255-alpha)+127)//255
    return dict(source,texture=pixels,photo_name=_UltraPath(path).name,
                coverage=float(mask.sum())/source['valid'].sum())

def _ultra_prepare(source,style,selected):
    np=_ultra_np
    rgb=source[('land','steps','texture')[style]]
    if selected>=0:
        if not 0<=selected<len(source['edges'])-1:raise ValueError('پلهٔ نامعتبر')
        rgb=(rgb.astype(np.uint16)*30//100).astype(np.uint8)
        rgb[source['bins']==selected]=(255,193,72)
    rgba=np.empty((*rgb.shape[:2],4),dtype=np.uint8)
    rgba[:,:,:3]=rgb
    rgba[:,:,3]=source['valid']*255
    h,w=rgb.shape[:2]
    image=QtGui.QImage(rgba.data,w,h,w*4,QtGui.QImage.Format_RGBA8888).copy()
    return dict(z=source['z'],rgb=rgb,spacing=source['spacing'],
                photo=style==2 and selected<0),image

class _UltraJob(QtCore.QThread):
    def __init__(self, parent, operation, *args):
        super().__init__(parent)
        self.operation=operation
        self.args=args
        self.error=None
        self.value=None

    def run(self):
        try:self.value=self.operation(*self.args)
        except Exception as exc:self.error=str(exc) or type(exc).__name__

class _UltraLegend(QtWidgets.QWidget):
    picked=QtCore.Signal(int)
    def __init__(self):
        super().__init__()
        self.setFixedHeight(92)
        self.setMaximumWidth(640)
        self.setMinimumWidth(270)
        self.setMouseTracking(True)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        self.setLayoutDirection(QtCore.Qt.LeftToRight)
        self.setAccessibleName('راهنمای ارتفاع به متر، با کلیدهای چپ و راست انتخاب کنید')
        self.setToolTip('یک بازه را انتخاب کنید تا روی زمین روشن شود. برای برداشتن انتخاب دوباره کلیک کنید.')
        self.data=None
        self.hovered=self.selected=-1

    def reset(self,data,style):
        self.data,self.style_id=data,style
        self.hovered=self.selected=-1
        self.update()

    def _index(self,x):
        if self.data is None or x<15 or x>self.width()-15:return -1
        return min(len(self.data['edges'])-2,int((x-15)*(len(self.data['edges'])-1)/(self.width()-30)))

    def mouseMoveEvent(self,event):
        self.hovered=self._index(event.position().x())
        self.update()

    def leaveEvent(self,event):
        self.hovered=-1
        self.update()

    def mousePressEvent(self,event):
        i=self._index(event.position().x())
        if event.button()==QtCore.Qt.LeftButton and i>=0:
            self.picked.emit(i if self.selected!=i else -1)
            event.accept()

    def keyPressEvent(self,event):
        k=event.key()
        if k in (QtCore.Qt.Key_Left,QtCore.Qt.Key_Right) and self.data:
            step=1 if k==QtCore.Qt.Key_Right else -1
            origin=0 if self.selected<0 and step<0 else self.selected
            self.picked.emit((origin+step)%(len(self.data['edges'])-1))
        elif k in (QtCore.Qt.Key_Delete,QtCore.Qt.Key_Backspace,QtCore.Qt.Key_Space):
            self.picked.emit(-1)
        else:super().keyPressEvent(event)

    def paintEvent(self,event):
        if not self.data:return
        with QtGui.QPainter(self) as p:
            p.setLayoutDirection(QtCore.Qt.LeftToRight)
            C=QtCore
            Q=QtGui.QColor
            p.setRenderHint(QtGui.QPainter.Antialiasing)
            p.setBrush(Q('#101f2c'))
            p.setPen(Q('#6cebc3' if self.hasFocus() else '#33495a'))
            p.drawRoundedRect(self.rect().adjusted(0,0,-1,-1),14,14)
            edges=self.data['edges']
            n=len(edges)-1
            width=self.width()-30
            f=p.font();f.setPixelSize(13);f.setBold(True);p.setFont(f)
            p.setPen(Q('#e8f4f8'))
            title='ارتفاع  ·  متر' if self.style_id!=2 else 'فیلتر ارتفاع تصویر  ·  متر'
            p.drawText(C.QRect(15,7,width,23),C.Qt.AlignRight|C.Qt.AlignVCenter,title)
            index=self.hovered if self.hovered>=0 else self.selected
            if index>=0:
                label=f'{_metres(edges[index])}  –  {_metres(edges[index+1])} m'
                p.setPen(Q('#ffc148' if index==self.selected else '#8ae4ce'))
                p.drawText(C.QRect(15,7,width//2,23),C.Qt.AlignLeft|C.Qt.AlignVCenter,label)
            p.setRenderHint(QtGui.QPainter.Antialiasing,False)
            for i in range(n):
                x,y=15+round(i*width/n),15+round((i+1)*width/n)
                if self.style_id==0 and n>1:
                    grad=QtGui.QLinearGradient(x,0,y,0)
                    for j in range(4):
                        color=self.data['ramp'][round(255*(i+j/3)/n)]
                        grad.setColorAt(j/3,Q(*map(int,color)))
                    brush=QtGui.QBrush(grad)
                elif self.style_id==2:
                    # A neutral altitude selector is independent of the photograph.
                    v=round(72+154*i/max(1,n-1))
                    brush=Q(v-20,v,min(255,v+8))
                else:
                    brush=Q(*map(int,self.data['bands'][i] if self.style_id!=0 else self.data['ramp'][0]))
                if self.selected==i:brush=Q('#ffc148')
                p.fillRect(C.QRect(x,37,y-x-(1 if self.style_id!=0 else 0),18),brush)
                if index==i:p.fillRect(C.QRect(x,31,y-x-1,3),Q('#f9fafb'))
            f.setPixelSize(12);f.setBold(False);p.setFont(f)
            p.setPen(Q('#bcd1dd'))
            right=15+width
            ticks=[0,n] if n>1 else [0]
            if n>1:ticks += [n//2,2,8,1,3,4,6,7,9]
            used=[]
            for i in ticks:
                txt=_metres(edges[i])
                tw=p.fontMetrics().horizontalAdvance(txt)+5
                x=15+round(i*width/n) if n>1 else self.width()//2
                l=min(right-tw,max(15,x-tw//2))
                if any(l<r+4 and l+tw+4>a for a,r in used):continue
                used.append((l,l+tw))
                p.drawLine(x,56,x,60)
                p.drawText(C.QRect(l,62,tw,20),C.Qt.AlignCenter,txt)


class _UltraView(QtWidgets.QWidget):
    def __init__(self, studio, flat=False):
        super().__init__(studio)
        self.studio=studio
        self.flat=flat
        self.position=None
        self.image=None
        self.frame_camera=None
        self.setLayoutDirection(QtCore.Qt.LeftToRight)
        self.setMinimumSize(100,140)
        self.setCursor(QtCore.Qt.OpenHandCursor)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding,QtWidgets.QSizePolicy.Expanding)
        self.setAccessibleName('نقشهٔ دوبعدی' if flat else 'نمای سه‌بعدی زمین')

    def resizeEvent(self,event):
        if not self.flat and hasattr(self.studio,'settle'):
            self.studio.settle.start()

    def mouseDoubleClickEvent(self,event):
        if event.button()==QtCore.Qt.LeftButton:self.studio.reset_camera()

    def mousePressEvent(self,event):
        if event.button() in (QtCore.Qt.LeftButton,QtCore.Qt.RightButton,QtCore.Qt.MiddleButton):
            self.studio.play.setChecked(False)
            self.position=event.position()
            self.drag_pan=self.flat or event.button()!=QtCore.Qt.LeftButton or bool(event.modifiers()&QtCore.Qt.ShiftModifier)
            self.setCursor(QtCore.Qt.ClosedHandCursor)
            event.accept()

    def mouseMoveEvent(self,event):
        if self.position is None:return
        pos=event.position()
        move=pos-self.position
        self.position=pos
        goal=self.studio.goal
        if self.drag_pan:
            for key,change in (('x',move.x()/max(1,self.width())),('y',move.y()/max(1,self.height()))):
                goal[key]=min(2.,max(-2.,goal[key]+change))
        else:
            goal['yaw']+=move.x()*.35
            goal['pitch']=min(85.,max(15.,goal['pitch']+move.y()*.22))
        self.studio.animate()

    def mouseReleaseEvent(self,event):
        self.position=None
        self.setCursor(QtCore.Qt.OpenHandCursor)
        event.accept()

    def wheelEvent(self,event):
        amount=event.pixelDelta().y() or event.angleDelta().y()
        if amount:
            point=event.position()
            self.studio.zoom(1.18**min(6,max(-6,amount/120)),
                             point.x()/self.width()-.5,point.y()/self.height()-.5)
        event.accept()

    def paintEvent(self,event):
        C=QtCore
        Q=QtGui.QColor
        studio=self.studio
        cam=studio.camera if self.flat or not self.frame_camera else self.frame_camera
        with QtGui.QPainter(self) as p:
            p.setLayoutDirection(QtCore.Qt.LeftToRight)
            p.fillRect(self.rect(),Q('#0d1b29'))
            if self.image is None:return
            if self.flat:
                h,w=studio.scene['z'].shape
                dx,dy=studio.scene['spacing']
                scale=min(self.width()/(w*dx),self.height()/(h*dy))*.86*cam['zoom']
                tw,th=w*dx*scale,h*dy*scale
                rect=C.QRectF(self.width()*(.5+cam['x'])-tw/2,self.height()*(.5+cam['y'])-th/2,tw,th)
                p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform,studio.style_id!=1 and studio.selected<0)
                p.drawImage(rect,self.image)
            else:
                p.drawImage(self.rect(),self.image)
            p.setRenderHint(QtGui.QPainter.Antialiasing)
            font=p.font()
            font.setPixelSize(12);font.setBold(True);p.setFont(font)
            # North follows the actual projected frame, including orbital motion.
            p.save()
            p.translate(self.width()-43,45)
            p.setPen(QtGui.QPen(Q('#526979'),1))
            p.setBrush(Q('#c0101e2b'))
            p.drawEllipse(C.QPointF(),24,24)
            ang=0 if self.flat else math.radians(cam['yaw'])
            p.rotate(math.degrees(math.atan2(math.sin(ang),math.cos(ang)*(1 if self.flat else math.sin(math.radians(cam['pitch']))))))
            p.setPen(C.Qt.NoPen)
            for direction,color in ((1,'#81ebcf'),(-1,'#7890a2')):
                p.setBrush(Q(color))
                p.drawPolygon(QtGui.QPolygonF([C.QPointF(0,-14*direction),C.QPointF(-5,4*direction),
                                             C.QPointF(0,0),C.QPointF(5,4*direction)]))
            p.restore()
            name='2D   /   PLAN' if self.flat else '3D   /   ORBIT'
            p.setBrush(Q('#c00a1721'));p.setPen(C.Qt.NoPen)
            p.drawRoundedRect(C.QRectF(17,23,114,32),9,9)
            p.setPen(Q('#bbe7e2'))
            p.drawText(C.QRectF(17,23,114,32),C.Qt.AlignCenter,name)
            if not self.flat:
                label=f"{cam['yaw']%360:03.0f}°    /    {cam['pitch']:.0f}°    /    {cam['zoom']:.2f}×"
                p.setPen(Q('#bdd5dc'))
                p.drawText(C.QRectF(20,self.height()-42,218,32),C.Qt.AlignLeft|C.Qt.AlignVCenter,label)

class _UltraSaveDialog(QtWidgets.QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setObjectName('ultraSave')
        self.setWindowTitle('خروجی نمای سه‌بعدی')
        self.resize(405,345)
        self.setLayoutDirection(QtCore.Qt.RightToLeft)
        self.setStyleSheet(_ULTRA_CSS)
        v=QtWidgets.QVBoxLayout(self);v.setContentsMargins(22,18,22,20);v.setSpacing(12)
        v.addWidget(_ultra_label('نمای سه‌بعدی بدون پنل‌ها و راهنمای رنگ'))
        form=QtWidgets.QFormLayout();form.setSpacing(10)
        self.format=QtWidgets.QComboBox()
        self.format.addItems(['تصویر  ·  PNG','ویدیوی بی‌صدا  ·  AVI'])
        self.size_box=QtWidgets.QComboBox()
        self.duration=QtWidgets.QComboBox()
        self.sweep=QtWidgets.QComboBox()
        for sec in (4,8,12):self.duration.addItem(f'{sec} ثانیه',sec)
        for arc in (60,120,180,360):self.sweep.addItem(f'{arc}°',arc)
        for text,w in [('نوع',self.format),('ابعاد',self.size_box),('مدت',self.duration),('گردش',self.sweep)]:
            form.addRow(text,w)
        self.format.currentIndexChanged.connect(self.set_format)
        self.set_format(0)
        v.addLayout(form)
        note=_ultra_label('ویدیو با ۲۴ فریم بر ثانیه و کدک Motion JPEG ذخیره می‌شود. حداکثر حجم ۲ گیگابایت است.','quiet')
        note.setWordWrap(True)
        v.addWidget(note)
        row=QtWidgets.QHBoxLayout()
        ok=_ultra_button('انتخاب مسیر','export','cta');ok.clicked.connect(self.accept)
        back=_ultra_button('انصراف');back.clicked.connect(self.reject)
        row.addWidget(ok);row.addWidget(back)
        v.addLayout(row)

    def set_format(self,index):
        self.duration.setEnabled(bool(index));self.sweep.setEnabled(bool(index))
        self.size_box.clear()
        for w,h in ([(1280,720),(1920,1080)] if index else [(1920,1080),(2560,1440),(3840,2160)]):
            self.size_box.addItem(f'\u200e{w} × {h}',(w,h))
        self.size_box.setCurrentIndex(1)

class UltraStudio(QtWidgets.QDialog):
    """A modal view of a DEM preview, separate from all analysis controls."""
    frameShown=QtCore.Signal(str)
    sceneReady=QtCore.Signal()
    def __init__(self,parent=None,overview=None,name=''):
        super().__init__(parent)
        self.setWindowTitle('استودیو زمین   •   Fast Viewshed Studio Ultra')
        self.setObjectName('ultraRoot')
        self.setWindowFlag(QtCore.Qt.WindowMaximizeButtonHint,True)
        self.setLayoutDirection(QtCore.Qt.RightToLeft)
        self.setStyleSheet(_ULTRA_CSS)
        self.setMinimumSize(825,554)
        area=(parent.screen() if parent else self.screen()).availableGeometry()
        self.resize(min(1510,int(area.width()*.94)),min(926,int(area.height()*.91)))
        self.source=self.scene=None
        self.mode=self.style_id=0
        self.selected=-1
        self.closing=False
        self.job=self.writer=self.renderer=None
        self.pending=None
        self.serial=0
        self.defaults=dict(yaw=-24.,pitch=35.,zoom=1.06,x=0.,y=0.,azimuth=310.,strength=.86,exaggeration=1.)
        self.goal=self.defaults.copy()
        self.camera=self.goal.copy()
        self.clock=QtCore.QTimer(self)
        self.clock.setInterval(16)
        self.clock.setTimerType(QtCore.Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)
        self.settle=QtCore.QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.setInterval(120)
        self.settle.timeout.connect(lambda:self.request_frame('still') if not self.clock.isActive() else None)
        root=QtWidgets.QVBoxLayout(self);root.setSpacing(0);root.setContentsMargins(0,0,0,0)
        bar=QtWidgets.QFrame();bar.setObjectName('bar')
        line=QtWidgets.QHBoxLayout(bar);line.setContentsMargins(18,13,20,13);line.setSpacing(9)
        logo=QtWidgets.QLabel();logo.setPixmap(_ultra_icon('cube','#84f2d1').pixmap(32,32))
        line.addWidget(logo)
        self.title=_ultra_label('استودیو زمین','headline')
        line.addWidget(self.title)
        mark=_ultra_label('ULTRA','reading')
        line.addWidget(mark)
        line.addStretch()
        modes,self.views=_ultra_group(['سه‌بعدی','مقایسه','دوبعدی'],0,self.set_mode)
        modes.setMinimumWidth(242)
        line.addWidget(modes)
        line.addStretch()
        self.open_btn=_ultra_button('زمین','open',hint='باز کردن مدل ارتفاعی GeoTIFF')
        self.open_btn.clicked.connect(self.choose_dem);line.addWidget(self.open_btn)
        self.export=_ultra_button('خروجی','export','cta')
        self.export.clicked.connect(self.choose_output);line.addWidget(self.export)
        close=_ultra_button('','close',hint='بستن استودیو')
        close.clicked.connect(self.reject);line.addWidget(close)
        root.addWidget(bar)
        self.stage=QtWidgets.QWidget()
        self.stage.setLayoutDirection(QtCore.Qt.LeftToRight)
        root.addWidget(self.stage,1)
        self.plane=_UltraView(self,True)
        self.terrain=_UltraView(self)
        self.plane.setParent(self.stage);self.terrain.setParent(self.stage)
        self.plane.hide()
        self.legend=_UltraLegend()
        self.legend.setParent(self.stage)
        self.legend.picked.connect(self.pick_band)
        self.panel=QtWidgets.QFrame(self.stage)
        self.panel.setLayoutDirection(QtCore.Qt.RightToLeft)
        self.panel.setObjectName('dock')
        panel_wrap=QtWidgets.QVBoxLayout(self.panel)
        panel_wrap.setContentsMargins(13,12,13,13)
        scroll=QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        panel_wrap.addWidget(scroll)
        self.body=QtWidgets.QWidget()
        self.body.setObjectName('dockBody')
        scroll.setWidget(self.body)
        v=QtWidgets.QVBoxLayout(self.body);v.setContentsMargins(5,3,5,4);v.setSpacing(9)
        title=QtWidgets.QHBoxLayout()
        title.addWidget(_ultra_label('نمای زمین','section'));title.addStretch()
        reset=_ultra_button('','home',hint='بازنشانی دوربین و نور')
        reset.clicked.connect(self.reset_camera)
        title.addWidget(reset)
        v.addLayout(title)
        self.filename=_ultra_label('یک فایل ارتفاعی انتخاب کنید','quiet')
        self.filename.setTextFormat(QtCore.Qt.PlainText)
        v.addWidget(self.filename)
        box,self.styles=_ultra_group(['طبیعی','پله‌ای','بافت'],0,self.set_style)
        v.addWidget(box)
        self.image_btn=_ultra_button('تصویر','image',hint='پوشاندن زمین با تصویر RGB محلی و زمین‌مرجع')
        self.image_btn.clicked.connect(self.choose_image)
        v.addWidget(self.image_btn)
        self.texture_info=_ultra_label('GeoTIFF  •  RGB','quiet')
        self.texture_info.setWordWrap(True)
        v.addWidget(self.texture_info)
        self.sliders={};self.values={}
        def divider():
            h=QtWidgets.QFrame();h.setObjectName('hair');h.setFixedHeight(1);v.addWidget(h)
        divider()
        for key,label,mn,mx,scale in (('exaggeration','اغراق ارتفاع',10,80,10),
                                      ('pitch','زاویهٔ دوربین',15,85,1),
                                      ('azimuth','جهت نور',0,359,1),('strength','شدت نور',0,100,100)):
            if key=='azimuth':divider()
            group=QtWidgets.QHBoxLayout()
            group.addWidget(_ultra_label(label))
            group.addStretch()
            self.values[key]=_ultra_label('','reading')
            group.addWidget(self.values[key])
            v.addLayout(group)
            slider=QtWidgets.QSlider(QtCore.Qt.Horizontal)
            slider.setAccessibleName(label)
            slider.setLayoutDirection(QtCore.Qt.LeftToRight)
            slider.setRange(mn,mx);slider.setMinimumHeight(19)
            slider.setValue(round(self.defaults[key]*scale))
            self.sliders[key]=(slider,scale)
            slider.valueChanged.connect(lambda value,k=key,s=scale:self.changed(k,value/s))
            v.addWidget(slider)
        self.height_note=_ultra_label('مقیاس محلی تقریبی  ·  ارتفاع واقعی','quiet')
        v.addWidget(self.height_note)
        self.play=_ultra_button('چرخش خودکار','play')
        self.play.setCheckable(True)
        self.play.toggled.connect(self.orbit)
        v.addWidget(self.play)
        v.addStretch()
        self.collapse=_ultra_button('','sliders',hint='نمایش یا بستن تنظیمات')
        self.collapse.setParent(self.stage)
        self.collapse.setCheckable(True);self.collapse.setChecked(True)
        self.collapse.toggled.connect(self.layout_stage)
        self.statusbar=QtWidgets.QFrame()
        foot=QtWidgets.QHBoxLayout(self.statusbar)
        foot.setContentsMargins(17,6,18,8)
        self.status=_ultra_label('','quiet')
        self.status.setTextFormat(QtCore.Qt.PlainText)
        self.status.setMinimumWidth(1)
        self.status.setSizePolicy(QtWidgets.QSizePolicy.Ignored,QtWidgets.QSizePolicy.Preferred)
        foot.addWidget(self.status,1)
        self.progress=QtWidgets.QProgressBar()
        self.progress.setMaximumWidth(170)
        foot.addWidget(self.progress)
        self.cancel_btn=_ultra_button('لغو')
        self.cancel_btn.clicked.connect(self.cancel_export)
        foot.addWidget(self.cancel_btn)
        self.progress.hide();self.cancel_btn.hide()
        foot.addWidget(_ultra_label('OFFLINE    •    3.7.2','reading'))
        root.addWidget(self.statusbar)
        self.welcome=QtWidgets.QFrame(self.stage)
        self.welcome.setObjectName('dock')
        welcome=QtWidgets.QVBoxLayout(self.welcome)
        welcome.setContentsMargins(34,28,34,28)
        welcome.setSpacing(13)
        symbol=QtWidgets.QLabel()
        symbol.setPixmap(_ultra_icon('open','#81ebcf').pixmap(52,52))
        for item in (symbol,_ultra_label('نمای سه‌بعدی زمین','headline'),
                     _ultra_label('یک مدل ارتفاعی محلی باز کنید. سپس می‌توانید تصویر زمین‌مرجع را روی آن قرار دهید.','quiet')):
            item.setWordWrap(True)
            item.setAlignment(QtCore.Qt.AlignCenter)
            welcome.addWidget(item)
        self.start_btn=_ultra_button('انتخاب فایل ارتفاعی  ·  GeoTIFF','open','cta')
        self.start_btn.clicked.connect(self.choose_dem)
        welcome.addWidget(self.start_btn)
        self.stage.installEventFilter(self)
        self.update_readings()
        self.refresh()
        if overview is not None:
            self.load('terrain',_ultra_elevations,overview[0],overview[1],name or 'DEM')


    def eventFilter(self,obj,event):
        if obj is getattr(self,'stage',None) and event.type()==QtCore.QEvent.Resize:
            self.layout_stage()
        return super().eventFilter(obj,event)

    def layout_stage(self,*_):
        w,h=self.stage.width(),self.stage.height()
        if w<200 or h<140:return
        loaded=self.source is not None
        self.welcome.setVisible(not loaded)
        self.welcome.setGeometry((w-412)//2,(h-272)//2,412,272)
        self.welcome.raise_()
        self.collapse.setVisible(loaded)
        dock=loaded and self.collapse.isChecked()
        slot=283 if dock else 0
        available=w-slot
        self.panel.setVisible(dock)
        self.panel.setGeometry(w-267,15,251,min(h-30,max(460,self.body.sizeHint().height()+30)))
        self.collapse.setGeometry(available-60,78,42,38)
        self.terrain.setVisible(self.mode!=2)
        self.plane.setVisible(self.mode!=0)
        if self.mode==1:
            cut=int(available*.42)
            self.plane.setGeometry(0,0,cut-1,h)
            self.terrain.setGeometry(cut+1,0,available-cut-1,h)
        else:
            (self.plane if self.mode==2 else self.terrain).setGeometry(0,0,available,h)
        lw=min(590,available-34)
        self.legend.setGeometry((available-lw)//2,h-104,lw,92)
        self.legend.raise_()
        self.collapse.raise_()
        self.settle.start()

    def guide(self):
        return ('کشیدن برای جابه‌جایی   ·   چرخ ماوس برای زوم   ·   انتخاب پله با کلیک'
                if self.mode==2 else 'کشیدن برای چرخش   ·   راست‌کلیک و کشیدن برای جابه‌جایی   ·   چرخ ماوس برای زوم')

    def refresh(self):
        loaded=self.source is not None
        idle=not (self.job or self.writer or self.closing)
        self.open_btn.setEnabled(idle)
        self.start_btn.setEnabled(idle)
        self.start_btn.setText('آماده‌سازی نمایش…' if self.job else 'انتخاب فایل ارتفاعی  ·  GeoTIFF')
        self.image_btn.setEnabled(idle and loaded)
        self.styles.button(2).setEnabled(loaded and self.source['texture'] is not None)
        self.export.setEnabled(idle and self.scene is not None and self.mode!=2)
        self.play.setEnabled(loaded and self.mode!=2 and not self.writer)
        for slider,scale in self.sliders.values():slider.setEnabled(loaded and self.mode!=2)
        self.legend.setVisible(loaded)
        self.legend.setEnabled(idle)
        self.styles.button(0).parentWidget().setEnabled(loaded and idle)
        self.views.button(0).parentWidget().setEnabled(loaded and not self.writer)
        if not loaded and not self.job:self.status.setText('از دکمهٔ «زمین» یک مدل ارتفاعی محلی باز کنید.')
        self.layout_stage()

    def set_mode(self,index):
        if self.views.checkedId()!=index:self.views.button(index).setChecked(True)
        self.mode=index
        if index==2:
            self.play.setChecked(False)
            self.pending=None
        self.refresh()
        if self.scene is not None:
            self.status.setText(self.guide())
            self.request_frame('motion')

    def update_readings(self):
        for key,(slider,scale) in self.sliders.items():
            value=self.goal[key]
            with QtCore.QSignalBlocker(slider):slider.setValue(round(value*scale))
            label=(f'{value:.1f}×' if key=='exaggeration' else
                   f'{value:.0%}' if key=='strength' else f'{value:.0f}°')
            self.values[key].setText(label)
        self.height_note.setText('مقیاس محلی تقریبی  ·  بدون اغراق' if self.goal['exaggeration']==1
                                 else 'فقط نمایش  ·  ارتفاع اغراق‌شده')

    def changed(self,key,value):
        self.goal[key]=float(value)
        if key in ('exaggeration','azimuth','strength'):
            # Keep lighting edits discrete to reuse the hillshade during movement.
            self.camera[key]=self.goal[key]
        self.update_readings()
        self.animate()

    def zoom(self,factor,u=0.,v=0.):
        old=self.goal['zoom']
        target=max(.35,min(12.,old*factor))
        for key,point in (('x',u),('y',v)):
            self.goal[key]=max(-2.,min(2.,point+(self.goal[key]-point)*target/old))
        self.goal['zoom']=target
        self.animate()

    def reset_camera(self):
        self.play.setChecked(False)
        self.goal=self.defaults.copy()
        self.camera['yaw']=self.goal['yaw']+(self.camera['yaw']-self.goal['yaw']+180)%360-180
        for key in ('exaggeration','azimuth','strength'):self.camera[key]=self.goal[key]
        self.update_readings()
        self.animate()

    def orbit(self,playing):
        self.play.setText('توقف چرخش' if playing else 'چرخش خودکار')
        self.play.setIcon(_ultra_icon('pause' if playing else 'play'))
        self.animate()

    def animate(self):
        if not self.clock.isActive() and not self.closing:
            self.last_tick=_ultra_time.monotonic()
            self.clock.start()
        self.settle.stop()

    def tick(self):
        now=_ultra_time.monotonic()
        dt=min(.085,now-self.last_tick)
        self.last_tick=now
        running=self.play.isChecked()
        if running:self.goal['yaw']+=dt*12.
        ease=1-math.exp(-dt*19.)
        for key,target in self.goal.items():
            delta=target-self.camera[key]
            if abs(delta) < (.03 if key in ('yaw','pitch') else .00025):
                self.camera[key]=target
            else:
                self.camera[key]+=ease*delta
                running=True
        self.update_readings()
        self.request_frame('motion' if running else 'still')
        if not running:self.clock.stop()

    def request_frame(self,quality):
        if not self.scene or self.closing:return
        self.plane.update()
        if self.mode==2:return
        # One running job plus one replaceable request. Stale datasets cannot win.
        self.pending=quality
        if self.renderer:return
        w,h=self.terrain.width(),self.terrain.height()
        if min(w,h)<10:return
        factor=min(self.devicePixelRatioF(),1920/max(w,h),math.sqrt(2200000/(w*h)))
        if quality=='motion':factor=min(1.,factor)
        self.pending=None
        job=_UltraJob(self,ultra_render,self.scene,max(1,round(w*factor)),max(1,round(h*factor)),
                      dict(self.camera),quality)
        job.serial=self.serial
        self.renderer=job
        job.finished.connect(self.frame_done)
        job.start()

    @QtCore.Slot()
    def frame_done(self):
        job=self.renderer
        self.renderer=None
        if job.serial==self.serial and not self.closing:
            if job.error:
                self.status.setText('خطای ترسیم  ·  '+job.error)
                if self.play.isChecked():self.play.setChecked(False)
            elif job.value is not None:
                self.terrain.image=job.value
                self.terrain.frame_camera=job.args[-2]
                self.terrain.update()
                self.frameShown.emit(job.args[-1])
        job.deleteLater()
        if self.closing:self.finish_close()
        elif self.pending:self.request_frame(self.pending)

    def choose_dem(self):
        path,_=QtWidgets.QFileDialog.getOpenFileName(self,'مدل ارتفاعی تک‌باند', '', 'GeoTIFF (*.tif *.tiff)')
        if path:self.load_path(path)

    def load_path(self,path):
        from osgeo import gdal
        try:
            ds=gdal.OpenEx(_ultra_file(path),gdal.OF_RASTER|gdal.OF_READONLY,allowed_drivers=['GTiff'])
            if not ds or ds.RasterCount!=1:raise ValueError('یک GeoTIFF ارتفاعی تک‌باند انتخاب کنید.')
            epsg=None
            if not ds.GetProjection():
                epsg,ok=QtWidgets.QInputDialog.getInt(self,'مختصات زمین','کد EPSG واقعی فایل',4326,1,999999)
                if not ok:return
            ds=None
            self.load('terrain',_ultra_read,path,epsg)
        except Exception as exc:QtWidgets.QMessageBox.warning(self,'زمین',str(exc))

    def choose_image(self):
        path,_=QtWidgets.QFileDialog.getOpenFileName(self,'تصویر زمین‌مرجع  ·  RGB', '', 'GeoTIFF (*.tif *.tiff)')
        if path:self.load('texture',_ultra_imagery,path,self.source)

    def load(self,kind,operation,*args):
        if self.job or self.writer or self.closing:return
        self.play.setChecked(False)
        self.status.setText('آماده‌سازی نمایش…')
        self.job=_UltraJob(self,operation,*args)
        self.job.kind=kind
        self.job.finished.connect(self.loaded)
        self.refresh()
        self.job.start()

    @QtCore.Slot()
    def loaded(self):
        job=self.job
        self.job=None
        job.deleteLater()
        if self.closing:
            self.finish_close()
            return
        if job.error:
            self.refresh()
            self.status.setText(job.error)
            QtWidgets.QMessageBox.warning(self,'استودیو زمین',job.error)
            return
        if job.kind in ('texture','terrain'):
            self.source=job.value
            self.style_id=2 if job.kind=='texture' else 0
            if job.kind=='terrain':
                self.camera=self.defaults.copy()
                self.goal=self.camera.copy()
                self.texture_info.setText('GeoTIFF  •  RGB')
                self.texture_info.setToolTip('تصویر محلی هم‌پوشان با زمین')
                self.update_readings()
            else:
                fraction=self.source['coverage']
                self.texture_info.setText(f'پوشش  \u200e{fraction:.1%}\u200f' + ('  ·  بقیه با رنگ زمین' if fraction<1 else ''))
                self.texture_info.setToolTip(self.source['photo_name'])
            name=self.source['name']
            self.filename.setText(self.fontMetrics().elidedText(name,QtCore.Qt.ElideMiddle,200))
            self.filename.setToolTip(name)
            self.set_style(self.style_id)
            return
        self.scene,self.plane.image=job.value
        self.serial+=1
        self.pending=None
        self.terrain.image=None
        self.terrain.update()
        self.refresh()
        self.status.setText(self.guide() if self.selected<0 else
                            'پلهٔ انتخابی با رنگ طلایی روشن شده است. برای برداشتن انتخاب دوباره کلیک کنید.')
        self.request_frame('still')
        self.sceneReady.emit()

    def set_style(self,index):
        if not self.source or self.job or self.writer:return
        if index==2 and self.source['texture'] is None:return
        self.style_id=index
        self.selected=-1
        self.styles.button(index).setChecked(True)
        self.legend.reset(self.source,index)
        self.load('paint',_ultra_prepare,self.source,index,-1)

    def pick_band(self,index):
        if not self.source or self.job or self.writer:return
        self.selected=self.legend.selected=index
        self.legend.update()
        self.load('paint',_ultra_prepare,self.source,self.style_id,index)

    def choose_output(self):
        self.play.setChecked(False)
        dialog=_UltraSaveDialog(self)
        if dialog.exec()!=QtWidgets.QDialog.Accepted:return
        is_video=dialog.format.currentIndex()==1
        suffix='.avi' if is_video else '.png'
        filename,_=QtWidgets.QFileDialog.getSaveFileName(self,'خروجی سه‌بعدی','Ultra-Terrain'+suffix,
                            'Motion JPEG (*.avi)' if is_video else 'PNG (*.png)')
        if not filename:return
        if not filename.lower().endswith(suffix):
            filename+=suffix
            if _UltraPath(filename).exists() and QtWidgets.QMessageBox.question(self,'خروجی','فایل موجود جایگزین شود؟')!=QtWidgets.QMessageBox.Yes:
                return
        frames=dialog.duration.currentData()*24 if is_video else 1
        self.start_export(filename,*dialog.size_box.currentData(),frames,24,dialog.sweep.currentData() if is_video else 0)

    def start_export(self,path,width,height,frames,fps,sweep):
        if self.writer or self.closing or self.job or not self.scene:return
        self.play.setChecked(False)
        self.writer=UltraExport(self.scene,dict(self.camera),str(path),width,height,frames,fps,sweep,self)
        self.writer.progress.connect(self.export_progress)
        self.writer.succeeded.connect(self.export_ok)
        self.writer.failed.connect(self.export_error)
        self.writer.cancelled.connect(self.export_cancelled)
        self.writer.finished.connect(self.export_finished)
        self.progress.setRange(0,frames);self.progress.setValue(0)
        self.progress.show();self.cancel_btn.show();self.cancel_btn.setEnabled(True)
        self.status.setText('در حال ساخت خروجی سه‌بعدی…')
        self.refresh()
        self.writer.start()

    def cancel_export(self):
        if self.writer:
            self.cancel_btn.setEnabled(False)
            self.writer.requestInterruption()

    @QtCore.Slot(int,int)
    def export_progress(self,i,n):
        self.progress.setValue(i)

    @QtCore.Slot(str)
    def export_ok(self,path):
        self.status.setText('ذخیره شد  ·  '+path)
        self.status.setToolTip(path)

    @QtCore.Slot(str)
    def export_error(self,error):
        self.status.setText('خطای ذخیره  ·  '+error)
        if not self.closing:QtWidgets.QMessageBox.warning(self,'خروجی',error)

    @QtCore.Slot()
    def export_cancelled(self):
        self.status.setText('ساخت خروجی لغو شد.')

    @QtCore.Slot()
    def export_finished(self):
        self.writer.deleteLater()
        self.writer=None
        self.progress.hide();self.cancel_btn.hide()
        if self.closing:self.finish_close()
        else:self.refresh()

    def finish_close(self):
        if not (self.job or self.renderer or self.writer):
            super().reject()

    def reject(self):
        self.closing=True
        self.settle.stop();self.clock.stop()
        self.pending=None
        self.cancel_export()
        self.setEnabled(False)
        self.status.setText('پایان کارهای پس‌زمینه…')
        self.finish_close()

    def closeEvent(self,event):
        self.reject()
        if self.job or self.renderer or self.writer:event.ignore()
        else:event.accept()

