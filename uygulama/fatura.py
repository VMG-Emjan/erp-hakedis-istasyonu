"""H7 — Satış faturası: onaylı idari hakediş → para birimi başına e-fatura bilgisi (Örnek Yapı e-faturası düzeni).

Tutarların hepsi hesap ağacının BU DÖNEM değerlerinden (`hakedis.hesapla`): Mal Hizmet Toplamı = A, KDV, Tevkifat (faturaya giren
kesinti), Vergiler Dahil = kdv_dahil, Ödenecek = fatura. Dövizde TL karşılıkları `kur.cevir` ile HER TOPLAM AYRI yuvarlanır
(ör. 10.000,00 $ × 40,0000 → TL matrah, KDV, tevkifat ve toplamlar ayrı ayrı yuvarlanır).
Karma sözleşmede (Müşteri A EUR + TL) iki ayrı fatura kesilir. Hakedişin bütün paraları faturalanınca durum onaylı → faturalandı.
Kesintiler (avans, teminat, sair) faturaya girmez; açıklamaya not olarak düşülür.
"""
from datetime import date
from decimal import Decimal

from . import bicim, db, hakedis, kural, kur as kur_, vergi

ALANLAR = ("matrah", "kdv", "tevkifat", "vergiler_dahil", "odenecek")


def _bu(kalemler, kod):
    k = kalemler.get(kod)
    return Decimal(k["bu"]) if k else Decimal(0)


def _tevkifat_bilgisi(s, agac_tarih, kalem):
    """Faturaya giren kesintinin oranı ve e-fatura kodu (parametre kaydından; ör. 4/10 · 601)."""
    tanim = next((k for k in kural.coz(s, agac_tarih)["kesintiler"] if k["kod"] == kalem["kod"]), {})
    kod, kesir = None, None
    if tanim.get("param"):
        try:
            p = vergi.kayit(tanim["param"], agac_tarih)
            kod = p.get("kod")
            if isinstance(p.get("deger"), dict):
                kesir = f"{p['deger']['pay']}/{p['deger']['payda']}"
        except KeyError:
            pass
    oran = Decimal(kalem["oran"]) if kalem.get("oran") else None
    return {"oran": kesir or (f"%{bicim.sayi(oran * 100, 0)}" if oran is not None else None), "kod": kod}


def mevcut(hakedis_id, para=None):
    return [f for f in db.liste("faturalar") if f.get("hakedis_id") == hakedis_id and f.get("yon") == "satis"
            and f.get("tip") in ("TEVKIFAT", "SATIS") and (para is None or f.get("para") == para)]


def taslak(h, para, tarih=None, kur=None):
    """Kaydedilmemiş fatura (sözlük). Onaylı idari hakediş gerekir; aylık akışta kayıtlı aylık hakediş yeter (onay adımı yok, sahte onay yazılmaz)."""
    if h.get("durum") not in hakedis.ONAYLI and not hakedis.aylik_mi(h):
        raise PermissionError("Fatura yalnız onaylı hakedişten kesilir (önce “Onayla”)")
    s = db.getir("sozlesmeler", h["sozlesme_id"]) or {}
    if s.get("yon") != "idari":
        raise ValueError("Satış faturası yalnız idari hakedişte; taşeron faturası (alış) H13'te")
    agac = hakedis.hesapla(h)
    K = {k["kod"]: k for k in ((agac.get("paralar") or {}).get(para) or {}).get("kalemler", [])}
    if not K:
        raise ValueError(f"Bu hakedişte {para} tutarı yok")
    tarih = str(tarih or date.today().isoformat())[:10]
    fg = [k for k in K.values() if k.get("faturaya_girer")]
    matrah, kdv = _bu(K, "A"), _bu(K, "kdv")
    tev = sum((Decimal(k["bu"]) for k in fg), Decimal(0))
    dahil = _bu(K, "kdv_dahil") if "kdv_dahil" in K else matrah + kdv  # H7 öncesi saklı ağaç (kdv_dahil satırı yok)
    t = {"yon": "satis", "sozlesme_id": s["id"], "hakedis_id": h["id"], "para": para, "tarih": tarih,
         "tip": "TEVKIFAT" if tev else "SATIS",
         "aciklama": f"{h.get('no')} NOLU{' (KESİN)' if h.get('tur') == 'kesin' else ''} HAKEDİŞ BEDELİ",
         "matrah": float(matrah), "kdv": float(kdv), "kdv_orani": (K.get("kdv") or {}).get("oran"),
         "tevkifat": ({**_tevkifat_bilgisi(s, agac.get("tarih"), fg[0]), "tutar": float(tev)} if tev else None),
         "vergiler_dahil": float(dahil), "fatura_tutari": float(_bu(K, "fatura")), "uyarilar": []}
    t["odenecek"] = t["fatura_tutari"]
    kesintiler = [k for k in K.values() if k.get("tip") and not k.get("faturaya_girer") and Decimal(k["bu"])]
    if kesintiler:
        t["not"] = "Hakedişten kesilecekler (faturaya girmez): " + " · ".join(f"{k['ad']} {bicim.para(Decimal(k['bu']), para)}" for k in kesintiler)
    if para != "TL":
        kk = kural.coz(s, tarih)["degerler"].get("kur_kurali") or {}
        if kur is not None:
            deger, kayit = Decimal(str(kur)), None
        else:
            deger, kayit = kur_.bul(para, tarih, kk.get("kaynak")) if kk.get("kaynak") else (None, None)
            if deger is None:
                deger, kayit = kur_.bul(para, tarih)
                if kayit and kk.get("kaynak"):
                    t["uyarilar"].append(f"Sözleşme kur kuralı {kk['kaynak']}; bu kaynaktan kayıt yok, {kayit.get('kaynak')} kullanıldı")
        if deger is not None and kk.get("tavan") is not None and deger > Decimal(str(kk["tavan"])):
            t["uyarilar"].append(f"Kur tavanı uygulandı: {bicim.sayi(deger, 4)} → {bicim.sayi(Decimal(str(kk['tavan'])), 4)} (sözleşme)")
            deger, kayit = Decimal(str(kk["tavan"])), None
        if deger is None:
            t["uyarilar"].append(f"{para} kuru yok ({tarih}) — TL karşılıkları için kur girin")
        else:
            t["kur"] = {"deger": float(deger), "tarih": (kayit or {}).get("tarih") or tarih, "kaynak": (kayit or {}).get("kaynak") or "elle"}
            if kayit and kayit.get("tarih") != tarih:
                t["uyarilar"].append(f"Kur {kayit['tarih']} tarihli ({kayit.get('kaynak')}); fatura tarihi {tarih}")
            tl = {"matrah": matrah, "kdv": kdv, "tevkifat": tev, "vergiler_dahil": dahil, "odenecek": Decimal(str(t["fatura_tutari"]))}
            t["tl"] = {a: float(kur_.cevir(v, deger)) for a, v in tl.items()}
    if not matrah and not kdv:
        t["uyarilar"].append(f"Bu dönem {para} tutarı 0 — fatura kesilmez")
    if mevcut(h["id"], para):
        t["uyarilar"].append(f"{para} faturası zaten kesilmiş: {', '.join(f.get('no') or '?' for f in mevcut(h['id'], para))}")
    return t


def kes(h, para, no, tarih=None, kur=None):
    """Faturayı kaydeder. Aynı hakediş + para için ikinci fatura → FileExistsError. Bütün paralar faturalanınca durum → faturalandı."""
    if not (no or "").strip():
        raise ValueError("Fatura numarası gerekli (e-fatura no, ör. FTR2026000000001)")
    if mevcut(h["id"], para):
        raise FileExistsError(f"{h.get('no')} nolu hakedişin {para} faturası zaten kayıtlı")
    t = taslak(h, para, tarih, kur)
    if not t["matrah"] and not t["kdv"]:
        raise ValueError(f"Bu dönem {para} tutarı 0 — fatura kesilmez")
    if para != "TL" and not t.get("kur"):
        raise ValueError(t["uyarilar"][0])
    if any(f.get("no") == no.strip() for f in db.liste("faturalar")):
        raise FileExistsError(f"{no} numaralı fatura zaten var")
    t.pop("uyarilar", None)
    kayit = db.kaydet("faturalar", {**t, "no": no.strip()})
    if kayit.get("kur") and kayit["kur"].get("kaynak") == "elle" and not kur_.bul(para, kayit["tarih"])[1]:
        db.kaydet("kurlar", {"tarih": kayit["tarih"], "para": para, "deger": kayit["kur"]["deger"], "kaynak": "fatura",
                             "not": f"fatura {kayit['no']}"})
    paralar = [p for p, x in (hakedis.hesapla(h).get("paralar") or {}).items()
               if any(k["kod"] in ("A", "kdv") and Decimal(k["bu"]) for k in x.get("kalemler", []))]
    if h.get("durum") == "onayli" and all(mevcut(h["id"], p) for p in paralar):  # aylık kayıt “kayıtlı” kalır
        db.kaydet("hakedisler", {**h, "durum": "faturalandi"})
    return kayit


def farklar(h):
    """Kesilmiş faturalar ↔ hakedişin GÜNCEL hesabı (aylık akışta geçmiş ay düzeltmesi tutarı değiştirebilir). Fatura YENİDEN YAZILMAZ;
    fark yalnız gösterilir: [{no, para, fatura_matrah, guncel_matrah, fark}]."""
    sonuc = []
    fs = mevcut(h["id"])
    if not fs:
        return sonuc
    agac = hakedis.hesapla(h)
    for f in fs:
        K = {k["kod"]: k for k in ((agac.get("paralar") or {}).get(f["para"]) or {}).get("kalemler", [])}
        guncel = _bu(K, "A")
        eski = Decimal(str(f.get("matrah") or 0))
        if guncel != eski:
            sonuc.append({"no": f.get("no"), "para": f["para"], "fatura_matrah": str(eski), "guncel_matrah": str(guncel), "fark": str(guncel - eski)})
    return sonuc
