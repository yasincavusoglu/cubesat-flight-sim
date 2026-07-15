import torch
import torch.nn as nn
import torch.nn.functional as F

# ==============================================================================
# 1. ÖZELLİK ÇIKARICI MODÜL (Backbone)
# ==============================================================================
class FeatureExtractor(nn.Module):
    def __init__(self):
        super().__init__()
        self.layer1 = nn.Sequential(
            nn.Conv2d(1, 16, kernel_size=3, padding=1),
            nn.BatchNorm2d(16),
            nn.ReLU(inplace=True)
        )
        self.pool = nn.MaxPool2d(2, 2)
        self.layer2 = nn.Sequential(
            nn.Conv2d(16, 32, kernel_size=3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(inplace=True)
        )

    def forward(self, x):
        feat_low = self.layer1(x)          # [B, 16, 256, 256]
        feat_high = self.layer2(self.pool(feat_low)) # [B, 32, 128, 128]
        return feat_low, feat_high

# ==============================================================================
# 2. DENSE NESTED INTERACTION MODULE (DNIM)
# ==============================================================================
class DNIM(nn.Module):
    def __init__(self, low_ch=16, high_ch=32, out_ch=16):
        super().__init__()
        self.fuse = nn.Sequential(
            nn.Conv2d(low_ch + high_ch, out_ch, kernel_size=1),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True),
            nn.Conv2d(out_ch, out_ch, kernel_size=3, padding=1),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True)
        )

    def forward(self, low_feat, high_feat):
        # High-level feature'ı low-level boyutuna (256x256) upsample et
        high_feat_up = F.interpolate(high_feat, size=low_feat.shape[2:], mode='bilinear', align_corners=False)
        concat_feat = torch.cat([low_feat, high_feat_up], dim=1)
        return self.fuse(concat_feat)

# ==============================================================================
# 3. CASCADED CHANNEL AND SPATIAL ATTENTION MODULE (CSAM)
# ==============================================================================
class CSAM(nn.Module):
    def __init__(self, channels=16):
        super().__init__()
        # Channel Attention
        self.ca_pool = nn.AdaptiveAvgPool2d(1) 
        self.ca_conv = nn.Sequential(
            nn.Conv2d(channels, channels // 2, kernel_size=1),
            nn.ReLU(inplace=True),
            nn.Conv2d(channels // 2, channels, kernel_size=1),
            nn.Sigmoid()
        )
        # Spatial Attention
        self.sa_conv = nn.Sequential(
            nn.Conv2d(channels, 1, kernel_size=7, padding=3),
            nn.Sigmoid()
        )

    def forward(self, x):
        # Channel Attention Uygula
        ca_weight = self.ca_conv(self.ca_pool(x))
        x = x * ca_weight
        # Spatial Attention Uygula
        sa_weight = self.sa_conv(x)
        out = x * sa_weight
        return out, ca_weight, sa_weight

# ==============================================================================
# 4. FULL IR_TARGET NETWORK (Ana Mimari)
# ==============================================================================
class IRTargetNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.extractor = FeatureExtractor()
        self.dnim = DNIM()
        self.csam = CSAM()
        
        # Son katman: Özellikleri olasılık haritasına dönüştür
        self.final_head = nn.Conv2d(16, 1, kernel_size=1)

    def forward(self, x):
        # Adım 1: Özellik Çıkarımı
        f_low, f_high = self.extractor(x)
        
        # Adım 2: Özellik Füzyonu (DNIM)
        fused = self.dnim(f_low, f_high)
        
        # Adım 3: Dikkat Mekanizması (CSAM)
        enhanced, ca_mask, sa_mask = self.csam(fused)
        
        # Adım 4: Tahmin (Detection Map)
        output = self.final_head(enhanced)
        
        return output, ca_mask, sa_mask

# ==============================================================================
# TEST VE ANALİZ DÖNGÜSÜ
# ==============================================================================
if __name__ == "__main__":
    # Giriş: 256x256 Tek Kanal Kızılötesi Görüntü
    input_img = torch.randn(1, 1, 256, 256)
    
    model = IRTargetNet()
    model.eval() # Test modu
    
    with torch.no_grad():
        prediction, channel_att, spatial_att = model(input_img)

    print("-" * 50)
    print(f"MODEL ÖZETİ VE ÇIKTI ANALİZİ")
    print("-" * 50)
    print(f"Giriş Boyutu         : {input_img.shape}")
    print(f"Kanal Dikkat Maskesi : {channel_att.shape} (Hangi filtreler önemli?)")
    print(f"Uzamsal Dikkat Maskesi: {spatial_att.shape} (Hangi pikseller gemi?)")
    print(f"Final Tahmin Haritası: {prediction.shape}")
    print("-" * 50)
    
    # Parametre Sayısı Kontrolü
    total_params = sum(p.numel() for p in model.parameters())
    print(f"Toplam Parametre Sayısı: {total_params:,}")