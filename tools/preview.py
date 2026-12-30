"""Create the public logo-free still used by the owner preview. No application or license imports."""
import base64
import os
from pathlib import Path
import sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from PySide6 import QtGui as G, QtCore as C, QtWidgets as W
from studio_splash import WIDTH, HEIGHT, landscape, frame

if __name__ == '__main__':
    out = Path(sys.argv[1])
    app = W.QApplication([])
    scene = G.QImage(WIDTH, HEIGHT, G.QImage.Format_RGB32)
    scene.fill(C.Qt.black)
    painter = G.QPainter(scene)
    try:
        landscape(painter, G.QImage(), (ROOT/'app'/'VERSION.txt').read_text().strip())
        frame(painter, 0, still=True)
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
