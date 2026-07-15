from eps_guc import EPS

# Sabitleri modül seviyesinde bir kere al — ikinci EPS() instance yaratmaya gerek yok
_EPS = EPS()

class GorevKontrol:
    def __init__(self):
        # EPS sabitleri (referans için doğrudan modülden alındı)
        self.VOLTAJ_KRITIK  = _EPS.VOLTAJ_KRITIK   # 6.2 V
        self.VOLTAJ_NOMINAL = _EPS.VOLTAJ_NOMINAL  # 7.4 V
        self.HISTEREZIS     = _EPS.HISTEREZIS      # 0.2 V
        self.MEVCUT_MOD = "SEYIR"
        self.HEDEF_BOLGE = "TURKIYE_DENIZLERI"

    def durum_guncelle(self, guvenli_telemetri, saglik_raporu):
        eski_mod = self.MEVCUT_MOD
        voltaj = guvenli_telemetri.get("Bat_Volt", 8.4)
        bolge = guvenli_telemetri.get("Target_Zone", "UZAY_BOSLUGU")
        istasyon_goruldu = (guvenli_telemetri.get("GS_Link", "YOK") != "YOK")
        
        # 0. BEKÇİ KÖPEĞİ (Hard Reset)
        if saglik_raporu["OBC_Kilitli"]:
            print("\n[!] WATCHDOG TETIKLENDI! OBC'ye Hard-Reset atılıyor...")
            return "HARD_RESET"

        # 1. TERMAL KİLİT (Lithium Plating Önlemi)
        if saglik_raporu["Termal_Kilit"]:
            self.MEVCUT_MOD = "ISITICI_MODU"
            
        # 2. HAYATTA KALMA 
        # Moddan çıkmak için Histerezis (0.2V) kadar üstüne çıkması lazım
        elif voltaj < self.VOLTAJ_KRITIK:
            self.MEVCUT_MOD = "SAFE_MODE"
            
        # 3. GÖREV (Edge AI ve Kamera 6.5W) - En Yüksek Öncelik (Target Zone gelmişse önce işini yapmalı)
        elif bolge == self.HEDEF_BOLGE and voltaj >= (self.VOLTAJ_NOMINAL + self.HISTEREZIS):
            self.MEVCUT_MOD = "GOREV_AI"
            
        # 4. HABERLEŞME - Görev bölgesinde değilsek veya görev bitip istasyonla görüşüyorsak
        elif istasyon_goruldu and voltaj >= (self.VOLTAJ_KRITIK + self.HISTEREZIS):
            self.MEVCUT_MOD = "HABERLESME"
            
        else:
            self.MEVCUT_MOD = "SEYIR"

        if eski_mod != self.MEVCUT_MOD:
            print(f"[STATE MACHINE] Mod Değişimi: {eski_mod} -> {self.MEVCUT_MOD}")
            if self.MEVCUT_MOD == "ISITICI_MODU":
                print(" -> [KOMUT] Termal Kilit Aktif! Şarj reddedildi, batarya ısıtıcıları (3W) DEVREDE.")

        return self.MEVCUT_MOD
    