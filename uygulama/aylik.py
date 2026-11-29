"""R1–R2, R7 — Aylık yarı manuel akış (karar 2026-10-01): proje → sözleşme → ay. Metraj (ölçü satırları) ÜRETİMDİR; hakediş miktarı
Hakedişler ekranında ELLE girilir (`satirlar[{kalem_uid, bu_ay}]`, R7) — metraj kaydı hakediş açmaz, tutarı değiştirmez.

- Her sözleşme + ay için TEK aylık kayıt (`hakedisler`, `akis: "aylik"`, durum `kayitli`); “+ Yeni ay” ya da ilk kayıtta açılır.
- Hakediş numarası önerilir (sözleşmede en büyük + 1), elle değişir, sözleşme içinde tekildir; hesap sırası AY'dır.
- Ölçü satırı `ay` taşır; bir pozun bir ayı kaydedilirken yalnız o poz + ayın satırları değişir (başka ay / poz dokunulmaz).
- Gönder / paraf / onay / kesinleştirme yok; kayıt sonradan düzenlenir, sonraki aylar canlı hesaplanır (`hakedis.hesapla`).
Yazmalar `db.islem()` içinde (metraj + aylık kayıt birlikte ya da hiç). Hata: LookupError → 404, PermissionError / FileExistsError → 409,
ValueError → 400 (main.py çevirir).
"""
import re
import uuid

from . import db, hakedis, ilerleme, sema

AY = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
TURETILEN = ("miktar", "kilitli")


def ay_dogrula(ay):
    if not AY.match(str(ay or "")):
        raise ValueError(f"Ay YYYY-AA biçiminde olmalı: {ay}")
    return ay


def sozlesme(sid):
    s = db.getir("sozlesmeler", sid)
    if not s:
        raise LookupError("Sözleşme bulunamadı")
    if s.get("akis") != "aylik":
        raise PermissionError("Bu sözleşme onay akışında (Gelişmiş → Onay akışı); aylık giriş yapılamaz")
    return s


def kalem(s, uid):
    k = next((k for k in s.get("kalemler") or [] if k.get("uid") == uid), None)
    if not k:
        raise LookupError("Poz bu sözleşmede yok")
    return k


def kayit(sid, ay):
    return next((h for h in hakedis.aylik_kayitlar(sid) if h.get("ay") == ay), None)


def oneri_no(sid):
    return max((h.get("no") or 0 for h in db.liste("hakedisler") if h.get("sozlesme_id") == sid), default=0) + 1


def tekillik_hatasi(h):
    """Aynı sözleşmede aynı ay ya da aynı numara başka kayıtta varsa metin."""
    for x in db.liste("hakedisler"):
        if x.get("sozlesme_id") != h.get("sozlesme_id") or x.get("id") == h.get("id"):
            continue
        if hakedis.aylik_mi(x) and hakedis.aylik_mi(h) and x.get("ay") == h.get("ay"):
            return f"{h.get('ay')} için aylık hakediş zaten var ({x.get('no')} nolu)"
        if (x.get("no") or 0) == (h.get("no") or 0):
            return f"{h.get('no')} numarası bu sözleşmede kullanılıyor ({hakedis.donem_ayi(x)})"
    return None


def _yeni_kayit(s, ay):
    h = {"sozlesme_id": s["id"], "akis": "aylik", "ay": ay, "no": oneri_no(s["id"]), "tarih": hakedis.ay_sonu(ay), "tur": "ara",
         "durum": "kayitli", "not": "", "ek_kesintiler": [], "satirlar": [], "miktar_kaynagi": "elle"}
    if s.get("demo"):
        h["demo"] = True
    return db.kaydet("hakedisler", h)


def kayit_al_ya_da_ac(s, ay):
    return kayit(s["id"], ay) or _yeni_kayit(s, ay)


def metraj_kaydet(sid, ay, uid, satirlar):
    """Bir pozun bir ayının ÜRETİM ölçü satırlarını yazar (o ayın eski satırlarının yerine). Hakediş açmaz / değiştirmez (R7). Dönüş: ay özeti."""
    ay_dogrula(ay)
    s = sozlesme(sid)
    kalem(s, uid)
    with db.islem():
        from . import metraj
        eski = metraj.kayit(sid, uid)
        diger = [r for r in (eski or {}).get("satirlar") or [] if (r.get("ay") or "") != ay]
        yeni_satirlar = [{**{a: v for a, v in r.items() if a not in TURETILEN}, "ay": ay} for r in satirlar or []]
        yeni = {**(eski or {}), "sozlesme_id": sid, "kalem_uid": uid, "satirlar": diger + yeni_satirlar,
                "ihzarat": (eski or {}).get("ihzarat") or []}
        if s.get("demo"):
            yeni["demo"] = True
        hatalar = sema.dogrula("metrajlar", yeni)
        if hatalar:
            raise ValueError("; ".join(hatalar))
        db.kaydet("metrajlar", yeni)
    return ozet(sid, ay)


def _miktarlari_uygula(s, h, miktarlar):
    """`miktarlar {kalem_uid: bu ay | None}` → kayıt satırları (verilmeyen poz dokunulmaz; None / "" → miktar silinir; diğer alanlar korunur)."""
    uidler = {k["uid"] for k in s.get("kalemler") or []}
    yok = [u for u in miktarlar if u not in uidler]
    if yok:
        raise ValueError(f"Poz bu sözleşmede yok: {', '.join(yok)}")
    satirlar = {r.get("kalem_uid"): dict(r) for r in h.get("satirlar") or []}
    for uid, v in miktarlar.items():
        r = satirlar.setdefault(uid, {"kalem_uid": uid})
        if v in (None, ""):
            r.pop("bu_ay", None)
        else:
            r["bu_ay"] = float(v)
    sira = [k["uid"] for k in s.get("kalemler") or []]
    return sorted((r for r in satirlar.values() if set(r) - {"kalem_uid"}), key=lambda r: sira.index(r["kalem_uid"]) if r["kalem_uid"] in sira else 10 ** 6)


def _bilgileri_uygula(s, h, veri):
    yeni = dict(h)
    if veri.get("no") not in (None, ""):
        yeni["no"] = int(veri["no"])
    for a in ("tarih", "not"):
        if a in veri:
            yeni[a] = veri[a]
    if "ek_kesintiler" in veri:
        yeni["ek_kesintiler"] = [{"uid": x.get("uid") or uuid.uuid4().hex[:10], "aciklama": x.get("aciklama") or "", "para": x.get("para") or "TL",
                                  "tutar": x.get("tutar")} for x in veri.get("ek_kesintiler") or []]
    if "miktarlar" in veri:
        yeni["satirlar"] = _miktarlari_uygula(s, h, veri.get("miktarlar") or {})
        yeni["miktar_kaynagi"] = "elle"
    return yeni


def hakedis_kaydet(sid, ay, veri):
    """No / tarih / not / aya özel kesintiler / `miktarlar {uid: bu ay}` tek işlemde. Kayıt yoksa açılır."""
    ay_dogrula(ay)
    s = sozlesme(sid)
    with db.islem():
        yeni = _bilgileri_uygula(s, kayit_al_ya_da_ac(s, ay), veri)
        hata = tekillik_hatasi(yeni)
        if hata:
            raise FileExistsError(hata)
        hatalar = sema.dogrula("hakedisler", yeni)
        if hatalar:
            raise ValueError("; ".join(hatalar))
        db.kaydet("hakedisler", yeni)
    return ozet(sid, ay)


bilgiler_kaydet = hakedis_kaydet  # eski ad (R2 API)


def hakedis_ac(sid, ay):
    """“+ Yeni ay”: o ayın boş aylık kaydını açar (varsa olanı döner)."""
    ay_dogrula(ay)
    s = sozlesme(sid)
    with db.islem():
        kayit_al_ya_da_ac(s, ay)
    return ozet(sid, ay)


def hakedis_onizle(sid, ay, veri):
    """Kaydedilmemiş hakediş taslağıyla (miktar, kesinti, no …) ay görünümü — hiçbir şey yazılmaz."""
    ay_dogrula(ay)
    s = sozlesme(sid)
    with db.onbellek():
        h = kayit(sid, ay) or {**sanal(s, ay), "id": -1}
        yeni = _bilgileri_uygula(s, h, veri)
        liste = [yeni if x.get("id") == h["id"] else x for x in db.liste("hakedisler")]
        if h["id"] == -1:
            liste.append(yeni)
        db.onbellek_ez("hakedisler", liste)
        return {**ozet(sid, ay), "kaydedilmemis": True}


def hakedis_sil(sid, ay):
    """Aylık kaydı siler (denetim kalır; sonraki aylar canlı yeniden hesaplanır). Faturası / ödemesi varsa 409."""
    ay_dogrula(ay)
    sozlesme(sid)
    h = kayit(sid, ay)
    if not h:
        raise LookupError("Bu ay için hakediş yok")
    from . import fatura
    if fatura.mevcut(h["id"]) or any(e.get("hakedis_id") == h["id"] for o in db.liste("odemeler") for e in o.get("eslesme") or []):
        raise PermissionError("Faturası / ödemesi kaydedilmiş hakediş silinemez — miktarları düzeltin (fark faturada görünür)")
    with db.islem():
        db.sil("hakedisler", h["id"])
    return {"silindi": h["id"]}


def sanal(s, ay):
    """Henüz kaydı olmayan ay için kaydedilmemiş görünüm (hesap için)."""
    return {"sozlesme_id": s["id"], "akis": "aylik", "ay": ay, "no": oneri_no(s["id"]), "tarih": hakedis.ay_sonu(ay), "tur": "ara",
            "durum": "kayitli", "not": "", "ek_kesintiler": [], "satirlar": [], "sanal": True, "miktar_kaynagi": "elle"}


def ozet(sid, ay):
    """Ay görünümü: kayıt (yoksa sanal), hesap ağacı, poz durumu (sözleşme / önceki / bu ay / birikmiş / kalan / aşım)."""
    ay_dogrula(ay)
    with db.onbellek():
        s = sozlesme(sid)
        h = kayit(sid, ay) or sanal(s, ay)
        if h.get("id") == -1:  # önizlemede açılmamış ay
            h = {**h, "sanal": True}
        agac = hakedis.hesapla(h)
        pozlar = ilerleme.poz_durumu(s, ay)
        from . import metraj
        olcu = {}
        for k in s.get("kalemler") or []:  # bu ayın ölçü satırları (+ sunucuda hesaplanan satır miktarı)
            satirlar = [{**r, "miktar": float(metraj.satir_miktari(r))} for r in (metraj.kayit(sid, k["uid"]) or {}).get("satirlar") or []
                        if (r.get("ay") or "") == ay]
            if satirlar:
                olcu[k["uid"]] = satirlar
        from . import fatura
        faturalar = [{"no": f.get("no"), "para": f.get("para"), "tarih": f.get("tarih"), "matrah": f.get("matrah")}
                     for f in fatura.mevcut(h["id"])] if h.get("id") else []
        return {"kayit": h, "agac": agac, "pozlar": pozlar, "toplam": ilerleme.toplamlar(pozlar), "olcu": olcu,
                "faturalar": faturalar, "fatura_farklari": fatura.farklar(h) if faturalar else []}


def aylar(sid):
    """Sözleşmenin aylık kayıtları (ay sırası) + para başına imalat / ödenecek (bu ay)."""
    s = sozlesme(sid)
    return {"sozlesme_id": sid, "oneri_no": oneri_no(sid), "aylar": [x for x in ilerleme.aylik_seri(s, "9999-12") if x.get("hakedis_id")]}


def gecis():
    """Göç 5 (idempotent): sözleşmeye `akis` (onaylı / gönderilmiş hakedişi olan ya da demo → "onay", diğerleri → "aylik"), kaleme
    `ilk_miktar` (= güncel, `kapsam_kaynagi: "gecis"` — gerçek başlangıç bilinmiyor). Aylık sözleşmenin eski taslak hakedişi aylık kayda,
    metraj satırı `ilk_hakedis_no` → o hakedişin ayı. Ayı belirlenemeyen dönüştürülmez (`uyarlama_raporu`). Dönüş: değişen kayıt sayısı."""
    n = 0
    hk = db.liste("hakedisler")
    for s in db.liste("sozlesmeler"):
        yeni = dict(s)
        if not s.get("akis"):
            oncu = any(h.get("sozlesme_id") == s["id"] and h.get("durum") not in ("taslak", "kayitli") for h in hk)
            yeni["akis"] = "onay" if (s.get("demo") or oncu) else "aylik"
        kalemler = []
        for k in s.get("kalemler") or []:
            if k.get("ilk_miktar") is None:
                k = {**k, "ilk_miktar": k.get("sozlesme_miktari"), "kapsam_kaynagi": "gecis"}
            kalemler.append(k)
        yeni["kalemler"] = kalemler
        if yeni != s:
            db.kaydet("sozlesmeler", yeni)
            n += 1
        if yeni["akis"] != "aylik":
            continue
        no_ay = {}
        for h in sorted((h for h in hk if h.get("sozlesme_id") == s["id"]), key=lambda h: h.get("no") or 0):
            if hakedis.aylik_mi(h):
                no_ay[h.get("no")] = h.get("ay")
                continue
            ay = hakedis.donem_ayi(h)
            if not AY.match(ay or "") or any(x.get("ay") == ay for x in hk if x.get("sozlesme_id") == s["id"] and hakedis.aylik_mi(x)):
                continue
            h2 = {**h, "akis": "aylik", "ay": ay, "durum": "kayitli", "ek_kesintiler": h.get("ek_kesintiler") or []}
            db.kaydet("hakedisler", h2)
            hk = [h2 if x.get("id") == h2["id"] else x for x in hk]
            no_ay[h.get("no")] = ay
            n += 1
        for m in db.liste("metrajlar"):
            if m.get("sozlesme_id") != s["id"]:
                continue
            satirlar = [({**r, "ay": no_ay[r.get("ilk_hakedis_no") or 1]} if not r.get("ay") and no_ay.get(r.get("ilk_hakedis_no") or 1) else r)
                        for r in m.get("satirlar") or []]
            if satirlar != m.get("satirlar"):
                db.kaydet("metrajlar", {**m, "satirlar": satirlar})
                n += 1
    return n


def miktar_gecisi():
    """Göç 6 (R7, idempotent): `miktar_kaynagi` olmayan aylık kayda, R1 kuralıyla (miktar = ölçü satırları / puantaj, onay akışından geçişte
    saklı taban + ay taşıyan satırlar) hesaplanan bu ay miktarı ELLE değer olarak yazılır → bütün ağaçlar kuruşu kuruşuna aynı kalır.
    Dönüş: değişen kayıt sayısı."""
    from decimal import Decimal
    from . import metraj, puantaj
    n = 0
    for s in db.liste("sozlesmeler"):
        if s.get("akis") != "aylik":
            continue
        kayitlar = hakedis.aylik_kayitlar(s["id"])
        if not any(not h.get("miktar_kaynagi") for h in kayitlar):
            continue
        taban = hakedis._gecis_agaci(s["id"])

        def eski(k, ay):
            if k.get("fiyat_tipi") == "yevmiye":
                return puantaj.yevmiye_gunu(s["id"], k["uid"], ay)
            if taban:
                ts = next((r for r in taban.get("satirlar") or [] if r.get("uid") == k["uid"]), {})
                return hakedis.D((ts.get("miktar") or {}).get("toplam")) + metraj.kalem_toplami(s["id"], k["uid"], en_fazla_ay=ay, yalniz_ayli=True)
            return metraj.kalem_toplami(s["id"], k["uid"], en_fazla_ay=ay)
        onceki = {k["uid"]: hakedis.D((next((r for r in (taban or {}).get("satirlar") or [] if r.get("uid") == k["uid"]), {}).get("miktar") or {})
                                      .get("toplam")) for k in s.get("kalemler") or []}
        for h in kayitlar:
            simdi = {k["uid"]: eski(k, h.get("ay")) for k in s.get("kalemler") or []}
            if not h.get("miktar_kaynagi"):
                bu = {u: v - onceki.get(u, Decimal(0)) for u, v in simdi.items()}
                satirlar = {r.get("kalem_uid"): dict(r) for r in h.get("satirlar") or []}
                for u, v in bu.items():
                    if v:
                        satirlar.setdefault(u, {"kalem_uid": u})["bu_ay"] = float(v)
                db.kaydet("hakedisler", {**h, "satirlar": list(satirlar.values()), "miktar_kaynagi": "gecis_metraj"})
                n += 1
            onceki = simdi
    return n


def uyarlama_raporu():
    """Aylık sözleşmelerde ayı belirlenemeyen eski kayıtlar (otomatik dönüştürülmez; “geçiş” olarak önceki aylara sayılır)."""
    sorunlar = []
    for s in db.liste("sozlesmeler"):
        if s.get("akis") != "aylik":
            continue
        for h in db.liste("hakedisler"):
            if h.get("sozlesme_id") == s["id"] and not hakedis.aylik_mi(h):
                sorunlar.append({"sozlesme": s.get("no"), "tur": "hakedis", "no": h.get("no"), "durum": h.get("durum"),
                                 "neden": "aylık kayda dönüştürülemedi (aynı ay dolu ya da ay bilinmiyor)"})
        for m in db.liste("metrajlar"):
            if m.get("sozlesme_id") == s["id"]:
                ays = [r for r in m.get("satirlar") or [] if not r.get("ay")]
                if ays:
                    sorunlar.append({"sozlesme": s.get("no"), "tur": "metraj", "kalem_uid": m.get("kalem_uid"), "satir": len(ays),
                                     "neden": "ayı olmayan ölçü satırı — ilk aydan önceki “geçiş” miktarı sayılır"})
    return sorunlar


# ====================================================================== R2: önizleme, kopya, yeni fiyatlı poz, sade oranlar, kartlar, geçmiş
def onizle(sid, ay, uid, satirlar):
    """Kaydedilmemiş ölçü satırlarıyla ay görünümü (hiçbir şey yazılmaz): okuma önbelleğindeki metraj kaydı geçici olarak değiştirilir."""
    ay_dogrula(ay)
    s = sozlesme(sid)
    kalem(s, uid)
    with db.onbellek():
        metrajlar = list(db.liste("metrajlar"))
        eski = next((m for m in metrajlar if m.get("sozlesme_id") == sid and m.get("kalem_uid") == uid), None)
        yeni = {**(eski or {"id": -1, "sozlesme_id": sid, "kalem_uid": uid, "ihzarat": []}),
                "satirlar": [r for r in (eski or {}).get("satirlar") or [] if (r.get("ay") or "") != ay]
                + [{**{a: v for a, v in r.items() if a not in TURETILEN}, "ay": ay} for r in satirlar or []]}
        metrajlar = [yeni if m is eski else m for m in metrajlar] + ([] if eski else [yeni])
        db.onbellek_ez("metrajlar", metrajlar)
        return {**ozet(sid, ay), "kaydedilmemis": True}


def _eslesik(a, b):
    """İki kalem eşlemeyle bağlı mı (taşeron kalemi `esleme` → idari kalem; iki yönde de bakılır)."""
    (sa, ka), (sb, kb) = a, b
    return (any(e.get("sozlesme_id") == sb["id"] and e.get("kalem_uid") == kb["uid"] for e in ka.get("esleme") or [])
            or any(e.get("sozlesme_id") == sa["id"] and e.get("kalem_uid") == ka["uid"] for e in kb.get("esleme") or []))


def kopyala(sid, ay, hedef_uid, kaynak_sid, kaynak_uid, satir_uidleri=None, kaynak_ay=None, onizleme=False):
    """Eşlenmiş pozlar arasında ölçü satırı kopyası (idari ↔ taşeron): hedefte YENİ uid + `kopya_kaynagi`; daha önce kopyalanan satır
    atlanır; hedefin mevcut satırlarına dokunulmaz; kaynak sonradan değişirse hedef değişmez. `onizleme` → yazmadan liste."""
    from . import metraj
    ay_dogrula(ay)
    s = sozlesme(sid)
    hk = kalem(s, hedef_uid)
    ks = db.getir("sozlesmeler", kaynak_sid)
    if not ks:
        raise LookupError("Kaynak sözleşme bulunamadı")
    kk = kalem(ks, kaynak_uid)
    if ks.get("proje_id") != s.get("proje_id"):
        raise ValueError("Kopya yalnız aynı projenin sözleşmeleri arasında")
    if not _eslesik((s, hk), (ks, kk)):
        raise ValueError("Pozlar eşlenmemiş (taşeron pozunun “eşleme”si idari pozu göstermeli)")
    kaynak = [r for r in (metraj.kayit(kaynak_sid, kaynak_uid) or {}).get("satirlar") or []
              if (r.get("ay") or "") == (kaynak_ay or ay) and (not satir_uidleri or r.get("uid") in satir_uidleri)]
    hedef_tum = (metraj.kayit(sid, hedef_uid) or {}).get("satirlar") or []
    mevcut = [r for r in hedef_tum if (r.get("ay") or "") == ay]
    alinmis = {(x.get("kopya_kaynagi") or {}).get("satir_uid") for x in hedef_tum}
    eklenecek, atlanan = [], []
    for r in kaynak:
        if r.get("uid") in alinmis:
            atlanan.append(r.get("uid"))
            continue
        eklenecek.append({**{a: v for a, v in r.items() if a not in TURETILEN + ("uid", "ay", "kopya_kaynagi", "ilk_hakedis_no", "katman")},
                          "uid": uuid.uuid4().hex[:12], "kopya_kaynagi": {"sozlesme_id": kaynak_sid, "kalem_uid": kaynak_uid, "satir_uid": r.get("uid")}})
    uyari = [f"Birim farklı: kaynak {kk.get('birim')}, hedef {hk.get('birim')}"] if kk.get("birim") != hk.get("birim") else []
    if onizleme:
        return {"eklenecek": [{**r, "miktar": float(metraj.satir_miktari(r))} for r in eklenecek], "atlanan": atlanan, "uyarilar": uyari}
    return {**metraj_kaydet(sid, ay, hedef_uid, mevcut + eklenecek), "eklenen": len(eklenecek), "atlanan": atlanan, "uyarilar": uyari}


def yeni_fiyat_onerisi(sid, uid, ay=None):
    s = sozlesme(sid)
    k = kalem(s, uid)
    pz = next(r for r in ilerleme.poz_durumu(s, ay or "9999-12") if r["uid"] == uid)
    return {"uid": uid, "poz_no": k.get("poz_no"), "guncel": pz["miktar"]["guncel"], "yapilan": pz["miktar"]["yapilan"], "kalan": pz["miktar"]["kalan"]}


def yeni_fiyatli_poz(sid, eski_uid, aktarilan, yeni, ay=None, aciklama=""):
    """Fiyat değişikliği = yeni poz (karar): eski pozun güncel kapsamı `aktarilan` kadar azalır, yeni poz aynı miktarla yeni fiyattan açılır;
    geçmiş ölçü satırları eski pozda kalır. Yeni pozun başlangıç kapsamı 0 (`kapsam_kaynagi: aktarim`) → bütçe çift sayılmaz. Tek işlem."""
    from datetime import date
    from decimal import Decimal
    from . import sozlesme as sz
    s = sozlesme(sid)
    if sz.bagli_mi(s):
        raise PermissionError("Bağlı taşeronun pozları idari sözleşmeden gelir — yeni fiyatlı poz idari sözleşmede açılır")
    e = kalem(s, eski_uid)
    a = Decimal(str(aktarilan or 0))
    guncel = Decimal(str(e.get("sozlesme_miktari") or 0))
    if a <= 0 or a > guncel:
        raise ValueError(f"Aktarılacak miktar 0'dan büyük, güncel kapsamdan ({guncel}) büyük olmamalı")
    if not (yeni or {}).get("bilesenler"):
        raise ValueError("Yeni pozun birim fiyatı gerekli")
    bugun = date.today().isoformat()
    ay = ay or bugun[:7]
    yeni_uid = uuid.uuid4().hex[:10]
    kalemler = []
    for k in s.get("kalemler") or []:
        if k["uid"] != eski_uid:
            kalemler.append(k)
            continue
        kalemler.append({**k, "ilk_miktar": k.get("ilk_miktar", k.get("sozlesme_miktari")), "sozlesme_miktari": float(guncel - a),
                         "kapsam_gecmisi": list(k.get("kapsam_gecmisi") or []) + [{"tarih": bugun, "ay": ay, "eski": float(guncel), "yeni": float(guncel - a),
                                                                                   "neden": "yeni_fiyatli_poz", "hedef_uid": yeni_uid, "aciklama": aciklama}]})
        kalemler.append({"uid": yeni_uid, "poz_no": yeni.get("poz_no") or f"{e.get('poz_no')}-Y", "tanim": yeni.get("tanim") or e.get("tanim"),
                         "birim": e.get("birim"), "fiyat_tipi": e.get("fiyat_tipi"), "grup": e.get("grup"), "sozlesme_miktari": float(a),
                         "ilk_miktar": 0, "kapsam_kaynagi": "aktarim", "onceki_poz_uid": eski_uid, "bilesenler": yeni["bilesenler"],
                         "esleme": e.get("esleme") or [],
                         "kapsam_gecmisi": [{"tarih": bugun, "ay": ay, "eski": 0, "yeni": float(a), "neden": "yeni_fiyatli_poz",
                                             "kaynak_uid": eski_uid, "aciklama": aciklama}]})
    s2 = {**s, "kalemler": kalemler}
    hatalar = sema.dogrula("sozlesmeler", s2)
    if hatalar:
        raise ValueError("; ".join(hatalar))
    s2["bedel"] = sz.bedel(s2)
    with db.islem():
        sonuc = db.kaydet("sozlesmeler", s2)
        sz.bagli_taseronlari_esitle(sid)  # R10: bağlı taşeronlara yeni poz (fiyatsız) ve yeni kapsam
        return sonuc


def poz_aktar(hedef_sid, kaynak_sid, kaynak_uid, miktar, ay=None, aciklama="", bilesenler=None):
    """R11 “Pozu aktar” (karar 2026-10-01): kaynak sözleşmenin pozunun bir kısmı aynı projede AYNI YÖNDEKİ başka sözleşmeye geçer — kaynak
    BÖLÜNÜR (güncel kapsam aktarılan kadar azalır; toplam aynı, iş iki kez sayılmaz). İki kalem aynı `ortak_poz` anahtarını taşır (Proje
    Takibi tek satır + paylar). Kaynağın hakedişe girmiş miktarı aktarılamaz (aktarılan ≤ kalan). Kaynak kullanılmamışsa kurulum bölmesi
    (`ilk_miktar` de bölünür), kullanılmışsa kapsam geçmişi + hedefte `ilk_miktar` 0 (bütçe çift sayılmaz). Bağlı taşeronlar idariden eşitlenir.
    Yeni kalemin fiyatı `bilesenler` (verilmezse kaynağınki). Tek işlem."""
    from datetime import date
    from decimal import Decimal
    from . import sozlesme as sz
    h, k_s = sozlesme(hedef_sid), sozlesme(kaynak_sid)
    if hedef_sid == kaynak_sid:
        raise ValueError("Kaynak ve hedef aynı sözleşme")
    if h.get("proje_id") != k_s.get("proje_id") or h.get("yon") != k_s.get("yon"):
        raise ValueError("Poz yalnız aynı projede aynı yöndeki (idari ↔ idari, taşeron ↔ taşeron) sözleşmeler arasında aktarılır")
    if sz.bagli_mi(h) or sz.bagli_mi(k_s):
        raise PermissionError("İdariye bağlı taşeronun pozları idariden gelir — aktarım idari sözleşmeler arasında yapılır")
    kk = kalem(k_s, kaynak_uid)
    a = Decimal(str(miktar or 0))
    oneri = yeni_fiyat_onerisi(kaynak_sid, kaynak_uid, ay)
    guncel, kalan = Decimal(oneri["guncel"]), Decimal(oneri["kalan"])
    if a <= 0 or a > kalan:
        raise ValueError(f"Aktarılacak miktar 0'dan büyük ve kaynağın kalanından ({kalan}) büyük olmamalı")
    bugun = date.today().isoformat()
    ay = ay or bugun[:7]
    ortak = kk.get("ortak_poz") or f"op-{uuid.uuid4().hex[:8]}"
    kullanildi = kaynak_uid in sz.kalem_kullanimi(kaynak_sid, eslemesiz=True)
    yeni_kaynak = []
    for k in k_s.get("kalemler") or []:
        if k["uid"] != kaynak_uid:
            yeni_kaynak.append(k)
            continue
        k2 = {**k, "ortak_poz": ortak, "sozlesme_miktari": float(guncel - a)}
        if kullanildi:
            k2["ilk_miktar"] = k.get("ilk_miktar", k.get("sozlesme_miktari"))
            k2["kapsam_gecmisi"] = list(k.get("kapsam_gecmisi") or []) + [{"tarih": bugun, "ay": ay, "eski": float(guncel), "yeni": float(guncel - a),
                                                                         "neden": "pay_aktarimi", "hedef_sozlesme_id": hedef_sid, "aciklama": aciklama}]
        else:
            k2["ilk_miktar"] = float(guncel - a)
        yeni_kaynak.append(k2)
    yeni_uid = uuid.uuid4().hex[:10]
    hk = {"uid": yeni_uid, "poz_no": kk.get("poz_no"), "tanim": kk.get("tanim"), "birim": kk.get("birim"), "grup": kk.get("grup") or "sozlesme",
          "fiyat_tipi": kk.get("fiyat_tipi") or "birim", "sozlesme_miktari": float(a), "ilk_miktar": 0 if kullanildi else float(a),
          "kapsam_kaynagi": "pay_aktarimi", "ortak_poz": ortak, "bilesenler": bilesenler or [dict(b) for b in kk.get("bilesenler") or []],
          "kapsam_gecmisi": [{"tarih": bugun, "ay": ay, "eski": 0, "yeni": float(a), "neden": "pay_aktarimi", "kaynak_sozlesme_id": kaynak_sid,
                              "kaynak_uid": kaynak_uid, "aciklama": aciklama}]}
    s_kaynak = {**k_s, "kalemler": yeni_kaynak}
    s_hedef = {**h, "kalemler": list(h.get("kalemler") or []) + [hk]}
    for s2 in (s_kaynak, s_hedef):
        hatalar = sema.dogrula("sozlesmeler", s2)
        if hatalar:
            raise ValueError("; ".join(hatalar))
        s2["bedel"] = sz.bedel(s2)
    with db.islem():
        db.kaydet("sozlesmeler", s_kaynak)
        sonuc = db.kaydet("sozlesmeler", s_hedef)
        for sid in (kaynak_sid, hedef_sid):
            sz.bagli_taseronlari_esitle(sid)
    return sonuc


TEMINAT_KODLARI = ("nakit_teminat", "teminat", "kesin_teminat")
NAKIT_TEMINAT_KODLARI = ("nakit_teminat", "teminat")  # R7: kesin ve nakit teminat ayrı satır
KESIN_TEMINAT_KODLARI = ("kesin_teminat",)
VARSAYILAN_KESINTI = {
    "nakit_teminat": {"kod": "nakit_teminat", "ad": "Nakit teminat", "tip": "yuzde", "matrah": "kdv_haric", "iade_edilebilir": True,
                      "iade_tetik": "gecici_kabul", "sira": 30},
    "kesin_teminat": {"kod": "kesin_teminat", "ad": "Kesin teminat kesintisi", "tip": "yuzde", "matrah": "kdv_haric", "iade_edilebilir": True,
                      "iade_tetik": "kesin_kabul", "sira": 35},
}


def _kod_bul(kesintiler, kodlar):
    return next((k for k in kesintiler if k["kod"] in kodlar), None)


def sade_oranlar(sid, ay=None):
    """Sözleşme Koşulları kartı: o aydaki KDV, KDV konumu, tevkifat, teminat, avans mahsup oranı + diğer yüzde kesintiler; avans / teminat
    durumu; oran dönemleri. Değerler kural setinden çözülür (oran koda gömülü değil)."""
    from decimal import Decimal
    from . import kural, vergi
    s = db.getir("sozlesmeler", sid)
    if not s:
        raise LookupError("Sözleşme bulunamadı")
    if not ay:  # ay verilmezse BUGÜN geçerli oranlar (oran dönemleri dahil); sözleşme tarihi değil
        from datetime import date
        ay = max(date.today().isoformat()[:7], (s.get("tarih") or "")[:7])
    tarih = hakedis.ay_sonu(ay)
    ks = kural.coz(s, tarih)
    deg, kes = ks["degerler"], ks["kesintiler"]

    def oran(k):
        if not k:
            return None
        if k.get("oran") is not None:
            return str(k["oran"])
        if k.get("param"):
            try:
                return str(vergi.deger(k["param"], tarih))
            except KeyError:
                return None
        return None
    tev, av = _kod_bul(kes, ("tevkifat",)), _kod_bul(kes, ("avans",))
    nakit, kesin = _kod_bul(kes, NAKIT_TEMINAT_KODLARI), _kod_bul(kes, KESIN_TEMINAT_KODLARI)
    tem = nakit or kesin  # eski alan (kart / takip uyumu)
    diger = [{"kod": k["kod"], "ad": k.get("ad") or k["kod"], "tip": k.get("tip"), "oran": oran(k), "ozel": bool(k.get("ozel"))} for k in kes
             if k not in (tev, nakit, kesin, av) and k.get("tip") in ("yuzde", "damga_sozlesme")]
    kayitlar = [x for x in hakedis.aylik_kayitlar(sid) if not ay or (x.get("ay") or "") <= ay] if s.get("akis") == "aylik" else []
    agac = hakedis.hesapla(kayitlar[-1]) if kayitlar else None
    durumlar = {}
    paralar = set((s.get("bedel") or {}).keys()) | {a.get("para") or "TL" for a in db.liste("avanslar") if a.get("sozlesme_id") == sid}
    for p in sorted(paralar):
        verilen = hakedis.avans_toplami(sid, p, hakedis.ay_sonu(ay) if ay else None)
        kal = ((agac or {}).get("paralar") or {}).get(p, {}).get("kalemler", [])
        mahsup = Decimal(next((k["toplam"] for k in kal if k.get("tip") == "avans_mahsup"), 0))
        teminat = sum((Decimal(k["toplam"]) for k in kal if k["kod"] in {x["kod"] for x in (nakit, kesin) if x}), Decimal(0))
        if verilen or mahsup or teminat:
            durumlar[p] = {"verilen": str(verilen), "mahsup": str(mahsup), "kalan": str(verilen - mahsup), "teminat": str(teminat)}
    return {"ay": ay, "kdv": str(deg.get("kdv")) if deg.get("kdv") is not None else None, "kdv_konumu": deg.get("kdv_konumu") or "brut",
            "tevkifat": oran(tev), "teminat": {"kod": tem["kod"], "oran": oran(tem)} if tem else None,
            "nakit_teminat": {"kod": nakit["kod"], "ad": nakit.get("ad"), "oran": oran(nakit)} if nakit else None,
            "kesin_teminat": {"kod": kesin["kod"], "ad": kesin.get("ad"), "oran": oran(kesin)} if kesin else None, "avans": oran(av), "diger": diger,
            "avans_durumu": durumlar, "donemler": s.get("oran_donemleri") or [], "kaynak": ks["kaynak"]}


def oran_degistir(sid, ay, alanlar, aciklama=""):
    """Sade oran kartı “Değiştir”: geçerlilik ayından itibaren (ay boşsa sözleşmenin başlangıç değeri). Alanlar: kdv, kdv_konumu, tevkifat
    (KDV'nin kesri, 0 → yok), nakit_teminat, kesin_teminat (eski tek `teminat` = nakit), avans, `diger` {kod: oran | {ad, oran}}, `ekler`
    [{ad, oran}] (R7: kullanıcı kesintisi, kod `ozel_<uid>`, KDV hariç matrah). Oran 0 → kesinti iptal. Önceki aylar değişmez."""
    from datetime import date
    from . import kural
    s = db.getir("sozlesmeler", sid)
    if not s:
        raise LookupError("Sözleşme bulunamadı")
    if ay:
        ay_dogrula(ay)
    kes = kural.coz(s, hakedis.ay_sonu(ay) if ay else s.get("tarih"))["kesintiler"]
    kural_ezme, kesinti_ezme = {}, []
    if alanlar.get("kdv") not in (None, ""):
        kural_ezme["kdv"] = float(alanlar["kdv"])
    if alanlar.get("kdv_konumu") in ("brut", "net"):
        kural_ezme["kdv_konumu"] = alanlar["kdv_konumu"]

    def kesinti(kodlar, deger, varsayilan, ad=None):
        if deger in (None, ""):
            return
        k = _kod_bul(kes, kodlar)
        if float(deger) == 0:
            if k:
                kesinti_ezme.append({"kod": k["kod"], "iptal": True})
            return
        yeni = {"kod": k["kod"], "oran": float(deger), "iptal": False} if k else {**varsayilan, "oran": float(deger), "iptal": False}
        if ad:
            yeni["ad"] = ad
        kesinti_ezme.append(yeni)
    kesinti(("tevkifat",), alanlar.get("tevkifat"), {"kod": "tevkifat", "ad": "KDV tevkifatı", "tip": "yuzde", "matrah": "kdv",
                                                     "faturaya_girer": True, "sira": 10})
    nakit = alanlar.get("nakit_teminat", alanlar.get("teminat"))
    kesinti(NAKIT_TEMINAT_KODLARI if "nakit_teminat" in alanlar else TEMINAT_KODLARI, nakit, VARSAYILAN_KESINTI["nakit_teminat"])
    kesinti(KESIN_TEMINAT_KODLARI, alanlar.get("kesin_teminat"), VARSAYILAN_KESINTI["kesin_teminat"])
    kesinti(("avans",), alanlar.get("avans"), {"kod": "avans", "ad": "Avans mahsubu", "tip": "avans_mahsup", "sira": 20})
    for kod, deger in (alanlar.get("diger") or {}).items():
        ad = deger.get("ad") if isinstance(deger, dict) else None
        kesinti((kod,), deger.get("oran") if isinstance(deger, dict) else deger, {"kod": kod, "ad": ad or kod, "tip": "yuzde", "sira": 50}, ad)
    for e in alanlar.get("ekler") or []:  # “+ Kesinti ekle”
        ad = str(e.get("ad") or "").strip()
        if not ad:
            raise ValueError("Eklenen kesintinin adı gerekli")
        if e.get("oran") in (None, "") or float(e["oran"]) <= 0:
            raise ValueError(f"'{ad}' kesintisinin oranı 0'dan büyük olmalı")
        kod = e.get("kod") or f"ozel_{uuid.uuid4().hex[:8]}"
        kesinti_ezme.append({"kod": kod, "ad": ad, "tip": "yuzde", "matrah": "kdv_haric", "sira": 50, "ozel": True,
                             "oran": float(e["oran"]), "iptal": False})
    s2 = dict(s)
    if not ay:
        s2["kural_ezme"] = {**(s.get("kural_ezme") or {}), **kural_ezme}
        onceki = {k["kod"]: k for k in s.get("kesinti_ezme") or []}
        for k in kesinti_ezme:
            onceki[k["kod"]] = {**onceki.get(k["kod"], {}), **k}
        s2["kesinti_ezme"] = list(onceki.values())
    else:
        eski = next((d for d in s.get("oran_donemleri") or [] if d.get("ay") == ay), {})
        birlesik = {k["kod"]: k for k in eski.get("kesinti_ezme") or []}
        for k in kesinti_ezme:
            birlesik[k["kod"]] = {**birlesik.get(k["kod"], {}), **k}
        donemler = [d for d in s.get("oran_donemleri") or [] if d.get("ay") != ay] + [
            {"ay": ay, "kural_ezme": {**(eski.get("kural_ezme") or {}), **kural_ezme}, "kesinti_ezme": list(birlesik.values()),
             "aciklama": aciklama or eski.get("aciklama") or "", "kayit_tarihi": date.today().isoformat()}]
        s2["oran_donemleri"] = sorted(donemler, key=lambda d: d["ay"])
    with db.islem():
        db.kaydet("sozlesmeler", s2)
    return sade_oranlar(sid, ay)


def sozlesme_kartlari(sid, ay=None):
    """Video düzenindeki 4 kart: bedel (+ poz sayısı) · gerçekleşen (+ %) · mahsup edilmemiş avans (toplam) · kesilen teminat (oran)."""
    from decimal import Decimal
    s = db.getir("sozlesmeler", sid)
    if not s:
        raise LookupError("Sözleşme bulunamadı")
    rapor_ayi = ay or "9999-12"
    with db.onbellek():
        pozlar = ilerleme.poz_durumu(s, rapor_ayi)
        top = ilerleme.toplamlar(pozlar)
        try:
            o = sade_oranlar(sid, ay)
        except KeyError:
            o = {"avans_durumu": {}, "teminat": None}
    oran = {p: str((Decimal(v) / Decimal(top["guncel"][p])).quantize(Decimal("0.0001"))) for p, v in (top.get("yapilan") or {}).items()
            if Decimal((top.get("guncel") or {}).get(p) or 0)}
    return {"poz_sayisi": len(pozlar), "bedel": top.get("guncel") or {}, "ilk_bedel": top.get("ilk") or {}, "gerceklesen": top.get("yapilan") or {},
            "oran": oran, "kalan": top.get("kalan") or {}, "asim": top.get("asim") or {}, "avans": o["avans_durumu"],
            "teminat_orani": (o.get("teminat") or {}).get("oran"), "pozlar": pozlar}


def gecmis(sid, ay):
    """Ayın değişiklik geçmişi: aylık kaydın denetimi + o ayın ölçü satırlarına dokunan metraj denetimi (en yeni üstte)."""
    h = kayit(sid, ay)
    mids = {m["id"]: m.get("kalem_uid") for m in db.liste("metrajlar") if m.get("sozlesme_id") == sid}
    olaylar = []
    for d in db.liste("denetim"):
        if h and d.get("tablo") == "hakedisler" and d.get("kayit_id") == h["id"]:
            olaylar.append({**d, "konu": "hakediş"})
        elif d.get("tablo") == "metrajlar" and d.get("kayit_id") in mids:
            ilgili = [f for f in d.get("farklar") or [] if ay in str(f.get("eski")) or ay in str(f.get("yeni"))]
            if ilgili:
                olaylar.append({**d, "farklar": ilgili, "konu": f"metraj {mids[d['kayit_id']]}"})
    return sorted(olaylar, key=lambda d: d.get("id") or 0, reverse=True)
