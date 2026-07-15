import math

class FDIR:
    def __init__(self):
        # 1. DONANIM ENVANTERİ VE SAĞLIK DURUMU
        self.saglik = {
            "IMU": True,
            "Yildiz_Izleyici": True,
            "Gunes_Sensoru": True,
            "Manyetometre": True,
            "EPS_Voltaj": True,
            "Batarya_Sicaklik": True,
            "Termal_Kilit": False,  
            "OBC_Kilitli": False,
            "I2C_Veriyolu": True    # YENİ: Quetzal-1 tarzı donanım hattı kilitlenmesi
        }
        
        # 2. FİZİKSEL SINIRLAR (Maksimum Değişim Hızı)
        self.sinirlar = {
            "IMU_Ivme": 25.0,        
            "Aci_Degisimi": 10.0,    
            "Mag_Degisimi": 5.0,     
            "Voltaj_Dususu": 0.5,    
            "Sicaklik_Hizi": 2.0     
        }
        
        # 3. GEÇMİŞ HAFIZA VE FİLTRELER
        self.gecmis = {
            "Time_s": 0.0,
            "Gyro_Z": 0.0,
            "Yaw_ST": 0.0,        
            "Sun_Vec_X": 0.0,     
            "Voltaj": 8.4,        
            "Sicaklik": 20.0
        }

        # Hareketli Ortalama Buffer'ı ve Bekçi Köpeği Sayaçları
        self.voltaj_buffer = [8.4] * 10
        self.watchdog_sayaci = 0.0
        
        # YENİ: Sensör Donma (Stale Data) Sayaçları
        self.donma_sayaci = {
            "IMU": 0,
            "ST": 0
        }
        self.DONMA_TOLERANSI = 3 # Okuma Turu (Tick): 3 okuma boyunca değer gram değişmezse donmuştur

    def _spike_kontrol(self, isim, mevcut_deger, eski_deger, dt, sinir, mutlak_max=None):
        """Sensörlerdeki ani sıçramaları (SEU) tespit eder"""
        if math.isnan(mevcut_deger):
            return True 
            
        degisim_hizi = abs(mevcut_deger - eski_deger) / dt
        
        if degisim_hizi > sinir:
            return True 
            
        if mutlak_max and abs(mevcut_deger) > mutlak_max:
            return True 
            
        return False

    def _donma_kontrol(self, isim, mevcut_deger, eski_deger, dt):
        """Sensör verisinin I2C kilitlenmesi nedeniyle donup donmadığını tespit eder"""
        # Uydunun dinamiği gereği Gyro ve ST sürekli küsüratlı da olsa değişmelidir
        if abs(mevcut_deger - eski_deger) < 0.00001:
            self.donma_sayaci[isim] += 1
        else:
            self.donma_sayaci[isim] = 0 # Değişim oldu, sayacı sıfırla
            
        if self.donma_sayaci[isim] >= self.DONMA_TOLERANSI:
            self.saglik["I2C_Veriyolu"] = False
            return True
        return False

    def denetle_ve_kurtar(self, telemetri):
        dt = telemetri.get("Time_s", 0.1) - self.gecmis["Time_s"]
        if dt <= 0: dt = 0.1
        
        guvenli = {"Time_s": telemetri.get("Time_s", 0.0)}

        # ==============================================================
        # 0. SİSTEM SEVİYESİ KORUMALAR (WATCHDOG VE TERMAL KİLİT)
        # ==============================================================
        
        # Bekçi Köpeği (Watchdog) - 3 Saniye Kuralı
        obc_ping = telemetri.get("OBC_Ping", True)
        if not obc_ping:
            self.watchdog_sayaci += dt
            if self.watchdog_sayaci >= 3.0:
                self.saglik["OBC_Kilitli"] = True
        else:
            self.watchdog_sayaci = 0.0
            self.saglik["OBC_Kilitli"] = False

        # Termal Kilit (Lithium Plating Önlemi)
        gelen_sicaklik = telemetri.get("Bat_Temp", 20.0)
        self.saglik["Termal_Kilit"] = True if gelen_sicaklik < 5.0 else False

        # ==============================================================
        # A. ADCS SENSÖRLERİ (Tutum ve Yönelim - Spike ve Donma Korumalı)
        # ==============================================================
        
        # 1. IMU Kontrolü
        gelen_gyro = telemetri.get("Gyro_Z_dps", 0.0)
        imu_spike = self._spike_kontrol("IMU", gelen_gyro, self.gecmis["Gyro_Z"], dt, self.sinirlar["IMU_Ivme"], mutlak_max=100.0)
        imu_donuk = self._donma_kontrol("IMU", gelen_gyro, self.gecmis["Gyro_Z"], dt)
        
        if imu_spike or imu_donuk:
            self.saglik["IMU"] = False
            # Sanal Sensör: Yıldız İzleyicinin türevinden Gyro üret
            guvenli["Gyro_Z_dps"] = (telemetri.get("Yaw_ST_deg", 0.0) - self.gecmis["Yaw_ST"]) / dt
            guvenli["IMU_Durum"] = "I2C_HATA_ST_TUREVI" if imu_donuk else "SANAL_ST_TUREVI"
        else:
            self.saglik["IMU"] = True
            guvenli["Gyro_Z_dps"] = gelen_gyro
            guvenli["IMU_Durum"] = "NOMINAL"

        # 2. Yıldız İzleyici (Star Tracker) Kontrolü
        gelen_yaw_st = telemetri.get("Yaw_ST_deg", 0.0)
        st_spike = self._spike_kontrol("ST", gelen_yaw_st, self.gecmis["Yaw_ST"], dt, self.sinirlar["Aci_Degisimi"])
        st_donuk = self._donma_kontrol("ST", gelen_yaw_st, self.gecmis["Yaw_ST"], dt)
        
        if st_spike or st_donuk:
            self.saglik["Yildiz_Izleyici"] = False
            # Sanal Sensör: Mevcut açının üzerine IMU'dan gelen hızı (integral) ekle
            guvenli["Yaw_ST_deg"] = (self.gecmis["Yaw_ST"] + (guvenli["Gyro_Z_dps"] * dt)) % 360.0
            guvenli["ST_Durum"] = "I2C_HATA_KINEMATIK" if st_donuk else "SANAL_KINEMATIK"
        else:
            self.saglik["Yildiz_Izleyici"] = True
            guvenli["Yaw_ST_deg"] = gelen_yaw_st
            guvenli["ST_Durum"] = "NOMINAL"
            
        # YENİ: I2C İyileştirme - Eğer her iki ADCS sensörü de donmamışsa veri yolu sağlıklıdır
        if not imu_donuk and not st_donuk:
            self.saglik["I2C_Veriyolu"] = True

        # ==============================================================
        # B. SİSTEM İÇİ İZLEYİCİLER VE HAREKETLİ ORTALAMA FİLTRESİ
        # ==============================================================
        
        # 3. Voltaj (EPS) Kontrolü - Hareketli Ortalama ile
        anlik_voltaj = telemetri.get("Bat_Volt", 8.4)
        
        self.voltaj_buffer.pop(0)
        self.voltaj_buffer.append(anlik_voltaj)
        filtreli_voltaj = sum(self.voltaj_buffer) / len(self.voltaj_buffer)
        eski_filtreli_voltaj = sum(self.voltaj_buffer[:-1]) / 9 if len(self.voltaj_buffer) > 1 else self.gecmis["Voltaj"]

        if self._spike_kontrol("EPS", filtreli_voltaj, eski_filtreli_voltaj, dt, self.sinirlar["Voltaj_Dususu"], mutlak_max=9.0):
            self.saglik["EPS_Voltaj"] = False
            akim = telemetri.get("Sistem_Akim_A", 0.5)
            sanal_voltaj_dususu = (akim * dt) * 0.01 
            guvenli["Bat_Volt"] = self.gecmis["Voltaj"] - sanal_voltaj_dususu
        else:
            self.saglik["EPS_Voltaj"] = True
            guvenli["Bat_Volt"] = filtreli_voltaj

        # 4. Sıcaklık Kontrolü
        if self._spike_kontrol("Temp", gelen_sicaklik, self.gecmis["Sicaklik"], dt, self.sinirlar["Sicaklik_Hizi"], mutlak_max=85.0):
            self.saglik["Batarya_Sicaklik"] = False
            guvenli["Bat_Temp"] = self.gecmis["Sicaklik"] * 0.99 
        else:
            self.saglik["Batarya_Sicaklik"] = True
            guvenli["Bat_Temp"] = gelen_sicaklik

        # ==============================================================
        # DİĞER MODÜLLER İÇİN PASSTHROUGH (Geçiş) VERİLERİ
        # ==============================================================
        guvenli["Target_Zone"] = telemetri.get("Target_Zone", "UZAY_BOSLUGU")
        guvenli["GS_Link"] = telemetri.get("GS_Link", "YOK")
        guvenli["Lat"] = telemetri.get("Lat", 0.0)
        guvenli["Lon"] = telemetri.get("Lon", 0.0)

        # ==============================================================
        # HAFIZA GÜNCELLEMESİ
        # ==============================================================
        self.gecmis["Time_s"] = guvenli["Time_s"]
        self.gecmis["Gyro_Z"] = guvenli["Gyro_Z_dps"]
        self.gecmis["Yaw_ST"] = guvenli["Yaw_ST_deg"]
        self.gecmis["Voltaj"] = guvenli["Bat_Volt"]
        self.gecmis["Sicaklik"] = guvenli["Bat_Temp"]

        return guvenli, self.saglik