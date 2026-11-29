"""H5 / H9 — Hakediş yaşam döngüsü: yeni hakediş, metrajdan güncelle, gönder (sürüm R0, R1 …), işveren dönüşü (kalem kararları),
revizyona al, paraf (ara onay), onay (dondurma + değiştirilemez onay kaydı), geçmiş + sürüm farkı.

Durumlar: taslak → gönderildi → (işveren inceliyor) → düzeltme → gönderildi (R1) … → onaylı → faturalandı → ödendi.
Örnek Yapı klasör akışı: `…-GÖNDERİLEN` / `…-GELEN` / `…-GELEN (ONAYLI)`, dosya adında `.R1`.
Gönderimde hesap + satırlar `hakedis_surumleri`'ne (yalnız ekleme) dondurulur; işveren dönüşü de oraya yazılır.
Onayda `hakedis.hesapla` sonucu `hesap_kopya`'ya dondurulur; `onaylar` tablosuna (yalnız ekleme) sha256 + sözleşme / kural anlık görüntüsü
yazılır. Onaylı hakediş yalnız faturalandı → ödendi ilerler; başka alanı değişmez (409). Sonraki hakedişin “önceki”si bu saklı değerdir.
"""
import hashlib
import json
from datetime import date
from decimal import Decimal

from . import db, hakedis, kural, metraj, puantaj

ACIK_DURUMLAR = ("taslak", "gonderildi", "isveren_incelemede", "duzeltme")
DUZENLENIR = ("taslak", "duzeltme")  # satır / talep değişebilir; gönderilmiş hakediş önce “revizyona al”
ILERLEME = {"onayli": ("faturalandi",), "faturalandi": ("odendi",), "odendi": ()}
KARARLAR = ("kabul", "kismi", "red")


def _hakedisler(sozlesme_id):
    return sorted((h for h in db.liste("hakedisler") if h.get("sozlesme_id") == sozlesme_id), key=lambda h: h.get("no") or 0)


def _donem(sozlesme_id, tarih):
    ay = str(tarih)[:7]
    d = next((x for x in db.liste("donemler") if x.get("sozlesme_id") == sozlesme_id and x.get("kod") == ay), None)
    if d:
        return d
    y, m = map(int, ay.split("-"))
    son = (date(y + (m == 12), m % 12 + 1, 1) - date.resolution).isoformat()
    return db.kaydet("donemler", {"sozlesme_id": sozlesme_id, "kod": ay, "bas": f"{ay}-01", "bit": son, "durum": "acik"})


def _talepler(s, no, ay):
    satirlar = []
    for k in s.get("kalemler") or []:
        top = (puantaj.yevmiye_gunu(s["id"], k["uid"], ay) if k.get("fiyat_tipi") == "yevmiye"
               else metraj.kalem_toplami(s["id"], k["uid"], en_fazla_no=no))
        satirlar.append({"kalem_uid": k["uid"], "talep": {"toplam_miktar": float(top), "ihzarat": float(metraj.ihzarat(s["id"], k["uid"], no))}})
    return satirlar


def yeni(sozlesme_id, tarih=None, tur="ara"):
    """Sıradaki hakediş (taslak). Açık (onaylanmamış) hakediş varken yenisi açılmaz."""
    s = db.getir("sozlesmeler", sozlesme_id)
    if not s:
        raise LookupError("Sözleşme bulunamadı")
    if s.get("akis") == "aylik":
        raise PermissionError("Aylık akış: hakediş, metraj kaydedilince o ay için kendiliğinden oluşur (Metraj ekranı)")
    hk = _hakedisler(sozlesme_id)
    acik = [h for h in hk if h.get("durum") in ACIK_DURUMLAR]
    if acik:
        raise FileExistsError(f"{acik[0]['no']} nolu hakediş henüz onaylanmadı; önce onu tamamlayın")
    tarih = str(tarih or date.today().isoformat())[:10]
    no = max((h.get("no") or 0 for h in hk), default=0) + 1
    d = _donem(sozlesme_id, tarih)
    h = {"sozlesme_id": sozlesme_id, "donem_id": d["id"], "no": no, "tur": tur, "tarih": tarih, "surum": 1, "durum": "taslak",
         "satirlar": _talepler(s, no, d["kod"]), "hesap_kopya": None}
    if s.get("demo"):
        h["demo"] = True
    return db.kaydet("hakedisler", h)


def metrajdan_guncelle(h):
    if h.get("durum") not in ACIK_DURUMLAR:
        raise PermissionError(f"{h.get('no')} nolu hakediş onaylı; metrajdan güncellenemez")
    s = db.getir("sozlesmeler", h["sozlesme_id"])
    eski = {r["kalem_uid"]: r for r in h.get("satirlar") or []}
    yeni_ = []
    for r in _talepler(s, h["no"], hakedis.donem_ayi(h)):
        onay = (eski.get(r["kalem_uid"]) or {}).get("onay")
        yeni_.append({**r, **({"onay": onay} if onay else {})})
    return db.kaydet("hakedisler", {**h, "satirlar": yeni_})


def ozet(agac):
    return hashlib.sha256(json.dumps(agac, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def onayla(h, rol="", onaylayan="", not_="", belge_gerekce="", tarih=None):
    if h.get("durum") not in ACIK_DURUMLAR:
        raise PermissionError(f"{h.get('no')} nolu hakediş zaten {h.get('durum')}")
    from .takip import belge_engelleri
    engeller = belge_engelleri(h)
    if engeller and not (belge_gerekce or "").strip():
        raise PermissionError("Zorunlu belge eksik (onay engellenir): " + "; ".join(engeller) + " — belgeyi ekleyin ya da gerekçe yazarak onaylayın")
    onceki = hakedis.onceki_onayli(h)
    beklenen = (onceki or {}).get("no", 0) + 1
    if (h.get("no") or 0) != beklenen and any((x.get("no") or 0) < h["no"] and x.get("durum") in ACIK_DURUMLAR for x in _hakedisler(h["sozlesme_id"])):
        raise PermissionError("Önceki hakediş onaylanmadan bu onaylanamaz")
    agac = hakedis.hesapla({**h, "hesap_kopya": None, "durum": "taslak"})
    s = db.getir("sozlesmeler", h["sozlesme_id"])
    h = db.kaydet("hakedisler", {**h, "durum": "onayli", "hesap_kopya": agac, "onay_tarihi": str(tarih or date.today().isoformat())[:10]})
    db.ekle("onaylar", {"hakedis_id": h["id"], "sozlesme_id": h["sozlesme_id"], "no": h["no"], "surum": h.get("surum"),
                        "revizyon": h.get("revizyon", 0), "karar": "onay",
                        "rol": rol, "onaylayan": onaylayan, "not": not_, "sha256": ozet(agac),
                        **({"belge_istisnasi": {"eksikler": engeller, "gerekce": belge_gerekce}} if engeller else {}),
                        "sozlesme_kopya": {a: s.get(a) for a in ("no", "kalemler", "kural_ezme", "kesinti_ezme", "form", "karsi_taraf_id")},
                        "kural_kopya": {**kural.coz(s, h.get("tarih"), cozumle=False)}})
    return h


def kopyalari_tamamla():
    """Onaylı ama `hesap_kopya`'sı olmayan hakedişler (H5 öncesi kayıt / demo): sözleşme ve numara sırasıyla BİR KEZ hesaplanıp dondurulur.
    İdempotent: yalnız eksik olana yazar. Dönüş: tamamlanan sayısı."""
    n = 0
    for h in sorted(db.liste("hakedisler"), key=lambda x: (x.get("sozlesme_id") or 0, x.get("no") or 0)):
        if h.get("durum") in hakedis.ONAYLI and not h.get("hesap_kopya"):
            agac = hakedis.hesapla({**h, "durum": "taslak"})
            db.kaydet("hakedisler", {**h, "hesap_kopya": agac})
            n += 1
    return n


def guncelleme_hatasi(eski, yeni_):
    """Genel PUT için: onaylı hakediş yalnız faturalandı → ödendi ilerler; onay yalnız /onayla ile; açık durumlar arası geçiş yalnız
    gönder / işveren dönüşü / revizyon uçlarıyla; gönderilmiş hakedişin satırları değişmez (önce revizyona al)."""
    ed, yd = eski.get("durum"), yeni_.get("durum")
    if hakedis.aylik_mi(eski) or hakedis.aylik_mi(yeni_):  # aylık kayıt: onay kuralı yok; ay / numara tekil, akış değişmez
        if not (hakedis.aylik_mi(eski) and hakedis.aylik_mi(yeni_)) and eski.get("id"):
            return "Akış (aylık / onay) kayıt üzerinde değiştirilemez"
        if yd != "kayitli":
            return "Aylık hakediş durumu “kayıtlı”dır (gönder / onay adımı yok)"
        from .aylik import tekillik_hatasi
        return tekillik_hatasi(yeni_)
    if ed in ACIK_DURUMLAR and yd in ACIK_DURUMLAR and ed != yd and eski.get("id"):
        return "Durum yalnız “Gönder”, “İşveren dönüşü” ya da “Revizyona al” ile değişir"
    if ed in ("gonderildi", "isveren_incelemede") and (eski.get("satirlar") != yeni_.get("satirlar") or eski.get("tarih") != yeni_.get("tarih")):
        return f"{eski.get('no')} nolu hakediş işverene gönderildi (R{eski.get('revizyon', 0)}); değiştirmek için önce “Revizyona al”"
    if ed in hakedis.ONAYLI:
        farkli = {a for a in set(eski) | set(yeni_) if a not in ("durum", "guncelleme", "id") and eski.get(a) != yeni_.get(a)}
        if farkli:
            return f"{eski.get('no')} nolu hakediş onaylı; değiştirilemez ({', '.join(sorted(farkli)[:4])}). Düzeltme sonraki hakedişte yapılır."
        if yd != ed and yd not in ILERLEME.get(ed, ()):
            return f"Durum {ed} → {yd} olamaz"
    elif yd in hakedis.ONAYLI:
        return "Onay yalnız “Onayla” ile verilir (hesap dondurulur, onay kaydı yazılır)"
    return None


# ====================================================================== H9: sürüm, işveren dönüşü, paraf, geçmiş

def surumler(hakedis_id):
    return sorted((x for x in db.liste("hakedis_surumleri") if x.get("hakedis_id") == hakedis_id), key=lambda x: x["id"])


def belge_etiketi(h, revizyon):
    """Örnek Yapı dosya adı düzeni: `1 NOLU HAKEDİŞ` (R0) · `1 NOLU HAKEDİŞ.R1` … (kesin: `1 NOLU (KESİN) HAKEDİŞ`)."""
    return f"{h.get('no')} NOLU{' (KESİN)' if h.get('tur') == 'kesin' else ''} HAKEDİŞ{f'.R{revizyon}' if revizyon else ''}"


def _surum_ekle(h, tur, **ek):
    return db.ekle("hakedis_surumleri", {"hakedis_id": h["id"], "sozlesme_id": h["sozlesme_id"], "no": h.get("no"), "tur": tur, **ek})


def gonder(h, not_="", tarih=None):
    """İşverene gönder: hesap + satırlar dondurulur (sürüm R0, R1 …). Yalnız taslak ya da düzeltmeden."""
    if h.get("durum") not in DUZENLENIR:
        raise PermissionError(f"{h.get('no')} nolu hakediş {h.get('durum')}; gönderilemez")
    onceki_gonderim = [x for x in surumler(h["id"]) if x.get("tur") == "gonderim"]
    rev = len(onceki_gonderim)
    agac = hakedis.hesapla({**h, "hesap_kopya": None, "durum": "taslak"})
    _surum_ekle(h, "gonderim", revizyon=rev, belge=belge_etiketi(h, rev), tarih=str(tarih or date.today().isoformat())[:10],
                satirlar=h.get("satirlar") or [], hesap=agac, sha256=ozet(agac), not_=not_)
    return db.kaydet("hakedisler", {**h, "durum": "gonderildi", "revizyon": rev, "gonderim_tarihi": str(tarih or date.today().isoformat())[:10]})


def revize(h, not_=""):
    """Gönderilmiş hakedişi düzeltmeye al (işveren dönüşü beklenmeden)."""
    if h.get("durum") not in ("gonderildi", "isveren_incelemede"):
        raise PermissionError(f"{h.get('no')} nolu hakediş {h.get('durum')}; revizyona alınamaz")
    _surum_ekle(h, "revizyon", revizyon=h.get("revizyon", 0), not_=not_)
    return db.kaydet("hakedisler", {**h, "durum": "duzeltme"})


def isveren_donusu(h, kararlar, not_="", onayla_=False, rol="İşveren", onaylayan="", tarih=None, belge_gerekce=""):
    """İşverenin kalem kararları: {kalem_uid: {karar: kabul|kismi|red, toplam_miktar?, gerekce?}} → satır `onay` (miktarı talepten üstün).
    Hepsi kabul ve ek değişiklik yoksa durum işveren inceliyor; değilse düzeltme. `onayla_` → işveren notla onayladı: doğrudan onay."""
    if h.get("durum") not in ("gonderildi", "isveren_incelemede"):
        raise PermissionError(f"{h.get('no')} nolu hakediş {h.get('durum')}; işveren dönüşü yalnız gönderilmiş hakedişe girilir")
    if onayla_ and not (belge_gerekce or "").strip():  # HR41: yarım işlem kalmasın — engel varsa hiçbir şey yazılmadan dur
        from .takip import belge_engelleri
        engeller = belge_engelleri(h)
        if engeller:
            raise PermissionError("Zorunlu belge eksik (onay engellenir): " + "; ".join(engeller) + " — belgeyi ekleyin ya da gerekçe yazın")
    satirlar = [dict(r) for r in h.get("satirlar") or []]
    uidler = {r.get("kalem_uid") for r in satirlar}
    for uid, k in (kararlar or {}).items():
        if k.get("karar") not in KARARLAR:
            raise ValueError(f"{uid}: karar kabul / kismi / red olmalı")
        if uid not in uidler:
            satirlar.append({"kalem_uid": uid, "talep": {}})
        r = next(x for x in satirlar if x.get("kalem_uid") == uid)
        onay = {"karar": k["karar"], "gerekce": k.get("gerekce") or ""}
        if k["karar"] == "red":
            onay["toplam_miktar"] = 0 if k.get("toplam_miktar") in (None, "") else k["toplam_miktar"]
        elif k.get("toplam_miktar") not in (None, ""):
            onay["toplam_miktar"] = k["toplam_miktar"]
        if k["karar"] == "kabul" and "toplam_miktar" not in onay:
            if r.get("onay"):  # kabul = gönderilen hâl: önceki kısmi karardaki miktar kalır (talebe dönülmez)
                r["onay"] = {**r["onay"], "karar": "kabul", "gerekce": onay["gerekce"] or r["onay"].get("gerekce", "")}
        else:
            r["onay"] = onay
    degisti = any(k.get("karar") != "kabul" for k in (kararlar or {}).values())
    _surum_ekle(h, "isveren_donusu", revizyon=h.get("revizyon", 0), kararlar=kararlar or {}, not_=not_,
                tarih=str(tarih or date.today().isoformat())[:10])  # gelen belgenin tarihi
    h = db.kaydet("hakedisler", {**h, "satirlar": satirlar, "durum": "duzeltme" if degisti and not onayla_ else "isveren_incelemede"})
    if onayla_:
        h = onayla(h, rol=rol, onaylayan=onaylayan, not_=not_ or "İşveren kararlarıyla onaylandı", tarih=tarih, belge_gerekce=belge_gerekce)
    return h


def paraf(h, rol, onaylayan, not_=""):
    """Ara onay (paraf): hesap dondurulmaz; onay zincirinde kim, ne zaman, hangi hesabı gördü (sha256)."""
    if h.get("durum") not in ACIK_DURUMLAR:
        raise PermissionError(f"{h.get('no')} nolu hakediş {h.get('durum')}; paraf açık hakedişe atılır")
    if not (onaylayan or "").strip():
        raise ValueError("Paraf atan (ad / kod) gerekli")
    agac = hakedis.hesapla({**h, "hesap_kopya": None, "durum": "taslak"})
    return db.ekle("onaylar", {"hakedis_id": h["id"], "sozlesme_id": h["sozlesme_id"], "no": h.get("no"), "revizyon": h.get("revizyon", 0),
                               "karar": "paraf", "rol": rol, "onaylayan": onaylayan, "not": not_, "sha256": ozet(agac)})


def _kalem_toplamlari(agac):
    t = {}
    for p, x in (agac.get("paralar") or {}).items():
        for k in x.get("kalemler", []):
            if k["kod"] in ("A", "kesinti_toplami", "odenecek"):
                t[(p, k["kod"])] = Decimal(k["toplam"])
    return t


def surum_farki(eski, yeni_):
    """İki hesap ağacı arasındaki fark: kalem miktarı (kümülatif) ve para başına A / kesinti / ödenecek (kümülatif)."""
    kalem = []
    es = {r["uid"]: r for r in eski.get("satirlar") or []}
    for r in yeni_.get("satirlar") or []:
        e = es.get(r["uid"])
        a, b = Decimal((e or {}).get("miktar", {}).get("toplam") or 0), Decimal(r["miktar"]["toplam"])
        if a != b:
            kalem.append({"uid": r["uid"], "poz_no": r.get("poz_no"), "tanim": r.get("tanim"), "eski": str(a), "yeni": str(b), "fark": str(b - a)})
    te, ty = _kalem_toplamlari(eski), _kalem_toplamlari(yeni_)
    tutar = [{"para": p, "kod": kod, "eski": str(te.get((p, kod), 0)), "yeni": str(ty.get((p, kod), 0)),
              "fark": str(ty.get((p, kod), Decimal(0)) - te.get((p, kod), Decimal(0)))}
             for (p, kod) in sorted(set(te) | set(ty)) if te.get((p, kod)) != ty.get((p, kod))]
    return {"kalemler": kalem, "tutarlar": tutar}


def gecmis(h):
    """Hakedişin sürümleri (gönderim / işveren dönüşü / revizyon), onay + paraf kayıtları, denetim kayıtları ve ardışık gönderim farkları."""
    sr = surumler(h["id"])
    gonderimler = [x for x in sr if x.get("tur") == "gonderim"]
    farklar = [{"eski": a.get("belge"), "yeni": b.get("belge"), **surum_farki(a["hesap"], b["hesap"])}
               for a, b in zip(gonderimler, gonderimler[1:])]
    if gonderimler and h.get("durum") in DUZENLENIR:  # son gönderimden bu yana taslakta değişen
        guncel = hakedis.hesapla({**h, "hesap_kopya": None, "durum": "taslak"})
        f = surum_farki(gonderimler[-1]["hesap"], guncel)
        if f["kalemler"] or f["tutarlar"]:
            farklar.append({"eski": gonderimler[-1].get("belge"), "yeni": "taslak (gönderilmedi)", **f})
    return {"surumler": [{k: v for k, v in x.items() if k not in ("hesap", "satirlar")} for x in sr],
            "onaylar": [x for x in db.liste("onaylar") if x.get("hakedis_id") == h["id"]],
            "denetim": [x for x in db.liste("denetim") if x.get("tablo") == "hakedisler" and x.get("kayit_id") == h["id"]],
            "farklar": farklar}


def eksik_onay_kayitlari():
    """Göç 4 (HR18): onaylı olup `onaylar` kaydı olmayan hakediş (H9 öncesi / demo) için İŞARETLİ kayıt — kimin onayladığı bilinmez."""
    var = {x.get("hakedis_id") for x in db.liste("onaylar") if x.get("karar") == "onay"}
    n = 0
    for h in db.liste("hakedisler"):
        if h.get("durum") in hakedis.ONAYLI and h["id"] not in var and h.get("hesap_kopya"):
            db.ekle("onaylar", {"hakedis_id": h["id"], "sozlesme_id": h["sozlesme_id"], "no": h.get("no"), "karar": "onay",
                                "rol": "kayıt öncesi", "onaylayan": "—", "gecmis_kayit": True, "sha256": ozet(h["hesap_kopya"]),
                                "not": "Onay uygulama dışında / H9 öncesi verildi; kayıt göçle eklendi (kişi bilinmiyor)"})
            n += 1
    return n
