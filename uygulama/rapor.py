"""H14 — Yönetim raporları: proje marjı, aylık nakit projeksiyonu, muhasebe dışa aktarımı (taslak fiş).

Hesap yok, okuma var: tutarlar onaylı hakedişlerin SAKLI ağaçlarından (`hakedis.hesapla`), faturalardan ve `tahsilat` modülünden.
Döviz → TL yalnız rapor TOPLAMINDA, `kur.bul` (tarihteki en yakın kayıt) ile ve “TL karşılığı (tahmini)” diye işaretli; belge tutarları
kendi para biriminde kalır.

Muhasebe fişi TASLAKTIR: hesap kodları Tek Düzen Hesap Planı varsayılanı (profil `muhasebe_hesaplari` ile ezilir); tevkifatlı satışta
satıcının 391'i KDV − tevkifat, alıcıdan alacak (120) matrah + KDV − tevkifat. Kesinti mahsupları (avans 340, teminat 126, sair 770) ve
taşeron gideri (740 / 320) muhasebe teyidi bekler.
"""
import csv
import io
from datetime import date
from decimal import Decimal

from . import bicim, db, hakedis, kur, tahsilat

SIFIR = Decimal(0)
HESAPLAR = {"alicilar": "120", "satis": "600", "hesaplanan_kdv": "391", "banka": "102", "alinan_avans": "340", "verilen_teminat": "126",
            "sair_gider": "770", "hizmet_maliyeti": "740", "saticilar": "320", "alinan_teminat": "326", "personel": "335", "diger_gelir": "649",
            "kambiyo_kari": "646", "kambiyo_zarari": "656", "indirilecek_kdv": "191"}


def _D(x):
    return Decimal(str(x)) if x not in (None, "") else SIFIR


def _son_onayli(sozlesme_id):
    """Son geçerli hakediş: onay akışında son onaylı (no); aylık akışta son AY kaydı (kayıtlı, onaysız — canlı ağaç)."""
    aylik = hakedis.aylik_kayitlar(sozlesme_id)
    if aylik:
        return aylik[-1]
    return max((h for h in db.liste("hakedisler") if h.get("sozlesme_id") == sozlesme_id and h.get("durum") in hakedis.ONAYLI
                and h.get("tur") != "teminat_iadesi"), key=lambda h: h.get("no") or 0, default=None)


def _tl(tutar, para, tarih):
    if para == "TL":
        return tutar, None
    k, _ = kur.bul(para, tarih)
    return (bicim.yuvarla(tutar * k), k) if k else (None, None)


def marj(bugun=None):
    """Proje başına: idari gelir (onaylı kümülatif A) ↔ taşeron maliyeti (onaylı kümülatif A), para başına + TL karşılığı (tahmini);
    kalem eşlemesi (`esleme`) olan taşeron kalemlerinde birim marj (idari BF'nin aynı para bileşeni − taşeron BF)."""
    bugun = str(bugun or date.today().isoformat())[:10]
    projeler = []
    sozlesmeler = db.liste("sozlesmeler")
    for p in db.liste("projeler"):
        ss = [s for s in sozlesmeler if s.get("proje_id") == p["id"]]
        gelir, gider, eksik_kur = {}, {}, []
        for s in ss:
            h = _son_onayli(s["id"])
            if not h:
                continue
            for para, x in (hakedis.hesapla(h).get("paralar") or {}).items():
                a = next((_D(k["toplam"]) for k in x.get("kalemler", []) if k["kod"] == "A"), SIFIR)
                hedef = gelir if s.get("yon") == "idari" else gider
                hedef[para] = hedef.get(para, SIFIR) + a
        if not gelir and not gider:
            continue
        tl_gelir, tl_gider = SIFIR, SIFIR
        for d, top in ((gelir, "g"), (gider, "c")):
            for para, v in d.items():
                t, k = _tl(v, para, bugun)
                if t is None:
                    eksik_kur.append(para)
                    continue
                if top == "g":
                    tl_gelir += t
                else:
                    tl_gider += t
        kalemler = []
        for s in (x for x in ss if x.get("yon") == "taseron"):
            for k in s.get("kalemler") or []:
                for e in k.get("esleme") or []:
                    ust = next((x for x in sozlesmeler if x["id"] == e.get("sozlesme_id")), None)
                    uk = next((x for x in (ust or {}).get("kalemler") or [] if x.get("uid") == e.get("kalem_uid")), None)
                    if not uk:
                        continue
                    from .sozlesme import kalem_bf
                    bf_t, bf_i = kalem_bf(k), kalem_bf(uk)
                    for para, v in bf_t.items():
                        if para in bf_i:
                            satis = bf_i[para] * _D(e.get("oran") or 1)
                            kalemler.append({"taseron_sozlesme": s.get("no"), "poz": k.get("poz_no"), "tanim": k.get("tanim"),
                                             "idari_poz": uk.get("poz_no"), "para": para, "idari_bf": str(satis), "taseron_bf": str(v),
                                             "birim_marj": str(satis - v), "marj_orani": str(((satis - v) / satis).quantize(Decimal("0.0001"))) if satis else None})
        projeler.append({"proje": p.get("kod"), "ad": p.get("ad"), "gelir": {k: str(v) for k, v in gelir.items()},
                         "gider": {k: str(v) for k, v in gider.items()}, "tl_gelir": str(tl_gelir), "tl_gider": str(tl_gider),
                         "tl_marj": str(tl_gelir - tl_gider) if gider else None,
                         "tl_marj_orani": str(((tl_gelir - tl_gider) / tl_gelir).quantize(Decimal("0.0001"))) if tl_gelir and gider else None,
                         "not": None if gider else "onaylı taşeron hakedişi yok — maliyet kaydı yok",
                         "eksik_kur": sorted(set(eksik_kur)), "kalemler": kalemler, "demo": p.get("demo")})
    return {"bugun": bugun, "projeler": projeler,
            "not": "Brüt marj = idari gelir − taşeron hakedişi (işçilik); malzeme ve genel gider maliyeti bu uygulamada yok. "
                   "TL karşılığı rapor gününe en yakın kurla, tahminidir; belge tutarları kendi para biriminde."}


def nakit(bugun=None, ay_sayisi=6):
    """Aylık nakit projeksiyonu (para başına): giriş = alacak kalanı vade ayında, çıkış = taşeron borcu vade ayında; vadesi geçmiş
    kalan “gecikmiş” sütununda (bugün tahsil / ödeme bekler)."""
    bugun = date.fromisoformat(str(bugun or date.today().isoformat())[:10])
    aylar = []
    y, m = bugun.year, bugun.month
    for _ in range(ay_sayisi):
        aylar.append(f"{y}-{m:02d}")
        y, m = (y + (m == 12), m % 12 + 1)
    tablo = {}

    def ekle(para, sutun, alan, tutar):
        t = tablo.setdefault(para, {s: {"giris": SIFIR, "cikis": SIFIR} for s in ["gecikmis"] + aylar + ["sonra"]})
        t[sutun][alan] += tutar

    for kaynak, alan in ((tahsilat.alacaklar(bugun.isoformat()), "giris"), (tahsilat.borclar(bugun.isoformat()), "cikis")):
        for x in kaynak:
            kalan = _D(x["kalan"])
            if kalan <= 0:
                continue
            v = x.get("vade") or bugun.isoformat()
            sutun = "gecikmis" if v < bugun.isoformat() else v[:7] if v[:7] in aylar else "sonra"
            ekle(x["para"], sutun, alan, kalan)
    return {"bugun": bugun.isoformat(), "sutunlar": ["gecikmis"] + aylar + ["sonra"],
            "tablo": {p: {s: {"giris": str(d["giris"]), "cikis": str(d["cikis"]), "net": str(d["giris"] - d["cikis"])} for s, d in t.items()}
                      for p, t in tablo.items()}}


def _hesaplar():
    return {**HESAPLAR, **((db.ayar_getir("profil") or {}).get("muhasebe_hesaplari") or {})}


def muhasebe_fisleri(bas=None, bit=None):
    """Taslak yevmiye satırları [{tarih, fis, belge, hesap, cari, aciklama, borc, alacak, para, kur, tl_borc, tl_alacak}] — tarih aralığında
    satış faturaları, hakediş kesinti mahsupları, tahsilatlar, taşeron hakedişi gideri ve ödemeleri. Her fiş kendi içinde dengelidir."""
    H = _hesaplar()
    taraflar = {t["id"]: t for t in db.liste("taraflar")}
    sozlesmeler = {s["id"]: s for s in db.liste("sozlesmeler")}
    satirlar = []

    def aralikta(t):
        t = str(t or "")[:10]
        return (not bas or t >= str(bas)[:10]) and (not bit or t <= str(bit)[:10])

    def fis(tarih, no, belge, para, kur_, kalemler, aciklama):
        ilk = len(satirlar)
        for hesap, cari, b, a in kalemler:
            if not b and not a:
                continue
            satirlar.append({"tarih": tarih, "fis": no, "belge": belge, "hesap": hesap, "cari": cari, "aciklama": aciklama,
                             "borc": str(b), "alacak": str(a), "para": para, "kur": str(kur_) if kur_ else "",
                             "tl_borc": str(b) if para == "TL" else str(bicim.yuvarla(b * kur_)) if kur_ else "",
                             "tl_alacak": str(a) if para == "TL" else str(bicim.yuvarla(a * kur_)) if kur_ else ""})
        if para != "TL" and kur_:  # satır satır çevrim TL'de kuruş kaydırabilir → fark kambiyo satırıyla (yalnız TL) kapatılır
            fark = sum((_D(s["tl_borc"]) - _D(s["tl_alacak"]) for s in satirlar[ilk:]), SIFIR)
            if fark:
                satirlar.append({"tarih": tarih, "fis": no, "belge": belge, "hesap": H["kambiyo_kari"] if fark > 0 else H["kambiyo_zarari"], "cari": "",
                                 "aciklama": "kur çevrim yuvarlama farkı", "borc": "0", "alacak": "0", "para": para, "kur": str(kur_),
                                 "tl_borc": str(-fark) if fark < 0 else "0", "tl_alacak": str(fark) if fark > 0 else "0"})

    for f in sorted(db.liste("faturalar"), key=lambda f: (f.get("tarih") or "", f["id"])):
        if f.get("yon") != "satis" or not aralikta(f.get("tarih")):
            continue
        s = sozlesmeler.get(f.get("sozlesme_id")) or {}
        cari = (taraflar.get(s.get("karsi_taraf_id")) or {}).get("kod") or ""
        mat, kdv, tev = _D(f.get("matrah")), _D(f.get("kdv")), _D((f.get("tevkifat") or {}).get("tutar"))
        kur_ = _D((f.get("kur") or {}).get("deger")) or (kur.bul(f["para"], f.get("tarih"))[0] if f["para"] != "TL" else None)
        fis(f["tarih"], f"SF-{f['id']}", f.get("no"), f["para"], kur_,
            [(H["alicilar"], cari, mat + kdv - tev, SIFIR), (H["satis"], cari, SIFIR, mat), (H["hesaplanan_kdv"], "", SIFIR, kdv - tev)],
            f"{s.get('no')} {f.get('aciklama') or ''} (tevkifat {tev})".strip())
        h = db.getir("hakedisler", f.get("hakedis_id")) if f.get("hakedis_id") else None
        if h:  # hakedişten kesilenler: alıcı hesabından mahsup
            K = {k["kod"]: k for k in ((hakedis.hesapla(h).get("paralar") or {}).get(f["para"]) or {}).get("kalemler", [])}
            mahsup = []
            for k in K.values():
                if not k.get("tip") or k.get("faturaya_girer") or not _D(k["bu"]):
                    continue
                hesap = H["alinan_avans"] if k.get("tip") == "avans_mahsup" else H["verilen_teminat"] if "teminat" in k["kod"] else H["sair_gider"]
                mahsup.append((hesap, cari, _D(k["bu"]), SIFIR))
            if mahsup:
                fis(f["tarih"], f"MH-{f['id']}", f.get("no"), f["para"], kur_,
                    mahsup + [(H["alicilar"], cari, SIFIR, sum((x[2] for x in mahsup), SIFIR))], f"{h.get('no')} nolu hakediş kesintileri")
    for o in sorted(db.liste("odemeler"), key=lambda o: (o.get("tarih") or "", o["id"])):
        if not aralikta(o.get("tarih")):
            continue
        cari = (taraflar.get(o.get("taraf_id")) or {}).get("kod") or ""
        t = _D(o.get("tutar"))
        k_, _ = kur.bul(o.get("para"), o.get("tarih")) if o.get("para") != "TL" else (None, None)
        if o.get("yon") == "tahsilat":
            fis(o["tarih"], f"TH-{o['id']}", o.get("no") or "", o.get("para"), k_, [(H["banka"], "", t, SIFIR), (H["alicilar"], cari, SIFIR, t)], "tahsilat")
        else:
            fis(o["tarih"], f"OD-{o['id']}", o.get("no") or "", o.get("para"), k_, [(H["saticilar"], cari, t, SIFIR), (H["banka"], "", SIFIR, t)], "taşeron ödemesi")
    for h in sorted(db.liste("hakedisler"), key=lambda h: (h.get("onay_tarihi") or h.get("tarih") or "", h["id"])):
        s = sozlesmeler.get(h.get("sozlesme_id")) or {}
        if s.get("yon") != "taseron" or h.get("durum") not in hakedis.ONAYLI or not aralikta(h.get("onay_tarihi") or h.get("tarih")):
            continue
        cari = (taraflar.get(s.get("karsi_taraf_id")) or {}).get("kod") or ""
        for para, x in (hakedis.hesapla(h).get("paralar") or {}).items():
            K = {k["kod"]: k for k in x.get("kalemler", [])}
            a = _D((K.get("A") or {}).get("bu"))
            kdv = _D((K.get("kdv") or K.get("kdv_net") or {}).get("bu"))
            satir = [(H["hizmet_maliyeti"], "", a, SIFIR)] + ([(H["indirilecek_kdv"], "", kdv, SIFIR)] if kdv else [])
            kes = []
            for k in K.values():
                if k.get("tip") and _D(k["bu"]):
                    hesap = H["alinan_teminat"] if "teminat" in k["kod"] else H["personel"] if k.get("kaynak") == "resmi_maaslar" else H["diger_gelir"]
                    kes.append((hesap, cari, SIFIR, _D(k["bu"])))
            odenecek = _D((K.get("odenecek") or {}).get("bu"))
            fis(h.get("onay_tarihi") or h.get("tarih"), f"TS-{h['id']}", f"{s.get('no')} / {h.get('no')}", para, None,
                satir + kes + [(H["saticilar"], cari, SIFIR, odenecek)], f"{h.get('no')} nolu taşeron hakedişi")
    return satirlar


def csv_metni(satirlar):
    """Türkçe Excel'in açtığı CSV: UTF-8 BOM, `;` ayraç, virgüllü ondalık."""
    b = io.StringIO()
    alanlar = ["tarih", "fis", "belge", "hesap", "cari", "aciklama", "borc", "alacak", "para", "kur", "tl_borc", "tl_alacak"]
    w = csv.writer(b, delimiter=";", lineterminator="\r\n")
    w.writerow(alanlar)
    for s in satirlar:
        w.writerow([s[a].replace(".", ",") if a in ("borc", "alacak", "kur", "tl_borc", "tl_alacak") and s[a] else s[a] for a in alanlar])
    return "﻿" + b.getvalue()


def xlsx(satirlar, hedef):
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Fişler"
    alanlar = ["tarih", "fis", "belge", "hesap", "cari", "aciklama", "borc", "alacak", "para", "kur", "tl_borc", "tl_alacak"]
    ws.append([bicim.buyuk(a) for a in alanlar])
    for c in ws[1]:
        c.font = Font(bold=True)
    for s in satirlar:
        # HR50: kursuz dövizde TL alanı boş ("") kalabilir → hücre boş (Decimal("") hata verirdi)
        ws.append([(Decimal(s[a]) if s[a] not in (None, "") else None) if a in ("borc", "alacak", "tl_borc", "tl_alacak", "kur") else s[a] for a in alanlar])
    for sutun, gen in zip("ABCDEFGHIJKL", (11, 10, 22, 7, 8, 40, 14, 14, 5, 9, 15, 15)):
        ws.column_dimensions[sutun].width = gen
    for r in ws.iter_rows(min_row=2):
        for c in r[6:8] + r[10:12]:
            c.number_format = "#,##0.00"
    ws.freeze_panes = "A2"
    wb.save(hedef)
    return hedef
