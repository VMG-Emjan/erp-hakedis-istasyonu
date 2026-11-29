"""baslat.bat yardımcısı: requirements.txt'teki sabit sürümler (ad==sürüm) kurulu mu? Eksik ya da farklıysa listeyi yazar, çıkış 1
(baslat.bat o zaman paketleri kurar). Güncelleme paketi yeni bir paket sürümü isterse bu sayede iş bilgisayarında da kurulum tetiklenir."""
import re
import sys
from importlib import metadata
from pathlib import Path

eksik = []
for satir in (Path(__file__).resolve().parent.parent / "requirements.txt").read_text(encoding="utf-8").splitlines():
    m = re.match(r"^([A-Za-z0-9_.\-]+)(\[[^\]]*\])?==(\S+)", satir.strip())
    if not m:
        continue
    ad, surum = m.group(1), m.group(3)
    try:
        kurulu = metadata.version(ad)
    except metadata.PackageNotFoundError:
        kurulu = None
    if kurulu != surum:
        eksik.append(f"{ad} {kurulu or 'yok'} -> {surum}")
if eksik:
    print("Kurulacak / güncellenecek paketler: " + ", ".join(eksik))
sys.exit(1 if eksik else 0)
