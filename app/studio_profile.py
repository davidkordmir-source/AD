"""Local display preferences. Never inspect licenses, projects or unrelated files."""
import json
import math
import os
from pathlib import Path
import re
import tempfile

NAME = 'desktop_settings.json'
VERSIONED = ('3.7.1', '3.7.0')
MAX_BYTES = 1024 * 1024


class ProfileError(ValueError):
    """Safe to show in the local startup dialog."""


def location(folder=None, *, inherit=False):
    folder = Path(folder or os.environ['FAST_VIEWSHED_PROFILE'])
    target = folder / NAME
    if inherit and folder.name == 'Current' and folder.parent.name == 'FastViewshedStudio':
        for path in (target, *(folder.parent / release / NAME for release in VERSIONED)):
            # A broken, protected profile must not be silently replaced.
            try:
                path.lstat()
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise ProfileError('پوشهٔ تنظیمات خوانده نشد. دسترسی حساب فعلی را بررسی کنید.') from exc
            return path
    return target


def _invalid():
    return ProfileError('تنظیمات محلی سالم نیست. فایل قبلی نگه داشته شد. از نسخهٔ پشتیبان معتبر تنظیمات استفاده کنید.')


def validate_admin(admin):
    if not isinstance(admin, dict):
        raise _invalid()
    count = admin.get('iterations')
    # Keep previous valid password records. Never substitute a default password.
    if (type(count) is not int or not 1 <= count <= 5000000
            or not isinstance(admin.get('salt'), str)
            or not re.fullmatch(r'(?:[0-9a-fA-F]{2}){8,128}', admin['salt'])
            or not isinstance(admin.get('hash'), str)
            or not re.fullmatch(r'[0-9a-fA-F]{64}', admin['hash'])):
        raise _invalid()
    return admin


def check_path(path):
    if (path.is_symlink() or path.parent.is_symlink()
            or getattr(path, 'is_junction', lambda: False)()
            or getattr(path.parent, 'is_junction', lambda: False)()):
        raise ProfileError('برای حفظ فایل اصلی، تنظیمات از مسیر پیوندی خوانده یا نوشته نشد.')


def read_profile(path):
    check_path(path)
    try:
        info = path.stat()
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise ProfileError('خواندن فایل تنظیمات ممکن نیست. دسترسی پوشه را بررسی کنید.') from exc
    if not path.is_file() or info.st_size > MAX_BYTES:
        raise _invalid()
    try:
        with path.open('rb') as stream:
            data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise _invalid()
        def finite(value):
            raise ValueError('Non-finite preference')
        def checked_float(text):
            parsed = float(text)
            if not math.isfinite(parsed):
                return finite(text)
            return parsed
        def unique(items):
            result = dict(items)
            if len(result) != len(items):
                raise ValueError('Duplicate preference')
            return result
        parsed = json.loads(data, parse_constant=finite, parse_float=checked_float, object_pairs_hook=unique)
    except (ValueError, UnicodeError, RecursionError, OSError) as exc:
        raise _invalid() from exc
    if not isinstance(parsed, dict):
        raise _invalid()
    if 'admin' in parsed:
        validate_admin(parsed['admin'])
    return parsed


def display_settings(defaults, raw):
    """Use a safe display value without overwriting a corrupt optional setting."""
    ui = defaults.copy()
    if not isinstance(raw, dict):
        return ui
    title = raw.get('title')
    if isinstance(title, str) and 0 < len(title.strip()) <= 160 and title.replace('\u200c', '').isprintable():
        ui['title'] = title.strip()
    size = raw.get('font_size')
    if type(size) is int and 11 <= size <= 20:
        ui['font_size'] = size
    for name, old in defaults.items():
        value = raw.get(name)
        if (isinstance(old, str) and old.startswith('#') and isinstance(value, str)
                and re.fullmatch(r'#[0-9A-Fa-f]{6}', value)):
            ui[name] = value
    if isinstance(raw.get('logo'), str):
        ui['logo'] = raw['logo']
    return ui


def previous_document(info):
    # A missing optional document does not prevent the main window from opening.
    if not isinstance(info, dict) or not isinstance(info.get('path'), str):
        return None
    try:
        file = Path(info['path'])
        if not file.is_absolute() or not file.is_file():
            return None
    except (OSError, ValueError):
        return None
    return info


def save_profile(path, values):
    check_path(path)
    if not isinstance(values, dict):
        raise _invalid()
    if 'admin' in values:
        validate_admin(values['admin'])
    raw = json.dumps(values, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')
    if len(raw) > MAX_BYTES:
        raise ProfileError('حجم تنظیمات بیشتر از حد مجاز است. فایل قبلی حفظ شد.')
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='settings_', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
