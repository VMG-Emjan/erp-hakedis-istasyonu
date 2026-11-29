"""Kurulum.
    python -m uygulama.seed            (veritabanı yoksa / boşsa kurar)
    python -m uygulama.seed --sifirla  (veritabanını silip baştan kurar — VERİYİ SİLER)
    python -m uygulama.seed --demosuz  (demo projeleri yüklemeden)
Sıra: profil → göç (başlangıç verisi: parametreler, kural setleri, işverenler) → hiç proje yoksa demo (`sahte_veri`)."""
import sys

from . import db, goc, sahte_veri
from .ayar import DB_YOLU

PROFIL = {
    "unvan": "Örnek Yapı A.Ş.",
    "kisa": "Örnek Yapı",
    "antet_logo": "antet_logo.svg",
    # taşeron hakedişi imza zinciri (Örnek Yapı şablonu R5, KAPAK) — yalnız unvan
    "imza_taseron": ["Taşeron", "Teknik Ofis", "Kontrol / Şantiye Şefi", "Muhasebe", "Genel Müdür"],
    "imza_idari": ["Hazırlayan", "Kontrol", "Onay"],
    "seriler": [
        {"kod": "HK", "desen": "HK{yy}.{sira:04d}", "aciklama": "Hakediş belge numarası"},
    ],
    "varsayilan_para": "TL",
    "kurlar": {"USD": 41.20, "EUR": 48.10},
}


def yukle(demo=True):
    db.kur()
    if db.ayar_getir("profil") is None:
        db.ayar_kaydet("profil", PROFIL)
    goc.calistir()
    if demo and not db.liste("projeler"):
        sahte_veri.yukle()


if __name__ == "__main__":
    if "--sifirla" in sys.argv and DB_YOLU.exists():
        DB_YOLU.unlink()
    yukle(demo="--demosuz" not in sys.argv)
    print(f"Veritabanı hazır: {DB_YOLU}")
