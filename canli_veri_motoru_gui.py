import sys
import math
import numpy as np
import os
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *
import pyqtgraph.opengl as gl
from OpenGL.GL import *
from OpenGL.GLU import *

from software_bus import SoftwareBus
from canli_veri_motoru import VeriMotoru

# ─────────────────────────────────────────────
#  STİL
# ─────────────────────────────────────────────
STYLE_MAIN = """
QMainWindow, QWidget#merkez { background-color: #08090d; }
QScrollArea  { border: none; background-color: transparent; }
QScrollBar:vertical { background:#111; width:6px; border-radius:3px; }
QScrollBar::handle:vertical { background:#00ff9044; border-radius:3px; }
QGroupBox {
    color:#00ff90; font-weight:bold; font-family:'Consolas'; font-size:11px;
    border:1px solid #1a3a2a; border-radius:6px;
    margin-top:12px; padding-top:18px; background-color:#0c120f;
}
QGroupBox::title { subcontrol-origin:margin; left:10px; padding:0 4px;
                   color:#00ff90; letter-spacing:2px; }
QLabel { color:#b0c4b1; font-family:'Consolas'; font-size:11px; }
QLabel#val      { color:#00ff90; font-size:13px; font-weight:bold; }
QLabel#header   { color:#00ff90; font-size:20px; font-weight:bold; letter-spacing:4px; }
QLabel#sub_header { color:#446655; font-size:10px; letter-spacing:2px; }
QLineEdit { background-color:#0e1a14; color:#00ff90; border:1px solid #1a3a2a;
            border-radius:4px; padding:5px 8px; font-family:'Consolas'; font-size:11px; }
QLineEdit:focus { border:1px solid #00ff90; }
QPushButton { background-color:#0d2e1e; color:#00ff90; border:1px solid #1a6040;
              border-radius:4px; padding:7px 12px; font-weight:bold;
              font-family:'Consolas'; font-size:10px; letter-spacing:1px; }
QPushButton:hover { background-color:#0f4030; border:1px solid #00ff90; color:#fff; }
QPushButton:pressed { background-color:#00ff9033; }
QPushButton#btn_red    { background-color:#2e0d0d; color:#ff6060; border:1px solid #602020; }
QPushButton#btn_red:hover    { background-color:#401010; border:1px solid #ff4444; color:#fff; }
QPushButton#btn_blue   { background-color:#0d1a2e; color:#60aaff; border:1px solid #204060; }
QPushButton#btn_blue:hover   { background-color:#102040; border:1px solid #60aaff; color:#fff; }
QPushButton#btn_yellow { background-color:#2e2a0d; color:#ffdd60; border:1px solid #605020; }
QPushButton#btn_yellow:hover { background-color:#403010; border:1px solid #ffdd60; color:#fff; }
QSlider::groove:horizontal { height:4px; background:#1a3a2a; border-radius:2px; }
QSlider::handle:horizontal { background:#00ff90; width:14px; height:14px;
                              margin:-5px 0; border-radius:7px; }
QSlider::sub-page:horizontal { background:#00ff9066; border-radius:2px; }
QFrame#divider { background:#1a3a2a; max-height:1px; }
"""


def divider():
    f = QFrame(); f.setObjectName("divider"); f.setFrameShape(QFrame.HLine)
    return f


# ─────────────────────────────────────────────
#  TELEMETRİ SATIRI
# ─────────────────────────────────────────────
class TelRow(QWidget):
    def __init__(self, ad, birim=""):
        super().__init__()
        self.birim = birim
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        self.lbl_ad  = QLabel(ad)
        self.lbl_ad.setStyleSheet("color:#446655; font-size:10px; letter-spacing:1px;")
        self.lbl_val = QLabel("---")
        self.lbl_val.setObjectName("val")
        self.lbl_val.setAlignment(Qt.AlignRight)
        lay.addWidget(self.lbl_ad); lay.addStretch(); lay.addWidget(self.lbl_val)

    def set(self, val, renk=None):
        self.lbl_val.setText(f"{val} {self.birim}" if self.birim else str(val))
        if renk == "warn":
            self.lbl_val.setStyleSheet("color:#ffaa00;font-size:13px;font-weight:bold;")
        elif renk == "crit":
            self.lbl_val.setStyleSheet("color:#ff4444;font-size:13px;font-weight:bold;")
        elif renk == "off":
            self.lbl_val.setStyleSheet("color:#333;font-size:13px;font-weight:bold;")
        else:
            self.lbl_val.setStyleSheet("color:#00ff90;font-size:13px;font-weight:bold;")


# ─────────────────────────────────────────────
#  DÜNYA KÜRESİ  (Fotoğraf VEYA Prosedürel)
#
#  KULLANIM:
#    earth.jpg (veya earth.png) dosyasını
#    ( agirlik/veri dosyalarini bu klasore koyun)
#    → Kod otomatik algılar, Pillow ile piksel rengi
#       okur ve vertex'e atar (OpenGL texture yok)
#    → Dosya yoksa prosedürel biyom sistemi devreye girer
# ─────────────────────────────────────────────
def build_earth_sphere(radius=6.37):
    SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    tex_file   = None
    for name in ("earth.jpg", "earth.png", "Earth.jpg", "Earth.png",
                 "world.jpg", "world.png"):
        p = os.path.join(SCRIPT_DIR, name)
        if os.path.exists(p):
            tex_file = p
            break

    md    = gl.MeshData.sphere(rows=96, cols=192)
    verts = md.vertexes()
    faces = md.faces()

    lat  = np.degrees(np.arcsin(np.clip(verts[:, 2], -1.0, 1.0)))
    lon  = np.degrees(np.arctan2(verts[:, 1], verts[:, 0]))
    alat = np.abs(lat)

    # ── YÖNTEM 1: Fotoğraftan piksel rengi ──────────────────
    C = None
    if tex_file:
        try:
            from PIL import Image
            Image.MAX_IMAGE_PIXELS = None   # NASA tam cozunurluk icin limit kaldir
            img = Image.open(tex_file).convert('RGB')
            # Cok buyuk resmi kucult (96x192 vertex icin 4096x2048 yeterli)
            if img.width > 4096:
                img = img.resize((4096, 2048), Image.LANCZOS)
            img_arr = np.array(img, dtype=np.float32) / 255.0
            h, w   = img_arr.shape[:2]
            # lat/lon → UV koordinatı
            u = np.floor((lon + 180.0) / 360.0 * w).astype(int) % w
            v = np.floor((90.0  - lat) / 180.0 * h).astype(int)
            v = np.clip(v, 0, h - 1)
            # Piksel renklerini al
            C       = np.ones((len(verts), 4), dtype=np.float32)
            C[:,:3] = img_arr[v, u]
            print(f"[SİSTEM] Fotoğraf yüklendi: {tex_file}  ({w}x{h})")
        except ImportError:
            print("[UYARI] Pillow kurulu değil — pip install Pillow")
        except Exception as e:
            print(f"[UYARI] Fotoğraf okunamadı ({e}) — prosedürel kullanılıyor")

    # ── YÖNTEM 2: Prosedürel biyom (yedek) ──────────────────
    if C is None:
        print("[SİSTEM] earth.jpg bulunamadı — prosedürel biyom aktif")

        def box(la, lb, lo_a, lo_b):
            return (lat > la) & (lat < lb) & (lon > lo_a) & (lon < lo_b)

        NA  = box(24,72,-140,-52) | box(10,24,-112,-83) | box(5,14,-92,-77)
        SA  = box(-57,13,-82,-34)
        EU  = box(36,72,-10,40)   | box(50,60,-8,2)
        AS  = (box(5,78,26,145)   | box(5,30,65,92)  | box(-10,20,90,142))
        AF  = box(-35,37,-18,52)
        AU  = box(-42,-10,114,154)| box(-10,6,130,152)
        GR  = box(60,85,-55,-15)
        ANT = lat < -68
        ARC = lat > 78
        land  = NA | SA | EU | AS | AF | AU | GR
        polar = ANT | ARC

        b_trop = ((box(-15,8,-74,-44) | box(-5,6,10,32) | box(-6,18,95,141)) & land)
        b_sav  = land & ~b_trop & (alat < 25)
        b_des  = (box(14,35,-18,40) | box(14,32,38,62) | box(35,50,95,120) |
                  box(-32,-15,115,150) | box(-35,-17,-76,-64) | box(-30,-17,10,22) |
                  box(28,38,-120,-108)) & land
        b_temp = land & ~b_trop & ~b_sav & ~b_des & (alat>=20) & (alat<57)
        b_bor  = land & (alat>=55) & (alat<67) & ~polar
        b_tund = land & (alat>=67) & ~polar
        b_mnt  = (box(25,42,65,98) | box(-55,5,-78,-64) | box(28,62,-125,-100) |
                  box(43,49,5,17)  | box(35,42,35,45)) & land
        b_snow = b_mnt & ((alat > 32) | box(-7,7,65,98))

        noise  = (np.sin(lat*0.29)*np.cos(lon*0.23)*0.045 +
                   np.cos(lat*0.17)*np.sin(lon*0.41)*0.025).astype(np.float32)
        C      = np.zeros((len(verts), 4), dtype=np.float32)
        C[:, 3] = 1.0
        C[~land & ~polar]               = [0.032, 0.130, 0.450, 1.0]
        C[~land & ~polar & (alat<30)]   = [0.038, 0.200, 0.580, 1.0]
        C[~land & ~polar & (alat>60)]   = [0.025, 0.090, 0.280, 1.0]
        C[land  & ~polar]  = [0.26, 0.42, 0.14, 1.0]
        C[b_sav]           = [0.55, 0.52, 0.16, 1.0]
        C[b_trop]          = [0.06, 0.38, 0.06, 1.0]
        C[b_des]           = [0.76, 0.64, 0.30, 1.0]
        C[b_temp]          = [0.22, 0.42, 0.14, 1.0]
        C[b_bor]           = [0.16, 0.32, 0.14, 1.0]
        C[b_tund]          = [0.46, 0.44, 0.34, 1.0]
        C[b_mnt]           = [0.52, 0.50, 0.46, 1.0]
        C[b_snow]          = [0.84, 0.87, 0.90, 1.0]
        C[polar]           = [0.88, 0.92, 0.97, 1.0]
        C[:, :3] = np.clip(C[:, :3] + noise[:, np.newaxis], 0, 1)


    # ── Aydınlatma: difüz + okyanus speküler ─────────────────
    light = np.array([0.68, 0.42, 0.60], dtype=np.float32)
    light /= np.linalg.norm(light)

    # Birim normaller = birim küre üzerindeki vertex pozisyonları
    diffuse = np.clip(verts @ light, 0.0, 1.0).astype(np.float32)
    ambient = 0.30
    shading = (ambient + (1.0 - ambient) * diffuse).astype(np.float32)

    # Okyanus speküler (yüzey parıltısı)
    half = light + np.array([0.0, 0.0, 1.0], dtype=np.float32)
    half /= np.linalg.norm(half)
    spec  = (np.clip(verts @ half, 0.0, 1.0) ** 28 * 0.55).astype(np.float32)
    # Okyanus maskesi: prosedürel=land/polar maske, texture=mavi baskın pikseller
    try:
        ocean = ~land & ~polar
    except NameError:
        # Texture modunda mavi baskın pikselleri okyanus say
        ocean = (C[:, 2] > C[:, 0] * 1.3) & (C[:, 2] > C[:, 1] * 1.1)
    shading = np.where(ocean, shading + spec, shading).astype(np.float32)

    # Terminator (gece/gündüz) — güneş tarafı tam parlak, karanlık taraf soluk
    terminator = np.clip(diffuse * 3.0, 0.3, 1.0)
    C[:, :3] *= (shading * terminator)[:, np.newaxis]
    C[:, :3]  = np.clip(C[:, :3], 0, 1)

    md2  = gl.MeshData(vertexes=verts * radius, faces=faces, vertexColors=C)
    mesh = gl.GLMeshItem(meshdata=md2, smooth=True, glOptions='opaque')
    return mesh


# ─────────────────────────────────────────────
#  ANA PENCERE
# ─────────────────────────────────────────────
class SimilasyonArayuzu(QMainWindow):
    def __init__(self, motor, bus):
        super().__init__()
        self.motor = motor
        self.bus   = bus
        self.setWindowTitle("CubeSat-1  |  MISSION CONTROL  |  3D YER KONTROL İSTASYONU")
        self.setGeometry(40, 40, 1440, 900)
        self.setStyleSheet(STYLE_MAIN)
        self.initUI()
        self.timer = QTimer()
        self.timer.timeout.connect(self.dongu)
        self.timer.start(100)  # 10 Hz — akıcı ama fazla hızlı değil

    def initUI(self):
        merkez = QWidget(); merkez.setObjectName("merkez")
        self.setCentralWidget(merkez)
        ana = QHBoxLayout(merkez)
        ana.setContentsMargins(8,8,8,8); ana.setSpacing(8)
        self._build_3d_panel(ana)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True); scroll.setFixedWidth(400)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sag = QWidget(); sag.setStyleSheet("background:transparent;")
        self.sag_layout = QVBoxLayout(sag)
        self.sag_layout.setContentsMargins(4,4,4,4); self.sag_layout.setSpacing(8)

        self._build_header()
        self._build_telemetri_enerji()
        self._build_telemetri_konum()
        self._build_telemetri_sensor()
        self._build_kontrol_voltaj()
        self._build_kontrol_konum()
        self._build_kontrol_sicaklik()
        self._build_kontrol_sistemler()
        self._build_kontrol_fdir()
        self._build_kontrol_sim()
        self._build_kontrol_reset()
        self.sag_layout.addStretch()
        scroll.setWidget(sag); ana.addWidget(scroll)

    # ── 3D panel ──────────────────────────────────────────────
    def _build_3d_panel(self, parent):
        self.gl_view = gl.GLViewWidget()
        self.gl_view.setBackgroundColor("#020408")
        self.gl_view.setCameraPosition(distance=28, elevation=25, azimuth=45)

        self.dunya = build_earth_sphere()
        self.gl_view.addItem(self.dunya)

        R, inkl = 11.5, math.radians(43.5)  # Karadeniz'e paralel yörünge
        t = np.linspace(0, 2*np.pi, 360)
        ox = R*np.cos(t); oy = R*np.sin(t)*math.cos(inkl); oz = R*np.sin(t)*math.sin(inkl)
        self.gl_view.addItem(gl.GLLinePlotItem(
            pos=np.column_stack([ox,oy,oz]), color=(0.0,1.0,0.5,0.30), width=1.2))

        for pts, col in [
            ([[-14,0,0],[14,0,0]], (1,.2,.2,.12)),
            ([[0,-14,0],[0,14,0]], (.2,1,.2,.12)),
            ([[0,0,-14],[0,0,14]], (.2,.5,1,.12)),
        ]:
            self.gl_view.addItem(gl.GLLinePlotItem(
                pos=np.array(pts,dtype=float), color=col, width=0.8))

        self.uydu_dot = gl.GLScatterPlotItem(
            pos=np.array([[R,0,0]]), color=np.array([[1.,1.,0.,1.]]),
            size=14, pxMode=True)
        self.gl_view.addItem(self.uydu_dot)
        
        # YENI: İdeal Yörünge Gölgesi (Opak Kırmızı ve Büyük)
        self.ideal_uydu_dot = gl.GLScatterPlotItem(
            pos=np.array([[R,0,0]]), color=np.array([[1.0, 0.0, 0.0, 1.0]]), 
            size=18, pxMode=True)
        self.gl_view.addItem(self.ideal_uydu_dot)

        self.nadir_line = gl.GLLinePlotItem(
            pos=np.array([[0.,0.,0.],[R,0.,0.]]), color=(1.,1.,0.,.25), width=1.0)
        self.gl_view.addItem(self.nadir_line)

        self.trail_maxlen = 80
        self.trail_pts = np.zeros((self.trail_maxlen, 3))
        self.trail_idx = 0
        self.trail_item = gl.GLLinePlotItem(
            pos=self.trail_pts, color=(0.2,1.,0.5,.5), width=2)
        self.gl_view.addItem(self.trail_item)

        parent.addWidget(self.gl_view, 70)

    # ── Yardımcı ──────────────────────────────────────────────
    def _grp(self, baslik):
        g = QGroupBox(baslik)
        l = QVBoxLayout(g); l.setSpacing(4); l.setContentsMargins(10,10,10,10)
        self.sag_layout.addWidget(g); return l

    def _build_header(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0,0,0,0)
        lbl = QLabel("◈ CubeSat-1"); lbl.setObjectName("header"); lbl.setAlignment(Qt.AlignCenter)
        sub = QLabel("LIVE TELEMETRY & COMMAND INTERFACE")
        sub.setObjectName("sub_header"); sub.setAlignment(Qt.AlignCenter)
        v.addWidget(lbl); v.addWidget(sub); self.sag_layout.addWidget(w)

    # ── Telemetri ─────────────────────────────────────────────
    def _build_telemetri_enerji(self):
        l = self._grp("⚡  ENERJİ & TERMAL")
        self.row_voltaj   = TelRow("BATARYA","V")
        self.row_sicaklik = TelRow("SICAKLIK","°C")
        self.row_mod      = TelRow("SİSTEM MODU")
        self.row_isitici  = TelRow("ISITICI")
        self.row_sun      = TelRow("GÜNEŞ GÖRÜŞİ")
        for r in [self.row_voltaj,self.row_sicaklik,self.row_mod,self.row_isitici,self.row_sun]:
            l.addWidget(r)

    def _build_telemetri_konum(self):
        l = self._grp("🛸  KONUM & YÖRÜNGE")
        self.row_enlem    = TelRow("ENLEM","°N")
        self.row_boylam   = TelRow("BOYLAM","°E")
        self.row_yaw      = TelRow("YAW AÇISI","°")
        self.row_bolge    = TelRow("BÖLGE")
        self.row_gs       = TelRow("YER İSTASYONU")
        self.row_itici    = TelRow("İTİCİ YAKIT","%")
        self.row_zaman    = TelRow("SİM ZAMANI","s")
        for r in [self.row_enlem,self.row_boylam,self.row_yaw,
                  self.row_bolge,self.row_gs,self.row_itici,self.row_zaman]:
            l.addWidget(r)

    def _build_telemetri_sensor(self):
        l = self._grp("📡  SENSÖRLER & ALT SİSTEMLER")
        self.row_gyro  = TelRow("GYRO Z","dps")
        self.row_mag   = TelRow("MAG Z","µT")
        self.row_kamera= TelRow("AI KAMERA")
        self.row_xband = TelRow("X-BAND")
        for r in [self.row_gyro,self.row_mag,self.row_kamera,self.row_xband]:
            l.addWidget(r)

    # ── Kontroller ────────────────────────────────────────────
    def _build_kontrol_voltaj(self):
        l = self._grp("🔋  VOLTAJ KONTROLÜ")
        self.inp_v = QLineEdit(); self.inp_v.setPlaceholderText("Voltaj gir  (örn: 7.4)")
        b = QPushButton("▶  VOLTAJI SET ET ve KİLİTLE"); b.clicked.connect(self.set_v)
        l.addWidget(self.inp_v); l.addWidget(b)

    def _build_kontrol_konum(self):
        l = self._grp("📍  KONUM KONTROLÜ  (Enlem / Boylam)")
        row = QHBoxLayout()
        self.inp_lat = QLineEdit(); self.inp_lat.setPlaceholderText("Enlem  (örn: 41.0)")
        self.inp_lon = QLineEdit(); self.inp_lon.setPlaceholderText("Boylam  (örn: 29.0)")
        row.addWidget(self.inp_lat); row.addWidget(self.inp_lon)
        b = QPushButton("▶  UYDUYU IŞINLA"); b.setObjectName("btn_blue"); b.clicked.connect(self.set_p)
        l.addLayout(row); l.addWidget(b)
        
        # YENİ: Türkiye Denizleri (Görev) Bölgesine Işınlama (Ege'den Başlar)
        l.addSpacing(10)
        row2 = QHBoxLayout()
        b_karadeniz = QPushButton("🚀 Mavi Vatan (Ege) Bölgesine Işınla")
        b_karadeniz.setObjectName("btn_yellow")
        b_karadeniz.clicked.connect(lambda: self.bus.yayinla("MANUEL_MUDAHALE", {"tip": "KARADENIZ_ISINLA"}))
        row2.addWidget(b_karadeniz)
        l.addLayout(row2)

    def _build_kontrol_sicaklik(self):
        l = self._grp("🌡  SICAKLIK KONTROLÜ")
        self.inp_sic = QLineEdit(); self.inp_sic.setPlaceholderText("Hedef sıcaklık  (örn: -5.0)")
        b = QPushButton("▶  SICAKLIĞI SET ET ve KİLİTLE")
        b.setObjectName("btn_yellow"); b.clicked.connect(self.set_sicaklik)
        l.addWidget(self.inp_sic); l.addWidget(b)

    def _build_kontrol_sistemler(self):
        l = self._grp("⚙  ALT SİSTEM KONTROL")
        for ad, key in [("AI KAMERA","kamera"),("X-BAND TX","xband"),("ISITICI","isitici")]:
            row = QHBoxLayout()
            lbl = QLabel(ad); lbl.setMinimumWidth(90)
            ba = QPushButton("AÇIK"); bk = QPushButton("KAPALI"); bk.setObjectName("btn_red")
            ba.clicked.connect(lambda _,k=key: self.sistem_ac(k))
            bk.clicked.connect(lambda _,k=key: self.sistem_kapat(k))
            row.addWidget(lbl); row.addStretch(); row.addWidget(ba); row.addWidget(bk)
            l.addLayout(row)
        l.addWidget(divider())
        row2 = QHBoxLayout()
        self.inp_yakit = QLineEdit(); self.inp_yakit.setPlaceholderText("Yakıt kapasitesi  (0-100)")
        by = QPushButton("YENILE"); by.clicked.connect(self.set_yakit)
        row2.addWidget(self.inp_yakit); row2.addWidget(by)
        l.addLayout(row2)

    def _build_kontrol_fdir(self):
        l = self._grp("🛠  ARIZA SİMÜLASYONU (FDIR HATA VERDİR)")
        row1 = QHBoxLayout()
        b_imu = QPushButton("IMU SEU Sıçraması"); b_imu.setObjectName("btn_red")
        b_imu.clicked.connect(lambda: self.bus.yayinla("MANUEL_MUDAHALE", {"tip": "IMU_SEU", "deger": True}))
        
        b_obc = QPushButton("OBC WatchDog Kes"); b_obc.setObjectName("btn_red")
        b_obc.clicked.connect(lambda: self.bus.yayinla("MANUEL_MUDAHALE", {"tip": "OBC_KILIT", "deger": True}))
        row1.addWidget(b_imu); row1.addWidget(b_obc)
        l.addLayout(row1)

        row2 = QHBoxLayout()
        b_termal = QPushButton("Batarya Termal Şok"); b_termal.setObjectName("btn_yellow")
        b_termal.clicked.connect(lambda: self.bus.yayinla("MANUEL_MUDAHALE", {"tip": "TERMAL_KILIT", "deger": True}))
        
        b_eps = QPushButton("EPS Voltaj Çökmesi"); b_eps.setObjectName("btn_yellow")
        b_eps.clicked.connect(lambda: self.bus.yayinla("MANUEL_MUDAHALE", {"tip": "EPS_VOLTAJ", "deger": True}))
        row2.addWidget(b_termal); row2.addWidget(b_eps)
        l.addLayout(row2)

        row3 = QHBoxLayout()
        b_i2c = QPushButton("I2C Sensör Donması"); b_i2c.setObjectName("btn_red")
        b_i2c.clicked.connect(lambda: self.bus.yayinla("MANUEL_MUDAHALE", {"tip": "I2C_DONMA", "deger": True}))
        row3.addWidget(b_i2c); row3.addStretch()
        l.addLayout(row3)

    def _build_kontrol_sim(self):
        l = self._grp("⏱  SİMÜLASYON HIZI")
        self.lbl_sim = QLabel("Sim Hızı:  10 s/adım"); self.lbl_sim.setObjectName("val")
        self.sld_sim = QSlider(Qt.Horizontal)
        self.sld_sim.setRange(1,120); self.sld_sim.setValue(10)
        self.sld_sim.valueChanged.connect(lambda v: (
            setattr(self.motor,'sim_hizi_gui',v),
            self.lbl_sim.setText(f"Sim Hızı:  {v} s/adım")
        ))
        l.addWidget(self.lbl_sim); l.addWidget(self.sld_sim)

    def _build_kontrol_reset(self):
        l = self._grp("⟳  OTONOM KONTROLE DÖN")
        b = QPushButton("TÜM KİLİTLERİ SIFIRLA  –  OTONOM MOD")
        b.setObjectName("btn_red"); b.setMinimumHeight(40); b.clicked.connect(self.reset_all)
        l.addWidget(b)

    # ── Kontrol fonksiyonları ─────────────────────────────────
    def set_v(self):
        try: self.motor.voltaj=float(self.inp_v.text().replace(",",".")); self.motor.manuel_voltaj_kilidi=True
        except: pass

    def set_p(self):
        try:
            self.motor.enlem_offset  = float(self.inp_lat.text().replace(",",".")) - 43.5
            self.motor.boylam_offset = float(self.inp_lon.text().replace(",",".")) - 35.0
            self.motor.manuel_konum_kilidi = True
        except: pass

    def set_sicaklik(self):
        try: self.motor.sicaklik=float(self.inp_sic.text().replace(",",".")); self.motor.manuel_sicaklik_kilidi=True
        except: pass

    def sistem_ac(self, key):
        self.motor.manuel_sistem_kilidi = True
        if key=="kamera":  self.motor.ai_kamera="ACIK"
        if key=="xband":   self.motor.x_band="ACIK"
        if key=="isitici": self.motor.isitici="ACIK"

    def sistem_kapat(self, key):
        self.motor.manuel_sistem_kilidi = True
        if key=="kamera":  self.motor.ai_kamera="KAPALI"
        if key=="xband":   self.motor.x_band="KAPALI"
        if key=="isitici": self.motor.isitici="KAPALI"

    def set_yakit(self):
        try: self.motor.itici_kapasite=max(0,min(100,int(self.inp_yakit.text())))
        except: pass

    def reset_all(self):
        m = self.motor
        m.manuel_sistem_kilidi = False
        m.manuel_konum_kilidi = False
        m.enlem_offset = 0.0; m.boylam_offset = 0.0
        m.ai_kamera = "ACIK"; m.x_band = "ACIK"; m.isitici = "KAPALI"; m.itici_kapasite = 100
        m.mod = "NOMINAL"; m.uyku_kilit = False
        
        # FDIR hatalarını sıfırla - Veriyolu üzerinden
        self.bus.yayinla("MANUEL_MUDAHALE", {"tip": "TEMIZLE"})

    # ── Ana döngü ─────────────────────────────────────────────
    def dongu(self):
        dt = self.motor.sim_hizi_gui or self.motor.sim_hizi
        self.motor.zaman += dt
        enlem, boylam, bolge, ist, ideal_enlem, ideal_boylam, gyro, mag, sun = self.motor.yorunge_fizigi_hesapla()
        m = self.motor

        vr = "crit" if m.voltaj<6.5 else ("warn" if m.voltaj<7.0 else None)
        sr = "crit" if m.sicaklik<-10 or m.sicaklik>40 else \
             ("warn" if m.sicaklik<0  or m.sicaklik>30 else None)
        mr = {"TASARRUF":"warn","KRITIK":"crit","DERIN_UYKU":"crit"}.get(m.mod)
        vs = " [M]" if m.manuel_voltaj_kilidi else ""
        ss = " [M]" if m.manuel_sicaklik_kilidi else ""
        ps = " [M]" if m.manuel_konum_kilidi else ""

        self.row_voltaj.set(f"{m.voltaj:.3f}{vs}", vr)
        self.row_sicaklik.set(f"{m.sicaklik:.1f}{ss}", sr)
        self.row_mod.set(m.mod, mr)
        self.row_isitici.set(m.isitici, None if m.isitici=="ACIK" else "off")
        self.row_sun.set("◉ GÜNEŞ" if sun else "○ GÖLGE", None if sun else "off")
        self.row_enlem.set(f"{enlem:.3f}{ps}")
        self.row_boylam.set(f"{boylam:.3f}{ps}")
        self.row_yaw.set(f"{m.mevcut_yaw:.1f}")
        self.row_bolge.set(bolge)
        self.row_gs.set(ist if ist!="YOK" else "─", None if ist!="YOK" else "off")
        self.row_itici.set(m.itici_kapasite)
        self.row_zaman.set(int(m.zaman))
        self.row_gyro.set(f"{gyro:.4f}")
        self.row_mag.set(f"{mag:.2f}")
        self.row_kamera.set(m.ai_kamera, None if m.ai_kamera=="ACIK" else "off")
        self.row_xband.set(m.x_band,    None if m.x_band=="ACIK"    else "off")

        r = 11.5
        x = r*math.cos(math.radians(enlem))*math.cos(math.radians(boylam))
        y = r*math.cos(math.radians(enlem))*math.sin(math.radians(boylam))
        z = r*math.sin(math.radians(enlem))
        self.uydu_dot.setData(pos=np.array([[x,y,z]]))
        self.nadir_line.setData(pos=np.array([[0.,0.,0.],[x,y,z]]))
        
        # İdeal Uydu Pozisyonu Güncellemesi
        ix = r*math.cos(math.radians(ideal_enlem))*math.cos(math.radians(ideal_boylam))
        iy = r*math.cos(math.radians(ideal_enlem))*math.sin(math.radians(ideal_boylam))
        iz = r*math.sin(math.radians(ideal_enlem))
        self.ideal_uydu_dot.setData(pos=np.array([[ix,iy,iz]]))

        self.trail_pts[self.trail_idx % self.trail_maxlen] = [x,y,z]
        self.trail_idx += 1
        filled = min(self.trail_idx, self.trail_maxlen)
        start  = self.trail_idx % self.trail_maxlen
        ordered = np.roll(self.trail_pts, -start, axis=0)[-filled:]
        fade = np.zeros((filled,4)); fade[:,1]=1.; fade[:,3]=np.linspace(0.,0.7,filled)
        self.trail_item.setData(pos=ordered, color=fade)


# ─────────────────────────────────────────────
if __name__ == '__main__':
    bus   = SoftwareBus()
    motor = VeriMotoru(bus)
    app   = QApplication(sys.argv)
    gui   = SimilasyonArayuzu(motor, bus)
    gui.show()
    sys.exit(app.exec_())