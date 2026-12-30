"""Original terrain mark. Reproducible Win32 icon, drawn at each target size."""
import math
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


def curve(x, points):
    for (left, a), (right, b) in zip(points, points[1:]):
        if x <= right:
            return a + (b-a)*(x-left)/(right-left)
    return points[-1][1]


def pixels(n):
    small = n < 28
    rate = 8 if n <= 48 else 4
    count = n * rate
    edge = .019 if not small else .01
    summits = ((0,.652),(.155,.542),(.239,.453),(.284,.47),(.436,.227),
               (.555,.39),(.605,.35),(.84,.598),(1,.656))
    snow = ((0,.696),(.22,.562),(.307,.584),(.371,.46),(.412,.497),
            (.451,.391),(.551,.515),(.603,.45),(.797,.661),(1,.718))
    if small:
        summits = ((0,.684),(.22,.49),(.272,.51),(.44,.205),(.546,.385),(.604,.35),(1,.731))
        snow = ((0,.77),(.326,.583),(.439,.422),(.542,.548),(.623,.483),(1,.805))
    columns = []
    for i in range(count):
        x = (i+.5)/count
        wave = .654+.075*math.sin(x*6.2-.96)-.114*x
        columns.append((max(abs(x-.5)-.28, 0)**2, (x-.726)**2,
                        curve(x, summits), curve(x, snow), wave,
                        .815+.067*math.sin(x*6.8-1.81)-.125*x,
                        .906+.049*math.sin(x*7.1-2.44)-.119*x))
    lines = bytearray()
    for j in range(n):
        samples = [[0, 0, 0, 0] for _ in range(n)]
        for v in range(rate):
            y = (j*rate+v+.5)/count
            bound = (.22-edge)**2-max(abs(y-.5)-.28, 0)**2
            sun = (.088 if small else .081)**2-(y-.249)**2
            sky = (int(8+7*y), int(36+42*y), int(60+40*y))
            for q, (dx, disc, top, ice, ridge, mid, deep) in enumerate(columns):
                if dx > bound:
                    continue
                if disc <= sun:
                    c = (255, 190, 83)
                elif y < top:
                    c = sky
                elif y < ice:
                    c = (240, 254, 255)
                else:
                    c = (39, 161, 169)
                if y >= ridge:
                    c = (74, 225, 196)
                if y >= ridge + (.087 if small else .052):
                    c = (12, 131, 135)
                if y >= mid:
                    c = (9, 82, 104)
                    if not small and y < mid+.022:
                        c = (67, 211, 183)
                if y >= deep and not small:
                    c = (9, 54, 79) if y >= deep+.018 else (44, 161, 157)
                dest = samples[q//rate]
                dest[0] += c[0]
                dest[1] += c[1]
                dest[2] += c[2]
                dest[3] += 1
        for r, g, b, total in samples:
            div = max(1, total)
            lines.extend((r//div, g//div, b//div, round(total*255/(rate*rate))))
    return bytes(lines)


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


def icon():
    index = bytearray(struct.pack("<HHH", 0, 1, len(SIZES)))
    body = bytearray()
    for n in SIZES:
        rgba = pixels(n)
        frame = png(n, n, rgba) if n == 256 else dib(n, rgba)
        index += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32,
                             len(frame), 6+16*len(SIZES)+len(body))
        body += frame
    return bytes(index + body)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--preview", type=Path)
    ns = ap.parse_args()
    with ns.output.open("xb") as stream:
        stream.write(icon())
    if ns.preview:
        with ns.preview.open("xb") as stream:
            stream.write(png(256, 256, pixels(256)))
