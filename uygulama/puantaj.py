"""H4 — Puantaj → yevmiye miktarı, bordro (resmi maaş) gün denetimi.

Puantaj kaydı: {sozlesme_id, ay: "YYYY-MM", satirlar: [{kisi_kod, kalem_uid, gunler: {"1": 1, "2": 0.5, …}}]} (0,5 = yarım gün).
Yevmiye kaleminin miktarı = o kalemin puantaj günleri (ay ≤ dönem ayı). Örnek Yapı R5'te ayın 1–31 günü K:AO sütunları, C = SUM.
Resmi maaş (taşeron işçisi Örnek Yapı bordrosunda, S16 sahte) prim günü, puantajdaki gün sayısıyla karşılaştırılır → uyarı.
"""
from decimal import Decimal

from . import db


def satir_gunu(satir):
    return sum((Decimal(str(v)) for v in (satir.get("gunler") or {}).values() if v not in (None, "")), Decimal(0))


def kayitlar(sozlesme_id):
    return sorted((p for p in db.liste("puantajlar") if p.get("sozlesme_id") == sozlesme_id), key=lambda p: p.get("ay") or "")


def yevmiye_gunu(sozlesme_id, kalem_uid, en_fazla_ay=None):
    """Kalemin kümülatif puantaj günü (ay ≤ en_fazla_ay)."""
    t = Decimal(0)
    for p in kayitlar(sozlesme_id):
        if en_fazla_ay and (p.get("ay") or "") > en_fazla_ay:
            continue
        t += sum((satir_gunu(s) for s in p.get("satirlar") or [] if s.get("kalem_uid") == kalem_uid), Decimal(0))
    return t


def kisi_gunleri(sozlesme_id, ay):
    g = {}
    for p in kayitlar(sozlesme_id):
        if p.get("ay") == ay:
            for s in p.get("satirlar") or []:
                g[s.get("kisi_kod")] = g.get(s.get("kisi_kod"), Decimal(0)) + satir_gunu(s)
    return g


def maas_uyarilari(sozlesme_id):
    """Resmi maaş prim günü ≠ puantaj günü (aynı kişi, aynı ay) → uyarı; puantajı olan ayda puantajda olmayan bordro kişisi de."""
    cikti = []
    puantaj_aylari = {p.get("ay") for p in kayitlar(sozlesme_id)}
    for rm in db.liste("resmi_maaslar"):
        if rm.get("sozlesme_id") != sozlesme_id or rm.get("ay") not in puantaj_aylari:
            continue
        pg = kisi_gunleri(sozlesme_id, rm["ay"])
        for s in rm.get("satirlar") or []:
            if s.get("prim_gunu") is None:
                continue
            p = pg.get(s.get("kisi_kod"))
            if p is None:
                cikti.append(f"{rm['ay']} {s.get('kisi_kod')}: bordroda {s['prim_gunu']} gün, puantajda yok")
            elif Decimal(str(s["prim_gunu"])) != p:
                gun = f"{p.normalize():f}".replace(".", ",")  # Türkçe ondalık: 2,5
                cikti.append(f"{rm['ay']} {s.get('kisi_kod')}: bordroda {s['prim_gunu']} gün, puantajda {gun} gün")
    return cikti


def ozet(sozlesme_id):
    return {"aylar": [{**p, "kisi_gunleri": {k: float(v) for k, v in kisi_gunleri(sozlesme_id, p.get("ay")).items()},
                       "satir_gunleri": [float(satir_gunu(s)) for s in p.get("satirlar") or []]} for p in kayitlar(sozlesme_id)],
            "uyarilar": maas_uyarilari(sozlesme_id)}
