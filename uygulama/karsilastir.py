"""H10 — İşverenin döndürdüğü Excel'i (kendi şablonu; ör. Müşteri B “GELEN”) okuyup hakedişle karşılaştırır.

Okuma aynı eşleme tanımıyla (`excel_motoru.oku`, Excel'in sakladığı hesaplanmış değerler): kalem kümülatif miktarı (poz no ile eşlenir),
birim fiyat, önceki miktar ve ödeme raporu toplamları. Sonuç: farklar + işveren dönüşü için önerilen kalem kararları
(`durum.isveren_donusu` girişi) — kaydetmez; kullanıcı modalda görüp onaylar. Karşılaştırma toleransı kuruş (işveren formülleri
yuvarlamadan hesaplıyor: ör. 1.234,5678 ↔ 1.234,57).
"""
from decimal import Decimal

from . import db, excel_motoru, hakedis

TOLERANS = Decimal("0.01")
ESLEMELER = {"musteri_b": "musteri_b", "musteri_c": "musteri_c"}
SABLONLAR = [{"kod": "musteri_b", "ad": "Müşteri B — Alt Yüklenici Hakediş Raporu (örnek form)", "para": "tek", "doldur": True},
             {"kod": "musteri_c", "ad": "Müşteri C — Hakediş Raporu (yalnız gelen Excel karşılaştırması)", "para": "tek", "doldur": False}]
# ödeme raporu okuma alanı → hesap ağacı (kod, alan)
MUSTERI_B_TUTARLAR = {"A_toplam": ("A", "toplam"), "A_bu": ("A", "bu"), "kdv_bu": ("kdv", "bu"), "kesin_teminat_bu": ("kesin_teminat", "bu"),
                "odenecek_bu": ("odenecek", "bu"), "odenecek_toplam": ("odenecek", "toplam")}
TUTAR_ALANLARI = {"musteri_b": MUSTERI_B_TUTARLAR,
                  "musteri_c": {"A_toplam": ("A", "toplam"), "A_bu": ("A", "bu"), "kdv_bu": ("kdv", "bu"), "tevkifat_bu": ("tevkifat", "bu"),
                          "nakit_teminat_bu": ("nakit_teminat", "bu"), "odenecek_bu": ("odenecek", "bu")}}


def _D(x):
    try:
        return Decimal(str(x)) if x not in (None, "") else None
    except Exception:  # noqa: BLE001 — metin hücresi
        return None


def _yaz(x):
    """Excel kayan nokta artığı olmadan (651.4724699999999 → 651.47247)."""
    return f"{x.quantize(Decimal('0.000001')).normalize():f}"


def isveren_excel(h, dosya, sablon=None):
    s = db.getir("sozlesmeler", h["sozlesme_id"]) or {}
    sablon = sablon or s.get("isveren_sablonu")
    if sablon not in ESLEMELER:
        raise ValueError("Bu sözleşmede işveren Excel şablonu tanımlı değil (Müşteri B, Müşteri C)")
    o = excel_motoru.oku(excel_motoru.esleme_yukle(ESLEMELER[sablon]), dosya)
    agac = hakedis.hesapla({**h, "hesap_kopya": None, "durum": "taslak"}) if h.get("durum") not in hakedis.ONAYLI else hakedis.hesapla(h)
    para = next(iter(agac.get("paralar") or {"USD": None}))
    uyarilar = []
    if o.get("hakedis_no") not in (None, "") and _D(o["hakedis_no"]) != Decimal(h.get("no") or 0):
        uyarilar.append(f"Excel'deki hakediş no {o['hakedis_no']}, bu hakediş {h.get('no')}")
    bizim = {str(r.get("poz_no")): r for r in agac["satirlar"]}
    rapor = o.get("rapor") or []  # Müşteri B Hakediş Rapor: birim fiyat (Yeşil Defter satırıyla aynı sıra)
    o["kalemler"] = (o.get("kalemler") or []) + (o.get("kalemler_yardimci") or [])  # Müşteri C: çatı + yardımcı iş grupları
    kalemler, kararlar = [], {}
    for i, x in enumerate(o.get("kalemler") or []):
        poz = str(x.get("poz_no") or "").strip()
        if i < len(rapor) and rapor[i].get("bf") is not None:
            x = {**x, "bf": rapor[i]["bf"]}
        if not poz:
            continue
        r = bizim.get(poz)
        if not r:
            uyarilar.append(f"Excel'de poz {poz} var, sözleşmede yok")
            continue
        biz, onlar = Decimal(r["miktar"]["toplam"]), _D(x.get("toplam"))
        bf_biz, bf_onlar = Decimal((r.get("bf") or {}).get(para) or 0), _D(x.get("bf"))
        satir = {"uid": r["uid"], "poz_no": poz, "tanim": r.get("tanim"), "bizim": str(biz), "isveren": str(onlar) if onlar is not None else None}
        if onlar is not None and abs(onlar - biz) > Decimal("0.0005"):
            satir["fark"] = str(onlar - biz)
            kararlar[r["uid"]] = {"karar": "red" if onlar == 0 else "kismi", "toplam_miktar": float(onlar.quantize(Decimal("0.000001"))),
                                  "gerekce": "işverenin Excel'i (gelen)"}
        if bf_onlar is not None and abs(bf_onlar - bf_biz) > Decimal("0.00005"):
            satir["bf_fark"] = {"bizim": str(bf_biz), "isveren": str(bf_onlar)}
            uyarilar.append(f"Poz {poz}: işveren birim fiyatı {_yaz(bf_onlar)} ≠ sözleşme {_yaz(bf_biz)}")
        kalemler.append(satir)
    K = {k["kod"]: k for k in ((agac.get("paralar") or {}).get(para) or {}).get("kalemler", [])}
    tutarlar = []
    for alan, (kod, a) in TUTAR_ALANLARI.get(sablon, MUSTERI_B_TUTARLAR).items():
        onlar = _D((o.get("hesap") or {}).get(alan))
        if onlar is None or kod not in K:
            continue
        biz = Decimal(K[kod][a])
        tutarlar.append({"alan": alan, "kod": kod, "bizim": str(biz), "isveren": str(onlar), "fark": str(onlar - biz),
                         "esit": abs(onlar - biz) <= TOLERANS})
    return {"para": para, "kalemler": kalemler, "tutarlar": tutarlar, "kararlar": kararlar, "uyarilar": uyarilar,
            "ozet": ("fark yok" if not kararlar and all(t["esit"] for t in tutarlar)
                     else f"{len(kararlar)} kalemde miktar farkı, {sum(1 for t in tutarlar if not t['esit'])} tutarda fark")}
