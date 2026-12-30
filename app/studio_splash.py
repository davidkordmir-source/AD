"""Offline studio opening. Deliberately independent of the application and its data."""
import math
import os
from pathlib import Path
import random
import sys
import time

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

WIDTH, HEIGHT = 820, 456
Qt = C.Qt
R = C.QRectF
P = C.QPointF
Color = G.QColor


def reduced_motion():
    flag = os.environ.get('FAST_VIEWSHED_REDUCE_MOTION', '').strip().lower()
    if flag in ('1', 'yes', 'true', 'on'):
        return True
    hints = W.QApplication.styleHints()
    if callable(getattr(hints, 'reducedMotion', None)):
        if hints.reducedMotion():
            return True
    if sys.platform == 'win32':
        try:
            import ctypes
            enabled = ctypes.c_int(1)
            if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0):
                return not enabled.value
        except (AttributeError, OSError):
            return True
    return False


def logo_image(preferences, default_logo):
    image = G.QImage()
    if preferences.logo_locked:
        image.loadFromData(preferences.embedded_logo)
    else:
        selected = preferences.ui.get('logo') or default_logo
        if selected and Path(selected).is_file():
            image.load(str(selected))
    # The packager already removed alpha-only borders in resource 101.
    # Retain native detail up to 4x the on-screen size without upsampling here.
    if image.width() > 1456 or image.height() > 824:
        image = image.scaled(1456, 824, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return image


def gradient(g, *stops):
    for pos, value in stops:
        g.setColorAt(pos, Color(value))
    return g


def font(size, weight=400, spacing=0, persian=False):
    f = G.QFont()
    f.setFamilies(['Tahoma', 'Noto Sans Arabic', 'DejaVu Sans'] if persian else
                  ['Segoe UI', 'Inter', 'DejaVu Sans'])
    f.setPixelSize(size)
    f.setWeight(G.QFont.Weight(weight))
    if spacing:
        f.setLetterSpacing(G.QFont.AbsoluteSpacing, spacing)
    return f


def halo(p, x, y, radius, color):
    c = Color(color)
    end = Color(c)
    end.setAlpha(0)
    p.setPen(Qt.NoPen)
    p.setBrush(gradient(G.QRadialGradient(x, y, radius), (0, c), (1, end)))
    p.drawEllipse(P(x, y), radius, radius)


def logo_bounds(image):
    """Logical pixels, shared with the owner's preview at any device scale."""
    if image.isNull():
        return R()
    scale = min(364.0 / image.width(), 206.0 / image.height())
    w, h = image.width()*scale, image.height()*scale
    return R(226-w/2, 132-h/2, w, h)


def landscape(p, logo, version):
    rng = random.Random(931)
    p.setRenderHint(G.QPainter.Antialiasing)
    p.setRenderHint(G.QPainter.TextAntialiasing)
    p.setRenderHint(G.QPainter.SmoothPixmapTransform)
    # A painted, fictional panorama. Nothing is loaded from a project or map.
    p.fillRect(R(0, 0, WIDTH, HEIGHT), gradient(G.QLinearGradient(0, 0, 0, 315),
        (0, '#07142d'), (.29, '#143762'), (.5, '#366994'), (.72, '#eda778'),
        (.83, '#ffd194'), (1, '#4389a8')))
    for _ in range(240):
        x, y = rng.uniform(15, 820), rng.uniform(0, 157)
        p.setPen(G.QPen(Color(197, 230, 255, int(rng.uniform(40, 200)*(1-y/160))), rng.uniform(.5, 1.9)))
        p.drawPoint(P(x,y))
    halo(p, 612, 203, 211, '#baff985b')
    halo(p, 612, 203, 112, '#caffcb85')
    p.setBrush(gradient(G.QLinearGradient(0, 151, 0, 252), (0, '#fffce2'), (1, '#ffbb75')))
    p.drawEllipse(P(612, 201), 48, 48)
    for _ in range(42):
        x, y = rng.uniform(320, 850), rng.uniform(119, 234)
        p.setBrush(Color(255, 201, 165, rng.randint(10, 55)))
        p.drawEllipse(P(x,y), rng.uniform(5, 82), rng.uniform(.2, 1.4))

    def ridge(knots, upper, lower, rough, trees=False):
        def split(x, y, u, v, noise):
            if u-x < 2:
                return [P(x,y)]
            a = (x+u)*.5
            b = (y+v)*.5 + rng.uniform(-noise,noise)
            return split(x,y,a,b,noise*.61)+split(a,b,u,v,noise*.61)
        pts=[]
        for a,b in zip(knots,knots[1:]):
            pts.extend(split(*a,*b,rough))
        pts.append(P(*knots[-1]))
        p.setPen(Qt.NoPen)
        p.setBrush(gradient(G.QLinearGradient(0,min(y for x,y in knots),0,max(y for x,y in knots)+38),
                            (0,upper),(1,lower)))
        p.drawPolygon(G.QPolygonF(pts+[P(WIDTH,HEIGHT),P(0,HEIGHT)]))
        if trees:
            p.setBrush(Color(upper))
            for q in pts:
                h=rng.uniform(2,10)*(1+max(0,q.x()-680)/72)
                p.drawPolygon(G.QPolygonF([P(q.x()-h*.15,q.y()+2),P(q.x(),q.y()-h),P(q.x()+h*.17,q.y()+2)]))
        else:
            p.setPen(G.QPen(Color(255, 228, 181, 62), .65))
            p.drawPolyline(G.QPolygonF(pts))

    ridge([(0,191),(315,177),(415,218),(503,181),(610,237),(706,202),(780,176),(820,191)],'#685b75','#ffc391',11)
    ridge([(0,163),(310,211),(355,182),(439,251),(543,217),(603,255),(699,230),(747,182),(820,153)],'#263f65','#f3b591',12)
    ridge([(0,180),(248,235),(323,206),(411,258),(490,237),(580,280),(713,242),(820,203)],'#1c385d','#8c9cb1',9)
    ridge([(0,162),(313,214),(376,263),(461,276),(492,300),(635,280),(736,266),(820,227)],'#102a4a','#437996',12)
    ridge([(0,245),(286,290),(354,276),(500,332),(613,318),(726,281),(820,260)],'#0b2744','#19526b',8)
    ridge([(0,265),(302,305),(448,351),(560,342),(715,316),(820,282)],'#071d33','#0a2940',5,True)

    p.fillRect(R(0,0,WIDTH,HEIGHT),gradient(G.QLinearGradient(0,0,583,0),
        (0,'#fc050f20'),(.32,'#f207162a'),(.63,'#ce081729'),(.89,'#35091729'),(1,'#000c1630')))
    p.fillRect(R(0,292,WIDTH,164),gradient(G.QLinearGradient(0,292,0,412),
        (0,'#00061527'),(.70,'#eb061425'),(1,'#061425')))
    halo(p, 225, 139, 190, '#193dd3e1')
    if not logo.isNull():
        p.drawImage(logo_bounds(logo), logo)
    p.setPen(Color('#f4f9ff'))
    face=font(44,700,-1.35)
    if G.QFontMetricsF(face).horizontalAdvance('Fast Viewshed')>383:
        face.setPixelSize(40)
    p.setFont(face)
    p.drawText(P(46,289),'Fast Viewshed')
    p.setPen(Color('#8aebe3'))
    p.setFont(font(15,600,5))
    p.drawText(P(49,324),'STUDIO ULTRA')
    p.setPen(G.QPen(Color('#69d7d1'),1.5))
    p.drawLine(P(251,318),P(312,318))
    p.setFont(font(14,500,.7))
    p.setPen(Color('#abc8d8'))
    p.drawText(R(49,359,180,36),Qt.AlignLeft|Qt.AlignVCenter,'v'+version)


def frame(p, phase, still=False, error=False):
    p.setRenderHint(G.QPainter.Antialiasing)
    if not still and not error:
        for x,y,r in ((519,62,1.0),(706,95,1.1),(642,39,.8),(412,116,.7),(774,48,.8)):
            intensity=.5+.5*math.cos(phase*math.pi*2+x)
            halo(p,x,y,8, Color(134,231,255,int(59*intensity)))
            p.setBrush(Color(226,249,255,int(88+157*intensity)))
            p.drawEllipse(P(x,y),r,r)
    p.setFont(font(16,500,persian=True))
    p.setPen(Color('#ffbcac' if error else '#e1eff8'))
    text='برنامه باز نشد. گزارش خطا را بررسی کنید.' if error else 'در حال آماده‌سازی محیط کار'
    p.drawText(R(224,356,546,39),Qt.AlignVCenter|Qt.AlignRight,'\u200f'+text)
    p.setPen(Qt.NoPen)
    p.setBrush(Color('#243b50'))
    p.drawRoundedRect(R(50,405,720,4),2,2)
    if still or error:
        p.setBrush(Color('#ff957b' if error else '#78dcd7'))
        for x in range(54,767,14):
            p.drawEllipse(P(x,407),1.4,1.4)
        return
    x=410-256*math.cos(phase*2*math.pi)
    halo(p,x,407,22,'#327af9ee')
    p.setBrush(gradient(G.QLinearGradient(x-105,0,x+105,0),
        (0,'#0068bfff'),(.32,'#53d7f6'),(.5,'#d9fff8'),(.72,'#61e8d1'),(1,'#0068bfff')))
    p.drawRoundedRect(R(x-105,405,210,4),2,2)


class Opening(W.QWidget):
    def __init__(self, logo, version, start=None, still=None, geometry=None):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                        Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setWindowTitle('Fast Viewshed Studio Ultra')
        self.setAccessibleName('در حال آماده‌سازی محیط کار')
        self.epoch=time.monotonic() if start is None else start
        self.still=reduced_motion() if still is None else still
        self.failed=False
        self.art=None
        self.mirror=False
        self.logo=logo
        self.version=version
        self.stop=None
        if geometry is None:
            bounds=self.screen().availableGeometry()
            factor=min(1.,bounds.width()*.92/WIDTH,bounds.height()*.92/HEIGHT)
            rect=C.QRect(0,0,round(WIDTH*factor),round(HEIGHT*factor))
            rect.moveCenter(bounds.center())
        else:
            rect=C.QRect(*geometry)
        self.setGeometry(rect)
        self.clock=C.QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(25)
        self.clock.timeout.connect(self.update)

    def paintEvent(self,event):
        dpr=self.devicePixelRatioF()
        size=C.QSize(round(self.width()*dpr),round(self.height()*dpr))
        if self.mirror and (self.art.size()!=size or self.art.devicePixelRatio()!=dpr):
            C.QTimer.singleShot(0, W.QApplication.instance().quit)
            return
        if self.art is None or self.art.size()!=size or self.art.devicePixelRatio()!=dpr:
            self.art=G.QPixmap(size)
            self.art.setDevicePixelRatio(dpr)
            q=G.QPainter(self.art)
            try:
                q.scale(self.width()/WIDTH,self.height()/HEIGHT)
                landscape(q,self.logo,self.version)
            finally:
                q.end()
        p=G.QPainter(self)
        try:
            p.drawPixmap(0,0,self.art)
            p.scale(self.width()/WIDTH,self.height()/HEIGHT)
            frame(p, ((time.monotonic()-self.epoch)/3.2)%1,self.still,self.failed)
        finally:
            p.end()

    def showEvent(self,event):
        super().showEvent(event)
        if not self.still and not self.failed:
            self.clock.start()

    def hideEvent(self,event):
        self.clock.stop()
        if self.stop:
            self.stop.set()
        super().hideEvent(event)

    def fail(self):
        if self.stop:
            self.stop.set()
        self.clock.stop()
        self.failed=True
        self.setAccessibleName('خطا در راه‌اندازی')
        self.repaint()

    def finish(self, window):
        self.close()
        self.art = None
        self.logo = G.QImage()
        self.deleteLater()

    def keep_moving(self):
        # The first frame already exists. Use a UI-only helper if GUI construction
        # blocks Qt. It gets only the rendered background and a lifetime pipe.
        if self.still or self.art is None or self.stop is not None:
            return
        import threading
        import subprocess
        if not Path(sys.executable).stem.lower().startswith('python'):
            return
        stop=self.stop=threading.Event()
        W.QApplication.instance().aboutToQuit.connect(stop.set)
        rect=self.geometry().getRect()
        stamp=self.epoch
        image=self.art.toImage()
        image.setDevicePixelRatio(1)
        scale=self.devicePixelRatioF()
        def animate():
            if stop.wait(.08):  # No helper for quick launches. Never wait on the main thread.
                return
            data=C.QByteArray()
            buffer=C.QBuffer(data)
            if not buffer.open(C.QIODevice.WriteOnly) or not image.save(buffer,'PNG') or stop.is_set():
                return
            buffer.close()
            args=[sys.executable,'-B',str(Path(__file__).resolve()),'--motion',
                  str(stamp),str(scale),*map(str,rect)]
            try:
                with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
                    try:
                        if not stop.is_set():
                            proc.stdin.write(len(data).to_bytes(4,'little'))
                            proc.stdin.write(bytes(data))
                            proc.stdin.flush()
                            while not stop.wait(.25) and proc.poll() is None:
                                pass
                    finally:
                        proc.stdin.close()
                        try:
                            proc.wait(timeout=1)
                        except subprocess.TimeoutExpired:
                            proc.kill()
            except (OSError, ValueError):
                pass  # The main process retains its own usable splash.
        threading.Thread(target=animate,daemon=True,name='Startup animation').start()


def create_splash(preferences, default_logo, version):
    return Opening(logo_image(preferences,default_logo),version)


def motion_host():
    # No app imports, preferences, files, network or command messages.
    import threading
    length=int.from_bytes(sys.stdin.buffer.read(4),'little')
    if not 0<length<=32*1024*1024:
        return 1
    pixels=sys.stdin.buffer.read(length)
    if len(pixels)!=length:
        return 1
    ended=threading.Event()
    def watch():
        try:
            os.read(sys.stdin.fileno(),1)
        finally:
            ended.set()
    threading.Thread(target=watch,daemon=True).start()
    app=W.QApplication([sys.argv[0]])
    if ended.is_set():
        return 0
    view=Opening(G.QImage(),'',float(sys.argv[2]),False,list(map(int,sys.argv[4:])))
    view.art=G.QPixmap()
    if not view.art.loadFromData(pixels,'PNG'):
        return 1
    view.art.setDevicePixelRatio(float(sys.argv[3]))
    view.mirror=True
    def check_owner():
        if ended.is_set():
            app.quit()
    view.clock.timeout.connect(check_owner)
    if not ended.is_set() and view.devicePixelRatioF()==float(sys.argv[3]):
        view.show()
        return app.exec()
    return 0


if __name__=='__main__' and len(sys.argv)==8 and sys.argv[1]=='--motion':
    raise SystemExit(motion_host())
