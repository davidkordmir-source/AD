"""Empty workspace, display preferences and disposable account UI. No GIS computation or user data."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('evidence', type=Path)
parser.add_argument('--program', type=Path)
args = parser.parse_args()
if not __debug__:
    raise RuntimeError('Assertions must be enabled.')
program = (args.program or Path(__file__).resolve().parents[2] / 'app').resolve()
out = args.evidence.resolve()
out.mkdir(parents=True, exist_ok=False)
native = (os.name == 'nt' and os.getenv('HOSTED') == 'github-hosted'
          and os.getenv('GITHUB_ACTIONS') == 'true' and os.getenv('RUNNER_OS') == 'Windows')
backend = 'windows' if native else 'offscreen'
os.environ.update(QT_QPA_PLATFORM=backend, PROJ_NETWORK='OFF', FAST_VIEWSHED_REDUCE_MOTION='1')
sys.path.insert(0, str(program))
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from licensing import LicenseGuard, LicenseError, LICENSING_REQUIRED
from license_dialog import ActivationDialog, enforce_runtime_license
from desktop_customization import Preferences, REQUIRE_EMBEDDED_LOGO, PersonalizationDialog, create_splash
from studio_profile import ProfileError, read_profile, save_profile, previous_document, location, NAME
import studio_profile

app = W.QApplication([])
app.setApplicationName('Fast Viewshed Studio Ultra')
app.setApplicationVersion('3.7.5')
app.setFont(G.QFont('Segoe UI', 10))
app.setQuitOnLastWindowClosed(False)
if os.name == 'nt' and not native:
    for font in ('segoeui.ttf', 'segoeuib.ttf', 'tahoma.ttf', 'tahomabd.ttf'):
        face = Path(os.environ['SystemRoot']) / 'Fonts' / font
        if face.is_file():
            G.QFontDatabase.addApplicationFont(str(face))
for label in ('Fast Viewshed', 'مدیریت مجوز'):
    line = G.QTextLayout(label, app.font())
    line.beginLayout()
    span = line.createLine()
    span.setLineWidth(440)
    line.endLayout()
    runs = line.glyphRuns()
    assert runs and all(all(i != 0 for i in r.glyphIndexes()) for r in runs), 'Missing Persian/Latin characters'
print('PASS text shaping in Latin and Persian, backend:', backend)
if args.program:
    app.setWindowIcon(G.QIcon(str(program / 'assets/aircraft.ico')))
    assert not app.windowIcon().isNull()
assert LICENSING_REQUIRED and REQUIRE_EMBEDDED_LOGO and app.platformName() == backend


def synthetic_claims():
    if os.name == 'nt':
        shell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        data = subprocess.check_output([str(shell), '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                                        '-File', str(Path(__file__).with_name('DisposableClaims.ps1'))],
                                       stderr=subprocess.DEVNULL, timeout=40)
        return json.loads(data)
    return json.load(sys.stdin)


def reject(fn, kind=LicenseError):
    try:
        fn()
    except kind as exc:
        return exc
    raise AssertionError('Expected rejection')


def preferences(root):
    folder = root / 'FastViewshedStudio'
    current = folder / 'Current'
    os.environ['FAST_VIEWSHED_PROFILE'] = str(current)
    stale = folder / '3.7.1' / NAME
    stale.parent.mkdir(parents=True)
    img = G.QImage(180, 120, G.QImage.Format_ARGB32)
    img.fill(G.QColor('#2476a4'))
    image = root / 'neutral.png'
    assert img.save(str(image))
    older = Preferences(folder=stale.parent, embedded_logo=image.read_bytes())
    password = secrets.token_urlsafe(18)
    older.set_password(password)
    older.data['ui'] = dict(title='Fast Viewshed', font_size=2500, accent='url(file)', map_fill='#6789a0')
    older.data['map'] = dict(path=str(root / 'absent'))
    older.save()
    old = stale.read_bytes()
    assert password.encode() not in old and location(current, inherit=True) == stale
    prefs = Preferences(embedded_logo=image.read_bytes())
    assert prefs.path == current / NAME and prefs.verify(password) and not prefs.verify(password + '!')
    assert prefs.ui['font_size'] == 12 and prefs.ui['accent'] != 'url(file)' and prefs.ui['map_fill'] == '#6789a0'
    assert previous_document(prefs.data['map']) is None
    for value in (None, [], {}, {'path': 3}, {'path': 'bad\0file'}, {'path': 'relative'}):
        assert previous_document(value) is None
    assert not prefs.path.exists()
    prefs.save()
    assert stale.read_bytes() == old and prefs.configured and prefs.logo_locked
    original = prefs.path.read_bytes()
    with patch.object(studio_profile.os, 'replace', side_effect=PermissionError()):
        reject(lambda: prefs.set_password(secrets.token_urlsafe(24)), PermissionError)
    assert prefs.verify(password) and original == prefs.path.read_bytes() and not list(current.glob('*.tmp'))
    for broken in (b'{', b'[]', b'\xff', b'{"ui":NaN}', b'{"scale":1e900}', b'{"admin":null,"admin":{}}', b'{"admin":null}', b'{"admin":{"iterations":0}}',
                   b'[' * 1500 + b']' * 1500, b' ' * (1024 * 1024 + 1)):
        prefs.path.write_bytes(broken)
        reject(lambda: Preferences(embedded_logo=image.read_bytes()), ProfileError)
        assert prefs.path.read_bytes() == broken and stale.read_bytes() == old
    prefs.path.write_bytes(original)
    dialog = PersonalizationDialog(prefs)
    dialog.show()
    preview(dialog, 'Preferences')
    assert dialog.logo_button.isHidden() and not dialog.logo_button.isEnabled()
    assert dialog.logo_label.text() == 'تصویر انتخابی مالک'
    group = dialog.findChild(W.QDialogButtonBox)
    assert {b.text() for b in group.buttons()} == {'ذخیره', 'انصراف'}
    assert all(not button.icon().isNull() for button in dialog.colors.values())
    with patch.object(W.QColorDialog, 'getColor', return_value=G.QColor('#1277ae')):
        dialog.colors['accent'].click()
    assert dialog.colors['accent'].text() == '#1277ae'
    dialog.resize(454, 318)
    preview(dialog, 'Preferences-small')
    assert dialog.rect().contains(group.geometry()) and group.isVisible()
    assert dialog.findChild(W.QScrollArea).verticalScrollBar().maximum() > 0
    before = json.dumps(prefs.data, sort_keys=True)
    dialog.confirm_password.setText(secrets.token_urlsafe(14))
    with patch.object(W.QMessageBox, 'warning', return_value=W.QMessageBox.Ok) as alert:
        group.button(W.QDialogButtonBox.Save).click()
        assert alert.called and dialog.isVisible()
    dialog.confirm_password.clear()
    for change_password in (False, True):
        if change_password:
            dialog.new_password.setText(secrets.token_urlsafe(20))
            dialog.confirm_password.setText(dialog.new_password.text())
        with patch.object(studio_profile.os, 'replace', side_effect=PermissionError()), \
                patch.object(W.QMessageBox, 'warning', return_value=W.QMessageBox.Ok) as alert:
            group.button(W.QDialogButtonBox.Save).click()
            assert alert.called and dialog.isVisible()
        assert json.dumps(prefs.data, sort_keys=True) == before
        assert prefs.verify(password) and prefs.path.read_bytes() == original
    group.button(W.QDialogButtonBox.Cancel).click()
    assert not dialog.isVisible() and prefs.path.read_bytes() == original
    accepted = PersonalizationDialog(prefs)
    accepted.show()
    app.processEvents()
    accepted.title.setText('Fast Viewshed')
    accepted.font_size.setValue(13)
    accepted.findChild(W.QDialogButtonBox).button(W.QDialogButtonBox.Save).click()
    assert not accepted.isVisible() and accepted.result() == W.QDialog.Accepted
    reloaded = Preferences(embedded_logo=image.read_bytes())
    assert reloaded.ui['font_size'] == 13 and reloaded.verify(password)
    assert reloaded.ui['accent'] != '#1277ae' and stale.read_bytes() == old
    print('PASS display dialog rejects mismatched confirmation, restores memory and disk on denial and saves the next change')
    from studio_splash import Opening
    sample = create_splash(prefs)
    assert isinstance(sample, Opening)
    sample.close()
    print('PASS inherited preferences, no reset, corrupt and oversized input, invalid optional settings, atomic write failure')
    return prefs


def verify_product_mark(widget, side):
    from studio_language import ProductMark
    mark = widget.findChild(ProductMark, 'studioIdentity')
    assert mark is not None and mark.isVisible() and mark.size() == C.QSize(side, side)
    assert not mark.pixmap().isNull() and not widget.windowIcon().isNull()
    # Deliver a real Qt DPI event at the current native scaling. The runner
    # exercises each of 100%, 125%, 150% and 200% in a separate process.
    with patch.object(mark, 'setPixmap', wraps=mark.setPixmap) as update:
        C.QCoreApplication.sendEvent(mark, C.QEvent(C.QEvent.DevicePixelRatioChange))
        image = update.call_args.args[0]
    expected = app.windowIcon().pixmap(mark.size(), mark.devicePixelRatioF())
    assert image.toImage() == expected.toImage()
    assert abs(image.width() - side * mark.devicePixelRatioF()) <= 1
    assert abs(image.height() - side * mark.devicePixelRatioF()) <= 1
    print('PASS fixed application mark', side, 'at scale', mark.devicePixelRatioF())


def preview(widget, name):
    # Let the queued resize pass finish before measuring the new layout.
    app.processEvents()
    C.QCoreApplication.sendPostedEvents(None, C.QEvent.LayoutRequest)
    app.processEvents()
    assert widget.isVisible()
    image = widget.grab().toImage()
    assert not image.isNull() and image.save(str(out / (name + '.png')), 'PNG')


def fixture_window(prefs):
    if args.program:
        import FastViewshed_GUI as gui
        assert gui.APP_VERSION == '3.7.5' and gui.APP_ID == 'FastViewshed.Studio.Ultra'
        # The workspace here has no map or project data. The installed
        # application mark is the sole asset needed by these UI assertions.
        assets = gui.application_asset
        with patch.object(gui, 'application_asset', lambda name: assets(name) if name == 'aircraft.ico' else None):
            window = gui.FastWindow(prefs)
        assert not window.windowIcon().isNull() and window.windowTitle().startswith(gui.APP_NAME)
        assert window.thread is None and window.map_thread is None
        return window
    window = W.QMainWindow()
    window.thread = None
    window.cancel_event = threading.Event()
    window.header = W.QFrame()
    window.setCentralWidget(window.header)
    window.license_label = W.QLabel()
    W.QHBoxLayout(window.header).addWidget(window.license_label)
    return window


def use_menu(window, guard, approve, replacement=None):
    # Click the real default-cancel dialog, observe the locked main window, then
    # choose a test document through the same import slot as the file picker.
    observed, errors = [], []
    def tick():
        modal = app.activeModalWidget()
        try:
            if isinstance(modal, W.QMessageBox) and not observed:
                assert modal.defaultButton() == modal.escapeButton()
                assert modal.buttonRole(modal.defaultButton()) == W.QMessageBox.RejectRole
                observed.append('confirm')
                if approve:
                    next(b for b in modal.buttons() if modal.buttonRole(b) == W.QMessageBox.DestructiveRole).click()
                else:
                    modal.defaultButton().click()
            elif isinstance(modal, ActivationDialog) and observed == ['confirm']:
                assert approve and not window.centralWidget().isEnabled()
                assert window._license_check_busy and not guard.active_path.exists() and guard.state_path.exists()
                reject(guard.check)
                observed.append('locked')
                if replacement is None:
                    modal.reject()
                else:
                    with patch.object(W.QFileDialog, 'getOpenFileName', return_value=(str(replacement), '')):
                        modal.import_button.click()
                    assert modal.result() == W.QDialog.Accepted
        except Exception as exc:
            errors.append(exc)
            modal.reject()
    driver = C.QTimer()
    driver.timeout.connect(tick)
    driver.start(30)
    def expire():
        errors.append(TimeoutError('Confirmation step stalled'))
        if app.activeModalWidget():
            app.activeModalWidget().reject()
    timeout = C.QTimer()
    timeout.setSingleShot(True)
    timeout.timeout.connect(expire)
    timeout.start(5000)
    window.license_deactivate_action.trigger()
    driver.stop()
    timeout.stop()
    if errors:
        raise errors[0]
    assert observed == (['confirm', 'locked'] if approve else ['confirm'])


def display_profile(root):
    import studio_language as display
    folder = root / 'Local' / 'FastViewshedStudio' / 'Display'
    display.initialize()
    assert not display.english() and not folder.exists()
    assert display.font_family() == 'Vazirmatn' and display._default['en'] == 'Inter'
    assert not display.set_language('xx') and not display.set_font('not-in-the-font-database')
    assert not folder.exists()
    folder.mkdir(parents=True)
    language, font = folder / 'language.txt', folder / 'font.txt'
    for value in (b'\xff', b'ar', b'x' * 513):
        language.write_bytes(value)
        font.write_bytes(value)
        assert display._load() == ('fa', '')
        assert language.read_bytes() == value and font.read_bytes() == value
    with patch.object(display.os, 'replace', side_effect=PermissionError()):
        assert not display.set_language('en') and not display.set_font('Inter')
        assert not list(folder.glob('*.tmp'))
        assert language.read_bytes() == value and font.read_bytes() == value
    assert not display.english() and display.font_family() == 'Vazirmatn'
    language.write_bytes(b'\xef\xbb\xbfen')
    font.write_bytes(b'Inter')
    assert display._load() == ('en', 'Inter')
    language.unlink()
    font.unlink()
    print('PASS bundled fonts, display defaults, invalid input, write denial and UTF-8 reload')


def cinematic(window, language):
    """Only the empty synthetic workspace. Confirm reversible chrome and shortcut ownership."""
    import studio_language as display
    dock = window.studio_dock
    assert len(window.findChildren(W.QFrame, 'studioDock')) == 1
    assert dock.isVisible() and dock.layoutDirection() == display.direction()
    assert window.dock_action.isChecked() and dock.toggle.accessibleName()
    assert window.cinema_action.shortcut() == G.QKeySequence('Ctrl+Shift+Space')
    assert not window.isFullScreen() and not dock.cinema
    chrome = (window.header, window.form_panel, window.status_line, window.inspector_toggle,
              window.options_panel, window.studio_queue, window.preview_note, window.tools_toggle.parentWidget())
    def state():
        return (window.windowState(), [w.isHidden() for w in chrome],
                [x.isChecked() for x in (window.display_tools, window.queue_toggle,
                                         window.inspector_toggle, window.tools_toggle)],
                window.tabs.currentIndex(), window.preview_stack.currentIndex(),
                window.escape_key.isEnabled(), window.fullscreen_key.isEnabled())
    before = state()
    preview(dock, 'Dock-' + language)
    dock.toggle.click()
    preview(window, 'Workspace-Cinematic-' + language)
    assert dock.cinema and dock.escape.isEnabled() and not window.isFullScreen()
    assert all(item.isHidden() for item in chrome) and dock.toggle.isVisible()
    assert window.centralWidget().rect().contains(dock.geometry())
    assert not window.fullscreen_key.isEnabled() and not window.escape_key.isEnabled()
    assert dock.layoutDirection() == display.direction()
    with patch.object(W.QMessageBox, 'information') as show:
        dock.help.click()
        assert 'Ctrl+Shift+Space' in show.call_args.args[2] and 'Esc' in show.call_args.args[2]
    if language == 'English':
        assert dock.settings.accessibleName() == 'Settings'
        dock.settings.click()
        app.processEvents()
        assert window.display_settings.menu().isVisible()
        window.display_settings.menu().hide()
        window.dock_action.trigger()
        assert display._read('dock') == 'off' and dock.toggle.isVisible() and dock.help.isHidden()
        # Send the Qt shortcut event directly. Hosted runners may lack keyboard focus.
        app.sendEvent(dock.escape, G.QShortcutEvent(dock.escape.key(), dock.escape.id()))
        assert dock.isHidden()
        window.dock_action.trigger()
        assert display._read('dock') == 'on'
    else:
        assert dock.settings.accessibleName() == 'تنظیمات'
        dock.toggle.click()
    app.processEvents()
    assert not dock.cinema and dock.isVisible() and not dock.escape.isEnabled()
    assert state() == before, 'Cinematic view failed to restore the original workspace'
    print('PASS floating dock, cinematic mode, full chrome restore, OS state unchanged', language)


def workspace_display(window, prefs):
    """Drive only the empty workspace and its public display controls."""
    import studio_language as display
    original = prefs.path.read_bytes()
    before = json.dumps(prefs.data, sort_keys=True)
    window.resize(1024, 720)
    app.processEvents()
    title = window.heading.accessibleName()
    assert window.display_settings.isVisible()
    menu = window.display_settings.menu()
    assert set(window.language_actions.values()).issubset(menu.actions()) and window.font_action in menu.actions()
    assert window.language_actions['fa'].isChecked()
    glide = menu.findChild(W.QMenu, 'glidePreference')
    assert glide and glide.title() == 'حرکت نرم پس از رها کردن ماوس'
    options = {a.data(): a for a in glide.actions()}
    assert list(options) == ['off', 'gentle', 'balanced', 'strong']
    assert [a.text() for a in glide.actions()] == ['خاموش', 'ملایم', 'متعادل', 'قوی']
    assert all(a.isEnabled() for a in glide.actions()) and options['balanced'].isChecked()
    options['off'].trigger()
    assert not window.map_view.glide.enabled and display._read('glide') == 'off'
    window.language_actions['en'].trigger()
    assert glide.title() == 'Glide after mouse release' and options['off'].isChecked()
    assert [a.text() for a in glide.actions()] == ['Off', 'Gentle', 'Balanced', 'Strong']
    for key in ('strong', 'gentle', 'balanced'):
        options[key].trigger()
        assert window.map_view.glide.level == display._read('glide') == key
        assert [a for a in glide.actions() if a.isChecked()] == [options[key]]
    with patch.object(display, '_write', return_value=False), patch.object(display, '_warning') as warning:
        options['off'].trigger()
        warning.assert_called_once()
        assert options['balanced'].isChecked() and window.map_view.glide.level == 'balanced'
    print('PASS persistent Persian/English motion levels and save failure recovery')
    preview(window, 'Workspace-English')
    verify_product_mark(window, 32)
    assert display.english() and display._load() == ('en', '')
    assert window.layoutDirection() == C.Qt.LeftToRight and window.heading.accessibleName() == title
    assert window.license_management.text().startswith('Manage license')
    assert window.license_deactivate_action.text().startswith('Deactivate')
    assert window.workspace_buttons[0].text() == 'Map' and window.run_button.text() == 'Run analysis'
    assert window.display_settings.text().startswith('Settings') and window.font_action.text().startswith('Interface font')
    assert window.workflow.name.placeholderText() == 'New action name'
    assert window.map_canvas.width() >= window.centralWidget().width() - 8
    window.tools_toggle.click()
    assert window.tools_toggle.isVisible() and window.fullscreen_button.isHidden()
    window.tools_toggle.click()
    assert window.fullscreen_button.isVisible()
    assert window.form_panel.isHidden() and window.options_panel.isHidden() and window.studio_queue.isHidden()
    window.inspector_toggle.click()
    preview(window, 'Workspace-Drawer-English')
    assert window.form_panel.isVisible() and window.map_canvas.rect().contains(window.form_panel.geometry())
    assert window.form_panel.layoutDirection() == C.Qt.LeftToRight
    assert window.inspector_buttons[0].text() == 'Data'
    window.inspector_toggle.click()
    window.display_tools.click()
    window.queue_toggle.click()
    app.processEvents()
    assert window.options_panel.isVisible() and window.studio_queue.isVisible()
    cinematic(window, 'English')
    window.display_tools.click()
    window.queue_toggle.click()
    editor = PersonalizationDialog(prefs, window)
    editor.show()
    preview(editor, 'Appearance-English')
    assert editor.title.text() == prefs.ui['title'] and editor.logo_label.text() == 'Owner-selected image'
    assert editor.windowTitle().startswith('Appearance')
    editor.reject()
    # Exercise the actual modal menu handler. Close on the next event even if
    # a condition fails, so an assertion cannot block the hosted runner.
    opened = []
    def sample():
        item = next((w for w in app.topLevelWidgets()
                     if isinstance(w, display.FontDialog) and w.isVisible()), app.activeModalWidget())
        if isinstance(item, display.FontDialog):
            try:
                if isinstance(item.picker, W.QFontComboBox):
                    item.picker.setCurrentFont(G.QFont('Vazirmatn'))
                    preview(item, 'Font-picker')
                    opened.append(item.selection)
            finally:
                item.reject()
        elif item:
            item.close()
    C.QTimer.singleShot(0, sample)
    window.font_action.trigger()
    assert opened == ['Vazirmatn'] and display._load() == ('en', '')
    chooser = display.FontDialog(window)
    chooser.show()
    chooser.picker.setCurrentFont(G.QFont('Vazirmatn'))
    chooser.buttons.button(W.QDialogButtonBox.Save).click()
    app.processEvents()
    assert display._load() == ('en', 'Vazirmatn') and display.font_family() == 'Vazirmatn'
    assert window.heading.font().family() == 'Vazirmatn'
    window.language_actions['fa'].trigger()
    assert window.layoutDirection() == C.Qt.RightToLeft and window.form_panel.layoutDirection() == C.Qt.RightToLeft
    assert window.workspace_buttons[0].text() == 'نقشه' and window.run_button.text() == 'اجرای تحلیل'
    assert window.language_actions['fa'].isChecked() and not window.language_actions['en'].isChecked()
    chooser = display.FontDialog(window)
    chooser.show()
    chooser.picker.setCurrentFont(G.QFont('Inter'))
    preview(chooser, 'Font-fallback')
    assert 'Vazirmatn' in chooser.note.text() and chooser.sample.font().family() == 'Vazirmatn'
    chooser.buttons.button(W.QDialogButtonBox.Save).click()
    assert display._load() == ('fa', 'Inter') and display.font_family() == 'Vazirmatn'
    chooser = display.FontDialog(window)
    chooser.show()
    chooser.reset.click()
    chooser.buttons.button(W.QDialogButtonBox.Save).click()
    assert display._load() == ('fa', '') and display.font_family() == 'Vazirmatn'
    window.inspector_toggle.click()
    preview(window, 'Workspace-Drawer-Persian')
    assert window.form_panel.isVisible()
    cinematic(window, 'Persian')
    window.inspector_toggle.click()
    assert prefs.path.read_bytes() == original and json.dumps(prefs.data, sort_keys=True) == before
    assert window.thread is None and window.map_thread is None and not window.workflow.active
    print('PASS menu, layout direction, empty workspace, drawer, dialogs, font selection, fallback and reset')


def reveal_workspace(window, prefs):
    import studio_language as display
    splash = create_splash(prefs)
    splash.show()
    app.processEvents()
    assert splash.isVisible() and not window.isVisible()
    display.reveal(window, splash)
    assert not splash.isVisible()
    app.processEvents()
    assert window.isVisible() and window.isMaximized() and not window.isFullScreen()
    assert [w for w in app.topLevelWidgets() if w.isVisible() and isinstance(w, W.QMainWindow)] == [window]
    window.showNormal()
    app.processEvents()
    assert not window.isMaximized() and not window.isFullScreen()
    print('PASS splash handoff, one maximized window, Restore and normal mode')


def account(root, prefs):
    docs = synthetic_claims()
    assert set(docs) == {'public', 'term', 'unlimited', 'clash', 'other', 'mac'}
    clock = [1_600_000_000]
    guard = LicenseGuard(key=docs['public'], folder=root / 'test-only', device='QA-NONDEVICE-ONLY',
                         macs=[], clock=lambda: clock[0], monotonic=lambda: 0)
    assert not guard.use_registry and guard.folder.parent == root
    reject(guard.check)
    dialog = ActivationDialog(guard, 'یک فایل معتبر برای همین دستگاه انتخاب کنید.')
    dialog.show()
    preview(dialog, 'Activation')
    if args.program:
        verify_product_mark(dialog, 38)
    assert dialog.layoutDirection() == C.Qt.RightToLeft and dialog.import_button.isDefault()
    assert not dialog.export_request(root / 'wrong.txt') and not dialog.export_request(root / 'absent' / 'file.fvrequest')
    with patch.object(W.QFileDialog, 'getSaveFileName', return_value=(str(root / 'fixture'), '')):
        dialog.save_request()
    request = root / 'fixture.fvrequest'
    assert json.loads(request.read_bytes()) == guard.request()
    assert not dialog.import_license(request) and not dialog.export_request(root / 'fixture')
    invalid = root / 'invalid.fvlicense'
    for bad in (b'{}', b'\xff', b'[' * 1600 + b']' * 1600, b'x' * 32769, b'bad', b'[]'):
        invalid.write_bytes(bad)
        assert not dialog.import_license(invalid) and not guard.active_path.exists()
    def item(name):
        return root / (name + '.fvlicense')
    for name in ('term', 'unlimited', 'clash', 'other', 'mac'):
        item(name).write_text(json.dumps(docs[name]), encoding='ascii')
    tampered = dict(docs['term'], signature=docs['other']['signature'])
    invalid.write_text(json.dumps(tampered), encoding='ascii')
    for wrong in (invalid, item('other'), item('mac'), root / 'missing.fvlicense'):
        assert not dialog.import_license(wrong) and not guard.active_path.exists()
    assert dialog.import_license(item('term'))
    active = guard.check()
    assert active['expires_at'] == clock[0] + 2*86400
    if os.name == 'nt':
        assert b'QA-NONDEVICE-ONLY' not in guard.state_path.read_bytes()
    reject(lambda: guard.activate(item('clash')))
    reject(lambda: guard.deactivate(active['license_id']))
    reject(lambda: guard.deactivate('wrong', confirmed=True))
    assert guard.check() == active
    print('PASS offline request and account import, format, size, signature, device, MAC, stale selection and explicit approval')
    window = fixture_window(prefs)
    enforce_runtime_license(window, guard)
    window.show_license_status(active)
    if args.program:
        reveal_workspace(window, prefs)
        workspace_display(window, prefs)
    else:
        window.show()
    app.processEvents()
    if args.program:
        for width, height in ((1366, 768), (1024, 720), (940, 650)):
            window.resize(width, height)
            preview(window, 'Workspace-' + str(width))
            assert window.license_management.isVisible() and window.header.isVisible()
            assert window.header.rect().contains(window.license_management.geometry())
            assert window.license_management.width() >= window.license_management.sizeHint().width()
            for button in window.workspace_buttons:
                assert button.isVisible() and window.header.rect().contains(button.geometry())
                assert button.width() >= button.fontMetrics().horizontalAdvance(button.text()) + 14
            assert window.license_label.isVisible() and '●' in window.license_label.text()
            assert window.license_label.width() >= window.license_label.fontMetrics().horizontalAdvance(window.license_label.text())
            assert window.header.rect().contains(window.license_label.geometry())
            assert not window.license_management.geometry().intersects(window.license_label.geometry())
            if width >= 1200:
                assert '2020' in window.license_label.text()
            if width == 940:
                preview(window.header, 'Header-940')
            assert window.thread is None and window.map_thread is None and window.detail_thread is None
            assert not window.workflow.active
        before = prefs.data
        extended = ('محیط کار کاربر ' * 10).strip()
        prefs.data = dict(before, ui=dict(before['ui'], title=extended, font_size=20))
        try:
            window.apply_personalization()
            preview(window.header, 'Header-large')
            heading = window.heading
            assert heading.accessibleName() == extended and '…' in heading.text()
            assert heading.fontMetrics().horizontalAdvance(heading.text()) <= heading.contentsRect().width()
            assert window.header.rect().contains(window.license_management.geometry())
            assert window.license_management.width() >= window.license_management.sizeHint().width()
        finally:
            prefs.data = before
            window.apply_personalization()
            app.processEvents()
        print('PASS long caption, maximum font, narrow-width commands and visible license controls')
    assert window.license_management.menu().actions()[0] == window.license_deactivate_action
    use_menu(window, guard, False)
    assert guard.check() == active and window.centralWidget().isEnabled()
    clock[0] += 86400
    use_menu(window, guard, True, item('unlimited'))
    assert guard.check()['expires_at'] is None and window.centralWidget().isEnabled()
    assert window._license_timer.isActive() and not window._license_check_busy
    assert len(list(guard.folder.glob('inactive-*.saved'))) == 1
    use_menu(window, guard, True, item('term'))
    assert guard.check()['expires_at'] == active['expires_at']
    assert len(guard.state()['activations']) == 2
    assert guard.activate(item('unlimited'))['expires_at'] is None
    use_menu(window, guard, True)
    assert window._license_exit_requested and not window.isVisible() and not guard.active_path.exists()
    clock[0] += 86401
    assert reject(lambda: guard.activate(item('term'))).code == 'expired'
    assert not guard.active_path.exists() and len(guard.state()['activations']) == 2
    assert len(list(guard.folder.glob('inactive-*.saved'))) == 3
    print('PASS cancel, lock, change, Unlimited, preserve original expiry, no reset, exit locked, reject expired re-import')


with tempfile.TemporaryDirectory(prefix='studio-ui-test-') as folder:
    root = Path(folder)
    with patch.dict(os.environ, LOCALAPPDATA=str(root / 'Local')):
        display_profile(root)
        account(root, preferences(root))
print('PASS synthetic display and account UI', app.primaryScreen().devicePixelRatio())
