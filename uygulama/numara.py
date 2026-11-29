"""Belge numarası üretimi (Teklif İstasyonu numara.py deseni).

Seri deseni Python format dizgisi: alanlar {sira} {yy} {mm} {yyyy}
  HK → "HK{yy}.{sira:04d}"   → HK26.0012
Revizyon (sürüm) eki: ".R{n}". Hakedişin sözleşme içindeki sıra numarası (1, 2, 3 …) ayrıdır: tam sayı `no`.
"""
from datetime import date

from . import db


def bicimle(desen, sira, tarih):
    if isinstance(tarih, str):
        tarih = date.fromisoformat(tarih[:10])
    return desen.format(sira=int(sira), yy=f"{tarih.year % 100:02d}", mm=f"{tarih.month:02d}", yyyy=tarih.year)


def belge_no(kayit, profil):
    seri = next((s for s in profil.get("seriler", []) if s["kod"] == kayit.get("seri")), None)
    desen = seri["desen"] if seri else "{sira}"
    no = bicimle(desen, kayit.get("sira") or 0, kayit.get("numara_tarihi") or kayit.get("tarih") or date.today())
    if kayit.get("revizyon"):
        no += f".R{kayit['revizyon']}"
    return no


def hakedis_etiketi(no, kesin=False):
    """3 → '3 Nolu Hakediş' · kesin → '3 Nolu (Kesin) Hakediş'. Numara tam sayı saklanır, etiket üretilir."""
    return f"{int(no)} Nolu {'(Kesin) ' if kesin else ''}Hakediş"


def sayaclari_duzelt(ek=()):
    """Sayaç asla geri gitmez: her (seri, yıl) için sayaç = max(mevcut, `ek`, kayıtlardaki en büyük sıra).
    ek: [{seri, yil, son}] (ör. yedekten gelen sayaçlar)."""
    hedef = {}
    for s in [*db.sayac_listesi(), *ek]:
        anahtar = (s["seri"], int(s["yil"]))
        hedef[anahtar] = max(hedef.get(anahtar, 0), int(s["son"] or 0))
    for tablo in db.TABLOLAR:
        for k in db.liste(tablo):
            tarih = str(k.get("numara_tarihi") or k.get("tarih") or "")[:4]
            if k.get("seri") and tarih.isdigit() and k.get("sira"):
                anahtar = (k["seri"], int(tarih))
                hedef[anahtar] = max(hedef.get(anahtar, 0), int(k["sira"]))
    for (seri, yil), son in hedef.items():
        if son != db.sayac_getir(seri, yil):
            db.sayac_ayarla(seri, yil, son)
    return hedef


def yeni_sira(seri, tarih):
    if isinstance(tarih, str):
        tarih = date.fromisoformat(tarih[:10])
    return db.sayac_artir(seri, tarih.year)
