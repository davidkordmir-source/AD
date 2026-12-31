"""Two-process, synthetic-only issuer interop test for disposable GitHub Windows."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from unittest.mock import patch


def failure(kind, _exc, tb):
    # Qt slots also use sys.excepthook. No exception message, path or file data.
    line = 0
    while tb:
        if tb.tb_frame.f_code.co_filename == __file__:
            line = tb.tb_lineno
        tb = tb.tb_next
    print('FAIL issuer client QA', kind.__name__, line, flush=True)


def main():
    env = os.environ
    if not (__debug__ and sys.flags.isolated and sys.dont_write_bytecode and
            len(sys.argv) == 4 and sys.argv[3] in ('prepare', 'verify') and
            os.name == 'nt' and sys.maxsize > 2**32 and
            env.get('HOSTED') == 'github-hosted' and env.get('GITHUB_ACTIONS') == 'true' and
            env.get('RUNNER_OS') == 'Windows' and
            env.get('GITHUB_REPOSITORY', '').lower() == 'davidkordmir-source/ad'):
        raise RuntimeError('Disposable Windows required')
    # Reject remote paths before any Windows filesystem access.
    paths = [Path(x) for x in (*sys.argv[1:3], env['GITHUB_WORKSPACE'], env['RUNNER_TEMP'])]
    assert all(p.is_absolute() and re.fullmatch('[A-Za-z]:', p.drive) for p in paths)
    program, fixtures, *roots = (p.resolve(strict=True) for p in paths)
    phase = sys.argv[3]
    assert fixtures.is_dir() and program.is_dir() and any(p in fixtures.parents for p in roots)
    assert fixtures != program and program not in fixtures.parents
    assert not str(fixtures).startswith('\\\\') and not str(program).startswith('\\\\')

    def read(name, limit=32768):
        path = fixtures / name
        info = path.lstat()
        assert stat.S_ISREG(info.st_mode) and info.st_nlink == 1
        assert not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
        assert 0 < info.st_size <= limit and path.resolve(strict=True).parent == fixtures
        return json.loads(path.read_bytes())

    key = read('public_key.json', 8192)
    assert set(key) == {'version', 'product', 'algorithm', 'modulus', 'exponent'}
    assert key['version'] == 1 and key['product'] == 'FastViewshed'
    assert key['algorithm'] == 'RSA3072-SHA256' and key['exponent'] == 'AQAB'
    assert len(base64.b64decode(key['modulus'], validate=True)) == 384
    os.environ.update(QT_QPA_PLATFORM='windows', PROJ_NETWORK='OFF')
    sys.path.insert(0, str(program))
    from PySide6 import QtCore as C, QtWidgets as W
    from licensing import LicenseError, LicenseGuard, LICENSING_REQUIRED
    version = (program / 'VERSION.txt').read_text(encoding='utf-8-sig').strip()
    assert version in ('3.7.2','3.7.3','3.7.4','3.7.5')
    bilingual = version in ('3.7.3','3.7.4','3.7.5')
    if bilingual:
        from license_dialog import ActivationDialog
        from studio_language import english
    else:
        from types import ModuleType
        # Take the original stylesheet literals only. Do not execute the GIS UI module.
        text = (program / 'professional_ui.py').read_text(encoding='utf-8-sig')
        styles = re.findall(r"^(?:STYLE|QWORKSPACE_TERRAIN_STYLE) \+?= '''(.*?)^'''", text, re.M | re.S)
        assert styles and 'professional_ui' not in sys.modules
        style = ModuleType('professional_ui')
        style.STYLE = ''.join(styles)
        sys.modules['professional_ui'] = style
        try:
            from license_dialog import ActivationDialog
        finally:
            del sys.modules['professional_ui']
    assert 'professional_ui' not in sys.modules
    assert LICENSING_REQUIRED and 'FastViewshed_GUI' not in sys.modules and 'osgeo' not in sys.modules
    app = W.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    assert app.platformName() == 'windows'
    unexpected = []

    def stop_modal():
        modal = app.activeModalWidget()
        if isinstance(modal, (W.QMessageBox, W.QFileDialog)):
            unexpected.append(True)
            modal.reject()

    # A future unexpected modal must fail the test instead of blocking the runner.
    watcher = C.QTimer()
    watcher.timeout.connect(stop_modal)
    watcher.start(100)

    def synthetic(label):
        return hashlib.sha256(('FVS-only-in-disposable-QA:' + label).encode('ascii')).hexdigest()

    t0 = 1_800_000_000
    clock = [t0]
    cases = [('timed', 'نمونه آفلاین', 37, sorted([synthetic('mac-a'), synthetic('mac-b')])),
             ('unlimited', 'Example Owner', None, [])]

    def exercise(guard, path, *, save=False, accept=True):
        dialog = ActivationDialog(guard)
        try:
            dialog.show()
            app.processEvents()
            assert dialog.isVisible() and dialog.import_button.isEnabled()
            if bilingual:
                assert dialog.identity.isReadOnly() and dialog.identity.text() == guard.device
                assert dialog.identity.layoutDirection() == C.Qt.LeftToRight
                before = english()
                dialog.language_button.click()
                app.processEvents()
                assert english() != before and dialog.import_button.isDefault()
                assert display.read_text(encoding='utf-8') == ('en' if english() else 'fa')
                assert dialog.layoutDirection() == (C.Qt.LeftToRight if english() else C.Qt.RightToLeft)
                assert dialog.windowTitle().startswith('Activation' if english() else 'فعال‌سازی')
                assert dialog.identity.text() == guard.device and dialog.identity.layoutDirection() == C.Qt.LeftToRight
                assert dialog.request_button.text().startswith('Save' if english() else 'ذخیره')
            if save:
                assert not os.path.lexists(path)
                button = dialog.request_button if bilingual else next(
                    b for b in dialog.findChildren(W.QPushButton) if b.text().startswith('ذخیره'))
                picker = 'getSaveFileName'
            else:
                button, picker = dialog.import_button, 'getOpenFileName'
            with patch.object(W.QFileDialog, picker, return_value=(str(path), '')) as chooser:
                button.click()
                app.processEvents()
                chooser.assert_called_once()
            assert not unexpected
            if save:
                assert read(path.name) == guard.request() and not guard.active_path.exists()
            elif accept:
                assert dialog.result() == W.QDialog.Accepted and not dialog.isVisible()
            else:
                assert dialog.result() != W.QDialog.Accepted and dialog.isVisible() and dialog.message.text()
                if bilingual:
                    failure_notice = dialog.message.text()
                    dialog.language_button.click()
                    app.processEvents()
                    assert english() == before and dialog.message.text() != failure_notice
                    assert dialog.isVisible() and dialog.result() != W.QDialog.Accepted
        finally:
            dialog.close()
            dialog.deleteLater()
            app.processEvents()

    def expired(callback):
        try:
            callback()
        except LicenseError as exc:
            assert exc.code == 'expired'
        else:
            raise AssertionError('Expiry required')

    with tempfile.TemporaryDirectory(prefix='client-test-', dir=fixtures) as scratch:
        root = Path(scratch)
        os.environ.update(LOCALAPPDATA=scratch, APPDATA=scratch)
        display = root / 'FastViewshedStudio' / 'Display' / 'language.txt'
        assert not display.exists()

        def client(name, device, macs):
            guard = LicenseGuard(key=key, folder=root / name, device=device, macs=macs,
                                 clock=lambda: clock[0], monotonic=lambda: clock[0] - t0,
                                 boot_source=lambda: None)
            assert not guard.use_registry and guard.folder.parent == root
            return guard

        issued = set()
        for label, customer, days, macs in cases:
            clock[0] = t0
            device = synthetic(label)
            guard = client(label, device, macs)
            request = fixtures / (label + '.fvrequest')
            license_file = fixtures / (label + '.fvlicense')
            if phase == 'prepare':
                assert not os.path.lexists(license_file)
                exercise(guard, request, save=True)
                continue
            assert read(request.name) == guard.request()
            doc = read(license_file.name)
            wrong = client(label + '-device', synthetic('other'), macs)
            exercise(wrong, license_file, accept=False)
            assert not wrong.active_path.exists() and not wrong.state_path.exists()
            if macs:
                wrong = client(label + '-mac', device, [synthetic('other-mac')])
                exercise(wrong, license_file, accept=False)
                assert not wrong.active_path.exists() and not wrong.state_path.exists()
            raw = base64.b64decode(doc['payload'], validate=True)
            claims = json.loads(raw)
            for name, value in guard.request().items():
                assert claims[name] == value
            assert claims['customer'] == customer and claims['duration_days'] == days
            assert claims['license_id'] not in issued
            issued.add(claims['license_id'])
            # Still valid JSON, different signed bytes. Reject before any ledger entry.
            invalid = dict(doc, payload=base64.b64encode(raw + b' ').decode('ascii'))
            modified = root / (label + '-altered.fvlicense')
            modified.write_text(json.dumps(invalid), encoding='utf-8')
            exercise(guard, modified, accept=False)
            assert not guard.active_path.exists() and not guard.state_path.exists()
            exercise(guard, license_file)
            record = guard.check()
            expected = t0 + days * 86400 if days is not None else None
            assert record['activated_at'] == t0 and record['expires_at'] == expected
            assert record['customer'] == customer and record['license_id'] == claims['license_id']
            guard.deactivate(record['license_id'], confirmed=True)
            assert not guard.active_path.exists() and guard.state_path.exists()
            clock[0] += 7 * 86400
            # Re-open the same synthetic profile, as in a fresh app process.
            guard = client(label, device, macs)
            exercise(guard, license_file)
            record = guard.check()
            assert record['activated_at'] == t0 and record['expires_at'] == expected
            if days is None:
                clock[0] += 40_000 * 86400
                assert guard.check()['expires_at'] is None
            else:
                clock[0] = expected - 1
                assert guard.check()['expires_at'] == expected
                clock[0] = expected
                expired(guard.check)
                expired(lambda: guard.activate(license_file))
                exercise(guard, license_file, accept=False)
                expired(guard.check)
        assert len(issued) == (0 if phase == 'prepare' else 2)
    watcher.stop()
    assert not unexpected and 'FastViewshed_GUI' not in sys.modules and 'osgeo' not in sys.modules
    if phase == 'prepare':
        print('PASS native activation request buttons, two synthetic device identities, Persian/English persistence and direction')
    else:
        print('PASS native issuer interop, timed and unlimited, customer names, wrong device and MAC, altered bytes, reimport and expiry')


if __name__ == '__main__':
    sys.excepthook = failure
    try:
        main()
    except Exception:
        failure(*sys.exc_info())
        sys.exit(1)
