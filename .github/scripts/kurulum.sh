#!/usr/bin/env bash
# Bot kurulumu (iki repoda aynı dosya). GitHub'ın paket sunucusu ara sıra dakikalarca takılıyor; normalde 1 dakikadan
# kısa süren kurulum 22.12.2026'da 16 dakika sürüp bir Reels turunu düşürdü. Takılan indirme kesilir, yeniden denenir.
# Bu adım bottan ÖNCE çalışır: yeniden deneme hiçbir şey paylaşmaz, aynı içerik iki kez çıkamaz.
set -u
ONEK=""
PAKETLER="ffmpeg fonts-dejavu-core fonts-liberation"
PIP_PAKETLERI="requests feedparser pillow numpy opencv-python-headless"
AYNALAR="${APT_AYNA_DOSYASI:-/etc/apt/apt-mirrors.txt}"
APT="apt-get -qq -o Acquire::Retries=1 -o Acquire::http::Timeout=15 -o Acquire::https::Timeout=15"

# dene <süreler> <komut...>: her deneme kendi süresi dolunca kesilir (sn, boşlukla ayrılmış)
# ONEK=sudo: timeout da root çalışmalı, yoksa root sürecini kesemez (sudo timeout ..., tersi değil)
dene() {
  local sureler="$1" n=0 s; shift
  for s in $sureler; do
    n=$((n + 1))
    if $ONEK timeout -k 5 "$s" "$@"; then return 0; fi
    echo "::warning::Kurulum denemesi $n başarısız ya da $s sn içinde bitmedi: ${*: -1}"
    sleep "${KURULUM_BEKLE:-3}"
  done
  return 1
}

# Yalnız liste ve paket İNDİRME kesilir; yarım kalan indirme sonraki denemede kaldığı yerden sürer.
indir() {
  ONEK=sudo dene "$1" bash -c "$APT update; $APT install -y --download-only $PAKETLER"
}

if ! indir "90"; then
  # Takılan yakın ayna yerine Ubuntu'nun ana sunucusu
  if [ -f "$AYNALAR" ]; then
    sudo sed -i '/azure\./d' "$AYNALAR"
    grep -q . "$AYNALAR" || echo "http://archive.ubuntu.com/ubuntu/" | sudo tee "$AYNALAR" >/dev/null
  fi
  indir "120 150" || { echo "::error::Paketler indirilemedi; bu tur paylaşım yapmadan bitiyor."; exit 1; }
fi
# Kurulum diskten yapılır ve kesilmez (yarıda kesilen dpkg bozuk kalır)
sudo $APT install -y --no-download $PAKETLER || exit 1
dene "90 120" pip install -q --timeout 15 $PIP_PAKETLERI || { echo "::error::Python paketleri kurulamadı."; exit 1; }
