import time
import os
import threading

# Kendi modüllerimiz
from scheduler import Scheduler
from software_bus import SoftwareBus
from eps_guc import EPS
from gnc_kinematik import GNC
from ai_detection import DetectionAI
from haberlesme import Haberlesme
from adcs_fdir import FDIR
from gorev_kontrol import GorevKontrol
from canli_veri_motoru import VeriMotoru

# Terminal Renkleri
Y, K, S, M, C, R = '\033[92m', '\033[91m', '\033[93m', '\033[94m', '\033[96m', '\033[0m'

class TamOtonomUydu:
    def __init__(self, yazilim_veriyolu):
        self.bus = yazilim_veriyolu
        self.eps = EPS()
        self.gnc_calc = GNC()
        self.ai_engine = DetectionAI()
        
        self.comm_link = Haberlesme(yazilim_veriyolu) 
        
        self.fdir = FDIR()
        self.gorev = GorevKontrol()
        
        self.veri_paketi = []
        # YENİ: Veri çarpışmalarını engellemek için Mutex eklendi
        self.veri_kilidi = threading.Lock()
        
        self.mevcut_mod = "BASLATILIYOR"
        self.son_telemetri = None
        
        self.yerden_alinan_emir = None 
        self.son_komut = "YOK"
        self.son_log_zamani = 0.0  # GNC log spamını önlemek için timer
        self.son_hata_zamani = 0.0 # FDIR log spamını önlemek için timer

        # PUB/SUB Abonelikleri
        self.bus.subscribe("AI_TESPIT", self.tespit_olayi_isleyici)
        self.bus.subscribe("TELEMETRI", self.telemetri_guncelle)
        self.bus.subscribe("UPLINK_CMD", self.komut_isleyici) 

    def telemetri_guncelle(self, telemetri):
        self.son_telemetri = telemetri

    def komut_isleyici(self, komut):
        self.son_komut = komut
        
        if komut == "GOREV_IPTAL":
            self.yerden_alinan_emir = "SAFE_MODE" 
        elif komut == "UYKU_MODU":
            self.yerden_alinan_emir = "DERIN_UYKU"
        elif komut == "OTONOM_DEVAM":
            self.yerden_alinan_emir = None 

    # ==========================================================
    # GÖREV 1 (10Hz - 100ms): KRİTİK KONTROL VE FDIR
    # ==========================================================
    def task_kontrol_10hz(self):
        if not self.son_telemetri: return

        guvenli_t, saglik = self.fdir.denetle_ve_kurtar(self.son_telemetri)
        
        # FDIR Loglarını SYSTEM_LOG'a bas (2 saniyede bir, spamı önlemek için)
        su_an = time.time()
        if su_an - self.son_hata_zamani > 2.0:
            hatalar = []
            for k, durum in saglik.items():
                if k in ("OBC_Kilitli", "Termal_Kilit"):
                    if durum: # Bu ikisi True ise HATA demektir
                        hk = "UYARI" if k == "Termal_Kilit" else "WATCHDOG_RESET"
                        hatalar.append(f"{k} [{hk}]")
                else: 
                    if not durum: # Diğerleri False ise HATA demektir
                        hk = guvenli_t.get("IMU_Durum") if k == "IMU" else (guvenli_t.get("ST_Durum") if k == "Yildiz_Izleyici" else "KRITIK_COKUS")
                        hatalar.append(f"{k} [{hk}]")
            
            if hatalar:
                self.son_hata_zamani = su_an
                self.bus.yayinla("SYSTEM_LOG", f"🚨 [DONANIM HATASI] {', '.join(hatalar)}")

        # YENİ: FDIR verisi arayüzler ve diğer cihazlar için veri yoluna yayımlanır
        self.bus.yayinla("FDIR_SAGLIK", saglik)
        
        if self.yerden_alinan_emir:
            self.mevcut_mod = self.yerden_alinan_emir
        else:
            self.mevcut_mod = self.gorev.durum_guncelle(guvenli_t, saglik)
        
        if self.mevcut_mod not in ["SAFE_MODE", "HARD_RESET", "DERIN_UYKU"]:
            mesafe, aci, rw, th = self.gnc_calc.manevra_hesapla(
                guvenli_t['Lat'], guvenli_t['Lon'], guvenli_t['Yaw_ST_deg'], 0.1
            )
            self.bus.yayinla("GNC_CIKTI", {"RW_PWM": rw, "TH_PWM": th})
            
            # GNC Sapma Tespiti ve Bilgilendirici Log Yayını (Log spamını önlemek için Sn'de 1 veya 2sn)
            su_an = time.time()
            if (mesafe > 2.0 or abs(aci) > 5.0) and (su_an - self.son_log_zamani > 2.0):
                self.son_log_zamani = su_an
                uyari = f"[GÜZERGAH SAPMASI] Hedefe {mesafe}km, HedefYön/Mevcut Hata: {aci}°."
                if abs(aci) > 5.0 and rw != 0:
                    uyari += f" Yönelim ayarlanıyor (RW PWM:{rw})."
                elif th != 0:
                    uyari += f" İtici ateşleme aktif (TH PWM:{th})."
                self.bus.yayinla("SYSTEM_LOG", uyari)

    # ==========================================================
    # GÖREV 2 (1Hz - 1000ms): HABERLEŞME VE EKRAN
    # ==========================================================
    def task_haberlesme_1hz(self):
        if not self.son_telemetri: return
        t = self.son_telemetri

        # YENİ: Yer istasyonuna ACK (Alındı) onayı gönderiliyor
        t["Son_Alinan_Komut"] = self.son_komut

        # X-Band yayını (İstasyon görüş alanındaysak Mod fark etmeksizin iletişim kur!)
        if t.get("GS_Link", "YOK") != "YOK" and t.get("X_Band") == "ACIK":
            # Okurken ve temizlerken listeyi kilitliyoruz
            with self.veri_kilidi:
                kargo = {"telemetri": t, "ai_tespitler": list(self.veri_paketi)}
                if hasattr(self, 'son_ai_resim_b64') and self.son_ai_resim_b64:
                    kargo["son_resim_b64"] = self.son_ai_resim_b64
                    self.son_ai_resim_b64 = "" # Gönderilen resmi ikinci kez basma
                veri_boyutu = len(self.veri_paketi)
                self.veri_paketi.clear() 
                
            self.comm_link.radyo_uzerinden_gonder(self.comm_link.x_band_paketle(kargo))
            if veri_boyutu > 0 or self.mevcut_mod == "HABERLESME":
                self.bus.yayinla("SYSTEM_LOG", f"⭐⭐ [X-BAND AKTİF] {t.get('GS_Link')} ile bağlantı. {veri_boyutu} AI tespit paketi indiriliyor!")

        # Terminal Loglama (GUI modunda kapatılabilir, Arayüz 2 gösteriyor)
        if os.environ.get("CUBESAT_GUI_MODE") != "1":
            os.system('clear' if os.name == 'posix' else 'cls')
            
            kontrol_tipi = f"{K}[MANUEL OVERRIDE AKTİF]{R}" if self.yerden_alinan_emir else f"{Y}[TAM OTONOM]{R}"
            
            print(f"{C}█ CubeSat-1 UÇUŞ YAZILIMI | {kontrol_tipi} | MOD: {self.mevcut_mod} █{R}")
            print(f"[{t.get('Time_s', 0):.1f}s] V: {t.get('Bat_Volt', 0):.2f}V | Son Komut: {self.son_komut}")
            print(f"Konum: {t.get('Lat', 0):.3f}N, {t.get('Lon', 0):.3f}E | Bölge: {t.get('Target_Zone', '---')}")
            print("-" * 50)
        
        # Kilitsiz okumayı önlemek için veri_kilidi tutarlı şekilde kullanılır
        with self.veri_kilidi:
            bekleyen_sayi = len(self.veri_paketi)
        if bekleyen_sayi > 0 and os.environ.get("CUBESAT_GUI_MODE") != "1":
            print(f"{Y}Gönderilmeyi Bekleyen Hedefler: {bekleyen_sayi}{R}")

    # ==========================================================
    # BAĞIMSIZ THREAD: YAPAY ZEKA ÇIKARIM DÖNGÜSÜ
    # ==========================================================
    def ai_dongusu(self):
        while True:
            if self.son_telemetri and self.mevcut_mod == "GOREV_AI" and self.son_telemetri.get("AI_Cam") == "ACIK":
                with self.veri_kilidi:
                    mevcut_sayi = len(self.veri_paketi)
                    
                if mevcut_sayi < 10:
                    ai_sonuc = self.ai_engine.analiz_et(goruntu_istendi_mi=True)
                    if ai_sonuc:
                        self.bus.yayinla("AI_TESPIT", ai_sonuc)
                    time.sleep(0.5) # Seri çekim hızı
                else:
                    # Görev kotası doldu, beklemede (X-Band indirene kadar batarya tasarrufu)
                    time.sleep(1.0)
            else:
                time.sleep(1.0) 

    def tespit_olayi_isleyici(self, ai_sonuc):
        if not self.son_telemetri: return
        
        # YENİ: Listeye veri yazarken kilitliyoruz ve Buffer kotasını (10) denetliyoruz
        with self.veri_kilidi:
            mevcut = len(self.veri_paketi)
            if mevcut >= 10: return
            
            tespit = f"{ai_sonuc['hedef_sayisi']} Gemi Tespiti [{ai_sonuc.get('dosya', 'sim.jpg')}] @ {self.son_telemetri.get('Lat', 0):.2f},{self.son_telemetri.get('Lon', 0):.2f} | {ai_sonuc['islem_ms']}ms"
            
            if tespit not in self.veri_paketi:
                self.veri_paketi.append(tespit)
                self.son_ai_resim_b64 = ai_sonuc.get("resim_b64", "")
                
                # GUI 2 Sistem Loguna ilerleme (x/10) olarak yansıt
                self.bus.yayinla("SYSTEM_LOG", f"👁 [YAPAY ZEKA] {ai_sonuc['hedef_sayisi']} hedef tespit edildi. (Buffer: {mevcut+1}/10)")

if __name__ == "__main__":
    yazilim_veriyolu = SoftwareBus()
    motor = VeriMotoru(yazilim_veriyolu)
    threading.Thread(target=motor.veri_uret_ve_yayinla, daemon=True).start()

    uydu = TamOtonomUydu(yazilim_veriyolu)

    t_ai = threading.Thread(target=uydu.ai_dongusu, daemon=True)
    t_ai.start()

    planlayici = Scheduler()
    planlayici.add_task(uydu.task_kontrol_10hz, period_ms=100, priority=10)
    planlayici.add_task(uydu.task_haberlesme_1hz, period_ms=1000, priority=5)

    planlayici.run_forever()