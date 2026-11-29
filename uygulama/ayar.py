"""Yollar ve sabitler. Geliştirme/test için HAKEDIS_DB ve HAKEDIS_PORT ortam değişkenleriyle ezilebilir.
Teklif İstasyonu 8765/8766 kullanır; bu uygulama 8775 (canlı) / 8776 (test)."""
import os
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
VERI = KOK / "veri"
DB_YOLU = Path(os.environ["HAKEDIS_DB"]) if os.environ.get("HAKEDIS_DB") else VERI / "hakedis.db"
SABLON = KOK / "sablon"
ARAYUZ = KOK / "arayuz"
VARLIKLAR = KOK / "varliklar"
CIKTI = Path(os.environ["HAKEDIS_CIKTI"]) if os.environ.get("HAKEDIS_CIKTI") else KOK / "cikti"  # test sunucusu: _calisma/cikti
KAYNAK = KOK / "kaynak_belgeler"  # Örnek Yapı belgelerinin salt okunur kopyası: yalnız okunur, yedeğe ve çıktıya girmez

PORT = int(os.environ.get("HAKEDIS_PORT", 8775))
ADRES = f"http://127.0.0.1:{PORT}"

# Teklif İstasyonu: yalnız salt okunur (sqlite mode=ro) başlangıç verisi; kodu import edilmez (paket adı aynı: uygulama)
TEKLIF_KOK = Path(os.environ.get("HAKEDIS_TEKLIF_KOK", KOK.parent / "Teklif İstasyonu"))
TEKLIF_DB = Path(os.environ.get("HAKEDIS_TEKLIF_DB", TEKLIF_KOK / "veri" / "teklif.db"))

# PDF için yerel tarayıcı: ilk bulunan; hiçbiri yoksa Playwright'ın kendi Chromium'u
TARAYICI_ADAYLARI = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
CHROME = next((y for y in TARAYICI_ADAYLARI if os.path.exists(y)), TARAYICI_ADAYLARI[0])

PARA_BIRIMLERI = ["TL", "USD", "EUR"]
SEMBOL = {"TL": "TL", "USD": "$", "EUR": "€"}
BIRIMLER = ["M2", "MTÜL", "KG", "AD", "M3", "GÜN", "SET", "GÖTÜRÜ"]
