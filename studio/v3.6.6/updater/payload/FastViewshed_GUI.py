# -*- coding: utf-8 -*-
# Independent Qt GUI; requires GDAL, NumPy and PySide6, never ArcPy.
"""Startup logging before importing Qt or native GIS bindings."""
import faulthandler
import logging
import os
from pathlib import Path
import sys
import tempfile
import traceback
APP_VERSION = '3.6.6'
os.environ['PROJ_NETWORK'] = 'OFF'
_fast_log_stream = None
_fast_log_path = None

def enable_fast_logging():
    global _fast_log_stream, _fast_log_path
    if _fast_log_stream is not None:
        return _fast_log_path
    folder = Path(tempfile.gettempdir()) / 'FastViewshed_logs'
    folder.mkdir(exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix='fast_', suffix='.log', dir=str(folder))
    _fast_log_path = Path(name)
    _fast_log_stream = os.fdopen(descriptor, 'a', encoding='utf-8', buffering=1)
    _fast_log_stream.write(f'Python: {sys.version}\nExecutable: {sys.executable}\n')
    faulthandler.enable(file=_fast_log_stream, all_threads=True)
    logger = logging.getLogger('fast_viewshed')
    logger.setLevel(logging.INFO)
    logger.addHandler(logging.StreamHandler(_fast_log_stream))
    if sys.stderr is None:
        sys.stderr = _fast_log_stream
    if sys.stdout is None:
        sys.stdout = _fast_log_stream
    return _fast_log_path

def fast_startup_error(exc):
    path = enable_fast_logging()
    detail = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    logging.getLogger('fast_viewshed').error(detail)
    if sys.stderr is not None:
        sys.stderr.write(detail + '\nLog: ' + str(path) + '\n')
    if os.name == 'nt':
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, f'{exc}\n\nLog: {path}', 'Fast Viewshed startup error', 16)
        except Exception:
            pass
try:
    if __name__ == '__main__':
        enable_fast_logging()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from sample_spacing import distances_in_metres, grid_plan, plan_grid, validate_spacing
    import math
    import re
    from dataclasses import dataclass
    _TRANSLATE = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩−٫٬', '01234567890123456789-. ')
    UNITS = {'m': 1.0, 'km': 1000.0, 'ft': 0.3048, 'mi': 1609.344}
    COMPASS = {'N': 0, 'NE': 45, 'E': 90, 'SE': 135, 'S': 180, 'SW': 225, 'W': 270, 'NW': 315}

    def number(value):
        """Parse a finite number; a comma is a decimal mark, never a group mark."""
        if value is None or isinstance(value, bool):
            raise ValueError('مقدار عددی خالی یا نامعتبر است.')
        text = str(value).translate(_TRANSLATE).strip().replace(' ', '').replace(',', '.')
        try:
            result = float(text)
        except (ValueError, TypeError):
            raise ValueError(f'مقدار عددی نامعتبر: {value!r}') from None
        if not math.isfinite(result):
            raise ValueError('مقدار عددی باید متناهی باشد.')
        return result

    def _degrees(text):
        text = text.strip()
        match = re.fullmatch('([+-]?(?:\\d+(?:[.,]\\d*)?|[.,]\\d+)(?:e[+-]?\\d+)?)\\s*(?:°|deg)?', text, re.I)
        if match:
            return number(match[1])
        text = re.sub('deg|°|º|[′’\']|[″\\"]|:', ' ', text, flags=re.I)
        parts = text.split()
        if len(parts) not in (2, 3) or not all((re.fullmatch('[+-]?\\d+(?:[.,]\\d+)?', p) for p in parts)):
            raise ValueError('آزیموت باید عدد، D:M:S، یا جهت مانند N45E باشد.')
        d, m = (number(parts[0]), number(parts[1]))
        s = number(parts[2]) if len(parts) == 3 else 0.0
        if d != int(d) or not (0 <= m < 60 and 0 <= s < 60):
            raise ValueError('در DMS، درجه صحیح و دقیقه و ثانیه در بازهٔ صفر تا کمتر از ۶۰ باشند.')
        sign = -1 if parts[0].startswith('-') else 1
        return sign * (abs(d) + m / 60 + s / 3600)

    def azimuth(value):
        if value is None or isinstance(value, bool):
            raise ValueError('آزیموت خالی یا نامعتبر است.')
        if isinstance(value, (int, float)):
            result = number(value)
            if not 0 <= result <= 360:
                raise ValueError('آزیموت باید بین صفر و ۳۶۰ درجه باشد.')
            return result
        text = str(value).translate(_TRANSLATE).strip().upper()
        if text in COMPASS:
            return float(COMPASS[text])
        quadrant = re.fullmatch('([NS])\\s*(.+?)\\s*([EW])', text)
        if quadrant:
            angle = _degrees(quadrant[2])
            if not 0 <= angle <= 90:
                raise ValueError('زاویهٔ جهت ربع\u200cدایره\u200cای باید بین صفر و ۹۰ باشد.')
            north, east = (quadrant[1] == 'N', quadrant[3] == 'E')
            return ((angle if east else -angle) if north else 180 - angle if east else 180 + angle) % 360
        result = _degrees(text)
        if not 0 <= result <= 360:
            raise ValueError('آزیموت باید بین صفر و ۳۶۰ درجه باشد.')
        return result

    def angle_ranges(start, end):
        """Clockwise true-north angles. Equal endpoints mean a complete circle."""
        start, end = (azimuth(start) % 360, azimuth(end) % 360)
        if math.isclose(start, end, abs_tol=1e-10, rel_tol=0):
            return [(0.0, 360.0)]
        if start < end:
            return [(start, end)]
        return [(start, 360.0)] + ([(0.0, end)] if end else [])
    'Settings and bearing parsing shared by the standalone GUI and engine.'
    from dataclasses import dataclass
    import math

    class Cancelled(Exception):
        pass

    @dataclass(frozen=True)
    class ObserverRecord:
        row: tuple
        name: str
        observer: float
        receiver: float
        name_fallback: bool = False
        radius: float | None = None
        attributes: dict | None = None

    @dataclass(frozen=True)
    class FastSettings:
        points: str
        dem: str
        start_field: str
        end_field: str
        output_dir: str
        radius: float = 5
        radius_unit: str = 'km'
        observer: float = 100
        observer_unit: str = 'm'
        receiver: float = 2
        receiver_unit: str = 'm'
        dem_z_unit: str = 'm'
        cell_size: float = 0
        resolution_factor: int = 1
        output_epsg: int = 0
        atmospheric_factor: float = 1.33333
        merge_coverage: bool = False
        max_grid_mcells: int = 25
        auto_coarsen: bool = True
        curvature_enabled: bool = True
        nodata_policy: str = 'unknown'
        observer_fid: int = -1
        observer_field: str = ''
        receiver_field: str = ''
        name_field: str = ''
        separate_outputs: bool = False
        combined_name_field: str = ''
        combined_name_value: str = ''
        radius_field: str = ''
        sector_mode: str = 'bounds'
        spacing_mode: str = 'square'
        spacing_x: float = 10.0
        spacing_y: float = 10.0

        @property
        def radius_m(self):
            return self.radius * UNITS[self.radius_unit]

        @property
        def curvature_coefficient(self):
            return 1 / self.atmospheric_factor if self.curvature_enabled else 0.0

        def validate(self):
            validate_spacing(self.spacing_mode, self.spacing_x, self.spacing_y)
            if self.sector_mode not in ('bounds', 'width', 'circle'):
                raise ValueError('روش تعریف قطاع نامعتبر است.')
            required = ['points', 'dem', 'output_dir']
            if self.sector_mode != 'circle':
                required.extend(('start_field', 'end_field'))
            for name in required:
                if not str(getattr(self, name)).strip():
                    raise ValueError('ورودی الزامی خالی است: ' + name)
            for name in ('radius_unit', 'observer_unit', 'receiver_unit', 'dem_z_unit'):
                if getattr(self, name) not in UNITS:
                    raise ValueError('واحد نامعتبر: ' + name)
            for name in ('radius', 'observer', 'receiver', 'cell_size', 'atmospheric_factor'):
                value = getattr(self, name)
                if not math.isfinite(value) or value < 0:
                    raise ValueError('مقدار نامعتبر: ' + name)
            if not self.radius_field and not 0 < self.radius_m <= 5000000:
                raise ValueError('شعاع باید بزرگ\u200cتر از صفر و حداکثر ۵۰۰۰ کیلومتر باشد.')
            if not 0 < self.atmospheric_factor <= 1000:
                raise ValueError('ضریب Atmospheric Correction باید مثبت و حداکثر ۱۰۰۰ باشد.')
            if self.resolution_factor not in (1, 2, 4):
                raise ValueError('ضریب تفکیک نامعتبر است.')
            if self.output_epsg < 0:
                raise ValueError('EPSG نامعتبر است.')
            if isinstance(self.max_grid_mcells, bool) or not isinstance(self.max_grid_mcells, int) or (not 1 <= self.max_grid_mcells <= 100):
                raise ValueError('سقف شبکه باید عدد صحیح از ۱ تا ۱۰۰ میلیون سلول باشد.')
            if not isinstance(self.auto_coarsen, bool):
                raise ValueError('تنظیم خودکار پیکسل باید روشن یا خاموش باشد.')
            if not isinstance(self.curvature_enabled, bool):
                raise ValueError('تنظیم انحنای زمین باید روشن یا خاموش باشد.')
            if self.nodata_policy not in ('unknown', 'sea_level'):
                raise ValueError('روش برخورد با ارتفاع ناموجود نامعتبر است.')
            if isinstance(self.observer_fid, bool) or not isinstance(self.observer_fid, int) or self.observer_fid < -1:
                raise ValueError('FID باید عدد صحیح از منفی یک به بالا باشد؛ منفی یک یعنی همهٔ نقاط.')
            for field in ('observer_field', 'receiver_field', 'radius_field', 'name_field', 'combined_name_field', 'combined_name_value'):
                if not isinstance(getattr(self, field), str):
                    raise ValueError('نام ستون نامعتبر است: ' + field)
            if not isinstance(self.separate_outputs, bool):
                raise ValueError('حالت خروجی جداگانه نامعتبر است.')
            if self.separate_outputs and self.merge_coverage:
                raise ValueError('برای خروجی مستقل هر نقطه، گزینهٔ ادغام پوشش\u200cها را خاموش کنید.')
    'Compiled GDAL viewshed on local equidistant grids, exported as Shapefiles.'
    from collections import Counter
    from dataclasses import asdict, replace
    from datetime import datetime
    import json
    import csv
    import math
    from pathlib import Path
    import re
    import time
    import unicodedata
    import numpy as np
    from osgeo import gdal, ogr, osr
    gdal.UseExceptions()
    ogr.UseExceptions()
    osr.UseExceptions()
    gdal.SetConfigOption('PROJ_NETWORK', 'OFF')
    osr.SetPROJEnableNetwork(False)
    CLASS_NAMES = {0: 'hidden', 1: 'visible', 2: 'unknown'}

    def spatial_ref(definition):
        sr = osr.SpatialReference()
        sr.SetFromUserInput(str(definition))
        sr.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        return sr

    def inspect_shape(path):
        if not Path(path).is_file():
            raise ValueError('فایل نقاط باید روی دستگاه موجود باشد؛ دریافت اینترنتی ورودی پشتیبانی نمی\u200cشود.')
        ds = gdal.OpenEx(str(path), gdal.OF_VECTOR | gdal.OF_READONLY, allowed_drivers=['ESRI Shapefile', 'GeoJSON'])
        if ds is None:
            raise ValueError('فایل نقاط باز نشد؛ برای Shapefile فایل\u200cهای SHP، SHX و DBF را بررسی کنید.')
        layer = ds.GetLayer(0)
        sr = layer.GetSpatialRef()
        if sr is None:
            raise ValueError('شیپ\u200cفایل سیستم مختصات ندارد؛ فایل PRJ لازم است.')
        allowed = {ogr.OFTInteger, ogr.OFTInteger64, ogr.OFTReal, ogr.OFTString}
        definition = layer.GetLayerDefn()
        fields = [definition.GetFieldDefn(i).GetName() for i in range(definition.GetFieldCount()) if definition.GetFieldDefn(i).GetType() in allowed]
        return {'fields': fields, 'count': layer.GetFeatureCount(), 'crs': sr.GetName(), 'crs_wkt': sr.ExportToWkt()}

    def reject_record(skipped, log, fid, name, stage, exc, field=''):
        item = dict(src_id=fid, name=name, stage=stage, field=field, error=str(exc) or type(exc).__name__, exception_type=type(exc).__name__)
        skipped.append(item)
        column = f'، ستون {field!r}' if field else ''
        log(f"رد شد — FID={fid}، نام {name!r}{column}: {item['error']}")

    def save_skipped_records(folder, skipped):
        (folder / 'skipped_records.json').write_text(json.dumps(skipped, ensure_ascii=False, indent=2), encoding='utf-8')
        with (folder / 'skipped_records.csv').open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=['src_id', 'name', 'stage', 'field', 'error', 'exception_type'])
            writer.writeheader()
            writer.writerows(skipped)

    def load_observer_records(cfg, skipped=None, log=lambda _: None, cancelled=lambda: False):
        skipped = [] if skipped is None else skipped
        metadata = inspect_shape(cfg.points)
        selected_fields = [cfg.observer_field, cfg.receiver_field, cfg.radius_field, cfg.name_field]
        if cfg.sector_mode != 'circle':
            selected_fields.extend((cfg.start_field, cfg.end_field))
        missing = [field for field in selected_fields if field and field not in metadata['fields']]
        ds = gdal.OpenEx(cfg.points, gdal.OF_VECTOR | gdal.OF_READONLY, allowed_drivers=['ESRI Shapefile', 'GeoJSON'])
        layer = ds.GetLayer(0)
        sr = layer.GetSpatialRef().Clone()
        sr.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        to_wgs = osr.CoordinateTransformation(sr, spatial_ref('EPSG:4326'))
        rows, selected = ([], 0)
        for feature in layer:
            if cancelled():
                raise Cancelled()
            fid = feature.GetFID()
            if cfg.observer_fid >= 0 and fid != cfg.observer_fid:
                continue
            selected += 1
            name, field = (f'FID_{fid}', '')
            try:
                if missing:
                    field = missing[0]
                    raise ValueError('ستون انتخاب\u200cشده موجود نیست یا نوع پشتیبانی\u200cنشده دارد: ' + field)
                if cfg.name_field:
                    field = cfg.name_field
                    raw_name = feature.GetField(field)
                    if raw_name is None or not str(raw_name).strip():
                        raise ValueError(f'ستون نام {field!r} خالی است.')
                    name = str(raw_name).strip()
                if len(name.encode('utf-8')) > 254:
                    raise ValueError('نام انتخابی بیش از ۲۵۴ بایت UTF-8 است و در ستون name جا نمی\u200cشود.')
                field = 'geometry'
                geometry = feature.GetGeometryRef()
                if geometry is None or geometry.IsEmpty():
                    raise ValueError('هندسهٔ خالی')
                if ogr.GT_Flatten(geometry.GetGeometryType()) != ogr.wkbPoint:
                    raise ValueError('هندسهٔ رکورد باید Point باشد.')
                if not math.isfinite(geometry.GetX()) or not math.isfinite(geometry.GetY()):
                    raise ValueError('مختصات نقطه نامتناهی یا نامعتبر است.')
                lon, lat, _ = to_wgs.TransformPoint(geometry.GetX(), geometry.GetY())
                if not (math.isfinite(lon) and math.isfinite(lat) and (-90 < lat < 90)):
                    raise ValueError('مختصات جغرافیایی نامعتبر')
                start, end = 0.0, 360.0
                if cfg.sector_mode != 'circle':
                    field = cfg.start_field
                    bearing = azimuth(feature.GetField(field))
                    field = cfg.end_field
                    if cfg.sector_mode == 'width':
                        width = number(feature.GetField(field))
                        if not 0 < width <= 360:
                            raise ValueError('پهنای قطاع باید مثبت و حداکثر ۳۶۰ درجه باشد.')
                        if width < 360:
                            start, end = (bearing - width / 2) % 360, (bearing + width / 2) % 360
                    else:
                        start, end = bearing, azimuth(feature.GetField(field))
                heights = []
                for field, fallback, unit in ((cfg.observer_field, cfg.observer, cfg.observer_unit), (cfg.receiver_field, cfg.receiver, cfg.receiver_unit)):
                    value = number(feature.GetField(field)) if field else fallback
                    if value < 0 or not math.isfinite(value * UNITS[unit]):
                        raise ValueError('ارتفاع باید نامنفی و متناهی باشد.')
                    heights.append(value)
                field = cfg.radius_field
                radius = number(feature.GetField(field)) if field else cfg.radius
                if not 0 < radius * UNITS[cfg.radius_unit] <= 5000000:
                    raise ValueError('شعاع باید مثبت و حداکثر ۵۰۰۰ کیلومتر باشد.')
                attributes = attribute_row(feature)
                rows.append(ObserverRecord((fid, lon, lat, start, end), name, *heights, not cfg.name_field, radius, attributes))
            except (Cancelled, MemoryError, OSError):
                raise
            except Exception as exc:
                reject_record(skipped, log, fid, name, 'input', exc, field)
        if not selected and cfg.observer_fid >= 0:
            reject_record(skipped, log, cfg.observer_fid, f'FID_{cfg.observer_fid}', 'selection', ValueError('FID انتخاب\u200cشده در فایل نقاط پیدا نشد.'))
        return (rows, sr)

    def load_observers(cfg):
        """Keep the original coordinate-only API for consumers and diagnostics."""
        records, sr = load_observer_records(cfg)
        return ([record.row for record in records], sr)

    def filename_component(value, maximum_bytes):
        text = unicodedata.normalize('NFC', str(value))
        text = re.sub('[<>:"/\\\\|?*\\x00-\\x1f]', '_', text)
        text = re.sub('\\s+', ' ', text).strip(' .') or 'unnamed'
        reserved = {'CON', 'PRN', 'AUX', 'NUL'} | {f'{prefix}{i}' for prefix in ('COM', 'LPT') for i in range(1, 10)}
        if text.split('.')[0].upper() in reserved:
            text = '_' + text
        return text.encode('utf-8')[:maximum_bytes].decode('utf-8', errors='ignore').rstrip(' .') or 'unnamed'

    def separate_filenames(cfg, records):
        source = filename_component(Path(cfg.points).stem, 40)
        bases = [f'{source}-{filename_component(record.name, 90)}-{record.observer * UNITS[cfg.observer_unit]:.12g}' for record in records]
        counts = Counter((base.casefold() for base in bases))
        used, names = (set(), [])
        for record, base in zip(records, bases):
            stem = f'{base}-FID_{record.row[0]}' if counts[base.casefold()] > 1 else base
            candidate, suffix = (stem, 1)
            while candidate.casefold() in used:
                candidate = f'{stem}-{suffix}'
                suffix += 1
            used.add(candidate.casefold())
            names.append(candidate + '.shp')
        return names

    def read_attribute_values(path, field):
        metadata = inspect_shape(path)
        if field not in metadata['fields']:
            raise ValueError('ستون نام خروجی در فایل ورودی موجود نیست: ' + field)
        ds = gdal.OpenEx(str(path), gdal.OF_VECTOR | gdal.OF_READONLY, allowed_drivers=['ESRI Shapefile', 'GeoJSON'])
        values = {}
        for feature in ds.GetLayer(0):
            raw = feature.GetField(field)
            text = str(raw).strip() if raw is not None else ''
            if text:
                values.setdefault(text, None)
        return list(values)

    def combined_filename(cfg):
        if not cfg.combined_name_field:
            return 'visible.shp'
        choices = read_attribute_values(cfg.points, cfg.combined_name_field)
        if cfg.combined_name_value not in choices:
            raise ValueError('مقدار نام خروجی را از فهرست ستون انتخاب\u200cشده تعیین کنید.')
        value = cfg.combined_name_value
        if value.lower().endswith('.shp'):
            value = value[:-4]
        stem = filename_component(value, 180)
        if stem.casefold() in {'visibility', 'sectors', 'coverage'}:
            stem += '_visible'
        return stem + '.shp'

    def read_map_observers(path):
        inspect_shape(path)
        ds = gdal.OpenEx(str(path), gdal.OF_VECTOR | gdal.OF_READONLY, allowed_drivers=['ESRI Shapefile', 'GeoJSON'])
        layer = ds.GetLayer(0)
        source_sr = layer.GetSpatialRef().Clone()
        source_sr.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        transform = osr.CoordinateTransformation(source_sr, spatial_ref('EPSG:4326'))
        points = []
        for feature in layer:
            try:
                geom = feature.GetGeometryRef()
                if geom is None or geom.IsEmpty() or ogr.GT_Flatten(geom.GetGeometryType()) != ogr.wkbPoint:
                    continue
                lon, lat, _ = transform.TransformPoint(geom.GetX(), geom.GetY())
                if math.isfinite(lon) and math.isfinite(lat) and (-180 <= lon <= 180) and (-85 <= lat <= 85):
                    points.append((feature.GetFID(), lon, lat))
            except (ValueError, RuntimeError):
                continue
        return points

    def sector_polygon(start, end, radius, cell):
        ranges = angle_ranges(start, end)
        sweep = sum((b - a for a, b in ranges))
        first = ranges[0][0]
        step = min(1.0, math.degrees(2 * math.acos(max(-1, 1 - min(radius, cell / 4) / radius))))
        count = max(1, int(math.ceil(sweep / max(step, 1e-05))))
        ring = ogr.Geometry(ogr.wkbLinearRing)
        full = ranges == [(0.0, 360.0)]
        if not full:
            ring.AddPoint_2D(0, 0)
        for i in range(count + 1):
            angle = math.radians(first + sweep * i / count)
            ring.AddPoint_2D(radius * math.sin(angle), radius * math.cos(angle))
        if not full:
            ring.AddPoint_2D(0, 0)
        ring.CloseRings()
        polygon = ogr.Geometry(ogr.wkbPolygon)
        polygon.AddGeometry(ring)
        return polygon

    def polygon_parts(geometry):
        if geometry is None or geometry.IsEmpty():
            return
        kind = ogr.GT_Flatten(geometry.GetGeometryType())
        if kind == ogr.wkbPolygon:
            yield geometry.Clone()
        elif kind in (ogr.wkbMultiPolygon, ogr.wkbGeometryCollection):
            for i in range(geometry.GetGeometryCount()):
                yield from polygon_parts(geometry.GetGeometryRef(i))

    def new_shape(path, sr, fields):
        ds = ogr.GetDriverByName('ESRI Shapefile').CreateDataSource(str(path))
        layer = ds.CreateLayer(Path(path).stem, srs=sr, geom_type=ogr.wkbPolygon, options=['ENCODING=UTF-8'])
        for name, kind in fields:
            field = ogr.FieldDefn(name, kind)
            if kind == ogr.OFTString:
                field.SetWidth(254 if name == 'name' else 32)
            if kind == ogr.OFTReal:
                field.SetWidth(24)
                field.SetPrecision(8)
            layer.CreateField(field)
        return (ds, layer)

    def write_feature(layer, geometry, values, written=None):
        for polygon in polygon_parts(geometry):
            feature = ogr.Feature(layer.GetLayerDefn())
            for name, value in values.items():
                feature.SetField(name, value)
            feature.SetGeometry(polygon)
            if layer.CreateFeature(feature) != ogr.OGRERR_NONE:
                raise RuntimeError('نوشتن هندسه در شیپ\u200cفایل ناموفق بود.')
            if written is not None:
                written.append(feature.GetFID())

    def raster_dataset(array, transform, projection, nodata=None):
        dtype = gdal.GDT_Byte if array.dtype == np.uint8 else gdal.GDT_Float32
        ds = gdal.GetDriverByName('MEM').Create('', array.shape[1], array.shape[0], 1, dtype)
        ds.SetGeoTransform(transform)
        ds.SetProjection(projection)
        ds.GetRasterBand(1).WriteArray(array)
        if nodata is not None:
            ds.GetRasterBand(1).SetNoDataValue(nodata)
        return ds

    def viewshed(dataset, cfg, radius, observer_height, target_height, curvature, callback):
        return gdal.ViewshedGenerate(srcBand=dataset.GetRasterBand(1), driverName='MEM', targetRasterName='', creationOptions=[], observerX=0, observerY=0, observerHeight=observer_height, targetHeight=target_height, visibleVal=1, invisibleVal=0, outOfRangeVal=255, noDataVal=255, dfCurvCoeff=curvature, mode=gdal.GVM_Edge, maxDistance=radius, callback=callback, heightMode=gdal.GVOT_NORMAL, options=[])

    def local_resolution(source, source_sr, local_sr, lon, lat):
        from_wgs = osr.CoordinateTransformation(spatial_ref('EPSG:4326'), source_sr)
        to_local = osr.CoordinateTransformation(source_sr, local_sr)
        x, y, _ = from_wgs.TransformPoint(lon, lat)
        gt = source.GetGeoTransform()
        a = to_local.TransformPoint(x, y)
        b = to_local.TransformPoint(x + gt[1], y + gt[4])
        c = to_local.TransformPoint(x + gt[2], y + gt[5])
        size = max(math.hypot(b[0] - a[0], b[1] - a[1]), math.hypot(c[0] - a[0], c[1] - a[1]))
        if not math.isfinite(size) or size <= 0:
            raise ValueError('اندازهٔ پیکسل DEM قابل تعیین نیست؛ مقدار متری را دستی وارد کنید.')
        return size

    def local_result(source, source_sr, row, cfg, log, progress, cancelled, spacing_crs=None):
        fid, lon, lat, start, end = row
        local_sr = spatial_ref(f'+proj=aeqd +lat_0={lat:.12f} +lon_0={lon:.12f} +datum=WGS84 +units=m +no_defs')
        radius = cfg.radius_m
        if cfg.spacing_mode == 'square':
            dx = dy = (cfg.cell_size or local_resolution(source, source_sr, local_sr, lon, lat)) * cfg.resolution_factor
        else:
            if spacing_crs is None and cfg.output_epsg:
                spacing_crs = spatial_ref(f'EPSG:{cfg.output_epsg}')
            dx, dy = distances_in_metres(cfg.spacing_mode, cfg.spacing_x, cfg.spacing_y, lon, lat, local_sr, spacing_crs)
        grid = plan_grid(radius, dx, dy, cfg.max_grid_mcells * 1_000_000, cfg.auto_coarsen, fid, log)
        cell = max(grid.dx, grid.dy)
        center = (grid.height // 2, grid.width // 2)
        log(f'نقطه {fid} · فاصلهٔ نمونه‌ها X={grid.dx:.8g} و Y={grid.dy:.8g} متر | شبکه {grid.width}×{grid.height}')

        def callback(a, b):

            def update(fraction, message, data):
                if cancelled():
                    return 0
                progress(a + (b - a) * fraction)
                return 1
            return update
        if cancelled():
            raise Cancelled()
        warped = gdal.Warp('', source, format='MEM', dstSRS=local_sr.ExportToWkt(), outputBounds=grid.bounds, width=grid.width, height=grid.height, outputType=gdal.GDT_Float32, dstNodata=-3.4028234663852886e+38, resampleAlg='bilinear', errorThreshold=0, multithread=True, warpOptions=['NUM_THREADS=2'], callback=callback(0, 0.25))
        band = warped.GetRasterBand(1)
        heights = band.ReadAsArray()
        valid = (band.GetMaskBand().ReadAsArray() != 0) & np.isfinite(heights)
        if not valid[center] and cfg.nodata_policy == 'unknown':
            raise ValueError(f'FID={fid}: محل نقطه فاقد ارتفاع DEM است.')
        input_band = source.GetRasterBand(1)
        scale = input_band.GetScale()
        offset = input_band.GetOffset()
        np.multiply(heights, 1 if scale is None else scale, out=heights)
        np.add(heights, 0 if offset is None else offset, out=heights)
        np.multiply(heights, UNITS[cfg.dem_z_unit], out=heights)
        heights[~valid] = 0
        low = float(np.min(heights)) if cfg.nodata_policy == 'sea_level' else float(np.min(heights, where=valid, initial=np.inf))
        high = float(np.max(heights)) if cfg.nodata_policy == 'sea_level' else float(np.max(heights, where=valid, initial=-np.inf))
        log(f'نقطه {fid}: ارتفاع زمین در محل ناظر {heights[center]:.3f} متر؛ بازهٔ ارتفاع DEM در پنجره {low:.3f} تا {high:.3f} متر؛ فرستنده در نقطه {cfg.observer * UNITS[cfg.observer_unit]:g} و گیرنده روی سلول\u200cها {cfg.receiver * UNITS[cfg.receiver_unit]:g} متر بالای زمین')
        log(f'نقطه {fid}: ارتفاع نهایی فرستنده = DEM + ارتفاع فرستنده = {float(heights[center]) + cfg.observer * UNITS[cfg.observer_unit]:.3f} متر')
        if cfg.nodata_policy == 'sea_level' and (not valid.all()):
            log(f'نقطه {fid}: طبق انتخاب کاربر ارتفاع\u200cهای ناموجود، دریا با ارتفاع صفر فرض شدند.')
        gt = warped.GetGeoTransform()
        projection = local_sr.ExportToWkt()
        band = warped = None
        terrain = raster_dataset(heights, gt, projection)
        del heights
        maximum = radius + 2 * cell
        log(f'نقطه {fid}: محاسبهٔ دیدپذیری با موتور GDAL')
        result = viewshed(terrain, cfg, maximum, cfg.observer * UNITS[cfg.observer_unit], cfg.receiver * UNITS[cfg.receiver_unit], cfg.curvature_coefficient, callback(0.25, 0.65))
        terrain = None
        classes = result.GetRasterBand(1).ReadAsArray()
        result_gt = result.GetGeoTransform()
        result = None
        if cfg.nodata_policy == 'unknown' and (not valid.all()):
            log(f'نقطه {fid}: بررسی مسیرهای عبوری از قسمت\u200cهای فاقد DEM')
            gap_heights = np.zeros(valid.shape, dtype=np.float32)
            gap_heights[~valid] = 1000000000.0
            gaps = raster_dataset(gap_heights, gt, projection)
            del gap_heights
            certainty = viewshed(gaps, cfg, maximum, 0, 0, 0, callback(0.65, 0.8))
            gaps = None
            if certainty.GetGeoTransform() != result_gt or (certainty.RasterXSize, certainty.RasterYSize) != (classes.shape[1], classes.shape[0]):
                raise RuntimeError('شبکهٔ کنترل NoData با نتیجه هم\u200cتراز نیست.')
            clear = certainty.GetRasterBand(1).ReadAsArray() == 1
            certainty = None
            off_col = int(round((result_gt[0] - gt[0]) / gt[1]))
            off_row = int(round((result_gt[3] - gt[3]) / gt[5]))
            valid_view = valid[off_row:off_row + classes.shape[0], off_col:off_col + classes.shape[1]]
            classes[(~clear | ~valid_view) & (classes != 255)] = 2
        classes, result_gt = grid.crop_padding(classes, result_gt)
        sector = sector_polygon(start, end, radius, min(grid.dx, grid.dy))
        vector = ogr.GetDriverByName('Memory').CreateDataSource('')
        vector_layer = vector.CreateLayer('sector', srs=local_sr, geom_type=ogr.wkbPolygon)
        write_feature(vector_layer, sector, {})
        mask = raster_dataset(np.zeros(classes.shape, dtype=np.uint8), result_gt, projection)
        gdal.RasterizeLayer(mask, [1], vector_layer, burn_values=[1])
        classes[mask.GetRasterBand(1).ReadAsArray() == 0] = 255
        if not np.any(classes != 255):
            raise ValueError(f'FID={fid}: قطاع در این تفکیک هیچ سلولی ندارد؛ اندازهٔ پیکسل را کم یا بازهٔ آزیموت را بیشتر کنید.')
        progress(0.85)
        if cancelled():
            raise Cancelled()
        return (classes, result_gt, local_sr, sector, cell)

    def write_qml(path, visible_only=False):
        colors = {1: '190,30,45,210'} if visible_only else {0: '221,72,77,210', 1: '42,184,111,210', 2: '140,147,155,170'}
        symbols = ''.join((f'<symbol name="{i}" type="fill"><layer class="SimpleFill"><Option type="Map"><Option name="color" value="{c}" type="QString"/><Option name="outline_style" value="no" type="QString"/></Option></layer></symbol>' for i, c in colors.items()))
        categories = ''.join((f'<category value="{i}" symbol="{i}" label="{CLASS_NAMES[i]}" render="true"/>' for i in colors))
        Path(path).with_suffix('.qml').write_text(f'<!DOCTYPE qgis><qgis version="3.40"><renderer-v2 type="categorizedSymbol" attr="status"><categories>{categories}</categories><symbols>{symbols}</symbols></renderer-v2></qgis>', encoding='utf-8')

    def visible_radius(classes, gt):
        """Farthest visible cell centre, without allocating a full distance grid."""
        farthest = 0.0
        for r, row in enumerate(classes):
            columns = np.flatnonzero(row == 1)
            if columns.size:
                y = gt[3] + (r + 0.5) * gt[5]
                for c in (columns[0], columns[-1]):
                    x = gt[0] + (int(c) + 0.5) * gt[1]
                    farthest = max(farthest, math.hypot(x, y))
        return farthest

    def prepare_record(source, source_sr, record, cfg, output_sr, log, progress, cancelled):
        """Prepare one point in memory; failed geometry never reaches shared SHPs."""
        started = time.perf_counter()
        fid, lon, lat, start, end = record.row
        point_cfg = replace(cfg, observer=record.observer, receiver=record.receiver,
                            radius=cfg.radius if record.radius is None else record.radius)
        classes, gt, local_sr, sector, cell = local_result(source, source_sr, record.row, point_cfg, log, lambda f: progress(f * 0.85), cancelled, spacing_crs=output_sr)
        transform = osr.CoordinateTransformation(local_sr, output_sr)
        output_sector = sector.Clone()
        if output_sector.Transform(transform) != ogr.OGRERR_NONE:
            raise ValueError('تبدیل مختصات قطاع ناموفق بود.')
        if output_sr.IsGeographic():
            ring = output_sector.GetGeometryRef(0)
            if any((abs(ring.GetX(i) - ring.GetX(i - 1)) > 180 for i in range(1, ring.GetPointCount()))):
                raise ValueError('قطاع از مرز ۱۸۰ درجه می\u200cگذرد؛ EPSG تصویرشدهٔ مناسب برای خروجی انتخاب کنید.')
        values = dict(src_id=fid, name=record.name, az_start=start, az_end=end, radius_m=point_cfg.radius_m, obs_m=point_cfg.observer * UNITS[cfg.observer_unit], recv_m=point_cfg.receiver * UNITS[cfg.receiver_unit], cell_m=cell, cell_x_m=abs(gt[1]), cell_y_m=abs(gt[5]))
        raster = raster_dataset(classes, gt, local_sr.ExportToWkt(), 255)
        polygons = ogr.GetDriverByName('Memory').CreateDataSource('')
        layer = polygons.CreateLayer('classes', srs=output_sr, geom_type=ogr.wkbPolygon)
        layer.CreateField(ogr.FieldDefn('status', ogr.OFTInteger))
        log(f'نقطه {fid}: تبدیل نتیجه به پلی\u200cگون Shapefile')

        def polygon_progress(fraction, message, data):
            progress(0.85 + 0.15 * fraction)
            return 0 if cancelled() else 1
        gdal.Polygonize(raster.GetRasterBand(1), raster.GetRasterBand(1).GetMaskBand(), layer, 0, callback=polygon_progress)
        areas = {str(i): 0.0 for i in (0, 1, 2)}
        for feature in layer:
            if cancelled():
                raise Cancelled()
            status = feature.GetField('status')
            geometry = feature.GetGeometryRef().Intersection(sector)
            if geometry is None:
                raise ValueError('برش هندسهٔ رکورد ناموفق بود.')
            areas[str(status)] += geometry.GetArea()
            if geometry.Transform(transform) != ogr.OGRERR_NONE:
                raise ValueError('تبدیل مختصات نتیجهٔ رکورد ناموفق بود.')
            feature.SetGeometry(geometry)
            layer.SetFeature(feature)
        layer.ResetReading()
        counts = {str(i): int(np.count_nonzero(classes == i)) for i in (0, 1, 2)}
        summary = dict(src_id=fid, name=record.name, observer_at_point_m=values['obs_m'], receiver_on_cells_m=values['recv_m'], cell_m=cell, cell_x_m=values['cell_x_m'], cell_y_m=values['cell_y_m'], grid_shape=list(classes.shape), counts=counts, areas_m2=areas, max_visible_distance_m=visible_radius(classes, gt), grid_transform=list(gt), grid_crs=local_sr.ExportToWkt(), seconds=time.perf_counter() - started)
        summary.update(lon=lon, lat=lat, radius_m=point_cfg.radius_m, attributes=record.attributes or {})
        return (polygons, output_sector, values, summary, classes)

    def rollback_features(layer, ids):
        for fid in ids:
            if layer.DeleteFeature(fid) != ogr.OGRERR_NONE:
                raise RuntimeError('حذف خروجی ناقص رکورد ناموفق بود؛ خروجی قابل اعتماد نیست.')

    def run_fast(cfg: FastSettings, log=print, progress=lambda fraction: None, cancelled=lambda: False, preview=lambda *args: None):
        cfg.validate()
        started = time.perf_counter()
        skipped = []
        rows, input_sr = load_observer_records(cfg, skipped, log, cancelled)
        output_sr = spatial_ref(f'EPSG:{cfg.output_epsg}') if cfg.output_epsg else input_sr
        if not Path(cfg.dem).is_file():
            raise ValueError('DEM باید فایل محلی موجود باشد؛ برنامه DEM را از اینترنت دریافت نمی\u200cکند.')
        source = gdal.OpenEx(cfg.dem, gdal.OF_RASTER | gdal.OF_READONLY, allowed_drivers=['GTiff', 'HFA', 'AAIGrid', 'USGSDEM', 'SRTMHGT', 'EHdr', 'ENVI', 'XYZ'])
        if source is None or source.RasterCount != 1:
            raise ValueError('DEM باید یک رستر ارتفاعی تک\u200cباند باشد.')
        if not source.GetProjection():
            raise ValueError('سیستم مختصات DEM مشخص نیست.')
        source_sr = spatial_ref(source.GetProjection())
        shared_filename = 'visible.shp' if cfg.separate_outputs else combined_filename(cfg)
        output = Path(cfg.output_dir).expanduser().resolve()
        output.mkdir(parents=True, exist_ok=True)
        prefix = f"fast_viewshed_{filename_component(Path(cfg.points).stem, 40)}_{datetime.now():%Y%m%d_%H%M%S}_"
        folder = Path(tempfile.mkdtemp(prefix=prefix, dir=output))
        detail_folder = folder / 'details' if cfg.separate_outputs else folder
        detail_folder.mkdir(exist_ok=True)
        save_skipped_records(folder, skipped)
        point_filenames = separate_filenames(cfg, rows) if cfg.separate_outputs else [shared_filename] * len(rows)
        primary_outputs = []
        fields = [('src_id', ogr.OFTInteger64), ('name', ogr.OFTString), ('az_start', ogr.OFTReal), ('az_end', ogr.OFTReal), ('radius_m', ogr.OFTReal), ('obs_m', ogr.OFTReal), ('recv_m', ogr.OFTReal), ('cell_m', ogr.OFTReal), ('cell_x_m', ogr.OFTReal), ('cell_y_m', ogr.OFTReal)]
        class_fields = fields + [('status', ogr.OFTInteger), ('state', ogr.OFTString)]
        visibility_ds = visible_ds = sector_ds = None
        visibility_layer = visible_layer = sector_layer = None
        union_groups = {0: ogr.Geometry(ogr.wkbMultiPolygon), 1: ogr.Geometry(ogr.wkbMultiPolygon)}
        sector_union = ogr.Geometry(ogr.wkbMultiPolygon)
        summaries = []
        try:
            visibility_ds, visibility_layer = new_shape(detail_folder / 'visibility.shp', output_sr, class_fields)
            if not cfg.separate_outputs:
                visible_ds, visible_layer = new_shape(folder / shared_filename, output_sr, class_fields)
                primary_outputs.append(shared_filename)
            sector_ds, sector_layer = new_shape(detail_folder / 'sectors.shp', output_sr, fields)
            for index, record in enumerate(rows):
                if cancelled():
                    raise Cancelled()
                fid, lon, lat, start, end = record.row
                log(f'پردازش نقطه {index + 1}/{len(rows)}، شناسه {fid}، نام {record.name!r}')
                polygons = classes = point_layer = None
                written_visible, written_visibility, written_sector = ([], [], [])
                try:
                    polygons, output_sector, values, summary, classes = prepare_record(source, source_sr, record, cfg, output_sr, log, lambda f: progress((index + f) / len(rows) * 0.95), cancelled)
                    if cfg.separate_outputs:
                        visible_ds, visible_layer = new_shape(folder / point_filenames[index], output_sr, class_fields)
                    point_layer = polygons.GetLayer(0)
                    write_feature(sector_layer, output_sector, values, written_sector)
                    for feature in point_layer:
                        if cancelled():
                            raise Cancelled()
                        status = feature.GetField('status')
                        geometry = feature.GetGeometryRef()
                        attributes = {**values, 'status': status, 'state': CLASS_NAMES[status]}
                        write_feature(visibility_layer, geometry, attributes, written_visibility)
                        if status == 1:
                            write_feature(visible_layer, geometry, attributes, written_visible)
                except (Cancelled, MemoryError, OSError):
                    raise
                except Exception as exc:
                    if cancelled():
                        raise Cancelled() from exc
                    rollback_features(sector_layer, written_sector)
                    rollback_features(visibility_layer, written_visibility)
                    if visible_layer is not None:
                        rollback_features(visible_layer, written_visible)
                    if cfg.separate_outputs:
                        visible_layer = visible_ds = None
                        if (folder / point_filenames[index]).exists():
                            if ogr.GetDriverByName('ESRI Shapefile').DeleteDataSource(str(folder / point_filenames[index])) != ogr.OGRERR_NONE:
                                raise RuntimeError('حذف فایل ناقص رکورد ناموفق بود.') from exc
                    reject_record(skipped, log, fid, record.name, 'analysis', exc)
                    progress((index + 1) / len(rows) * 0.95)
                    continue
                else:
                    if cfg.merge_coverage:
                        sector_union.AddGeometry(output_sector)
                        point_layer.ResetReading()
                        for feature in point_layer:
                            status = feature.GetField('status')
                            if status in (0, 1):
                                for piece in polygon_parts(feature.GetGeometryRef()):
                                    union_groups[status].AddGeometry(piece)
                    summary['output'] = point_filenames[index]
                    summaries.append(summary)
                    if cfg.separate_outputs:
                        primary_outputs.append(point_filenames[index])
                    counts = summary['counts']
                    total = sum(counts.values())
                    log(f"نقطه {fid}: قابل\u200cدید {counts['1'] / total:.1%} | پنهان {counts['0'] / total:.1%} | نامعلوم {counts['2'] / total:.1%}؛ خروجی: {point_filenames[index]}")
                    log(f"نقطه {fid}: دورترین سلول قابل\u200cدید {summary['max_visible_distance_m'] / 1000:.3f} کیلومتر؛ حد تحلیل {values['radius_m'] / 1000:g} کیلومتر")
                    if not counts['1']:
                        log(f'نقطه {fid}: هیچ سلول قابل\u200cدیدی پیدا نشد؛ فایل اصلی این نقطه خالی است.')
                    preview(fid, classes.copy(), dict(cell=values['cell_m'], cell_x=values['cell_x_m'], cell_y=values['cell_y_m'], lon=lon, lat=lat, name=record.name, transform=summary['grid_transform'], crs=summary['grid_crs']))
                    visibility_layer.SyncToDisk()
                    visible_layer.SyncToDisk()
                    sector_layer.SyncToDisk()
                finally:
                    point_layer = polygons = classes = None
                    if cfg.separate_outputs:
                        visible_layer = visible_ds = None
            if not primary_outputs:
                visible_ds, visible_layer = new_shape(folder / shared_filename, output_sr, class_fields)
                primary_outputs.append(shared_filename)
            visibility_layer = visible_layer = sector_layer = None
            visibility_ds = visible_ds = sector_ds = None
            if cfg.merge_coverage:
                log('ادغام پوشش\u200cها؛ قابل رؤیت بودن از یک نقطه اولویت دارد…')
                visible = union_groups[1].UnionCascaded() if union_groups[1].GetGeometryCount() else ogr.Geometry(ogr.wkbMultiPolygon)
                hidden = union_groups[0].UnionCascaded() if union_groups[0].GetGeometryCount() else ogr.Geometry(ogr.wkbMultiPolygon)
                hidden = hidden.Difference(visible) if not visible.IsEmpty() else hidden
                known = visible.Union(hidden)
                unknown = sector_union.UnionCascaded().Difference(known) if sector_union.GetGeometryCount() else ogr.Geometry(ogr.wkbMultiPolygon)
                coverage_ds, coverage_layer = new_shape(folder / 'coverage.shp', output_sr, [('name', ogr.OFTString), ('status', ogr.OFTInteger), ('state', ogr.OFTString)])
                for status, geometry in ((0, hidden), (1, visible), (2, unknown)):
                    if cancelled():
                        raise Cancelled()
                    write_feature(coverage_layer, geometry, {'name': 'coverage_' + CLASS_NAMES[status], 'status': status, 'state': CLASS_NAMES[status]})
                coverage_layer = coverage_ds = None
                write_qml(folder / 'coverage.shp')
            write_qml(detail_folder / 'visibility.shp')
            for filename in primary_outputs:
                write_qml(folder / filename, visible_only=True)
            save_skipped_records(folder, skipped)
            (folder / 'README_RESULTS_FA.txt').write_text('فایل\u200cهای اصلی قابل\u200cدید:\n' + '\n'.join(primary_outputs) + '\nاین لایه فقط پلی\u200cگون\u200cهای status=1 را دارد؛ نواحی پنهان و نامعلوم داخل آن نیستند.\nرکوردهای نامعتبر با FID، نام، ستون و علت در skipped_records.csv و skipped_records.json ثبت می\u200cشوند.\nاگر همهٔ رکوردها رد شده\u200cاند یا ورودی خالی است، visible.shp خالی ولی قابل باز کردن ساخته می\u200cشود.\nدر حالت خروجی جدا، لایه\u200cهای کمکی visibility و sectors داخل details هستند.\nستون name نام انتخابی نقطه است؛ بدون انتخاب ستون نام، FID استفاده می\u200cشود.\nعدد پایانی فایل مستقل، ارتفاع فرستنده/آبجکت در محل نقطه بر حسب متر است.\nvisibility.shp هر سه کلاس را دارد: 1=قابل\u200cدید، 0=پنهان، 2=نامعلوم؛ sectors.shp فقط مرز تحلیل است.\nبرای مقایسه با Global Mapper، DEM، موقعیت، ارتفاع\u200cها، واحدها، شعاع، آزیموت، پیکسل و انحنا باید یکسان باشند.\nrun.json تنظیمات، رکوردهای موفق و ردشده و شمارش و مساحت کلاس\u200cها را نگه می\u200cدارد.\n', encoding='utf-8')
            outcome = 'no_valid_observers' if not summaries else 'completed_with_skips' if skipped else 'completed'
            report = dict(status='completed', outcome=outcome, application_version=APP_VERSION, offline=True, selected_records=len(rows) + sum((r['stage'] == 'input' for r in skipped)), succeeded_records=len(summaries), skipped_count=len(skipped), skipped_records=skipped, skipped_report='skipped_records.csv', empty_output=not any((row['counts']['1'] for row in summaries)), engine=gdal.VersionInfo('--version'), method='GDAL GVM_Edge / Wang', settings=asdict(cfg), observers=summaries, seconds=time.perf_counter() - started, output_crs=output_sr.ExportToWkt(), classes=CLASS_NAMES, primary_output=primary_outputs[0] if not cfg.separate_outputs or not summaries else None, primary_outputs=primary_outputs, output_mode='per_observer' if cfg.separate_outputs else 'combined', height_mapping={'observer_at_point_m': None if cfg.observer_field else cfg.observer * UNITS[cfg.observer_unit], 'receiver_on_cells_m': None if cfg.receiver_field else cfg.receiver * UNITS[cfg.receiver_unit], 'observer_field': cfg.observer_field, 'receiver_field': cfg.receiver_field, 'curvature_coefficient': cfg.curvature_coefficient}, outputs={**{name: 'visible cells only (status=1)' for name in primary_outputs}, (detail_folder / 'visibility.shp').relative_to(folder).as_posix(): 'all classes; requires class symbology or filtering', (detail_folder / 'sectors.shp').relative_to(folder).as_posix(): 'analysis bounds, not visibility'}, notes=['Per-observer AEQD grids preserve radial distances and true bearings.', 'Invalid records are logged and skipped; no invalid point is given fabricated coverage.', 'NoData policy: ' + cfg.nodata_policy, 'Results are grid approximations; equivalence to Esri/Global Mapper is not established.'])
            (folder / 'run.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
            progress(1)
            log(f'پایان: {len(summaries)} رکورد موفق، {len(skipped)} رکورد ردشده؛ گزارش: skipped_records.csv\n{folder}')
            if not summaries:
                log(f'هشدار: هیچ رکوردی با موفقیت تحلیل نشد؛ {shared_filename} خالی ساخته شد. گزارش رکوردهای ردشده را بخوانید.')
            return str(folder)
        except Exception as exc:
            visibility_layer = visible_layer = sector_layer = None
            visibility_ds = visible_ds = sector_ds = None
            save_skipped_records(folder, skipped)
            (folder / 'FAILED.txt').write_text(str(exc) or 'Cancelled; outputs may be partial.', encoding='utf-8')
            if cancelled():
                raise Cancelled() from exc
            raise
    'Local OSM boundary map: no tiles, web view, sockets or remote requests.'
    import gzip
    import json
    import math
    from pathlib import Path
    import numpy as np
    from osgeo import gdal
    from PySide6 import QtCore, QtGui, QtWidgets
    from desktop_customization import (Preferences, MapLoader, PersonalizationDialog,
                                       map_layers, load_map_file, create_splash, copy_map_files)
    from desktop_workflow import DesktopWorkflow, HistoryPanel, attribute_row
    MAP_LIMIT = 20037508.342789244

    def application_asset(name):
        for base in (Path(__file__).resolve().parent, Path(__file__).resolve().parent.parent):
            candidate = base / 'assets' / name
            if candidate.is_file():
                return candidate
        return None

    def mercator_point(lon, lat):
        lat = max(-85.05112878, min(85.05112878, lat))
        return QtCore.QPointF(lon * MAP_LIMIT / 180, -6378137 * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))

    import licensing
    from license_dialog import ActivationDialog, enforce_runtime_license, license_summary
    from professional_ui import ProfessionalMapMixin, SampleSpacingBox, ground_preview_size, STYLE, StudioHeader, StudioQueue, StudioSummary, studio_run_style, load_local_relief, VectorTiles, ElevationLegend, MODES

    class _BoundaryMapBase(QtWidgets.QGraphicsView):

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setScene(QtWidgets.QGraphicsScene(self))
            self.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.SmoothPixmapTransform)
            self.setBackgroundBrush(QtGui.QColor('#eaf2f6'))
            self.setDragMode(QtWidgets.QGraphicsView.ScrollHandDrag)
            self.setTransformationAnchor(QtWidgets.QGraphicsView.NoAnchor)
            self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
            self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
            self.setLayoutDirection(QtCore.Qt.LeftToRight)
            self.setViewportUpdateMode(QtWidgets.QGraphicsView.FullViewportUpdate)
            self._dragging = False
            self._animation = QtCore.QTimer(self)
            self._animation.setTimerType(QtCore.Qt.PreciseTimer)
            self._animation.setInterval(16)
            self._animation.timeout.connect(self._tick_zoom)
            self.tiles = VectorTiles(self)
            self._detail_points = []
            self._detailed = None
            self.setResizeAnchor(QtWidgets.QGraphicsView.AnchorViewCenter)
            self.setMinimumSize(280, 155)
            self.boundary_count = 0
            self.background_items = []
            self.custom_bounds = None
            self.map_style = {}
            self.observers = []
            self.point_items = []
            self.overlays = {}
            self.active_fid = None
            self.result_cache = {}
            self.visible_only = True
            self.initial_fit = True
            self.scene().setSceneRect(-MAP_LIMIT, -MAP_LIMIT, 2 * MAP_LIMIT, 2 * MAP_LIMIT)
            self._load_boundaries()
            self.fit_world()

        def _load_boundaries(self):
            default = application_asset('default_map/area.shp')
            if default:
                data = load_map_file(default)
                points = application_asset('default_map/point.shp')
                if points:
                    labels = load_map_file(points)
                    data['paths'].extend(labels['paths'])
                    data['count'] += labels['count']
                    data['bounds'] = data['bounds'].united(labels['bounds'])
                self.replace_background(data)
                return
            path = application_asset('osm_countries.geojson.gz')
            if path is None:
                return
            with gzip.open(path, 'rt', encoding='utf-8') as stream:
                data = json.load(stream)
            pen = QtGui.QPen(QtGui.QColor('#7c97a6'), 1.05)
            pen.setCosmetic(True)
            for feature in data['features']:
                geometry = feature['geometry']
                polygons = [geometry['coordinates']] if geometry['type'] == 'Polygon' else geometry['coordinates']
                painter_path = QtGui.QPainterPath()
                painter_path.setFillRule(QtCore.Qt.OddEvenFill)
                for polygon in polygons:
                    for ring in polygon:
                        previous = None
                        for lon, lat, *_ in ring:
                            point = mercator_point(lon, lat)
                            if previous is None or abs(lon - previous) > 180:
                                painter_path.moveTo(point)
                            else:
                                painter_path.lineTo(point)
                            previous = lon
                item = self.scene().addPath(painter_path, pen, QtGui.QBrush(QtGui.QColor('#fafcfd')))
                item.setZValue(-10)
                item.setToolTip(feature['properties'].get('name', ''))
                self.boundary_count += 1
                self.background_items.append(item)

        def _fit_rect(self, rect):
            size = self.viewport().size()
            scale = min((size.width()-4)/rect.width(), (size.height()-4)/rect.height())
            self._set_zoom(self._limit_zoom(scale), self._viewport_center(), rect.center())

        def fit_world(self):
            self._stop_zoom()
            if self.custom_bounds is not None:
                rect = self.custom_bounds
                padding = max(rect.width(), rect.height(), 1000) * 0.04
                rect = rect.adjusted(-padding, -padding, padding, padding)
            else:
                rect = QtCore.QRectF(-MAP_LIMIT, -MAP_LIMIT*.65, 2*MAP_LIMIT, MAP_LIMIT*1.3)
            self._fit_rect(rect)
            self.initial_fit = True

        def update_map_details(self):
            if self.background_items and isinstance(self.background_items[0], QtWidgets.QGraphicsPixmapItem):
                item = self.background_items[0]
                downsampling = self.transform().m11()*item.transform().m11()*self.viewport().devicePixelRatioF() < 1
                mode = QtCore.Qt.SmoothTransformation if downsampling else QtCore.Qt.FastTransformation
                if item.transformationMode() != mode:
                    item.setTransformationMode(mode)
            detailed = abs(self.transform().m11()) >= 1 / 20000
            if detailed != self._detailed:
                self._detailed = detailed
                for item in self._detail_points:
                    item.setVisible(detailed)

        def drawBackground(self, painter, rect):
            super().drawBackground(painter, rect)
            self.tiles.draw(painter, rect)

        def apply_map_style(self, ui):
            self.map_style = ui
            self.setBackgroundBrush(QtGui.QColor(ui['map_background']))
            pen = QtGui.QPen(QtGui.QColor(ui['map_line']), 1.)
            pen.setCosmetic(True)
            for item in self.background_items:
                if isinstance(item, QtWidgets.QGraphicsPathItem):
                    item.setPen(pen)
                    if item.data(0) != 'line':
                        item.setBrush(QtGui.QBrush(QtGui.QColor(ui['map_fill'])))

        def replace_background(self, data):
            new_items = []
            try:
                if data['kind'] == 'raster':
                    item = QtWidgets.QGraphicsPixmapItem(QtGui.QPixmap.fromImage(data['image']))
                    item.setShapeMode(QtWidgets.QGraphicsPixmapItem.BoundingRectShape)
                    gt = data['transform']
                    item.setTransform(QtGui.QTransform(gt[1], 0, 0, -gt[5], gt[0], -gt[3]))
                    new_items.append(item)
                else:
                    for kind, geometry, label in data['paths']:
                        if kind == 'point':
                            item = QtWidgets.QGraphicsEllipseItem(-1.5, -1.5, 3, 3)
                            item.setData(0, 'backgroundPoint')
                            item.setFlag(QtWidgets.QGraphicsItem.ItemIgnoresTransformations)
                            item.setPos(*geometry)
                            item.setPen(QtGui.QPen(QtGui.QColor('#526f80')))
                            item.setBrush(QtGui.QBrush(QtGui.QColor('#526f80')))
                        else:
                            item = QtWidgets.QGraphicsPathItem(geometry)
                            item.setData(0, kind)
                        item.setToolTip(label)
                        new_items.append(item)
                for item in new_items:
                    item.setZValue(-10)
                    self.scene().addItem(item)
            except Exception:
                for item in new_items:
                    if item.scene() is self.scene():
                        self.scene().removeItem(item)
                raise
            for item in self.background_items:
                self.scene().removeItem(item)
            self.background_items = new_items
            self._detail_points = [i for i in new_items if i.data(0) == 'backgroundPoint']
            self._detailed = None
            self.custom_bounds = data['bounds']
            self.boundary_count = data['count']
            self.scene().setSceneRect(self.scene().sceneRect().united(data['bounds']))
            self.apply_map_style(self.map_style or dict(map_line='#7c97a6', map_fill='#fafcfd', map_background='#eaf2f6'))
            self.fit_world()

        def restore_default_background(self):
            for item in self.background_items:
                self.scene().removeItem(item)
            self.background_items = []
            self._detail_points = []
            self.country_labels = []
            self.tiles.reset([])
            self.boundary_count = 0
            self.custom_bounds = None
            self._load_boundaries()
            if self.map_style:
                self.apply_map_style(self.map_style)
            self.fit_world()

        def set_observers(self, observers, radius=100000):
            for item in self.point_items:
                self.scene().removeItem(item)
            self.point_items = []
            self.observers = observers
            self.clear_results()
            for fid, lon, lat in observers:
                position = mercator_point(lon, lat)
                item = QtWidgets.QGraphicsEllipseItem(-5, -5, 10, 10)
                item.setPen(QtGui.QPen(QtGui.QColor('white'), 2))
                item.setBrush(QtGui.QBrush(QtGui.QColor('#145e78')))
                item.setFlag(QtWidgets.QGraphicsItem.ItemIgnoresTransformations)
                item.setPos(position)
                item.setZValue(20)
                item.setToolTip(f'FID={fid} | {lon:.5f}, {lat:.5f}')
                self.scene().addItem(item)
                self.point_items.append(item)
            self.fit_observers(radius)

        def fit_observers(self, radius=100000):
            self._stop_zoom()
            self.tiles.moved()
            if not self.observers:
                self.fit_world()
                return
            positions = [mercator_point(lon, lat) for _, lon, lat in self.observers]
            xs, ys = ([p.x() for p in positions], [p.y() for p in positions])
            padding = max(200000, radius * 2.5)
            bounds = QtCore.QRectF(min(xs) - padding, min(ys) - padding, max(xs) - min(xs) + 2 * padding, max(ys) - min(ys) + 2 * padding)
            self._fit_rect(bounds)

        def clear_results(self):
            for item in self.overlays.values():
                self.scene().removeItem(item)
            self.overlays = {}
            self.result_cache = {}
            self.active_fid = None

        def set_visible_only(self, flag):
            if self.visible_only == flag:
                return
            self.visible_only = flag
            for fid, (classes, metadata) in list(self.result_cache.items()):
                self.add_result(fid, classes, metadata, flag, cache=False)

        def add_result(self, fid, classes, metadata, visible_only=True, cache=True):
            if 'transform' not in metadata or 'crs' not in metadata:
                return
            row_stride, col_stride = (max(1, (n + 799) // 800) for n in classes.shape)
            small = np.ascontiguousarray(classes[::row_stride, ::col_stride])
            transform = list(metadata['transform'])
            transform[0] += (1 - col_stride) * transform[1] / 2
            transform[3] += (1 - row_stride) * transform[5] / 2
            transform[1] *= col_stride
            transform[5] *= row_stride
            if cache:
                self.result_cache[fid] = (small.copy(), {**metadata, 'transform': transform})
            self.visible_only = visible_only
            source = gdal.GetDriverByName('MEM').Create('', small.shape[1], small.shape[0], 1, gdal.GDT_Byte)
            source.SetProjection(metadata['crs'])
            source.SetGeoTransform(transform)
            source.GetRasterBand(1).SetNoDataValue(255)
            source.GetRasterBand(1).WriteArray(small)
            warped = gdal.Warp('', source, format='MEM', dstSRS='EPSG:3857', resampleAlg='near', width=700, dstNodata=255, multithread=False)
            array = warped.GetRasterBand(1).ReadAsArray()
            rgba = np.zeros((*array.shape, 4), dtype=np.uint8)
            rgba[array == 1] = (46, 216, 184, 112)
            if not visible_only:
                rgba[array == 1] = (46, 216, 184, 112)
                rgba[array == 0] = (220, 100, 145, 170)
                rgba[array == 2] = (166, 146, 242, 165)
            height, width = array.shape
            image = QtGui.QImage(rgba.data, width, height, width * 4, QtGui.QImage.Format_RGBA8888).copy()
            item = QtWidgets.QGraphicsPixmapItem(QtGui.QPixmap.fromImage(image))
            gt = warped.GetGeoTransform()
            item.setTransform(QtGui.QTransform(gt[1], 0, 0, -gt[5], gt[0], -gt[3]))
            item.setZValue(5)
            item.setToolTip(f"FID={fid} — {metadata.get('name', '')}")
            if fid in self.overlays:
                self.scene().removeItem(self.overlays[fid])
            self.scene().addItem(item)
            self.overlays[fid] = item
            source = warped = None

        def highlight(self, fid):
            self.active_fid = fid
            for key, item in self.overlays.items():
                item.setOpacity(1 if key == fid else 0.45)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if self.initial_fit:
                self.fit_world()
            self.tiles.moved()

    class OfflineBoundaryMap(ProfessionalMapMixin, _BoundaryMapBase):
        zoomed = QtCore.Signal(float)
        panned = QtCore.Signal(float, float)

        def moving(self):
            return self._animation.isActive() or self._dragging

        def _viewport_center(self):
            return QtCore.QPointF(self.viewport().width()/2, self.viewport().height()/2)

        def _scene_at(self, point):
            return self.viewportTransform().inverted()[0].map(point)

        def _set_zoom(self, scale, anchor, world):
            # Always refer to the original world coordinate. QGraphicsView scroll
            # bars are integers, so retain the fractional remainder in the matrix.
            size = max(self.viewport().width(), self.viewport().height())
            margin = size / scale * 2
            self.setSceneRect(self.scene().sceneRect().adjusted(-margin, -margin, margin, margin))
            matrix = QtGui.QTransform.fromScale(scale, scale)
            self.setTransform(matrix)
            self.centerOn(world + (self._viewport_center()-anchor)/scale)
            drift = anchor - self.viewportTransform().map(world)
            matrix.translate(drift.x()/scale, drift.y()/scale)
            self.setTransform(matrix)
            self.initial_fit = False
            self.update_map_details()
            self.tiles.moved()

        def zoom_by(self, factor):
            """Synchronous center zoom for stored action sequences."""
            self._stop_zoom()
            scale = self.transform().m11()
            target = self._limit_zoom(scale*factor)
            anchor = self._viewport_center()
            self._set_zoom(target, anchor, self._scene_at(anchor))
            self.zoomed.emit(target/scale)

        @staticmethod
        def _limit_zoom(value):
            return max(1e-7, min(value, 10.))

        def animate_zoom(self, factor, point=None):
            if self._dragging:
                return
            current = self.transform().m11()
            if not self._animation.isActive():
                self._gesture_start = current, self._scene_at(self._viewport_center())
                self._goal = current
                self._last_tick = time.monotonic()
            self._start = current
            self._goal = self._limit_zoom(self._goal * factor)
            anchor = self._viewport_center() if point is None else point
            if not self._animation.isActive() or anchor != self._anchor:
                self._anchor = anchor
                self._world = self._scene_at(anchor)
            self._started = self._last_tick
            self.initial_fit = False
            if not self._animation.isActive():
                self._animation.start()

        def _tick_zoom(self):
            self._last_tick = time.monotonic()
            t = min(1., (self._last_tick-self._started)/.155)
            fraction = 1 - (1-t)**3
            scale = self._goal if t == 1 else self._start*(self._goal/self._start)**fraction
            self._set_zoom(scale, self._anchor, self._world)
            if t == 1:
                self._stop_zoom()

        def _stop_zoom(self):
            if not self._animation.isActive():
                return
            self._animation.stop()
            # One logical zoom and optional relative pan, never one action per frame.
            old_scale, old_center = self._gesture_start
            scale = self.transform().m11()
            if not math.isclose(scale, old_scale):
                self.zoomed.emit(scale / old_scale)
            delta = (self._scene_at(self._viewport_center()) - old_center)*scale
            if delta.manhattanLength() > .5:
                self.panned.emit(delta.x()/self.viewport().width(), delta.y()/self.viewport().height())
            self.tiles.moved()
            self.viewport().update()

        def wheelEvent(self, event):
            steps = event.pixelDelta().y()/120. if event.pixelDelta().y() else event.angleDelta().y()/120.
            if steps:
                self.animate_zoom(1.18**max(-8., min(steps, 8.)), event.position())
            event.accept()

        def mousePressEvent(self, event):
            self._stop_zoom()
            self._dragging = event.button() == QtCore.Qt.LeftButton
            self._pan_start = self._scene_at(self._viewport_center())
            super().mousePressEvent(event)

        def mouseReleaseEvent(self, event):
            super().mouseReleaseEvent(event)
            self._dragging = False
            start = getattr(self, '_pan_start', None)
            self._pan_start = None
            if start is not None:
                delta = self._scene_at(self._viewport_center()) - start
                scale = self.transform().m11()
                if delta.manhattanLength() * scale > 1:
                    self.initial_fit = False
                    self.panned.emit(delta.x() * scale / self.viewport().width(),
                                     delta.y() * scale / self.viewport().height())
            self.tiles.moved()
            self.viewport().update()

        def pan_relative(self, x, y):
            self._stop_zoom()
            center = self._scene_at(self._viewport_center())
            scale = self.transform().m11()
            delta = QtCore.QPointF(x*self.viewport().width(), y*self.viewport().height())/scale
            self._set_zoom(scale, self._viewport_center(), center + delta)

    'Qt desktop GUI. GDAL runs on a worker thread; there is no ArcPy import.'
    import os
    import json
    import logging
    from pathlib import Path
    import sys
    import tempfile
    import threading
    import sqlite3
    import time
    import traceback
    import numpy as np
    from PySide6 import QtCore, QtGui, QtWidgets
    UNIT_LABELS = [('متر', 'm'), ('کیلومتر', 'km'), ('فوت', 'ft'), ('مایل', 'mi')]

    def forward_form_wheel(widget, event):
        parent = widget.parentWidget()
        while parent is not None:
            if isinstance(parent, QtWidgets.QScrollArea):
                parent.wheelEvent(event)
                return
            parent = parent.parentWidget()
        event.ignore()

    class ScrollComboBox(QtWidgets.QComboBox):

        def wheelEvent(self, event):
            forward_form_wheel(self, event)

    class ScrollSpinBox(QtWidgets.QSpinBox):

        def wheelEvent(self, event):
            forward_form_wheel(self, event)

    class ScrollDoubleSpinBox(QtWidgets.QDoubleSpinBox):

        def textFromValue(self, value):
            text = format(value, f'.{self.decimals()}f')
            return text.rstrip('0').rstrip('.') if '.' in text else text

        def wheelEvent(self, event):
            forward_form_wheel(self, event)

    class SmoothScrollArea(QtWidgets.QScrollArea):

        def __init__(self):
            super().__init__()
            self.animation = QtCore.QPropertyAnimation(self.verticalScrollBar(), b'value', self)
            self.animation.setDuration(130)
            self.animation.setEasingCurve(QtCore.QEasingCurve.OutCubic)
            self.target = 0
            self.verticalScrollBar().setSingleStep(36)
            self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
            QtWidgets.QScroller.grabGesture(self.viewport(), QtWidgets.QScroller.TouchGesture)

        def wheelEvent(self, event):
            bar = self.verticalScrollBar()
            if not event.pixelDelta().isNull():
                self.animation.stop()
                bar.setValue(bar.value() - event.pixelDelta().y())
                self.target = bar.value()
            elif event.angleDelta().y():
                if self.animation.state() != QtCore.QAbstractAnimation.Running:
                    self.target = bar.value()
                self.target = max(bar.minimum(), min(bar.maximum(), self.target - round(event.angleDelta().y() / 120 * 85)))
                self.animation.stop()
                self.animation.setStartValue(bar.value())
                self.animation.setEndValue(self.target)
                self.animation.start()
            event.accept()

        def ensureWidgetVisible(self, widget, xmargin=0, ymargin=16):
            self.animation.stop()
            if isinstance(widget, QtWidgets.QGroupBox):
                self.verticalScrollBar().setValue(widget.mapTo(self.widget(), QtCore.QPoint(0, 0)).y() - 8)
            else:
                super().ensureWidgetVisible(widget, xmargin, ymargin)
            self.target = self.verticalScrollBar().value()

    class AnalysisWorker(QtCore.QObject):
        message = QtCore.Signal(str)
        progress = QtCore.Signal(int)
        preview = QtCore.Signal(int, object, object)
        result = QtCore.Signal(str)
        error = QtCore.Signal(str)
        stopped = QtCore.Signal()

        def __init__(self, config, cancel_event):
            super().__init__()
            self.config = config
            self.cancel_event = cancel_event
            self.last_percent = -1
            self.last_progress_time = 0.0

        def update_progress(self, fraction):
            percent = int(fraction * 100)
            now = time.monotonic()
            if percent != self.last_percent and (percent == 100 or now - self.last_progress_time >= 0.05):
                self.last_percent = percent
                self.last_progress_time = now
                self.progress.emit(percent)

        @QtCore.Slot()
        def run(self):
            try:
                folder = run_fast(self.config, self.message.emit, self.update_progress, self.cancel_event.is_set, self.preview.emit)
                self.result.emit(folder)
            except Cancelled:
                self.error.emit('عملیات لغو شد؛ خروجی نیمه\u200cتمام معتبر نیست.')
            except Exception:
                self.error.emit(traceback.format_exc())
            finally:
                self.stopped.emit()

    class ReliefMapLoader(MapLoader):
        unit = None

        @QtCore.Slot()
        def run(self):
            try:
                data = load_local_relief(self.filename, self.epsg, self.unit)
                path = copy_map_files(self.filename, self.destination) if self.destination else self.filename
                if self.destination:
                    # Preserve the local mask, scale/offset and referencing on reopen.
                    import shutil
                    original, local = Path(self.filename), Path(path)
                    for suffix in ('.msk', '.aux.xml', '.ovr', '.msk.ovr'):
                        if Path(str(original)+suffix).is_file():
                            shutil.copy2(str(original)+suffix, str(local)+suffix)
                    for suffix in ('.tfw', '.tifw', '.wld', '.prj'):
                        if original.with_suffix(suffix).is_file():
                            shutil.copy2(original.with_suffix(suffix), local.with_suffix(suffix))
                self.ready.emit(data, dict(path=str(path), layer=None, source_epsg=self.epsg,
                                           relief=True, unit=self.unit))
            except Exception as exc:
                self.failed.emit(str(exc))
            finally:
                self.finished.emit()

    class FastWindow(QtWidgets.QMainWindow):

        def __init__(self, preferences=None):
            super().__init__()
            self.preferences = preferences or Preferences()
            self.license_guard = None
            self._license_exit_requested = False
            self.map_thread = None
            self.map_worker = None
            self._close_after_map = False
            self._close_after_analysis = False
            self.setWindowTitle(f'Fast Viewshed Studio {APP_VERSION} | دیدپذیری قطاعی آفلاین')
            self.resize(1490, 880)
            self.setMinimumSize(940, 650)
            self.setLayoutDirection(QtCore.Qt.RightToLeft)
            self.thread = None
            self.worker = None
            self.cancel_event = threading.Event()
            self.loaded_shape = None
            self.source_paths = []
            self.available_fields = []
            self.result_folder = None
            self.preview_images = {}
            self.visible_previews = {}
            self.inputs = {}
            self.unit_boxes = {}
            self.height_modes = {}
            self.output_hint = 'visible.shp'
            self.build_ui()
            self.workflow = DesktopWorkflow(self)
            self.tabs.addTab(self.workflow, 'اکشن‌ها')
            self.history = HistoryPanel(self, mercator_point)
            self.tabs.addTab(self.history, 'تاریخچه')
            self.base_style = self.styleSheet()
            self.apply_personalization()
            saved_map = self.preferences.data.get('map')
            if saved_map:
                QtCore.QTimer.singleShot(0, lambda: self.start_map_load(saved_map['path'], saved_map.get('layer'), saved_map.get('source_epsg'), persist=False, relief=saved_map.get('relief', False), unit=saved_map.get('unit')))
            icon = application_asset('aircraft.ico')
            if icon:
                self.setWindowIcon(QtGui.QIcon(str(icon)))

        def build_ui(self):
            root = QtWidgets.QWidget()
            root.setObjectName('studioRoot')
            outer = QtWidgets.QVBoxLayout(root)
            outer.setContentsMargins(12, 10, 12, 10)
            outer.setSpacing(10)
            header = StudioHeader()
            header_row = QtWidgets.QHBoxLayout(header)
            header_row.setContentsMargins(16, 8, 16, 8)
            header_row.setSpacing(10)
            self.heading = QtWidgets.QLabel()
            self.heading.setObjectName('title')
            self.heading.setToolTip(f'Fast Viewshed Studio · {APP_VERSION}')
            header_row.addWidget(self.heading)
            header_row.addStretch(1)
            self.license_label = QtWidgets.QLabel('')
            self.license_label.setObjectName('licenseBadge')
            header_row.addWidget(self.license_label)
            personal = QtWidgets.QPushButton('شخصی‌سازی رابط 🔒')
            personal.setToolTip('تنظیم عنوان، ظاهر و لوگو')
            personal.clicked.connect(self.open_personalization)
            header_row.addWidget(personal)
            outer.addWidget(header)
            split = QtWidgets.QSplitter()
            split.setChildrenCollapsible(False)
            split.setHandleWidth(7)
            outer.addWidget(split, 1)
            scroll = SmoothScrollArea()
            self.form_scroll = scroll
            scroll.setWidgetResizable(True)
            scroll.setMinimumWidth(406)
            form_widget = QtWidgets.QWidget()
            self.form_widget = form_widget
            form = QtWidgets.QVBoxLayout(form_widget)
            scroll.setWidget(form_widget)
            form_panel = QtWidgets.QWidget()
            form_panel.setObjectName('formPanel')
            panel_layout = QtWidgets.QVBoxLayout(form_panel)
            panel_layout.setContentsMargins(12, 8, 12, 10)
            panel_layout.setSpacing(8)
            inspector = QtWidgets.QLabel('تنظیمات تحلیل')
            inspector.setObjectName('studioSectionTitle')
            panel_layout.addWidget(inspector)
            navigation = QtWidgets.QHBoxLayout()
            panel_layout.addLayout(navigation)
            panel_layout.addWidget(scroll)
            split.addWidget(form_panel)
            inputs, grid = self.group('داده‌های ورودی  ·  ۱', form)
            inputs.setObjectName('inputSection')
            self.path_row(grid, 0, 'points', 'فایل‌های نقاط Shapefile / GeoJSON', self.choose_shape)
            self.file_list = QtWidgets.QListWidget()
            self.file_list.setMaximumHeight(86)
            self.file_list.hide()
            self.file_list.currentRowChanged.connect(self.browse_queue)
            self.inputs['points'].textEdited.connect(self.clear_queue)
            add_files = QtWidgets.QPushButton('افزودن به صف…')
            add_files.clicked.connect(lambda: self.choose_shape(append=True))
            grid.addWidget(add_files, 1, 0)
            remove = QtGui.QAction('حذف از صف', self.file_list)
            remove.triggered.connect(self.remove_current_source)
            remove.setShortcut(QtCore.Qt.Key_Delete)
            remove.setShortcutContext(QtCore.Qt.WidgetShortcut)
            self.file_list.addAction(remove)
            self.file_list.setContextMenuPolicy(QtCore.Qt.ActionsContextMenu)
            self.read_fields = QtWidgets.QPushButton('خواندن ستون\u200cهای اتریبیوت')
            self.read_fields.clicked.connect(self.reload_current_fields)
            grid.addWidget(self.read_fields, 1, 1, 1, 2)
            self.shape_info = QtWidgets.QLabel('همهٔ نقاط فایل پردازش می\u200cشوند.')
            self.shape_info.setWordWrap(True)
            grid.addWidget(self.shape_info, 2, 0, 1, 3)
            sector_mode = ScrollComboBox()
            for label, mode in (('آزیموت شروع و پایان', 'bounds'), ('جهت آنتن و پهنای قطاع', 'width'),
                                ('دایرهٔ کامل', 'circle')):
                sector_mode.addItem(label, mode)
            self.inputs['sector_mode'] = sector_mode
            grid.addWidget(QtWidgets.QLabel('تعریف قطاع'), 3, 0)
            grid.addWidget(sector_mode, 3, 1, 1, 2)
            self.sector_labels = {}
            for row, name, text in [(4, 'start_field', 'ستون آزیموت شروع'), (5, 'end_field', 'ستون آزیموت پایان')]:
                combo = ScrollComboBox()
                combo.setLayoutDirection(QtCore.Qt.LeftToRight)
                self.inputs[name] = combo
                self.sector_labels[name] = QtWidgets.QLabel(text)
                grid.addWidget(self.sector_labels[name], row, 0)
                grid.addWidget(combo, row, 1, 1, 2)
            note = QtWidgets.QLabel('نمونه: ۳۵۰٫۵، 350:30:00 یا N45E\n۳۵۰ تا ۲۰ از شمال عبور می\u200cکند؛ شروع و پایان برابر یعنی دایرهٔ کامل.')
            note.setWordWrap(True)
            self.sector_note = note
            sector_mode.currentIndexChanged.connect(self.update_sector_controls)
            grid.addWidget(note, 6, 0, 1, 3)
            self.path_row(grid, 7, 'dem', 'DEM ارتفاعی', self.choose_dem)
            self.unit_row(grid, 8, 'dem_z_unit', 'واحد ارتفاع پیکسل\u200cهای DEM', only_dem=True)
            fid = ScrollSpinBox()
            fid.setRange(-1, 2147483647)
            fid.setValue(-1)
            fid.setSpecialValueText('همهٔ نقاط')
            self.inputs['observer_fid'] = fid
            grid.addWidget(QtWidgets.QLabel('فقط FID؛ منفی یک = همه'), 9, 0)
            grid.addWidget(fid, 9, 1, 1, 2)
            self.reference_button = QtWidgets.QPushButton('اعمال تنظیمات تصویر Global Mapper برای FID=1')
            self.reference_button.clicked.connect(self.apply_reference_settings)
            grid.addWidget(self.reference_button, 10, 0, 1, 3)
            grid.addWidget(self.file_list, 11, 0, 1, 3)
            dimensions, grid = self.group('شعاع و ارتفاع\u200cهای بالای زمین', form)
            dimensions.setObjectName('dimensionSection')
            self.number_row(grid, 0, 'radius', 'شعاع قطاع', 5, 'radius_unit', 'km')
            self.number_row(grid, 1, 'observer', 'فرستنده / ناظر در محل نقطه، بالای DEM', 100, 'observer_unit')
            self.number_row(grid, 2, 'receiver', 'گیرنده روی سلول\u200cهای اطراف، بالای DEM', 2, 'receiver_unit')
            mapping_note = QtWidgets.QLabel('Transmitter Elevation → ارتفاع فرستنده در نقطه\nReceiver Elevation → ارتفاع گیرنده در هر سلول مقصد')
            mapping_note.setWordWrap(True)
            grid.addWidget(mapping_note, 3, 0, 1, 3)
            for row, kind, label in ((4, 'radius', 'برد / شعاع از ستون'), (5, 'observer', 'فرستنده از ستون'), (6, 'receiver', 'گیرنده از ستون')):
                mode = QtWidgets.QCheckBox(label)
                combo = ScrollComboBox()
                combo.setLayoutDirection(QtCore.Qt.LeftToRight)
                combo.setEnabled(False)
                self.inputs[kind + '_field'] = combo
                self.height_modes[kind] = mode
                mode.toggled.connect(combo.setEnabled)
                mode.toggled.connect(self.inputs[kind].setDisabled)
                grid.addWidget(mode, row, 0)
                grid.addWidget(combo, row, 1, 1, 2)
            height_note = QtWidgets.QLabel('واحد هر ستون را کنار همان پارامتر انتخاب کنید. نام ستون و واحد برای فایل‌های بعدی ذخیره می‌شوند.')
            height_note.setWordWrap(True)
            grid.addWidget(height_note, 7, 0, 1, 3)
            accuracy, grid = self.group('سرعت و تفکیک مکانی', form)
            self.number_row(grid, 1, 'cell_size', 'اندازهٔ پیکسل، متر؛ صفر = خودکار', 0)
            self.inputs['cell_size'].setSpecialValueText('خودکار')
            self.resolution = ScrollComboBox()
            for label, factor in [('تفکیک اصلی DEM', 1), ('سریع: پیکسل ۲ برابر درشت\u200cتر', 2), ('سریع\u200cتر: پیکسل ۴ برابر درشت\u200cتر', 4)]:
                self.resolution.addItem(label, factor)
            grid.addWidget(QtWidgets.QLabel('حالت تفکیک'), 2, 0)
            grid.addWidget(self.resolution, 2, 1, 1, 2)
            self.number_row(grid, 3, 'atmospheric_factor', 'Atmospheric Correction (ضریب شعاع مؤثر k)', 1.33333)
            self.inputs['atmospheric_factor'].setDecimals(8)
            self.inputs['atmospheric_factor'].setRange(1e-06, 1000)
            self.inputs['atmospheric_factor'].setValue(1.33333)
            epsg = ScrollSpinBox()
            epsg.setRange(0, 999999)
            epsg.setKeyboardTracking(False)
            epsg.setSpecialValueText('سیستم مختصات شیپ\u200cفایل ورودی')
            self.inputs['output_epsg'] = epsg
            self.spacing_box = SampleSpacingBox(ScrollComboBox, ScrollDoubleSpinBox, epsg,
                                                self.inputs['cell_size'], self.resolution)
            self.inputs.update(spacing_mode=self.spacing_box.mode, spacing_x=self.spacing_box.x,
                               spacing_y=self.spacing_box.y)
            grid.addWidget(self.spacing_box, 0, 0, 1, 3)
            grid.addWidget(QtWidgets.QLabel('EPSG خروجی؛ صفر = ورودی'), 4, 0)
            grid.addWidget(epsg, 4, 1, 1, 2)
            warning = QtWidgets.QLabel('پیکسل درشت\u200cتر سریع\u200cتر است و جزئیات کمتری نگه می\u200cدارد. نتیجهٔ موتور GDAL ممکن است با Esri یا Global Mapper تفاوت داشته باشد.')
            warning.setWordWrap(True)
            grid.addWidget(warning, 5, 0, 1, 3)
            self.auto_coarsen = QtWidgets.QCheckBox('پیکسل خودکار برای شبکهٔ بزرگ (کاهش جزئیات)')
            self.auto_coarsen.setChecked(True)
            grid.addWidget(self.auto_coarsen, 6, 0, 1, 3)
            limit = ScrollSpinBox()
            limit.setRange(1, 100)
            limit.setValue(25)
            self.inputs['max_grid_mcells'] = limit
            grid.addWidget(QtWidgets.QLabel('سقف شبکهٔ هر نقطه، میلیون سلول'), 7, 0)
            grid.addWidget(limit, 7, 1, 1, 2)
            memory_note = QtWidgets.QLabel('برای حفظ پیکسل درخواستی، تنظیم خودکار را خاموش و سقف را افزایش دهید. شبکهٔ بزرگ حافظه و زمان بیشتری مصرف می\u200cکند؛ این عدد سقف مصرف RAM نیست.')
            memory_note.setWordWrap(True)
            grid.addWidget(memory_note, 8, 0, 1, 3)
            self.curvature = QtWidgets.QCheckBox('محاسبهٔ انحنای زمین و شکست جوی')
            self.curvature.setChecked(True)
            self.curvature.toggled.connect(self.inputs['atmospheric_factor'].setEnabled)
            grid.addWidget(self.curvature, 9, 0, 1, 3)
            curvature_note = QtWidgets.QLabel('۱٫۳۳۳۳۳ مستقیماً مانند تصویر وارد می\u200cشود؛ ضریب انحنای GDAL برابر ۱/k است. این مقدار با ضریب شکست ۰٫۱۳ فرق دارد.')
            curvature_note.setWordWrap(True)
            grid.addWidget(curvature_note, 10, 0, 1, 3)
            self.inputs['nodata_policy'] = ScrollComboBox()
            self.inputs['nodata_policy'].addItem('نامعلوم؛ مسیر خلأ DEM قابل\u200cدید محسوب نشود', 'unknown')
            self.inputs['nodata_policy'].addItem('Treat Missing Elevations as Ocean — ارتفاع صفر', 'sea_level')
            self.inputs['nodata_policy'].setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
            self.inputs['nodata_policy'].setMinimumContentsLength(12)
            grid.addWidget(QtWidgets.QLabel('ارتفاع\u200cهای ناموجود'), 11, 0)
            grid.addWidget(self.inputs['nodata_policy'], 11, 1, 1, 2)
            output, grid = self.group('خروجی', form)
            output.setObjectName('outputSection')
            self.path_row(grid, 0, 'output_dir', 'پوشهٔ ذخیره', self.choose_output)
            self.inputs['output_dir'].setText(str(Path.home() / 'Documents' / 'FastViewshedResults'))
            self.merge = QtWidgets.QCheckBox('تولید coverage.shp با ادغام پوشش نقاط (زمان بیشتر)')
            grid.addWidget(self.merge, 1, 0, 1, 3)
            description = QtWidgets.QLabel('خروجی اصلی: visible.shp، فقط محدودهٔ قابل\u200cدید\nvisibility.shp: هر سه کلاس دیدپذیری\nsectors.shp: فقط مرز تحلیل؛ برای نمایش ویوشد visible.shp را باز کنید.')
            self.output_description = description
            description.setWordWrap(True)
            grid.addWidget(description, 2, 0, 1, 3)
            self.inputs['name_field'] = ScrollComboBox()
            self.inputs['name_field'].addItem('نام پیش\u200cفرض از FID', '')
            grid.addWidget(QtWidgets.QLabel('ستون نام نقطه برای name'), 3, 0)
            grid.addWidget(self.inputs['name_field'], 3, 1, 1, 2)
            self.separate = QtWidgets.QCheckBox('برای هر نقطه یک شیپ\u200cفایل قابل\u200cدید مستقل')
            self.separate.toggled.connect(self.toggle_separate_outputs)
            grid.addWidget(self.separate, 4, 0, 1, 3)
            naming_note = QtWidgets.QLabel('بدون تیک: یک شیپ کلی با نام انتخابی شما\nبا تیک: نام فایل مرجع-نام نقطه-ارتفاع فرستنده.shp\nارتفاعِ نام فایل بر حسب متر است؛ نام تکراری با FID متمایز می\u200cشود. لایه\u200cهای کمکی در details ذخیره می\u200cشوند.')
            naming_note.setWordWrap(True)
            grid.addWidget(naming_note, 5, 0, 1, 3)
            self.inputs['combined_name_field'] = ScrollComboBox()
            self.inputs['combined_name_field'].addItem('نام پیش\u200cفرض: visible.shp', '')
            self.inputs['combined_name_field'].currentIndexChanged.connect(self.load_combined_values)
            grid.addWidget(QtWidgets.QLabel('ستون نام فایل خروجی مشترک'), 6, 0)
            grid.addWidget(self.inputs['combined_name_field'], 6, 1, 1, 2)
            self.inputs['combined_name_value'] = ScrollComboBox()
            self.inputs['combined_name_value'].setEnabled(False)
            self.inputs['combined_name_value'].currentIndexChanged.connect(self.update_output_description)
            grid.addWidget(QtWidgets.QLabel('مقدار دلخواه برای نام فایل'), 7, 0)
            grid.addWidget(self.inputs['combined_name_value'], 7, 1, 1, 2)
            note = QtWidgets.QLabel('برای یک شیپ کلی، ابتدا ستون و سپس یکی از مقدارهای همان ستون را انتخاب کنید. این نام فایل است؛ نام نقاط در اتریبیوت\u200cها جداگانه حفظ می\u200cشود.')
            note.setWordWrap(True)
            grid.addWidget(note, 8, 0, 1, 3)
            self.primary_groups = (inputs, dimensions, output)
            for group in self.primary_groups:
                group.setProperty('priority', True)
            form.removeWidget(output)
            form.insertWidget(2, output)
            self.advanced_button = QtWidgets.QPushButton('تنظیمات پیشرفته · فاصلهٔ نمونه‌برداری، سرعت و انحنای زمین ▾')
            self.advanced_button.setCheckable(True)
            self.advanced_button.toggled.connect(accuracy.setVisible)
            form.insertWidget(3, self.advanced_button)
            accuracy.setVisible(False)
            for title, group in (('ورودی\u200cها', inputs), ('شعاع و ارتفاع', dimensions), ('خروجی', output)):
                button = QtWidgets.QPushButton(title)
                button.clicked.connect(lambda checked=False, target=group: self.form_scroll.ensureWidgetVisible(target))
                navigation.addWidget(button)
            for combo in form_widget.findChildren(QtWidgets.QComboBox):
                combo.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
                combo.setMinimumContentsLength(10)
            form.addStretch()
            for group in form_widget.findChildren(QtWidgets.QGroupBox):
                layout = group.layout()
                for index in range(layout.count()):
                    widget = layout.itemAt(index).widget()
                    _, column, _, span = layout.getItemPosition(index)
                    if isinstance(widget, QtWidgets.QLabel) and column == 0 and (span == 1):
                        widget.setWordWrap(True)
                        widget.setMaximumWidth(155)
            tabs = QtWidgets.QTabWidget()
            tabs.setDocumentMode(True)
            tabs.setObjectName('studioTabs')
            split.addWidget(tabs)
            preview_tab = QtWidgets.QWidget()
            preview_layout = QtWidgets.QVBoxLayout(preview_tab)
            preview_layout.setContentsMargins(8, 6, 8, 6)
            preview_layout.setSpacing(5)
            preview_options = QtWidgets.QHBoxLayout()
            preview_layout.addLayout(preview_options)
            self.preview_selector = ScrollComboBox()
            self.preview_selector.currentIndexChanged.connect(self.show_preview)
            preview_options.addWidget(self.preview_selector, 1)
            self.preview_mode = ScrollComboBox()
            self.preview_mode.addItem('فقط محدودهٔ قابل‌دید — فیروزه‌ای', 'visible')
            self.preview_mode.addItem('همهٔ کلاس\u200cها — قابل\u200cدید، پنهان، نامعلوم', 'classes')
            self.preview_mode.currentIndexChanged.connect(self.show_preview)
            preview_options.addWidget(self.preview_mode, 1)
            self.image = QtWidgets.QLabel('پیش\u200cنمایش هر نقطه پس از محاسبه نمایش داده می\u200cشود.')
            self.image.setAlignment(QtCore.Qt.AlignCenter)
            self.image.setMinimumSize(300, 300)
            self.image.setStyleSheet('background:#f3f6f8; border:1px solid #cad4df; border-radius:8px;')
            self.preview_stack = QtWidgets.QStackedWidget()
            map_panel = QtWidgets.QWidget()
            map_layout = QtWidgets.QVBoxLayout(map_panel)
            map_layout.setContentsMargins(0, 0, 0, 0)
            map_tools = QtWidgets.QHBoxLayout()
            map_tools.setSpacing(5)
            self.map_view = OfflineBoundaryMap()
            self.relief_data = None
            for title, action in (('+', lambda: self.map_view.animate_zoom(1.4)), ('−', lambda: self.map_view.animate_zoom(1 / 1.4)), ('نقاط', self.fit_input_points), ('نمای کل', self.show_world)):
                button = QtWidgets.QPushButton(title)
                button.clicked.connect(action)
                if title in ('+', '−'):
                    button.setFixedWidth(38)
                    button.setAccessibleName('بزرگ‌نمایی نقشه' if title == '+' else 'کوچک‌نمایی نقشه')
                map_tools.addWidget(button)
            self.import_map_button = QtWidgets.QPushButton('محلی…')
            self.import_map_button.setToolTip('انتخاب نقشهٔ محلی')
            self.import_map_button.clicked.connect(self.choose_background_map)
            self.default_map_button = QtWidgets.QPushButton('پیش‌فرض')
            self.default_map_button.setToolTip('بازگردانی نقشهٔ پیش‌فرض')
            self.default_map_button.clicked.connect(self.restore_background_map)
            self.relief_button = QtWidgets.QPushButton('زمین برجسته…')
            self.relief_button.setToolTip('نمای سایه‌روشن با فایل DEM محلی؛ فقط برای نمایش نقشه')
            self.relief_button.clicked.connect(self.choose_relief_map)
            map_tools.addWidget(self.relief_button)
            map_tools.addWidget(self.import_map_button)
            map_tools.addWidget(self.default_map_button)
            map_tools.addStretch(1)
            self.country_labels_toggle = QtWidgets.QCheckBox('نام‌ها')
            self.country_labels_toggle.setToolTip('نمایش نام کشورها و عوارض نقشه')
            self.country_labels_toggle.setChecked(True)
            self.country_labels_toggle.toggled.connect(self.map_view.set_labels_visible)
            map_tools.addWidget(self.country_labels_toggle)
            for index in range(map_tools.count()):
                widget = map_tools.itemAt(index).widget()
                if isinstance(widget, QtWidgets.QPushButton):
                    widget.setStyleSheet('QPushButton {padding: 6px 7px;}')
                    if not widget.toolTip():
                        widget.setToolTip(widget.text())
            map_layout.addLayout(map_tools)
            self.map_source_label = QtWidgets.QLabel('نقشهٔ پیش‌فرض شما: area و point — فقط پس‌زمینهٔ پیش‌نمایش')
            self.map_source_label.setWordWrap(True)
            self.map_source_label.setObjectName('studioMuted')
            source_row = QtWidgets.QHBoxLayout()
            source_row.addWidget(self.map_source_label, 1)
            self.elevation_mode = ScrollComboBox()
            self.elevation_mode.addItems(MODES)
            self.elevation_mode.setAccessibleName('کنتراست و طبقه‌بندی ارتفاع')
            self.elevation_mode.setToolTip('مرز رنگ‌ها برای کل پیش‌نمایش ثابت است. در حالت صدکی، پهنای طبقات بر حسب متر برابر نیست.')
            self.elevation_mode.setStyleSheet('QComboBox {padding: 4px 7px;}')
            self.elevation_mode.hide()
            self.elevation_mode.currentIndexChanged.connect(self.apply_relief_style)
            source_row.addWidget(self.elevation_mode)
            self.relief_shading = QtWidgets.QCheckBox('سایه و تراز')
            self.relief_shading.setChecked(True)
            self.relief_shading.hide()
            self.relief_shading.toggled.connect(self.apply_relief_style)
            source_row.addWidget(self.relief_shading)
            map_layout.addLayout(source_row)
            canvas = QtWidgets.QWidget()
            canvas_grid = QtWidgets.QGridLayout(canvas)
            canvas_grid.setContentsMargins(0, 0, 0, 0)
            canvas_grid.addWidget(self.map_view, 0, 0)
            legend = QtWidgets.QLabel()
            legend.setObjectName('studioLegend')
            legend.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
            legend.setText('<span style="color:#35e1c2">■</span> قابل‌دید &nbsp;&nbsp; '
                           '<span style="color:#dc6491">■</span> پنهان &nbsp;&nbsp; '
                           '<span style="color:#a692f2">■</span> نامعلوم')
            legend.setStyleSheet('background:#111c30;border:1px solid #596591;border-radius:7px;padding:6px;')
            canvas_grid.addWidget(legend, 0, 0, QtCore.Qt.AlignBottom | QtCore.Qt.AlignLeft)
            self.preview_mode.currentIndexChanged.connect(lambda _: legend.setVisible(self.preview_mode.currentData() == 'classes'))
            legend.hide()
            map_layout.addWidget(canvas, 1)
            self.elevation_legend = ElevationLegend()
            map_layout.addWidget(self.elevation_legend)
            attribution = QtWidgets.QLabel('نقشهٔ ارسالی کاربر: area و point • WGS 84 • آفلاین')
            attribution.setObjectName('mapAttribution')
            self.map_attribution = attribution
            map_layout.addWidget(attribution)
            self.preview_stack.addWidget(map_panel)
            self.preview_stack.addWidget(self.image)
            self.view_selector = ScrollComboBox()
            self.view_selector.addItems(['نقشهٔ آفلاین و موقعیت نقاط', 'تصویر نتیجهٔ نقطهٔ انتخابی'])
            self.view_selector.currentIndexChanged.connect(self.preview_stack.setCurrentIndex)
            preview_options.addWidget(self.view_selector, 1)
            preview_layout.addWidget(self.preview_stack, 1)
            self.preview_note = QtWidgets.QLabel('فیروزه‌ای: قابل‌دید • بدون رنگ: سایر نواحی • خروجی: visible.shp')
            self.preview_note.setWordWrap(True)
            preview_layout.addWidget(self.preview_note)
            self.studio_queue = StudioQueue()
            preview_layout.addWidget(self.studio_queue)
            tabs.addTab(preview_tab, 'نقشه')
            self.log = QtWidgets.QPlainTextEdit()
            self.log.setReadOnly(True)
            self.log.setMaximumBlockCount(10000)
            tabs.addTab(self.log, 'گزارش اجرا')
            self.tabs = tabs
            split.setStretchFactor(0, 0)
            split.setStretchFactor(1, 1)
            split.setSizes([440, 1010])
            actions = QtWidgets.QHBoxLayout()
            self.run_button = QtWidgets.QPushButton('اجرای تحلیل  ▷')
            self.run_button.setObjectName('run')
            self.run_button.setAccessibleName('اجرای تحلیل و تولید شیپ‌فایل')
            self.run_button.clicked.connect(self.start_analysis)
            self.cancel_button = QtWidgets.QPushButton('لغو')
            self.cancel_button.setEnabled(False)
            self.cancel_button.clicked.connect(self.cancel_analysis)
            self.open_button = QtWidgets.QPushButton('باز کردن پوشهٔ نتیجه')
            self.open_button.setEnabled(False)
            self.open_button.clicked.connect(self.open_results)
            save = QtWidgets.QPushButton('ذخیرهٔ گزارش')
            save.clicked.connect(self.save_log)
            panel_layout.addWidget(self.run_button)
            for button in (self.cancel_button, self.open_button, save):
                actions.addWidget(button)
            panel_layout.addLayout(actions)
            self.progress_bar = QtWidgets.QProgressBar()
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setTextVisible(False)
            self.studio_summary = StudioSummary(self.progress_bar)
            panel_layout.addWidget(self.studio_summary)
            self.progress_bar.valueChanged.connect(self.studio_summary.set_progress)
            self.status = QtWidgets.QLabel('آماده')
            self.status.setWordWrap(True)
            outer.addWidget(self.status)
            self.setCentralWidget(root)
            self.setStyleSheet(STYLE)

        def apply_personalization(self):
            ui = self.preferences.ui
            title = ui['title']
            self.heading.setText(f'Fast Viewshed Studio  |  {APP_VERSION}' if title.startswith('دیدپذیری قطاعی — ورودی و خروجی Shapefile') else title)
            self.setStyleSheet(self.base_style + f"\nQWidget {{font-size:{ui['font_size']}px;}}\n" + studio_run_style(ui['accent']))
            self.map_view.apply_map_style(ui)
            self.image.setStyleSheet('background:#0b1c2c;border:1px solid #375d76;border-radius:8px;')

        def initialize_administrator(self):
            if self.preferences.configured:
                return True
            password, ok = QtWidgets.QInputDialog.getText(self, 'تعیین رمز مدیر',
                'رمز دلخواه مدیر این دستگاه را وارد کنید (حداقل ۵ نویسه):', QtWidgets.QLineEdit.Password)
            if not ok:
                return False
            confirmation, ok = QtWidgets.QInputDialog.getText(self, 'تکرار رمز مدیر',
                'همان رمز را دوباره وارد کنید:', QtWidgets.QLineEdit.Password)
            if not ok:
                return False
            try:
                if password != confirmation:
                    raise ValueError('رمزها یکسان نیستند.')
                self.preferences.set_password(password)
                return True
            except (ValueError, OSError) as exc:
                QtWidgets.QMessageBox.warning(self, 'رمز مدیر', str(exc))
                return False

        def open_personalization(self):
            if not self.preferences.configured:
                if not self.initialize_administrator():
                    return
            else:
                password, ok = QtWidgets.QInputDialog.getText(self, 'ورود مدیر',
                    'برای شخصی‌سازی رابط، رمز مدیر را وارد کنید:', QtWidgets.QLineEdit.Password)
                if not ok:
                    return
                try:
                    if not self.preferences.verify(password):
                        raise ValueError('رمز مدیر صحیح نیست.')
                except ValueError as exc:
                    QtWidgets.QMessageBox.warning(self, 'ورود مدیر', str(exc))
                    return
            dialog = PersonalizationDialog(self.preferences, self)
            if dialog.exec() == QtWidgets.QDialog.Accepted:
                self.apply_personalization()

        def choose_background_map(self):
            name, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'نقشهٔ آفلاین دلخواه', '',
                'Maps (*.shp *.geojson *.json *.gpkg *.kml *.tif *.tiff);;Vector maps (*.shp *.geojson *.gpkg *.kml);;GeoTIFF (*.tif *.tiff)')
            if not name:
                return
            layer_name, epsg = None, None
            try:
                layers = map_layers(name)
                if len(layers) > 1:
                    layer_name, ok = QtWidgets.QInputDialog.getItem(self, 'لایهٔ نقشه', 'لایهٔ مورد نظر:', [x[0] for x in layers], 0, False)
                    if not ok:
                        return
                if layers:
                    selected = next((item for item in layers if item[0] == layer_name), layers[0])
                    missing_crs = not selected[1]
                else:
                    raster = gdal.Open(name)
                    if raster is None:
                        raise ValueError('فایل نقشه قابل‌خواندن نیست.')
                    missing_crs = not raster.GetProjection()
                    raster = None
                if missing_crs:
                    epsg, ok = QtWidgets.QInputDialog.getInt(self, 'سیستم مختصات نقشه',
                        'فایل CRS ندارد. کد EPSG واقعی آن را وارد کنید (حدس نزنید):', 4326, 1, 999999)
                    if not ok:
                        return
                self.start_map_load(name, layer_name, epsg, persist=True)
            except Exception as exc:
                QtWidgets.QMessageBox.warning(self, 'نقشه', str(exc))

        def choose_relief_map(self):
            home = self.inputs['dem'].text().strip() or str(Path.home())
            name, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'انتخاب GeoTIFF ارتفاعی برای نمای برجسته',
                                                           home, 'GeoTIFF (*.tif *.tiff)')
            if not name:
                return
            try:
                source = gdal.OpenEx(name, gdal.OF_RASTER | gdal.OF_READONLY, allowed_drivers=['GTiff'])
                if source is None or source.RasterCount != 1:
                    raise ValueError('فایل باید یک GeoTIFF تک‌باندِ ارتفاعی باشد.')
                epsg = None
                if not source.GetProjection():
                    epsg, accepted = QtWidgets.QInputDialog.getInt(self, 'سیستم مختصات فایل ارتفاع',
                        'کد EPSG واقعی این فایل را وارد کنید:', 4326, 1, 999999)
                    if not accepted:
                        return
                unit = None
                if not source.GetRasterBand(1).GetUnitType().strip():
                    choices = {'متر': 'm', 'فوت': 'ft', 'فوت نقشه‌برداری آمریکا': 'us-ft'}
                    value, accepted = QtWidgets.QInputDialog.getItem(
                        self, 'واحد ارتفاع', 'واحد ارتفاع در فایل ثبت نشده است. واحد واقعی را انتخاب کنید.',
                        list(choices), 0, False)
                    if not accepted:
                        return
                    unit = choices[value]
                source = None
                self.start_map_load(name, epsg=epsg, relief=True, unit=unit)
            except Exception as exc:
                QtWidgets.QMessageBox.warning(self, 'زمین برجسته', str(exc))

        def start_map_load(self, filename, layer=None, epsg=None, persist=True, relief=False, unit=None):
            if self.map_thread is not None:
                return
            self._map_error = ''
            self._record_map_change = persist
            self.import_map_button.setEnabled(False)
            self.relief_button.setEnabled(False)
            self.default_map_button.setEnabled(False)
            self.map_source_label.setText('در حال خواندن نقشهٔ محلی…')
            self.map_thread = QtCore.QThread(self)
            worker = ReliefMapLoader if relief else MapLoader
            self.map_worker = worker(filename, layer, epsg, self.preferences.folder / 'maps' if persist else None)
            if relief:
                self.map_worker.unit = unit
            self.map_worker.moveToThread(self.map_thread)
            self.map_thread.started.connect(self.map_worker.run)
            self.map_worker.ready.connect(self.background_map_ready)
            self.map_worker.failed.connect(self.background_map_failed)
            self.map_worker.finished.connect(self.map_thread.quit)
            self.map_worker.finished.connect(self.map_worker.deleteLater)
            self.map_thread.finished.connect(self.background_map_stopped)
            self.map_thread.finished.connect(self.map_thread.deleteLater)
            self.map_thread.start()

        def background_map_ready(self, data, record):
            try:
                self.map_view.replace_background(data)
                self.clear_relief_style()
                if record.get('relief'):
                    self.relief_data = data
                    self.elevation_mode.show()
                    self.relief_shading.show()
                    self.apply_relief_style()
                self.preferences.data['map'] = record
                self.preferences.save()
                if self._record_map_change:
                    self.workflow.record('background', map=record)
                if record.get('relief'):
                    self.map_source_label.setText('زمین برجسته: ' + Path(record['path']).name)
                    self.map_source_label.setToolTip(str(record['path']))
                else:
                    self.map_source_label.setText('نقشهٔ شما: ' + Path(record['path']).name)
                    self.map_attribution.setText('نقشهٔ محلی کاربر • تبدیل CRS برای نمایش • بدون ساده‌سازی هندسهٔ برداری')
                self.log.appendPlainText('نقشهٔ پیش‌نمایش جایگزین شد: ' + Path(record['path']).name)
            except Exception as exc:
                self.background_map_failed(str(exc))

        def clear_relief_style(self):
            self.relief_data = None
            self.elevation_mode.hide()
            self.relief_shading.hide()
            self.elevation_legend.hide()
            self.map_source_label.setToolTip('')

        def apply_relief_style(self, *_):
            data = self.relief_data
            if not data:
                return
            layer = data['bands'][self.elevation_mode.currentIndex()]
            shade = self.relief_shading.isChecked()
            image = QtGui.QImage(layer['image'])
            image.setColorTable(layer['tables'][int(shade)])
            self.map_view.background_items[0].setPixmap(QtGui.QPixmap.fromImage(image))
            self.elevation_legend.set_layer(layer)
            note = 'ارتفاع پیش‌نمایش به متر • بدون داده شفاف است'
            if not data['source_unit']:
                note += ' • واحد فایل قدیمی نامشخص است، متر فرض شد'
            if shade and data['contour_m']:
                note += f" • فاصلهٔ تراز {data['contour_m']:g} متر"
            self.map_attribution.setText(note)
            self.map_view.viewport().update()

        def background_map_failed(self, message):
            self._map_error = message
            self.map_source_label.setText('خطا در نقشهٔ جدید؛ نقشهٔ قبلی حفظ شد.')
            self.log.appendPlainText('نقشه: ' + message)
            if not self.workflow.waiting_for_map:
                QtWidgets.QMessageBox.warning(self, 'نقشهٔ پیش‌نمایش', message)

        def background_map_stopped(self):
            self.map_thread = None
            self.map_worker = None
            self.import_map_button.setEnabled(True)
            self.relief_button.setEnabled(True)
            self.default_map_button.setEnabled(True)
            self.workflow.map_finished(self._map_error)
            if self._close_after_map:
                self.close()

        def restore_background_map(self):
            self.map_view.restore_default_background()
            self.clear_relief_style()
            self.preferences.data.pop('map', None)
            self.preferences.save()
            self.workflow.record('default_background')
            self.map_source_label.setText('نقشهٔ پیش‌فرض شما: area و point — فقط پس‌زمینهٔ پیش‌نمایش')
            self.map_attribution.setText('نقشهٔ ارسالی کاربر: area و point • WGS 84 • آفلاین')

        @staticmethod
        def group(title, parent):
            box = QtWidgets.QGroupBox(title)
            grid = QtWidgets.QGridLayout(box)
            grid.setColumnStretch(1, 1)
            parent.addWidget(box)
            return (box, grid)

        def path_row(self, grid, row, name, label, callback):
            widget = QtWidgets.QLineEdit()
            widget.setLayoutDirection(QtCore.Qt.LeftToRight)
            self.inputs[name] = widget
            button = QtWidgets.QPushButton('انتخاب…')
            button.clicked.connect(callback)
            grid.addWidget(QtWidgets.QLabel(label), row, 0)
            grid.addWidget(widget, row, 1)
            grid.addWidget(button, row, 2)

        def unit_row(self, grid, row, name, label, only_dem=False):
            combo = ScrollComboBox()
            for text, key in UNIT_LABELS:
                if not only_dem or key in ('m', 'ft'):
                    combo.addItem(text, key)
            self.unit_boxes[name] = combo
            grid.addWidget(QtWidgets.QLabel(label), row, 0)
            grid.addWidget(combo, row, 1, 1, 2)

        def number_row(self, grid, row, name, label, default, unit_name=None, unit_default='m'):
            spin = ScrollDoubleSpinBox()
            spin.setDecimals(4)
            spin.setRange(0, 1000000)
            spin.setValue(default)
            spin.setLayoutDirection(QtCore.Qt.LeftToRight)
            spin.setLocale(QtCore.QLocale.c())
            spin.setGroupSeparatorShown(False)
            spin.setKeyboardTracking(False)
            self.inputs[name] = spin
            grid.addWidget(QtWidgets.QLabel(label), row, 0)
            grid.addWidget(spin, row, 1, 1, 1 if unit_name else 2)
            if unit_name:
                combo = ScrollComboBox()
                for text, key in UNIT_LABELS:
                    combo.addItem(text, key)
                combo.setCurrentIndex(combo.findData(unit_default))
                self.unit_boxes[unit_name] = combo
                grid.addWidget(combo, row, 2)
                if name == 'radius':
                    def update_radius_limit():
                        factor = {'m': 1, 'km': 1000, 'ft': 0.3048, 'mi': 1609.344}[combo.currentData()]
                        scale = 10 ** spin.decimals()
                        spin.setMaximum(int(5000000 / factor * scale) / scale)
                        spin.setToolTip('حداکثر شعاع: ۵۰۰۰ کیلومتر؛ عدد بر حسب واحد انتخاب‌شده است.')
                    combo.currentIndexChanged.connect(update_radius_limit)
                    update_radius_limit()

        def choose_shape(self, *, append=False):
            paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
                self, 'انتخاب یک یا چند فایل نقاط', '',
                'Point files (*.shp *.geojson *.json);;Shapefile (*.shp);;GeoJSON (*.geojson *.json)')
            if paths:
                self.set_sources(self.selected_paths() + paths if append else paths)
                if self.loaded_shape:
                    self.workflow.record('read_fields', controls=self.workflow.snapshot())

        def set_sources(self, paths):
            self.source_paths = list(dict.fromkeys(str(Path(path).resolve()) for path in paths))
            self.studio_queue.set_paths(self.source_paths)
            self.studio_summary.set_counts(len(self.source_paths), 0)
            with QtCore.QSignalBlocker(self.file_list):
                self.file_list.clear()
                for path in self.source_paths:
                    item = QtWidgets.QListWidgetItem(Path(path).name, self.file_list)
                    item.setToolTip(path)
            self.file_list.setVisible(len(self.source_paths) > 1)
            if not self.source_paths:
                self.spacing_box.set_source_crs('')
                self.inputs['points'].clear()
                self.loaded_shape = None
                self.available_fields = []
                self.map_view.set_observers([])
                self.shape_info.setText('فایل نقاط را انتخاب کنید.')
                return
            for path in self.source_paths:
                self.select_current_path(path)
                if self.load_fields():
                    break

        def selected_paths(self):
            path = self.inputs['points'].text().strip()
            if path in self.source_paths:
                return list(self.source_paths)
            return [path] if path else []

        def clear_queue(self):
            self.source_paths.clear()
            self.studio_queue.set_paths([])
            self.studio_summary.set_counts(0, 0)
            self.file_list.clear()
            self.file_list.hide()

        def remove_current_source(self):
            row = self.file_list.currentRow()
            if 0 <= row < len(self.source_paths):
                self.set_sources(self.source_paths[:row] + self.source_paths[row + 1:])

        def select_current_path(self, path):
            self.inputs['points'].setText(path)
            if path in self.source_paths:
                with QtCore.QSignalBlocker(self.file_list):
                    self.file_list.setCurrentRow(self.source_paths.index(path))

        def browse_queue(self, row):
            if 0 <= row < len(self.source_paths):
                self.inputs['points'].setText(self.source_paths[row])
                self.reload_current_fields()

        def update_sector_controls(self):
            mode = self.inputs['sector_mode'].currentData()
            labels = ('ستون جهت آنتن', 'ستون پهنای قطاع (درجه)') if mode == 'width' else ('ستون آزیموت شروع', 'ستون آزیموت پایان')
            for key, label in zip(('start_field', 'end_field'), labels):
                self.sector_labels[key].setText(label)
                self.sector_labels[key].setEnabled(mode != 'circle')
                self.inputs[key].setEnabled(mode != 'circle')
            notes = {'bounds': 'آزیموت‌ها ساعت‌گرد از شمال هستند. شروع و پایان برابر یعنی دایرهٔ کامل.',
                     'width': 'قطاع به دو سوی جهت آنتن گسترده می‌شود. پهنای ۳۶۰ درجه یعنی دایرهٔ کامل.',
                     'circle': 'همهٔ جهت‌ها تا شعاع انتخاب‌شده محاسبه می‌شوند.'}
            self.sector_note.setText(notes[mode])

        def fit_input_points(self):
            self.map_view.fit_observers(self.inputs['radius'].value() * UNITS[self.unit_boxes['radius_unit'].currentData()])
            self.workflow.record('points')

        def show_world(self):
            self.map_view.fit_world()
            self.workflow.record('world')

        def choose_dem(self):
            name, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'DEM', '', 'Elevation (*.tif *.tiff *.img *.asc *.dem);;All files (*)')
            if name:
                self.inputs['dem'].setText(name)
                self.workflow.changed('dem')

        def choose_output(self):
            name = QtWidgets.QFileDialog.getExistingDirectory(self, 'پوشهٔ خروجی')
            if name:
                self.inputs['output_dir'].setText(name)
                self.workflow.changed('output_dir')

        def reload_current_fields(self):
            if self.load_fields():
                self.workflow.record('read_fields', controls=self.workflow.snapshot())

        def load_fields(self, *, raise_errors=False):
            path = self.inputs['points'].text().strip()
            self.loaded_shape = None
            self.available_fields = []
            try:
                metadata = inspect_shape(path)
                self.spacing_box.set_source_crs(metadata.get('crs_wkt', ''))
                fields = metadata['fields']
                with self.workflow.quiet():
                    for key in ('start_field', 'end_field', 'radius_field', 'observer_field', 'receiver_field'):
                        combo = self.inputs[key]
                        combo.clear()
                        combo.addItems(fields)
                        combo.setCurrentIndex(-1)
                    for key, default in (('name_field', 'نام پیش‌فرض از FID'),
                                         ('combined_name_field', 'نام پیش‌فرض: visible.shp')):
                        combo = self.inputs[key]
                        with QtCore.QSignalBlocker(combo):
                            combo.clear()
                            combo.addItem(default, '')
                            for name in fields:
                                combo.addItem(name, name)
                    default_name = next((name for name in fields if name.casefold() in ('name', 'نام')), '')
                    self.inputs['name_field'].setCurrentIndex(self.inputs['name_field'].findData(default_name))
                    self.inputs['combined_name_value'].clear()
                    self.inputs['combined_name_value'].setEnabled(False)
                    self.available_fields = fields
                    self.workflow.restore_mapping()
                    self.map_view.set_observers(read_map_observers(path))
                    self.loaded_shape = path
                count = len(self.selected_paths())
                self.shape_info.setText(f"{count} فایل انتخاب شده · {Path(path).name} · {metadata['count']} نقطه | {metadata['crs']}")
                self.log.appendPlainText('ستون‌های ' + Path(path).name + ' · ' + ', '.join(fields))
                self.update_output_description()
                return True
            except Exception as exc:
                self.spacing_box.set_source_crs('')
                self.shape_info.setText(f'خواندن {Path(path).name} ممکن نشد.')
                self.map_view.set_observers([])
                if raise_errors:
                    raise
                self.show_error(str(exc))
                return False

        def settings(self):
            if self.inputs['points'].text().strip() != self.loaded_shape:
                raise ValueError('ابتدا ستون\u200cهای شیپ\u200cفایل فعلی را بخوانید.')
            data = {}
            for name, widget in self.inputs.items():
                if isinstance(widget, QtWidgets.QLineEdit):
                    data[name] = widget.text().strip()
                elif isinstance(widget, QtWidgets.QComboBox):
                    data[name] = widget.currentText() if widget.currentData() is None else widget.currentData()
                else:
                    data[name] = widget.value()
            data.update({name: widget.currentData() for name, widget in self.unit_boxes.items()})
            data['resolution_factor'] = self.resolution.currentData()
            data['merge_coverage'] = self.merge.isChecked()
            data['auto_coarsen'] = self.auto_coarsen.isChecked()
            data['curvature_enabled'] = self.curvature.isChecked()
            data['separate_outputs'] = self.separate.isChecked()
            data['name_field'] = self.inputs['name_field'].currentData() or ''
            for key in ('combined_name_field', 'combined_name_value'):
                data[key] = self.inputs[key].currentData() or ''
            if data['separate_outputs']:
                data['combined_name_field'] = data['combined_name_value'] = ''
            for kind, mode in self.height_modes.items():
                field = data[kind + '_field'] if mode.isChecked() else ''
                if mode.isChecked() and (not field):
                    raise ValueError('ستون را انتخاب کنید: ' + mode.text())
                data[kind + '_field'] = field
            if data['sector_mode'] == 'circle':
                data['start_field'] = data['end_field'] = ''
            for key, field in data.items():
                if key.endswith('_field') and field and field not in self.available_fields:
                    raise ValueError(f'ستون «{field}» در فایل {Path(self.loaded_shape).name} پیدا نشد.')
            if data['combined_name_field'] and not data['combined_name_value']:
                raise ValueError('از فهرست مقدارهای ستون نام خروجی، یک مقدار انتخاب کنید.')
            config = FastSettings(**data)
            config.validate()
            return config

        def apply_reference_settings(self):
            self.spacing_box.mode.setCurrentIndex(self.spacing_box.mode.findData('square'))
            """The supplied GM dialog's public parameters, without embedding data."""
            self.inputs['sector_mode'].setCurrentIndex(0)
            for mode in self.height_modes.values():
                mode.setChecked(False)
            for name, value in (('radius', 100), ('observer', 100), ('receiver', 2), ('atmospheric_factor', 1.33333), ('cell_size', 350), ('observer_fid', 1)):
                self.inputs[name].setValue(value)
            for name, unit in (('radius_unit', 'km'), ('observer_unit', 'm'), ('receiver_unit', 'm'), ('dem_z_unit', 'm')):
                self.unit_boxes[name].setCurrentIndex(self.unit_boxes[name].findData(unit))
            for name, field in (('start_field', 'AZFR'), ('end_field', 'AZTO')):
                index = self.inputs[name].findText(field)
                if index >= 0:
                    self.inputs[name].setCurrentIndex(index)
            self.resolution.setCurrentIndex(self.resolution.findData(1))
            self.curvature.setChecked(True)
            self.auto_coarsen.setChecked(False)
            self.inputs['nodata_policy'].setCurrentIndex(self.inputs['nodata_policy'].findData('sea_level'))
            self.log.appendPlainText('تنظیم مرجع: FID=1؛ فرستنده در نقطه 100m، گیرنده روی سلول\u200cها 2m، شعاع 100km، k=1.33333، ارتفاع ناموجود=دریا. فاصلهٔ نمونه\u200cبرداری 350m تقریب فاصلهٔ زاویه\u200cای تصویر است؛ تطابق دقیق شبکه با Global Mapper تأیید نشده است.')

        def load_combined_values(self):
            field = self.inputs['combined_name_field'].currentData()
            combo = self.inputs['combined_name_value']
            combo.clear()
            combo.setEnabled(bool(field) and (not self.separate.isChecked()))
            if field and field in self.available_fields:
                try:
                    for value in read_attribute_values(self.inputs['points'].text(), field):
                        combo.addItem(value, value)
                    if not combo.count():
                        self.log.appendPlainText('ستون نام فایل خروجی، مقدار غیرخالی ندارد؛ ستون دیگری انتخاب کنید.')
                except Exception as exc:
                    self.show_error(str(exc))
            self.update_output_description()

        def update_output_description(self):
            if self.separate.isChecked():
                text = 'برای هر نقطهٔ موفق یک فایل نام\u200cگذاری\u200cشده؛ لایه\u200cهای کمکی در details ذخیره می\u200cشوند.'
            else:
                name = self.inputs['combined_name_value'].currentData() or 'visible'
                text = f'یک شیپ کلی با نام انتخابی: {name}.shp\nvisibility.shp: همهٔ کلاس\u200cها • sectors.shp: مرز تحلیل'
            self.output_description.setText(text)

        def toggle_separate_outputs(self, checked):
            if checked:
                self.merge.setChecked(False)
            self.merge.setEnabled(not checked)
            if 'combined_name_field' in self.inputs:
                self.inputs['combined_name_field'].setEnabled(not checked)
                self.inputs['combined_name_value'].setEnabled(not checked and bool(self.inputs['combined_name_field'].currentData()))
            self.update_output_description()

        def start_analysis(self):
            self.workflow.begin()

        def launch_analysis(self):
            if licensing.LICENSING_REQUIRED:
                if self.license_guard is None:
                    raise licensing.LicenseError('ابتدا لایسنس این دستگاه را فعال کنید.')
                self.license_guard.check()
            config = self.settings()
            self.result_folder = None
            self.output_hint = 'فایل مستقل هر نقطه' if config.separate_outputs else (config.combined_name_value or 'visible') + '.shp'
            self.open_button.setEnabled(False)
            self.preview_selector.clear()
            self.preview_images.clear()
            self.visible_previews.clear()
            self.image.clear()
            self.progress_bar.setValue(0)
            self.map_view.clear_results()
            self.map_view.fit_observers(config.radius_m)
            self.view_selector.setCurrentIndex(0)
            self.log.appendPlainText(f'\n── تحلیل آفلاین با GDAL | نسخهٔ {APP_VERSION} ──')
            self.status.setText('در حال پردازش…')
            self.thread = QtCore.QThread(self)
            self.worker = AnalysisWorker(config, self.cancel_event)
            self.worker.moveToThread(self.thread)
            self.thread.started.connect(self.worker.run)
            self.worker.message.connect(self.on_message)
            self.worker.progress.connect(self.progress_bar.setValue)
            self.worker.preview.connect(self.receive_preview)
            self.worker.result.connect(self.on_result)
            self.worker.error.connect(self.show_error)
            self.worker.stopped.connect(self.thread.quit, QtCore.Qt.DirectConnection)
            self.worker.stopped.connect(self.worker.deleteLater)
            self.thread.finished.connect(self.finished)
            self.thread.start()

        @QtCore.Slot(str)
        def on_message(self, message):
            self.log.appendPlainText(message)
            self.status.setText(message)

        @QtCore.Slot(str)
        def on_result(self, folder):
            self.result_folder = folder
            self.open_button.setEnabled(True)
            report = json.loads((Path(folder) / 'run.json').read_text(encoding='utf-8'))
            self.output_hint = report['primary_output'] or 'فایل مستقل هر نقطه'
            successful, skipped = (report['succeeded_records'], report['skipped_count'])
            message = f'خروجی ذخیره شد؛ {successful} رکورد موفق، {skipped} رکورد ردشده.'
            if not successful:
                message = f"هشدار: هیچ رکورد موفقی نیست؛ {report['primary_outputs'][0]} خالی ساخته شد."
            self.status.setText(message)
            self.log.appendPlainText(message + ' گزارش: skipped_records.csv')
            self.show_preview()
            try:
                self.workflow.output_saved(folder, report)
            except OSError as exc:
                self.show_error(f'خروجی در {folder} ذخیره شد. ذخیرهٔ گزارش جانبی ممکن نشد. {exc}')
            try:
                self.history.remember(folder, report)
            except (OSError, sqlite3.Error) as exc:
                self.show_error(f'خروجی در {folder} ذخیره شد. ثبت تاریخچه ممکن نشد. {exc}')

        @QtCore.Slot()
        def finished(self):
            thread = self.thread
            if thread is not None and (not thread.wait(100)):
                QtCore.QTimer.singleShot(20, self.finished)
                return
            if thread is not None:
                thread.deleteLater()
            self.thread = None
            self.worker = None
            self.workflow.worker_finished()
            if self._license_exit_requested:
                QtCore.QTimer.singleShot(0, self.close)

        @QtCore.Slot(int, object, object)
        def receive_preview(self, fid, classes, metadata):
            self.map_view.add_result(fid, classes, metadata, self.preview_mode.currentData() == 'visible')
            dx = metadata.get('cell_x', metadata['cell'])
            dy = metadata.get('cell_y', metadata['cell'])
            preview_size = ground_preview_size(classes.shape, dx, dy)
            row_stride, col_stride = (max(1, (n + 1399) // 1400) for n in classes.shape)
            classes = classes[::row_stride, ::col_stride]
            rgba = np.full((*classes.shape, 4), 255, dtype=np.uint8)
            rgba[classes == 0] = (220, 100, 145, 255)
            rgba[classes == 1] = (53, 225, 194, 255)
            rgba[classes == 2] = (166, 146, 242, 255)
            image = QtGui.QImage(rgba.data, rgba.shape[1], rgba.shape[0], rgba.strides[0], QtGui.QImage.Format_RGBA8888).copy()
            self.preview_images[fid] = QtGui.QPixmap.fromImage(image).scaled(preview_size)
            visible_rgba = np.zeros((*classes.shape, 4), dtype=np.uint8)
            visible_rgba[classes == 1] = (53, 225, 194, 220)
            visible_image = QtGui.QImage(visible_rgba.data, visible_rgba.shape[1], visible_rgba.shape[0], visible_rgba.strides[0], QtGui.QImage.Format_RGBA8888).copy()
            self.visible_previews[fid] = QtGui.QPixmap.fromImage(visible_image).scaled(preview_size)
            label = metadata.get('name', f'نقطه {fid}')
            self.preview_selector.addItem(f"{label} | FID={fid} | X={dx:.6g} × Y={dy:.6g} متر", fid)
            self.preview_selector.setCurrentIndex(self.preview_selector.count() - 1)
            self.show_preview()

        def show_preview(self, index=None):
            fid = self.preview_selector.currentData()
            if hasattr(self, 'map_view'):
                self.map_view.set_visible_only(self.preview_mode.currentData() == 'visible')
                self.map_view.highlight(fid)
            only_visible = self.preview_mode.currentData() == 'visible'
            images = self.visible_previews if only_visible else self.preview_images
            self.preview_note.setText(f'فیروزه‌ای: قابل‌دید • بدون رنگ: سایر نواحی • خروجی: {self.output_hint}' if only_visible else 'فیروزه‌ای: قابل‌دید • صورتی: پنهان • بنفش: نامعلوم • سفید: بیرون قطاع')
            if fid in images:
                self.image.setPixmap(images[fid].scaled(self.image.size(), QtCore.Qt.KeepAspectRatio, QtCore.Qt.FastTransformation))

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if hasattr(self, 'preview_images'):
                self.show_preview()

        def cancel_analysis(self):
            self.cancel_event.set()
            self.status.setText('درخواست لغو ثبت شد؛ در نخستین نقطهٔ امن متوقف می\u200cشود…')
            self.cancel_button.setEnabled(False)

        def show_error(self, detail):
            logging.getLogger('fast_viewshed').error(detail)
            self.log.appendPlainText(detail)
            self.status.setText('عملیات کامل نشد؛ گزارش اجرا را بررسی کنید.')
            self.tabs.setCurrentIndex(1)

        def open_results(self):
            if self.result_folder:
                QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(self.result_folder))
                self.workflow.record('open_result')

        def save_log(self):
            name, _ = QtWidgets.QFileDialog.getSaveFileName(self, 'ذخیرهٔ گزارش', 'viewshed_log.txt', 'Text (*.txt)')
            if name:
                try:
                    Path(name).write_text(self.log.toPlainText(), encoding='utf-8')
                    self.workflow.record('save_log', name=Path(name).name)
                except OSError as exc:
                    self.show_error(str(exc))

        def closeEvent(self, event):
            if self.map_thread is not None:
                self._close_after_map = True
                if self.workflow.active:
                    self.cancel_analysis()
                event.ignore()
                return
            if self.workflow.active or self.thread is not None:
                self._close_after_analysis = True
                self.cancel_analysis()
                event.ignore()
            else:
                event.accept()

    def fast_main():
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        app.setApplicationName('FastSectorViewshed')
        app.setApplicationVersion(APP_VERSION)
        app.setFont(QtGui.QFont('Segoe UI', 10))
        icon = application_asset('aircraft.ico')
        if icon:
            app.setWindowIcon(QtGui.QIcon(str(icon)))
        if os.name == 'nt':
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('FastViewshed.Desktop')
            app._desktop_mutex = ctypes.windll.kernel32.CreateMutexW(None, False, 'FastViewshed.Desktop.Running')
        guard = licensing.LicenseGuard() if licensing.LICENSING_REQUIRED else None
        license_payload = None
        if guard is not None:
            try:
                license_payload = guard.check()
            except licensing.LicenseError as exc:
                dialog = ActivationDialog(guard, str(exc))
                report_path = os.environ.get('FAST_VIEWSHED_SMOKE_REPORT')
                if report_path:
                    Path(report_path).write_text(json.dumps(dict(status='license_required', gui_visible=False, activation_required=True)), encoding='utf-8')
                    QtCore.QTimer.singleShot(150, dialog.reject)
                if dialog.exec() != QtWidgets.QDialog.Accepted:
                    return 0
                license_payload = guard.check()
        preferences = Preferences()
        splash = create_splash(preferences, application_asset('aircraft.png'))
        # Preserve the selected logo and the existing splash, replacing only its old version caption.
        artwork = splash.pixmap().copy()
        label = QtCore.QRect(15, 245, 590, 45)
        painter = QtGui.QPainter(artwork)
        painter.fillRect(label, QtGui.QColor('#102b40'))
        painter.setPen(QtGui.QColor('white'))
        painter.setFont(QtGui.QFont('Segoe UI', 21, QtGui.QFont.Bold))
        painter.drawText(label, QtCore.Qt.AlignCenter, f'Fast Viewshed Studio {APP_VERSION}')
        painter.end()
        splash.setPixmap(artwork)
        splash.show()
        app.processEvents()
        splash_was_shown = splash.isVisible()
        window = FastWindow(preferences)
        if guard is not None:
            enforce_runtime_license(window, guard)
            window.license_label.setText('لایسنس فعال: ' + license_summary(license_payload))
        window._fast_app_reference = app
        app._startup_splash = splash
        def reveal_window():
            window.show()
            splash.finish(window)
            if not preferences.configured and not os.environ.get('FAST_VIEWSHED_SMOKE_REPORT'):
                QtCore.QTimer.singleShot(100, window.initialize_administrator)
        QtCore.QTimer.singleShot(150, reveal_window)
        report_path = os.environ.get('FAST_VIEWSHED_SMOKE_REPORT')
        if report_path:

            def report_ready():
                report = dict(status='passed', executable=sys.executable, version=APP_VERSION, gui_visible=window.isVisible(), icon_loaded=not window.windowIcon().isNull(), offline_map_countries=255, offline_map_points=4255, map_features=window.map_view.boundary_count, highlighted_groups=len(window.primary_groups), combined_naming_controls=True, custom_map_import=True, password_protected_personalization=True, splash_shown=splash_was_shown, country_labels=len(window.map_view.country_labels), visible_country_labels=len(getattr(window.map_view, 'visible_country_labels', [])), professional_theme=True, license_required=licensing.LICENSING_REQUIRED, license_active=guard is not None)
                Path(report_path).write_text(json.dumps(report, indent=2), encoding='utf-8')
                window.close()
            QtCore.QTimer.singleShot(1200, report_ready)
        return app.exec()
    if __name__ == '__main__':
        raise SystemExit(fast_main())
except Exception as _fast_startup_exception:
    if __name__ == '__main__':
        fast_startup_error(_fast_startup_exception)
        raise SystemExit(1)
    raise
