"""Drive display settings in a temporary profile. No maps, analysis or desktop capture."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

if not __debug__:
    raise RuntimeError('Assertions required.')
out = Path(sys.argv[1]).resolve()
program = Path(sys.argv[2]).resolve() if len(sys.argv) == 3 else Path(__file__).resolve().parents[2] / 'app'
out.mkdir(parents=True, exist_ok=False)
hosted = (os.name == 'nt' and os.getenv('HOSTED') == 'github-hosted'
          and os.getenv('GITHUB_ACTIONS') == 'true' and os.getenv('RUNNER_OS') == 'Windows')
os.environ.update(QT_QPA_PLATFORM='windows' if hosted else 'offscreen', PROJ_NETWORK='OFF',
                  FAST_VIEWSHED_REDUCE_MOTION='1')
sys.path.insert(0, str(program))
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
import studio_language as d

app = W.QApplication([])
app.setQuitOnLastWindowClosed(False)
assert app.platformName() == os.environ['QT_QPA_PLATFORM']


def flush():
    app.processEvents()
    C.QCoreApplication.sendPostedEvents(None, C.QEvent.LayoutRequest)
    app.processEvents()


def capture(widget, name):
    flush()
    assert widget.isVisible()
    image = widget.grab().toImage()
    assert not image.isNull() and image.save(str(out / f'{name}.png'), 'PNG')
    return image


def empty_workspace(temp):
    from desktop_customization import Preferences
    import FastViewshed_GUI as gui
    sample = G.QImage(128, 128, G.QImage.Format_ARGB32)
    sample.fill(G.QColor('#2277aa'))
    payload = C.QBuffer()
    assert payload.open(C.QIODevice.WriteOnly) and sample.save(payload, 'PNG')
    prefs = Preferences(folder=Path(temp) / 'profile', embedded_logo=bytes(payload.data()))
    icon = gui.application_asset('aircraft.ico')
    assert icon and gui.APP_VERSION == '3.7.5'
    app.setWindowIcon(G.QIcon(str(icon)))
    with patch.object(gui, 'application_asset', lambda name: icon if name == 'aircraft.ico' else None):
        window = gui.FastWindow(prefs)
    assert window.thread is None and window.map_thread is None and not prefs.data.get('map')
    window.resize(1136, 768)
    window.show()
    flush()
    window.inspector_toggle.click()
    flush()
    assert window.form_panel.isVisible()
    return window


def menu_test(window):
    assert window.theme_action in window.display_settings.menu().actions()
    clicked = []

    def sample():
        item = app.activeModalWidget()
        if item is None:
            item = next((w for w in app.topLevelWidgets() if w.isVisible() and isinstance(w, d.ThemeDialog)), None)
        if item is not None:
            try:
                if isinstance(item, d.ThemeDialog):
                    item.choices['cloud'].click()
                    clicked.append(d._theme_code)
            finally:
                item.reject()

    C.QTimer.singleShot(30, sample)
    window.theme_action.trigger()
    assert clicked == ['cloud'] and d._theme_code == 'graphite'


def check_contrast(palette):
    for text, surface in (('ink', 'panel'), ('ink', 'field'), ('ink', 'control'),
                          ('ink', 'hover'), ('muted', 'panel'), ('accent', 'tint')):
        assert d._ratio(palette[text], palette[surface]) >= 4.5, (text, surface)
    assert d._ratio('#ffffff', palette['solid']) >= 4.5


def save(dialog):
    dialog.buttons.button(W.QDialogButtonBox.Save).click()
    flush()
    assert dialog.result() == W.QDialog.Accepted


def presets(window):
    for index, code in enumerate(d._THEME_NAMES):
        lang = 'en' if index % 2 else 'fa'
        assert d.set_language(lang)
        assert d.font_family() == ('Inter' if lang == 'en' else 'Vazirmatn')
        dialog = d.ThemeDialog(window)
        dialog.show()
        flush()
        assert dialog.layoutDirection() == (C.Qt.LeftToRight if lang == 'en' else C.Qt.RightToLeft)
        before = d._read('theme')
        dialog.choices[code].click()
        flush()
        assert dialog.choices[code].isChecked() and d._theme_code == code and d._read('theme') == before
        for tile in dialog.choices.values():
            assert tile.isVisible() and tile.width() >= tile.fontMetrics().horizontalAdvance(tile.text()) + 12
        check_contrast(d._PALETTES[code])
        capture(dialog, f'Theme-{code.title()}-Picker')
        if index in (0, 1):
            capture(dialog, 'Theme-Picker-' + lang)
        save(dialog)
        assert d._load_theme() == (code, None)
        if hosted:
            assert window.theme_action.text() == ('Interface theme…' if lang == 'en' else 'تم رابط…')
            assert window.form_panel.isVisible() and window.form_panel.layoutDirection() == d.direction()
            assert d._PALETTES[code]['panel'] in window.styleSheet()
            capture(window, f'Theme-{code.title()}')
    print('PASS four built-in palettes, contrast, both directions and bundled fonts')


def studio(window):
    swatch = d.ThemeDialog(window)
    swatch.show()
    swatch.tabs.setCurrentWidget(swatch.editor)
    editor = swatch.editor
    editor.name.setText('')
    swatch.buttons.button(W.QDialogButtonBox.Save).click()
    assert swatch.isVisible() and d._load_theme() == ('sand', None)
    editor.name.setText('Lagoon')
    for key, color in (('accent', '#29d1cd'), ('surface', '#182c39')):
        with patch.object(W.QColorDialog, 'getColor', return_value=G.QColor(color)):
            editor.swatches[key].click()
    editor.sliders['gradient'].setValue(87)
    editor.sliders['transparency'].setValue(14)
    editor.update_preview()
    capture(swatch, 'Theme-Studio')
    save(swatch)
    saved = d._load_theme()
    assert saved == ('custom', dict(name='Lagoon', surface='#182c39', accent='#29d1cd',
                                    gradient=87, transparency=14))
    for color in ('#000000', '#777777', '#808080', '#ffffff', '#fe9933', '#102254'):
        for accent in ('#000000', '#ffffff', '#0080ff', color):
            check_contrast(d._palette(dict(surface=color, accent=accent)))
    dialog = d.ThemeDialog(window)
    assert dialog.tabs.currentWidget() is dialog.editor and dialog.editor.name.text() == 'Lagoon'
    dialog.show()
    dialog.editor.name.setText('Temporary')
    dialog.editor.sliders['gradient'].setValue(0)
    dialog.editor.update_preview()
    dialog.reject()
    assert (d._theme_code, d._custom) == saved
    dialog = d.ThemeDialog(window)
    dialog.show()
    dialog.reset.click()
    with patch.object(d, '_warning') as warning, patch.object(d, '_write', return_value=False):
        dialog.accept()
        assert dialog.isVisible() and warning.called and d._load_theme() == saved
    save(dialog)
    assert d._theme_code == 'graphite' and d._load_theme() == ('graphite', saved[1])
    dialog = d.ThemeDialog(window)
    dialog.show()
    dialog.tabs.setCurrentWidget(dialog.editor)
    save(dialog)
    assert d._load_theme() == saved
    print('PASS custom colors, automatic contrast, named save, preview, cancel, write failure and restore')


def surfaces(window):
    # Exercise both composition states without changing system settings.
    tools = window.findChild(W.QFrame, 'workspaceMapTools')
    assert window.glass_action.isChecked() and not d.low_power()
    with patch.object(d, '_glass_supported', return_value=True):
        d._refresh_glass()
        assert d.glass_enabled() and tools.graphicsEffect() and window.form_panel.graphicsEffect()
        assert 'rgba(' in window.form_panel.styleSheet()
        glass = capture(window, 'Glass-On')
        window.glass_action.trigger()
        assert not d.glass_enabled() and d._read('glass') == 'off' and tools.graphicsEffect() is None
        solid = capture(window, 'Glass-Off')
        assert solid != glass
        window.glass_action.trigger()
        window.power_action.trigger()
        assert d.low_power() and not d.glass_enabled() and window.form_panel.graphicsEffect() is None
        window.power_action.trigger()
        assert not d.low_power() and d.glass_enabled()
    with patch.object(d, '_glass_supported', return_value=False):
        d._refresh_glass()
        assert not d.glass_enabled() and tools.graphicsEffect() is None and window.glass_action.isChecked()
    print('PASS simulated compositor availability, panel shadows, solid fallback and low power toggle')


with TemporaryDirectory() as temp, patch.dict(os.environ, LOCALAPPDATA=temp, FAST_VIEWSHED_PROFILE=temp):
    d.initialize()
    assert d._theme_code == 'graphite'
    window = empty_workspace(temp) if hosted else W.QMainWindow()
    if hosted:
        before = dict(window.preferences.ui)
        legend = window.findChild(W.QLabel, 'studioLegend')
        swatches = legend.text()
        menu_test(window)
    presets(window)
    studio(window)
    if hosted:
        surfaces(window)
        assert before == window.preferences.ui and legend.text() == swatches
        assert window.thread is None and window.map_thread is None and not window.workflow.active
        print('PASS real empty workspace, menu and unchanged artwork, profile colors and legend')
    window.hide()
    assert d._write('power', 'on')
    restart = """import sys
sys.path.insert(0, sys.argv[1])
import studio_language as d
app = d.W.QApplication([])
d.initialize()
assert d._theme_code == 'custom' and d._custom['name'] == 'Lagoon'
assert d.low_power() and not d.glass_enabled()
"""
    subprocess.run([sys.executable, '-IB', '-c', restart, str(program)], check=True, timeout=45)
    for bad in ('bad', '{"selected":"custom","custom":{"surface":"url()"}}', '{"selected":[]}', 'x' * 513):
        assert d._write('theme', bad) and d._load_theme() == ('graphite', None)
    print('PASS fresh process restore and safe fallback for invalid theme data')

