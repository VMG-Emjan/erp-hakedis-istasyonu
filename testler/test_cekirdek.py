"""Çekirdek testleri. Çalıştır:  python -X utf8 testler/test_cekirdek.py
Geçici bir veritabanı kullanır; asıl veri/hakedis.db'ye dokunmaz. `uygulama.main` import edilmez (göç + FastAPI)."""
import json
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from uygulama import ayar, db  # noqa: E402

_gecici = Path(tempfile.mkdtemp()) / "test.db"
ayar.DB_YOLU = db.DB_YOLU = _gecici

from uygulama import bicim, goc, islemler, numara, seed, yedek  # noqa: E402

yedek.DB_YOLU = _gecici  # yedek.py DB_YOLU'nu import anında aldı: geri yüklemedeki "önceki" kopyası geçici klasöre gitsin

db.kur()
seed.yukle()
PROFIL = db.ayar_getir("profil")


# ---------------------------------------------------------------- biçim
def test_sayi_bicimi():
    assert bicim.sayi(385792.035) == "385.792,04"
    assert bicim.sayi(0.5) == "0,50"
    assert bicim.sayi(-1234) == "-1.234,00"
    assert bicim.para(Decimal("54.75"), "USD") == "54,75 $"
    assert bicim.D("1.234,56") == Decimal("1234.56")
    assert bicim.D("7046.43") == Decimal("7046.43")


def test_yuvarlama_kurus():
    # bugünkü Excel'de kalan kayan nokta artıkları (5080.200000000001, 144264.9999942294) kuruşa iner
    assert bicim.yuvarla(5080.200000000001) == Decimal("5080.20")
    assert bicim.yuvarla("144264.9999942294") == Decimal("144265.00")
    assert bicim.yuvarla("0.005") == Decimal("0.01")  # ROUND_HALF_UP
    assert bicim.yuvarla("1199.35456", 4) == Decimal("1199.3546")


def test_turkce_harf():
    assert bicim.buyuk("işçilik hakedişi") == "İŞÇİLİK HAKEDİŞİ"
    assert bicim.kucuk("IĞDIR İZMİR") == "ığdır izmir"
    assert bicim.yaziyla(115) == "yüz on beş"


def test_tarih():
    assert bicim.tarih("2026-03-30") == "30.03.2026"
    assert bicim.tarih(None) == ""


# ---------------------------------------------------------------- veri
def test_db_crud():
    p = db.kaydet("projeler", {"kod": "PRJ-099", "ad": "Deneme projesi"})
    assert p["id"] and p["guncelleme"]
    assert db.getir("projeler", p["id"])["ad"] == "Deneme projesi"
    db.kaydet("projeler", {**p, "ad": "Değişti"})
    assert db.getir("projeler", p["id"])["ad"] == "Değişti"
    assert any(x["kod"] == "PRJ-099" for x in db.liste("projeler"))
    db.sil("projeler", p["id"])
    assert db.getir("projeler", p["id"]) is None


def test_tablolar_kurulu():
    with db.baglan() as b:
        var = {s[0] for s in b.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert set(db.TABLOLAR) <= var and {"ayarlar", "sayaclar"} <= var


def test_profil_seed():
    assert PROFIL["unvan"].startswith("Örnek Yapı")
    assert PROFIL["imza_taseron"][-1] == "Genel Müdür"


# ---------------------------------------------------------------- numara
def test_numara_ve_revizyon():
    k = {"seri": "HK", "sira": 12, "tarih": "2026-05-15"}
    assert numara.belge_no(k, PROFIL) == "HK26.0012"
    assert numara.belge_no({**k, "revizyon": 1}, PROFIL) == "HK26.0012.R1"
    assert numara.hakedis_etiketi(3) == "3 Nolu Hakediş"
    assert numara.hakedis_etiketi(1, kesin=True) == "1 Nolu (Kesin) Hakediş"


def test_sayac_geri_gitmez():
    s1 = numara.yeni_sira("HK", "2026-01-10")
    s2 = numara.yeni_sira("HK", "2026-02-10")
    assert s2 == s1 + 1
    numara.sayaclari_duzelt([{"seri": "HK", "yil": 2026, "son": 1}])  # daha küçük değer sayacı geri almaz
    assert db.sayac_getir("HK", 2026) == s2


# ---------------------------------------------------------------- göç
def test_goc_idempotent():
    goc.calistir()
    once = {t: db.liste(t) for t in db.TABLOLAR}
    assert goc.calistir() is False  # ikinci çalıştırma bir şey değiştirmez
    assert {t: db.liste(t) for t in db.TABLOLAR} == once
    assert db.ayar_getir("goc_surumu") == goc.SURUM


# ---------------------------------------------------------------- yedek
def test_yedek_gidis_donus():
    p = db.kaydet("projeler", {"kod": "PRJ-098", "ad": "Yedek denemesi"})
    t = db.kaydet("taraflar", {"tur": "taseron", "kod": "03", "unvan": "Taşeron A"})
    y = json.loads(json.dumps(yedek.yedek_olustur(varliklar=False), ensure_ascii=False))
    assert y["uygulama"] == "hakedis-istasyonu" and "kaynak_belgeler" not in json.dumps(y)
    db.sil("projeler", p["id"])
    db.kaydet("projeler", {"kod": "SONRADAN", "ad": "yedekten sonra eklendi"})
    sonuc = islemler.yedek_geri_yukle(y)
    assert sonuc["ok"] and sonuc["goc"] is False
    kodlar = [x["kod"] for x in db.liste("projeler")]
    assert "PRJ-098" in kodlar and "SONRADAN" not in kodlar
    assert db.getir("projeler", p["id"])["ad"] == "Yedek denemesi"  # id korunur
    assert db.getir("taraflar", t["id"])["unvan"] == "Taşeron A"
    assert list((yedek.klasor() / "guvenlik").glob("hakedis-*-yukleme-oncesi.db"))  # önceki veritabanı güvenliğe kopyalandı (R13)


def test_baska_uygulamanin_yedegi_reddedilir():
    for bozuk in ({"profil": {}, "teklifler": []}, {"uygulama": "teklif-istasyonu", "profil": {}}, [], None):
        try:
            yedek.geri_yukle(bozuk)
            assert False, bozuk
        except ValueError:
            pass


# ---------------------------------------------------------------- H1: şema
from uygulama import kural, sahte_veri, sema, vergi  # noqa: E402


def _soz(no):
    return next(s for s in db.liste("sozlesmeler") if s.get("no") == no)


def test_sema_tum_kayitlar_gecerli():
    for t in db.TABLOLAR:
        for r in db.liste(t):
            assert sema.dogrula(t, r) == [], (t, r.get("id"), sema.dogrula(t, r))


def test_sema_hatalari():
    assert "'kod' gerekli" in sema.dogrula("projeler", {"ad": "x"})
    assert any("tur" in h for h in sema.dogrula("taraflar", {"tur": "musteri", "kod": "1", "unvan": "x"}))
    assert any("sayı" in h for h in sema.dogrula("hakedisler", {"sozlesme_id": 1, "no": "1", "tur": "ara", "durum": "taslak"}))
    s = kopya_soz = dict(_soz("D7-T1-01"))
    s["kalemler"] = [dict(k) for k in kopya_soz["kalemler"]]
    s["kalemler"][0] = {**s["kalemler"][0], "birim": "ADET", "bilesenler": [{"anahtar": "x", "para": "GBP", "bf": "155"}]}
    s["kalemler"].append(dict(s["kalemler"][1]))  # aynı uid
    h = sema.dogrula("sozlesmeler", s)
    assert any("birim geçersiz" in x for x in h) and any("para birimi" in x for x in h)
    assert any("sayı olmalı" in x for x in h) and any("benzersiz" in x for x in h)


# ---------------------------------------------------------------- H1: denetim ve yalnız-ekleme tabloları
def test_denetim_alan_farki():
    s = _soz("D7-T1-01")
    uid, eski = s["kalemler"][0]["uid"], s["kalemler"][0]["sozlesme_miktari"]
    once = len(db.liste("denetim"))
    s2 = {**s, "tarih": "2026-05-04", "kalemler": [{**s["kalemler"][0], "sozlesme_miktari": eski + 50}, *s["kalemler"][1:]]}
    db.kaydet("sozlesmeler", s2)
    d = db.liste("denetim")[-1]
    assert len(db.liste("denetim")) == once + 1 and d["islem"] == "guncelle" and d["kayit_id"] == s["id"]
    yollar = {f["yol"]: f for f in d["farklar"]}
    assert set(yollar) == {"tarih", f"kalemler[{uid}].sozlesme_miktari"}  # guncelleme alanı sayılmaz, kalem uid ile eşlenir
    assert yollar[f"kalemler[{uid}].sozlesme_miktari"]["eski"] == eski
    db.kaydet("sozlesmeler", s)  # geri al (bu da denetime yazılır)
    assert db.liste("denetim")[-1]["farklar"][0]["yeni"] in (s["tarih"], eski)


def test_ekleme_tablolari_degismez():
    import sqlite3
    db.ekle("onaylar", {"hakedis_id": 1, "karar": "onay", "rol": "test"})
    for sql in ("UPDATE denetim SET veri='{}'", "DELETE FROM denetim", "DELETE FROM onaylar", "UPDATE hakedis_surumleri SET veri='{}'"):
        try:
            with db.baglan() as b:
                b.execute(sql)
            if "hakedis_surumleri" not in sql:  # boş tabloda UPDATE satır bulmaz → tetikleyici çalışmaz
                assert False, sql
        except sqlite3.DatabaseError as e:
            assert "yalnız ekleme" in str(e)
    for f in (lambda: db.kaydet("denetim", {}), lambda: db.sil("onaylar", 1)):
        try:
            f()
            assert False
        except AssertionError as e:
            assert str(e) == ""  # db.kaydet / db.sil yalnız TABLOLAR'ı kabul eder


def test_silinen_kayit_denetimde_durur():
    k = db.kaydet("kurlar", {"tarih": "2026-01-02", "para": "USD", "deger": 40.0, "kaynak": "elle"})
    db.sil("kurlar", k["id"])
    d = db.liste("denetim")[-1]
    assert d["islem"] == "sil" and d["farklar"][0]["eski"]["deger"] == 40.0


def test_yedek_surum2_denetim_ve_baslangic():
    y = json.loads(json.dumps(yedek.yedek_olustur(varliklar=False), ensure_ascii=False))
    assert y["surum"] == 2 and len(y["denetim"]) == len(db.liste("denetim")) and "onaylar" in y
    n = len(y["denetim"])
    islemler.yedek_geri_yukle(y)
    assert len(db.liste("denetim")) == n + 1 and db.liste("denetim")[-1]["islem"] == "yedek_geri_yukle"
    # sürüm 1 (ekleme tabloları ve başlangıç ayarı yok) → mevcut denetim korunur, başlangıç verisi göçle geri gelir
    eski = {k: v for k, v in y.items() if k not in db.EKLEME_TABLOLARI and k != "ayarlar"}
    eski.update(surum=1, parametreler=[], kural_setleri=[], ayarlar={"goc_surumu": 1})
    n2 = len(db.liste("denetim"))
    sonuc = islemler.yedek_geri_yukle(eski)
    assert sonuc["goc"] is True and len(db.liste("denetim")) > n2
    assert len(db.liste("parametreler")) == 15 and len(db.liste("kural_setleri")) == 11


# ---------------------------------------------------------------- H1: parametreler ve kural seti
def test_parametre_yururluk():
    assert vergi.deger("kdv_genel", "2026-05-01") == Decimal("0.2")
    assert vergi.deger("tevkifat_yapim", "2026-05-01") == Decimal("0.4")
    assert vergi.kayit("tevkifat_yapim")["kod"] == "601"
    assert vergi.deger("sgk_aio_indirim", "2026-05-16") == Decimal("0.25")
    for anahtar, tarih in (("sgk_aio_indirim", "2026-05-15"), ("stopaj_yillara_sari_rayli", "2025-03-31"), ("damga_ust_sinir", "2027-01-01")):
        try:
            vergi.deger(anahtar, tarih)
            assert False, anahtar
        except KeyError:
            pass
    yeni = db.kaydet("parametreler", {"anahtar": "kdv_genel", "ad": "KDV (deneme)", "deger": 0.22, "yururluk_bas": "2027-01-01"})
    assert vergi.deger("kdv_genel", "2026-12-31") == Decimal("0.2") and vergi.deger("kdv_genel", "2027-01-01") == Decimal("0.22")
    db.sil("parametreler", yeni["id"])


def test_kural_seti_kademeleri():
    ma = next(t["id"] for t in db.liste("taraflar") if t.get("kod") == "MA")
    ornek = {"yon": "idari", "form": "ALT_YUKLENICI", "karsi_taraf_id": ma, "tarih": "2026-07-01"}
    iga = kural.coz(ornek, "2026-07-31")
    k = {x["kod"]: x for x in iga["kesintiler"]}
    assert k["avans"]["oran"] == 0.25 and k["avans"]["katman"] == "sablon:ALT_YUKLENICI"
    assert k["gecikme"]["gunluk_oran"] == 0.004 and k["gecikme"]["katman"] == "isveren:MA"
    assert iga["degerler"]["kdv"] == Decimal("0.2") and iga["degerler"]["tevkifat"] == Decimal("0.4")
    assert iga["kaynak"]["sunma_gunu"] == "isveren:MA" and [x["sira"] for x in iga["kesintiler"]] == sorted(x["sira"] for x in iga["kesintiler"])
    musteri_b = next(t["id"] for t in db.liste("taraflar") if t.get("kod") == "MB")
    s = {**ornek, "karsi_taraf_id": musteri_b, "kural_ezme": {"sunma_gunu": 28},
         "kesinti_ezme": [{"kod": "avans", "ad": "Avans mahsubu", "tip": "avans_mahsup", "oran": 0.30}]}
    r = kural.coz(s, "2026-07-31")
    kodlar = {x["kod"]: x for x in r["kesintiler"]}
    assert "nakit_teminat" not in kodlar and "tevkifat" not in kodlar  # Müşteri B: iptal
    assert kodlar["avans"]["oran"] == 0.30 and kodlar["avans"]["katman"] == "sozlesme" and r["degerler"]["sunma_gunu"] == 28
    tas = kural.coz(_soz("D7-T1-01"))  # taşeron sözleşmesine işveren kademesi uygulanmaz
    assert {x["kod"]: x.get("kaynak") for x in tas["kesintiler"]}["resmi_maas"] == "resmi_maaslar"  # veri kaynağı ezilmez
    assert {x["kod"] for x in tas["kesintiler"]} == {"avans", "teminat", "resmi_maas", "diger"} and tas["degerler"]["kdv"] == 0


# ---------------------------------------------------------------- H1: demo verisi
def test_demo_tekrar_yuklenmez_silinir_geri_gelir():
    assert sahte_veri.yukle()["yuklendi"] is False
    n_param = len(db.liste("parametreler"))
    n_isveren = sum(1 for t in db.liste("taraflar") if t.get("tur") == "isveren" and not t.get("demo"))  # başlangıç işverenleri (demo D7-ISV hariç)
    r = sahte_veri.sil()
    assert r["silinen"] > 10 and sum(sahte_veri.sayilar().values()) == 0
    assert len(db.liste("parametreler")) == n_param and sum(1 for t in db.liste("taraflar") if t.get("tur") == "isveren") == n_isveren == 6
    assert sahte_veri.yukle()["yuklendi"] is True and len(db.liste("sozlesmeler")) == 3  # DEMO-07: 1 idari + 2 taşeron


# ---------------------------------------------------------------- H2: sözleşme yardımcıları
from uygulama import sozlesme  # noqa: E402


# ---------------------------------------------------------------- H4: metraj defteri, ihzarat, puantaj
from uygulama import metraj, puantaj  # noqa: E402


def test_metraj_satir_miktari():
    assert metraj.satir_miktari({"benzer": 1, "adet": 1, "boy": 565}) == Decimal("565")
    assert metraj.satir_miktari({"aciklama": "dusulen doğrama", "adet": 6, "boy": 1.2, "en": 1.36, "dusulen": True}) == Decimal("-9.792")
    assert metraj.satir_miktari({"adet": 1, "boy": 262.272, "en": 0.5, "yuk": 1.0, "carpanlar": [7.86]}) == Decimal("1030.72896")
    assert metraj.satir_miktari({"adet": 1, "boy": 650, "oran": 0.2}) == Decimal("130.0")  # götürü / ilerleme oranı
    assert metraj.satir_miktari({"aciklama": "boş"}) == 0


# ---------------------------------------------------------------- H5: hesap çekirdeği — hesap testleri
from uygulama import durum, hakedis  # noqa: E402

D_ = Decimal


def _agac(no_soz, no):
    s = _soz(no_soz)
    h = next(x for x in db.liste("hakedisler") if x["sozlesme_id"] == s["id"] and x["no"] == no)
    return hakedis.hesapla(h), h


# ---------------------------------------------------------------- H6: Excel motoru (R6), çıktı bağlamı, PDF
import hashlib  # noqa: E402

from uygulama import cikti, excel_motoru, render  # noqa: E402

_CIKTI = Path(tempfile.mkdtemp())


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _sablon_yok(ad):
    """Excel değer şablonları (`sablon/excel/*.xlsx`) özel kaynak belgelerden üretilir ve repoda yoktur → ilgili test atlanır."""
    if (ayar.KOK / "sablon" / "excel" / ad).exists():
        return False
    print(f"  ({ad} şablonu yok — atlandı)")
    return True


def test_r6_sablon_temiz():
    # Örnek boş şablonlar (araclar/ornek_sablon_uret.py): eşlemedeki sayfalar, formül / tanımlı ad / dış bağlantı / gerçek veri yok
    if _sablon_yok("ornek_taseron.xlsx"):
        return
    import openpyxl
    for ad in ("ornek_taseron", "ornek_idari"):
        e = excel_motoru.esleme_yukle(ad)
        wb = openpyxl.load_workbook(excel_motoru.SABLON_KLASORU / e["sablon"])
        assert len(wb.defined_names) == 0 and not wb._external_links
        assert wb.sheetnames == [s.get("kopya") or s["sayfa"] for s in e["sayfalar"]]
        for ws in wb.worksheets:
            for satir in ws.iter_rows():
                for c in satir:
                    v = c.value
                    assert not (isinstance(v, str) and v.startswith("=")), f"{ws.title}!{c.coordinate} formül: değer şablonu olmalı"
                    assert not (isinstance(v, str) and ("PRJ" in v or "ADI SOYADI" in v)), f"{ws.title}!{c.coordinate} eski veri"

# ---------------------------------------------------------------- H7: idari hesap (damga, SGK, gecikme, eşik), kur, fatura
from uygulama import fatura, kur  # noqa: E402


def _idari_test_sozlesmesi(**ezme):
    p = db.kaydet("projeler", {"kod": "TEST-IDR", "ad": "idari test"})
    isv = next(t for t in db.liste("taraflar") if t.get("tur") == "isveren" and t.get("kod") == "MD")
    s = db.kaydet("sozlesmeler", {"proje_id": p["id"], "yon": "idari", "karsi_taraf_id": isv["id"], "form": "ALT_YUKLENICI",
                                  "fiyat_tipi": "BIRIM_FIYAT", "no": "TEST-IDR-01", "tarih": "2026-03-01", "bedel": {"TL": 3000000.00},
                                  "kalemler": [{"uid": "w1", "poz_no": "1", "tanim": "İşçilik (götürü, TL tutar)", "birim": "GÖTÜRÜ",
                                                "sozlesme_miktari": 3000000.00, "fiyat_tipi": "birim", "grup": "sozlesme",
                                                "bilesenler": [{"anahtar": "iscilik", "para": "TL", "bf": 1}]}],
                                  "kural_ezme": ezme.get("kural", {"sgk_aio": 0.09, "sgk_prim_orani": 0.385}),
                                  "kesinti_ezme": ezme.get("kesinti", [])})
    return p, s


def _sil(*kayitlar):
    for tablo, x in kayitlar:
        db.sil(tablo, x["id"])


# ---------------------------------------------------------------- H9: sürüm (R0, R1 …), işveren dönüşü, revizyon, paraf, geçmiş, göç 4

def test_revizyon_isveren_donusu_ve_gecmis():
    p, s = _idari_test_sozlesmesi()
    h = db.kaydet("hakedisler", {"sozlesme_id": s["id"], "no": 1, "tur": "ara", "tarih": "2026-03-31", "durum": "taslak",
                                 "satirlar": [{"kalem_uid": "w1", "talep": {"toplam_miktar": 1000000}}]})
    try:
        pf = durum.paraf(h, "Şantiye şefi", "S1", "metraj kontrol edildi")
        assert pf["karar"] == "paraf" and db.getir("hakedisler", h["id"])["durum"] == "taslak"  # paraf dondurmaz
        h = durum.gonder(h, "işverene e-posta")
        assert h["durum"] == "gonderildi" and h["revizyon"] == 0 and durum.surumler(h["id"])[-1]["belge"] == "1 NOLU HAKEDİŞ"
        # gönderilmiş hakediş değişmez; açık durumlar arası geçiş yalnız uçlarla
        assert "Revizyona al" in durum.guncelleme_hatasi(h, {**h, "satirlar": [{"kalem_uid": "w1", "talep": {"toplam_miktar": 1}}]})
        assert "Gönder" in durum.guncelleme_hatasi(h, {**h, "durum": "taslak"})
        try:
            durum.gonder(h)
            assert False
        except PermissionError:
            pass
        # işveren kısmi kabul: onay miktarı talepten üstün → düzeltme
        h = durum.isveren_donusu(h, {"w1": {"karar": "kismi", "toplam_miktar": 900000, "gerekce": "aks 3 ölçüsü"}}, "GELEN r0")
        assert h["durum"] == "duzeltme" and hakedis.deger(hakedis.hesapla(h), "TL", "A") == D_("900000")
        h = durum.gonder(h, "R1")
        assert h["revizyon"] == 1 and durum.surumler(h["id"])[-1]["belge"] == "1 NOLU HAKEDİŞ.R1"
        g = durum.gecmis(h)
        f = g["farklar"][0]
        assert (f["eski"], f["yeni"]) == ("1 NOLU HAKEDİŞ", "1 NOLU HAKEDİŞ.R1")
        assert f["kalemler"][0]["fark"] == "-100000" and any(t["kod"] == "A" and D_(t["fark"]) == D_("-100000") for t in f["tutarlar"])
        # işveren R1'i kabul edip notla onaylar: kabul önceki kısmi miktarı korur (talebe dönmez)
        h = durum.isveren_donusu(h, {"w1": {"karar": "kabul"}}, "GELEN (ONAYLI)", onayla_=True, onaylayan="İ1")
        assert h["durum"] == "onayli" and hakedis.deger(h["hesap_kopya"], "TL", "A") == D_("900000")
        g = durum.gecmis(h)
        assert [x["tur"] for x in g["surumler"]] == ["gonderim", "isveren_donusu", "gonderim", "isveren_donusu"]
        assert [x["karar"] for x in g["onaylar"]] == ["paraf", "onay"] and g["onaylar"][1]["rol"] == "İşveren"
        assert any(d["islem"] == "guncelle" for d in g["denetim"])
        assert "hesap" not in g["surumler"][0]  # geçmiş listesi hafif (anlık görüntü sürüm kaydında)
    finally:
        for d in [d for d in db.liste("donemler") if d.get("sozlesme_id") == s["id"]]:
            db.sil("donemler", d["id"])
        _sil(("hakedisler", h), ("sozlesmeler", s), ("projeler", p))


# ---------------------------------------------------------------- H3: Teklif İstasyonu'ndan aktarım (geçici Teklif DB'si)
def test_teklif_aktarimi():
    import hashlib
    import os
    import subprocess
    from uygulama import teklif_aktar
    if not (ayar.TEKLIF_KOK / "uygulama" / "belge.py").exists():
        print("  (Teklif İstasyonu kodu yok — atlandı)")
        return
    tdb = _gecici.parent / "teklif_test.db"  # Teklif'in kendi seed'i geçici DB'ye (canlı teklif.db'ye dokunulmaz)
    r = subprocess.run([sys.executable, "-X", "utf8", "-m", "uygulama.seed"], cwd=str(ayar.TEKLIF_KOK), capture_output=True,
                       env={**os.environ, "TEKLIF_DB": str(tdb), "PYTHONUTF8": "1"}, timeout=180)
    assert r.returncode == 0 and tdb.exists(), r.stderr.decode("utf-8", "replace")[-500:]
    ozet = hashlib.sha256(tdb.read_bytes()).hexdigest()
    eski = ayar.TEKLIF_DB
    ayar.TEKLIF_DB = tdb
    try:
        liste = teklif_aktar.liste()
        assert len(liste) >= 3 and all(t["no"] and t["aktarilan_sozlesme"] is None for t in liste)
        for tj in teklif_aktar.hesapla():
            assert not tj.get("hata"), tj
            s = teklif_aktar.sozlesme_taslagi(tj, 1, 1)
            assert s["bedel"] == s["teklif_kaynak"]["teklif_tutar"], (tj["no"], s["bedel"], s["teklif_kaynak"]["teklif_tutar"])
            assert all(b["anahtar"] in sema.BILESEN_ANAHTARLARI for k in s["kalemler"] for b in k["bilesenler"])
        ilk = liste[-1]
        s = teklif_aktar.aktar(ilk["id"], yeni_proje={"kod": "tk-01", "ad": "Tekliften deneme"},
                               yeni_taraf={"kod": "TKT", "unvan": ilk["firma"], "kisa": ilk["firma_kisa"] or ""})
        assert sema.dogrula("sozlesmeler", s) == [] and s["form"] == "TEKLIF_ONAY" and s["teklif_kaynak"]["teklif_id"] == ilk["id"]
        assert next(p for p in db.liste("projeler") if p["id"] == s["proje_id"])["kod"] == "TK-01"  # Türkçe büyük harf
        assert "Taslak tekliften" in s["teklif_kaynak"]["uyarilar"][0]
        try:
            teklif_aktar.aktar(ilk["id"], proje_id=s["proje_id"], karsi_taraf_id=s["karsi_taraf_id"])
            assert False, "ikinci aktarım"
        except FileExistsError:
            pass
        assert teklif_aktar.liste()[-1]["aktarilan_sozlesme"]["id"] == s["id"]
        assert teklif_aktar.fark(s)["degisen"] == [] and teklif_aktar.fark(s)["yeni"] == []
        s["kalemler"][0]["sozlesme_miktari"] += 5
        f = teklif_aktar.fark(s)
        assert f["degisen"] and "miktar" in f["degisen"][0]["farklar"]
        assert hashlib.sha256(tdb.read_bytes()).hexdigest() == ozet  # Teklif DB'si değişmedi
        assert not list((ayar.KOK / "_calisma").glob("teklif_kopya_*.db"))  # kopya silindi
    finally:
        ayar.TEKLIF_DB = eski


# ---------------------------------------------------------------- R1: aylık yarı manuel akış (karar 2026-10-01)
def _aylik_sozlesme(kalemler, kesinti=None, kural=None, **ek):
    """Aylık akış test sözleşmesi (TL 10 / m² …); damga, SGK, tevkifat, kesinti listesi kapalı → yalnız istenen kesintiler."""
    p = db.kaydet("projeler", {"kod": f"AYLIK-T{len(db.liste('projeler'))}", "ad": "aylık test"})
    isv = next(t for t in db.liste("taraflar") if t.get("tur") == "isveren")
    kapali = [{"kod": k, "iptal": True} for k in ("tevkifat", "damga", "sgk_bloke", "sair", "gecikme", "avans", "nakit_teminat")]
    s = db.kaydet("sozlesmeler", {"proje_id": p["id"], "yon": "idari", "karsi_taraf_id": isv["id"], "form": "ALT_YUKLENICI",
                                  "fiyat_tipi": "BIRIM_FIYAT", "no": f"AYLIK-{p['id']}", "tarih": "2026-01-01", "akis": "aylik",
                                  "kalemler": [{"uid": u, "poz_no": u.upper(), "tanim": f"poz {u}", "birim": "M2", "sozlesme_miktari": m,
                                                "ilk_miktar": m, "fiyat_tipi": "birim", "grup": "sozlesme",
                                                "bilesenler": [{"anahtar": a, "para": pb, "bf": bf} for a, pb, bf in b]}
                                               for u, m, b in kalemler],
                                  "kural_ezme": kural or {"kdv": 0.2}, "kesinti_ezme": kapali + (kesinti or []), **ek})
    return p, s


def _aylik_temizle(p, s):
    from uygulama import hakedis as hk
    for h in hk.aylik_kayitlar(s["id"]):
        db.sil("hakedisler", h["id"])
    for m in [m for m in db.liste("metrajlar") if m.get("sozlesme_id") == s["id"]]:
        db.sil("metrajlar", m["id"])
    for a in [a for a in db.liste("avanslar") if a.get("sozlesme_id") == s["id"]]:
        db.sil("avanslar", a["id"])
    db.sil("sozlesmeler", s["id"])
    db.sil("projeler", p["id"])


def _olcu(uid, boy, **ek):
    return {"uid": uid, "aciklama": f"ölçü {uid}", "boy": boy, **ek}


class _raises:
    """with _raises(Hata): blok bu hatayı atmalı."""
    def __init__(self, tur):
        self.tur = tur

    def __enter__(self):
        return self

    def __exit__(self, tur, deger, iz):
        assert tur is not None and issubclass(tur, self.tur), f"{self.tur.__name__} beklendi, gelen: {tur}"
        return True


def _uretimden(sid, ay, uidler=None):
    """R7: hakediş miktarı elle — “Üretimden doldur” gibi o ayın üretimini hakedişin bu ay miktarına yazar."""
    from uygulama import aylik, ilerleme
    s = db.getir("sozlesmeler", sid)
    u = ilerleme.uretim_miktarlari(s, ay)
    return aylik.hakedis_kaydet(sid, ay, {"miktarlar": {k: float(v[1]) for k, v in u.items() if (uidler is None or k in uidler)
                                                       and (v[1] or k in (uidler or ()))}})


def _mh(sid, ay, uid, satirlar):
    """Ölçü (üretim) + aynı ayın hakedişine o pozun üretimini yaz (R1 testlerinin “metraj = hakediş” senaryoları)."""
    from uygulama import aylik
    aylik.metraj_kaydet(sid, ay, uid, satirlar)
    return _uretimden(sid, ay, [uid])


def _poz(oz, uid):
    return next(r for r in oz["pozlar"] if r["uid"] == uid)


def _satir_agac(oz, uid):
    return next(r for r in oz["agac"]["satirlar"] if r["uid"] == uid)


def _kalem_agac(agac, para, kod):
    return next((k for k in agac["paralar"][para]["kalemler"] if k["kod"] == kod), None)


def test_aylik_birikim_duzeltme_ve_tek_kayit():
    # S1: sözleşme 100 m² × 10 TL; şubat 30, mart 20 → mart önceki 30 / bu 20 / toplam 50, kalan 50; yapılan = kalan = 500 TL.
    # S2: şubat 35'e düzeltilince martın kendi satırı 20 kalır → toplam 55, kalan 45. S9: tekrar kayıt mükerrer açmaz; no sırayı değiştirmez.
    from uygulama import aylik, durum, hakedis as hk
    p, s = _aylik_sozlesme([("k1", 100, [("toplam", "TL", 10)])])
    try:
        _mh(s["id"], "2026-02", "k1", [_olcu("o1", 30)])
        oz = _mh(s["id"], "2026-03", "k1", [_olcu("s1", 20)])
        r = _satir_agac(oz, "k1")
        assert (D_(r["miktar"]["onceki"]), D_(r["miktar"]["bu"]), D_(r["miktar"]["toplam"])) == (30, 20, 50)
        pz = _poz(oz, "k1")
        assert D_(pz["miktar"]["kalan"]) == 50 and D_(pz["tutar"]["yapilan"]["TL"]) == 500 and D_(pz["tutar"]["kalan"]["TL"]) == 500
        assert D_(_kalem_agac(oz["agac"], "TL", "A")["bu"]) == 200 and D_(_kalem_agac(oz["agac"], "TL", "kdv")["bu"]) == 40
        _mh(s["id"], "2026-03", "k1", [_olcu("s1", 20)])  # tekrar kayıt
        assert [h["ay"] for h in hk.aylik_kayitlar(s["id"])] == ["2026-02", "2026-03"]
        assert [h["no"] for h in hk.aylik_kayitlar(s["id"])] == [1, 2]
        _mh(s["id"], "2026-02", "k1", [_olcu("o1", 35)])  # S2: geçmiş düzeltme
        oz = aylik.ozet(s["id"], "2026-03")
        r = _satir_agac(oz, "k1")
        assert (D_(r["miktar"]["onceki"]), D_(r["miktar"]["bu"]), D_(r["miktar"]["toplam"])) == (35, 20, 55)
        assert D_(_poz(oz, "k1")["miktar"]["kalan"]) == 45
        m = metraj.kayit(s["id"], "k1")
        assert [x["uid"] for x in m["satirlar"] if x["ay"] == "2026-03"] == ["s1"]  # şubatın kendi satırı aynı
        aylik.bilgiler_kaydet(s["id"], "2026-03", {"no": 5})  # numara elle; hesap sırası ay
        try:
            aylik.bilgiler_kaydet(s["id"], "2026-02", {"no": 5})
            assert False, "mükerrer numara"
        except FileExistsError:
            pass
        _mh(s["id"], "2026-01", "k1", [_olcu("a1", 5)])  # geçmiş aya giriş (ay atlanabilir / geriye)
        assert [h["ay"] for h in hk.aylik_kayitlar(s["id"])] == ["2026-01", "2026-02", "2026-03"]
        r = _satir_agac(aylik.ozet(s["id"], "2026-02"), "k1")
        assert (D_(r["miktar"]["onceki"]), D_(r["miktar"]["bu"])) == (5, 35)
        try:
            durum.yeni(s["id"], "2026-04-01")
            assert False, "aylık akışta yeni hakediş elle açılmaz"
        except PermissionError:
            pass
        try:
            _mh(s["id"], "2026-13", "k1", [])
            assert False
        except ValueError:
            pass
        try:
            _mh(s["id"], "2026-04", "yok", [])
            assert False
        except LookupError:
            pass
    finally:
        _aylik_temizle(p, s)


def test_aylik_asim_oran_yururlugu_ve_avans():
    # S3: k2'nin aşımı k1'in kalanını azaltmaz (proje kalanı = poz kalanları toplamı). S5: martta yürürlüğe giren teminat oranı ocak / şubatı
    # değiştirmez. S6: avans mahsubu kalan bakiyeyle sınırlı, gelecek tarihli avans geçmiş aya girmez, geçmiş düzeltme sonraki mahsubu değiştirir.
    from uygulama import aylik
    p, s = _aylik_sozlesme([("k1", 100, [("toplam", "TL", 10)]), ("k2", 10, [("toplam", "TL", 100)])],
                           kesinti=[{"kod": "avans", "iptal": False, "oran": 0.25}, {"kod": "nakit_teminat", "iptal": False, "oran": 0.05}])
    try:
        db.kaydet("avanslar", {"sozlesme_id": s["id"], "tarih": "2026-01-15", "tutar": 60, "para": "TL"})
        db.kaydet("avanslar", {"sozlesme_id": s["id"], "tarih": "2026-04-10", "tutar": 100, "para": "TL"})
        _mh(s["id"], "2026-01", "k2", [_olcu("k2a", 15)])  # aşım 5
        oz = _mh(s["id"], "2026-01", "k1", [_olcu("k1a", 10)])
        k1, k2 = _poz(oz, "k1"), _poz(oz, "k2")
        assert D_(k2["miktar"]["asim"]) == 5 and D_(k2["miktar"]["kalan"]) == 0 and k2["durum"] == "asan"
        assert D_(k1["miktar"]["kalan"]) == 90 and k1["durum"] == "devam"
        assert D_(oz["toplam"]["kalan"]["TL"]) == 900 and D_(oz["toplam"]["asim"]["TL"]) == 500  # 900, aşım 500'den düşülmez
        _mh(s["id"], "2026-01", "k2", [])  # S6 için yalın: her ay A = 100
        for ay, u in (("2026-02", "k1b"), ("2026-03", "k1c")):
            _mh(s["id"], ay, "k1", [_olcu(u, 10)])
        once = {ay: aylik.ozet(s["id"], ay)["agac"] for ay in ("2026-01", "2026-02", "2026-03")}
        assert [D_(_kalem_agac(once[a], "TL", "avans")["bu"]) for a in once] == [25, 25, 10]  # 60 bakiye: 25 + 25 + 10; nisan avansı yok
        assert [D_(_kalem_agac(once[a], "TL", "nakit_teminat")["bu"]) for a in once] == [5, 5, 5]
        s2 = db.getir("sozlesmeler", s["id"])
        db.kaydet("sozlesmeler", {**s2, "oran_donemleri": [{"ay": "2026-03", "kesinti_ezme": [{"kod": "nakit_teminat", "oran": 0.10}]}]})
        sonra = {ay: aylik.ozet(s["id"], ay)["agac"] for ay in once}
        for a in ("2026-01", "2026-02"):
            assert [(k["kod"], k["bu"]) for k in once[a]["paralar"]["TL"]["kalemler"]] == \
                   [(k["kod"], k["bu"]) for k in sonra[a]["paralar"]["TL"]["kalemler"]]  # önceki aylar aynı
        assert D_(_kalem_agac(sonra["2026-03"], "TL", "nakit_teminat")["bu"]) == 10
        _mh(s["id"], "2026-02", "k1", [_olcu("k1b", 30)])  # şubat A = 300 → mahsup 75, bakiye 35'le sınırlı
        av = [D_(_kalem_agac(aylik.ozet(s["id"], a)["agac"], "TL", "avans")["bu"]) for a in once]
        assert av == [25, 35, 0]
        assert D_(aylik.ozet(s["id"], "2026-03")["agac"]["paralar"]["TL"]["avans"]["kalan"]) == 0  # nisan avansı mart bakiyesine girmez
    finally:
        _aylik_temizle(p, s)


def test_aylik_karma_para_ozel_kesinti_ve_islem():
    # S7: EUR malzeme + TL işçilik + USD poz → para birimleri ayrı; aya özel kesinti yalnız o ayın o parasında. db.islem: hata → hiçbiri yazılmaz.
    from uygulama import aylik
    p, s = _aylik_sozlesme([("k1", 100, [("malzeme", "EUR", 2), ("iscilik", "TL", 30)]), ("k2", 10, [("toplam", "USD", 5)])])
    try:
        _mh(s["id"], "2026-01", "k1", [_olcu("a", 10)])
        oz = _mh(s["id"], "2026-01", "k2", [_olcu("b", 4)])
        A = {pb: D_(_kalem_agac(oz["agac"], pb, "A")["bu"]) for pb in ("EUR", "TL", "USD")}
        assert A == {"EUR": 20, "TL": 300, "USD": 20}
        assert {k: D_(v) for k, v in _poz(oz, "k1")["tutar"]["yapilan"].items()} == {"EUR": 20, "TL": 300}
        oz = aylik.bilgiler_kaydet(s["id"], "2026-01", {"not": "test", "ek_kesintiler": [{"aciklama": "yemek", "para": "TL", "tutar": 12.5}]})
        assert D_(_kalem_agac(oz["agac"], "TL", "ozel")["bu"]) == Decimal("12.5") and _kalem_agac(oz["agac"], "EUR", "ozel") is None
        oz2 = _mh(s["id"], "2026-02", "k1", [_olcu("c", 1)])
        assert D_(_kalem_agac(oz2["agac"], "TL", "ozel")["bu"]) == 0  # aya özel: şubata taşınmaz
        n = len(db.liste("projeler"))
        try:
            with db.islem():
                db.kaydet("projeler", {"kod": "ISLEM-TEST", "ad": "geri alınacak"})
                raise RuntimeError("bilerek")
        except RuntimeError:
            pass
        assert len(db.liste("projeler")) == n and not any(x.get("kod") == "ISLEM-TEST" for x in db.liste("projeler"))
    finally:
        _aylik_temizle(p, s)


def test_goc5_aylik_gecis():
    # Göç 5: onaylısı / demosu olmayan sözleşme → aylık; eski taslak hakediş aylık kayda, metraj satırı ayına; tekrar çalışınca değişiklik yok.
    from uygulama import aylik, hakedis as hk
    p = db.kaydet("projeler", {"kod": "GOC5", "ad": "göç 5"})
    isv = next(t for t in db.liste("taraflar") if t.get("tur") == "isveren")
    s = db.kaydet("sozlesmeler", {"proje_id": p["id"], "yon": "idari", "karsi_taraf_id": isv["id"], "form": "ALT_YUKLENICI",
                                  "fiyat_tipi": "BIRIM_FIYAT", "no": "GOC5-01", "kalemler": [{"uid": "g1", "poz_no": "1", "tanim": "x", "birim": "M2",
                                  "sozlesme_miktari": 40, "fiyat_tipi": "birim", "grup": "sozlesme", "bilesenler": [{"anahtar": "toplam", "para": "TL", "bf": 1}]}]})
    h = db.kaydet("hakedisler", {"sozlesme_id": s["id"], "no": 1, "tur": "ara", "tarih": "2026-05-31", "durum": "taslak", "satirlar": []})
    m = db.kaydet("metrajlar", {"sozlesme_id": s["id"], "kalem_uid": "g1", "satirlar": [{"uid": "r1", "aciklama": "a", "boy": 7, "ilk_hakedis_no": 1}]})
    try:
        aylik.gecis()
        aylik.miktar_gecisi()  # göç 6: eski kuralın miktarı elle değere
        s2 = db.getir("sozlesmeler", s["id"])
        assert s2["akis"] == "aylik" and s2["kalemler"][0]["ilk_miktar"] == 40 and s2["kalemler"][0]["kapsam_kaynagi"] == "gecis"
        h2 = db.getir("hakedisler", h["id"])
        assert (h2["akis"], h2["ay"], h2["durum"]) == ("aylik", "2026-05", "kayitli")
        assert db.getir("metrajlar", m["id"])["satirlar"][0]["ay"] == "2026-05"
        assert D_(hk.hesapla(h2)["satirlar"][0]["miktar"]["toplam"]) == 7
        aylik_demolar = {p["id"] for p in db.liste("projeler") if p.get("kod") in ("DEMO-06", "DEMO-07")}
        assert all(x.get("akis") == ("aylik" if x.get("proje_id") in aylik_demolar else "onay")
                   for x in db.liste("sozlesmeler") if x.get("demo"))  # demo zincirleri onay akışında; DEMO-06 / 07 aylık
        assert aylik.gecis() == 0 and aylik.miktar_gecisi() == 0 and aylik.uyarlama_raporu() == []
    finally:
        db.sil("metrajlar", m["id"])
        db.sil("hakedisler", h["id"])
        db.sil("sozlesmeler", s["id"])
        db.sil("projeler", p["id"])


def test_aylik_yeni_fiyatli_poz_fiyat_kilidi_ve_kapsam():
    # S4: kalan kapsam eski pozdan yeniye aktarılır; geçmiş imalat eski fiyatta kalır; miktar ve başlangıç bütçesi çift sayılmaz.
    from uygulama import aylik, ilerleme, sozlesme as sz
    p, s = _aylik_sozlesme([("k1", 100, [("toplam", "TL", 10)])])
    try:
        _mh(s["id"], "2026-02", "k1", [_olcu("a", 40)])
        assert D_(aylik.yeni_fiyat_onerisi(s["id"], "k1")["kalan"]) == 60
        s2 = db.getir("sozlesmeler", s["id"])
        degisik = {**s2, "kalemler": [{**s2["kalemler"][0], "bilesenler": [{"anahtar": "toplam", "para": "TL", "bf": 12}]}]}
        assert "Yeni fiyatlı poz" in (sz.fiyat_degisim_engeli(s2, degisik) or "")  # kullanılmış pozun fiyatı değişmez
        try:
            aylik.yeni_fiyatli_poz(s["id"], "k1", 120, {"bilesenler": [{"anahtar": "toplam", "para": "TL", "bf": 12}]})
            assert False
        except ValueError:
            pass
        aylik.yeni_fiyatli_poz(s["id"], "k1", 60, {"poz_no": "K1-Y", "bilesenler": [{"anahtar": "toplam", "para": "TL", "bf": 12}]}, ay="2026-03")
        s3 = db.getir("sozlesmeler", s["id"])
        eski, yeni = s3["kalemler"]
        assert (eski["sozlesme_miktari"], eski["ilk_miktar"], yeni["sozlesme_miktari"], yeni["ilk_miktar"]) == (40, 100, 60, 0)
        assert yeni["onceki_poz_uid"] == "k1" and eski["kapsam_gecmisi"][-1]["hedef_uid"] == yeni["uid"]
        _mh(s["id"], "2026-03", yeni["uid"], [_olcu("b", 10)])
        oz = aylik.ozet(s["id"], "2026-03")
        A = D_(_kalem_agac(oz["agac"], "TL", "A")["toplam"])
        assert A == 400 + 120  # geçmiş 40 × 10 eski fiyatta, yeni 10 × 12
        top = oz["toplam"]
        assert D_(top["ilk"]["TL"]) == 1000 and D_(top["guncel"]["TL"]) == 40 * 10 + 60 * 12  # başlangıç çift sayılmaz
        assert D_(top["kalan"]["TL"]) == 50 * 12 and D_(_poz(oz, "k1")["miktar"]["kalan"]) == 0
        assert D_(ilerleme.kapsam(eski, "2026-02")) == 100 and D_(ilerleme.kapsam(eski, "2026-03")) == 40  # şubatta kapsam henüz 100
        k = sz.kapsam_izle(s3, {**s3, "kalemler": [{**eski, "sozlesme_miktari": 45}, yeni]}, "2026-04", "ek iş")
        assert k["kalemler"][0]["kapsam_gecmisi"][-1]["yeni"] == 45 and k["kalemler"][0]["ilk_miktar"] == 100
    finally:
        _aylik_temizle(p, s)


def test_aylik_kopya_onizleme_ve_sade_oranlar():
    # S8: eşlenmiş pozlar arasında kopya yeni uid alır, tekrar kopya önlenir, kaynak değişikliği hedefe yayılmaz.
    # Önizleme hiçbir şey yazmaz. Sade oran kartı: martta yürürlüğe giren KDV oranı yalnız mart ve sonrasına.
    from uygulama import aylik, metraj as mt
    p, s = _aylik_sozlesme([("i1", 100, [("toplam", "EUR", 50)])])
    tas = db.kaydet("sozlesmeler", {"proje_id": p["id"], "yon": "taseron", "karsi_taraf_id": s["karsi_taraf_id"], "form": "TASERON_MONTAJ",
                                    "fiyat_tipi": "BIRIM_FIYAT", "no": "AYLIK-T", "akis": "aylik", "ust_sozlesme_id": s["id"],
                                    "kalemler": [{"uid": "t1", "poz_no": "T1", "tanim": "montaj", "birim": "M2", "sozlesme_miktari": 100,
                                                  "fiyat_tipi": "birim", "grup": "sozlesme", "bilesenler": [{"anahtar": "iscilik", "para": "TL", "bf": 300}],
                                                  "esleme": [{"sozlesme_id": s["id"], "kalem_uid": "i1", "oran": 1}]}]})
    try:
        _mh(s["id"], "2026-02", "i1", [_olcu("x1", 12), _olcu("x2", 8)])
        on = aylik.kopyala(tas["id"], "2026-02", "t1", s["id"], "i1", onizleme=True)
        assert len(on["eklenecek"]) == 2 and not mt.kayit(tas["id"], "t1")  # önizleme yazmaz
        r = aylik.kopyala(tas["id"], "2026-02", "t1", s["id"], "i1")
        hedef = mt.kayit(tas["id"], "t1")["satirlar"]
        assert r["eklenen"] == 2 and {x["uid"] for x in hedef}.isdisjoint({"x1", "x2"}) and {x["kopya_kaynagi"]["satir_uid"] for x in hedef} == {"x1", "x2"}
        r2 = aylik.kopyala(tas["id"], "2026-02", "t1", s["id"], "i1")
        assert r2["eklenen"] == 0 and sorted(r2["atlanan"]) == ["x1", "x2"] and len(mt.kayit(tas["id"], "t1")["satirlar"]) == 2
        assert not aylik.kayit(tas["id"], "2026-02")  # R7: kopya üretimdir, hakediş açmaz
        _uretimden(tas["id"], "2026-02")
        _mh(s["id"], "2026-02", "i1", [_olcu("x1", 99)])  # kaynak değişti → hedef aynı
        assert D_(_satir_agac(aylik.ozet(tas["id"], "2026-02"), "t1")["miktar"]["toplam"]) == 20
        oz = aylik.onizle(s["id"], "2026-02", "i1", [_olcu("x1", 5)])
        assert oz["kaydedilmemis"] and D_(_poz(oz, "i1")["uretim"]["bu"]) == 5 and D_(_satir_agac(oz, "i1")["miktar"]["toplam"]) == 99
        assert D_(_poz(aylik.ozet(s["id"], "2026-02"), "i1")["uretim"]["bu"]) == 99  # yazılmadı
        _mh(s["id"], "2026-03", "i1", [_olcu("y1", 1)])
        aylik.oran_degistir(s["id"], "2026-03", {"kdv": 0.10, "teminat": 0.05})
        kdv = {a: _kalem_agac(aylik.ozet(s["id"], a)["agac"], "EUR", "kdv")["oran"] for a in ("2026-02", "2026-03")}
        assert D_(kdv["2026-02"]) == Decimal("0.2") and D_(kdv["2026-03"]) == Decimal("0.1")
        o = aylik.sade_oranlar(s["id"], "2026-03")
        assert D_(o["kdv"]) == Decimal("0.1") and o["teminat"]["kod"] == "nakit_teminat" and D_(o["teminat"]["oran"]) == Decimal("0.05")
        assert D_(aylik.sade_oranlar(s["id"], "2026-02")["kdv"]) == Decimal("0.2")
        k = aylik.sozlesme_kartlari(s["id"])
        assert k["poz_sayisi"] == 1 and D_(k["gerceklesen"]["EUR"]) == 100 * 50 and D_(k["oran"]["EUR"]) == 1
    finally:
        for m in [m for m in db.liste("metrajlar") if m.get("sozlesme_id") == tas["id"]]:
            db.sil("metrajlar", m["id"])
        from uygulama import hakedis as hk
        for h in hk.aylik_kayitlar(tas["id"]):
            db.sil("hakedisler", h["id"])
        db.sil("sozlesmeler", tas["id"])
        _aylik_temizle(p, s)


def test_sade_sablon_temiz():
    if _sablon_yok("ornek_sade.xlsx"):
        return
    # R6: referans “ORNEK 1 NOLU HAKEDIS” → temiz değer şablonu: 3 sayfa, formül / tanımlı ad / gizli sayfa yok, örnek firma adı yok.
    import openpyxl
    yol = ayar.KOK / "sablon" / "excel" / "ornek_sade.xlsx"
    wb = openpyxl.load_workbook(yol)
    assert wb.sheetnames == ["KAPAK", "İCMAL", "METRAJ"] and not len(wb.defined_names)
    for ws in wb.worksheets:
        assert ws.sheet_state == "visible"
        degerler = [c.value for r in ws.iter_rows() for c in r if isinstance(c.value, str)]
        assert not any(v.startswith("=") for v in degerler), ws.title
        assert not any("Müşteri A" in v or "ÖRNEK YAPI SİS" in v or "%20" in v or "4/10" in v for v in degerler), ws.title


def test_sade_cikti_karma_para_tasma_ve_tutarlilik():
    if _sablon_yok("ornek_sade.xlsx"):
        return
    # S11: 12 poz, bir pozda 30 ölçü satırı (şablon 25), EUR malzeme + TL işçilik + USD poz → KAPAK/İCMAL iki para yan yana + ikinci sayfa;
    # çıktı tutarları ağaçla aynı; metraj sayfası (R7) poz başına tek “bu ay hakediş miktarı” satırı, nakli + bu ay = toplam; TASLAK yok; şablona yazılmaz.
    import openpyxl
    from uygulama import aylik, render
    kalemler = [(f"p{i}", 100, [("malzeme", "EUR", 2), ("iscilik", "TL", 30)]) for i in range(11)] + [("u1", 10, [("toplam", "USD", 5)])]
    p, s = _aylik_sozlesme(kalemler)
    sablon = ayar.KOK / "sablon" / "excel" / "ornek_sade.xlsx"
    once = _sha(sablon)
    try:
        _mh(s["id"], "2026-02", "p0", [_olcu("e1", 7)])
        _mh(s["id"], "2026-03", "p0", [_olcu(f"m{j}", 1, en=2) for j in range(30)] + [_olcu("mx", 1, en=3, dusulen=True, aciklama="dusulen kapı")])
        for i in range(1, 11):
            _mh(s["id"], "2026-03", f"p{i}", [_olcu(f"q{i}", i)])
        oz = _mh(s["id"], "2026-03", "u1", [_olcu("u", 2)])
        h = oz["kayit"]
        b = render.baglam(h)
        assert b["belge"] == "sade" and b["damga"] is None and [k["paralar"] for k in b["kapaklar"]] == [["EUR", "TL"], ["USD"]]
        html = render.html(b)
        assert "TASLAK" not in html and "METRAJ RAPORU" in html
        m0 = next(m for m in b["metraj_sayfalari"] if m["poz_no"] == "P0")
        assert len(m0["satirlar"]) == 1 and m0["nakli"] == 7 and m0["ara_cogu"] == 57 and m0["ara_azi"] == 0 and m0["toplam"] == 64 and m0["not"] is None
        hedef = _CIKTI / "sade.xlsx"
        render.excel(h, hedef)
        assert _sha(sablon) == once  # şablon dosyasına yazılmadı
        wb = openpyxl.load_workbook(hedef)
        assert wb.sheetnames[:4] == ["KAPAK (EUR-TL)", "KAPAK (USD)", "İCMAL (EUR-TL)", "İCMAL (USD)"] and len(wb.sheetnames) == 4 + 12
        k = wb["KAPAK (EUR-TL)"]
        bu = next(r for r in range(14, 60) if str(k[f"D{r}"].value or "").startswith("Bu hakediş tutarı"))
        A = {pb: D_(_kalem_agac(oz["agac"], pb, "A")["bu"]) for pb in ("EUR", "TL")}
        assert (D_(str(k[f"G{bu}"].value)), D_(str(k[f"H{bu}"].value))) == (A["EUR"], A["TL"])
        ode = next(r for r in range(14, 60) if str(k[f"C{r}"].value or "").startswith("ÖDENECEK"))
        assert D_(str(k[f"H{ode}"].value)) == D_(_kalem_agac(oz["agac"], "TL", "odenecek")["bu"])
        assert k["G13"].value == "MALZEME - EUR" and k["H13"].value == "İŞÇİLİK - TL" and "Nolu" in k["E5"].value
        ic = wb["İCMAL (EUR-TL)"]
        top = next(r for r in range(11, 40) if str(ic[f"B{r}"].value or "").startswith("TOPLAM"))
        assert D_(str(ic[f"P{top}"].value)) == D_(_kalem_agac(oz["agac"], "EUR", "imalat")["bu"]) and ic[f"C{top - 2}"].value == "P10"  # NOT satırı arada
        mt = wb["P0"]
        assert mt["H7"].value == 7 and "hakediş miktarı" in mt["A8"].value and mt["H2"].value == "P0"
        son = next(r for r in range(8, 80) if str(mt[f"E{r}"].value or "").startswith("Toplam"))
        assert D_(str(mt[f"H{son}"].value)) == 64
        assert "-TASLAK" not in render.dosya_adi(b, h) and "(MART 2026)" in render.dosya_adi(b, h)
    finally:
        _aylik_temizle(p, s)


def test_aylik_fatura_farki_vade_belirsiz_ve_eski_veri():
    # S10: aylık idari kayıttan fatura onaysız kesilir (sahte onay yok, durum “kayıtlı” kalır); sonradan metraj düzeltilirse fatura yeniden
    # yazılmaz, fark gösterilir; onay tarihine bağlı vade uydurulmaz. Onay akışındaki saklı ağaçlar (demo) değişmez. HR50: kursuz XLSX.
    from uygulama import aylik, fatura, rapor, tahsilat
    once = {h["id"]: json.dumps(h["hesap_kopya"], sort_keys=True) for h in db.liste("hakedisler") if h.get("hesap_kopya")}
    p, s = _aylik_sozlesme([("k1", 100, [("toplam", "TL", 10)])], kural={"kdv": 0.2, "vade": {"baslangic": "onay", "gun": 30}})
    try:
        oz = _mh(s["id"], "2026-02", "k1", [_olcu("a", 30)])
        h = oz["kayit"]
        f = fatura.kes(h, "TL", "AYLIK-F-0001", "2026-03-05")
        assert f["matrah"] == 300 and db.getir("hakedisler", h["id"])["durum"] == "kayitli" and not db.getir("hakedisler", h["id"]).get("onay_tarihi")
        _mh(s["id"], "2026-02", "k1", [_olcu("a", 35)])  # geçmiş düzeltme
        assert db.getir("faturalar", f["id"])["matrah"] == 300  # fatura değişmedi
        fk = aylik.ozet(s["id"], "2026-02")["fatura_farklari"]
        assert len(fk) == 1 and D_(fk[0]["fark"]) == 50
        a = next(x for x in tahsilat.alacaklar("2026-06-01") if x["fatura_id"] == f["id"])
        assert a["vade"] is None and "belirsiz" in a["vade_notu"]
        rapor.xlsx([{"tarih": "2026-03-05", "fis": "TS", "belge": "x", "hesap": "740", "cari": "", "aciklama": "", "borc": "1", "alacak": "0",
                     "para": "EUR", "kur": "", "tl_borc": "", "tl_alacak": ""}], _CIKTI / "hr50.xlsx")  # HR50: boş TL alanı hata vermez
        db.sil("faturalar", f["id"])
    finally:
        _aylik_temizle(p, s)
    sonra = {h["id"]: json.dumps(h["hesap_kopya"], sort_keys=True) for h in db.liste("hakedisler") if h.get("hesap_kopya")}
    assert once == sonra  # onay akışının saklı ağaçları aynı


def test_metraj_uretim_hakedise_gecmez():
    # R7 (2026-10-01): metraj = ÜRETİM — kaydı hakediş açmaz, tutarı değiştirmez; hakediş miktarı elle (bu ay), toplam = önceki ay + bu ay;
    # üretim farkı = üretim − hakediş; fiyat kilidi yalnız hakedişe girmiş pozda (üretim kilitlemez).
    from uygulama import aylik, ilerleme, sozlesme as sz
    p, s = _aylik_sozlesme([("k1", 100, [("toplam", "TL", 10)]), ("k2", 50, [("toplam", "TL", 4)])])
    try:
        aylik.metraj_kaydet(s["id"], "2026-02", "k1", [_olcu("a", 30)])
        assert not aylik.kayit(s["id"], "2026-02") and not sz.fiyat_kilitli_kalemler(s["id"])
        oz = aylik.hakedis_kaydet(s["id"], "2026-02", {"miktarlar": {"k1": 25}})
        assert D_(_satir_agac(oz, "k1")["miktar"]["toplam"]) == 25 and D_(_kalem_agac(oz["agac"], "TL", "A")["bu"]) == 250
        pz = _poz(oz, "k1")
        assert D_(pz["uretim"]["birikmis"]) == 30 and D_(pz["uretim"]["fark"]) == 5 and D_(pz["miktar"]["yapilan"]) == 25 and D_(pz["miktar"]["kalan"]) == 75
        aylik.metraj_kaydet(s["id"], "2026-02", "k1", [_olcu("a", 40)])  # üretim değişti → hakediş aynı
        assert D_(_kalem_agac(aylik.ozet(s["id"], "2026-02")["agac"], "TL", "A")["bu"]) == 250
        oz = aylik.hakedis_kaydet(s["id"], "2026-03", {"miktarlar": {"k1": 10, "k2": 3}})
        r = _satir_agac(oz, "k1")
        assert (D_(r["miktar"]["onceki"]), D_(r["miktar"]["bu"]), D_(r["miktar"]["toplam"])) == (25, 10, 35)
        assert sz.fiyat_kilitli_kalemler(s["id"]) == {"k1", "k2"}
        oz = aylik.hakedis_kaydet(s["id"], "2026-03", {"miktarlar": {"k2": None}})  # miktar silinir, diğer poz kalır
        assert D_(_satir_agac(oz, "k2")["miktar"]["toplam"]) == 0 and D_(_satir_agac(oz, "k1")["miktar"]["bu"]) == 10
        with _raises(ValueError):
            aylik.hakedis_kaydet(s["id"], "2026-03", {"miktarlar": {"yok": 1}})
        seri = ilerleme.aylik_seri(db.getir("sozlesmeler", s["id"]), "2026-03")
        assert [(x["ay"], x["imalat"].get("TL"), x["uretim"].get("TL")) for x in seri] == [("2026-02", "250.00", "400.00"), ("2026-03", "100.00", None)]
    finally:
        _aylik_temizle(p, s)


def test_goc6_miktar_gecisi_tutarlari_korur():
    # Göç 6: R1 kuralıyla (miktar = ölçü satırları; kaydı olmayan ayın satırı sonraki kayda) kurulmuş eski veride ağaçlar aynı kalır; idempotent.
    from uygulama import aylik, metraj as mt
    p, s = _aylik_sozlesme([("k1", 100, [("toplam", "TL", 10)])])
    try:
        aylik.metraj_kaydet(s["id"], "2026-02", "k1", [_olcu("a", 30)])
        aylik.metraj_kaydet(s["id"], "2026-03", "k1", [_olcu("b", 5)])  # martın kaydı yok → nisana sayılırdı
        aylik.metraj_kaydet(s["id"], "2026-04", "k1", [_olcu("c", 7)])
        m = mt.kayit(s["id"], "k1")
        db.kaydet("metrajlar", {**m, "satirlar": m["satirlar"] + [{"uid": "eski", "aciklama": "aysız", "boy": 2}]})  # ayı olmayan eski satır
        for ay in ("2026-02", "2026-04"):
            x = aylik._yeni_kayit(s, ay)
            db.kaydet("hakedisler", {k: v for k, v in x.items() if k != "miktar_kaynagi"})
        assert aylik.miktar_gecisi() == 2 and aylik.miktar_gecisi() == 0
        toplam = {a: D_(_satir_agac(aylik.ozet(s["id"], a), "k1")["miktar"]["toplam"]) for a in ("2026-02", "2026-04")}
        assert toplam == {"2026-02": 32, "2026-04": 44}  # R1: şubat 30 + aysız 2; nisan 30 + 5 + 7 + 2
        assert aylik.kayit(s["id"], "2026-04")["miktar_kaynagi"] == "gecis_metraj"
    finally:
        _aylik_temizle(p, s)


def test_iki_teminat_ve_ozel_kesinti():
    # R7: kesin ve nakit teminat ayrı oran / ayrı kesinti satırı; “+ Kesinti ekle” (ad + %) geçerlilik ayından itibaren; oran 0 → iptal; geçmiş ay aynı.
    from uygulama import aylik
    p, s = _aylik_sozlesme([("k1", 100, [("toplam", "TL", 10)])])
    try:
        for ay in ("2026-02", "2026-03", "2026-04"):
            aylik.hakedis_kaydet(s["id"], ay, {"miktarlar": {"k1": 10}})
        o = aylik.oran_degistir(s["id"], "2026-03", {"nakit_teminat": 0.05, "kesin_teminat": 0.06, "ekler": [{"ad": "Sosyal tesis payı", "oran": 0.02}]})
        assert D_(o["nakit_teminat"]["oran"]) == Decimal("0.05") and D_(o["kesin_teminat"]["oran"]) == Decimal("0.06")
        ozel = next(d for d in o["diger"] if d["ad"] == "Sosyal tesis payı")
        assert ozel["ozel"] and ozel["kod"].startswith("ozel_")
        agac = {a: aylik.ozet(s["id"], a)["agac"] for a in ("2026-02", "2026-03")}
        assert _kalem_agac(agac["2026-02"], "TL", "kesin_teminat") is None and _kalem_agac(agac["2026-02"], "TL", ozel["kod"]) is None
        assert [D_(_kalem_agac(agac["2026-03"], "TL", k)["bu"]) for k in ("nakit_teminat", "kesin_teminat", ozel["kod"])] == [5, 6, 2]
        aylik.oran_degistir(s["id"], "2026-04", {"diger": {ozel["kod"]: 0}, "kesin_teminat": 0})
        a4 = aylik.ozet(s["id"], "2026-04")["agac"]
        assert _kalem_agac(a4, "TL", ozel["kod"]) is None and _kalem_agac(a4, "TL", "kesin_teminat") is None
        assert D_(_kalem_agac(aylik.ozet(s["id"], "2026-03")["agac"], "TL", ozel["kod"])["bu"]) == 2  # geçmiş ay aynı
        with _raises(ValueError):
            aylik.oran_degistir(s["id"], "2026-04", {"ekler": [{"ad": "", "oran": 0.01}]})
    finally:
        _aylik_temizle(p, s)


def test_aylik_hakedis_onizle_ac_ve_sil():
    # R7: kaydetmeden önizleme hiçbir şey yazmaz (sanal ay da); “+ Yeni ay” boş kayıt açar; faturalı ay silinmez (409), faturasız silinir.
    from uygulama import aylik, fatura
    p, s = _aylik_sozlesme([("k1", 100, [("toplam", "TL", 10)])])
    try:
        on = aylik.hakedis_onizle(s["id"], "2026-02", {"miktarlar": {"k1": 12}})
        assert on["kaydedilmemis"] and on["kayit"].get("sanal") and D_(_kalem_agac(on["agac"], "TL", "A")["bu"]) == 120 and not aylik.kayit(s["id"], "2026-02")
        oz = aylik.hakedis_ac(s["id"], "2026-02")
        assert not oz["kayit"].get("sanal") and D_(_kalem_agac(oz["agac"], "TL", "A")["bu"]) == 0
        aylik.hakedis_kaydet(s["id"], "2026-02", {"miktarlar": {"k1": 12}})
        on = aylik.hakedis_onizle(s["id"], "2026-02", {"miktarlar": {"k1": 20}})
        assert D_(_kalem_agac(on["agac"], "TL", "A")["bu"]) == 200 and D_(_kalem_agac(aylik.ozet(s["id"], "2026-02")["agac"], "TL", "A")["bu"]) == 120
        h = aylik.kayit(s["id"], "2026-02")
        f = fatura.kes(h, "TL", "AYLIK-SIL-0001", "2026-03-05")
        with _raises(PermissionError):
            aylik.hakedis_sil(s["id"], "2026-02")
        db.sil("faturalar", f["id"])
        aylik.hakedis_sil(s["id"], "2026-02")
        assert not aylik.kayit(s["id"], "2026-02")
    finally:
        _aylik_temizle(p, s)


def test_proje_takibi_poz_gecmisi():
    # R9: Proje Takibi poz detayı — ay ay üretim (ölçü satırı + açıklama) ve hakediş, birikmişler, fark, hakediş tutarı / notu; rapor ayı sonrası yok.
    from uygulama import aylik, ilerleme
    p, s = _aylik_sozlesme([("k1", 100, [("toplam", "TL", 10)])])
    try:
        aylik.metraj_kaydet(s["id"], "2026-02", "k1", [{"uid": "a", "aciklama": "kuzey", "benzer": 30}, {"uid": "b", "aciklama": "kapı", "benzer": -2}])
        aylik.hakedis_kaydet(s["id"], "2026-02", {"miktarlar": {"k1": 25}, "not": "ilk ay"})
        aylik.metraj_kaydet(s["id"], "2026-03", "k1", [{"uid": "c", "aciklama": "güney", "benzer": 10}])
        aylik.hakedis_kaydet(s["id"], "2026-04", {"miktarlar": {"k1": 13}})
        aylik.metraj_kaydet(s["id"], "2026-05", "k1", [{"uid": "d", "aciklama": "sonra", "benzer": 99}])
        g = ilerleme.poz_gecmisi(s["id"], "k1", "2026-04")
        ozet = [(x["ay"], D_(x["uretim"]), D_(x["hakedis"]), D_(x["uretim_kum"]), D_(x["hakedis_kum"]), x["hakedis_no"]) for x in g["aylar"]]
        assert ozet == [("2026-02", 28, 25, 28, 25, 1), ("2026-03", 10, 0, 38, 25, None), ("2026-04", 0, 13, 38, 38, 2)]
        subat = g["aylar"][0]
        assert [o["aciklama"] for o in subat["olcu"]] == ["kuzey", "kapı"] and subat["not"] == "ilk ay" and D_(subat["hakedis_tutar"]["TL"]) == 250
        assert D_(g["toplam"]["fark"]) == 0 and D_(g["toplam"]["kalan"]) == 62 and D_(g["aylar"][1]["uretim_tutar"]["TL"]) == 100
    finally:
        _aylik_temizle(p, s)


def test_poz_aktar_kaynak_bolunur():
    # R11: A idarisinin pozunun %15'i B idarisine — kaynak bölünür (100 → 85 + 15), ortak_poz anahtarı ikisinde; kullanılmamışsa ilk miktar da
    # bölünür (bütçe toplamı aynı); kullanılmışsa kapsam geçmişi + hedef ilk 0; hakedişe girmiş miktar aktarılamaz; farklı yön / bağlı taşeron reddedilir.
    from uygulama import aylik, ilerleme
    p, a = _aylik_sozlesme([("k1", 100, [("toplam", "TL", 10)])])
    b = db.kaydet("sozlesmeler", {**{x: v for x, v in a.items() if x not in ("id", "kalemler", "no")}, "no": "AKTAR-B", "kalemler": []})
    try:
        aylik.poz_aktar(b["id"], a["id"], "k1", 15)
        ka, kb = db.getir("sozlesmeler", a["id"])["kalemler"][0], db.getir("sozlesmeler", b["id"])["kalemler"][0]
        assert (ka["sozlesme_miktari"], ka["ilk_miktar"], kb["sozlesme_miktari"], kb["ilk_miktar"]) == (85.0, 85.0, 15.0, 15.0)
        assert ka["ortak_poz"] == kb["ortak_poz"] and kb["poz_no"] == "K1" and kb["bilesenler"][0]["bf"] == 10
        assert D_(db.getir("sozlesmeler", b["id"])["bedel"]["TL"]) == 150
        aylik.hakedis_kaydet(a["id"], "2026-02", {"miktarlar": {"k1": 80}})
        with _raises(ValueError):
            aylik.poz_aktar(b["id"], a["id"], "k1", 10)  # kalan 5
        aylik.poz_aktar(b["id"], a["id"], "k1", 5, ay="2026-03")  # kullanılmış kaynak: geçmiş + hedef ilk 0
        ka = db.getir("sozlesmeler", a["id"])["kalemler"][0]
        yeni = db.getir("sozlesmeler", b["id"])["kalemler"][1]
        assert ka["sozlesme_miktari"] == 80.0 and ka["kapsam_gecmisi"][-1]["neden"] == "pay_aktarimi" and yeni["ilk_miktar"] == 0
        assert ilerleme.poz_durumu(db.getir("sozlesmeler", a["id"]), "2026-03")[0]["ortak_poz"] == ka["ortak_poz"] == yeni["ortak_poz"]
        tas = db.kaydet("sozlesmeler", {**{x: v for x, v in a.items() if x not in ("id", "kalemler", "no")}, "yon": "taseron", "no": "AKTAR-T", "kalemler": []})
        with _raises(ValueError):
            aylik.poz_aktar(tas["id"], a["id"], "k1", 1)  # yön farklı
        db.sil("sozlesmeler", tas["id"])
        bt = db.kaydet("sozlesmeler", {**{x: v for x, v in a.items() if x not in ("id", "kalemler", "no")}, "yon": "taseron", "no": "AKTAR-BT",
                                       "ust_sozlesme_id": a["id"], "kalemler": []})
        bt2 = db.kaydet("sozlesmeler", {**{x: v for x, v in bt.items() if x not in ("id", "no")}, "no": "AKTAR-BT2"})
        from uygulama import sozlesme as sz
        sz.bagli_taseronlari_esitle(a["id"])
        with _raises(PermissionError):
            aylik.poz_aktar(bt2["id"], bt["id"], db.getir("sozlesmeler", bt["id"])["kalemler"][0]["uid"], 1)  # bağlı taşeronda aktarım yok
        db.sil("sozlesmeler", bt["id"])
        db.sil("sozlesmeler", bt2["id"])
    finally:
        db.sil("sozlesmeler", b["id"])
        _aylik_temizle(p, a)


def test_yedekleme_klasoru_otomatik_onizleme_donus():
    # R13: yedek klasörü test veritabanının yanında (gerçek yedekleme/ klasörüne yazılmaz); otomatik yedek içerik aynıysa yeni dosya açmaz,
    # 30'dan fazlası silinir; önizleme yedekten sonraki değişikliği uyarır; yeni sürümün yedeği reddedilir; .db yedeğine dönüş öncesi güvenlik kopyası.
    import time
    assert yedek.klasor().resolve() == (_gecici.parent / "yedekleme").resolve() and yedek.klasor().resolve() != (ayar.KOK / "yedekleme").resolve()
    ilk = yedek.otomatik_yedek("test")
    assert ilk and ilk.exists() and yedek.otomatik_yedek("test") is None  # değişiklik yok
    p = db.kaydet("projeler", {"kod": "YEDEK-R13", "ad": "otomatik yedek denemesi"})
    try:
        ikinci = yedek.otomatik_yedek("test")
        assert ikinci and ikinci != ilk
        j = yedek.elle_yedek()
        assert j["ad"].endswith(".json") and (yedek.klasor() / "elle" / j["ad"]).exists()
        veri = json.loads((yedek.klasor() / "elle" / j["ad"]).read_text(encoding="utf-8"))
        assert veri["bilgisayar"] and veri["veri_surumu"] == goc.SURUM and veri["program_surumu"]
        assert yedek.onizle(veri)["uyarilar"] == []
        time.sleep(1.1)
        db.kaydet("projeler", {**p, "ad": "yedekten sonra değişti"})
        on = yedek.onizle(veri)
        assert on["uyarilar"] and "kaybolur" in on["uyarilar"][0] and on["yedek"]["sayilar"]["projeler"] == on["mevcut"]["sayilar"]["projeler"]
        with _raises(ValueError):
            yedek.onizle({**veri, "veri_surumu": goc.SURUM + 1})
        with _raises(ValueError):
            yedek.dosya_yolu("otomatik", "../veri/hakedis.db")
        once = len(yedek.liste()["guvenlik"])
        r = yedek.db_geri_don("otomatik", ilk.name)  # proje eklenmeden önceki hâle
        assert r["ok"] and not any(x.get("kod") == "YEDEK-R13" for x in db.liste("projeler"))
        assert len(yedek.liste()["guvenlik"]) == once + 1
        eski = yedek.SAKLANAN_OTOMATIK
        yedek.SAKLANAN_OTOMATIK = 2
        for i in range(3):
            db.kaydet("projeler", {"kod": f"YEDEK-R13-{i}", "ad": "budama"})
            yedek.otomatik_yedek("budama")
        assert len(yedek.liste()["otomatik"]) == 2
        yedek.SAKLANAN_OTOMATIK = eski
    finally:
        for x in [x for x in db.liste("projeler") if str(x.get("kod")).startswith("YEDEK-R13")]:
            db.sil("projeler", x["id"])


def test_guncelleme_paketi_korunan_klasorler():
    # R13: güncelleme paketi yalnız program dosyaları; uygulanınca veri / yedek / logo dokunulmaz; önceki program zip'lenir; yol kaçışlı,
    # program dışı ya da özeti tutmayan paket reddedilir.
    import io
    import tempfile
    import zipfile
    from uygulama import guncelleme
    tmp = Path(tempfile.mkdtemp())
    zip_yolu = guncelleme.paket_olustur(hedef_klasor=tmp / "paket")
    icerik = zip_yolu.read_bytes()
    adlar = zipfile.ZipFile(io.BytesIO(icerik)).namelist()
    assert "guncelleme.json" in adlar and "uygulama/main.py" in adlar and "baslat.bat" in adlar
    assert not any(a.split("/")[0] in guncelleme.KORUNAN or "__pycache__" in a for a in adlar)
    hedef = tmp / "isbilgisayari"
    for yol, metin in (("veri/hakedis.db", "CANLI VERİ"), ("varliklar/logo.png", "LOGO"), ("yedekleme/otomatik/x.db", "YEDEK"),
                       ("uygulama/eski.py", "# eski")):
        (hedef / yol).parent.mkdir(parents=True, exist_ok=True)
        (hedef / yol).write_text(metin, encoding="utf-8")
    r = guncelleme.paket_uygula(icerik, kok=hedef)
    assert r["yazilan"] == len(adlar) - 1 and (hedef / "uygulama" / "main.py").exists()
    assert (hedef / "veri/hakedis.db").read_text(encoding="utf-8") == "CANLI VERİ" and (hedef / "varliklar/logo.png").read_text(encoding="utf-8") == "LOGO"
    assert (yedek.klasor() / "guncelleme" / r["onceki_program"]).exists()

    def paket(dosyalar):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for a, v in dosyalar.items():
                z.writestr(a, v)
            import hashlib
            z.writestr("guncelleme.json", json.dumps({"uygulama": "hakedis-istasyonu", "surum": "9", "dosyalar": [
                {"yol": a, "sha256": hashlib.sha256(v.encode()).hexdigest()} for a, v in dosyalar.items()]}))
        return b.getvalue()
    for kotu in ({"../kaçış.txt": "x"}, {"veri/hakedis.db": "x"}, {"rastgele/dosya.txt": "x"}):
        with _raises(ValueError):
            guncelleme.paket_oku(paket(kotu))
    with _raises(ValueError):
        guncelleme.paket_oku(b"zip degil")
    assert guncelleme.surum_anahtari("2026.10.01-10") > guncelleme.surum_anahtari("2026.10.01-9") > guncelleme.surum_anahtari("2026.9.30-99")


def test_cok_para_birimli_onizleme_eksik_para_hucresi():
    """R14: çok para birimli sade önizlemede (İMALAT İCMALİ) bir pozda olmayan para birimi boş hücre olur, şablon çökmez
    (DEMO-07 Eylül: F-01 yalnız TL, diğer pozlar EUR + TL — önceden `t1 = {}` → Undefined → Decimal hatası, 500)."""
    from jinja2 import Undefined
    assert render._para(Undefined(), "TL") == "" and render._sayi(Undefined()) == "" and render._bf(Undefined()) == ""
    if not any(p.get("kod") == "DEMO-07" for p in db.liste("projeler")):
        sahte_veri.yukle(["DEMO-07"])
    s = next(x for x in db.liste("sozlesmeler") if x.get("no") == "D7-ISV-2026-014")
    h = next(x for x in db.liste("hakedisler") if x.get("sozlesme_id") == s["id"] and x.get("ay") == "2026-09")
    assert "İMALAT İCMALİ" in render.html(render.baglam(h))


def test_bos_hakedis_ve_yasak_karakterli_poz_ciktisi():
    if _sablon_yok("ornek_sade.xlsx"):
        return
    """R14 güncelleme denemesi bulguları: (1) pozsuz sözleşmede açılmış boş aylık hakedişin önizleme / Excel'i çökmez (önceden KeyError 'TL');
    (2) poz no'daki '/' (ör. 'C-02/F') Excel sayfa adında '-' olur (önceden openpyxl 'Invalid character / found in sheet title' → Excel 400)."""
    import openpyxl
    from uygulama import aylik, excel_motoru
    assert excel_motoru.sayfa_adi("C-02/F") == "C-02-F" and excel_motoru.sayfa_adi("a[b]:c*?\\d") == "a-b--c---d"
    assert excel_motoru.sayfa_adi("") == "Sayfa" and len(excel_motoru.sayfa_adi("x" * 40)) == 31
    p, s = _aylik_sozlesme([])
    try:
        aylik.hakedis_ac(s["id"], "2026-02")
        h = aylik.kayit(s["id"], "2026-02")
        assert render.html(render.baglam(h))
        render.excel(h, _CIKTI / "bos.xlsx")
    finally:
        _aylik_temizle(p, s)
    p, s = _aylik_sozlesme([("k1", 100, [("toplam", "TL", 10)])])
    try:
        s["kalemler"][0]["poz_no"] = "C-02/F"
        s = db.kaydet("sozlesmeler", s)
        aylik.hakedis_kaydet(s["id"], "2026-02", {"miktarlar": {"k1": 5}})
        hedef = _CIKTI / "egik.xlsx"
        render.excel(aylik.kayit(s["id"], "2026-02"), hedef)
        assert "C-02-F" in openpyxl.load_workbook(hedef).sheetnames
    finally:
        _aylik_temizle(p, s)


if __name__ == "__main__":
    import inspect
    testler = [(ad, f) for ad, f in globals().items() if ad.startswith("test_") and inspect.isfunction(f)]
    for ad, f in testler:
        f()
        print("✓", ad)
    print(f"{len(testler)} test geçti")
