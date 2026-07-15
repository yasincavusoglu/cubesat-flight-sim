import time
import random
import math

class VeriMotoru:
    def __init__(self, yazilim_veriyolu):
        self.calisiyor = True
        self.bus = yazilim_veriyolu 
        
        # --- GUI'den Gelen Hata Enjeksiyonları İçin Abonelik ---
        self.bus.subscribe("MANUEL_MUDAHALE", self.mudahale_dinle)

        # --- GNC Kapalı Çevrim: Komutları fizik motoruna geri besle ---
        self.bus.subscribe("GNC_CIKTI", self.gnc_komutu_uygula)
        self.gnc_rw_pwm = 0   # Tepki tekerleği komutu  (-255 .. +255)
        self.gnc_th_pwm = 0   # Ana itici komutu        (0 .. 255)
        self.seu_hatasi = False
        self.termal_kilit = False
        self.obc_kilitli = False
        self.i2c_donma_hatasi = False
        self.manuel_voltaj = None
        self.manuel_sicaklik = None
        
        self.zaman = 0               
        self.sim_hizi = 2            # Simülasyon hızı: 2 sim-sn / tick (Demo hızı)
        self.yorunge_periyodu = 5400 # 90 dk yörünge periyodu (LEO-gerçekçi)
        
        # YÖRÜNGE PARAMETRELERİ — Karadeniz'e paralel yörünge
        # Kastamonu: 41.67°N, 33.77°E
        self.inklinasyon = math.radians(43.5)  # 43.5° → Karadeniz havzasına paralel

        # Başlangıç konumu: Kastamonu üzeri
        hedef_enlem = 41.67   # °N
        hedef_boylam = 33.77  # °E

        # teta_offset: t=0'da uydunun yörüngede hangi açıda olduğu
        sin_teta = math.sin(math.radians(hedef_enlem)) / math.sin(self.inklinasyon)
        self.teta_offset = math.asin(min(1.0, sin_teta))

        # baslangic_boylam: t=0'da boylam formülü hedef_boylam'ı versin diye offset
        boylam_radyan_t0 = math.atan2(
            math.cos(self.inklinasyon) * math.sin(self.teta_offset),
            math.cos(self.teta_offset)
        )
        self.baslangic_boylam = hedef_boylam - math.degrees(boylam_radyan_t0)
        
        self.voltaj = 8.4            
        self.sicaklik = 15.0         
        
        self.mod = "NOMINAL"
        self.ai_kamera = "ACIK"
        self.x_band = "ACIK"
        self.itici_kapasite = 100
        self.isitici = "KAPALI"
        self.uyku_kilit = False      

        self.mevcut_yaw = 0.0       
        self.yaw_hizi = 0.0         
        self.enlem_offset = 0.0     
        self.boylam_offset = 0.0    
        self.th_pwm_zamanlayici = None  # GNC itici güncelleme zamanlayıcısı

        # ── Arayüz 1 (canli_veri_motoru_gui.py) uyumluluk alanları ──
        self.manuel_voltaj_kilidi   = False  # True iken otonom fizik voltajı ezmez
        self.manuel_sicaklik_kilidi = False  # True iken otonom fizik sıcaklığı ezmez
        self.manuel_konum_kilidi    = False  # True iken enlem/boylam offset kilitli
        self.manuel_sistem_kilidi   = False  # True iken kamera, isitici vs GUI tarafindan yonetilir
        self.manuel_sistem_kilidi   = False  # True iken alt sistem el ile kontrol ediliyor
        self.sim_hizi_gui           = None   # GUI slider’ından gelen sim hızı (None → kendi sim_hizi kullanılır)
        self.gui_kontrollu          = False  # True iken veri_uret_ve_yayinla zamanı artirmazı

    def gnc_komutu_uygula(self, gnc_veri):
        """GNC_CIKTI kanalından gelen PWM komutlarını fizik motoruna geri besler."""
        self.gnc_rw_pwm = gnc_veri.get("RW_PWM", 0)   # Tepki tekerleği
        self.gnc_th_pwm = gnc_veri.get("TH_PWM", 0)   # Ana itici

    def mudahale_dinle(self, komut):
        """SoftwareBus üzerinden gelen hata ve override komutlarını işler."""
        tip = komut.get("tip")
        deger = komut.get("deger")

        if tip == "IMU_SEU": self.seu_hatasi = True
        elif tip == "TERMAL_KILIT": 
            self.sicaklik = -20.0
            self.manuel_sicaklik_kilidi = True
        elif tip == "OBC_KILIT": self.obc_kilitli = True
        elif tip == "I2C_DONMA": self.i2c_donma_hatasi = True
        elif tip == "EPS_VOLTAJ":
            self.voltaj = 5.0
            self.manuel_voltaj_kilidi = True
        elif tip == "SET_VOLTAJ": self.manuel_voltaj = deger
        elif tip == "SET_SICAKLIK": self.manuel_sicaklik = deger
        elif tip == "KARADENIZ_ISINLA":
            # Görev bölgesine anında teleport ol (Ege Denizi Girişi -> Zaman 5280.0)
            self.zaman = 5280.0
            self.enlem_offset = 0.0
            self.boylam_offset = 0.0
        elif tip == "TEMIZLE":
            self.seu_hatasi = False
            self.i2c_donma_hatasi = False
            self.termal_kilit = False
            self.obc_kilitli = False
            self.manuel_voltaj = None
            self.manuel_sicaklik = None
            self.manuel_voltaj_kilidi = False
            self.manuel_sicaklik_kilidi = False

    def otonom_guc_yonetimi(self):
        if self.uyku_kilit:
            self.mod = "DERIN_UYKU"
            self.ai_kamera, self.x_band, self.itici_kapasite, self.isitici = "KAPALI", "KAPALI", 0, "KAPALI"
            if self.voltaj > 7.0: self.uyku_kilit = False 
        elif self.voltaj <= 6.5: # Mutlak güvenlik sınırı, her türlü kapatır
            self.mod = "DERIN_UYKU"
            self.uyku_kilit = True
            self.ai_kamera, self.x_band, self.itici_kapasite, self.isitici = "KAPALI", "KAPALI", 0, "KAPALI"
        elif self.manuel_sistem_kilidi:
            # Sadece kritik değilse mod loglarını güncelle, kullanıcı kararlarını (kamera/xband) EZME
            if self.voltaj > 7.4: self.mod = "NOMINAL"
            elif 7.0 < self.voltaj <= 7.4: self.mod = "TASARRUF"
            elif 6.5 < self.voltaj <= 7.0: self.mod = "KRITIK"
        elif self.voltaj > 7.4:
            self.mod = "NOMINAL"
            self.ai_kamera, self.x_band, self.itici_kapasite, self.isitici = "ACIK", "ACIK", 100, "KAPALI"
        elif 7.0 < self.voltaj <= 7.4:
            self.mod = "TASARRUF"
            self.ai_kamera, self.x_band, self.itici_kapasite, self.isitici = "KAPALI", "KAPALI", 50, "KAPALI"
        elif 6.5 < self.voltaj <= 7.0:
            self.mod = "KRITIK"
            self.ai_kamera, self.x_band, self.itici_kapasite = "KAPALI", "KAPALI", 0
            self.isitici = "ACIK" if self.sicaklik < 0.0 else "KAPALI"

    def konum_ve_istasyon_hesapla(self, teta):
        enlem_baz = math.degrees(math.asin(math.sin(self.inklinasyon) * math.sin(teta)))
        dunya_donus_acisi = (360.0 * self.zaman) / 86400.0
        boylam_radyan = math.atan2(math.cos(self.inklinasyon) * math.sin(teta), math.cos(teta))
        boylam_baz = (self.baslangic_boylam + math.degrees(boylam_radyan) - dunya_donus_acisi) % 360
        if boylam_baz > 180: boylam_baz -= 360 
        
        enlem = enlem_baz + self.enlem_offset
        boylam = boylam_baz + self.boylam_offset
        
        bolge = "UZAY_BOSLUGU"
        istasyon = "YOK"
        
        # Mavi Vatan / Türkiye Denizleri (Ege, Akdeniz, Marmara, Karadeniz)
        # Lat: 34.0 - 46.0, Lon: 24.0 - 45.0
        if 34.0 < enlem < 46.0 and 24.0 < boylam < 45.0:
            bolge = "TURKIYE_DENIZLERI"
            
        istasyonlar = {
            "ITU_ISTANBUL_GS": (41.0, 29.0),
            "TUBITAK_ANKARA_GS": (39.9, 32.8),
            "ERZURUM_GS": (39.9, 41.2)
        }
        
        for gs_ad, (gs_enlem, gs_boylam) in istasyonlar.items():
            mesafe = math.sqrt((enlem - gs_enlem)**2 + (boylam - gs_boylam)**2)
            if mesafe < 4.5: 
                istasyon = gs_ad
                break
                
        return enlem, boylam, bolge, istasyon, enlem_baz, boylam_baz

    def yorunge_fizigi_hesapla(self):
        dt = self.sim_hizi_gui if self.sim_hizi_gui else self.sim_hizi
        gercek_teta = ((2 * math.pi * self.zaman) / self.yorunge_periyodu) + self.teta_offset
        faz = self.zaman % self.yorunge_periyodu
        sun_flag = 1 if faz < 3600 else 0
        
        self.otonom_guc_yonetimi()
        
        akim_cekisi = 0.0002 
        if self.ai_kamera == "ACIK": akim_cekisi += 0.0004  
        if self.x_band == "ACIK": akim_cekisi += 0.0003     
        if self.itici_kapasite == 100: akim_cekisi += 0.0008 
        elif self.itici_kapasite == 50: akim_cekisi += 0.0004
        if self.isitici == "ACIK": akim_cekisi += 0.0005     
        if self.mod == "DERIN_UYKU": akim_cekisi = 0.00005 
            
        # Eğer arayüzden voltaj/sıcaklık override edildiyse, fiziği ez
        if self.manuel_voltaj is not None:
            self.voltaj = self.manuel_voltaj
        else:
            if sun_flag == 1:
                self.voltaj += (0.0015 - akim_cekisi) * dt
                if self.voltaj > 8.4: self.voltaj = 8.4
            else:
                self.voltaj -= akim_cekisi * dt
                if self.voltaj < 5.8: self.voltaj = 5.8 
            
        if self.termal_kilit or self.manuel_sicaklik is not None:
            self.sicaklik = 2.0 if self.termal_kilit else self.manuel_sicaklik
        else:
            hedef_sicaklik = 45.0 if sun_flag == 1 else -15.0
            if self.isitici == "ACIK": hedef_sicaklik = 10.0 
            self.sicaklik += (hedef_sicaklik - self.sicaklik) * 0.0005 * dt
        
        # --- GNC Kapalı Çevrim: GNC tarafından hesaplanan PWM uygulanıyor ---
        # RW_PWM (-255..+255) → yaw açısal hızına dönüştürüldü (normalize + ölçekleme)
        rw_normalize = self.gnc_rw_pwm / 255.0          # -1.0 .. +1.0 aralığına çek
        self.yaw_hizi += rw_normalize * 0.5 * dt        # Her saniye max 0.5 dps ivme
        self.yaw_hizi = max(-5.0, min(5.0, self.yaw_hizi))  # Doyma limiti (dps)
        self.yaw_hizi *= 0.90                            # Sürtünme / jiroskop kaybı
        self.mevcut_yaw = (self.mevcut_yaw + self.yaw_hizi * dt) % 360

        # TH_PWM (0..255) → itici kapasitesini güncelle (0-100%)
        if self.th_pwm_zamanlayici is None or (time.time() - self.th_pwm_zamanlayici) > 1.0:
            self.itici_kapasite = int((self.gnc_th_pwm / 255.0) * 100)
            self.th_pwm_zamanlayici = time.time()
            
        # YENI: İtici çalışırken (TH_PWM > 0) yörünge sapmasını yavaş yavaş ideal rotaya çek
        if self.gnc_th_pwm > 0 and not self.manuel_konum_kilidi:
            duzeltme_hizi = (self.gnc_th_pwm / 255.0) * 0.15 * dt # 100% kapasitede saniyede 0.15 derece
            if abs(self.enlem_offset) < duzeltme_hizi: self.enlem_offset = 0.0
            else: self.enlem_offset -= math.copysign(duzeltme_hizi, self.enlem_offset)
            
            if abs(self.boylam_offset) < duzeltme_hizi: self.boylam_offset = 0.0
            else: self.boylam_offset -= math.copysign(duzeltme_hizi, self.boylam_offset)
        
        enlem, boylam, bolge, istasyon, ideal_enlem, ideal_boylam = self.konum_ve_istasyon_hesapla(gercek_teta)
        
        gyro_z = self.yaw_hizi + random.uniform(-0.005, 0.005) 
        mag_z = 30 * math.sin(2 * gercek_teta) + random.uniform(-0.5, 0.5)
        
        # Donanım Hata Simülasyonu
        if self.seu_hatasi:
            gyro_z = 9999.9 
            
        return enlem, boylam, bolge, istasyon, ideal_enlem, ideal_boylam, gyro_z, mag_z, sun_flag

    def veri_uret_ve_yayinla(self):
        """BU FONKSİYON KENDİ THREAD'İNDE SONSUZ DÖNGÜDE ÇALIŞACAK"""
        while self.calisiyor:
            if self.gui_kontrollu:
                # GUI kendi dongu() metodunda fizik hesaplıyor
                # Biz sadece motorun şu anki durumundan telemetri oluşturup bus'a yayınlıyoruz
                telemetri = self._mevcut_telemetri_olustur()
                self.bus.yayinla("TELEMETRI", telemetri)
                time.sleep(0.1)
                continue

            # Normal mod — kendi zamanımızı kendimiz artır, fizik hesapla
            dt = self.sim_hizi_gui if self.sim_hizi_gui else self.sim_hizi
            self.zaman += dt
            enlem, boylam, bolge, istasyon, ideal_enlem, ideal_boylam, gyro_z, mag_z, sun_flag = self.yorunge_fizigi_hesapla()
            
            telemetri = {
                "Time_s": self.zaman,
                "Bat_Volt": round(self.voltaj, 3),
                "Bat_Temp": round(self.sicaklik, 2),
                "Sys_Mode": self.mod,               
                "Lat": round(enlem, 4),
                "Lon": round(boylam, 4),
                "Ideal_Lat": round(ideal_enlem, 4),
                "Ideal_Lon": round(ideal_boylam, 4),
                "Yaw_ST_deg": round(self.mevcut_yaw + random.uniform(-0.01, 0.01), 2), 
                "Target_Zone": bolge,
                "GS_Link": istasyon,
                "AI_Cam": self.ai_kamera,
                "X_Band": self.x_band,
                "Isitici": self.isitici,
                "Thruster_Pct": self.itici_kapasite,
                "Gyro_Z_dps": round(gyro_z, 4),
                "Mag_Z_uT": round(mag_z, 2),
                "Sun_Flag": sun_flag,
                "OBC_Ping": not self.obc_kilitli
            }

            self.bus.yayinla("TELEMETRI", telemetri)
            time.sleep(0.1)

    def _mevcut_telemetri_olustur(self):
        """GUI modunda: motorun mevcut durumundan telemetri dict'i oluştur (fizik hesaplamadan)."""
        import random, math
        gercek_teta = ((2 * math.pi * self.zaman) / self.yorunge_periyodu) + self.teta_offset
        dt = self.sim_hizi_gui if self.sim_hizi_gui else self.sim_hizi
        
        # YENI: İtici çalışırken GUI modunda zıplama düzeltmesi
        if self.gnc_th_pwm > 0 and not self.manuel_konum_kilidi:
            duzeltme_hizi = (self.gnc_th_pwm / 255.0) * 0.15 * dt 
            if abs(self.enlem_offset) < duzeltme_hizi: self.enlem_offset = 0.0
            else: self.enlem_offset -= math.copysign(duzeltme_hizi, self.enlem_offset)
            
            if abs(self.boylam_offset) < duzeltme_hizi: self.boylam_offset = 0.0
            else: self.boylam_offset -= math.copysign(duzeltme_hizi, self.boylam_offset)
            
        enlem, boylam, bolge, istasyon, ideal_enlem, ideal_boylam = self.konum_ve_istasyon_hesapla(gercek_teta)
        # I2C Donma Hata Senaryosu: Değerler gürültüden arındırılıp kilitlenir
        if getattr(self, 'i2c_donma_hatasi', False):
            if not getattr(self, 'donuk_degerler', None):
                self.donuk_degerler = {
                    "yaw": round(self.mevcut_yaw, 2),
                    "gyro": round(self.yaw_hizi, 4),
                    "mag": round(30 * math.sin(2 * gercek_teta), 2)
                }
            st_açı = self.donuk_degerler["yaw"]
            gyro = self.donuk_degerler["gyro"]
            mag = self.donuk_degerler["mag"]
        else:
            self.donuk_degerler = None
            st_açı = round(self.mevcut_yaw + random.uniform(-0.01, 0.01), 2)
            gyro = round(self.yaw_hizi + random.uniform(-0.005, 0.005), 4)
            mag = round(30 * math.sin(2 * gercek_teta) + random.uniform(-0.5, 0.5), 2)

        if self.seu_hatasi:
            gyro = 9999.9

        return {
            "Time_s": self.zaman,
            "Bat_Volt": round(self.voltaj, 3),
            "Bat_Temp": round(self.sicaklik, 2),
            "Sys_Mode": self.mod,
            "Lat": round(enlem, 4),
            "Lon": round(boylam, 4),
            "Ideal_Lat": round(ideal_enlem, 4),
            "Ideal_Lon": round(ideal_boylam, 4),
            "Yaw_ST_deg": st_açı,
            "Target_Zone": bolge,
            "GS_Link": istasyon,
            "AI_Cam": self.ai_kamera,
            "X_Band": self.x_band,
            "Isitici": self.isitici,
            "Thruster_Pct": self.itici_kapasite,
            "Gyro_Z_dps": gyro,
            "Mag_Z_uT": mag,
            "Sun_Flag": 1 if (self.zaman % self.yorunge_periyodu) < 3600 else 0,
            "OBC_Ping": not self.obc_kilitli
        }