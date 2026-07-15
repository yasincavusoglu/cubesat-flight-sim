import torch
import cv2
import os
import numpy as np
import time
import base64
from ir_target_net import IRTargetNet

class DetectionAI:
    def __init__(self):
        # Uydunun kısıtlı işlemcisi (Edge AI) için CPU zorunlu
        self.device = torch.device("cpu")
        torch.set_num_threads(2)
        
        self.model = IRTargetNet().to(self.device)
        
        # Dinamik Dosya Yolları (Görseldeki klasör yapısına göre ayarlandı)
        # base_dir -> ai_detection.py'nin bulunduğu 'model_uydu' klasörü
        base_dir = os.path.dirname(os.path.abspath(__file__))
        
        # Ağırlık dosyası bir üst klasörde (IR_TARGET ana dizininde)
        ana_dizin = os.path.dirname(base_dir) 
        agirlik_dosyasi = os.path.join(ana_dizin, "target_net_weights.pth")
        
        # Kamera simülasyonu için doğru klasör: model_uydu/kamera_buffer
        self.kamera_buffer = os.path.join(base_dir, "kamera_buffer")
        
        if os.path.exists(agirlik_dosyasi):
            self.model.load_state_dict(torch.load(agirlik_dosyasi, map_location=self.device, weights_only=True))
            print("\033[92m[AI] Gerçek model ağırlıkları yüklendi.\033[0m")
        else:
            print(f"\033[93m[AI-SİMÜLASYON] Ağırlık bulunamadı ({agirlik_dosyasi}). Model simülasyon modunda çalışacak.\033[0m")
        
        self.model.eval()
        
        # Kamera Buffer klasöründeki resimleri listele
        if os.path.exists(self.kamera_buffer):
            self.resimler = [f for f in os.listdir(self.kamera_buffer) if f.endswith(('.jpg', '.png', '.jpeg'))]
            # Resimleri alfabetik sırala ki hep aynı sırayla okusun
            self.resimler.sort() 
        else:
            self.resimler = [] 
            
        self.resim_sayaci = 0

    def analiz_et(self, goruntu_istendi_mi):
        if not goruntu_istendi_mi:
            return None

        start_time = time.time()
        resim_adi = "simule_kare.jpg"

        # 1. Görüntüyü Al (Sanal Kamera)
        if self.resimler:
            # Resim sayacı ile klasördeki resimleri sırayla döndür (Loop)
            resim_adi = self.resimler[self.resim_sayaci % len(self.resimler)]
            img_path = os.path.join(self.kamera_buffer, resim_adi)
            frame = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
            
            # Eğer resim bozuksa atla
            if frame is None: 
                self.resim_sayaci += 1
                return None
                
            img_resized = cv2.resize(frame, (256, 256))
            img_tensor = torch.from_numpy(img_resized).float().unsqueeze(0).unsqueeze(0) / 255.0
        else:
            # Klasörde resim yoksa yapay zekayı rastgele gürültüyle besle (Crash önleme)
            img_tensor = torch.randn(1, 1, 256, 256)

        img_tensor = img_tensor.to(self.device)

        # 2. PyTorch Çıkarımı (Inference)
        with torch.no_grad():
            output, _, _ = self.model(img_tensor)
        
        islem_suresi = (time.time() - start_time) * 1000

        # 3. Sonuç Analizi
        olasilik = torch.sigmoid(output).squeeze().cpu().numpy()
        maske = (olasilik > 0.80).astype(np.uint8) * 255
        
        hedef_sayisi = 0
        b64_str = ""
        
        if self.resimler and frame is not None:
            konturlar, _ = cv2.findContours(maske, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            # Görsel kanıt oluşturmak için resmi renklendir ve kutu çiz
            renkli_frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
            oran_x = frame.shape[1] / 256.0
            oran_y = frame.shape[0] / 256.0
            
            for cnt in konturlar:
                if cv2.contourArea(cnt) > 5: # Gürültü filtresi
                    hedef_sayisi += 1
                    x, y, w, h = cv2.boundingRect(cnt)
                    # Maske 256x256, orijinal resim büyük. Koordinat oranlaması:
                    px, py = int(x * oran_x), int(y * oran_y)
                    pw, ph = int(w * oran_x), int(h * oran_y)
                    cv2.rectangle(renkli_frame, (px, py), (px+pw, py+ph), (0, 0, 255), max(1, int(2*oran_x)))
                    
            # 256x256'ye boyutlandır ve Base64'e encode et (Yer İstasyonuna göndermek için)
            kucuk_resim = cv2.resize(renkli_frame, (256, 256))
            _, buffer = cv2.imencode('.jpg', kucuk_resim, [int(cv2.IMWRITE_JPEG_QUALITY), 40])
            b64_str = base64.b64encode(buffer).decode('utf-8')
        else:
            # Resim yoksa rastgele %20 ihtimalle bir gemi tespit ettiğini varsay
            if np.random.rand() > 0.8: hedef_sayisi = 1

        tespit_sonucu = None
        if hedef_sayisi > 0:
            tespit_sonucu = {
                "dosya": resim_adi,
                "hedef_sayisi": hedef_sayisi,
                "islem_ms": round(islem_suresi, 1),
                "durum": "TARGET_CONFIRMED",
                "resim_b64": b64_str
            }

        # Bir sonraki döngüde klasördeki bir sonraki resmi okuması için sayacı artır
        self.resim_sayaci += 1
        return tespit_sonucu