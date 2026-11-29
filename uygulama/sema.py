"""Kayıt şeması: zorunlu alanlar, seçenek listeleri, sayı alanları. `dogrula(tablo, veri)` → Türkçe hata listesi (boş = geçerli).
Şema izin verici: tanımsız ek alanlar serbest (JSON belge deposu); yalnız hesabı ve ilişkiyi bozacak şeyler denetlenir.
Alanların anlamı: iç tasarım notları."""
from .ayar import BIRIMLER, PARA_BIRIMLERI

FORMLAR = ["ALT_YUKLENICI", "SIPARIS_PO", "TEKLIF_ONAY", "MALZEME_SATIS", "TASERON_MONTAJ"]
FIYAT_TIPLERI = ["BIRIM_FIYAT", "GOTURU", "ANAHTAR_TESLIM_BF", "SABIT_FIYAT", "YEVMIYE", "KARMA"]
KALEM_FIYAT_TIPLERI = ["birim", "goturu", "yevmiye"]
KALEM_GRUPLARI = ["sozlesme", "ilave", "ybf", "zeyilname", "tutanak", "yardimci"]
HAKEDIS_TURLERI = ["ara", "kesin", "avans", "teminat_iadesi", "duzeltme"]
HAKEDIS_DURUMLARI = ["taslak", "gonderildi", "isveren_incelemede", "duzeltme", "onayli", "faturalandi", "odendi", "kayitli"]  # kayitli: aylık akış
KESINTI_TIPLERI = ["yuzde", "sabit", "birim_miktar", "liste", "avans_mahsup", "sgk_bloke", "damga_sozlesme", "gecikme", "formul"]
BELGE_SEVIYELERI = ["engeller", "uyarir", "gerekmez"]
MATRAHLAR = ["kdv_haric", "kdv_dahil", "kdv", "fatura_tutari", "net_oncesi", "sozlesme_bedeli", "iscilik", "kumulatif_imalat"]
DONEMSELLIK = ["her", "ilk", "kesin", "elle"]
BILESEN_ANAHTARLARI = ["malzeme", "iscilik", "iscilik_gg_kar", "gg_kar", "ekipman", "toplam"]

SEMA = {
    "projeler": {"zorunlu": ["kod", "ad"], "secenek": {"durum": ["aktif", "tamamlandi", "beklemede", "iptal"]}},
    "taraflar": {"zorunlu": ["tur", "kod", "unvan"], "secenek": {"tur": ["isveren", "taseron", "idare", "cari"]}},
    "parametreler": {"zorunlu": ["anahtar", "ad", "deger", "yururluk_bas"], "secenek": {"birim": ["oran", "kesir", "TL", "gun", "metin"]}},
    "kural_setleri": {"zorunlu": ["kademe", "ad"], "secenek": {"kademe": ["sablon", "isveren"], "form": FORMLAR}},
    "sozlesmeler": {"zorunlu": ["proje_id", "yon", "karsi_taraf_id", "form", "fiyat_tipi"],
                    "secenek": {"yon": ["idari", "taseron"], "form": FORMLAR, "fiyat_tipi": FIYAT_TIPLERI,
                                "durum": ["taslak", "imzali", "tamamlandi", "fesih"], "akis": ["onay", "aylik"]}},
    "degisiklikler": {"zorunlu": ["sozlesme_id", "tur"], "secenek": {"tur": ["zeyilname", "degisiklik_emri", "ybf_onayi"]}},
    "metrajlar": {"zorunlu": ["sozlesme_id", "kalem_uid"]},
    "puantajlar": {"zorunlu": ["sozlesme_id", "ay"]},
    "donemler": {"zorunlu": ["sozlesme_id", "kod", "bas", "bit"], "secenek": {"durum": ["acik", "kapali"]}},
    "hakedisler": {"zorunlu": ["sozlesme_id", "no", "tur", "durum"], "sayi": ["no"],
                   "secenek": {"tur": HAKEDIS_TURLERI, "durum": HAKEDIS_DURUMLARI, "akis": ["onay", "aylik"]}},
    "kesinti_kayitlari": {"zorunlu": ["sozlesme_id", "tur", "tarih"], "sayi": ["miktar", "birim_bedel", "tutar"],
                          "secenek": {"tur": ["malzeme_mahsubu", "yakit", "yemek", "konaklama", "kkd", "isg", "baska_ekip", "hizmet",
                                              "hasar", "diger"]}},
    "resmi_maaslar": {"zorunlu": ["sozlesme_id", "ay"]},
    "avanslar": {"zorunlu": ["sozlesme_id", "tarih", "tutar", "para"], "sayi": ["tutar"]},
    "cezalar": {"zorunlu": ["sozlesme_id", "yon", "tarih", "konu"], "sayi": ["gun", "tutar", "kesilecek_hakedis_no"],
                "secenek": {"yon": ["bize_kesilen", "bizim_kestigimiz"], "tur": ["gecikme", "isg", "personel", "diger"]}},
    "kurlar": {"zorunlu": ["tarih", "para", "deger", "kaynak"], "sayi": ["deger"],
               "secenek": {"kaynak": ["tcmb_alis", "tcmb_satis", "tcmb_efektif_satis", "sirket", "fatura", "elle"]}},
    "faturalar": {"zorunlu": ["yon", "para", "tarih"], "secenek": {"yon": ["satis", "alis"],
                                                                     "tip": ["TEVKIFAT", "SATIS", "IADE", "YANSITMA", "KUR_FARKI"]}},
    "odemeler": {"zorunlu": ["yon", "taraf_id", "tarih", "tutar", "para"], "sayi": ["tutar"],
                 "secenek": {"yon": ["tahsilat", "odeme"], "arac": ["havale", "cek", "dbs", "senet", "nakit"]}},
    "teminatlar": {"zorunlu": ["sozlesme_id", "tur", "tutar", "para"], "sayi": ["tutar"],
                   "secenek": {"tur": ["mektup_kesin", "mektup_avans", "nakit"]}},
    "kabuller": {"zorunlu": ["sozlesme_id", "tur"], "secenek": {"tur": ["gecici", "kesin", "idare_gecici", "idare_kesin"]}},
    "belgeler": {"zorunlu": ["sahip", "tur"]},
    "sablon_eslemeleri": {"zorunlu": ["ad"]},
}


def _sayi_mi(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _kalem_hatalari(k, i):
    h = []
    ad = f"kalem {i + 1}"
    for a in ("uid", "poz_no", "tanim", "birim", "fiyat_tipi", "grup"):
        if k.get(a) in (None, ""):
            h.append(f"{ad}: '{a}' gerekli")
    if k.get("fiyat_tipi") not in (None, "") and k["fiyat_tipi"] not in KALEM_FIYAT_TIPLERI:
        h.append(f"{ad}: fiyat tipi geçersiz ({k['fiyat_tipi']})")
    if k.get("grup") not in (None, "") and k["grup"] not in KALEM_GRUPLARI:
        h.append(f"{ad}: grup geçersiz ({k['grup']})")
    if k.get("birim") and k["birim"] not in BIRIMLER:
        h.append(f"{ad}: birim geçersiz ({k['birim']})")
    if k.get("sozlesme_miktari") is not None and not _sayi_mi(k["sozlesme_miktari"]):
        h.append(f"{ad}: sözleşme miktarı sayı olmalı")
    bilesenler = k.get("bilesenler") or []
    if not bilesenler:
        h.append(f"{ad}: en az bir fiyat bileşeni gerekli")
    for b in bilesenler:
        if b.get("para") not in PARA_BIRIMLERI:
            h.append(f"{ad}: bileşen para birimi geçersiz ({b.get('para')})")
        if b.get("oran") is not None:  # oranlı bileşen: taban bileşenlerin toplamı × oran (ör. GG + kâr %15)
            if not _sayi_mi(b["oran"]):
                h.append(f"{ad}: bileşen oranı sayı olmalı")
        elif not _sayi_mi(b.get("bf")):
            h.append(f"{ad}: bileşen birim fiyatı sayı olmalı")
    for j, a in enumerate(k.get("analiz") or []):
        if a.get("blok") not in ("malzeme", "iscilik", "ekipman"):
            h.append(f"{ad}: analiz satırı {j + 1}: blok malzeme / iscilik / ekipman olmalı")
        if a.get("para") not in PARA_BIRIMLERI or not _sayi_mi(a.get("bf")):
            h.append(f"{ad}: analiz satırı {j + 1}: para ve birim fiyat gerekli")
        for c in ("miktar", "kisi", "gun", "saat"):
            if a.get(c) not in (None, "") and not _sayi_mi(a[c]):
                h.append(f"{ad}: analiz satırı {j + 1}: {c} sayı olmalı")
    return h


_AY = __import__("re").compile(r"\d{4}-(0[1-9]|1[0-2])")


def dogrula(tablo, veri):
    s = SEMA.get(tablo)
    if s is None:
        return []
    h = [f"'{a}' gerekli" for a in s.get("zorunlu", []) if veri.get(a) in (None, "")]
    for a, secenekler in s.get("secenek", {}).items():
        if veri.get(a) not in (None, "") and veri[a] not in secenekler:
            h.append(f"'{a}' geçersiz: {veri[a]} (olabilecekler: {', '.join(secenekler)})")
    for a in s.get("sayi", []):
        if veri.get(a) is not None and not _sayi_mi(veri[a]):
            h.append(f"'{a}' sayı olmalı")
    if tablo == "sozlesmeler":
        uidler = [k.get("uid") for k in veri.get("kalemler") or []]
        if len(uidler) != len(set(uidler)):
            h.append("kalem uid'leri benzersiz olmalı")
        for i, k in enumerate(veri.get("kalemler") or []):
            h += _kalem_hatalari(k, i)
        for b in veri.get("zorunlu_belgeler") or []:
            if b.get("seviye") not in BELGE_SEVIYELERI:
                h.append(f"zorunlu belge '{b.get('tur')}': seviye geçersiz")
    if tablo == "kural_setleri":
        for k in veri.get("kesintiler") or []:
            if not k.get("kod") or k.get("tip") not in KESINTI_TIPLERI:
                h.append(f"kesinti '{k.get('kod')}': kod ve geçerli tip gerekli")
    if tablo == "metrajlar":
        uidler = [r.get("uid") for r in veri.get("satirlar") or []]
        if None in uidler or len(uidler) != len(set(uidler)):
            h.append("metraj satırlarının uid'i dolu ve benzersiz olmalı")
        for i, r in enumerate(veri.get("satirlar") or []):
            for a in ("benzer", "adet", "boy", "en", "yuk", "oran"):
                if r.get(a) is not None and not _sayi_mi(r[a]):
                    h.append(f"metraj satırı {i + 1}: '{a}' sayı olmalı")
            if any(not _sayi_mi(c) for c in r.get("carpanlar") or []):
                h.append(f"metraj satırı {i + 1}: çarpanlar sayı olmalı")
            if r.get("katman") not in (None, "olculen", "onayli"):
                h.append(f"metraj satırı {i + 1}: katman ölçülen ya da onaylı olmalı")
            if r.get("ilk_hakedis_no") is not None and (not isinstance(r["ilk_hakedis_no"], int) or r["ilk_hakedis_no"] < 1):
                h.append(f"metraj satırı {i + 1}: hakediş no 1 ya da büyük tam sayı olmalı")
            if r.get("ay") is not None and not _AY.fullmatch(str(r["ay"])):
                h.append(f"metraj satırı {i + 1}: ay YYYY-AA olmalı")
        for x in veri.get("ihzarat") or []:
            if not (isinstance(x.get("hakedis_no"), int) or _AY.fullmatch(str(x.get("ay") or ""))) or not _sayi_mi(x.get("miktar")) or x["miktar"] < 0:
                h.append("ihzarat: hakediş no (tam sayı) ya da ay (YYYY-AA), miktar 0 ya da pozitif sayı olmalı")
    if tablo == "hakedisler" and veri.get("akis") == "aylik":
        if not _AY.fullmatch(str(veri.get("ay") or "")):
            h.append("aylık hakediş: ay YYYY-AA olmalı")
        for x in veri.get("ek_kesintiler") or []:
            if not _sayi_mi(x.get("tutar")):
                h.append(f"aya özel kesinti '{x.get('aciklama')}': tutar sayı olmalı")
        for x in veri.get("satirlar") or []:  # R7: elle girilen bu ay miktarı (eksi = düzeltme)
            if not x.get("kalem_uid") or ("bu_ay" in x and not _sayi_mi(x.get("bu_ay"))):
                h.append(f"aylık hakediş satırı '{x.get('kalem_uid')}': bu ay miktarı sayı olmalı")
    if tablo == "puantajlar":
        import re
        if not re.fullmatch(r"\d{4}-\d{2}", str(veri.get("ay") or "")):
            h.append("puantaj ayı YYYY-AA olmalı")
        for s in veri.get("satirlar") or []:
            if not s.get("kisi_kod") or not s.get("kalem_uid"):
                h.append("puantaj satırı: kişi kodu ve kalem gerekli")
            for g, v in (s.get("gunler") or {}).items():
                if not str(g).isdigit() or not 1 <= int(g) <= 31 or not _sayi_mi(v) or not 0 <= v <= 1.5:
                    h.append(f"puantaj {s.get('kisi_kod')}: gün {g} geçersiz (1–31, değer 0–1,5)")
                    break
    return h
