#!/usr/bin/env python3
# baslatici_pc2.py — PC2 Yer İstasyonu Başlatıcı
#
# Çalıştırma:
#   python baslatici_pc2.py --uydu-ip 192.168.1.XX
#
# --uydu-ip: PC1'in (senin arkadaşının) IP adresi
#            Öğrenmek için PC1'de: ip addr show  (inet satırı)
# ──────────────────────────────────────────────

import sys
import argparse

from PyQt5.QtWidgets import QApplication
from gui_yer_istasyonu import YerIstasyonuPanel


def main():
    parser = argparse.ArgumentParser(
        description="CubeSat-1 Yer İstasyonu Paneli (PC2)"
    )
    parser.add_argument(
        "--uydu-ip",
        default="127.0.0.1",
        help="PC1'in IP adresi. Örn: --uydu-ip 192.168.1.42"
    )
    parser.add_argument(
        "--dinleme-port", type=int, default=9000,
        help="Telemetri dinleme portu (default: 9000)"
    )
    parser.add_argument(
        "--uplink-port", type=int, default=9001,
        help="Komut gönderme portu (default: 9001)"
    )
    args = parser.parse_args()

    print(f"\033[96m[PC2] Yer İstasyonu Paneli başlatılıyor...\033[0m")
    print(f"\033[93m  Uydu (PC1) IP: {args.uydu_ip}:{args.dinleme_port}\033[0m")
    print(f"\033[93m  Uplink Port  : {args.uplink_port}\033[0m")

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    pencere = YerIstasyonuPanel(
        uydu_ip=args.uydu_ip,
        dinleme_port=args.dinleme_port,
        uplink_port=args.uplink_port,
    )
    pencere.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
