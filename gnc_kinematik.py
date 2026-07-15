import math

class GNC:
    """Çift Vektörlü Güdüm, Navigasyon ve Kontrol Sistemi"""
    def __init__(self):
        # Dinamik Hedef
        self.hedef_enlem = 43.5 
        self.hedef_boylam = 35.0
        
        # --- 1. TEPKİ TEKERLERİ (Reaction Wheels - Yaw Ekseni) ---
        self.rw_Kp = 1.5
        self.rw_Ki = 0.01
        self.rw_Kd = 0.5
        self.rw_onceki_hata = 0.0
        self.rw_integral = 0.0
        
        # --- 2. ANA İTİCİ (Main Thruster - Öteleme) ---
        self.th_Kp = 2.0
        self.th_Ki = 0.05
        self.th_Kd = 1.5
        self.th_onceki_hata = 0.0
        self.th_integral = 0.0

        # ==========================================================
        # MÜHENDİSLİK GÜVENLİK KISITLAMALARI (YENİ EKLENDİ)
        # ==========================================================
        # İntegral Şişmesini (Windup) önlemek için maksimum birikim sınırları
        self.rw_integral_limit = 100.0  
        self.th_integral_limit = 50.0   
        
        # Ölü Bant (Deadband): Batarya tasarrufu ve Jitter (titreme) önleyici
        self.olu_bant_aci = 1.0     # Derece (Hata 1 dereceden küçükse tekerlekleri durdur)
        self.olu_bant_mesafe = 5.0  # Km (Hedefe 5km kala motoru kapat, süzülerek git)

    def hedef_guncelle(self, yeni_enlem, yeni_boylam, acil_durum=False):
        """Hedefi anında değiştirir ve entegralleri sıfırlar (Ani manevra şokunu önler)"""
        self.hedef_enlem = yeni_enlem
        self.hedef_boylam = yeni_boylam
        
        # Yeni hedefe giderken eski hataların (integral) sistemi sarsmaması için sıfırlanır
        self.rw_integral = 0.0
        self.th_integral = 0.0
        self.rw_onceki_hata = 0.0
        self.th_onceki_hata = 0.0
        
        if acil_durum:
            print(f"[GNC-ACİL] Çarpışma uyarısı! Yeni kaçınma rotası: {yeni_enlem}N, {yeni_boylam}E")

    def haversine_mesafe(self, lat1, lon1, lat2, lon2):
        R = 6371.0 
        phi1, phi2 = math.radians(lat1), math.radians(lat2)
        dphi = math.radians(lat2 - lat1)
        dlambda = math.radians(lon2 - lon1)
        
        a = math.sin(dphi/2)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda/2)**2
        return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    def kerteriz_hesapla(self, lat1, lon1, lat2, lon2):
        phi1, phi2 = math.radians(lat1), math.radians(lat2)
        dlambda = math.radians(lon2 - lon1)
        x = math.sin(dlambda) * math.cos(phi2)
        y = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda)
        return (math.degrees(math.atan2(x, y)) + 360) % 360

    def manevra_hesapla(self, mevcut_lat, mevcut_lon, mevcut_yaw, dt):
        """Tepki tekerleri ve Ana İtici için eşzamanlı PWM komutları üretir."""
        if dt <= 0: dt = 0.1
        
        # ==========================================================
        # 1. YÖNELİM KONTROLÜ (REACTION WHEELS)
        # ==========================================================
        hedef_aci = self.kerteriz_hesapla(mevcut_lat, mevcut_lon, self.hedef_enlem, self.hedef_boylam)
        aci_hatasi = (hedef_aci - mevcut_yaw + 180) % 360 - 180
        
        # Ölü Bant (Deadband) Kontrolü
        if abs(aci_hatasi) <= self.olu_bant_aci:
            rw_pwm = 0
            self.rw_integral = 0.0 # Hata yoksa integrali sıfırla ki birikmesin
        else:
            self.rw_integral += aci_hatasi * dt
            # Anti-Windup: İntegralin sonsuza gitmesini engelle
            self.rw_integral = max(-self.rw_integral_limit, min(self.rw_integral_limit, self.rw_integral))
            
            rw_turev = (aci_hatasi - self.rw_onceki_hata) / dt
            self.rw_onceki_hata = aci_hatasi
            
            rw_sinyal = (self.rw_Kp * aci_hatasi) + (self.rw_Ki * self.rw_integral) + (self.rw_Kd * rw_turev)
            rw_pwm = max(-255, min(255, int(rw_sinyal)))
        
        # ==========================================================
        # 2. ÖTELEME KONTROLÜ (MAIN THRUSTER)
        # ==========================================================
        mesafe_km = self.haversine_mesafe(mevcut_lat, mevcut_lon, self.hedef_enlem, self.hedef_boylam)
        
        # Ölü Bant ve Kilit Kontrolü
        # Eğer hedefe çok yaklaşıldıysa VEYA uydu hedefe bakmıyorsa (acı hatası > 5), iticiyi kapat.
        if mesafe_km <= self.olu_bant_mesafe or abs(aci_hatasi) > 5.0:
            th_pwm = 0
            # İtici kapalıyken integral birikmesini engelle (Anti-Windup kalkanı)
            if abs(aci_hatasi) > 5.0:
                self.th_integral = 0.0 
        else:
            mesafe_hatasi = mesafe_km
            self.th_integral += mesafe_hatasi * dt
            # Anti-Windup
            self.th_integral = max(-self.th_integral_limit, min(self.th_integral_limit, self.th_integral))
            
            th_turev = (mesafe_hatasi - self.th_onceki_hata) / dt
            self.th_onceki_hata = mesafe_hatasi
            
            th_sinyal = (self.th_Kp * mesafe_hatasi) + (self.th_Ki * self.th_integral) + (self.th_Kd * th_turev)
            th_pwm = max(0, min(255, int(th_sinyal)))
            
        return round(mesafe_km, 2), round(aci_hatasi, 2), rw_pwm, th_pwm