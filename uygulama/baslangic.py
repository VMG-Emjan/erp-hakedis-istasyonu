"""Başlangıç verisi (kalıcı; göç 2 ekler, idempotent): vergi/SGK parametreleri, sözleşme biçimi şablonları, işveren kural setleri.

Kaynaklar: iç notlar (parametreler) ; işveren kuralları uydurma örnek değerlerdir. Değerler varsayılandır: kullanıcı kararı (S14–S15) “faturada nasıl kesilmişse
o şekilde” → sözleşme kaydında ezilir. `dogrulandi: False` olanlar muhasebe / resmî kaynakla teyit bekler.
"""

# ------------------------------------------------------------------ parametreler (yürürlük tarihli)
# deger: oran (0.20 = %20) · kesir {"pay", "payda"} · tutar (TL)
PARAMETRELER = [
    {"anahtar": "kdv_genel", "ad": "KDV genel oran", "deger": 0.20, "birim": "oran", "yururluk_bas": "2023-07-10",
     "kaynak": "genel bilgi (KDV %18 → %20, 10.07.2023)", "dogrulandi": False},
    {"anahtar": "tevkifat_yapim", "ad": "KDV tevkifatı — yapım işleri", "deger": {"pay": 4, "payda": 10}, "birim": "kesir",
     "kod": "601", "yururluk_bas": "2015-01-01",
     "kaynak": "KDV GUT I/C-2.1.3.2.1 · frekansdenetim.com.tr (2021) · edonustur.com; kod 601", "dogrulandi": True},
    {"anahtar": "tevkifat_esik_ozel", "ad": "Tevkifat eşiği — özel sektör (KDV dahil iş bedeli)", "deger": 5000000, "birim": "TL",
     "yururluk_bas": "2026-01-01", "kaynak": "mikro.com.tr/tevkifat-siniri-nedir (2026); başlangıç tarihi doğrulanmadı · "
     "alt yüklenicide eşik tartışmalı (muhasebetr.com) → sözleşmede “manuel”", "dogrulandi": False},
    {"anahtar": "tevkifat_isgucu", "ad": "KDV tevkifatı — işgücü temini", "deger": {"pay": 9, "payda": 10}, "birim": "kesir",
     "kod": "606", "yururluk_bas": "2015-01-01", "kaynak": "genel bilgi", "dogrulandi": False},
    {"anahtar": "damga_sozlesme", "ad": "Damga vergisi — sözleşme", "deger": 0.00948, "birim": "oran", "yururluk_bas": "2015-01-01",
     "kaynak": "DVK 1 sayılı tablo I/A · hakedis.org · parasut.com (2026). Özel sektör hakedişi damgaya tabi değil (GİB özelgesi 08.06.2011)",
     "dogrulandi": True},
    {"anahtar": "damga_ust_sinir", "ad": "Damga vergisi belge başı üst sınır", "deger": 29115961.10, "birim": "TL",
     "yururluk_bas": "2026-01-01", "yururluk_bit": "2026-12-31", "kaynak": "parasut.com/blog/damga-vergisi (2026)", "dogrulandi": True},
    {"anahtar": "stopaj_yillara_sari", "ad": "Yıllara sari inşaat stopajı", "deger": 0.05, "birim": "oran", "yururluk_bas": "2021-03-01",
     "kaynak": "CBK 3491 · Andersen 2021/23", "dogrulandi": True},
    {"anahtar": "stopaj_yillara_sari_rayli", "ad": "Yıllara sari stopaj — raylı sistem / gemi", "deger": 0.01, "birim": "oran",
     "yururluk_bas": "2025-04-01", "kaynak": "CBK 9707 (RG 30.03.2025) · Andersen 2025/18", "dogrulandi": True},
    {"anahtar": "sgk_aio_celik", "ad": "SGK asgari işçilik — çelik konstrüksiyon", "deger": 0.09, "birim": "oran",
     "yururluk_bas": "2011-01-01", "kaynak": "muhasebenet.net (ikincil)", "dogrulandi": False},
    {"anahtar": "sgk_aio_cati", "ad": "SGK asgari işçilik — çatı onarım / yenileme", "deger": 0.15, "birim": "oran",
     "yururluk_bas": "2011-01-01", "kaynak": "muhasebenet.net (ikincil)", "dogrulandi": False},
    {"anahtar": "sgk_aio_yalitim", "ad": "SGK asgari işçilik — yalıtım", "deger": 0.12, "birim": "oran",
     "yururluk_bas": "2011-01-01", "kaynak": "muhasebenet.net (ikincil)", "dogrulandi": False},
    {"anahtar": "sgk_aio_aluminyum", "ad": "SGK asgari işçilik — alüminyum doğrama", "deger": 0.16, "birim": "oran",
     "yururluk_bas": "2011-01-01", "kaynak": "muhasebenet.net (ikincil)", "dogrulandi": False},
    {"anahtar": "sgk_aio_indirim", "ad": "SGK asgari işçilik indirimi (oranın eksiği)", "deger": 0.25, "birim": "oran",
     "yururluk_bas": "2026-05-16", "kaynak": "SGK Genelgesi 2026/16 (alomaliye.com 26.06.2026)", "dogrulandi": False},
    {"anahtar": "sgk_prim_orani", "ad": "SGK prim oranı (bloke hesabı)", "deger": 0.3875, "birim": "oran", "yururluk_bas": "2025-01-01",
     "kaynak": "örnek: %35,75 prim + %3 işsizlik", "dogrulandi": False},
    {"anahtar": "vergi_kaybi_orani", "ad": "Faturasız taşeron vergi kaybı (bilgi satırı)", "deger": 0.25, "birim": "oran",
     "yururluk_bas": "2025-01-01", "kaynak": "taşeron şablonu R5, KAPAK G26 — örnek değer", "dogrulandi": False},
]

# ------------------------------------------------------------------ kesinti tanımı yardımcısı
def K(kod, ad, tip, **kw):
    """Kesinti tanımı. tip: yuzde | sabit | birim_miktar | liste | avans_mahsup | sgk_bloke | damga_sozlesme | gecikme | formul
    matrah: kdv_haric | kdv_dahil | kdv | fatura_tutari | net_oncesi | sozlesme_bedeli | iscilik | kumulatif_imalat
    donemsellik: her | ilk | kesin | elle · mod: donemsel | kumulatif"""
    return {"kod": kod, "ad": ad, "tip": tip, "matrah": kw.pop("matrah", "kdv_haric"), "donemsellik": kw.pop("donemsellik", "her"),
            "mod": kw.pop("mod", "donemsel"), "faturaya_girer": kw.pop("faturaya_girer", False), **kw}


# ------------------------------------------------------------------ şablon kademesi (sözleşme biçimine göre)
SABLONLAR = [
    {"kademe": "sablon", "form": "ALT_YUKLENICI", "ad": "Alt yüklenici sözleşmesi (işveren → Örnek Yapı)",
     "degerler": {"kdv": {"param": "kdv_genel"}, "tevkifat": {"param": "tevkifat_yapim"}, "tevkifat_esik": {"param": "tevkifat_esik_ozel"},
                  "hakedis_donemi": "aylik", "zimni_onay": False, "is_artisi_tavani": 0.30, "kdv_konumu": "brut"},
     "kesintiler": [
         K("tevkifat", "KDV tevkifatı", "yuzde", matrah="kdv", param="tevkifat_yapim", faturaya_girer=True, sira=10),
         K("avans", "Avans mahsubu", "avans_mahsup", oran=0.25, tavan="bakiye", sira=20),
         K("nakit_teminat", "Nakit teminat", "yuzde", oran=0.05, iade_edilebilir=True, iade_tetik="gecici_kabul", sira=30),
         K("damga", "Sözleşme damga vergisi payı", "damga_sozlesme", matrah="sozlesme_bedeli", param="damga_sozlesme",
           donemsellik="ilk", sira=40),
         K("sgk_bloke", "SGK asgari işçilik blokesi", "sgk_bloke", aio_param="sgk_aio_celik", prim_param="sgk_prim_orani",
           iade_edilebilir=True, iade_tetik="prim_makbuzu", sira=50),
         K("sair", "Sair kesintiler (yemek, barınma, elektrik/su, İSG …)", "liste", kaynak="kesinti_kayitlari", matrah="kdv_dahil", sira=60),
         K("gecikme", "Gecikme cezası", "gecikme", matrah="sozlesme_bedeli", donemsellik="elle", sira=70),
     ]},
    {"kademe": "sablon", "form": "SIPARIS_PO", "ad": "Sipariş (PO)",
     "degerler": {"kdv": {"param": "kdv_genel"}, "hakedis_donemi": "tek_fatura", "kdv_konumu": "brut"},
     "kesintiler": [K("damga", "Sözleşme damga vergisi payı", "damga_sozlesme", matrah="sozlesme_bedeli", param="damga_sozlesme",
                      donemsellik="ilk", sira=40)]},
    {"kademe": "sablon", "form": "TEKLIF_ONAY", "ad": "İşverenin imzaladığı Örnek Yapı teklifi",
     "degerler": {"kdv": {"param": "kdv_genel"}, "tevkifat": {"param": "tevkifat_yapim"}, "tevkifat_esik": {"param": "tevkifat_esik_ozel"},
                  "hakedis_donemi": "aylik", "kdv_konumu": "brut", "kur_farki_faturasi": True},
     "kesintiler": [K("tevkifat", "KDV tevkifatı", "yuzde", matrah="kdv", param="tevkifat_yapim", faturaya_girer=True, sira=10)]},
    {"kademe": "sablon", "form": "MALZEME_SATIS", "ad": "Malzeme satış sözleşmesi (hakediş yok)",
     "degerler": {"kdv": {"param": "kdv_genel"}, "hakedis_donemi": "yok", "kdv_konumu": "brut"}, "kesintiler": []},
    {"kademe": "sablon", "form": "TASERON_MONTAJ", "ad": "Taşeron montaj sözleşmesi (Örnek Yapı → taşeron)",
     "degerler": {"kdv": 0, "kdv_konumu": "net", "hakedis_donemi": "aylik", "hazirlama": "ertesi ayın 5–10'u",
                  "odeme": "maaşlar ayın 5–10'u, bakiye onayı izleyen ayın 20–25'i", "vergi_kaybi": {"param": "vergi_kaybi_orani"}},
     "kesintiler": [
         K("teminat", "Nakit teminat", "yuzde", oran=0.10, matrah="kdv_dahil", iade_edilebilir=True, iade_tetik="kesin_kabul", sira=30),
         K("resmi_maas", "Resmi maaş (bordro)", "liste", kaynak="resmi_maaslar", sira=35),
         K("avans", "Avans mahsubu", "avans_mahsup", oran=1.0, tavan="bakiye", sira=20),
         K("diger", "Diğer kesintiler (İSG, yemek, KKD, başka ekip yevmiyesi …)", "liste", kaynak="kesinti_kayitlari", sira=60),
     ]},
]

# ------------------------------------------------------------------ işverenler ve işveren kademesi
# (taraf, kural seti) — UYDURMA örnek işverenler; değerler gösterim amaçlıdır (gerçek bir sözleşmeye dayanmaz)
ISVERENLER = [
    ({"kod": "MA", "kisa": "Müşteri A", "unvan": "Müşteri A İnşaat (örnek)", "nihai_idare": "İdare X"},
     {"degerler": {"sunma_gunu": 5, "onay_suresi_gun": 10, "vade": {"baslangic": "donem_sonu_ay_sonu", "gun": 30, "arac": "havale"},
                   "is_artisi_tavani": 0.30, "para_birimleri": ["EUR", "TL"], "bilesen_para": {"malzeme": "EUR", "iscilik": "TL"},
                   "kur_kurali": {"not": "EUR kısmı için kur hükmü yok (örnek)"}, "sgk_prim_orani": 0.3875,
                   "kesin_teminat_orani": 0.10, "ihzarat_odenir": False},
      "kesintiler": [K("gecikme", "Gecikme cezası", "gecikme", matrah="sozlesme_bedeli", gunluk_oran=0.004, tavan_oran=0.05,
                       donemsellik="elle", sira=70)],
      "kaynak": "örnek değerler"}),
    ({"kod": "MB", "kisa": "Müşteri B", "unvan": "Müşteri B Yapı (örnek, toplamda yuvarlama)", "nihai_idare": "İdare Y"},
     {"degerler": {"onay_suresi_gun": 14, "back_to_back": True, "yuvarlama": "toplam",
                   "kur_kurali": {"kaynak": "sirket", "ad": "Örnek kur tablosu USD/TRY", "tarih": "odeme_gunu"},
                   "is_artisi_tavani": 0.30, "sgk_aio": 0.06, "kesin_teminat_orani": 0.10},
      "kesintiler": [K("nakit_teminat", "Nakit teminat", "yuzde", oran=0, iptal=True, sira=30),
                     K("tevkifat", "KDV tevkifatı", "yuzde", matrah="kdv", iptal=True, sira=10),
                     K("kesin_teminat", "Kesin teminat kesintisi", "yuzde", oran=0.10, iade_edilebilir=True, iade_tetik="kesin_kabul", sira=35),
                     K("gecikme", "Gecikme cezası", "gecikme", matrah="sozlesme_bedeli", gunluk_oran=0.004, tavan_oran=0.10,
                       donemsellik="elle", sira=70)],
      "kaynak": "örnek değerler"}),
    ({"kod": "MC", "kisa": "Müşteri C", "unvan": "Müşteri C İnşaat (örnek)", "nihai_idare": ""},
     {"degerler": {"sunma_gunu": 20, "vade": {"baslangic": "fatura_teslimi", "gun": 30, "arac": "havale"}, "ihzarat_odenir": False,
                   "ybf_kar_orani": 0.10, "kesin_teminat_orani": 0.10, "personel_cezasi_gunluk": 5000},
      "kesintiler": [K("all_risk", "All Risk payı", "yuzde", oran=0.005, sira=55),
                     K("gecikme", "Gecikme cezası", "gecikme", matrah="sozlesme_bedeli", gunluk_oran=0.01, tavan_oran=0.10,
                       donemsellik="elle", sira=70)],
      "kaynak": "örnek değerler"}),
    ({"kod": "MD", "kisa": "Müşteri D", "unvan": "Müşteri D Yapı (örnek, zımni onay)", "nihai_idare": "İdare Z"},
     {"degerler": {"sunma_gunu": 5, "onay_suresi_gun": 7, "zimni_onay": True, "sgk_aio": 0.07, "is_artisi_tavani": None},
      "kesintiler": [K("nakit_teminat", "Nakit teminat", "yuzde", oran=0, iptal=True, sira=30)],
      "kaynak": "örnek değerler"}),
    ({"kod": "ME", "kisa": "Müşteri E", "unvan": "Müşteri E Teknoloji (örnek, belge zorunlu)", "nihai_idare": "İdare W"},
     {"degerler": {"sunma_gunu": 25, "onay_suresi_is_gunu": 15, "vade": {"baslangic": "onay", "gun": 45, "arac": "cek"},
                   "kur_kurali": {"kaynak": "tcmb_efektif_satis", "tarih": "odeme_gunu", "tavan": 50}, "sgk_aio": 0.09,
                   "sgk_prim_orani": 0.3775, "sgk_mod": "kumulatif", "belge_eksikse": "hakedis_yok_sayilir"},
      "kesintiler": [K("nakit_teminat", "Nakit teminat", "yuzde", oran=0, iptal=True, sira=30),
                     K("gecikme", "Gecikme cezası", "gecikme", matrah="sozlesme_bedeli", gunluk_oran=0.005, tavan_oran=0.10,
                       donemsellik="elle", sira=70)],
      "kaynak": "örnek değerler"}),
    ({"kod": "MF", "kisa": "Müşteri F", "unvan": "Müşteri F Mühendislik (örnek, USD)", "nihai_idare": "İdare X"},
     {"degerler": {"para_birimleri": ["USD"], "kur_kurali": {"kaynak": "tcmb_satis", "tarih": "odeme_gunu"}, "kur_farki_faturasi": True},
      "kesintiler": [],
      "kaynak": "örnek değerler"}),
]
