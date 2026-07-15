import queue
import copy

class SoftwareBus:
    def __init__(self):
        self.kanallar = {
            "TELEMETRI": queue.Queue(maxsize=10),
            "GNC_CIKTI": queue.Queue(maxsize=5),
            "AI_TESPIT": queue.Queue(maxsize=10),
            "SYSTEM_EVENT": queue.Queue(maxsize=20)
        }

    def yayinla(self, kanal_adi, veri):
        if kanal_adi not in self.kanallar: return False
        kuyruk = self.kanallar[kanal_adi]
        if kuyruk.full():
            try: kuyruk.get_nowait()
            except: pass
        kuyruk.put_nowait(copy.deepcopy(veri))
        return True

    def oku(self, kanal_adi):
        if kanal_adi not in self.kanallar: return None
        try: return self.kanallar[kanal_adi].get_nowait()
        except: return None