import queue
import copy

class SoftwareBus:
    def __init__(self):
        # Kanal tanımları
        self.kanallar = {
            "TELEMETRI":       queue.Queue(maxsize=10),
            "GNC_CIKTI":       queue.Queue(maxsize=5),
            "AI_TESPIT":       queue.Queue(maxsize=10),
            "SYSTEM_EVENT":    queue.Queue(maxsize=20),
            "UPLINK_CMD":      queue.Queue(maxsize=10),  
            "MANUEL_MUDAHALE": queue.Queue(maxsize=10),   
            "FDIR_SAGLIK":     queue.Queue(maxsize=10),   
            "SYSTEM_LOG":      queue.Queue(maxsize=20),   
        }

        # Hangi kanal için hangi fonksiyonlar tetiklenecek?
        self.aboneler = {kanal: [] for kanal in self.kanallar.keys()}

    def subscribe(self, kanal_adi, callback_fonksiyon):
        """Modüller bu fonksiyonla kanala abone olur."""
        if kanal_adi in self.aboneler:
            self.aboneler[kanal_adi].append(callback_fonksiyon)
            return True
        return False

    def yayinla(self, kanal_adi, veri):
        """Veri yayınlandığı anda tüm aboneler tetiklenir."""
        if kanal_adi not in self.kanallar:
            return False
            
        # 1. Veriyi kopyala (Thread-safety ve data integrity için)
        veri_kopya = copy.deepcopy(veri)
        
        # 2. Kuyruğa ekle (Geleneksel metod)
        if self.kanallar[kanal_adi].full():
            try: self.kanallar[kanal_adi].get_nowait()
            except: pass
        self.kanallar[kanal_adi].put_nowait(veri_kopya)

        # 3. AKTİF TETİKLEME (Publish-Subscribe)
        # Bu kanalın tüm abonelerine veriyi hemen gönder
        for callback in self.aboneler[kanal_adi]:
            try:
                # Modülün ilgili fonksiyonunu çalıştır
                callback(veri_kopya)
            except Exception as e:
                print(f"[BUS HATA] {kanal_adi} abonesi tetiklenemedi: {e}")
        
        return True