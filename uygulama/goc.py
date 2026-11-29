"""Veri göçü (idempotent). Sunucu açılışında, seed sonrasında ve yedek geri yüklemeden sonra çalışır.
Kural: kayıt kayıt, tekrar edilebilir; veri silmez; eski alanlar okunmaya devam eder. Yeni göç → SURUM artır + test.

Sürüm 1: çatı (tablolar + profil yoksa varsayılan profil).
Sürüm 2: başlangıç verisi (`baslangic.py`) — parametreler (anahtar + yürürlük başı), sözleşme biçimi şablonları (form),
         işveren tarafları (kod) + işveren kural setleri. Yalnız EKSİK olan eklenir; kullanıcının değiştirdiği kayda dokunulmaz,
         kullanıcının sildiği başlangıç kaydı geri gelmez (`baslangic_eklenen` ayarı hatırlar).
Sürüm 3: onaylı hakedişin eksik `hesap_kopya`'sı sırayla bir kez hesaplanıp dondurulur (`durum.kopyalari_tamamla`; H5 öncesi kayıtlar).
Sürüm 4: onaylı hakedişin eksik `onaylar` kaydı İŞARETLİ eklenir (`durum.eksik_onay_kayitlari`: rol “kayıt öncesi”, kişi bilinmez; HR18).
Sürüm 5 (R1, 2026-10-01): aylık akış — sözleşme `akis`, kalem `ilk_miktar` (geçiş kapsamı), aylık sözleşmede eski taslak → aylık kayıt,
         metraj satırı `ay` (`aylik.gecis`; ayı belirlenemeyen dönüştürülmez → `aylik.uyarlama_raporu`).
Sürüm 6 (R7, 2026-10-01): aylık hakediş miktarı ELLE; metraj = üretim. Eski aylık kayda o günkü (metrajdan) bu ay miktarı yazılır
         (`aylik.miktar_gecisi`, `miktar_kaynagi: gecis_metraj`) → tutarlar değişmez.
Sürüm 7 (R10, 2026-10-01): idariye bağlı taşeronun pozları idarinin aynası (`sozlesme.bagli_gecisi`; fiyat korunur, eksik poz fiyatsız).
"""
from . import db

SURUM = 7


def _baslangic():
    from .baslangic import ISVERENLER, PARAMETRELER, SABLONLAR
    eklenen = set(db.ayar_getir("baslangic_eklenen") or [])
    degisti = False

    def bir_kez(anahtar, var_mi, ekle):
        nonlocal degisti
        if anahtar in eklenen:
            return
        if not var_mi():
            ekle()
            degisti = True
        eklenen.add(anahtar)

    for p in PARAMETRELER:
        a = f"parametre:{p['anahtar']}:{p['yururluk_bas']}"
        bir_kez(a, lambda p=p: any(x.get("anahtar") == p["anahtar"] and x.get("yururluk_bas") == p["yururluk_bas"]
                                   for x in db.liste("parametreler")),
                lambda p=p: db.kaydet("parametreler", {**p, "baslangic": True}))
    for s in SABLONLAR:
        bir_kez(f"sablon:{s['form']}", lambda s=s: any(k.get("kademe") == "sablon" and k.get("form") == s["form"]
                                                     for k in db.liste("kural_setleri")),
                lambda s=s: db.kaydet("kural_setleri", {**s, "baslangic": True}))
    for taraf, kural_seti in ISVERENLER:
        def taraf_id(kod=taraf["kod"]):
            return next((t["id"] for t in db.liste("taraflar") if t.get("tur") == "isveren" and t.get("kod") == kod), None)
        bir_kez(f"isveren:{taraf['kod']}", lambda: taraf_id() is not None,
                lambda taraf=taraf: db.kaydet("taraflar", {"tur": "isveren", **taraf, "aktif": True, "baslangic": True}))
        bir_kez(f"isveren_kural:{taraf['kod']}",
                lambda kod=taraf["kod"]: any(k.get("kademe") == "isveren" and k.get("isveren_kod") == kod for k in db.liste("kural_setleri")),
                lambda taraf=taraf, ks=kural_seti: db.kaydet("kural_setleri", {
                    "kademe": "isveren", "ad": f"{taraf['kisa']} varsayılanları", "isveren_kod": taraf["kod"],
                    "taraf_id": taraf_id(taraf["kod"]), **ks, "baslangic": True}))
    db.ayar_kaydet("baslangic_eklenen", sorted(eklenen))
    return degisti


def _yedek_al(ek):
    """Veri dönüştüren göçten önce veritabanının kopyası: yedekleme/guvenlik/hakedis-<zaman>-<ek>.db (R13; SQLite yedek API'si)."""
    from .yedek import guvenlik_kopyasi
    return guvenlik_kopyasi(ek)


def calistir():
    """Dönüş: bir şey değiştiyse True."""
    db.kur()
    onceki_kaynak, db.KAYNAK = db.KAYNAK, "goc"
    try:
        degisti = False
        if db.ayar_getir("profil") is None:
            from .seed import PROFIL
            db.ayar_kaydet("profil", PROFIL)
            degisti = True
        degisti = _baslangic() or degisti
        from .durum import eksik_onay_kayitlari, kopyalari_tamamla
        degisti = bool(kopyalari_tamamla()) or degisti
        degisti = bool(eksik_onay_kayitlari()) or degisti
        from .aylik import gecis, miktar_gecisi
        degisti = bool(gecis()) or degisti
        if any(h.get("akis") == "aylik" and not h.get("miktar_kaynagi") for h in db.liste("hakedisler")):
            _yedek_al("goc6")  # hakediş miktarı metrajdan elle değere taşınmadan önce
        degisti = bool(miktar_gecisi()) or degisti
        from .sozlesme import bagli_gecisi
        from .sozlesme import bagli_mi
        if any(bagli_mi(s) and any(not k.get("bagli") for k in s.get("kalemler") or [])
               for s in db.liste("sozlesmeler")) and (db.ayar_getir("goc_surumu") or 0) < 7:
            _yedek_al("goc7")
        degisti = bool(bagli_gecisi()) or degisti
        if (db.ayar_getir("goc_surumu") or 0) < SURUM:
            db.ayar_kaydet("goc_surumu", SURUM)
            degisti = True
        return degisti
    finally:
        db.KAYNAK = onceki_kaynak
