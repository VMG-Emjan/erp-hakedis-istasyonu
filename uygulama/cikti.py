"""H6 / H8 — Çıktı bağlamı: hesap ağacını (`hakedis.hesapla`) ve kayıtları Örnek Yapı hakediş belgesinin düzenine dizer —
taşeron (`taseron_baglami`, R6) ve idari (`idari_baglami`, Örnek Yapı → işveren; karma parada para birimi başına KAPAK / İCMAL).
Excel (`excel_motoru`) ve HTML / PDF önizleme AYNI bağlamı kullanır.

Burada para HESAPLANMAZ (CLAUDE.md Asla: çıktıya özel hesap yok): tutarlar ağaçtan, liste seçimi `hakedis.liste_kayitlari`'ndan,
metraj satır miktarı `metraj.satir_miktari`'ndan gelir. Yapılan yalnız seçme, sıralama, etiketleme ve biçim türüdür (Decimal / tarih).
"""
from datetime import date
from decimal import Decimal

from . import bicim, db, hakedis, kural, metraj, numara, puantaj
from .sozlesme import ANALIZ_BLOKLARI, analiz, onizleme

AYLAR = ["OCAK", "ŞUBAT", "MART", "NİSAN", "MAYIS", "HAZİRAN", "TEMMUZ", "AĞUSTOS", "EYLÜL", "EKİM", "KASIM", "ARALIK"]
PARA = "TL"  # Örnek Yapı taşeron şablonu yalnız TL (R5 §5)

# Örnek Yapı R5 KAPAK etiketleri (ağaç kodu → belge etiketi)
KAPAK_ETIKET = {"imalat": "HAKEDİŞ TUTARI (KDV HARİÇ)", "ihzarat": "İHZARAT TUTARI", "ilave": "İLAVE YAPILAN İŞLER",
                "A": "TOPLAM HAKEDİŞ BEDELİ", "kdv_dahil": "HAKEDİŞ TUTARI (KDV DAHİL)", "fatura": "HAKEDİŞ TUTARI (KDV DAHİL)", "kesinti_toplami": "Kesintiler Toplamı",
                "net": "HAKEDİŞ TUTARI (KESİNTİLER SONRASI)", "odenecek": "TAŞERONA ÖDENECEK NET HAKEDİŞ TUTARI"}


def D(x):
    return Decimal(str(x)) if x not in (None, "") else None


def _tarih(t):
    try:
        return date.fromisoformat(str(t)[:10]) if t else None
    except ValueError:
        return None


def donem_metni(ay):
    """'2026-04' → '(NİSAN 2026)'."""
    try:
        y, a = str(ay).split("-")[:2]
        return f"({AYLAR[int(a) - 1]} {y})"
    except (ValueError, IndexError):
        return ""


def _kalemler(agac, para=PARA):
    return {k["kod"]: k for k in ((agac.get("paralar") or {}).get(para) or {}).get("kalemler", [])}


def _uclu(k):
    return {"onceki": D((k or {}).get("onceki")) or Decimal(0), "bu": D((k or {}).get("bu")) or Decimal(0),
            "toplam": D((k or {}).get("toplam")) or Decimal(0)}


PARA_BICIMI = {"TL": '#,##0.00\\ "TL"', "USD": '#,##0.00\\ "$"', "EUR": '#,##0.00\\ "€"'}


def kapak_satirlari(agac, para=PARA, odenecek="TAŞERONA ÖDENECEK NET HAKEDİŞ TUTARI"):
    """KAPAK hesap tablosu: ağaçtaki ödeme kalemleri Örnek Yapı sırasıyla (sıra no, grup, etiket, önceki / bu / kümülatif)."""
    K = _kalemler(agac, para)
    satirlar, sira = [], {}

    def ekle(kod, tur, grup=None, ad=None, etiket=None, genis=False):
        k = K[kod]
        sira[kod] = len(satirlar) + 1
        s = {"sira": sira[kod], "kod": kod, "tur": tur, "grup": grup, "etiket": etiket,
             "ad_dar": None if genis else (ad or KAPAK_ETIKET.get(kod) or bicim.buyuk(k["ad"])),
             "ad_genis": (ad or KAPAK_ETIKET.get(kod) or bicim.buyuk(k["ad"])) if genis else None, "genis": genis, **_uclu(k)}
        s["ad"] = s["ad_dar"] or s["ad_genis"]
        satirlar.append(s)

    def iki(n):
        return f"{n:02d}"

    G1 = "İMALAT - İHZARAT TUTARI"
    for kod in ("imalat", "ihzarat", "ilave"):
        if kod in K:
            ekle(kod, "normal", G1)
    ekle("A", "toplam", G1, etiket="(" + "+".join(iki(sira[k]) for k in ("imalat", "ihzarat", "ilave") if k in sira) + ")")
    brut = "kdv" in K
    if brut:
        ekle("kdv", "normal", G1, ad=bicim.buyuk(K["kdv"]["ad"]))
        dahil = "kdv_dahil" if "kdv_dahil" in K else "fatura"  # H7 öncesi saklı ağaçta kdv_dahil yok
        ekle(dahil, "toplam", G1, etiket=f"({iki(sira['A'])}+{iki(sira['kdv'])})")
    kesintiler = [k for k in K.values() if k.get("tip")]
    for k in kesintiler:
        ekle(k["kod"], "kesinti", "KESİNTİLER", ad=bicim.buyuk(k["ad"]), etiket=D(k.get("oran")) if k.get("tip") == "yuzde" else None)
    ekle("kesinti_toplami", "toplam", "KESİNTİLER",
         etiket="(" + "+".join(iki(sira[k["kod"]]) for k in kesintiler) + ")" if kesintiler else None)
    if "vergi_kaybi" in K:
        rm = next((k["kod"] for k in kesintiler if k.get("kaynak") == "resmi_maaslar"), None) or ("resmi_maas" if "resmi_maas" in sira else None)
        ekle("vergi_kaybi", "bilgi", ad="VERGİ KAYIPLARI (bilgi)", etiket=D(K["vergi_kaybi"].get("oran")))
        satirlar[-1]["aciklama"] = f"({iki(sira['A'])}-{iki(sira[rm])})" if rm else None
    n_imalat = sum(1 for s in satirlar if s["grup"] == G1)
    if n_imalat < 4:  # dikey grup etiketi kısa blokta okunmaz (R5: 5 satır)
        for s in satirlar:
            if s["grup"] == G1:
                s["grup"] = "İMALAT"
    ust = sira.get("kdv_dahil") or sira.get("fatura") if brut else sira["A"]
    if "kdv_net" in K:
        ekle("net", "toplam", etiket=f"({iki(ust)}-{iki(sira['kesinti_toplami'])})")
        ekle("kdv_net", "normal", ad=bicim.buyuk(K["kdv_net"]["ad"]))
        ekle("odenecek", "net", ad=odenecek, genis=True, etiket=f"({iki(sira['net'])}+{iki(sira['kdv_net'])})")
    else:
        ekle("odenecek", "net", ad=odenecek, genis=True, etiket=f"({iki(ust)}-{iki(sira['kesinti_toplami'])})")
    return satirlar


def _kesinti_kodu(agac, kaynak, sozlesme, para=PARA):
    """Liste kesintisinin ağaçtaki kodu. H6 öncesi saklı ağaçta `kaynak` alanı yok → sözleşmenin kural setinden (yalnız eşleme)."""
    kod = next((k["kod"] for k in _kalemler(agac, para).values() if k.get("kaynak") == kaynak), None)
    if kod is None:
        kodlar = {k["kod"] for k in kural.coz(sozlesme, agac.get("tarih") or sozlesme.get("tarih"))["kesintiler"] if k.get("kaynak") == kaynak}
        kod = next((k for k in _kalemler(agac, para) if k in kodlar), None)
    return kod


def taseron_baglami(h):
    """Örnek Yapı taşeron hakedişi (R6) bağlamı. Onaylı hakedişte saklı hesap kullanılır (hakedis.hesapla)."""
    agac = hakedis.hesapla(h)
    s = db.getir("sozlesmeler", h["sozlesme_id"])
    proje = db.getir("projeler", s.get("proje_id")) or {}
    taraf = db.getir("taraflar", s.get("karsi_taraf_id")) or {}
    profil = db.ayar_getir("profil") or {}
    K = _kalemler(agac)
    ay = agac.get("donem") or str(h.get("tarih") or "")[:7]
    uyarilar = list(agac.get("uyarilar") or [])
    for p in agac.get("paralar") or {}:
        if p != PARA:
            uyarilar.append(f"Örnek Yapı taşeron şablonu yalnız TL: {p} tutarları bu çıktıda yok")

    # İCMAL + metraj sayfaları
    kalem_tutar = onizleme(s)["kalem_tutar"]
    icmal, ilave, sayfalar = [], [], []
    for r in agac["satirlar"]:
        tutar = (r.get("tutar") or {}).get(PARA) or {}
        satir = {"poz_no": r.get("poz_no"), "tanim": r.get("tanim"), "birim": r.get("birim"), "bf": D((r.get("bf") or {}).get(PARA)),
                 "sozlesme_miktari": D(r.get("sozlesme_miktari")) or None,
                 "sozlesme_tutari": D((kalem_tutar.get(r["uid"]) or {}).get(PARA)) or None,
                 "miktar": {a: D(r["miktar"][a]) for a in ("onceki", "bu", "toplam")},
                 "tutar": {a: D(tutar.get(a)) or Decimal(0) for a in ("onceki", "bu", "toplam")}, "kaynak": r.get("kaynak")}
        if r.get("grup") in hakedis.IMALAT_GRUPLARI:
            satir["sira"] = len(icmal) + 1
            icmal.append(satir)
            sayfa = _metraj_sayfasi(s, h, r, ay, satir)
            if sayfa:
                sayfalar.append(sayfa)
        elif any(satir["miktar"].values()):  # hiç girilmemiş ilave kalem listelenmez
            satir["sira"] = len(ilave) + 1
            satir["miktar_toplam"], satir["tutar_toplam"] = satir["miktar"]["toplam"], satir["tutar"]["toplam"]
            ilave.append(satir)
    for i, sy in enumerate(sayfalar):
        sy["ad"] = str(i + 1)
        sy["sayfa_no"] = i + 1

    # listeler (seçim hakedis.liste_kayitlari ile — hesapla ile aynı)
    diger = []
    for k in hakedis.liste_kayitlari("kesinti_kayitlari", s, h, PARA, ay):
        diger.append({"sira": len(diger) + 1, "tarih": _tarih(k.get("belge_tarihi") or k.get("tarih")), "belge_no": k.get("belge_no"),
                      "firma": k.get("firma"), "aciklama": k.get("aciklama"), "hakedis_no": k.get("kesilecek_hakedis_no"),
                      "miktar": D(k.get("miktar")), "birim": k.get("birim"), "birim_bedel": D(k.get("birim_bedel")), "tutar": D(k.get("tutar"))})
    resmi = []
    for rm in hakedis.liste_kayitlari("resmi_maaslar", s, h, PARA, ay):
        for x in rm.get("satirlar") or []:
            resmi.append({"sira": len(resmi) + 1, "kisi_kod": x.get("kisi_kod"), "ay": _tarih(f"{rm.get('ay')}-01") if rm.get("ay") else None,
                          "prim_gunu": D(x.get("prim_gunu")), "gunluk": D(x.get("gunluk")), "tutar": D(x.get("tutar")),
                          "aciklama": f"{rm.get('kesilecek_hakedis_no')} nolu hakedişte" if rm.get("kesilecek_hakedis_no") else None})

    # puantaj (≤ dönem ayı, son 12 ay) — kişi kodlu
    aylar = sorted({p.get("ay") for p in puantaj.kayitlar(s["id"]) if (p.get("ay") or "") <= ay})[-12:]
    kisiler = {}
    for a in aylar:
        for kod, g in puantaj.kisi_gunleri(s["id"], a).items():
            kisiler.setdefault(kod, {})[a] = g
    puantaj_satirlari = [{"sira": i + 1, "kisi_kod": kod, "toplam": sum(g.values(), Decimal(0)), "g": [g.get(a) for a in aylar]}
                         for i, (kod, g) in enumerate(sorted(kisiler.items()))]

    # avans hareketleri: verilen kayıtlar + her hakedişin mahsubu (onaylılar saklı hesaptan)
    avans_satirlari = []
    for a in sorted((a for a in db.liste("avanslar") if a.get("sozlesme_id") == s["id"] and (a.get("para") or "TL") == PARA),
                    key=lambda a: a.get("tarih") or ""):
        avans_satirlari.append({"aciklama": f"VERİLEN AVANS{' (' + a['arac'] + ')' if a.get('arac') else ''}", "tarih": _tarih(a.get("tarih")),
                                "verilen": D(a.get("tutar"))})
    for x in sorted((x for x in db.liste("hakedisler") if x.get("sozlesme_id") == s["id"] and (x.get("no") or 0) <= (h.get("no") or 0)),
                    key=lambda x: x.get("no") or 0):
        ag = agac if x.get("id") == h.get("id") else hakedis.hesapla(x) if x.get("durum") in hakedis.ONAYLI else None
        m = next((k for k in _kalemler(ag or {}).values() if k.get("tip") == "avans_mahsup"), None)
        if m and D(m["bu"]):
            avans_satirlari.append({"aciklama": f"{x['no']} NOLU HAKEDİŞ KESİNTİSİ" + (f" %{bicim.sayi(D(m['oran']) * 100, 0)}" if m.get("oran") else ""),
                                    "kesinti": D(m["bu"]), "donem": _tarih(x.get("tarih"))})
    for i, a in enumerate(avans_satirlari):
        a["sira"] = i + 1
    avans = ((agac.get("paralar") or {}).get(PARA) or {}).get("avans") or hakedis.avans_durumu(s["id"], PARA, agac) or {}

    kod_diger, kod_rm = _kesinti_kodu(agac, "kesinti_kayitlari", s), _kesinti_kodu(agac, "resmi_maaslar", s)
    notlar = [n for n in [h.get("not")] + uyarilar + [f"Poz {sy['poz_no']}: {sy['not']}" for sy in sayfalar if sy.get("not")] if n][:20]
    no = h.get("no")
    return {
        "firma": profil.get("unvan") or "",
        "is_adi": " - ".join(x for x in (proje.get("kod"), proje.get("ad")) if x),
        "taseron_adi": " - ".join(x for x in (taraf.get("kod"), taraf.get("unvan")) if x),
        "hakedis_no": no, "hakedis_no_metni": f"{no} (KESİN)" if h.get("tur") == "kesin" else no,
        "hakedis_etiketi": numara.hakedis_etiketi(no, h.get("tur") == "kesin") if no else "",
        "sozlesme_no": s.get("no"), "sozlesme_tarihi": _tarih(s.get("tarih")),
        "is_suresi": f"{s['sure_gun']} gün" if s.get("sure_gun") else None,
        "hakedis_tarihi": _tarih(h.get("tarih")), "donem": ay, "donem_metni": donem_metni(ay),
        "durum": h.get("durum"), "onayli": h.get("durum") in hakedis.ONAYLI,
        "sozlesme_bedeli": D((s.get("bedel") or {}).get(PARA)) or Decimal(0),
        "avans": {"verilen": D(avans.get("verilen")), "mahsup": D(avans.get("mahsup")), "kalan": D(avans.get("kalan"))},
        "kapak": kapak_satirlari(agac),
        "icmal": icmal, "icmal_toplam": {"sozlesme": D((s.get("bedel") or {}).get(PARA)) or Decimal(0), **_uclu(K.get("imalat"))},
        "ilave": ilave, "ilave_toplam": _uclu(K.get("ilave")),
        "metraj_sayfalari": sayfalar,
        "diger": diger, "diger_toplam": _uclu(K.get(kod_diger)),
        "resmi": resmi, "resmi_toplam": {**_uclu(K.get(kod_rm)), "gun": sum((r["prim_gunu"] or 0 for r in resmi), Decimal(0))},
        "puantaj_aylari": [_tarih(f"{a}-01") for a in aylar], "puantaj": puantaj_satirlari,
        "puantaj_toplam": sum((x["toplam"] for x in puantaj_satirlari), Decimal(0)),
        "avans_satirlari": avans_satirlari,
        "notlar": [{"sira": i + 1, "metin": n} for i, n in enumerate(notlar)],
        "uyarilar": uyarilar,
        "agac": agac,
    }


def _metraj_sayfasi(s, h, r, ay, icmal_satiri):
    """Poz başına METRAJ RAPORU: metraj defteri satırları (≤ hakediş no) ya da yevmiyede puantaj (kişi × ay, gün işaretleri)."""
    satirlar = []
    if r.get("fiyat_tipi") == "yevmiye":
        for p in puantaj.kayitlar(s["id"]):
            if (p.get("ay") or "") > ay:
                continue
            for x in p.get("satirlar") or []:
                if x.get("kalem_uid") != r["uid"]:
                    continue
                gun = puantaj.satir_gunu(x)
                satirlar.append({"aciklama": f"{p['ay']} · {x.get('kisi_kod')}", "adet": gun, "cogu": gun,
                                 "gunler": [D((x.get("gunler") or {}).get(str(g))) for g in range(1, 32)]})
        toplam = puantaj.yevmiye_gunu(s["id"], r["uid"], ay)
    else:
        m = metraj.kayit(s["id"], r["uid"]) or {}
        for x in m.get("satirlar") or []:
            if x.get("ay") or (x.get("ilk_hakedis_no") is not None and x["ilk_hakedis_no"] > (h.get("no") or 0)):  # aylık satır eski çıktıya sızmaz
                continue
            mik = metraj.satir_miktari(x)
            ek = [bicim.sayi(D(c), 4).rstrip("0").rstrip(",") for c in ([x["oran"]] if x.get("oran") not in (None, "") else []) + list(x.get("carpanlar") or [])]
            satirlar.append({"aciklama": (("DÜŞÜLEN " if x.get("dusulen") and not bicim.kucuk(x.get("aciklama") or "").startswith("düşülen") else "")
                                          + (x.get("aciklama") or "") + (f" (× {' × '.join(ek)})" if ek else "")),
                             "benzer": D(x.get("benzer")), "adet": D(x.get("adet")), "boy": D(x.get("boy")), "en": D(x.get("en")),
                             "yuk": D(x.get("yuk")), "azi": -mik if mik < 0 else None, "cogu": mik if mik >= 0 else None})
        toplam = metraj.kalem_toplami(s["id"], r["uid"], en_fazla_no=h.get("no")) if m else Decimal(0)
    if not satirlar and not D(r["miktar"]["toplam"]):
        return None
    azi = sum((x["azi"] or 0 for x in satirlar), Decimal(0))
    cogu = sum((x["cogu"] or 0 for x in satirlar), Decimal(0))
    notlar = []
    if r.get("kaynak") in ("talep", "onay") and D(r["miktar"]["toplam"]) != toplam:
        notlar.append(f"Hakedişe giren kümülatif miktar {bicim.sayi(D(r['miktar']['toplam']), 2)} ({'işveren onayı' if r['kaynak'] == 'onay' else 'elle talep'}); metraj toplamı {bicim.sayi(toplam, 2)}")
    return {"poz_no": r.get("poz_no"), "tanim": r.get("tanim"), "birim": r.get("birim"), "satirlar": satirlar,
            "ara_azi": azi, "ara_cogu": cogu, "toplam": toplam, "not": " · ".join(notlar) or None, "yevmiye": r.get("fiyat_tipi") == "yevmiye"}


# ====================================================================== H8: idari (Örnek Yapı → işveren)

def _ek_form(s, h, isveren, proje, satir, agac):
    """YBF analiz formu / zarar verilen imalat tutanağı. Analiz yoksa bileşenler satır olur."""
    k = next((x for x in s.get("kalemler") or [] if x.get("uid") == satir["uid"]), {})
    an = analiz(k)
    if an["satirlar"]:
        satirlar = [{"sira": a["sira"], "blok": ANALIZ_BLOKLARI.get(a.get("blok"), a.get("blok")), "tanim": a.get("tanim"),
                     "birim": a.get("birim"), "miktar": a["miktar"], "bf": a["bf"], "para": a["para"], "tutar": a["tutar"]} for a in an["satirlar"]]
        toplamlar = [{"ad": f"{ANALIZ_BLOKLARI.get(b, b)} TOPLAMI", "para": p, "tutar": v}
                     for b in ANALIZ_BLOKLARI for p, v in (an["bloklar"].get(b) or {}).items()]
    else:
        satirlar = [{"sira": i + 1, "blok": b.get("anahtar"), "tanim": k.get("tanim"), "birim": k.get("birim"), "miktar": Decimal(1),
                     "bf": D(b.get("bf")), "para": b.get("para"), "tutar": D(b.get("bf"))}
                    for i, b in enumerate(x for x in k.get("bilesenler") or [] if x.get("oran") is None)]
        toplamlar = []
    toplamlar += [{"ad": f"BİRİM FİYAT ({k.get('birim') or ''})", "para": p, "tutar": v} for p, v in an["bf"].items()]
    r = next((x for x in h.get("satirlar") or [] if x.get("kalem_uid") == satir["uid"]), {})
    dg = db.getir("degisiklikler", k.get("degisiklik_id")) if k.get("degisiklik_id") else None
    notlar = []
    if (r.get("onay") or {}).get("karar"):
        notlar.append(f"İşveren kararı: {r['onay']['karar']}" + (f" — {r['onay']['gerekce']}" if r["onay"].get("gerekce") else ""))
    if dg and dg.get("not"):
        notlar.append(dg["not"])
    if an["fark"]:
        notlar.append("Analiz toplamı ile birim fiyat farkı: " + ", ".join(f"{bicim.sayi(v, 4)} {p}" for p, v in an["fark"].items()))
    tutanak = k.get("grup") == "tutanak"
    return {"ad": (k.get("poz_no") or f"EK-{satir['uid']}")[:31], "baslik": "ZARAR VERİLEN İMALAT TUTANAĞI" if tutanak else "YENİ BİRİM FİYAT ANALİZ FORMU",
            "isveren": isveren.get("unvan") or "", "no_tarih": " / ".join(x for x in (k.get("poz_no"), bicim.tarih((dg or {}).get("tarih")) if dg else None) if x),
            "proje_no": proje.get("kod") or "", "proje_adi": proje.get("ad") or "", "yapilacak_is": k.get("tanim"),
            "is_miktari": k.get("is_miktari") or f"{bicim.sayi(D(satir['miktar']['toplam']) or 0, 2)} {k.get('birim') or ''}",
            "sozlesme_no": s.get("no"), "hakedis": numara.hakedis_etiketi(h["no"], h.get("tur") == "kesin") if h.get("no") else "",
            "satirlar": satirlar, "toplamlar": toplamlar, "not": " · ".join(notlar) or None,
            "not_metni": "NOT : " + " · ".join(notlar) if notlar else "NOT :"}


def idari_baglami(h):
    """Örnek Yapı idari hakediş bağlamı (Örnek Yapı → işveren). Para birimi başına KAPAK / İCMAL / SAİR / İLAVE sayfaları; metraj ve ek formlar ortak."""
    agac = hakedis.hesapla(h)
    s = db.getir("sozlesmeler", h["sozlesme_id"])
    proje = db.getir("projeler", s.get("proje_id")) or {}
    isveren = db.getir("taraflar", s.get("karsi_taraf_id")) or {}
    profil = db.ayar_getir("profil") or {}
    ay = agac.get("donem") or str(h.get("tarih") or "")[:7]
    paralar = list((agac.get("paralar") or {}).keys())
    tek = len(paralar) == 1

    def ad(temel, p):
        return temel if tek else f"{temel} ({p})"[:31]

    kalem_tutar = onizleme(s)["kalem_tutar"]
    kapaklar, icmaller, sairler, ilaveler = [], [], [], []
    for p in paralar:
        K = _kalemler(agac, p)
        av = ((agac["paralar"][p]).get("avans") or hakedis.avans_durumu(s["id"], p, agac) or {})
        ortak = {"para": p, "para_bicimi": PARA_BICIMI.get(p), "para_ad": p}
        kapaklar.append({**ortak, "ad": ad("KAPAK", p), "kapak": kapak_satirlari(agac, p, "ÖDENECEK NET HAKEDİŞ TUTARI"),
                         "sozlesme_bedeli": D((s.get("bedel") or {}).get(p)) or Decimal(0),
                         "avans": {"verilen": D(av.get("verilen")), "mahsup": D(av.get("mahsup")), "kalan": D(av.get("kalan"))}})
        icmal, ilave = [], []
        for r in agac["satirlar"]:
            if p not in (r.get("bf") or {}):
                continue
            tutar = (r.get("tutar") or {}).get(p) or {}
            x = {"poz_no": r.get("poz_no"), "tanim": r.get("tanim"), "birim": r.get("birim"), "bf": D(r["bf"][p]),
                 "sozlesme_miktari": D(r.get("sozlesme_miktari")) or None, "sozlesme_tutari": D((kalem_tutar.get(r["uid"]) or {}).get(p)) or None,
                 "miktar": {a: D(r["miktar"][a]) for a in ("onceki", "bu", "toplam")},
                 "tutar": {a: D(tutar.get(a)) or Decimal(0) for a in ("onceki", "bu", "toplam")}}
            if r.get("grup") in hakedis.IMALAT_GRUPLARI:
                x["sira"] = len(icmal) + 1
                icmal.append(x)
            elif any(x["miktar"].values()):
                x["sira"] = len(ilave) + 1
                x["miktar_toplam"], x["tutar_toplam"] = x["miktar"]["toplam"], x["tutar"]["toplam"]
                ilave.append(x)
        icmaller.append({**ortak, "ad": ad("İCMAL", p), "icmal": icmal,
                         "icmal_toplam": {"sozlesme": D((s.get("bedel") or {}).get(p)) or Decimal(0), **_uclu(K.get("imalat"))}})
        if ilave:
            ilaveler.append({**ortak, "ad": ad("İLAVE YAPILAN İŞLER", p), "ilave": ilave, "ilave_toplam": _uclu(K.get("ilave"))})
        kod = _kesinti_kodu(agac, "kesinti_kayitlari", s, p)
        kayitlar = hakedis.liste_kayitlari("kesinti_kayitlari", s, h, p, ay) if kod else []
        if kayitlar:
            sairler.append({**ortak, "ad": ad("SAİR KESİNTİLER", p), "diger_toplam": _uclu(K.get(kod)),
                            "diger": [{"sira": i + 1, "tarih": _tarih(k.get("belge_tarihi") or k.get("tarih")), "belge_no": k.get("belge_no"),
                                       "firma": k.get("firma"), "aciklama": k.get("aciklama"), "hakedis_no": k.get("kesilecek_hakedis_no"),
                                       "miktar": D(k.get("miktar")), "birim": k.get("birim"), "birim_bedel": D(k.get("birim_bedel")),
                                       "tutar": D(k.get("tutar"))} for i, k in enumerate(kayitlar)]})

    sayfalar, ekler = [], []
    for r in agac["satirlar"]:
        if r.get("grup") not in hakedis.IMALAT_GRUPLARI:
            continue
        sy = _metraj_sayfasi(s, h, r, ay, None) if r.get("grup") not in ("ybf", "tutanak") else None  # ek form yerine geçer
        if sy:
            sy["ad"] = (r.get("poz_no") or str(len(sayfalar) + 1))[:31]  # Örnek Yapı idari: sayfa adı = poz no
            sayfalar.append(sy)
        talep = next((x for x in h.get("satirlar") or [] if x.get("kalem_uid") == r["uid"]), {})
        if r.get("grup") in ("ybf", "tutanak") and (D(r["miktar"]["toplam"]) or D((talep.get("talep") or {}).get("toplam_miktar"))):
            ekler.append(_ek_form(s, h, isveren, proje, r, agac))
    adlar = set()
    for i, sy in enumerate(sayfalar):  # benzersiz sayfa adı (ör. iki kalem aynı poz no)
        while sy["ad"] in adlar or sy["ad"] in {e["ad"] for e in ekler}:
            sy["ad"] = f"{sy['ad'][:27]}-{i + 1}"
        adlar.add(sy["ad"])
        sy["sayfa_no"] = i + 1
    uyarilar = list(agac.get("uyarilar") or [])
    notlar = [n for n in [h.get("not")] + uyarilar + [f"Poz {sy['poz_no']}: {sy['not']}" for sy in sayfalar if sy.get("not")] if n][:20]
    no = h.get("no")
    return {
        "belge": "idari", "firma": profil.get("unvan") or "", "isveren_adi": isveren.get("unvan") or isveren.get("kisa") or "",
        "is_adi": " - ".join(x for x in (proje.get("kod"), proje.get("ad")) if x), "taseron_adi": profil.get("unvan") or "",
        "hakedis_no": no, "hakedis_no_metni": f"{no} (KESİN)" if h.get("tur") == "kesin" else no,
        "hakedis_etiketi": numara.hakedis_etiketi(no, h.get("tur") == "kesin") if no else "",
        "sozlesme_no": s.get("no"), "sozlesme_tarihi": _tarih(s.get("tarih")), "is_suresi": f"{s['sure_gun']} gün" if s.get("sure_gun") else None,
        "hakedis_tarihi": _tarih(h.get("tarih")), "donem": ay, "donem_metni": donem_metni(ay),
        "durum": h.get("durum"), "onayli": h.get("durum") in hakedis.ONAYLI, "paralar": paralar, "tek_para": tek,
        "kapaklar": kapaklar, "icmaller": icmaller, "ilaveler": ilaveler, "sairler": sairler,
        "metraj_sayfalari": sayfalar, "ek_formlar": ekler,
        "notlar": [{"sira": i + 1, "metin": n} for i, n in enumerate(notlar)], "uyarilar": uyarilar, "agac": agac,
    }


# ====================================================================== H10: işveren şablonu — Müşteri B (örnek form)
MUSTERI_B_BIRIM = {"M2": "m2", "KG": "kg", "AD": "adet", "SET": "Set", "MTÜL": "mtül", "M3": "m3", "GÜN": "gün"}


def _musteri_b_poz_satirlari(s, h, r, agac, birim):
    """Metraj cetveli satırları: metraj defteri varsa onun satırları (B = ilk hakediş no); yoksa hakediş başına kümülatiften artış
    (onaylılar saklı hesaptan) — toplam her durumda hakedişin kümülatif miktarına eşittir."""
    m = metraj.kayit(s["id"], r["uid"]) or {}
    satirlar = [x for x in m.get("satirlar") or [] if x.get("ilk_hakedis_no") is None or x["ilk_hakedis_no"] <= (h.get("no") or 0)]
    if satirlar and r.get("kaynak") == "metraj":
        return [{"hakedis_no": x.get("ilk_hakedis_no"), "aciklama": x.get("aciklama"), "birim": birim, "benzer": metraj.katsayi(x),
                 "en": D(x.get("en")), "boy": D(x.get("boy")), "yuk": D(x.get("yuk"))} for x in satirlar]
    cikti = []
    for x in sorted((x for x in db.liste("hakedisler") if x.get("sozlesme_id") == s["id"] and (x.get("no") or 0) < (h.get("no") or 0)
                     and x.get("durum") in hakedis.ONAYLI), key=lambda x: x.get("no") or 0):
        sr = next((y for y in hakedis.hesapla(x).get("satirlar") or [] if y["uid"] == r["uid"]), None)
        if sr and D(sr["miktar"]["bu"]):
            cikti.append({"hakedis_no": x["no"], "aciklama": f"{x['no']} nolu hakediş", "birim": birim, "benzer": 1, "boy": D(sr["miktar"]["bu"])})
    if D(r["miktar"]["bu"]):
        cikti.append({"hakedis_no": h.get("no"), "aciklama": f"{h.get('no')} nolu hakediş", "birim": birim, "benzer": 1, "boy": D(r["miktar"]["bu"])})
    return cikti


def musteri_b_baglami(h):
    """Müşteri B “ALT YÜKLENİCİ HAKEDİŞ RAPORU” giriş hücreleri: kapak, Yeşil Defter / Hakediş Rapor kalemleri (formüller işverenin),
    poz başına metraj cetveli, Ödeme Raporu önceki dönem sütunu (Z = önceki onaylının saklı değeri; Müşteri B'de elle yazılıyordu)."""
    agac = hakedis.hesapla(h)
    s = db.getir("sozlesmeler", h["sozlesme_id"])
    proje = db.getir("projeler", s.get("proje_id")) or {}
    profil = db.ayar_getir("profil") or {}
    paralar = list((agac.get("paralar") or {}).keys())
    para = paralar[0] if paralar else "USD"
    uyarilar = list(agac.get("uyarilar") or [])
    if len(paralar) > 1:
        uyarilar.append(f"Müşteri B şablonu tek para birimli; yalnız {para} yazıldı")
    K = _kalemler(agac, para)
    d = db.getir("donemler", h.get("donem_id")) if h.get("donem_id") else None
    kalemler, sayfalar = [], []
    for r in agac["satirlar"]:
        if r.get("grup") not in hakedis.IMALAT_GRUPLARI or para not in (r.get("bf") or {}):
            if r.get("grup") not in hakedis.IMALAT_GRUPLARI and D(r["miktar"]["toplam"]):
                uyarilar.append(f"{r.get('poz_no')}: ilave iş Müşteri B zeyilname bölümüne aktarılmıyor (elle)")
            continue
        i = len(kalemler)
        birim = MUSTERI_B_BIRIM.get(r.get("birim"), r.get("birim"))
        kalemler.append({"sira": i + 1, "poz_no": r.get("poz_no"), "tanim": r.get("tanim"), "birim": birim, "onceki": D(r["miktar"]["onceki"]),
                         "kesif": D(r.get("sozlesme_miktari")), "bf": D(r["bf"][para]), "sayfa": str(i + 1)})
        sayfalar.append({"ad": str(i + 1), "sayfa_no": i + 1, "yd_satir": 9 + i, "satirlar": _musteri_b_poz_satirlari(s, h, r, agac, birim)})
    o = {kod: D((K.get(kod) or {}).get("onceki")) or Decimal(0) for kod in ("imalat", "ilave", "A", "kdv", "fatura", "odenecek")}
    kesinti = {k.get("tip"): k for k in K.values() if k.get("tip")}
    avans = ((agac["paralar"].get(para) or {}).get("avans") or hakedis.avans_durumu(s["id"], para, agac) or {})
    bitis = None
    if s.get("tarih") and s.get("sure_gun"):
        from datetime import timedelta
        bitis = _tarih(s["tarih"]) + timedelta(days=int(s["sure_gun"]))
    return {
        "belge": "musteri_b", "para": para, "firma": profil.get("unvan") or "", "proje": proje.get("ad") or "", "is_kapsami": s.get("is_kapsami") or "",
        "sozlesme_no": s.get("no"), "sozlesme_tutari": D((s.get("bedel") or {}).get(para)) or Decimal(0), "zeyilname": Decimal(0),
        "avans_tutari": D(avans.get("verilen")) or Decimal(0), "is_baslama": _tarih(s.get("tarih")), "is_bitis": bitis,
        "sure": f"{s['sure_gun']} gün" if s.get("sure_gun") else None, "hakedis_no": h.get("no"),
        "donem_bas": _tarih((d or {}).get("bas")), "donem_son": _tarih((d or {}).get("bit")), "tarih": _tarih(h.get("tarih")),
        "kalemler": kalemler, "poz_sayfalari": sayfalar, "sifir": Decimal(0),
        "onceki": {"A1": o["imalat"], "A2": o["ilave"], "A": o["A"], "kdv": o["kdv"], "tev": D((K.get("tevkifat") or {}).get("onceki")) or Decimal(0),
                   "D": o["fatura"], "F": D((K.get("nakit_teminat") or {}).get("onceki")) or Decimal(0),
                   "G": D((kesinti.get("avans_mahsup") or {}).get("onceki")) or Decimal(0),
                   "H": D((K.get("kesin_teminat") or {}).get("onceki")) or Decimal(0), "odenecek": o["odenecek"],
                   **{f"D{i:02d}": Decimal(0) for i in range(1, 13)}},
        "onayli": h.get("durum") in hakedis.ONAYLI, "uyarilar": uyarilar, "agac": agac}


# ====================================================================== R6: sade çıktı ailesi (aylık akış; idari ve taşeron aynı düzen)
BILESEN_AD = {"malzeme": "MALZEME", "iscilik": "İŞÇİLİK"}
SADE_GRUP = {"imalat": "İMALAT - İHZARAT TUTARI", "hakedis": "HAKEDİŞ TUTARI", "kesinti": "KESİNTİLER"}


def _sozlesme_paralari(s, agac):
    """Para birimleri: sözleşme kalemlerinde ilk görülme sırasıyla (referans: G malzeme EUR, H işçilik TL); ağaçta olup kalemde olmayan sona."""
    sira = []
    for k in s.get("kalemler") or []:
        for b in k.get("bilesenler") or []:
            if b.get("para") and b["para"] not in sira:
                sira.append(b["para"])
    return [p for p in sira if p in (agac.get("paralar") or {})] + [p for p in (agac.get("paralar") or {}) if p not in sira]


def _para_basligi(s, p):
    """'MALZEME - EUR' / 'İŞÇİLİK - TL' / 'TUTAR - USD': o paradaki bileşen türlerinden (yalnız etiket)."""
    turler = {b.get("anahtar") for k in s.get("kalemler") or [] for b in k.get("bilesenler") or [] if b.get("para") == p}
    return f"{BILESEN_AD[next(iter(turler))]} - {p}" if len(turler) == 1 and next(iter(turler)) in BILESEN_AD else p


def _sade_kapak(agac, cift):
    """KAPAK satırları — ağaç kalemlerinden SEÇME (toplam / önceki / bu); para sütunları yan yana (t1, t2)."""
    K = {p: _kalemler(agac, p) for p in cift}

    def deg(kod, alan):
        return [D((K[p].get(kod) or {}).get(alan)) for p in cift] + [None] * (2 - len(cift))

    def var(kod):
        return any(kod in K[p] for p in cift)
    satirlar = []

    def ekle(ad, kod, alan, grup, tur="normal", genis=False, zorunlu=True):
        if not zorunlu and not var(kod):
            return
        t1, t2 = deg(kod, alan)
        satirlar.append({"sira": len(satirlar) + 1, "grup": grup, "ad_dar": None if genis else ad, "ad_genis": ad if genis else None,
                         "genis": genis, "tur": tur, "t1": t1, "t2": t2})
    ekle("İmalat tutarı (kümülatif)", "imalat", "toplam", SADE_GRUP["imalat"])
    ekle("İhzarat (kümülatif)", "ihzarat", "toplam", SADE_GRUP["imalat"], zorunlu=False)
    ekle("İlave işler (kümülatif)", "ilave", "toplam", SADE_GRUP["imalat"], zorunlu=False)
    ekle("Toplam (kümülatif)", "A", "toplam", SADE_GRUP["imalat"], "toplam")
    ekle("Önceki hakediş tutar toplamı (düşülen)", "A", "onceki", SADE_GRUP["imalat"])
    ekle("Bu hakediş tutarı (KDV hariç)", "A", "bu", SADE_GRUP["hakedis"], "toplam")
    kdv = next((K[p]["kdv"] for p in cift if "kdv" in K[p]), None)
    if kdv:
        ekle(kdv["ad"], "kdv", "bu", SADE_GRUP["hakedis"])
        ekle("Hakediş tutarı (KDV dahil)", "kdv_dahil", "bu", SADE_GRUP["hakedis"], "toplam", zorunlu=False)
    kodlar = []
    for p in cift:
        for k in ((agac["paralar"].get(p) or {}).get("kalemler") or []):  # pozsuz / boş hakedişte para yok (varsayılan TL) → satır yok
            if k.get("tip") and k["kod"] not in kodlar:
                kodlar.append(k["kod"])
    for kod in kodlar:
        k = next(K[p][kod] for p in cift if kod in K[p])
        if not any(D((K[p].get(kod) or {}).get("bu")) for p in cift):  # bu ay kesilmeyen (ör. ilk ayda kesilmiş damga) satırı basılmaz
            continue
        oran = f" (%{bicim.sayi(D(k['oran']) * 100, 2).rstrip('0').rstrip(',')})" if k.get("oran") and k.get("tip") == "yuzde" else ""
        ekle(f"{k['ad']}{oran}", kod, "bu", SADE_GRUP["kesinti"], "kesinti")
    ekle("Kesintiler toplamı", "kesinti_toplami", "bu", SADE_GRUP["kesinti"], "toplam")
    if var("kdv_net"):
        ekle("Net (KDV hariç)", "net", "bu", SADE_GRUP["kesinti"])
        ekle(next(K[p]["kdv_net"]["ad"] for p in cift if "kdv_net" in K[p]), "kdv_net", "bu", SADE_GRUP["kesinti"])
    ekle("ÖDENECEK NET HAKEDİŞ TUTARI", "odenecek", "bu", None, "net", genis=True)
    return satirlar


def sade_baglami(h, kaydedilmemis=False):
    """Aylık kayıt için KAPAK + İCMAL + poz METRAJ RAPORU (referans `ORNEK 1 NOLU HAKEDIS.xlsx` düzeni). Para ağaçtan; rol adları yöne göre:
    idari → İşveren = karşı taraf, Taşeron = Örnek Yapı; taşeron → İşveren = Örnek Yapı, Taşeron = ekip. Metraj sayfası (R7) bu ay miktarı olan poz başına
    TEK satır (elle girilen hakediş miktarı; ölçü satırları üretimdir), nakli yekûn = ağaç `miktar.onceki`, toplam = ağaç `miktar.toplam`.
    Aylık kayıtta TASLAK damgası yok."""
    agac = hakedis.hesapla(h)
    s = db.getir("sozlesmeler", h["sozlesme_id"])
    proje = db.getir("projeler", s.get("proje_id")) or {}
    karsi = db.getir("taraflar", s.get("karsi_taraf_id")) or {}
    profil = db.ayar_getir("profil") or {}
    ay = agac.get("donem") or h.get("ay")
    idari = s.get("yon") == "idari"
    isveren_adi = (karsi.get("unvan") or karsi.get("kisa") or "") if idari else (profil.get("unvan") or "")
    taseron_adi = (profil.get("unvan") or "") if idari else (karsi.get("unvan") or karsi.get("kisa") or "")
    paralar = _sozlesme_paralari(s, agac)
    ciftler = [paralar[i:i + 2] for i in range(0, len(paralar), 2)] or [["TL"]]
    kalem_tutar = onizleme(s)["kalem_tutar"]
    no = h.get("no")
    kapaklar, icmaller = [], []
    for j, cift in enumerate(ciftler):
        ek = "" if len(ciftler) == 1 else f" ({'-'.join(cift)})"
        bas = {f"b{i + 1}": _para_basligi(s, p) for i, p in enumerate(cift)}
        bicimler = {f"bicim{i + 1}": PARA_BICIMI.get(p) for i, p in enumerate(cift)}
        avans = []
        for p in cift:
            av = (agac["paralar"].get(p) or {}).get("avans")
            if av and D(av.get("verilen")):
                avans.append(f"{bicim.para(D(av['verilen']), p)} (kalan {bicim.para(D(av['kalan']), p)})")
        kapaklar.append({"ad": f"KAPAK{ek}"[:31], "paralar": cift, **bas, **bicimler, "avans_metni": " · ".join(avans) or None,
                         "satirlar": _sade_kapak(agac, cift)})
        icmal = []
        for r in agac["satirlar"]:
            if r.get("grup") not in hakedis.IMALAT_GRUPLARI or not any(p in (r.get("bf") or {}) for p in cift):
                continue
            x = {"sira": len(icmal) + 1, "poz_no": r.get("poz_no"), "tanim": r.get("tanim"), "birim": r.get("birim"),
                 "sozlesme_miktari": D(r.get("sozlesme_miktari")), "miktar": {a: D(r["miktar"][a]) for a in ("onceki", "bu", "toplam")}}
            for i, p in enumerate(cift):
                t = (r.get("tutar") or {}).get(p) or {}
                x[f"bf{i + 1}"] = D((r.get("bf") or {}).get(p))
                x[f"soz{i + 1}"] = D((kalem_tutar.get(r["uid"]) or {}).get(p))
                x[f"t{i + 1}"] = {a: D(t.get(a)) for a in ("onceki", "bu", "toplam")} if t else {}
            icmal.append(x)
        toplam = {}
        for i, p in enumerate(cift):
            toplam[f"soz{i + 1}"] = D((s.get("bedel") or {}).get(p))
            toplam[f"t{i + 1}"] = _uclu(_kalemler(agac, p).get("imalat"))
        basliklar = {}
        for i, p in enumerate(cift):
            basliklar.update({f"h_bf{i + 1}": f"BİRİM\nFİYATI ({p})", f"h_soz{i + 1}": f"SÖZLEŞME\nTUTARI\n({p})",
                              f"h_on{i + 1}": f"ÖNCEKİ HAKEDİŞ TUTARI ({p})", f"h_bu{i + 1}": f"BU HAKEDİŞ TUTARI ({p})",
                              f"h_top{i + 1}": f"TOPLAM\nİMALAT\nTUTARI ({p})"})
        icmaller.append({"ad": f"İCMAL{ek}"[:31], "paralar": cift, **bicimler, **basliklar, "icmal": icmal, "toplam": toplam, "sayfa_no": len(ciftler) + j + 1})

    sayfalar = []
    for r in agac["satirlar"]:  # R7: hakediş miktarı elle → poz başına tek satır (bu ay); ölçü satırları üretimdir, basılmaz
        bu = D(r["miktar"]["bu"]) or Decimal(0)
        if not bu:
            continue
        satirlar = [{"aciklama": f"{donem_metni(ay).strip('()')} hakediş miktarı", "benzer": None, "adet": None, "boy": None, "en": None, "yuk": None,
                     "azi": -bu if bu < 0 else None, "cogu": bu if bu > 0 else None}]
        azi = sum((x["azi"] or 0 for x in satirlar), Decimal(0))
        cogu = sum((x["cogu"] or 0 for x in satirlar), Decimal(0))
        nakli, toplam = D(r["miktar"]["onceki"]) or Decimal(0), D(r["miktar"]["toplam"]) or Decimal(0)
        sayfalar.append({"ad": (r.get("poz_no") or str(len(sayfalar) + 1))[:31], "poz_no": r.get("poz_no"), "tanim": r.get("tanim"), "birim": r.get("birim"),
                         "satirlar": satirlar, "nakli": nakli, "ara_azi": azi, "ara_cogu": cogu, "toplam": toplam,
                         "not": None if nakli + cogu - azi == toplam else f"Toplam {bicim.sayi(toplam, 3)} ≠ nakli + bu ay ({bicim.sayi(nakli + cogu - azi, 3)})"})
    adlar = set()
    for i, sy in enumerate(sayfalar):
        while sy["ad"] in adlar:
            sy["ad"] = f"{sy['ad'][:27]}-{i + 1}"
        adlar.add(sy["ad"])
        sy["sayfa_no"] = 2 * len(ciftler) + i + 1
    uyarilar = list(agac.get("uyarilar") or [])
    notlar = [n for n in [h.get("not")] + [f"Poz {sy['poz_no']}: {sy['not']}" for sy in sayfalar if sy.get("not")] if n]
    return {"belge": "sade", "yon": s.get("yon"), "firma": profil.get("unvan") or "", "tarih_bicimi": "dd.mm.yyyy",
            "firma_kisa": profil.get("kisa") or bicim.buyuk(" ".join((profil.get("unvan") or "").split()[:2])), "isveren_adi": isveren_adi, "taseron_adi": taseron_adi,
            "is_adi": " - ".join(x for x in (proje.get("kod"), proje.get("ad")) if x), "hakedis_no": no, "hakedis_no_metni": f"{no} Nolu", "hakedis_etiketi": f"{numara.hakedis_etiketi(no, False)} {donem_metni(ay)}" if no else "",
            "sozlesme_no": s.get("no"), "sozlesme_tarihi": _tarih(s.get("tarih")),
            "is_suresi": " – ".join(x for x in (s.get("ise_baslama"), s.get("bitis")) if x) or (f"{s['sure_gun']} gün" if s.get("sure_gun") else None),
            "hakedis_tarihi": _tarih(h.get("tarih")), "donem": ay, "donem_metni": donem_metni(ay), "durum": h.get("durum"),
            "onayli": True, "damga": "KAYDEDİLMEMİŞ ÖNİZLEME" if kaydedilmemis else None, "paralar": paralar,
            "kapaklar": kapaklar, "icmaller": icmaller, "metraj_sayfalari": sayfalar, "not_metni": ("NOT : " + " · ".join(notlar)) if notlar else None,
            "notlar": [{"sira": i + 1, "metin": n} for i, n in enumerate(notlar + uyarilar)][:20], "uyarilar": uyarilar, "agac": agac}
