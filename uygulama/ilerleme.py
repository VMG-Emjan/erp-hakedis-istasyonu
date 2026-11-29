"""R1 — Yapılan / kalan / aşım ve proje takibi (aylık akış; onay akışı sözleşmeleri de okunur). Para HESABI YOK: miktar ağaçtan,
tutar = kalem BF'si × miktar (satırda kuruşa, `hakedis.hesapla` ile aynı kural). Kur çevrimi yok; farklı birimler toplanmaz.

Poz başına (karar 2026-10-01):
    yapılan = rapor ayına kadar birikmiş miktar · kalan = max(güncel kapsam − yapılan, 0) · aşım = max(yapılan − güncel kapsam, 0)
Proje kalanı = pozların kalan TUTARLARININ toplamı (bir pozdaki aşım başka pozun kalanını azaltmaz). Kapsam: `ilk_miktar` (başlangıç,
göçte “geçiş kapsamı”) ↔ `sozlesme_miktari` (güncel). Yeni fiyatlı poz başlangıç kapsamına girmez (`ilk_miktar` 0) — bütçe çift sayılmaz.
R7 (karar 2026-10-01): yapılan = HAKEDİŞE GİREN (elle girilen aylık miktarların birikmişi); metraj / puantaj = ÜRETİM (`uretim_miktarlari`),
üretim farkı = üretim − hakediş (henüz hakedişe girmemiş iş; eksi → üretimden fazla hakediş).
"""
from decimal import Decimal

from . import bicim, db, hakedis, metraj, puantaj
from .sozlesme import kalem_bf

SIFIR = Decimal(0)


def _D(x):
    return Decimal(str(x)) if x not in (None, "") else SIFIR


def _ekle(d, p, v):
    d[p] = d.get(p, SIFIR) + v


def _metin(d):
    return {p: str(v) for p, v in d.items()}


def ilk_miktar(k):
    return _D(k["ilk_miktar"]) if k.get("ilk_miktar") is not None else _D(k.get("sozlesme_miktari"))


def kapsam(k, ay=None):
    """Kalemin o aydaki kapsamı: kapsam geçmişi (`kapsam_gecmisi[{ay, yeni}]`) varsa ay ≤ rapor ayı olan son değişiklik, hiç yoksa
    başlangıç; geçmiş yoksa güncel `sozlesme_miktari` (son ayda her zaman güncel kapsam)."""
    gecmis = sorted((g for g in k.get("kapsam_gecmisi") or [] if g.get("ay")), key=lambda g: g["ay"])
    if not gecmis or ay is None or ay >= gecmis[-1]["ay"]:
        return _D(k.get("sozlesme_miktari"))
    onceki = [g for g in gecmis if g["ay"] <= ay]
    return _D(onceki[-1]["yeni"]) if onceki else ilk_miktar(k)


def _son_agac(s, ay):
    """Onay akışı sözleşmesinde rapor ayına kadarki son hakedişin ağacı (miktar oradan)."""
    adaylar = [h for h in db.liste("hakedisler") if h.get("sozlesme_id") == s["id"] and not hakedis.aylik_mi(h)
               and hakedis.donem_ayi(h) <= ay and h.get("tur") != "teminat_iadesi"]
    h = max(adaylar, key=lambda x: x.get("no") or 0, default=None)
    return hakedis.hesapla(h) if h else None


def uretim_miktarlari(s, ay):
    """ÜRETİM {kalem_uid: (önceki aylar, bu ay, birikmiş)} — ölçü satırları (`ay ≤ rapor ayı`; ayı olmayan eski satır hep sayılır) ya da
    yevmiyede puantaj. Hakediş miktarı değildir (R7)."""
    m, onceki_ay = {}, _onceki_ay(ay)
    for k in s.get("kalemler") or []:
        if k.get("fiyat_tipi") == "yevmiye":
            top, on = puantaj.yevmiye_gunu(s["id"], k["uid"], ay), puantaj.yevmiye_gunu(s["id"], k["uid"], onceki_ay)
        else:
            kayit = metraj.kayit(s["id"], k["uid"])
            top = metraj.kalem_toplami(s["id"], k["uid"], metraj=kayit, en_fazla_ay=ay)
            on = metraj.kalem_toplami(s["id"], k["uid"], metraj=kayit, en_fazla_ay=onceki_ay)
        m[k["uid"]] = (on, top - on, top)
    return m


def yapilan_miktarlar(s, ay):
    """HAKEDİŞE GİREN {kalem_uid: (önceki aylar, bu ay, birikmiş)} — aylıkta rapor ayına kadarki son aylık kaydın canlı ağacından
    (o ayın kaydı yoksa bu ay 0), onay akışında son hakedişin ağacından."""
    m = {}
    if s.get("akis") == "aylik":
        zincir = hakedis.aylik_zincir(s["id"], ay)
        if not zincir:
            agac = hakedis._gecis_agaci(s["id"]) or {}
            for r in agac.get("satirlar") or []:
                t = _D((r.get("miktar") or {}).get("toplam"))
                m[r["uid"]] = (t, SIFIR, t)
            return m
        h, agac = zincir[-1]
        bu_ay = h.get("ay") == ay
        for r in agac.get("satirlar") or []:
            mk = r.get("miktar") or {}
            t = _D(mk.get("toplam"))
            m[r["uid"]] = (_D(mk.get("onceki")), _D(mk.get("bu")), t) if bu_ay else (t, SIFIR, t)
        return m
    agac = _son_agac(s, ay) or {}
    for r in agac.get("satirlar") or []:
        mk = r.get("miktar") or {}
        m[r["uid"]] = (_D(mk.get("onceki")), _D(mk.get("bu")), _D(mk.get("toplam")))
    return m


def _onceki_ay(ay):
    y, a = map(int, ay.split("-"))
    return f"{y - (a == 1)}-{(a - 2) % 12 + 1:02d}"


def poz_durumu(s, ay):
    """Sözleşmenin pozları: miktar (sözleşme ilk / güncel, önceki, bu ay, yapılan, kalan, aşım) + para başına tutarlar + durum."""
    miktarlar = yapilan_miktarlar(s, ay)
    uretim = uretim_miktarlari(s, ay)
    satirlar = []
    for k in s.get("kalemler") or []:
        bf = kalem_bf(k)
        guncel, ilk = kapsam(k, ay), ilk_miktar(k)
        on, bu, top = miktarlar.get(k["uid"], (SIFIR, SIFIR, SIFIR))
        kalan, asim = max(guncel - top, SIFIR), max(top - guncel, SIFIR)
        u_on, u_bu, u_top = uretim.get(k["uid"], (SIFIR, SIFIR, SIFIR))
        durum = ("asan" if asim > 0 else "tamam" if guncel and top >= guncel else "devam" if top > 0 else "baslanmadi")
        tut = {a: {p: bicim.yuvarla(b * q) for p, b in bf.items()}
               for a, q in (("ilk", ilk), ("guncel", guncel), ("onceki", on), ("bu", bu), ("yapilan", top), ("kalan", kalan), ("asim", asim),
                                ("uretim", u_top), ("uretim_bu", u_bu), ("uretim_farki", u_top - top))}
        satirlar.append({"uid": k["uid"], "poz_no": k.get("poz_no"), "tanim": k.get("tanim"), "birim": k.get("birim"), "grup": k.get("grup"),
                         "bf": _metin(bf), "miktar": {"ilk": str(ilk), "guncel": str(guncel), "onceki": str(on), "bu": str(bu), "yapilan": str(top),
                                                       "kalan": str(kalan), "asim": str(asim)},
                         "uretim": {"onceki": str(u_on), "bu": str(u_bu), "birikmis": str(u_top), "fark": str(u_top - top)},
                         "oran": str((top / guncel).quantize(Decimal("0.0001"))) if guncel else None,
                         "uretim_orani": str((u_top / guncel).quantize(Decimal("0.0001"))) if guncel else None, "durum": durum,
                         "tutar": {a: _metin(v) for a, v in tut.items()}, "esleme": k.get("esleme") or [], "ortak_poz": k.get("ortak_poz"),
                         "onceki_poz_uid": k.get("onceki_poz_uid")})
    return satirlar


def toplamlar(satirlar):
    """Para başına tutar toplamları (her alan ayrı; kalan = poz kalanlarının toplamı)."""
    t = {}
    for r in satirlar:
        for a, d in r["tutar"].items():
            for p, v in d.items():
                _ekle(t.setdefault(a, {}), p, _D(v))
    return {a: _metin(d) for a, d in t.items()}


def aylik_seri(s, ay):
    """Ay ay gerçekleşen (aylık zincirden): [{ay, no, imalat{p}, odenecek{p}}] — rapor ayına kadar."""
    seri = []
    if s.get("akis") == "aylik":
        cift = hakedis.aylik_zincir(s["id"], ay)
    else:
        cift = [(h, hakedis.hesapla(h)) for h in sorted((h for h in db.liste("hakedisler") if h.get("sozlesme_id") == s["id"]
                                                         and hakedis.donem_ayi(h) <= ay), key=lambda h: h.get("no") or 0)]
    uretim_tutari = _uretim_serisi(s, [hakedis.donem_ayi(h) for h, _ in cift], ay) if s.get("akis") == "aylik" else {}
    for h, agac in cift:
        imalat, odenecek = {}, {}
        for p, x in (agac.get("paralar") or {}).items():
            for k in x.get("kalemler", []):
                if k["kod"] == "A":
                    imalat[p] = k["bu"]
                if k["kod"] == "odenecek":
                    odenecek[p] = k["bu"]
        seri.append({"ay": hakedis.donem_ayi(h), "no": h.get("no"), "hakedis_id": h.get("id"), "imalat": imalat, "odenecek": odenecek,
                     "uretim": uretim_tutari.pop(hakedis.donem_ayi(h), {})})
    for a, u in sorted(uretim_tutari.items()):  # üretimi olup hakedişi olmayan aylar
        seri.append({"ay": a, "no": None, "hakedis_id": None, "imalat": {}, "odenecek": {}, "uretim": u})
    return sorted(seri, key=lambda x: x["ay"])


def _uretim_serisi(s, hakedis_aylari, ay):
    """{ay: {para: üretim tutarı (BF × o ayın üretim miktarı, satırda kuruşa)}} — ölçü satırı / puantajı olan aylar + hakediş ayları."""
    aylar = set(hakedis_aylari)
    for k in s.get("kalemler") or []:
        for r in (metraj.kayit(s["id"], k["uid"]) or {}).get("satirlar") or []:
            if r.get("ay"):
                aylar.add(r["ay"])
    sonuc = {}
    for a in sorted(x for x in aylar if x <= ay):
        u = uretim_miktarlari(s, a)
        t = {}
        for k in s.get("kalemler") or []:
            bu = u.get(k["uid"], (SIFIR, SIFIR, SIFIR))[1]
            if bu:
                for p, b in kalem_bf(k).items():
                    _ekle(t, p, bicim.yuvarla(b * bu))
        if t or a in hakedis_aylari:
            sonuc[a] = _metin(t)
    return sonuc


def sozlesme_ozet(s, ay):
    satirlar = poz_durumu(s, ay)
    sayac = {}
    for r in satirlar:
        sayac[r["durum"]] = sayac.get(r["durum"], 0) + 1
    return {"sozlesme_id": s["id"], "no": s.get("no"), "yon": s.get("yon"), "akis": s.get("akis") or "onay",
            "karsi_taraf_id": s.get("karsi_taraf_id"), "satirlar": satirlar, "toplam": toplamlar(satirlar),
            "durum_sayilari": sayac, "seri": aylik_seri(s, ay), "demo": s.get("demo")}


def proje_ozet(proje_id, ay):
    """Seçili proje + rapor ayı: idari ve taşeron ayrı özet (para başına), eşlenen pozlarda idari ↔ taşeron yapılan tutar karşılaştırması."""
    with db.onbellek():
        return _proje_ozet(proje_id, ay)


def _proje_ozet(proje_id, ay):
    p = db.getir("projeler", proje_id)
    if not p:
        raise LookupError("Proje bulunamadı")
    ss = [s for s in db.liste("sozlesmeler") if s.get("proje_id") == proje_id and s.get("aktif") is not False]
    sozlesmeler = [sozlesme_ozet(s, ay) for s in ss]
    yonler = {}
    for o in sozlesmeler:
        y = yonler.setdefault(o["yon"], {})
        for a, d in o["toplam"].items():
            for para, v in d.items():
                _ekle(y.setdefault(a, {}), para, _D(v))
    karsilastirma = []
    idari = {(o["sozlesme_id"], r["uid"]): (o, r) for o in sozlesmeler if o["yon"] == "idari" for r in o["satirlar"]}
    for o in sozlesmeler:
        if o["yon"] != "taseron":
            continue
        for r in o["satirlar"]:
            for e in r["esleme"]:
                ust = idari.get((e.get("sozlesme_id"), e.get("kalem_uid")))
                if not ust:
                    continue
                karsilastirma.append({"taseron_sozlesme": o["no"], "poz_no": r["poz_no"], "tanim": r["tanim"], "birim": r["birim"],
                                      "idari_sozlesme": ust[0]["no"], "idari_poz_no": ust[1]["poz_no"],
                                      "taseron_yapilan": r["miktar"]["yapilan"], "idari_yapilan": ust[1]["miktar"]["yapilan"],
                                      "taseron_tutar": r["tutar"]["yapilan"], "idari_tutar": ust[1]["tutar"]["yapilan"]})
    return {"proje": {"id": p["id"], "kod": p.get("kod"), "ad": p.get("ad")}, "ay": ay, "sozlesmeler": sozlesmeler,
            "yonler": {y: {a: _metin(d) for a, d in v.items()} for y, v in yonler.items()}, "karsilastirma": karsilastirma}


def poz_gecmisi(sozlesme_id, kalem_uid, ay):
    """R9 Proje Takibi poz detayı: rapor ayına kadar AY AY üretim (ölçü satırları + açıklamaları) ve hakediş (aylık zincir / onay akışında
    hakediş ağaçları), birikmişleri, hakediş tutarı ve notu. Para hesabı yok: tutar ağaçtan ya da BF × üretim (satırda kuruşa)."""
    with db.onbellek():
        s = db.getir("sozlesmeler", sozlesme_id)
        if not s:
            raise LookupError("Sözleşme bulunamadı")
        k = next((x for x in s.get("kalemler") or [] if x.get("uid") == kalem_uid), None)
        if not k:
            raise LookupError("Poz bu sözleşmede yok")
        bf = kalem_bf(k)
        aylar = {}

        def satir(a):
            return aylar.setdefault(a, {"ay": a, "uretim": SIFIR, "hakedis": SIFIR, "olcu": [], "hakedis_no": None, "hakedis_tutar": {}, "not": ""})
        for r in (metraj.kayit(s["id"], kalem_uid) or {}).get("satirlar") or []:
            a = r.get("ay") or "gecis"
            if a != "gecis" and a > ay:
                continue
            m = metraj.satir_miktari(r)
            x = satir(a)
            x["uretim"] += m
            x["olcu"].append({"aciklama": r.get("aciklama") or "", "miktar": str(m)})
        if s.get("akis") == "aylik":
            cift = hakedis.aylik_zincir(s["id"], ay)
        else:
            cift = [(h, h.get("hesap_kopya") or hakedis.hesapla(h))
                    for h in sorted((h for h in db.liste("hakedisler") if h.get("sozlesme_id") == s["id"] and h.get("tur") != "teminat_iadesi"
                                     and hakedis.donem_ayi(h) <= ay), key=lambda h: h.get("no") or 0)]
        for h, agac in cift:
            r = next((x for x in agac.get("satirlar") or [] if x.get("uid") == kalem_uid), None)
            x = satir(hakedis.donem_ayi(h))
            x["hakedis_no"], x["not"] = h.get("no"), h.get("not") or ""
            if r:
                x["hakedis"] += _D((r.get("miktar") or {}).get("bu"))
                x["hakedis_tutar"] = {p: (v or {}).get("bu") for p, v in (r.get("tutar") or {}).items() if _D((v or {}).get("bu"))}
        liste, u_kum, h_kum = [], SIFIR, SIFIR
        for a in sorted(aylar, key=lambda a: "" if a == "gecis" else a):
            x = aylar[a]
            if not x["uretim"] and not x["hakedis"] and not x["olcu"]:  # bu pozda o ay iş yok (başka pozların hakedişi olabilir)
                continue
            u_kum += x["uretim"]
            h_kum += x["hakedis"]
            liste.append({**x, "uretim": str(x["uretim"]), "hakedis": str(x["hakedis"]), "fark": str(x["uretim"] - x["hakedis"]),
                          "uretim_kum": str(u_kum), "hakedis_kum": str(h_kum),
                          "uretim_tutar": {p: str(bicim.yuvarla(b * x["uretim"])) for p, b in bf.items() if x["uretim"]}})
        guncel = kapsam(k, ay)
        return {"sozlesme_id": s["id"], "uid": kalem_uid, "poz_no": k.get("poz_no"), "tanim": k.get("tanim"), "birim": k.get("birim"),
                "bf": _metin(bf), "guncel": str(guncel), "aylar": liste,
                "toplam": {"uretim": str(u_kum), "hakedis": str(h_kum), "fark": str(u_kum - h_kum), "kalan": str(max(guncel - h_kum, SIFIR))}}
