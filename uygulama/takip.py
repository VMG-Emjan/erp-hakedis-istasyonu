"""H12 — Sözleşme takibi: teminat mektubu vadesi, zorunlu belge (3 seviye: engeller / uyarır / gerekmez), kabul planı, işveren onay
süresi, teminat iadesi hatırlatması, cezalar. Tutarlar sunucuda (`hakedis.ceza_tutari`, saklı hesap ağaçları); arayüz hesap yapmaz.

Uyarı seviyeleri: `kirmizi` (geçmiş / engel), `sari` (yaklaşan ≤ ESIK_GUN / eksik uyarır belge), `bilgi`.
Belge engeli (`belge_engelleri`): sözleşmedeki `zorunlu_belgeler` [{tur, seviye}] ↔ `belgeler` (sahibi sözleşme, geçerlilik aralığı).
“engeller” seviyesindeki eksik / süresi dolmuş belge hakediş ONAYINI durdurur (`durum.onayla`; gerekçeyle geçilebilir, onay kaydına yazılır)
— Müşteri E: “belge eksikse hakediş yok sayılır”; Müşteri A: SGK bildirge + prim makbuzu, bordro.
"""
from datetime import date, timedelta

from decimal import Decimal

from . import bicim, db, hakedis, kural

ESIK_GUN = 30
TUR_AD = {"mektup_kesin": "Kesin teminat mektubu", "mektup_avans": "Avans teminat mektubu", "nakit": "Nakit teminat",
          "gecici": "Geçici kabul", "kesin": "Kesin kabul", "idare_gecici": "İdare geçici kabul", "idare_kesin": "İdare kesin kabul"}
BELGE_AD = {"sgk_ise_giris": "SGK işe giriş bildirgeleri", "sgk_bildirge_makbuz": "SGK bildirgesi + prim makbuzu", "bordro": "Bordro",
            "kesin_teminat_mektubu": "Kesin teminat mektubu", "all_risk_police": "All-risk poliçesi", "fatura": "Fatura",
            "isg_egitim": "İSG eğitim belgeleri", "vergi_levhasi": "Vergi levhası"}


def _gun(t, bugun):
    try:
        return (date.fromisoformat(str(t)[:10]) - bugun).days
    except (TypeError, ValueError):
        return None


def _sozlesme_etiketi(s, projeler):
    p = projeler.get(s.get("proje_id")) or {}
    return f"{p.get('kod') or '—'} · {s.get('no') or s['id']}"


def belge_durumu(s, tarih=None):
    """Sözleşmenin zorunlu belgeleri: [{tur, ad, seviye, belge, durum: tamam|eksik|suresi_doldu|yakinda, kalan_gun}]."""
    bugun = date.fromisoformat(str(tarih)[:10]) if tarih else date.today()
    belgeler = [b for b in db.liste("belgeler") if (b.get("sahip") or {}).get("tablo") == "sozlesmeler" and (b.get("sahip") or {}).get("id") == s["id"]]
    sonuc = []
    for z in s.get("zorunlu_belgeler") or []:
        if z.get("seviye") == "gerekmez":
            continue
        uygun = [b for b in belgeler if b.get("tur") == z.get("tur")]
        gecerli = [b for b in uygun if (not b.get("gecerlilik_bas") or str(b["gecerlilik_bas"])[:10] <= bugun.isoformat())
                   and (not b.get("gecerlilik_bit") or str(b["gecerlilik_bit"])[:10] >= bugun.isoformat())]
        b = max(gecerli or uygun, key=lambda x: str(x.get("gecerlilik_bit") or "9999"), default=None)
        kalan = _gun(b.get("gecerlilik_bit"), bugun) if b and b.get("gecerlilik_bit") else None
        durum = "eksik" if not uygun else "suresi_doldu" if not gecerli else ("yakinda" if kalan is not None and kalan <= ESIK_GUN else "tamam")
        sonuc.append({"tur": z.get("tur"), "ad": BELGE_AD.get(z.get("tur"), z.get("tur")), "seviye": z.get("seviye"), "belge_id": (b or {}).get("id"),
                      "durum": durum, "kalan_gun": kalan})
    return sonuc


def belge_engelleri(h):
    """Onayı durduran belge eksikleri (seviye `engeller`, hakediş tarihinde eksik / süresi dolmuş) — metin listesi."""
    s = db.getir("sozlesmeler", h["sozlesme_id"]) or {}
    return [f"{b['ad']}: {'yok' if b['durum'] == 'eksik' else 'süresi dolmuş'}" for b in belge_durumu(s, h.get("tarih"))
            if b["seviye"] == "engeller" and b["durum"] in ("eksik", "suresi_doldu")]


def _iade_tutarlari(s):
    """Son onaylı hakedişin saklı ağacından iade edilebilir kesintilerin kümülatif toplamı (para başına) — hesap yok, okunur."""
    son = (hakedis.aylik_kayitlar(s["id"]) or [None])[-1] or max(
        (h for h in db.liste("hakedisler") if h.get("sozlesme_id") == s["id"] and h.get("durum") in hakedis.ONAYLI),
        key=lambda h: h.get("no") or 0, default=None)
    if not son:
        return {}
    agac = hakedis.hesapla(son)
    iade = {k["kod"] for k in kural.coz(s, son.get("tarih"))["kesintiler"] if k.get("iade_edilebilir")}
    t = {}
    for p, x in (agac.get("paralar") or {}).items():
        for k in x.get("kalemler", []):
            if k["kod"] in iade and float(k["toplam"]):
                t.setdefault(p, []).append({"kod": k["kod"], "ad": k["ad"], "tutar": k["toplam"]})
    return t


def pano(bugun=None):
    """Uyarı panosu + tablolar (tutarlar sunucuda). `bugun` testte sabitlenir."""
    bugun = date.fromisoformat(str(bugun)[:10]) if bugun else date.today()
    sozlesmeler = {s["id"]: s for s in db.liste("sozlesmeler")}
    projeler = {p["id"]: p for p in db.liste("projeler")}
    uyarilar = []

    def uyar(seviye, tur, s, mesaj, tarih=None, **ek):
        uyarilar.append({"seviye": seviye, "tur": tur, "sozlesme_id": (s or {}).get("id"), "sozlesme": _sozlesme_etiketi(s, projeler) if s else "",
                         "mesaj": mesaj, "tarih": tarih, "kalan_gun": _gun(tarih, bugun) if tarih else None, **ek})

    teminatlar = []
    for t in db.liste("teminatlar"):
        s = sozlesmeler.get(t.get("sozlesme_id"))
        kalan = _gun(t.get("vade"), bugun)
        teminatlar.append({**t, "tur_ad": TUR_AD.get(t.get("tur"), t.get("tur")), "kalan_gun": kalan, "sozlesme": _sozlesme_etiketi(s, projeler) if s else ""})
        if t.get("iade_tarihi") or kalan is None:
            continue
        if kalan < 0:
            uyar("kirmizi", "teminat", s, f"{TUR_AD.get(t.get('tur'))} {t.get('no')} vadesi geçti ({-kalan} gün)", t.get("vade"), kayit_id=t["id"])
        elif kalan <= ESIK_GUN:
            uyar("sari", "teminat", s, f"{TUR_AD.get(t.get('tur'))} {t.get('no')} vadesi {kalan} gün sonra — uzatma / iade", t.get("vade"), kayit_id=t["id"])

    belgeler_ozet = []
    for s in sozlesmeler.values():
        if s.get("aktif") is False:
            continue
        for b in belge_durumu(s, bugun.isoformat()):
            belgeler_ozet.append({**b, "sozlesme_id": s["id"], "sozlesme": _sozlesme_etiketi(s, projeler)})
            if b["durum"] in ("eksik", "suresi_doldu"):
                uyar("kirmizi" if b["seviye"] == "engeller" else "sari", "belge", s,
                     f"{b['ad']} {'yok' if b['durum'] == 'eksik' else 'süresi dolmuş'}" + (" — hakediş onayı engellenir" if b["seviye"] == "engeller" else ""))
            elif b["durum"] == "yakinda":
                uyar("sari", "belge", s, f"{b['ad']} {b['kalan_gun']} gün sonra sona eriyor")

    kabuller = []
    for k in db.liste("kabuller"):
        s = sozlesmeler.get(k.get("sozlesme_id"))
        kabuller.append({**k, "tur_ad": TUR_AD.get(k.get("tur"), k.get("tur")), "sozlesme": _sozlesme_etiketi(s, projeler) if s else "",
                         "kalan_gun": None if k.get("gercek") else _gun(k.get("plan"), bugun)})
        if not k.get("gercek") and k.get("plan"):
            g = _gun(k["plan"], bugun)
            if g is not None and g < 0:
                uyar("sari", "kabul", s, f"{TUR_AD.get(k.get('tur'))} planı {-g} gün geçti (gerçekleşme tarihi yok)", k["plan"], kayit_id=k["id"])
            elif g is not None and g <= ESIK_GUN:
                uyar("bilgi", "kabul", s, f"{TUR_AD.get(k.get('tur'))} {g} gün sonra", k["plan"], kayit_id=k["id"])
        if k.get("gercek") and s:  # kabul gerçekleşti → iade tetikli kesintiler
            tetik = {"gecici": "gecici_kabul", "kesin": "kesin_kabul"}.get(k.get("tur"))
            koz = {x["kod"]: x for x in kural.coz(s, k["gercek"])["kesintiler"]}
            for p, liste in _iade_tutarlari(s).items():
                for x in liste:
                    if (koz.get(x["kod"]) or {}).get("iade_tetik") == tetik and not _iade_yapildi(s, x["kod"]):
                        uyar("bilgi", "teminat_iadesi", s, f"{TUR_AD.get(k['tur'])} yapıldı ({k['gercek']}): {x['ad']} iadesi "
                             f"{bicim.para(Decimal(x['tutar']), p)} — teminat iadesi hakedişi açılabilir", k["gercek"], kod=x["kod"])

    for h in db.liste("hakedisler"):
        if h.get("durum") not in ("gonderildi", "isveren_incelemede") or not h.get("gonderim_tarihi"):
            continue
        s = sozlesmeler.get(h["sozlesme_id"]) or {}
        deg = kural.coz(s, h.get("tarih"))["degerler"] if s else {}
        sure = deg.get("onay_suresi_gun")
        if sure:
            son = (date.fromisoformat(h["gonderim_tarihi"][:10]) + timedelta(days=int(sure))).isoformat()
            g = _gun(son, bugun)
            if g is not None and g < 0:
                uyar("bilgi" if deg.get("zimni_onay") else "sari", "onay_suresi", s,
                     f"{h['no']} nolu hakediş: işveren onay süresi ({sure} gün) {-g} gün geçti"
                     + (" — sözleşmede zımni onay var" if deg.get("zimni_onay") else " — işveren dönüşünü girin / hatırlatın"), son, hakedis_id=h["id"])

    cezalar = []
    for c in db.liste("cezalar"):
        s = sozlesmeler.get(c.get("sozlesme_id"))
        cezalar.append({**c, "tutar_hesap": str(hakedis.ceza_tutari(c)), "sozlesme": _sozlesme_etiketi(s, projeler) if s else ""})
        if c.get("yon") == "bize_kesilen" and (c.get("itiraz") or {}).get("durum") == "acik":
            uyar("bilgi", "ceza", s, f"Ceza itirazı açık: {c.get('konu')}", c.get("tarih"), kayit_id=c["id"])

    sira = {"kirmizi": 0, "sari": 1, "bilgi": 2}
    uyarilar.sort(key=lambda u: (sira[u["seviye"]], u["kalan_gun"] if u["kalan_gun"] is not None else 99999))
    return {"bugun": bugun.isoformat(), "uyarilar": uyarilar, "belge_turleri": BELGE_AD, "turler": TUR_AD, "teminatlar": teminatlar, "belgeler": belgeler_ozet, "kabuller": kabuller,
            "cezalar": cezalar, "ozet": {s: sum(1 for u in uyarilar if u["seviye"] == s) for s in sira}}


def _iade_yapildi(s, kod):
    """Bu kesinti için teminat iadesi hakedişi açılmış mı (tur teminat_iadesi, iade_kodlari içinde)."""
    return any(h.get("sozlesme_id") == s["id"] and h.get("tur") == "teminat_iadesi" and kod in (h.get("iade_kodlari") or [kod])
               for h in db.liste("hakedisler"))
