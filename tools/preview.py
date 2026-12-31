"""Create the public logo-free still used by the owner preview. No application or license imports."""
import base64
import os
import runpy
from pathlib import Path
import sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from PySide6 import QtGui as G, QtCore as C, QtWidgets as W
from studio_splash import WIDTH, HEIGHT, landscape, frame

if __name__ == '__main__':
    out = Path(sys.argv[1])
    language = sys.argv[2]
    if language not in ('fa', 'en'):
        raise ValueError('Choose fa or en')
    app = W.QApplication([])
    for family in ('Vazirmatn','Inter'):
        if G.QFontDatabase.addApplicationFont(str(ROOT / 'app' / 'fonts' / (family+'.ttf'))) < 0:
            raise ValueError('Cannot open bundled typeface')
    art = runpy.run_path(str(ROOT / 'tools' / 'topography.py'))
    icon = G.QImage.fromData(art['png'](256,256,art['pixels'](256)))
    scene = G.QImage(WIDTH, HEIGHT, G.QImage.Format_ARGB32_Premultiplied)
    scene.fill(C.Qt.transparent)
    painter = G.QPainter(scene)
    try:
        landscape(painter, G.QImage(), (ROOT/'app'/'VERSION.txt').read_text().strip(), icon)
        frame(painter, 0, still=True, language=language)
    finally:
        painter.end()
    data = C.QByteArray()
    buffer = C.QBuffer(data)
    assert buffer.open(C.QIODevice.WriteOnly)
    assert scene.save(buffer, "PNG", 10)
    buffer.close()
    with out.open('xb') as f:
        f.write(base64.encodebytes(bytes(data)))
    print('Public blank startup composition:',len(data),'bytes')
