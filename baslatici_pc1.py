#!/usr/bin/env python3
# baslatici_pc1.py — PC1 Ana Başlatıcı
#
# Çalıştırma:
#   bash calistir.sh
#
# Sırasıyla başlatır:
#   1. QApplication (Qt context — her şeyden ÖNCE)
#   2. SoftwareBus
#   3. VeriMotoru + GUI modunda Arayüz 1 (3D Dünya)
#   4. OBC (main_otonom) + Arayüz 2
#   5. AI, Scheduler thread'leri

import os, sys

# ── Qt Plugin Yolu — cv2 çakışmasını önle ──
# cv2'nin qt/plugins klasörü zaten disabled, burada ekstra müdahaleye gerek yok.
# Platform seçimi calistir.sh'den geliyor (QT_QPA_PLATFORM=wayland)

import threading
from PyQt5.QtWidgets import QApplication

# ÖNEMLİ: Önce QApplication yaratılmalı — sonra diğer modüller import edilmeli
# Çünkü bazı modüller (Haberlesme) __init__'te thread başlatıyor
app = QApplication(sys.argv)
app.setStyle("Fusion")

from software_bus           import SoftwareBus
from canli_veri_motoru      import VeriMotoru
from main_otonom            import TamOtonomUydu
from scheduler              import Scheduler
from gui_obc                import OBCPanel
from canli_veri_motoru_gui  import SimilasyonArayuzu


def main():
    # ── 1. Yazılım Veriyolunu Oluştur ─────────
    bus = SoftwareBus()
    print("\033[96m[PC1] SoftwareBus başlatıldı.\033[0m")

    # ── 2. Simülasyon Fizik Motoru ────────────
    motor = VeriMotoru(bus)
    motor.gui_kontrollu = True   # Fizik hesabını Arayüz 1's dongu() yapacak

    t_motor = threading.Thread(target=motor.veri_uret_ve_yayinla, daemon=True, name="VeriMotoru")
    t_motor.start()
    print("\033[92m[PC1] VeriMotoru başlatıldı.\033[0m")

    # ── 3. Arayüz 1: 3D Dünya + Kontrol Paneli ──
    arayuz1 = SimilasyonArayuzu(motor, bus)
    arayuz1.show()
    print("\033[92m[PC1] Arayüz 1 (3D Dünya) açıldı.\033[0m")

    # ── 4. OBC (Otonom Uydu) ─────────────────
    uydu = TamOtonomUydu(bus)
    print("\033[92m[PC1] TamOtonomUydu başlatıldı.\033[0m")

    # ── 5. AI Çıkarım Döngüsü ─────────────────
    t_ai = threading.Thread(target=uydu.ai_dongusu, daemon=True, name="AI_Dongusu")
    t_ai.start()
    print("\033[92m[PC1] AI döngüsü başlatıldı.\033[0m")

    # ── 6. Scheduler ──────────────────────────
    planlayici = Scheduler()
    planlayici.add_task(uydu.task_kontrol_10hz,   period_ms=100,  priority=10)
    planlayici.add_task(uydu.task_haberlesme_1hz, period_ms=1000, priority=5)

    t_sched = threading.Thread(target=planlayici.run_forever, daemon=True, name="Scheduler")
    t_sched.start()
    print("\033[92m[PC1] Scheduler başlatıldı.\033[0m")

    # ── 7. Arayüz 2: OBC İzleme Paneli ────────
    arayuz2 = OBCPanel(bus)
    geo = arayuz1.geometry()
    arayuz2.move(geo.x() + geo.width() + 10, geo.y())
    arayuz2.show()

    print("\033[96m[PC1] Her iki arayüz de açıldı.\033[0m")
    print("\033[93m  → PC2'de: python3 baslatici_pc2.py --uydu-ip <bu_makinenin_ip>\033[0m")

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
