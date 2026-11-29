"""Güncelleme paketi (R13): program dosyalarından zip — veri, yedek, çıktı, logo, kaynak belgeler girmez.
Önce `uygulama/surum.py` SURUM'u artırın. Kullanım:  python -X utf8 araclar/guncelleme_paketi.py
Çıktı: dagitim/hakedis-guncelleme-<sürüm>.zip (kurulum zip'iyle aynı klasör) → iş bilgisayarında Yedekleme ekranından “Güncelleme paketi yükle”."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from uygulama import guncelleme  # noqa: E402

if __name__ == "__main__":
    yol = guncelleme.paket_olustur()
    print(f"Paket hazır: {yol} ({yol.stat().st_size // 1024} KB)")
