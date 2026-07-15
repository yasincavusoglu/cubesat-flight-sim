import socket
import json
import threading
from ag_ayar import YER_ISTASYONU_IP, DOWNLINK_PORT, UPLINK_PORT

class Haberlesme:
    def __init__(self, yazilim_veriyolu=None):
        self.bus = yazilim_veriyolu
        self.hedef_ip = YER_ISTASYONU_IP     # ag_ayar.py'den alınan PC2 IP'si
        self.hedef_port   = DOWNLINK_PORT     # PC2'nin dinlediği port (Downlink)
        self.dinleme_port = UPLINK_PORT       # Bizim dinlediğimiz port (Uplink)
        
        self.sock_gonder = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock_dinle = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        
        # Port çakışmalarını önle ve dinlemeye başla
        self.sock_dinle.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock_dinle.bind(("0.0.0.0", self.dinleme_port))
        
        # Eğer bus bağlandıysa arka planda dinlemeye başla
        if self.bus:
            threading.Thread(target=self.yer_istasyonunu_dinle, daemon=True).start()

    def yer_istasyonunu_dinle(self):
        """Bu fonksiyon sonsuz döngüde Yer'den gelen komutları bekler."""
        while True:
            try:
                data, addr = self.sock_dinle.recvfrom(1024)
                paket = json.loads(data.decode('utf-8'))
                
                if paket.get("header") == "CUBESAT1_CMD_UPLINK":
                    komut = paket.get("komut")
                    # Komutu aldı, uydunun iç sistemine (OBC'ye) fırlat
                    self.bus.yayinla("UPLINK_CMD", komut)
            except Exception as e:
                pass # Bağlantı koparsa veya bozuk veri gelirse çökme, devam et

    def x_band_paketle(self, veri):
        """Telemetriyi ve AI verilerini JSON paketine sarar."""
        paket = {
            "header": "CUBESAT1_DATA_X_BAND",
            "timestamp": veri.get("telemetri", {}).get("Time_s", 0),
            "payload": veri
        }
        return json.dumps(paket).encode('utf-8')

    def radyo_uzerinden_gonder(self, paket_byte):
        try:
            self.sock_gonder.sendto(paket_byte, (self.hedef_ip, self.hedef_port))
            return True
        except Exception:
            return False