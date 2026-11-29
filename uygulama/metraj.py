"""H4 — Metraj defteri (yeşil defter) ve ihzarat.

Satır miktarı = benzer × adet × boy × en × yük × oran × Π çarpanlar (boş alan 1 sayılır); `dusulen` satırı düşülür
(Örnek Yapı R5: açıklaması “düşülen” ile başlayan satır — burada açık bayrak). Aksesuar: boy × açılım × kalınlık × 7,86 (çarpan).
Katman: `olculen` (sahada ölçülen) → `onayli` (işverenle mutabık = yeşil defter). Satırın `ilk_hakedis_no`'su hangi hakedişte
kümülatife girdiğini söyler; onaylı hakedişe girmiş satır KİLİTLİDİR (önceki dönem yeniden hesaplanmaz — CLAUDE.md Asla).
İhzarat: kalem başına hakediş anındaki sahada bekleyen malzeme miktarı (anlık sayım; kümülatif değil) → `ihzarat: [{hakedis_no, miktar, not}]`.
Aylık akış (R1): satır `ay` (YYYY-AA) taşır; kümülatif = `ay ≤ hakediş ayı` satırları (ayı olmayan eski satır en başa sayılır); kilit yok
(geçmiş ay düzeltilebilir, sonraki aylar canlı hesaplanır). İhzarat `[{ay, miktar, not}]`.
"""
from decimal import Decimal

from . import db

CARPAN_ALANLARI = ("benzer", "adet", "boy", "en", "yuk", "oran")
ONAYLI_DURUMLAR = ("onayli", "faturalandi", "odendi")


def _D(x):
    return Decimal(str(x))


def satir_miktari(r):
    """İşaretli (dusulen → eksi) satır miktarı, Decimal (yuvarlanmaz; tutar satırda yuvarlanır)."""
    x = Decimal(1)
    dolu = False
    for a in CARPAN_ALANLARI:
        if r.get(a) not in (None, ""):
            x *= _D(r[a])
            dolu = True
    for c in r.get("carpanlar") or []:
        x *= _D(c)
        dolu = True
    if not dolu:
        return Decimal(0)
    return -x if r.get("dusulen") else x


def son_onayli_no(sozlesme_id):
    return max((h.get("no") or 0 for h in db.liste("hakedisler")
                if h.get("sozlesme_id") == sozlesme_id and h.get("durum") in ONAYLI_DURUMLAR), default=0)


def katsayi(r):
    """En / boy / yük DIŞINDAKİ çarpanların çarpımı (benzer × adet × oran × Π çarpan; dusulen eksi) — işveren metraj cetvelinde
    (Müşteri B: BENZERİ · EN · BOY · YÜKSEK) “benzer” sütununa yazılır; satır miktarı aynı kalır."""
    x = Decimal(1)
    for a in ("benzer", "adet", "oran"):
        if r.get(a) not in (None, ""):
            x *= _D(r[a])
    for c in r.get("carpanlar") or []:
        x *= _D(c)
    return -x if r.get("dusulen") else x


def kayit(sozlesme_id, kalem_uid):
    return next((m for m in db.liste("metrajlar") if m.get("sozlesme_id") == sozlesme_id and m.get("kalem_uid") == kalem_uid), None)


def kalem_toplami(sozlesme_id, kalem_uid, en_fazla_no=None, yalniz_onayli=False, metraj=None, en_fazla_ay=None, yalniz_ay=None,
                  yalniz_ayli=False):
    """Kümülatif miktar: ilk_hakedis_no ≤ en_fazla_no olan satırlar (None → hepsi); yalniz_onayli → yeşil defter.
    Aylık: `en_fazla_ay` → ay ≤ verilen ay (birikmiş); `yalniz_ay` → yalnız o ayın satırları (bu ay); `yalniz_ayli` → ayı olmayan
    (onay akışından kalma) satırlar sayılmaz. Onay akışı sorgusu (`en_fazla_no`) ay taşıyan satırı SAYMAZ (eski hakedişe sızmaz)."""
    m = metraj if metraj is not None else kayit(sozlesme_id, kalem_uid)
    t = Decimal(0)
    for r in (m or {}).get("satirlar") or []:
        if en_fazla_no is not None and (r.get("ay") or (r.get("ilk_hakedis_no") or 1) > en_fazla_no):
            continue
        if yalniz_ayli and not r.get("ay"):
            continue
        if en_fazla_ay is not None and (r.get("ay") or "") > en_fazla_ay:
            continue
        if yalniz_ay is not None and (r.get("ay") or "") != yalniz_ay:
            continue
        if yalniz_onayli and r.get("katman") != "onayli":
            continue
        t += satir_miktari(r)
    return t


def ihzarat(sozlesme_id, kalem_uid, hakedis_no, metraj=None):
    m = metraj if metraj is not None else kayit(sozlesme_id, kalem_uid)
    return next((_D(x["miktar"]) for x in (m or {}).get("ihzarat") or [] if x.get("hakedis_no") == hakedis_no), Decimal(0))


def ihzarat_ay(sozlesme_id, kalem_uid, ay, metraj=None):
    m = metraj if metraj is not None else kayit(sozlesme_id, kalem_uid)
    return next((_D(x["miktar"]) for x in (m or {}).get("ihzarat") or [] if x.get("ay") == ay), Decimal(0))


def kilit_hatasi(eski, yeni, son_no):
    """Onaylı hakedişe girmiş (ilk_hakedis_no ≤ son_no) satır değiştirilemez / silinemez; o numarayla yeni satır da eklenemez."""
    if not son_no:
        return None
    esk = {r.get("uid"): r for r in (eski or {}).get("satirlar") or []}
    yen = {r.get("uid"): r for r in (yeni or {}).get("satirlar") or []}
    sorun = []
    for uid, r in esk.items():
        if (r.get("ilk_hakedis_no") or 1) <= son_no:
            if uid not in yen:
                sorun.append(f"“{r.get('aciklama')}” silinemez")
            elif {k: v for k, v in yen[uid].items()} != r:
                sorun.append(f"“{r.get('aciklama')}” değiştirilemez")
    for uid, r in yen.items():
        if uid not in esk and (r.get("ilk_hakedis_no") or 1) <= son_no:
            sorun.append(f"yeni satır “{r.get('aciklama')}” {son_no} nolu onaylı hakedişe eklenemez")
    for x in (eski or {}).get("ihzarat") or []:
        if x.get("hakedis_no", 0) <= son_no and x not in ((yeni or {}).get("ihzarat") or []):
            sorun.append(f"{x.get('hakedis_no')} nolu hakedişin ihzaratı değiştirilemez")
    if sorun:
        return f"{son_no} nolu hakediş onaylı; kilitli metraj: " + "; ".join(sorun[:5])
    return None


def defter(sozlesme_id):
    """Sözleşmenin metraj defteri: kalem başına satırlar (satır miktarı ve kilidiyle), ölçülen / onaylı toplam, sözleşme oranı."""
    s = db.getir("sozlesmeler", sozlesme_id)
    if not s:
        return None
    son_no = son_onayli_no(sozlesme_id)
    kalemler = []
    for k in s.get("kalemler") or []:
        m = kayit(sozlesme_id, k["uid"]) or {"sozlesme_id": sozlesme_id, "kalem_uid": k["uid"], "satirlar": [], "ihzarat": []}
        olculen = kalem_toplami(sozlesme_id, k["uid"], metraj=m)
        onayli = kalem_toplami(sozlesme_id, k["uid"], yalniz_onayli=True, metraj=m)
        sm = _D(k.get("sozlesme_miktari") or 0)
        kalemler.append({
            "uid": k["uid"], "poz_no": k.get("poz_no"), "tanim": k.get("tanim"), "birim": k.get("birim"), "fiyat_tipi": k.get("fiyat_tipi"),
            "grup": k.get("grup"), "sozlesme_miktari": float(sm), "metraj_id": m.get("id"), "satirlar": [
                {**r, "miktar": float(satir_miktari(r)), "kilitli": bool(son_no and (r.get("ilk_hakedis_no") or 1) <= son_no)}
                for r in m.get("satirlar") or []],
            "ihzarat": m.get("ihzarat") or [], "olculen": float(olculen), "onayli": float(onayli),
            "oran": float(olculen / sm) if sm else None})
    return {"sozlesme_id": sozlesme_id, "son_onayli_no": son_no, "yeni_satir_no": son_no + 1, "kalemler": kalemler}
