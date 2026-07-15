# yer_istasyonu.py
import socket
import json
import os
import threading
import time

# AĞ AYARLARI
UDP_IP = "127.0.0.1"
YER_ISTASYONU_PORT = 9000   # Uydudan gelen telemetriyi dinlediğimiz port (Downlink)
UYDU_TELEKOMUT_PORT = 9001  # Uyduya komut yolladığımız port (Uplink)

def telekomut_gonder_dongusu():
    """Arka planda çalışarak terminalden komut alır ve uyduya fırlatır."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    while True:
        # Terminalde görünmez bir input bekleyişi
        komut = input().strip()
        
        if komut:
            paket = {
                "header": "CUBESAT1_CMD_UPLINK",
                "komut": komut.upper(),
                "timestamp": time.time()
            }
            mesaj_byte = json.dumps(paket).encode('utf-8')
            sock.sendto(mesaj_byte, (UDP_IP, UYDU_TELEKOMUT_PORT))
            # Komut gidince terminalde kısa bir bildirim göster
            print(f"\033[93m[>>>] UPLINK KOMUT GÖNDERİLDİ: {komut.upper()}\033[0m")
            time.sleep(1) # Ekranda 1 saniye kalsın diye

def monitor_baslat():
    """Senin yazdığın orijinal telemetri dinleme döngüsü"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1) 
    sock.bind((UDP_IP, YER_ISTASYONU_PORT))
    sock.settimeout(2.0) 

    while True:
        try:
            data, addr = sock.recvfrom(4096)
            paket = json.loads(data.decode('utf-8'))

            os.system('clear' if os.name == 'posix' else 'cls')
            print("\033[95m[YER İSTASYONU] CubeSat-1 Canlı RF Telemetri Paneli (X-Band)\033[0m")
            print("👉 Uyduya komut göndermek için direkt yazıp ENTER'a bas (Örn: GOREV_IPTAL)")
            print("-" * 65)
            
            if paket.get("header") == "CUBESAT1_DATA_X_BAND":
                print(f"RF BAĞLANTISI : \033[92mAKTİF\033[0m (Sinyal: {addr[0]}:{addr[1]})")
                print(f"ZAMAN DAMGASI : {paket['timestamp']}")
                print("-" * 65)
                
                payload = paket["payload"]
                t = payload.get("telemetri", {})
                
                print(f"UYDU ZAMANI   : {t.get('Time_s')} s")
                print(f"KONUM         : {t.get('Lat')} N / {t.get('Lon')} E")
                print(f"GÜÇ MODU      : {t.get('Sys_Mode')} ({t.get('Bat_Volt')}V)")
                print(f"GYRO (Yaw Hızı): {t.get('Gyro_Z_dps')} dps")
                
                ai_verileri = payload.get("ai_tespitler", [])
                if ai_verileri:
                    print("\n\033[96m[İNDİRİLEN AI TESPİTLERİ (PAYLOAD)]\033[0m")
                    for tespit in ai_verileri:
                        print(f" ╰─> {tespit}")
                else:
                    print("\n\033[93m[İNDİRİLEN AI TESPİTLERİ] -> Yeni Veri Yok\033[0m")
                    
            print("-" * 65)

        except socket.timeout:
            os.system('clear' if os.name == 'posix' else 'cls')
            print("\033[91m[!] SİNYAL KAYBI (LOS - Loss of Signal)\033[0m")
            print("Nedeni: Uydu yörüngede istasyonun kapsama alanından çıktı veya Antenler kapandı.")
            print("👉 Komut göndermeyi deneyebilirsiniz...")

if __name__ == "__main__":
    # 1. Telekomut göndericiyi (Uplink) ayrı bir thread'de başlat
    t_komut = threading.Thread(target=telekomut_gonder_dongusu, daemon=True)
    t_komut.start()
    
    # 2. Ana thread'de telemetri dinlemeyi (Downlink) başlat
    monitor_baslat()