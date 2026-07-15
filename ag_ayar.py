# ag_ayar.py — Ağ Yapılandırması
# -----------------------------------------------
# Komut: ip addr show  →  inet 192.168.x.x satırı
# -----------------------------------------------

# PC2 (Yer İstasyonu) makinasının gerçek ağ IP'si
YER_ISTASYONU_IP = "10.235.137.176"   

# Portlar (değiştirme)
DOWNLINK_PORT = 9000   # PC2 bu porttan dinler (uydudan gelen veri)
UPLINK_PORT   = 9001   # PC1 bu porttan dinler (yerden gelen komut)
