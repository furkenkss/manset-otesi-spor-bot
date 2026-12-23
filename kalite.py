# -*- coding: utf-8 -*-
"""Yayın kalitesi tek yerde (iki repoda aynı dosya; furkan 23.12.2026: "görseller en az Full HD olsun").

Instagram her dosyayı kendisi yeniden sıkıştırır; ona ne kadar temiz dosya verilirse sonuç o kadar net olur.
Meta sınırları: görsel JPEG, en çok 8 MB; Reels en çok 25 Mbps, 4:2:0. Aşağıdaki ayarlar bu sınırların altında kalır.
"""
MIN_W, STORY_H = 1080, 1920      # yayınlanan en küçük genişlik; Story ve Reels yüksekliği

# Kart, slayt, Story: 4:4:4 renk, kırmızı/renkli yazıların kenarı bulanmasın
JPEG = {"quality": 96, "subsampling": 0}

# Yayınlanan video. Takip kapanışı eklenirken video bir kez daha kodlandığı için iki geçişte de yüksek tutulur.
VIDEO = ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-maxrate", "12M", "-bufsize", "24M",
         "-profile:v", "high", "-pix_fmt", "yuv420p"]
# Aynı turda yeniden kodlanacak ara dosya: hızlı ve kayıpsıza yakın
ARA_VIDEO = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-maxrate", "20M", "-bufsize", "40M",
             "-pix_fmt", "yuv420p"]
