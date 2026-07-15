class EPS:
    """EnduroSat EPS PLUS ve GomSpace BP4 Fiziksel Sınırları"""
    def __init__(self):
        self.VOLTAJ_MAX = 8.4       # Batarya tam dolu (77Wh)
        self.VOLTAJ_NOMINAL = 7.4   # Payload (AI ve Kamera - 6.5W) için güvenli sınır
        self.VOLTAJ_TASARRUF = 6.8  # Kamera kapanır, haberleşme devam eder
        self.VOLTAJ_KRITIK = 6.2    # Derin uyku (6.0V kapanma sınırının hemen üstü)
        self.VOLTAJ_CUTOFF = 6.0    # Sistem donanımsal olarak gücü keser
        
        # Ping-Pong (Histerezis) Koruması (0.2V)
        self.HISTEREZIS = 0.2
        
        # Lithium Plating Koruması (Termal Güç Kilidi)
        self.TEMP_KRITIK = 5.0      # Derece