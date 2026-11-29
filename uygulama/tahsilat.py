"""H13 — Tahsilat ve yaşlandırma: alacak (satış faturası ↔ işveren tahsilatı) ve borç (taşeron hakedişi ↔ ödeme).

Beklenen tahsilat = hakedişin NET ödeneceği (fatura tutarından hakedişte kesilen avans / teminat / sair düşülmüş; ağaçtaki `odenecek`,
bu dönem, faturanın para birimi) — faturanın tamamı değil (ör. fatura 1.200,00 € ↔ net 900,00 €). Tahsil edilen = `odemeler`
eşleşmeleri. Vade kural setinden (`vade: {baslangic, gun}`): fatura_teslimi / donem_sonu_ay_sonu / onay / idare_tahsilati (back-to-back:
idare ödemesine bağlı — tarih tahminidir, uyarılır); yoksa fatura + 30 gün. Taşeron borcu: onayı izleyen ayın 25'i (TASERON_MONTAJ
“bakiye onayı izleyen ayın 20–25'i”). Tutarlar Decimal, metin döner (arayüz hesap yapmaz).
"""
from datetime import date, timedelta
from decimal import Decimal

from . import db, hakedis, kural

SIFIR = Decimal(0)
KOVALAR = ("vadesi_gelmedi", "0-30", "31-60", "61-90", "90+")


def _D(x):
    return Decimal(str(x)) if x not in (None, "") else SIFIR


def _t(x):
    try:
        return date.fromisoformat(str(x)[:10]) if x else None
    except ValueError:
        return None


def _ay_sonu(d):
    return (date(d.year + (d.month == 12), d.month % 12 + 1, 1) - timedelta(days=1)) if d else None


def _kova(gecikme):
    if gecikme is None or gecikme <= 0:
        return "vadesi_gelmedi"
    return "0-30" if gecikme <= 30 else "31-60" if gecikme <= 60 else "61-90" if gecikme <= 90 else "90+"


def vade(fatura, s, h):
    """(vade tarihi, not) — kural setindeki `vade`; idare tahsilatına bağlıysa tahmin + not."""
    deg = kural.coz(s, fatura.get("tarih"))["degerler"] if s else {}
    v = deg.get("vade") or {}
    gun = int(v.get("gun") or 30)
    bas = v.get("baslangic") or "fatura_teslimi"
    d = db.getir("donemler", h.get("donem_id")) if h and h.get("donem_id") else None
    if bas == "onay" and h and hakedis.aylik_mi(h) and not h.get("onay_tarihi"):  # aylık kayıt: onay tarihi uydurulmaz
        return None, "vade belirsiz (onay tarihi yok — aylık kayıt)"
    taban = {"fatura_teslimi": _t(fatura.get("tarih")), "onay": _t((h or {}).get("onay_tarihi")),
             "donem_sonu_ay_sonu": _ay_sonu(_t((d or {}).get("bit")) or _t((h or {}).get("tarih")))}.get(bas) or _t(fatura.get("tarih"))
    not_ = f"{bas.replace('_', ' ')} + {gun} gün" + (" (idare tahsilatına bağlı; tahmini)" if bas == "idare_tahsilati" else "")
    return (taban + timedelta(days=gun)) if taban else None, not_


def _eslesen(tur_alani, id_):
    return sum((_D(e.get("tutar")) for o in db.liste("odemeler") for e in o.get("eslesme") or [] if e.get(tur_alani) == id_), SIFIR)


def alacaklar(bugun=None):
    bugun = _t(bugun) or date.today()
    liste = []
    for f in db.liste("faturalar"):
        if f.get("yon") != "satis" or f.get("tip") not in ("TEVKIFAT", "SATIS", None):
            continue
        s = db.getir("sozlesmeler", f.get("sozlesme_id")) or {}
        h = db.getir("hakedisler", f.get("hakedis_id")) if f.get("hakedis_id") else None
        net = None
        if h:
            k = next((x for x in ((hakedis.hesapla(h).get("paralar") or {}).get(f["para"]) or {}).get("kalemler", []) if x["kod"] == "odenecek"), None)
            net = _D(k["bu"]) if k else None
        beklenen = net if net is not None else _D(f.get("odenecek") or f.get("fatura_tutari"))
        tahsil = _eslesen("fatura_id", f["id"])
        vt, vn = vade(f, s, h)
        gecikme = (bugun - vt).days if vt else None
        kalan = beklenen - tahsil
        liste.append({"fatura_id": f["id"], "no": f.get("no"), "tarih": f.get("tarih"), "para": f["para"], "sozlesme_id": s.get("id"),
                      "sozlesme": s.get("no"), "taraf_id": s.get("karsi_taraf_id"), "hakedis_no": (h or {}).get("no"),
                      "fatura_tutari": str(_D(f.get("fatura_tutari"))), "beklenen": str(beklenen), "tahsil": str(tahsil), "kalan": str(kalan),
                      "vade": vt.isoformat() if vt else None, "vade_notu": vn, "gecikme_gun": gecikme,
                      "kova": _kova(gecikme) if kalan > 0 else "kapandi", "demo": f.get("demo")})
    return sorted(liste, key=lambda x: (x["vade"] or "9999", x["fatura_id"]))


def borclar(bugun=None):
    """Taşeron hakedişleri: net ödenecek (TL) ↔ `odemeler` (yon ödeme, eşleşme hakedis_id)."""
    bugun = _t(bugun) or date.today()
    liste = []
    for h in db.liste("hakedisler"):
        s = db.getir("sozlesmeler", h.get("sozlesme_id")) or {}
        if s.get("yon") != "taseron" or (h.get("durum") not in hakedis.ONAYLI and not hakedis.aylik_mi(h)):
            continue
        for p, x in (hakedis.hesapla(h).get("paralar") or {}).items():
            k = next((y for y in x.get("kalemler", []) if y["kod"] == "odenecek"), None)
            if not k:
                continue
            beklenen, odenen = _D(k["bu"]), _eslesen("hakedis_id", h["id"])
            onay = _t(h.get("onay_tarihi")) or (None if hakedis.aylik_mi(h) else _t(h.get("tarih")))  # aylık: onay yok → vade belirsiz
            vt = (date(onay.year + (onay.month == 12), onay.month % 12 + 1, 25)) if onay else None
            gecikme = (bugun - vt).days if vt else None
            kalan = beklenen - odenen
            liste.append({"hakedis_id": h["id"], "no": h.get("no"), "para": p, "sozlesme_id": s["id"], "sozlesme": s.get("no"),
                          "taraf_id": s.get("karsi_taraf_id"), "beklenen": str(beklenen), "odenen": str(odenen), "kalan": str(kalan),
                          "vade": vt.isoformat() if vt else None, "vade_notu": "onayı izleyen ayın 25'i" if vt else "vade belirsiz (onay tarihi yok)",
                          "gecikme_gun": gecikme,
                          "kova": _kova(gecikme) if kalan > 0 else "kapandi", "demo": h.get("demo")})
    return sorted(liste, key=lambda x: (x["vade"] or "9999", x["hakedis_id"]))


def yaslandirma(kalemler):
    """{para: {kova: toplam kalan}} — kapanmışlar hariç."""
    t = {}
    for x in kalemler:
        if x["kova"] == "kapandi":
            continue
        k = t.setdefault(x["para"], {kv: SIFIR for kv in KOVALAR})
        k[x["kova"]] += _D(x["kalan"])
    return {p: {kv: str(v) for kv, v in d.items()} for p, d in t.items()}


def ozet(bugun=None):
    a, b = alacaklar(bugun), borclar(bugun)
    return {"bugun": (_t(bugun) or date.today()).isoformat(), "alacaklar": a, "borclar": b,
            "alacak_yaslandirma": yaslandirma(a), "borc_yaslandirma": yaslandirma(b), "kovalar": list(KOVALAR)}


def kaydet(veri):
    """Tahsilat / ödeme kaydı. Eşleşme verilmezse FIFO: tarafın açık kalemleri vade sırasıyla (fazlası eşleşmesiz kalır, uyarılır)."""
    yon, para, kalan = veri.get("yon"), veri.get("para") or "TL", _D(veri.get("tutar"))
    if yon not in ("tahsilat", "odeme") or kalan <= 0 or not veri.get("taraf_id"):
        raise ValueError("Yön (tahsilat / ödeme), taraf ve pozitif tutar gerekli")
    eslesme = veri.get("eslesme")
    uyari = None
    if not eslesme:
        acik = [x for x in (alacaklar(veri.get("tarih")) if yon == "tahsilat" else borclar(veri.get("tarih")))
                if x["taraf_id"] == veri["taraf_id"] and x["para"] == para and _D(x["kalan"]) > 0]
        eslesme = []
        for x in acik:
            if kalan <= 0:
                break
            pay = min(kalan, _D(x["kalan"]))
            eslesme.append({("fatura_id" if yon == "tahsilat" else "hakedis_id"): x["fatura_id" if yon == "tahsilat" else "hakedis_id"],
                            "tutar": float(pay)})
            kalan -= pay
        if kalan > 0:
            uyari = f"{kalan} {para} açık kaleme eşleşmedi (avans / fazla ödeme olarak kaldı)"
    kayit = db.kaydet("odemeler", {**{k: v for k, v in veri.items() if k != "eslesme"}, "eslesme": eslesme, **({"uyari": uyari} if uyari else {})})
    return kayit
