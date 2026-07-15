# gui_obc.py — Arayüz 2: OBC (On-Board Computer) İzleme Paneli
# PC1'de çalışır. SoftwareBus'a doğrudan abone olur.

import sys
import queue
from collections import deque

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QProgressBar, QTextEdit,
    QGroupBox, QSizePolicy, QFrame, QSplitter
)
from PyQt5.QtCore import QTimer, Qt, pyqtSignal, QObject
from PyQt5.QtGui import QFont, QColor, QPalette, QFontDatabase

# Grafik için matplotlib (opsiyonel)
try:
    import matplotlib
    matplotlib.use('Qt5Agg')
    from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
    from matplotlib.figure import Figure
    import numpy as np
    HAS_MPL = True
except ImportError:
    HAS_MPL = False

# ─────────────────────────────────────────────
#  Stil Sabitleri
# ─────────────────────────────────────────────
BG_DARK   = "#0d1117"
BG_PANEL  = "#161b22"
BG_CARD   = "#1c2333"
C_CYAN    = "#58a6ff"
C_GREEN   = "#3fb950"
C_RED     = "#f85149"
C_ORANGE  = "#e3b341"
C_PURPLE  = "#bc8cff"
C_TEXT    = "#c9d1d9"
C_DIM     = "#8b949e"

BASE_STYLE = f"""
QMainWindow, QWidget {{
    background-color: {BG_DARK};
    color: {C_TEXT};
    font-family: 'Courier New', monospace;
}}
QGroupBox {{
    border: 1px solid #30363d;
    border-radius: 6px;
    margin-top: 10px;
    font-size: 11px;
    font-weight: bold;
    color: {C_DIM};
    padding: 8px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}}
QTextEdit {{
    background-color: {BG_PANEL};
    border: 1px solid #30363d;
    border-radius: 4px;
    color: {C_GREEN};
    font-family: 'Courier New', monospace;
    font-size: 11px;
}}
QProgressBar {{
    border: 1px solid #30363d;
    border-radius: 3px;
    background-color: {BG_PANEL};
    text-align: center;
    color: {C_TEXT};
    font-size: 10px;
    height: 16px;
}}
QProgressBar::chunk {{
    border-radius: 2px;
}}
QSplitter::handle {{
    background-color: #30363d;
}}
"""

MOD_RENK = {
    "SEYIR":       C_CYAN,
    "GOREV_AI":    C_PURPLE,
    "HABERLESME":  C_GREEN,
    "SAFE_MODE":   C_RED,
    "ISITICI_MODU": C_ORANGE,
    "HARD_RESET":  C_RED,
    "DERIN_UYKU":  C_DIM,
    "BASLATILIYOR": C_DIM,
}

# ─────────────────────────────────────────────
#  LED Göstergesi
# ─────────────────────────────────────────────
class LED(QLabel):
    def __init__(self, text):
        super().__init__()
        self._text = text
        self.set_ok(True)

    def set_ok(self, ok: bool):
        c = C_GREEN if ok else C_RED
        self.setStyleSheet(f"""
            color: {c};
            font-size: 13px;
            font-family: 'Courier New', monospace;
            padding: 3px 6px;
            background-color: {BG_CARD};
            border-left: 3px solid {c};
            border-radius: 2px;
        """)
        simge = "●" if ok else "✖"
        durum = "NOMİNAL" if ok else "HATA"
        self.setText(f" {simge}  {self._text:<20} {durum}")


# ─────────────────────────────────────────────
#  Küçük Canlı Grafik (matplotlib)
# ─────────────────────────────────────────────
class MiniGrafik(FigureCanvasQTAgg if HAS_MPL else QLabel):
    def __init__(self, baslik, renk, min_y, max_y, parent=None):
        if not HAS_MPL:
            super().__init__(f"[Grafik — {baslik}]")
            self.setStyleSheet(f"color: {C_DIM}; font-size: 11px; padding: 8px;")
            self.veri = deque(maxlen=60)
            return

        self.veri = deque(maxlen=60)
        self.renk = renk
        self.min_y = min_y
        self.max_y = max_y

        fig = Figure(figsize=(3, 1.4), dpi=90, facecolor=BG_PANEL)
        self.ax = fig.add_subplot(111)
        self.ax.set_facecolor(BG_CARD)
        self.ax.tick_params(colors=C_DIM, labelsize=8)
        for spine in self.ax.spines.values():
            spine.set_edgecolor("#30363d")
        self.ax.set_title(baslik, color=C_DIM, fontsize=9, pad=3)
        self.line, = self.ax.plot([], [], color=renk, linewidth=1.5)
        self.ax.set_ylim(min_y, max_y)
        fig.tight_layout(pad=0.5)

        super().__init__(fig)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def ekle_veri(self, deger):
        self.veri.append(deger)
        if not HAS_MPL:
            return
        x = list(range(len(self.veri)))
        y = list(self.veri)
        self.line.set_data(x, y)
        self.ax.set_xlim(0, max(60, len(x)))
        self.draw_idle()


# ─────────────────────────────────────────────
#  Ana OBC Penceresi
# ─────────────────────────────────────────────
class OBCPanel(QMainWindow):
    def __init__(self, software_bus):
        super().__init__()
        self.bus = software_bus

        # Thread-safe veri kuyrukları
        self.q_telemetri = queue.Queue()
        self.q_gnc = queue.Queue()
        self.q_fdir = queue.Queue()   # saglik dict'i
        self.q_log = queue.Queue()    # Sistem loglari

        self.bus.subscribe("TELEMETRI", self.q_telemetri.put)
        self.bus.subscribe("GNC_CIKTI", self.q_gnc.put)
        self.bus.subscribe("FDIR_SAGLIK", self.q_fdir.put)
        self.bus.subscribe("SYSTEM_LOG", self.q_log.put)

        # Son veriler
        self.son_tel = {}
        self.son_gnc = {"RW_PWM": 0, "TH_PWM": 0}
        self.son_mod = "BASLATILIYOR"

        self._kur_ui()

        # Yenileme zamanlayıcısı — 200ms (5 Hz)
        self.timer = QTimer()
        self.timer.timeout.connect(self._yenile)
        self.timer.start(200)

    # ── UI Kurulumu ──────────────────────────
    def _kur_ui(self):
        self.setWindowTitle("CubeSat-1 │ OBC İzleme Paneli")
        self.resize(1100, 680)
        self.setStyleSheet(BASE_STYLE)

        merkez = QWidget()
        self.setCentralWidget(merkez)
        ana = QVBoxLayout(merkez)
        ana.setSpacing(6)
        ana.setContentsMargins(8, 8, 8, 8)

        # ── Üst Başlık Barı ──
        ana.addWidget(self._ust_bar())

        # ── 3 Sütun İçerik ──
        splitter = QSplitter(Qt.Horizontal)

        splitter.addWidget(self._telemetri_paneli())
        splitter.addWidget(self._fdir_paneli())
        splitter.addWidget(self._gnc_paneli())
        splitter.setSizes([360, 340, 300])

        ana.addWidget(splitter, stretch=1)

        # ── Alt Log Alanı ──
        ana.addWidget(self._log_paneli())

    def _ust_bar(self):
        w = QWidget()
        w.setStyleSheet(f"background-color: {BG_PANEL}; border-radius: 6px;")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(12, 8, 12, 8)

        lbl = lambda txt, c=C_TEXT, b=False: (
            lambda l=QLabel(txt): (
                l.setStyleSheet(f"color:{c}; font-size:{'13' if b else '12'}px; font-weight:{'bold' if b else 'normal'};"),
                l
            )[-1]
        )()

        self.lbl_baslik = lbl("◈ CubeSat-1  OBC", C_CYAN, True)
        self.lbl_mod    = QLabel("MOD: --")
        self.lbl_mod.setStyleSheet(f"color:{C_DIM}; font-size:13px; font-weight:bold; padding: 2px 10px; border-radius:4px; background:{BG_CARD};")
        self.lbl_zaman  = lbl("T+0.0s", C_DIM)
        self.lbl_voltaj = lbl("-.--V",  C_ORANGE, True)
        self.lbl_komut  = lbl("Son Komut: YOK", C_DIM)

        for w2 in [self.lbl_baslik, self.lbl_mod, self.lbl_zaman, self.lbl_voltaj, self.lbl_komut]:
            lay.addWidget(w2)
        lay.addStretch()
        return w

    def _telemetri_paneli(self):
        gb = QGroupBox("📡  TELEMETRİ")
        lay = QVBoxLayout(gb)

        # Sayısal göstergeler
        self.tel_lbls = {}
        satirlar = [
            ("Enlem",   "Lat",        "°N"),
            ("Boylam",  "Lon",        "°E"),
            ("Voltaj",  "Bat_Volt",   "V"),
            ("Sıcaklık","Bat_Temp",   "°C"),
            ("Gyro Z",  "Gyro_Z_dps","dps"),
            ("Güneş",   "Sun_Flag",   ""),
            ("Bölge",   "Target_Zone",""),
            ("GS Bağ.", "GS_Link",    ""),
            ("Yapay Zeka", "AI_Cam",  ""),
            ("X-Band TX",  "X_Band",  ""),
            ("Isıtıcı", "Isitici",    ""),
        ]
        grid = QGridLayout()
        for i, (ad, anahtar, birim) in enumerate(satirlar):
            grid.addWidget(QLabel(f"{ad}:"), i, 0)
            val = QLabel("---")
            val.setStyleSheet(f"color:{C_CYAN}; font-weight:bold;")
            val.setAlignment(Qt.AlignRight)
            grid.addWidget(val, i, 1)
            if birim:
                grid.addWidget(QLabel(birim), i, 2)
            self.tel_lbls[anahtar] = (val, birim)
        lay.addLayout(grid)

        # Grafikler
        if HAS_MPL:
            lay.addSpacing(6)
            self.g_voltaj = MiniGrafik("Voltaj (V)", C_ORANGE, 5.5, 8.6)
            self.g_sicak  = MiniGrafik("Sıcaklık (°C)", C_RED, -30, 60)
            lay.addWidget(self.g_voltaj)
            lay.addWidget(self.g_sicak)
        else:
            self.g_voltaj = self.g_sicak = None

        return gb

    def _fdir_paneli(self):
        gb = QGroupBox("🛡  FDIR SAĞLIK DURUMU")
        lay = QVBoxLayout(gb)
        lay.setSpacing(5)

        self.leds = {}
        sensor_ler = [
            ("IMU",             "IMU"),
            ("Yıldız İzleyici", "Yildiz_Izleyici"),
            ("EPS Voltaj",      "EPS_Voltaj"),
            ("Bat. Sıcaklık",   "Batarya_Sicaklik"),
            ("I2C Veriyolu",    "I2C_Veriyolu"),
            ("OBC (WDG)",       "OBC_Kilitli"),
            ("Termal Kilit",    "Termal_Kilit"),
        ]
        for ad, anahtar in sensor_ler:
            led = LED(ad)
            # OBC_Kilitli ve Termal_Kilit: True = HATA
            lay.addWidget(led)
            self.leds[anahtar] = (led, anahtar in ("OBC_Kilitli", "Termal_Kilit"))

        lay.addStretch()
        return gb

    def _gnc_paneli(self):
        gb = QGroupBox("🎯  GNC KONTROL DURUMU")
        lay = QVBoxLayout(gb)

        lbl_stil = f"color:{C_DIM}; font-size:11px;"

        def satir(ad, renk=C_CYAN):
            l_ad = QLabel(f"{ad}:")
            l_ad.setStyleSheet(lbl_stil)
            l_val = QLabel("---")
            l_val.setStyleSheet(f"color:{renk}; font-weight:bold;")
            l_val.setAlignment(Qt.AlignRight)
            h = QHBoxLayout()
            h.addWidget(l_ad)
            h.addWidget(l_val)
            return h, l_val

        h, self.gnc_mesafe = satir("Hedefe Mesafe", C_CYAN)
        lay.addLayout(h)
        h, self.gnc_kertiz = satir("Kerteriz Hatası", C_ORANGE)
        lay.addLayout(h)

        lay.addSpacing(8)

        # RW PWM bar
        rw_lbl = QLabel("Tepki Tekerleği (RW_PWM)")
        rw_lbl.setStyleSheet(lbl_stil)
        lay.addWidget(rw_lbl)
        self.bar_rw = QProgressBar()
        self.bar_rw.setRange(0, 255)
        self.bar_rw.setStyleSheet(f"QProgressBar::chunk {{ background-color: {C_PURPLE}; }}")
        lay.addWidget(self.bar_rw)

        lay.addSpacing(4)

        # TH PWM bar
        th_lbl = QLabel("Ana İtici (TH_PWM)")
        th_lbl.setStyleSheet(lbl_stil)
        lay.addWidget(th_lbl)
        self.bar_th = QProgressBar()
        self.bar_th.setRange(0, 255)
        self.bar_th.setStyleSheet(f"QProgressBar::chunk {{ background-color: {C_ORANGE}; }}")
        lay.addWidget(self.bar_th)

        lay.addStretch()
        return gb

    def _log_paneli(self):
        gb = QGroupBox("📋  SİSTEM LOGU")
        gb.setMaximumHeight(130)
        lay = QVBoxLayout(gb)
        self.log_kutu = QTextEdit()
        self.log_kutu.setReadOnly(True)
        self.log_kutu.setMaximumHeight(100)
        lay.addWidget(self.log_kutu)
        return gb

    # ── Veri Yenileme ────────────────────────
    def _yenile(self):
        self._isle_telemetri()
        self._isle_gnc()
        self._isle_fdir()
        self._isle_log()

    def _isle_fdir(self):
        saglik = None
        while not self.q_fdir.empty():
            saglik = self.q_fdir.get_nowait()
        if saglik: self.fdir_guncelle(saglik)

    def _isle_log(self):
        while not self.q_log.empty():
            msg = self.q_log.get_nowait()
            self.log_yaz(msg)

    def _isle_telemetri(self):
        t = None
        while not self.q_telemetri.empty():
            t = self.q_telemetri.get_nowait()
        if t is None:
            return

        self.son_tel = t
        mod = t.get("Sys_Mode", self.son_mod)

        # Başlık barını güncelle
        self.lbl_zaman.setText(f"T+{t.get('Time_s', 0):.0f}s")
        v = t.get("Bat_Volt", 0)
        self.lbl_voltaj.setText(f"{v:.2f}V")
        volt_renk = C_GREEN if v > 7.4 else (C_ORANGE if v > 6.5 else C_RED)
        self.lbl_voltaj.setStyleSheet(f"color:{volt_renk}; font-size:13px; font-weight:bold;")

        if mod != self.son_mod:
            self.log_yaz(f"[STATE] Mod Değişimi: {self.son_mod} → {mod}")
            self.son_mod = mod

        renk = MOD_RENK.get(mod, C_DIM)
        self.lbl_mod.setText(f"  {mod}  ")
        self.lbl_mod.setStyleSheet(
            f"color:{renk}; font-size:13px; font-weight:bold; "
            f"padding:2px 10px; border-radius:4px; "
            f"background:{BG_CARD}; border: 1px solid {renk};"
        )

        # Telemetri label'ları güncelle
        for anahtar, (lbl, birim) in self.tel_lbls.items():
            val = t.get(anahtar, "---")
            if isinstance(val, float):
                lbl.setText(f"{val:.3f}")
                lbl.setStyleSheet(f"color:{C_CYAN}; font-weight:bold;")
            else:
                sval = str(val)
                lbl.setText(sval)
                # Durum renkleri
                if sval == "ACIK": lbl.setStyleSheet(f"color:{C_GREEN}; font-weight:bold;")
                elif sval == "KAPALI": lbl.setStyleSheet(f"color:{C_DIM}; font-weight:bold;")
                elif sval == "HATA" or sval == "YOK": lbl.setStyleSheet(f"color:{C_RED}; font-weight:bold;")
                else: lbl.setStyleSheet(f"color:{C_CYAN}; font-weight:bold;")

        # Grafiklere veri ekle
        if HAS_MPL:
            self.g_voltaj.ekle_veri(t.get("Bat_Volt", 0))
            self.g_sicak.ekle_veri(t.get("Bat_Temp", 0))

        # Son komut
        son_k = t.get("Son_Alinan_Komut", "YOK")
        self.lbl_komut.setText(f"Son Komut: {son_k}")

    def _isle_gnc(self):
        gnc = None
        while not self.q_gnc.empty():
            gnc = self.q_gnc.get_nowait()
        if gnc is None:
            return

        rw = gnc.get("RW_PWM", 0)
        th = gnc.get("TH_PWM", 0)
        self.bar_rw.setValue(abs(rw))
        self.bar_rw.setFormat(f"RW: {rw:+d}")
        self.bar_th.setValue(th)
        self.bar_th.setFormat(f"TH: {th}")

    def fdir_guncelle(self, saglik: dict):
        """Dışarıdan (main_otonom thread'inden) çağrılır, thread-safe değil!
        Bu yüzden direkt queue'ya koy yerine sadece son değeri sakla."""
        for anahtar, (led, ters) in self.leds.items():
            deger = saglik.get(anahtar, True)
            led.set_ok(deger if not ters else not deger)

    def log_yaz(self, mesaj: str):
        t_s = self.son_tel.get("Time_s", 0)
        
        # İçeriğe göre HTML renklendirme
        renk = "#bbbbbb"  # Varsayılan
        if "🚨" in mesaj or "[DONANIM HATASI]" in mesaj or "WATCHDOG" in mesaj:
            renk = "#ff4444" # Kırmızı
        elif "⭐⭐" in mesaj or "[X-BAND AKTİF]" in mesaj:
            renk = "#00ffcc" # Cyan/Yeşilimsi
        elif "👁" in mesaj or "[YAPAY ZEKA]" in mesaj:
            renk = "#cc88ff" # Mor
        elif "[GÜZERGAH SAPMASI]" in mesaj:
            renk = "#ffaa00" # Turuncu
        elif "[STATE]" in mesaj:
            renk = "#88ccff" # Mavi

        formatli_mesaj = f'<span style="color:{renk};">[T+{t_s:.0f}s] {mesaj}</span>'
        self.log_kutu.append(formatli_mesaj)
        self.log_kutu.verticalScrollBar().setValue(
            self.log_kutu.verticalScrollBar().maximum()
        )
