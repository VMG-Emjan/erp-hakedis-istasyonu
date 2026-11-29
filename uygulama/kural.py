"""Kural seti çözümü: şablon (sözleşme biçimi) → işveren varsayılanı → sözleşmeye özgü ezme.
Kodda proje / işveren bazlı `if` yazılmaz; değişen kural veri olarak buradan gelir.

Dönüş: {"degerler": {...}, "kesintiler": [...sıralı, her biri `katman` ile], "kaynak": {anahtar: "sablon:FORM" | "isveren:KOD" | "sozlesme"}}
- degerler: sözlükler üst üste (alt kademe ezer); {"param": x} başvuruları `vergi.coz` ile tarihteki değere çevrilir (cozumle=True).
- kesintiler: `kod` ile birleşir (alt kademe alanları ezer); `iptal: True` olan kesinti listeden çıkar.
- Sözleşmenin `oran_donemleri[{ay, kural_ezme, kesinti_ezme}]`: ay ≤ tarihin ayı olanlar sözleşme katmanının ardına ay sırasıyla eklenir
  (sade oran kartı “geçerlilik ayından itibaren”; geçmiş ay etkilenmez).
"""
from . import db, vergi


def _sablon(form):
    return next((k for k in db.liste("kural_setleri") if k.get("kademe") == "sablon" and k.get("form") == form
                 and k.get("aktif") is not False), None)


def _isveren(taraf_id):
    return next((k for k in db.liste("kural_setleri") if k.get("kademe") == "isveren" and k.get("taraf_id") == taraf_id
                 and k.get("aktif") is not False), None)


def coz(sozlesme, tarih=None, cozumle=True):
    katmanlar = []
    s = _sablon(sozlesme.get("form"))
    if s:
        katmanlar.append((f"sablon:{s['form']}", s.get("degerler") or {}, s.get("kesintiler") or []))
    i = _isveren(sozlesme.get("karsi_taraf_id")) if sozlesme.get("yon") == "idari" else None
    if i:
        katmanlar.append((f"isveren:{i.get('isveren_kod', i.get('taraf_id'))}", i.get("degerler") or {}, i.get("kesintiler") or []))
    katmanlar.append(("sozlesme", sozlesme.get("kural_ezme") or {}, sozlesme.get("kesinti_ezme") or []))
    tarih = tarih or sozlesme.get("tarih")
    ay = str(tarih or "")[:7]
    for d in sorted(sozlesme.get("oran_donemleri") or [], key=lambda d: d.get("ay") or ""):
        # R1: sözleşme oranı geçerlilik ayından itibaren (o ay ve sonrası); önceki aylar eski oranla kalır
        if d.get("ay") and ay and d["ay"] <= ay:
            katmanlar.append((f"sozlesme:{d['ay']}", d.get("kural_ezme") or {}, d.get("kesinti_ezme") or []))

    degerler, kaynak, kesintiler = {}, {}, {}
    for ad, d, kes in katmanlar:
        for a, v in d.items():
            degerler[a] = v
            kaynak[a] = ad
        for k in kes:
            onceki = kesintiler.get(k["kod"], {})
            kesintiler[k["kod"]] = {**onceki, **k, "katman": ad}  # `kaynak` kesintinin veri tablosudur (resmi_maaslar …), ezilmez
    if cozumle:
        degerler = {a: vergi.coz(v, tarih) for a, v in degerler.items()}
    liste = sorted((k for k in kesintiler.values() if not k.get("iptal")), key=lambda k: (k.get("sira", 999), k["kod"]))
    return {"degerler": degerler, "kesintiler": liste, "kaynak": kaynak}
