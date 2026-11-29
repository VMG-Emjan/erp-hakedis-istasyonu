"""H5 — Hakediş hesap çekirdeği. `hesapla(h)` TEK hesap noktasıdır: önizleme, PDF, Excel, işveren şablonu, fatura hep bu ağaçtan.

Kurallar:
- Önceki dönem = önceki ONAYLI hakedişin saklı `hesap_kopya`'sı (yeniden hesaplanmaz). Bu dönem = toplam − önceki.
- Miktar: hakediş satırında işveren onayı varsa o, yoksa talep; talep yoksa metraj defteri (≤ no) ya da yevmiyede puantaj (≤ dönem ayı).
- Tutar: para birimi başına, satırda kuruşa yuvarlanır (bicim.yuvarla) — kural değeri `yuvarlama: "toplam"` ise (Müşteri B) kalemler
  yuvarlanmadan toplanır, grup toplamı yuvarlanır (ör. Müşteri B). KDV / tevkifat satırda — örnek e-fatura
  düzeni böyle: KDV, tevkifat ve ödenecek tutar satırda yuvarlanır (Excel'in yuvarlamasız toplamı değil).
- Kesintiler kural setinden (`kural.coz`), `sira`'ya göre; varsayılan mod DÖNEMSEL (bu = oran × bu dönem matrahı; toplam = önceki + bu) —
  oran sonradan değişse de geçmiş bozulmaz. `faturaya_girer` (tevkifat) fatura tutarını düşürür; diğerleri net'i.
- KDV konumu: `brut` (A → KDV → kesintiler) · `net` (faturalı şahıs taşeron, Örnek Yapı R5 “faturalı kapak”: kesintiler sonrası net × KDV).
- Oran koda gömülmez: KDV / tevkifat / vergi kaybı `{"param": …}` ile parametreden, yürürlük tarihine göre.
Sayılar ağaçta metin (Decimal) olarak durur → `hesap_kopya` kuruşu kuruşuna saklanır.

Aylık akış (R1, karar 2026-10-01; kayıt `akis: "aylik"`, sözleşme + `ay` tekil, durum `kayitli`): önceki = aynı sözleşmede bir önceki AYIN
kaydının CANLI ağacı (ay sırası; numara sırayı değiştirmez) — geçmiş ay düzeltilince sonraki aylar kendiliğinden güncellenir. Miktar ELLE
(R7, karar 2026-10-01): kayıt `satirlar[{kalem_uid, bu_ay}]` → toplam = önceki ağaç + bu ay; metraj / puantaj ÜRETİMDİR, hakedişe kendiliğinden
geçmez (`ilerleme.uretim_miktarlari`); talep / onay katmanı yok. Avans, ceza, kesinti kaydı ay sonuna kadar olanlar.
Aya özel kesinti `ek_kesintiler` → `ozel` kalemi. Onay akışı (`akis` yok / "onay") eskisi gibi: önceki = onaylının saklı kopyası.
"""
from datetime import date, datetime
from decimal import Decimal

from . import bicim, db, kur as kur_, kural, metraj, puantaj, vergi
from .sozlesme import kalem_bf

IMALAT_GRUPLARI = ("sozlesme", "ybf", "zeyilname", "tutanak", "yardimci")
ONAYLI = metraj.ONAYLI_DURUMLAR
SIFIR = Decimal(0)
DESTEKLENEN = ("yuzde", "liste", "avans_mahsup", "sabit", "damga_sozlesme", "sgk_bloke", "gecikme")  # yok: formul, birim_miktar


def D(x):
    return Decimal(str(x)) if x not in (None, "") else SIFIR


def Y(x):
    return bicim.yuvarla(x)


def _m(onceki, bu):
    """{onceki, bu, toplam} — metin (Decimal)."""
    return {"onceki": str(onceki), "bu": str(bu), "toplam": str(onceki + bu)}


def aylik_mi(h):
    return (h or {}).get("akis") == "aylik"


def ay_sonu(ay):
    y, m = map(int, str(ay)[:7].split("-"))
    return (date(y + (m == 12), m % 12 + 1, 1) - date.resolution).isoformat()


def onceki_onayli(h):
    adaylar = [x for x in db.liste("hakedisler") if x.get("sozlesme_id") == h.get("sozlesme_id") and not aylik_mi(x)
               and (x.get("no") or 0) < (h.get("no") or 0) and x.get("durum") in ONAYLI]
    return max(adaylar, key=lambda x: x["no"], default=None)


def aylik_kayitlar(sozlesme_id):
    """Sözleşmenin aylık kayıtları, AY sırasıyla."""
    return sorted((x for x in db.liste("hakedisler") if x.get("sozlesme_id") == sozlesme_id and aylik_mi(x)), key=lambda x: x.get("ay") or "")


def _gecis_agaci(sozlesme_id):
    """Aylık akıştan önce onay akışında onaylanmış son hakedişin saklı ağacı (geçiş; yoksa None)."""
    o = max((x for x in db.liste("hakedisler") if x.get("sozlesme_id") == sozlesme_id and not aylik_mi(x) and x.get("durum") in ONAYLI),
            key=lambda x: x.get("no") or 0, default=None)
    return (o.get("hesap_kopya") or hesapla(o)) if o else None


def aylik_zincir(sozlesme_id, kadar_ay=None):
    """Ay sırasıyla [(kayıt, ağaç)] — her ağaç bir öncekinin canlı ağacını “önceki” alır (tek geçiş, O(n); okuma önbelleğiyle)."""
    with db.onbellek():
        onceki, sonuc = _gecis_agaci(sozlesme_id), []
        for x in aylik_kayitlar(sozlesme_id):
            if kadar_ay and (x.get("ay") or "") > kadar_ay:
                break
            agac = hesapla(x, onceki=onceki)
            sonuc.append((x, agac))
            onceki = agac
        return sonuc


def donem_ayi(h):
    if aylik_mi(h) and h.get("ay"):
        return h["ay"]
    d = db.getir("donemler", h["donem_id"]) if h.get("donem_id") else None
    return (d or {}).get("kod") or str(h.get("tarih") or "")[:7]


def _onceki_agac(h, uyarilar):
    if aylik_mi(h):
        oncekiler = [x for x in aylik_kayitlar(h.get("sozlesme_id")) if (x.get("ay") or "") < (h.get("ay") or "") and x.get("id") != h.get("id")]
        if not oncekiler:
            return _gecis_agaci(h.get("sozlesme_id"))
        zincir = aylik_zincir(h.get("sozlesme_id"), oncekiler[-1].get("ay"))
        return zincir[-1][1] if zincir else None
    o = onceki_onayli(h)
    if not o:
        return None
    if o.get("hesap_kopya"):
        return o["hesap_kopya"]
    uyarilar.append(f"{o['no']} nolu onaylı hakedişin saklı hesabı yok — yeniden hesaplandı (göç 3 öncesi kayıt)")
    return hesapla(o)


def _satir(h, uid):
    return next((r for r in h.get("satirlar") or [] if r.get("kalem_uid") == uid), None)


def bu_ay_miktari(h, uid):
    """Aylık kayıtta elle girilen bu ay miktarı (yoksa 0)."""
    return D((_satir(h, uid) or {}).get("bu_ay"))


def _miktar(h, s, k, ay, onceki_miktar=SIFIR):
    if aylik_mi(h):  # aylık akış (R7): toplam = önceki ayın canlı toplamı + elle girilen bu ay
        return onceki_miktar + bu_ay_miktari(h, k["uid"]), "elle"
    r = _satir(h, k["uid"]) or {}
    if (r.get("onay") or {}).get("toplam_miktar") is not None:
        return D(r["onay"]["toplam_miktar"]), "onay"
    if (r.get("talep") or {}).get("toplam_miktar") is not None:
        return D(r["talep"]["toplam_miktar"]), "talep"
    if k.get("fiyat_tipi") == "yevmiye":
        return puantaj.yevmiye_gunu(s["id"], k["uid"], ay), "puantaj"
    return metraj.kalem_toplami(s["id"], k["uid"], en_fazla_no=h.get("no")), "metraj"


def _ihzarat_miktari(h, s, k):
    if aylik_mi(h):
        return metraj.ihzarat_ay(s["id"], k["uid"], h.get("ay"))
    r = _satir(h, k["uid"]) or {}
    kaynak = r.get("onay") if (r.get("onay") or {}).get("ihzarat") is not None else r.get("talep") or {}
    if kaynak.get("ihzarat") is not None:
        return D(kaynak["ihzarat"])
    return metraj.ihzarat(s["id"], k["uid"], h.get("no"))


def _onceki_satir(agac, uid):
    return next((r for r in (agac or {}).get("satirlar") or [] if r.get("uid") == uid), None)


def _onceki_kalem(agac, para, kod):
    x = next((k for k in ((agac or {}).get("paralar") or {}).get(para, {}).get("kalemler", []) if k.get("kod") == kod), None)
    return D(x["toplam"]) if x else SIFIR


def liste_kayitlari(kaynak, s, h, para, ay=None):
    """Liste tipi kesintinin kümülatife giren kayıtları (bu hakedişe ya da öncekine kesilecek). Çıktılar da bu seçimi kullanır."""
    no = h.get("no") or 0
    ay = ay or donem_ayi(h)
    aylik = aylik_mi(h)  # aylık akışta numara sırayı belirlemez: kayıt ayı ≤ hakediş ayı
    if kaynak == "resmi_maaslar":
        if para != "TL":
            return []
        return sorted((rm for rm in db.liste("resmi_maaslar")
                       if rm.get("sozlesme_id") == s["id"] and ((str(rm.get("ay") or "9999")[:7] <= ay) if aylik
                                                                 else (rm.get("kesilecek_hakedis_no") or 10 ** 6) <= no)),
                      key=lambda x: (x.get("kesilecek_hakedis_no") or 0, x.get("ay") or ""))
    if kaynak == "kesinti_kayitlari":
        def dahil(k):
            hn = None if aylik else k.get("kesilecek_hakedis_no")
            return (hn is not None and hn <= no) or (hn is None and str(k.get("tarih") or "")[:7] <= ay)
        return sorted((k for k in db.liste("kesinti_kayitlari")
                       if k.get("sozlesme_id") == s["id"] and (k.get("para") or "TL") == para and dahil(k)),
                      key=lambda x: (str(x.get("tarih") or ""), x["id"]))
    return []


def kayit_tutari(k):
    """Kesinti kaydının kesilecek tutarı (YUVARLANMAZ; liste toplamı kuruşa yuvarlanır): KDV dahil yazılmışsa tutar; `kdv_orani`
    varsa tutar × (1 + oran) — ör. saha kesintileri: tutarlar toplanır, KDV toplam üzerinden bir kez yuvarlanır."""
    t = D(k.get("tutar"))
    if k.get("kdv_orani") not in (None, "") and not k.get("kdv_dahil"):
        t = t * (1 + D(k["kdv_orani"]))
    return t


def _liste_toplami(kaynak, s, h, para, ay):
    """Liste tipi kesintinin kümülatif toplamı, kuruşa (resmi maaş: satırların tutarı; kayıt: `kayit_tutari`)."""
    t = SIFIR
    for k in liste_kayitlari(kaynak, s, h, para, ay):
        t += sum((D(x.get("tutar")) for x in k.get("satirlar") or []), SIFIR) if kaynak == "resmi_maaslar" else kayit_tutari(k)
    return Y(t)


def avans_toplami(sozlesme_id, para, kadar=None):
    """Verilen avans (para başına); `kadar` (YYYY-AA-GG) verilirse o tarihe kadar olanlar — aylık akışta gelecek tarihli avans
    geçmiş ayın bakiyesine girmez."""
    return sum((D(a.get("tutar")) for a in db.liste("avanslar")
                if a.get("sozlesme_id") == sozlesme_id and (a.get("para") or "TL") == para
                and (kadar is None or str(a.get("tarih") or "")[:10] <= kadar)), SIFIR)


def avans_durumu(sozlesme_id, para, agac, kadar=None):
    """Verilen / alınan avans, ağaçtaki kümülatif mahsup ve kalan (metin). Avans kaydı yoksa None.
    Saklı (onaylı) ağaçta alan yoksa çıktılar da bunu çağırır — mahsup yine ağaçtan okunur, yeniden hesaplanmaz."""
    verilen = avans_toplami(sozlesme_id, para, kadar)
    if not verilen:
        return None
    kalemler = ((agac.get("paralar") or {}).get(para) or {}).get("kalemler", [])
    mahsup = D(next((x["toplam"] for x in kalemler if x.get("tip") == "avans_mahsup"), 0))
    return {"verilen": str(verilen), "mahsup": str(mahsup), "kalan": str(verilen - mahsup)}


def _deger_ya_da_param(deg, anahtar, k, alan, param_alani, tarih):
    """Öncelik: kural setindeki değer (işveren / sözleşme) > kesinti tanımındaki sayı > kesinti tanımındaki parametre."""
    if deg.get(anahtar) is not None:
        return D(deg[anahtar])
    if k.get(alan) is not None:
        return D(k[alan])
    if k.get(param_alani):
        return vergi.deger(k[param_alani], tarih)
    return None


def tevkifat_esik_durumu(s, deg, tarih):
    """KDV dahil sözleşme bedelinin TL karşılığı eşiğin altında mı? (None: kontrol yok) · uyarı metni.
    Hesabı değiştirmez; yalnız `tevkifat_esik_uygula: true` ise tevkifat düşer (S14–S15: faturada nasıl kesilmişse)."""
    esik = deg.get("tevkifat_esik")
    if esik in (None, "", "manuel"):
        return None, None
    kdv = D(deg.get("kdv") or 0)
    toplam = SIFIR
    for p, v in (s.get("bedel") or {}).items():
        kur, _ = kur_.bul(p, s.get("tarih") or tarih)
        if kur is None:
            return None, f"Tevkifat eşiği denetlenemedi: {p} kuru yok ({s.get('tarih')})"
        toplam += kur_.cevir(D(v) * (1 + kdv), kur)
    if toplam < D(esik):
        return True, (f"KDV dahil sözleşme bedeli {bicim.sayi(toplam)} TL < tevkifat eşiği {bicim.sayi(D(esik))} TL — "
                      + ("tevkifat uygulanmadı" if deg.get("tevkifat_esik_uygula")
                         else "tevkifat faturadaki gibi uygulanıyor; muhasebe teyidi (belirlenmiş alıcı?)"))
    return False, None


def iade_tetigi(s, k, tarih):
    """Kesintinin iade tetiği gerçekleşti mi: geçici / kesin kabul (`kabuller.gercek` ≤ tarih). Diğer tetikler (prim makbuzu …)
    kendiliğinden sayılmaz — teminat iadesi hakedişinde `iade_kodlari` ile açıkça seçilir."""
    tur = {"gecici_kabul": "gecici", "kesin_kabul": "kesin"}.get(k.get("iade_tetik"))
    return bool(tur) and any(x.get("sozlesme_id") == s["id"] and x.get("tur") == tur and x.get("gercek") and str(x["gercek"])[:10] <= str(tarih)[:10]
                             for x in db.liste("kabuller"))


def ceza_tutari(c):
    """Ceza kaydının tutarı: kayıttaki `tutar` ya da adet × birim bedel × tekrar katsayısı (kuruşa). Gecikme (gün) cezası
    sözleşme bedeline bağlı olduğu için hesapta (`gecikme` kesintisi) — burada kayıtta tutar yoksa 0."""
    if c.get("tutar") not in (None, ""):
        return Y(D(c["tutar"]))
    if c.get("adet") not in (None, "") and c.get("birim_bedel") not in (None, ""):
        return Y(D(c["adet"]) * D(c["birim_bedel"]) * D(c.get("tekrar_katsayisi") or 1))
    return SIFIR


def _oran(k, tarih):
    if k.get("oran") is not None:
        return D(k["oran"])
    if k.get("param"):
        return vergi.deger(k["param"], tarih)
    return None


_YOK = object()


def hesapla(h, tarih=None, onceki=_YOK):
    """Hakediş sözlüğünden hesap ağacı. Onaylı hakedişte saklı `hesap_kopya` döner (değişmez).
    `onceki` verilirse (aylık zincir) önceki ağaç olarak o kullanılır; verilmezse bulunur."""
    if h.get("durum") in ONAYLI and h.get("hesap_kopya"):
        return h["hesap_kopya"]
    with db.onbellek():
        return _hesapla(h, tarih, onceki)


def _hesapla(h, tarih, onceki):
    s = db.getir("sozlesmeler", h["sozlesme_id"])
    if not s:
        raise ValueError("Sözleşme bulunamadı")
    aylik = aylik_mi(h)
    kadar = ay_sonu(h["ay"]) if aylik and h.get("ay") else None  # aylık: avans / ceza bu tarihe kadar
    tarih = tarih or h.get("tarih") or kadar or s.get("tarih")
    uyarilar = []
    if onceki is _YOK:
        onceki = _onceki_agac(h, uyarilar)
    ks = kural.coz(s, tarih)
    deg = ks["degerler"]
    kdv = D(deg.get("kdv") or 0)
    konum = deg.get("kdv_konumu") or "brut"
    tavan = deg.get("is_artisi_tavani")
    ihz_oran = D(deg.get("ihzarat_orani") or 0) if deg.get("ihzarat_odenir", True) is not False else SIFIR
    ay = donem_ayi(h)
    toplamda = deg.get("yuvarlama") == "toplam"
    esik_alti, esik_uyari = tevkifat_esik_durumu(s, deg, tarih) if any(k["kod"] == "tevkifat" for k in ks["kesintiler"]) else (None, None)
    if esik_uyari:
        uyarilar.append(esik_uyari)
    tevkifat_dus = bool(esik_alti and deg.get("tevkifat_esik_uygula"))
    cezalar = [c for c in db.liste("cezalar") if c.get("sozlesme_id") == s["id"] and c.get("tur") == "gecikme"
               and c.get("yon") == ("bize_kesilen" if s.get("yon") == "idari" else "bizim_kestigimiz")
               and (str(c.get("tarih") or "")[:10] <= kadar if aylik else (c.get("kesilecek_hakedis_no") or 10 ** 6) <= (h.get("no") or 0))]

    # ------------------------------------------------ satırlar: miktar ve tutar (para birimi başına)
    satirlar, gruplar = [], {}  # gruplar[para] = {"imalat": D, "ilave": D, "ihzarat": D}
    iade_mod = h.get("tur") == "teminat_iadesi"  # H12: yeni iş yok; iade edilebilir kesintilerin kümülatifi geri ödenir
    if iade_mod:
        uyarilar.append("Teminat iadesi hakedişi: imalat önceki hakedişteki gibi; iade edilebilir kesintiler geri ödenir")
    for k in s.get("kalemler") or []:
        os_ = _onceki_satir(onceki, k["uid"]) or {}
        on_m = D((os_.get("miktar") or {}).get("toplam"))
        top, kaynak = (on_m, "onceki") if iade_mod else _miktar(h, s, k, ay, on_m)
        ihz = _ihzarat_miktari(h, s, k)
        bf = kalem_bf(k)
        tutar = {}
        for p, b in bf.items():
            ham = b * top
            t = Y(ham)
            on_t = D(((os_.get("tutar") or {}).get(p) or {}).get("toplam"))
            tutar[p] = _m(on_t, t - on_t)
            g = gruplar.setdefault(p, {"imalat": SIFIR, "ilave": SIFIR, "ihzarat": SIFIR})
            g["imalat" if k.get("grup") in IMALAT_GRUPLARI else "ilave"] += ham if toplamda else t
        malz = {b["para"]: D(b.get("bf")) for b in k.get("bilesenler") or [] if b.get("anahtar") == "malzeme" and b.get("oran") is None}
        ihz_tutar = {}
        for p, b in malz.items():
            it = Y(ihz * b * D(k.get("ihzarat_orani") if k.get("ihzarat_orani") is not None else ihz_oran))
            ihz_tutar[p] = str(it)
            gruplar.setdefault(p, {"imalat": SIFIR, "ilave": SIFIR, "ihzarat": SIFIR})["ihzarat"] += it
        sm = D(k.get("sozlesme_miktari"))
        if tavan is not None and k.get("grup") == "sozlesme" and sm and top > sm * (1 + D(tavan)):
            uyarilar.append(f"{k.get('poz_no')}: kümülatif {bicim.sayi(top, 3)} > sözleşme {bicim.sayi(sm, 3)} × (1 + {bicim.sayi(D(tavan) * 100, 0)}%) — iş artışı tavanı")
        if top - on_m < 0:
            uyarilar.append(f"{k.get('poz_no')}: bu dönem miktarı eksi ({bicim.sayi(top - on_m, 3)}) — düzeltme")
        satirlar.append({"uid": k["uid"], "poz_no": k.get("poz_no"), "tanim": k.get("tanim"), "birim": k.get("birim"), "grup": k.get("grup"),
                         "fiyat_tipi": k.get("fiyat_tipi"), "sozlesme_miktari": str(sm), "kaynak": kaynak, "miktar": _m(on_m, top - on_m),
                         "oran": str((top / sm).quantize(Decimal("0.0001"))) if sm else None, "ihzarat": str(ihz), "ihzarat_tutar": ihz_tutar,
                         "bf": {p: str(v) for p, v in bf.items()}, "tutar": tutar})

    # ------------------------------------------------ ödeme hesabı (para birimi başına)
    if toplamda:  # Müşteri B: kalem tutarları yuvarlanmadan toplandı → grup toplamı kuruşa
        for g in gruplar.values():
            for a in g:
                g[a] = Y(g[a])
    paralar = {}
    for p, g in gruplar.items():
        kalemler = []

        def satir(kod, ad, toplam=None, bu=None, **ek):
            o = _onceki_kalem(onceki, p, kod)
            if bu is None:
                bu = toplam - o
            kalemler.append({"kod": kod, "ad": ad, **_m(o, bu), **ek})
            return o, bu

        imalat = g["imalat"]
        satir("imalat", "İmalat tutarı", imalat)
        if g["ihzarat"] or _onceki_kalem(onceki, p, "ihzarat"):
            satir("ihzarat", "İhzarat", g["ihzarat"])
        if g["ilave"] or _onceki_kalem(onceki, p, "ilave"):
            satir("ilave", "İlave işler", g["ilave"])
        a_top = imalat + g["ihzarat"] + g["ilave"]
        a_on, a_bu = satir("A", "Hakediş tutarı (KDV hariç)", a_top)
        kdv_bu = Y(a_bu * kdv) if konum == "brut" else SIFIR
        if konum == "brut":
            satir("kdv", f"KDV %{bicim.sayi(kdv * 100, 0)}", bu=kdv_bu, oran=str(kdv))
            satir("kdv_dahil", "Hakediş tutarı (KDV dahil)", bu=a_bu + kdv_bu)
        bedel_p = D((s.get("bedel") or {}).get(p))

        fg_bu, kes_bu, resmi_maas_top = SIFIR, SIFIR, SIFIR
        for k in ks["kesintiler"]:
            tip = k.get("tip")
            if tip not in DESTEKLENEN:
                uyarilar.append(f"{k['kod']} ({tip}): bu kesinti tipi henüz hesaplanmıyor")
                continue
            if tevkifat_dus and k["kod"] == "tevkifat":
                continue
            if iade_mod and k.get("iade_edilebilir") and (k["kod"] in (h.get("iade_kodlari") or [])
                                                          or (h.get("iade_kodlari") is None and iade_tetigi(s, k, tarih))):
                o = _onceki_kalem(onceki, p, k["kod"])
                if o:
                    satir(k["kod"], k.get("ad") or k["kod"], bu=-o, tip=tip, katman=k.get("katman"), kaynak=k.get("kaynak"), iade=True)
                    kes_bu -= o
                continue
            o = _onceki_kalem(onceki, p, k["kod"])
            matrah_bu = {"kdv_haric": a_bu, "kdv_dahil": a_bu + kdv_bu, "kdv": kdv_bu,
                         "fatura_tutari": a_bu + kdv_bu - fg_bu, "net_oncesi": a_bu - kes_bu - fg_bu}.get(k.get("matrah") or "kdv_haric", a_bu)
            bu, ek = SIFIR, {}
            if tip == "yuzde":
                oran = _oran(k, tarih)
                if oran is None:
                    uyarilar.append(f"{k['kod']}: oran yok")
                    continue
                if k.get("mod") == "kumulatif":
                    matrah_top = {"kdv_haric": a_top, "kdv_dahil": a_top + _onceki_kalem(onceki, p, "kdv") + kdv_bu}.get(k.get("matrah"), a_top)
                    bu = Y(oran * matrah_top) - o
                else:
                    bu = Y(oran * matrah_bu)
                ek["oran"] = str(oran)
            elif tip == "liste":
                t = _liste_toplami(k.get("kaynak"), s, h, p, ay)
                bu = t - o
                if k.get("kaynak") == "resmi_maaslar":
                    resmi_maas_top = t
            elif tip == "avans_mahsup":
                oran = _oran(k, tarih) or SIFIR
                avans = avans_toplami(s["id"], p, kadar)
                if k.get("mod") == "bedel_orani":
                    # Müşteri G: mahsup = avans × (bu dönem A / sözleşme bedeli), oran %'de 2 ondalık (ör. 100.000 × %50,00 = 50.000,00)
                    oran = (a_bu / bedel_p).quantize(Decimal("0.0001")) if bedel_p else SIFIR
                    bu = min(max(avans - o, SIFIR), Y(avans * oran))
                else:
                    bu = min(max(avans - o, SIFIR), Y(oran * a_bu)) if oran else SIFIR
                ek["oran"] = str(oran)
            elif tip == "damga_sozlesme":
                # sözleşme damga vergisi payı: KDV dahil sözleşme bedeli × oran, ilk hakedişte bir kez 
                oran = _oran(k, tarih) or SIFIR
                if k.get("donemsellik", "ilk") == "ilk" and onceki:
                    bu = SIFIR
                else:
                    damga = Y(bedel_p * ((1 + kdv) if k.get("kdv_dahil", True) else 1) * oran)
                    if p == "TL":
                        try:
                            damga = min(damga, D(vergi.deger("damga_ust_sinir", tarih)))
                        except KeyError:
                            pass
                    bu = damga - o
                ek["oran"] = str(oran)
            elif tip == "sgk_bloke":
                # SGK asgari işçilik blokesi: matrah × AİO × prim oranı (ör. 1.000.000,00 × %9 × %38,5 = 34.650,00)
                aio = _deger_ya_da_param(deg, "sgk_aio", k, "aio", "aio_param", tarih)
                prim = _deger_ya_da_param(deg, "sgk_prim_orani", k, "prim", "prim_param", tarih)
                if aio is None or prim is None:
                    uyarilar.append(f"{k['kod']}: SGK asgari işçilik ya da prim oranı yok")
                    continue
                if k.get("aio_indirim"):
                    aio = aio * (1 - vergi.deger("sgk_aio_indirim", tarih))
                if (deg.get("sgk_mod") or k.get("mod")) == "kumulatif":
                    bu = Y(a_top * aio * prim) - o
                else:
                    bu = Y(matrah_bu * aio * prim)
                ek.update(oran=str(aio * prim), aio=str(aio), prim=str(prim))
            elif tip == "gecikme":
                # gecikme cezası: `cezalar` (tur=gecikme) — gün × günlük oran × sözleşme bedeli ya da kayıttaki tutar; tavan = oran × bedel
                gunluk = D(k.get("gunluk_oran")) if k.get("gunluk_oran") is not None else None
                toplam = SIFIR
                for c in cezalar:
                    if c.get("tutar") not in (None, ""):
                        toplam += D(c["tutar"]) if (c.get("para") or "TL") == p else SIFIR
                    elif c.get("gun") and gunluk is not None:
                        toplam += D(c["gun"]) * gunluk * bedel_p
                    elif c.get("gun"):
                        uyarilar.append(f"{k['kod']}: günlük ceza oranı tanımlı değil ({c.get('konu')})")
                if k.get("tavan_oran") is not None:
                    tavan_t = bedel_p * D(k["tavan_oran"])
                    if toplam > tavan_t:
                        uyarilar.append(f"{k['kod']} ({p}): ceza tavanı (%{bicim.sayi(D(k['tavan_oran']) * 100, 0)}) uygulandı")
                        toplam = tavan_t
                bu = Y(toplam) - o
                if gunluk is not None:
                    ek["oran"] = str(gunluk)
            elif tip == "sabit":
                if (k.get("donemsellik") == "ilk" and onceki) or k.get("para", p) != p:
                    bu = SIFIR
                else:
                    bu = D(k.get("tutar")) - o if k.get("donemsellik") == "ilk" else D(k.get("tutar"))
            if bu == 0 and o == 0:
                continue
            satir(k["kod"], k.get("ad") or k["kod"], bu=bu, tip=tip, katman=k.get("katman"), faturaya_girer=bool(k.get("faturaya_girer")),
                  kaynak=k.get("kaynak"), **ek)
            if k.get("faturaya_girer"):
                fg_bu += bu
            else:
                kes_bu += bu
        ozel_bu = sum((D(x.get("tutar")) for x in h.get("ek_kesintiler") or [] if (x.get("para") or "TL") == p), SIFIR) if aylik else SIFIR
        if ozel_bu or _onceki_kalem(onceki, p, "ozel"):  # aya özel elle kesinti (açıklamalı); oran değişince silinmez
            satir("ozel", "Aya özel kesintiler", bu=Y(ozel_bu), tip="ozel", aciklamalar=[x.get("aciklama") for x in h.get("ek_kesintiler") or []
                                                                                   if (x.get("para") or "TL") == p and D(x.get("tutar"))])
            kes_bu += Y(ozel_bu)
        satir("fatura", "Fatura tutarı (KDV dahil, tevkifat düşülmüş)" if konum == "brut" else "Fatura matrahı", bu=a_bu + kdv_bu - fg_bu)
        satir("kesinti_toplami", "Kesintiler toplamı", bu=kes_bu + fg_bu)
        net_bu = a_bu + kdv_bu - fg_bu - kes_bu
        satir("net", "Net hakediş" if konum == "brut" else "Net (KDV hariç)", bu=net_bu)
        if konum == "net" and (kdv or _onceki_kalem(onceki, p, "kdv_net")):
            kdv_net_bu = Y(net_bu * kdv)
            satir("kdv_net", f"KDV %{bicim.sayi(kdv * 100, 0)} (net üzerinden)", bu=kdv_net_bu)
            odenecek_bu = net_bu + kdv_net_bu
        else:
            odenecek_bu = net_bu
        satir("odenecek", "Ödenecek tutar", bu=odenecek_bu)
        vk = D(deg.get("vergi_kaybi") or 0)
        if vk:
            satir("vergi_kaybi", f"Vergi kaybı (bilgi, %{bicim.sayi(vk * 100, 0)})", Y((a_top - resmi_maas_top) * vk), bilgi=True, oran=str(vk))
        paralar[p] = {"kalemler": kalemler}
        av = avans_durumu(s["id"], p, {"paralar": paralar}, kadar)
        if av:
            paralar[p]["avans"] = av

    return {"surum": 1, "hakedis_id": h.get("id"), "sozlesme_id": s["id"], "no": h.get("no"), "tur": h.get("tur"), "tarih": tarih,
            **({"akis": "aylik", "ay": h.get("ay")} if aylik else {}),
            "donem": ay, "onceki_no": (onceki or {}).get("no"), "hesap_zamani": datetime.now().isoformat(timespec="seconds"),
            "kdv_konumu": konum, "satirlar": satirlar, "paralar": paralar, "uyarilar": list(dict.fromkeys(uyarilar)),
            "kesinti_katmanlari": {k["kod"]: k.get("katman") for k in ks["kesintiler"]}}


def deger(agac, para, kod, alan="toplam"):
    """Ağaçtan tek değer (Decimal): deger(agac, "TL", "odenecek", "bu")."""
    x = next((k for k in agac["paralar"].get(para, {}).get("kalemler", []) if k["kod"] == kod), None)
    return D(x[alan]) if x else SIFIR
