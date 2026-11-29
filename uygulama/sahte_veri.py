"""Demo (sahte) veri: örnek proje — `demo: True` işaretli, `sil()` ile tek seferde kalkar (denetim geçmişi kalır).
    python -m uygulama.sahte_veri          (yoksa yükler)
    python -m uygulama.sahte_veri --sil    (demo kayıtlarını siler)

Tüm adlar, kodlar, miktarlar ve fiyatlar UYDURMADIR (gerçek bir kişi, firma ya da projeyle ilgisi yoktur).
- DEMO-07 (aylık akış, tam dolu): örnek lojistik depo; 5 ay, 1 idari + 2 taşeron, oran dönemi, yeni fiyatlı poz, aşım, aya özel kesinti.
"""
import sys

from . import db, sozlesme

DEMO = {"demo": True}


def _k(tablo, veri):
    return db.kaydet(tablo, {**veri, **DEMO})


def _taraf(tur, kod, unvan, **kw):
    """Demo tarafı: aynı tür + kodda varsa onu döner (demolar tek tek yüklenip silinebilir; ortak taşeron 03 gibi), yoksa demo olarak ekler."""
    var = next((t for t in db.liste("taraflar") if t.get("tur") == tur and t.get("kod") == kod), None)
    return var or _k("taraflar", {"tur": tur, "kod": kod, "unvan": unvan, "aktif": True, **kw})


def _isveren(kod):
    return next(t["id"] for t in db.liste("taraflar") if t.get("tur") == "isveren" and t.get("kod") == kod)


def _kalem(uid, poz, tanim, birim, miktar, bilesenler, fiyat_tipi="birim", grup="sozlesme", **kw):
    return {"uid": uid, "poz_no": poz, "tanim": tanim, "birim": birim, "sozlesme_miktari": miktar, "fiyat_tipi": fiyat_tipi,
            "grup": grup, "bilesenler": [{"anahtar": a, "para": p, "bf": bf} for a, p, bf in bilesenler], **kw}


def _bedel(kalemler):
    return sozlesme.bedel_hesapla(kalemler)


# ====================================================================== DEMO-07 (aylık akış, tam dolu: 5 ay · 1 idari + 2 taşeron)
D7_POZLAR = [  # uid, poz, tanım, birim, sözleşme miktarı, bileşenler — SAHTE örnek fiyatlar
    ("d7k1", "C-01", "Taşyünü dolgulu trapez çatı paneli (100 mm)", "M2", 2400, [("malzeme", "EUR", 28.40), ("iscilik", "TL", 420)]),
    ("d7k2", "C-02", "Taşyünü dolgulu sandviç cephe paneli (80 mm)", "M2", 1600, [("malzeme", "EUR", 24.10), ("iscilik", "TL", 380)]),
    ("d7k3", "C-03", "Polikarbonat ışıklık bandı", "M2", 180, [("malzeme", "EUR", 41.50), ("iscilik", "TL", 520)]),
    ("d7k4", "D-01", "Harpuşta (RAL 9002, 50 cm açılım)", "MTÜL", 320, [("malzeme", "EUR", 9.80), ("iscilik", "TL", 160)]),
    ("d7k5", "D-02", "Galvaniz yağmur oluğu (60 cm açılım)", "MTÜL", 260, [("malzeme", "EUR", 14.20), ("iscilik", "TL", 210)]),
    ("d7k6", "D-03", "Yağmur iniş borusu Ø100", "MTÜL", 180, [("malzeme", "EUR", 6.40), ("iscilik", "TL", 95)]),
    ("d7k7", "E-01", "Alüminyum doğrama 120×150 cm", "AD", 24, [("malzeme", "EUR", 310), ("iscilik", "TL", 4200)]),
    ("d7k8", "F-01", "Cephe iskelesi kurulum / söküm", "M2", 1200, [("toplam", "TL", 85)]),
]


def _hakedis_uretimden(sid, ay, oranlar=None, **bilgi):
    """R7: hakediş miktarı elle — demo, o ayın üretimini (ölçü satırları) hakedişin bu ay miktarına yazar; `oranlar {uid: 0.8}` ile
    üretimin bir kısmı hakedişe girer (Proje Takibi'nde “hakedişe girmemiş üretim” görünsün)."""
    from . import aylik, ilerleme
    u = ilerleme.uretim_miktarlari(db.getir("sozlesmeler", sid), ay)
    oranlar = oranlar or {}
    miktarlar = {k: (round(float(v[1]) * oranlar[k], 3) if k in oranlar else float(v[1])) for k, v in u.items() if v[1]}
    return aylik.hakedis_kaydet(sid, ay, {"miktarlar": miktarlar, **bilgi})


def _r(uid, aciklama, boy=None, en=None, adet=1, benzer=1, dusulen=False):
    return {"uid": uid, "aciklama": aciklama, "benzer": benzer, "adet": adet, "boy": boy, "en": en, "dusulen": dusulen}


def _demo07():
    """Aylık akışın her ekranı dolu örnek (tamamen SAHTE ad ve fiyat): idari (EUR malzeme + TL işçilik, 8 poz) + iki eşlenmiş taşeron;
    Mayıs–Eylül ölçüleri (üretim; R7: hakediş miktarı elle → demo üretimden yazar, Eylül'de bir kısmı eksik), tarihli avans, aya özel kesintiler, Ağustos'tan geçerli teminat oranı değişikliği,
    cephe paneli için yeni fiyatlı poz (fiyat farkı protokolü), çatı panelinde sözleşme üstü imalat (aşım), taşerona ölçü kopyası.
    Fatura / ödeme kaydı yok (tahsilat / rapor testlerini bozmasın)."""
    from . import aylik
    p = _k("projeler", {"kod": "DEMO-07", "ad": "Örnek: lojistik depo çatı-cephe — aylık akış (5 ay, 1 idari + 2 taşeron)", "durum": "aktif"})
    isv = _taraf("isveren", "D7-ISV", "Örnek Lojistik Yatırım A.Ş. (demo)", kisa="Örnek Lojistik")
    t1 = _taraf("taseron", "D7-T1", "Demo Panel Montaj Ekibi (D7-T1)", sahis=True, faturali=False)
    t2 = _taraf("taseron", "D7-T2", "Demo Sac İşleri Ltd. (D7-T2)", sahis=False, faturali=True)
    kal = [{**_kalem(u, poz, tanim, birim, m, b), "ilk_miktar": m} for u, poz, tanim, birim, m, b in D7_POZLAR]
    s = _k("sozlesmeler", {"proje_id": p["id"], "yon": "idari", "karsi_taraf_id": isv["id"], "form": "ALT_YUKLENICI", "fiyat_tipi": "BIRIM_FIYAT",
                           "no": "D7-ISV-2026-014", "tarih": "2026-04-20", "ise_baslama": "2026-05-01", "bitis": "2026-10-31", "durum": "imzali",
                           "akis": "aylik", "kalemler": kal, "bedel": _bedel(kal), "kural_ezme": {"kdv": {"param": "kdv_genel"}},
                           "kesinti_ezme": [{"kod": "sgk_bloke", "iptal": True}],
                           "kapsam_metni": "Depo binası çatı ve cephe kaplaması, ışıklık, sac işleri, doğrama (malzeme EUR, işçilik TL)",
                           "odeme_plani": "Aylık hakediş; onaydan sonra 30 gün; %25 avans mahsubu"})
    k = lambda u, poz, tanim, birim, m, bf, ust: {**_kalem(u, poz, tanim, birim, m, [("iscilik", "TL", bf)]), "ilk_miktar": m,
                                                   "esleme": [{"sozlesme_id": s["id"], "kalem_uid": ust, "oran": 1}]}
    ts1 = _k("sozlesmeler", {"proje_id": p["id"], "yon": "taseron", "karsi_taraf_id": t1["id"], "ust_sozlesme_id": s["id"], "form": "TASERON_MONTAJ",
                             "fiyat_tipi": "BIRIM_FIYAT", "no": "D7-T1-01", "tarih": "2026-04-28", "durum": "imzali", "akis": "aylik",
                             "kalemler": [k("d7a1", "T1-01", "Çatı paneli montajı", "M2", 2400, 140, "d7k1"),
                                          k("d7a2", "T1-02", "Cephe paneli montajı", "M2", 1600, 130, "d7k2"),
                                          k("d7a3", "T1-03", "Işıklık montajı", "M2", 180, 160, "d7k3")]})
    ts1 = db.kaydet("sozlesmeler", {**ts1, "bedel": _bedel(ts1["kalemler"])})
    ts2 = _k("sozlesmeler", {"proje_id": p["id"], "yon": "taseron", "karsi_taraf_id": t2["id"], "ust_sozlesme_id": s["id"], "form": "TASERON_MONTAJ",
                             "fiyat_tipi": "BIRIM_FIYAT", "no": "D7-T2-01", "tarih": "2026-06-20", "durum": "imzali", "akis": "aylik",
                             "kalemler": [k("d7b1", "T2-01", "Harpuşta montajı", "MTÜL", 320, 55, "d7k4"),
                                          k("d7b2", "T2-02", "Yağmur oluğu montajı", "MTÜL", 260, 70, "d7k5"),
                                          k("d7b3", "T2-03", "İniş borusu montajı", "MTÜL", 180, 35, "d7k6")],
                             "kesinti_ezme": [{"kod": "avans", "iptal": True}]})
    ts2 = db.kaydet("sozlesmeler", {**ts2, "bedel": _bedel(ts2["kalemler"])})
    from . import sozlesme as sz
    sz.bagli_taseronlari_esitle(s["id"])  # R10: bağlı taşeronlarda idarinin tüm pozları (yalnız eşlenenlerin fiyatı var)
    _k("avanslar", {"sozlesme_id": s["id"], "tarih": "2026-05-02", "tutar": 15000, "para": "EUR", "not": "malzeme avansı"})
    _k("avanslar", {"sozlesme_id": s["id"], "tarih": "2026-05-02", "tutar": 400000, "para": "TL", "not": "işçilik avansı"})
    _k("avanslar", {"sozlesme_id": ts1["id"], "tarih": "2026-05-10", "tutar": 60000, "para": "TL", "not": "taşeron avansı"})
    M = aylik.metraj_kaydet
    # --- Mayıs: iskele + çatı 1. etap
    M(s["id"], "2026-05", "d7k8", [_r("a1", "Kuzey cephe iskele", 48, 6.25), _r("a2", "Doğu cephe iskele", 24, 6.25)])
    M(s["id"], "2026-05", "d7k1", [_r("b1", "A blok çatı 1. etap (aks 1-5)", 48, 12.5), _r("b2", "DÜŞÜLEN ışıklık boşlukları", 6, 1.5, adet=4, dusulen=True)])
    _hakedis_uretimden(s["id"], "2026-05", **{"not": "İlk hakediş: iskele kurulumu ve çatı 1. etap"})
    # --- Haziran: çatı 2. etap, cephe başlangıcı, ışıklık, iskele
    M(s["id"], "2026-06", "d7k1", [_r("c1", "A blok çatı 2. etap (aks 5-10)", 56, 12.5)])
    M(s["id"], "2026-06", "d7k2", [_r("c2", "Kuzey cephe (aks A-F)", 48, 11.5), _r("c3", "DÜŞÜLEN seksiyonel kapı", 4.95, 5.75, adet=2, dusulen=True)])
    M(s["id"], "2026-06", "d7k3", [_r("c4", "Çatı ışıklık bandı 1", 30, 2.0)])
    M(s["id"], "2026-06", "d7k8", [_r("c5", "Batı + güney cephe iskele", 48, 6.25), _r("c6", "Ara aks iskele", 24, 6.25)])
    _hakedis_uretimden(s["id"], "2026-06", ek_kesintiler=[{"aciklama": "Şantiye elektrik ve su payı (Haziran)", "para": "TL", "tutar": 6500}])
    # --- Temmuz: çatı 3. etap, cephe, sac işleri başladı
    M(s["id"], "2026-07", "d7k1", [_r("d1", "B blok çatı (aks 10-14)", 52, 12.5)])
    M(s["id"], "2026-07", "d7k2", [_r("d2", "Doğu cephe", 52, 11.5), _r("d3", "DÜŞÜLEN pencere boşlukları", 1.2, 1.5, adet=6, dusulen=True)])
    M(s["id"], "2026-07", "d7k4", [_r("d4", "Kuzey + doğu parapet", 180)])
    M(s["id"], "2026-07", "d7k5", [_r("d5", "Kuzey oluk", 140)])
    _hakedis_uretimden(s["id"], "2026-07", ek_kesintiler=[{"aciklama": "Yemek bedeli (Temmuz)", "para": "TL", "tutar": 3500},
                                                          {"aciklama": "Vinç kirası payı", "para": "EUR", "tutar": 450}])
    # --- Ağustos: teminat oranı %5 → %3 (teminat mektubu verildi); cephe fiyat farkı → yeni fiyatlı poz
    aylik.oran_degistir(s["id"], "2026-08", {"teminat": 0.03}, "Teminat mektubu verildi — nakit teminat %3")
    kalan = aylik.yeni_fiyat_onerisi(s["id"], "d7k2", "2026-07")["kalan"]
    aylik.yeni_fiyatli_poz(s["id"], "d7k2", kalan, {"poz_no": "C-02/F", "tanim": "Sandviç cephe paneli (80 mm) — fiyat farkı sonrası",
                                                    "bilesenler": [{"anahtar": "malzeme", "para": "EUR", "bf": 26.00}, {"anahtar": "iscilik", "para": "TL", "bf": 410}]},
                           ay="2026-08", aciklama="Fiyat farkı protokolü no 1 (demo)")
    yeni_uid = next(x["uid"] for x in db.getir("sozlesmeler", s["id"])["kalemler"] if x.get("onceki_poz_uid") == "d7k2")
    M(s["id"], "2026-08", yeni_uid, [_r("e1", "Güney cephe", 26, 11.5)])
    M(s["id"], "2026-08", "d7k1", [_r("e2", "B blok çatı kapanış + saçak", 41, 12.5), _r("e3", "İlave saçak (sözleşme dışı)", 12, 1.2, adet=1)])
    M(s["id"], "2026-08", "d7k4", [_r("e4", "Batı + güney parapet", 140)])
    M(s["id"], "2026-08", "d7k6", [_r("e5", "İniş boruları (12 adet × 10 m)", 10, adet=12)])
    M(s["id"], "2026-08", "d7k7", [_r("e6", "Kuzey cephe doğramaları", adet=12)])
    _hakedis_uretimden(s["id"], "2026-08")
    # --- Eylül: kapanışa yakın
    M(s["id"], "2026-09", yeni_uid, [_r("f1", "Batı cephe", 15.5, 11.5)])
    M(s["id"], "2026-09", "d7k5", [_r("f2", "Güney oluk", 120)])
    M(s["id"], "2026-09", "d7k6", [_r("f3", "İniş boruları (6 adet × 10 m)", 10, adet=6)])
    M(s["id"], "2026-09", "d7k7", [_r("f4", "Güney cephe doğramaları", adet=12)])
    M(s["id"], "2026-09", "d7k3", [_r("f5", "Çatı ışıklık bandı 2", 30, 2.0)])
    # Eylül: doğramanın 4'ü, batı cephenin %20'si henüz işverene sunulmadı → Proje Takibi'nde “hakedişe girmemiş üretim”
    _hakedis_uretimden(s["id"], "2026-09", {"d7k7": 8 / 12, yeni_uid: 0.8},
                       **{"not": "Işıklık bandı tamamlandı; cephe batı tarafı devam ediyor (bir kısmı sonraki hakedişe)",
                          "ek_kesintiler": [{"aciklama": "Hasarlı panel değişimi (işveren tutanağı)", "para": "TL", "tutar": 12000}]})
    # --- Taşeronlar: idari ölçüsünden kopya + kendi ölçüsü
    for ay, hedef, kaynak in (("2026-05", "d7a1", "d7k1"), ("2026-06", "d7a1", "d7k1"), ("2026-06", "d7a2", "d7k2"), ("2026-06", "d7a3", "d7k3"),
                              ("2026-07", "d7a1", "d7k1"), ("2026-07", "d7a2", "d7k2")):
        aylik.kopyala(ts1["id"], ay, hedef, s["id"], kaynak)
    aylik.metraj_kaydet(ts1["id"], "2026-08", "d7a1", [_r("t1", "B blok çatı kapanış (montaj)", 41, 12.5)])
    for ay in ("2026-05", "2026-06", "2026-07", "2026-08"):
        _hakedis_uretimden(ts1["id"], ay)
    aylik.hakedis_kaydet(ts1["id"], "2026-07", {"ek_kesintiler": [{"aciklama": "Yemek (Temmuz, 6 kişi)", "para": "TL", "tutar": 4800}]})
    for ay, hedef, kaynak in (("2026-07", "d7b1", "d7k4"), ("2026-07", "d7b2", "d7k5"), ("2026-08", "d7b1", "d7k4"), ("2026-08", "d7b3", "d7k6"),
                              ("2026-09", "d7b2", "d7k5"), ("2026-09", "d7b3", "d7k6")):
        aylik.kopyala(ts2["id"], ay, hedef, s["id"], kaynak)
    for ay in ("2026-07", "2026-08", "2026-09"):
        _hakedis_uretimden(ts2["id"], ay)


DEMOLAR = [  # (proje kodu, kurucu, açıklama) — Ayarlar → Demo verisi'nde tek tek yüklenir / silinir
    ("DEMO-07", _demo07, "Lojistik depo — aylık akış tam dolu: 5 ay, 1 idari + 2 taşeron, oran değişikliği, yeni fiyatlı poz, aşım"),
]


def var_mi():
    return any(p.get("demo") for p in db.liste("projeler"))


def durum_listesi():
    projeler = {p.get("kod"): p for p in db.liste("projeler") if p.get("demo")}
    return [{"kod": kod, "aciklama": ac, "var": kod in projeler, "proje_id": (projeler.get(kod) or {}).get("id")} for kod, _, ac in DEMOLAR]


def yukle(kodlar=None):
    """Eksik demoları yükler. `kodlar` verilirse yalnız onlar (Ayarlar'dan tek tek); verilmezse hepsi — ama hiç demo yoksa (ilk kurulum / seed).
    Kullanıcının sildiği demo, “hepsi” çağrısında geri gelmez: demo varken kodsuz çağrı bir şey yüklemez."""
    if kodlar is None and var_mi():
        return {"yuklendi": False, "neden": "demo verisi zaten var (tek tek yüklemek için kod seçin)"}
    mevcut = {p.get("kod") for p in db.liste("projeler")}
    secilen = [(kod, f) for kod, f, _ in DEMOLAR if (kodlar is None or kod in kodlar) and kod not in mevcut]
    if not secilen:
        return {"yuklendi": False, "neden": "seçilen demo zaten yüklü"}
    onceki, db.KAYNAK = db.KAYNAK, "sahte_veri"
    try:
        for _, f in secilen:
            f()
        from .durum import eksik_onay_kayitlari, kopyalari_tamamla
        kopyalari_tamamla()  # demo'daki onaylı hakedişlerin hesabı dondurulur (göç 3 ile aynı)
        eksik_onay_kayitlari()  # ve işaretli onay kaydı (göç 4 ile aynı; kişi bilinmez)
    finally:
        db.KAYNAK = onceki
    return {"yuklendi": True, "yuklenen": [k for k, _ in secilen], "sayilar": sayilar()}


SOZLESME_TABLOLARI = ("hakedisler", "metrajlar", "puantajlar", "donemler", "kesinti_kayitlari", "resmi_maaslar", "avanslar", "cezalar",
                      "teminatlar", "kabuller", "degisiklikler", "faturalar")


def proje_sil(proje_id):
    """DEMO projesini bağlı DEMO kayıtlarıyla birlikte siler (tek işlem): sözleşmeler, hakedişler, metraj, puantaj, dönem, kesinti / maaş /
    avans / ceza / teminat / kabul / zeyilname, faturalar ve onlara eşlenen demo ödemeleri, sözleşmeye bağlı belgeler; başka sözleşmede
    kullanılmayan demo taraflar. Yalnız-ekleme tabloları (denetim, onaylar, sürümler) silinmez (CLAUDE.md Asla). Demo olmayan projede ya da
    demo projesine kullanıcının eklediği (demo işaretsiz) kayıt varsa reddeder — gerçek veri sessizce silinmez."""
    p = db.getir("projeler", proje_id)
    if not p:
        raise LookupError("Proje bulunamadı")
    if not p.get("demo"):
        raise PermissionError("Yalnız demo projesi bağlı kayıtlarıyla silinir; gerçek projeyi pasif yapın")
    sozlesmeler = [s for s in db.liste("sozlesmeler") if s.get("proje_id") == proje_id]
    sids = {s["id"] for s in sozlesmeler}
    kayitlar = [(t, r) for t in SOZLESME_TABLOLARI for r in db.liste(t) if r.get("sozlesme_id") in sids]
    hids = {r["id"] for t, r in kayitlar if t == "hakedisler"}
    fids = {r["id"] for t, r in kayitlar if t == "faturalar"}
    kayitlar += [("odemeler", o) for o in db.liste("odemeler")
                 if any(e.get("fatura_id") in fids or e.get("hakedis_id") in hids for e in o.get("eslesme") or [])]
    kayitlar += [("belgeler", b) for b in db.liste("belgeler")
                 if (b.get("sahip") or {}).get("tablo") == "sozlesmeler" and (b.get("sahip") or {}).get("id") in sids]
    # dönem kaydı sözleşmeden türetilir (`durum._donem`, demo işareti taşımayabilir) → demo sözleşmesiyle birlikte silinir
    gercek = [f"{t} #{r['id']}" for t, r in kayitlar + [("sozlesmeler", s) for s in sozlesmeler] if not r.get("demo") and t != "donemler"]
    if gercek:
        raise PermissionError("Demo projesinde demo olmayan kayıt var (" + ", ".join(gercek[:5]) + "); önce onları silin ya da taşıyın")
    taraflar = {s.get("karsi_taraf_id") for s in sozlesmeler}
    onceki, db.KAYNAK = db.KAYNAK, "sahte_veri"
    try:
        with db.islem():
            for t, r in kayitlar:
                db.sil(t, r["id"])
            for s in sozlesmeler:
                db.sil("sozlesmeler", s["id"])
            kalan = {s.get("karsi_taraf_id") for s in db.liste("sozlesmeler")}
            silinen_taraf = 0
            for tid in taraflar:
                t = db.getir("taraflar", tid)
                if t and t.get("demo") and tid not in kalan and not any(o.get("taraf_id") == tid for o in db.liste("odemeler")):
                    db.sil("taraflar", tid)
                    silinen_taraf += 1
            db.sil("projeler", proje_id)
    finally:
        db.KAYNAK = onceki
    return {"silinen": len(kayitlar) + len(sozlesmeler) + silinen_taraf + 1, "proje": p.get("kod")}


def sayilar():
    return {t: sum(1 for r in db.liste(t) if r.get("demo")) for t in db.TABLOLAR}


def sil():
    onceki, db.KAYNAK = db.KAYNAK, "sahte_veri"
    try:
        silinen = 0
        for t in db.TABLOLAR:
            for r in db.liste(t):
                if r.get("demo"):
                    db.sil(t, r["id"])
                    silinen += 1
        return {"silinen": silinen}
    finally:
        db.KAYNAK = onceki


if __name__ == "__main__":
    db.kur()
    print(sil() if "--sil" in sys.argv else yukle())
