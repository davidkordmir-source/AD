"""Only public settings widgets, never real desktop capture or customer data."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

out = Path(sys.argv[1]).resolve()
source = Path(sys.argv[2]).resolve()
out.mkdir(parents=True, exist_ok=False)
native = (os.name == 'nt' and os.getenv('HOSTED') == 'github-hosted'
          and os.getenv('GITHUB_ACTIONS') == 'true' and os.getenv('RUNNER_OS') == 'Windows')
os.environ['QT_QPA_PLATFORM'] = 'windows' if native else 'offscreen'
sys.path.insert(0, str(source))
from PySide6 import QtCore as C, QtWidgets as W
import studio_language as display
app = W.QApplication([])
app.setQuitOnLastWindowClosed(False)


def turn(ms):
    loop = C.QEventLoop()
    C.QTimer.singleShot(ms, loop.quit)
    loop.exec()
    C.QCoreApplication.sendPostedEvents(None, C.QEvent.DeferredDelete)


with TemporaryDirectory() as temp, patch.dict(os.environ, LOCALAPPDATA=temp):
    display.initialize()
    host = W.QMainWindow()
    host.setStyleSheet(display.theme())
    host.resize(900, 620)
    top = W.QWidget()
    host.setCentralWidget(top)
    button = W.QToolButton(top)
    button.setObjectName('displaySettings')
    button.setText('Settings')
    button.setGeometry(30, 20, 150, 38)
    menu = W.QMenu(button)
    menu.addAction('Graphite Dark')
    menu.addAction('Slate Blue')
    button.setMenu(menu)
    host.show()
    turn(50)
    for reduced in (True, False):
        with patch('studio_splash.reduced_motion', return_value=reduced):
            for name, obj in [('Settings', menu), ('Themes', display.ThemeDialog(host))]:
                if obj is menu:
                    menu.popup(button.mapToGlobal(C.QPoint(0, 38)))
                else:
                    obj.show()
                app.processEvents()
                assert obj.isVisible() and obj.isEnabled()
                fade = getattr(obj, '_entry_fade', None)
                assert (fade is None) == reduced
                observed = []
                if fade is not None:
                    fade.valueChanged.connect(lambda value: observed.append(value))
                turn(280)
                assert obj.windowOpacity() >= .99
                if not reduced:
                    assert any(.62 < x < 1 for x in observed)
                if obj is menu:
                    obj.close()
                else:
                    obj.reject()
                assert not obj.isVisible()
                surfaces = host.findChildren(display._ExitSurface)
                assert bool(surfaces) != reduced
                if surfaces:
                    surface = surfaces[0]
                    assert surface.testAttribute(C.Qt.WA_TransparentForMouseEvents)
                    assert surface.focusPolicy() == C.Qt.NoFocus and not surface.image.isNull()
                turn(205)
                assert not host.findChildren(display._ExitSurface)
                print('PASS settings motion', name, 'reduced', reduced, 'updates', len(observed))
            for _ in range(3):
                menu.popup(button.mapToGlobal(C.QPoint(0, 38)))
                menu.close()
            turn(215)
            assert not host.findChildren(display._ExitSurface)
    host.close()
assert 'osgeo' not in sys.modules and 'FastViewshed_GUI' not in sys.modules
