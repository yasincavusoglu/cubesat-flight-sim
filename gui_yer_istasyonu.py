# gui_yer_istasyonu.py — Arayüz 3: Yer İstasyonu Paneli
# PC2'de bağımsız çalışır. UDP üzerinden PC1'den veri alır, komut gönderir.
# Çalıştır: python gui_yer_istasyonu.py --uydu-ip 192.168.1.XX

# ── Qt Plugin Yolu Düzeltmesi (cv2 çakışması önleme) ──────────────────────
import os, sys

def _qt_fix():
    try:
        import PyQt5
        p = os.path.join(os.path.dirname(PyQt5.__file__), "Qt5", "plugins")
        if os.path.isdir(p):
            os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = p
            return
    except Exception:
        pass
    for p in ["/usr/lib/x86_64-linux-gnu/qt5/plugins", "/usr/lib/qt5/plugins"]:
        if os.path.isdir(p):
            os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = p
            break

_qt_fix()
# ──────────────────────────────────────────────────────────────────────────


import sys
import socket
import json
import threading
import time
import argparse
import queue

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QPushButton, QTextEdit, QGroupBox,
    QLineEdit, QFrame, QSizePolicy, QScrollArea
)
from PyQt5.QtCore import QTimer, Qt, pyqtSignal, QObject
from PyQt5.QtGui import QFont, QColor

# ─────────────────────────────────────────────
#  Stil Sabitleri (OBC paneli ile aynı tema)
# ─────────────────────────────────────────────
BG_DARK  = "#0d1117"
BG_PANEL = "#161b22"
BG_CARD  = "#1c2333"
C_CYAN   = "#58a6ff"
C_GREEN  = "#3fb950"
C_RED    = "#f85149"
C_ORANGE = "#e3b341"
C_TEXT   = "#c9d1d9"
C_DIM    = "#8b949e"

STYLE = f"""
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
QTextEdit, QLineEdit {{
    background-color: {BG_PANEL};
    border: 1px solid #30363d;
    border-radius: 4px;
    color: {C_GREEN};
    font-family: 'Courier New', monospace;
    font-size: 12px;
    padding: 4px;
}}
QPushButton {{
    border-radius: 5px;
    padding: 8px 14px;
    font-family: 'Courier New', monospace;
    font-weight: bold;
    font-size: 12px;
    border: none;
}}
QPushButton:pressed {{
    opacity: 0.7;
}}
"""

BTN_NORMAL = f"background-color: {C_CYAN}; color: #0d1117;"
BTN_DANGER = f"background-color: {C_RED};  color: #ffffff;"
BTN_WARN   = f"background-color: {C_ORANGE}; color: #0d1117;"
BTN_SEND   = f"background-color: #238636; color: #ffffff;"


# ─────────────────────────────────────────────
#  Sinyal Köprüsü (Thread → Qt)
# ─────────────────────────────────────────────
class SinyalKoprusu(QObject):
    yeni_paket = pyqtSignal(dict)


# ─────────────────────────────────────────────
#  Yer İstasyonu Penceresi
# ─────────────────────────────────────────────
class YerIstasyonuPanel(QMainWindow):
    def __init__(self, uydu_ip: str, dinleme_port: int = 9000, uplink_port: int = 9001):
        super().__init__()
        self.uydu_ip      = uydu_ip
        self.dinleme_port = dinleme_port
        self.uplink_port  = uplink_port

        # Sinyal köprüsü
        self.kopru = SinyalKoprusu()
        self.kopru.yeni_paket.connect(self._paket_isle)

        # Gönderici soketi
        self.sock_gonder = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

        # Son bağlantı zamanı
        self.son_baglanti = 0.0

        self._kur_ui()

        # Bağlantı durumu zamanlayıcısı (500ms)
        self.con_timer = QTimer()
        self.con_timer.timeout.connect(self._baglanti_kontrol)
        self.con_timer.start(500)

        # UDP Dinleyici Thread
        self.dinleyici_thread = threading.Thread(
            target=self._udp_dinle, daemon=True
        )
        self.dinleyici_thread.start()

    # ── UI Kurulumu ──────────────────────────
    def _kur_ui(self):
        self.setWindowTitle("CubeSat-1 │ Yer İstasyonu Paneli")
        self.resize(950, 700)
        self.setStyleSheet(STYLE)

        merkez = QWidget()
        self.setCentralWidget(merkez)
        ana = QVBoxLayout(merkez)
        ana.setSpacing(6)
        ana.setContentsMargins(8, 8, 8, 8)

        # Üst bar
        ana.addWidget(self._ust_bar())

        # İçerik: Sol (Telemetri) + Sağ (AI + Komut)
        icerik = QHBoxLayout()
        icerik.addWidget(self._telemetri_paneli(), stretch=5)
        sag = QVBoxLayout()
        sag.addWidget(self._ai_panel(), stretch=1)
        sag.addWidget(self._komut_paneli(), stretch=1)
        icerik.addLayout(sag, stretch=4)
        ana.addLayout(icerik, stretch=1)

        # Alt log
        ana.addWidget(self._log_paneli())

    def _ust_bar(self):
        w = QWidget()
        w.setStyleSheet(f"background-color: {BG_PANEL}; border-radius: 6px;")
        h = QHBoxLayout(w)
        h.setContentsMargins(12, 8, 12, 8)

        baslik = QLabel("◈ CubeSat-1  YER İSTASYONU")
        baslik.setStyleSheet(f"color:{C_CYAN}; font-size:14px; font-weight:bold;")
        h.addWidget(baslik)

        h.addStretch()

        self.lbl_ip = QLabel(f"Uydu: {self.uydu_ip}")
        self.lbl_ip.setStyleSheet(f"color:{C_DIM}; font-size:11px;")
        h.addWidget(self.lbl_ip)

        h.addSpacing(20)

        self.lbl_signal = QLabel("●  SİNYAL YOK (LOS)")
        self.lbl_signal.setStyleSheet(f"color:{C_RED}; font-size:12px; font-weight:bold;")
        h.addWidget(self.lbl_signal)

        return w

    def _telemetri_paneli(self):
        gb = QGroupBox("📡  CANLI TELEMETRİ")
        grid = QGridLayout(gb)

        basliklar = ["PARAMETRE", "DEĞER"]
        for i, b in enumerate(basliklar):
            l = QLabel(b)
            l.setStyleSheet(f"color:{C_DIM}; font-size:10px; border-bottom: 1px solid #30363d;")
            grid.addWidget(l, 0, i)

        self.tel_satirlar = {}
        parametreler = [
            ("🕐 Uydu Zamanı",  "Time_s",       "s"),
            ("📍 Enlem",         "Lat",          "°N"),
            ("📍 Boylam",        "Lon",          "°E"),
            ("⚡ Voltaj",        "Bat_Volt",     "V"),
            ("🌡 Sıcaklık",      "Bat_Temp",     "°C"),
            ("⚙ Sistem Modu",   "Sys_Mode",     ""),
            ("🔄 Gyro Z",        "Gyro_Z_dps",  "dps"),
            ("☀ Güneş Paneli",  "Sun_Flag",     ""),
            ("🌍 Hedef Bölge",   "Target_Zone",  ""),
            ("📻 GS Bağlantısı", "GS_Link",      ""),
            ("📷 AI Kamera",     "AI_Cam",       ""),
            ("📡 X-Band",        "X_Band",       ""),
            ("💻 Son Komut",     "Son_Alinan_Komut", ""),
        ]

        for i, (ad, key, birim) in enumerate(parametreler, start=1):
            lbl_ad = QLabel(ad)
            lbl_ad.setStyleSheet(f"color:{C_DIM}; padding: 3px 0;")
            lbl_val = QLabel("---")
            lbl_val.setStyleSheet(f"color:{C_CYAN}; font-weight:bold; padding: 3px 0;")
            grid.addWidget(lbl_ad, i, 0)
            grid.addWidget(lbl_val, i, 1)
            self.tel_satirlar[key] = (lbl_val, birim)

        return gb

    def _ai_panel(self):
        gb = QGroupBox("🤖  İNDİRİLEN AI TESPİTLERİ")
        lay = QVBoxLayout(gb)
        
        # Liste (Geçmiş)
        self.ai_kutu = QTextEdit()
        self.ai_kutu.setReadOnly(True)
        self.ai_kutu.setPlaceholderText("Henüz AI tespiti alınmadı...")
        self.ai_kutu.setMaximumHeight(150)
        lay.addWidget(self.ai_kutu)
        
        # Canlı Kamera Görüntüsü
        self.lbl_canli_resim = QLabel("Kamera Bekleniyor...")
        self.lbl_canli_resim.setStyleSheet("background-color: #0d1117; color: #8b949e; border: 1px dashed #30363d; border-radius: 4px;")
        self.lbl_canli_resim.setAlignment(Qt.AlignCenter)
        self.lbl_canli_resim.setMinimumHeight(260)
        lay.addWidget(self.lbl_canli_resim)
        
        return gb

    def _komut_paneli(self):
        gb = QGroupBox("🎮  UPLINK KOMUT MERKEZİ")
        lay = QVBoxLayout(gb)

        # Hazır komut butonları
        buton_grid = QGridLayout()
        butonlar = [
            ("GOREV_IPTAL",   BTN_DANGER, 0, 0),
            ("UYKU_MODU",     BTN_WARN,   0, 1),
            ("OTONOM_DEVAM",  BTN_NORMAL, 1, 0),
        ]
        for (komut, stil, r, c) in butonlar:
            btn = QPushButton(komut)
            btn.setStyleSheet(stil)
            btn.clicked.connect(lambda _, k=komut: self._komut_gonder(k))
            buton_grid.addWidget(btn, r, c)

        lay.addLayout(buton_grid)
        lay.addSpacing(8)

        # Serbest komut kutusu
        lbl = QLabel("Özel Komut:")
        lbl.setStyleSheet(f"color:{C_DIM}; font-size:11px;")
        lay.addWidget(lbl)

        h = QHBoxLayout()
        self.komut_kutu = QLineEdit()
        self.komut_kutu.setPlaceholderText("KOMUT_YAZ")
        self.komut_kutu.returnPressed.connect(self._ozel_komut_gonder)
        gonder_btn = QPushButton("GÖNDER ▶")
        gonder_btn.setStyleSheet(BTN_SEND)
        gonder_btn.clicked.connect(self._ozel_komut_gonder)
        h.addWidget(self.komut_kutu, stretch=3)
        h.addWidget(gonder_btn, stretch=1)
        lay.addLayout(h)

        return gb

    def _log_paneli(self):
        gb = QGroupBox("📋  BAĞLANTI LOGU")
        gb.setMaximumHeight(120)
        lay = QVBoxLayout(gb)
        self.log_kutu = QTextEdit()
        self.log_kutu.setReadOnly(True)
        self.log_kutu.setMaximumHeight(90)
        lay.addWidget(self.log_kutu)
        return gb

    # ── UDP Dinleyici (Ayrı Thread) ──────────
    def _udp_dinle(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", self.dinleme_port))
        sock.settimeout(2.0)

        while True:
            try:
                data, addr = sock.recvfrom(8192)
                paket = json.loads(data.decode('utf-8'))
                if paket.get("header") == "CUBESAT1_DATA_X_BAND":
                    self.kopru.yeni_paket.emit(paket)  # Qt main thread'e sinyal
            except socket.timeout:
                pass
            except Exception:
                pass

    # ── Paket İşleme (Main Thread'de çalışır) ─
    def _paket_isle(self, paket: dict):
        self.son_baglanti = time.time()

        payload = paket.get("payload", {})
        t = payload.get("telemetri", {})
        ai = payload.get("ai_tespitler", [])

        # Telemetri satırlarını güncelle
        for key, (lbl, birim) in self.tel_satirlar.items():
            val = t.get(key, "---")
            if isinstance(val, float):
                lbl.setText(f"{val:.4f} {birim}".strip())
            else:
                lbl.setText(f"{val} {birim}".strip())

            # Voltaj rengi
            if key == "Bat_Volt" and isinstance(val, float):
                c = C_GREEN if val > 7.4 else (C_ORANGE if val > 6.5 else C_RED)
                lbl.setStyleSheet(f"color:{c}; font-weight:bold; padding: 3px 0;")

        # AI Tespitleri
        if ai:
            self.ai_kutu.clear()
            for tespit in ai:
                self.ai_kutu.append(f"  ╰─▶ {tespit}")
        else:
            if not self.ai_kutu.toPlainText():
                self.ai_kutu.setPlaceholderText("Yeni AI tespiti yok.")
                
        # Base64 Resmi Çiz
        b64 = payload.get("son_resim_b64", "")
        if b64:
            try:
                import base64
                from PyQt5.QtGui import QPixmap
                img_data = base64.b64decode(b64)
                pix = QPixmap()
                pix.loadFromData(img_data)
                
                # Resmi kutunun boyutuna uydurarak göster (aspect ratio koruyarak)
                self.lbl_canli_resim.setPixmap(pix.scaled(
                    self.lbl_canli_resim.width(), 
                    self.lbl_canli_resim.height(), 
                    Qt.KeepAspectRatio, Qt.SmoothTransformation
                ))
            except Exception as e:
                self._log(f"[GÖRSEL HATA] Fotoğraf renderlanamadı: {e}")

    def _baglanti_kontrol(self):
        gecen = time.time() - self.son_baglanti
        if gecen < 5.0:
            self.lbl_signal.setText("●  RF AKTİF (X-Band ↓)")
            self.lbl_signal.setStyleSheet(f"color:{C_GREEN}; font-size:12px; font-weight:bold;")
        else:
            self.lbl_signal.setText("●  SİNYAL YOK (LOS)")
            self.lbl_signal.setStyleSheet(f"color:{C_RED}; font-size:12px; font-weight:bold;")

    # ── Komut Gönderimi ──────────────────────
    def _komut_gonder(self, komut: str):
        paket = {
            "header": "CUBESAT1_CMD_UPLINK",
            "komut":  komut.upper(),
            "timestamp": time.time()
        }
        try:
            data = json.dumps(paket).encode('utf-8')
            self.sock_gonder.sendto(data, (self.uydu_ip, self.uplink_port))
            self._log(f"[>>>] UPLINK GÖNDERİLDİ: {komut.upper()}")
        except Exception as e:
            self._log(f"[HATA] Komut gönderilemedi: {e}")

    def _ozel_komut_gonder(self):
        komut = self.komut_kutu.text().strip()
        if komut:
            self._komut_gonder(komut)
            self.komut_kutu.clear()

    def _log(self, mesaj: str):
        zaman = time.strftime("%H:%M:%S")
        self.log_kutu.append(f"[{zaman}] {mesaj}")
        self.log_kutu.verticalScrollBar().setValue(
            self.log_kutu.verticalScrollBar().maximum()
        )


# ─────────────────────────────────────────────
#  PC2 için Doğrudan Çalıştırma
# ─────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CubeSat-1 Yer İstasyonu Paneli")
    parser.add_argument("--uydu-ip",      default="127.0.0.1",
                        help="PC1'in (uydu) IP adresi (default: 127.0.0.1)")
    parser.add_argument("--dinleme-port", type=int, default=9000,
                        help="Telemetri dinleme portu (default: 9000)")
    parser.add_argument("--uplink-port",  type=int, default=9001,
                        help="Komut gönderme portu (default: 9001)")
    args = parser.parse_args()

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    pencere = YerIstasyonuPanel(
        uydu_ip=args.uydu_ip,
        dinleme_port=args.dinleme_port,
        uplink_port=args.uplink_port,
    )
    pencere.show()
    sys.exit(app.exec_())
