"""Original terrain mark. Reproducible Win32 icon, drawn at each target size."""
from pathlib import Path
import struct
import zlib

SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def png(w, h, rgba):
    def block(tag, body):
        return (struct.pack(">I", len(body)) + tag + body
                + struct.pack(">I", zlib.crc32(tag + body)))
    raw = b"".join(b"\0" + rgba[i:i+w*4] for i in range(0, w*h*4, w*4))
    # Stored DEFLATE blocks keep the bytes identical on any supported zlib.
    data = bytearray(b"\x78\x01")
    for i in range(0, len(raw), 65535):
        packet = raw[i:i+65535]
        n = len(packet)
        data += struct.pack("<BHH", int(i+n == len(raw)), n, n ^ 65535) + packet
    data += struct.pack(">I", zlib.adler32(raw))
    return (b"\x89PNG\r\n\x1a\n" + block(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + block(b"IDAT", data) + block(b"IEND", b""))


DESIGN = Path(__file__).resolve().parents[1] / 'design'


def render(size):
    """Developer command only. The offline builder needs no graphics libraries."""
    import re
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    data = (DESIGN/'Summit.svg').read_bytes()
    if size < 64:
        data = re.sub(b'<g id="fine".*?</g>', b'', data, flags=re.S)
    if size <= 24:
        data = data.replace(b'viewBox="0 0 256 256"', b'viewBox="5 5 246 246"')
    svg = QSvgRenderer(data)
    if not svg.isValid():
        raise ValueError("Invalid Summit vector")
    surface = QImage(size*8, size*8, QImage.Format_ARGB32_Premultiplied)
    surface.fill(0)
    q = QPainter(surface)
    try:
        svg.render(q)
    finally:
        q.end()
    result = surface.scaled(size, size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    rgba = result.convertToFormat(QImage.Format_RGBA8888)
    return bytes(rgba.constBits())


def icon():
    import hashlib
    data = (DESIGN/'Summit.ico').read_bytes()
    if hashlib.sha256(data).hexdigest() != 'c8c31cc3d76a6d8bb493a86154092a1e3d8c677e0e2ce51521eb822a8387cf94':
        raise ValueError("Product artwork changed")
    return data


def pixels(size):
    """Unpack the checked-in Windows frames without Qt or an imaging package."""
    data = icon()
    n, start = struct.unpack_from('<II', data, 6+16*SIZES.index(size)+8)
    raw = data[start:start+n]
    if size == 256:
        scan = zlib.decompress(raw[41:-16])
        step = 4*size+1
        if len(scan) != step*size or any(scan[::step]):
            raise ValueError("Unexpected PNG encoding")
        return b''.join(scan[j+1:j+step] for j in range(0,len(scan),step))
    stride = size*4
    rgba = bytearray().join(raw[40+y*stride:40+(y+1)*stride] for y in reversed(range(size)))
    rgba[::4], rgba[2::4] = rgba[2::4], rgba[::4]
    return bytes(rgba)


def dib(n, rgba):
    # Small frames also work in older Win32 and .NET icon readers.
    image = bytearray(struct.pack("<IIIHHIIIIII", 40, n, 2*n, 1, 32, 0, n*n*4, 0, 0, 0, 0))
    mask = bytearray()
    for y in reversed(range(n)):
        row = bytearray(((n+31)//32)*4)
        for x in range(n):
            i = 4*(y*n+x)
            r, g, b, a = rgba[i:i+4]
            image.extend((b, g, r, a))
            if not a:
                row[x//8] |= 128 >> (x % 8)
        mask += row
    return bytes(image + mask)


def generate():
    index = bytearray(struct.pack("<HHH", 0, 1, len(SIZES)))
    body = bytearray()
    for n in SIZES:
        rgba = render(n)
        frame = png(n, n, rgba) if n == 256 else dib(n, rgba)
        index += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32,
                             len(frame), 6+16*len(SIZES)+len(body))
        body += frame
    return bytes(index + body)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--rebuild", action="store_true", help="Render the SVG with PySide6 6.10.2")
    ns = ap.parse_args()
    data = generate() if ns.rebuild else icon()
    with ns.output.open("xb") as stream:
        stream.write(data)
