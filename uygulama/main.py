"""Hakediş İstasyonu — yerel web sunucusu.  Başlat: python -m uygulama.main  (veya baslat.bat)
Import göçü çalıştırır → geliştirmede her zaman HAKEDIS_DB=_calisma/test.db + HAKEDIS_PORT=8776."""
import json
from pathlib import Path
from datetime import date

from fastapi import Body, FastAPI, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import aylik, db, durum, fatura, ilerleme, goc, hakedis, islemler, karsilastir, kur, kural, metraj, puantaj, rapor, render, tahsilat, takip, sahte_veri, sema, sozlesme, vergi
from .ayar import ARAYUZ, BIRIMLER, PARA_BIRIMLERI, PORT, SEMBOL, VARLIKLAR

app = FastAPI(title="Hakediş İstasyonu")
db.kur()
try:  # R13: açılış yedeği (önceki kapanış yedeği alınamadıysa da veri korunur; içerik aynıysa yeni dosya yok)
    from . import yedek as _yedek
    _yedek.otomatik_yedek("acilis")
except Exception as e:  # noqa: BLE001 — yedek hatası programı açılmaktan alıkoymaz, ekrana yazılır
    print("UYARI: açılış yedeği alınamadı:", e)
if goc.calistir():
    print("Veri yeni sürüme taşındı.")


ARA_YEDEK_DAKIKA = 30


@app.on_event("startup")
def _ara_yedek_baslat():
    """R13 güvence: program açıkken 30 dakikada bir otomatik yedek (veri değiştiyse) — pencere sert kapansa da kayıp en çok yarım saat."""
    import threading
    import time
    from . import yedek

    def dongu():
        while True:
            time.sleep(ARA_YEDEK_DAKIKA * 60)
            try:
                yedek.otomatik_yedek("ara")
            except Exception as e:  # noqa: BLE001
                print("UYARI: ara yedek alınamadı:", e)
    threading.Thread(target=dongu, name="ara-yedek", daemon=True).start()


@app.on_event("shutdown")
def _kapanis_yedegi():
    """R13: program kapanırken (Ctrl+C) otomatik yedek; pencere kapatmayı `__main__`'deki konsol işleyicisi yakalar."""
    from . import yedek
    try:
        p = yedek.otomatik_yedek("kapanis")
        print("Kapanış yedeği:", p or "değişiklik yok")
    except Exception as e:  # noqa: BLE001
        print("UYARI: kapanış yedeği alınamadı:", e)

KAYIT_TABLOLARI = set(db.TABLOLAR)          # genel CRUD (yazılır)
OKUNUR_TABLOLAR = set(db.TUM_TABLOLAR)      # + yalnız-ekleme tabloları (denetim, onaylar, hakedis_surumleri): yalnız GET


def _tablo(t, yazma=True):
    if t not in (KAYIT_TABLOLARI if yazma else OKUNUR_TABLOLAR):
        if t in OKUNUR_TABLOLAR:
            raise HTTPException(405, f"{t} yalnız eklenir; değiştirilemez / silinemez")
        raise HTTPException(404, "Bilinmeyen tablo")
    return t


def _dogrula(tablo, veri, id_=None):
    hatalar = sema.dogrula(tablo, veri)
    if hatalar:
        raise HTTPException(400, "Kayıt geçersiz: " + "; ".join(hatalar))
    hata = sozlesme.benzersizlik_hatasi(tablo, veri, id_)
    if hata:
        raise HTTPException(409, hata)


def _turet(tablo, veri, eski=None):
    """Sunucuda türetilen alanlar: sözleşme bedeli (arayüz tutar hesaplamaz); aylık akış (R2): yeni sözleşme varsayılanı `aylik`,
    kalem kapsam geçmişi (`_kapsam_ayi` / `_kapsam_aciklama` geçici alanları saklanmaz)."""
    if tablo == "sozlesmeler":
        ay, aciklama = veri.pop("_kapsam_ayi", None), veri.pop("_kapsam_aciklama", "")
        if not eski:
            veri.setdefault("akis", "aylik")
        veri = sozlesme.kapsam_izle(eski, veri, ay, aciklama)
        if sozlesme.bagli_mi(veri):  # R10: idariye bağlı taşeronun pozları idariden
            idari = db.getir("sozlesmeler", veri["ust_sozlesme_id"])
            if not idari or idari.get("yon") != "idari":
                raise HTTPException(400, "Üst (idari) sözleşme bulunamadı")
            if idari.get("akis") == "aylik":
                veri = sozlesme.bagli_esitle(veri, idari)
        elif veri.get("yon") == "taseron" and veri.get("akis") == "aylik" and eski and eski.get("ust_sozlesme_id"):
            veri = sozlesme.bag_kaldir(veri)
        veri["bedel"] = sozlesme.bedel(veri)
    return veri


def _sozlesme_yaz(veri, eski=None):
    """Sözleşme kaydı + (idariyse) bağlı taşeronların eşitlenmesi tek işlemde."""
    with db.islem():
        s = db.kaydet("sozlesmeler", _turet("sozlesmeler", veri, eski))
        if s.get("yon") == "idari":
            sozlesme.bagli_taseronlari_esitle(s["id"])
    return db.getir("sozlesmeler", s["id"])


# ------------------------------------------------------------------ sabitler / profil

@app.get("/api/sabitler")
def sabitler():
    from . import yedek
    return {"para_birimleri": PARA_BIRIMLERI, "sembol": SEMBOL, "birimler": BIRIMLER, "tablolar": sorted(KAYIT_TABLOLARI),
            "formlar": sema.FORMLAR, "fiyat_tipleri": sema.FIYAT_TIPLERI, "hakedis_durumlari": sema.HAKEDIS_DURUMLARI,
            "hakedis_turleri": sema.HAKEDIS_TURLERI, "kalem_gruplari": sema.KALEM_GRUPLARI,
            "kalem_fiyat_tipleri": sema.KALEM_FIYAT_TIPLERI, "kesinti_tipleri": sema.KESINTI_TIPLERI, "matrahlar": sema.MATRAHLAR,
            "donemsellik": sema.DONEMSELLIK, "belge_seviyeleri": sema.BELGE_SEVIYELERI, "bilesen_anahtarlari": sema.BILESEN_ANAHTARLARI,
            "isveren_sablonlari": karsilastir.SABLONLAR, "program_surumu": yedek.program_surumu()}


@app.get("/api/profil")
def profil_getir():
    return db.ayar_getir("profil", {})


@app.put("/api/profil")
def profil_kaydet(veri: dict = Body(...)):
    return db.ayar_kaydet("profil", veri)


# ------------------------------------------------------------------ genel CRUD

@app.get("/api/kayit/{tablo}")
def liste(tablo: str):
    return db.liste(_tablo(tablo, yazma=False))


@app.get("/api/kayit/{tablo}/{id_}")
def getir(tablo: str, id_: int):
    v = db.getir(_tablo(tablo, yazma=False), id_)
    if not v:
        raise HTTPException(404, "Kayıt bulunamadı")
    return v


@app.post("/api/kayit/{tablo}")
def ekle(tablo: str, veri: dict = Body(...)):
    veri.pop("id", None)
    _dogrula(_tablo(tablo), veri)
    if tablo == "hakedisler":
        hata = durum.guncelleme_hatasi({}, veri)
        if hata:
            raise HTTPException(409, hata)
    if tablo == "sozlesmeler":
        return _sozlesme_yaz(veri)
    return db.kaydet(tablo, _turet(tablo, veri))


@app.put("/api/kayit/{tablo}/{id_}")
def guncelle(tablo: str, id_: int, veri: dict = Body(...)):
    eski = db.getir(_tablo(tablo), id_)
    if not eski:
        raise HTTPException(404, "Kayıt bulunamadı")
    _dogrula(tablo, veri, id_)
    if tablo == "sozlesmeler":
        hata = sozlesme.kaldirilan_kalem_engeli(eski, veri) or sozlesme.fiyat_degisim_engeli(eski, veri)
        if hata:
            raise HTTPException(409, hata)
        if eski.get("akis") and veri.get("akis") != eski.get("akis"):
            raise HTTPException(409, "Sözleşmenin akışı (aylık / onay) değiştirilemez")
    if tablo == "hakedisler":
        hata = durum.guncelleme_hatasi(eski, {**veri, "id": id_})
        if hata:
            raise HTTPException(409, hata)
    veri["id"] = id_
    if tablo == "sozlesmeler":
        return _sozlesme_yaz(veri, eski)
    return db.kaydet(tablo, _turet(tablo, veri, eski))


@app.delete("/api/kayit/{tablo}/{id_}")
def sil(tablo: str, id_: int):
    if tablo == "projeler" and (db.getir("projeler", id_) or {}).get("demo"):  # demo projesi: bağlı demo kayıtlarıyla birlikte (tek işlem)
        try:
            return {"ok": True, **sahte_veri.proje_sil(id_)}
        except PermissionError as e:
            raise HTTPException(409, str(e)) from None
    hata = sozlesme.silme_engeli(_tablo(tablo), id_)
    if hata:
        raise HTTPException(409, hata)
    db.sil(tablo, id_)
    return {"ok": True}


# ------------------------------------------------------------------ kural / parametre / demo

@app.get("/api/kural/{sozlesme_id}")
def kural_coz(sozlesme_id: int, tarih: str | None = None):
    s = db.getir("sozlesmeler", sozlesme_id)
    if not s:
        raise HTTPException(404, "Sözleşme bulunamadı")
    return _kural_json(s, tarih)


def _kural_json(s, tarih=None):
    try:
        r = kural.coz(s, tarih)
    except KeyError as e:
        raise HTTPException(400, str(e)) from None
    return {**r, "degerler": {a: (str(v) if not isinstance(v, (dict, list, str, bool, int, float, type(None))) else v)
                              for a, v in r["degerler"].items()}}


@app.post("/api/sozlesme/onizle")
def sozlesme_onizle(veri: dict = Body(...)):
    """Kaydedilmemiş taslak: kural çözümü (katmanlarıyla) + bedel + kalem birim fiyatı / tutarı + kalem kullanımı."""
    kullanim = sozlesme.kalem_kullanimi(veri["id"]) if veri.get("id") else {}
    try:
        kural_ = _kural_json(veri, veri.get("tarih"))
    except HTTPException as e:  # ör. sözleşme tarihinde geçerli parametre yok → panelde gösterilir, istek düşmez
        kural_ = {"hata": e.detail, "degerler": {}, "kesintiler": [], "kaynak": {}}
    kilitli = sorted(sozlesme.fiyat_kilitli_kalemler(veri["id"])) if veri.get("id") else []
    return {"kural": kural_, **sozlesme.onizleme(veri), "kullanim": kullanim, "fiyat_kilitli": kilitli, "hatalar": sema.dogrula("sozlesmeler", veri)}


# ------------------------------------------------------------------ H5: hakediş hesabı, yeni hakediş, onay

def _hakedis(id_):
    h = db.getir("hakedisler", id_)
    if not h:
        raise HTTPException(404, "Hakediş bulunamadı")
    return h


@app.get("/api/hakedis/{id_}/hesap")
def hakedis_hesap(id_: int):
    try:
        return hakedis.hesapla(_hakedis(id_))
    except (ValueError, KeyError) as e:
        raise HTTPException(400, str(e)) from None


@app.post("/api/hakedis/onizle")
def hakedis_onizle(veri: dict = Body(...)):
    """Kaydedilmemiş taslağın hesabı (arayüz tutar hesaplamaz). Onaylı hakedişte saklı kopya döner."""
    if veri.get("id") and (eski := db.getir("hakedisler", int(veri["id"]))) and eski.get("durum") in hakedis.ONAYLI:
        return hakedis.hesapla(eski)
    try:
        return hakedis.hesapla({**veri, "hesap_kopya": None} if veri.get("durum") not in hakedis.ONAYLI else veri)
    except (ValueError, KeyError) as e:
        raise HTTPException(400, str(e)) from None


@app.post("/api/hakedis/yeni")
def hakedis_yeni(veri: dict = Body(...)):
    try:
        return durum.yeni(int(veri["sozlesme_id"]), veri.get("tarih"), veri.get("tur") or "ara")
    except LookupError as e:
        raise HTTPException(404, str(e)) from None
    except (FileExistsError, PermissionError) as e:
        raise HTTPException(409, str(e)) from None


@app.post("/api/hakedis/{id_}/metrajdan")
def hakedis_metrajdan(id_: int):
    try:
        return durum.metrajdan_guncelle(_hakedis(id_))
    except PermissionError as e:
        raise HTTPException(409, str(e)) from None


@app.post("/api/hakedis/{id_}/onayla")
def hakedis_onayla(id_: int, veri: dict = Body(default={})):
    try:
        return durum.onayla(_hakedis(id_), veri.get("rol") or "", veri.get("onaylayan") or "", veri.get("not") or "", veri.get("belge_gerekce") or "",
                            veri.get("tarih"))
    except PermissionError as e:
        raise HTTPException(409, str(e)) from None
    except (ValueError, KeyError) as e:
        raise HTTPException(400, str(e)) from None


# ------------------------------------------------------------------ H9: gönder (sürüm), işveren dönüşü, revizyon, paraf, geçmiş

def _durum_islemi(f, *a, **k):
    try:
        return f(*a, **k)
    except PermissionError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@app.post("/api/hakedis/{id_}/gonder")
def hakedis_gonder(id_: int, veri: dict = Body(default={})):
    return _durum_islemi(durum.gonder, _hakedis(id_), veri.get("not") or "", veri.get("tarih"))


@app.post("/api/hakedis/{id_}/revize")
def hakedis_revize(id_: int, veri: dict = Body(default={})):
    return _durum_islemi(durum.revize, _hakedis(id_), veri.get("not") or "")


@app.post("/api/hakedis/{id_}/isveren")
def hakedis_isveren(id_: int, veri: dict = Body(...)):
    return _durum_islemi(durum.isveren_donusu, _hakedis(id_), veri.get("kararlar") or {}, veri.get("not") or "",
                         bool(veri.get("onayla")), veri.get("rol") or "İşveren", veri.get("onaylayan") or "", veri.get("tarih"),
                         veri.get("belge_gerekce") or "")


@app.post("/api/hakedis/{id_}/paraf")
def hakedis_paraf(id_: int, veri: dict = Body(...)):
    return _durum_islemi(durum.paraf, _hakedis(id_), veri.get("rol") or "", veri.get("onaylayan") or "", veri.get("not") or "")


@app.post("/api/hakedis/{id_}/karsilastir")
async def hakedis_karsilastir(id_: int, dosya: UploadFile):
    """İşverenin döndürdüğü Excel (kendi şablonu) ↔ hakediş: kalem ve tutar farkları + önerilen işveren kararları (kaydetmez)."""
    import tempfile
    h = _hakedis(id_)
    gecici = Path(tempfile.mkdtemp()) / "gelen.xlsx"
    gecici.write_bytes(await dosya.read())
    try:
        return karsilastir.isveren_excel(h, gecici)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    except Exception as e:  # noqa: BLE001 — bozuk / başka biçimde Excel
        raise HTTPException(400, f"Excel okunamadı: {e}") from None
    finally:
        gecici.unlink(missing_ok=True)
        gecici.parent.rmdir()


@app.get("/api/hakedis/{id_}/gecmis")
def hakedis_gecmis(id_: int):
    return durum.gecmis(_hakedis(id_))


# ------------------------------------------------------------------ H7: fatura (onaylı idari hakediş → e-fatura bilgisi), kur

@app.get("/api/hakedis/{id_}/fatura")
def hakedis_fatura(id_: int, tarih: str | None = None, kur_: float | None = Query(None, alias="kur"), para: str | None = None):
    """Para birimi başına fatura taslağı (kaydedilmemiş) + kayıtlı faturalar."""
    h = _hakedis(id_)
    try:
        paralar = [para] if para else list((hakedis.hesapla(h).get("paralar") or {}).keys())
        return {"taslaklar": [fatura.taslak(h, p, tarih, kur_ if para else None) for p in paralar], "faturalar": fatura.mevcut(id_)}
    except PermissionError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@app.post("/api/hakedis/{id_}/fatura")
def hakedis_fatura_kes(id_: int, veri: dict = Body(...)):
    h = _hakedis(id_)
    try:
        return fatura.kes(h, veri.get("para"), veri.get("no"), veri.get("tarih"), veri.get("kur"))
    except (PermissionError, FileExistsError) as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@app.get("/api/takip")
def takip_panosu(bugun: str | None = None):
    """H12: uyarı panosu + teminat / belge / kabul / ceza tabloları (tutarlar sunucuda)."""
    return takip.pano(bugun)


@app.get("/api/tahsilat")
def tahsilat_ozeti(bugun: str | None = None):
    """H13: alacaklar (satış faturası ↔ tahsilat), taşeron borçları, yaşlandırma (tutarlar sunucuda)."""
    return tahsilat.ozet(bugun)


@app.post("/api/tahsilat")
def tahsilat_kaydet(veri: dict = Body(...)):
    try:
        return tahsilat.kaydet(veri)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@app.get("/api/rapor/marj")
def rapor_marj(bugun: str | None = None):
    return rapor.marj(bugun)


@app.get("/api/rapor/nakit")
def rapor_nakit(bugun: str | None = None, ay: int = 6):
    return rapor.nakit(bugun, ay)


@app.get("/api/rapor/muhasebe")
def rapor_muhasebe(bas: str | None = None, bit: str | None = None, bicim: str = "json"):
    """Taslak yevmiye fişleri (tarih aralığı). bicim=csv (Türkçe Excel: BOM, `;`) | xlsx | json."""
    satirlar = rapor.muhasebe_fisleri(bas, bit)
    ad = f"muhasebe_{bas or 'bas'}_{bit or 'son'}"
    if bicim == "csv":
        return Response(rapor.csv_metni(satirlar).encode("utf-8"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{ad}.csv"'})
    if bicim == "xlsx":
        from .ayar import CIKTI
        CIKTI.mkdir(parents=True, exist_ok=True)
        yol = rapor.xlsx(satirlar, CIKTI / f"{ad}.xlsx")
        return FileResponse(yol, filename=yol.name, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return {"satirlar": satirlar, "hesaplar": rapor._hesaplar()}


@app.get("/api/kur")
def kur_bul(para: str, tarih: str | None = None):
    deger, kayit = kur.bul(para, tarih or date.today().isoformat())
    return {"para": para, "deger": float(deger) if deger is not None else None, "kayit": kayit}


# ------------------------------------------------------------------ H6: çıktılar (HTML önizleme, PDF, Excel R6) — hepsi hesap ağacından

def _cikti_hakedis(id_):
    return _hakedis(id_)


@app.get("/api/hakedis/{id_}/onizleme", response_class=HTMLResponse)
def hakedis_onizleme(id_: int):
    h = _cikti_hakedis(id_)
    return HTMLResponse(render.html(render.baglam(h)), headers={"Cache-Control": "no-store"})


@app.get("/api/hakedis/{id_}/excel")
def hakedis_excel(id_: int, bicim: str | None = None):
    h = _cikti_hakedis(id_)
    try:
        yol = render.isveren_excel(h) if bicim == "isveren" else render.excel(h)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return FileResponse(yol, filename=yol.name, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/api/hakedis/{id_}/pdf")
def hakedis_pdf(id_: int):
    h = _cikti_hakedis(id_)
    yol = render.pdf(h)
    return FileResponse(yol, filename=yol.name, media_type="application/pdf")


# ------------------------------------------------------------------ H4: metraj defteri, ihzarat, puantaj

TURETILEN_SATIR = ("miktar", "kilitli")  # arayüzün gösterdiği, saklanmayan alanlar


@app.get("/api/metraj/{sozlesme_id}")
def metraj_defteri(sozlesme_id: int):
    d = metraj.defter(sozlesme_id)
    if d is None:
        raise HTTPException(404, "Sözleşme bulunamadı")
    return d


@app.post("/api/metraj/onizle")
def metraj_onizle(veri: dict = Body(...)):
    satirlar = veri.get("satirlar") or []
    miktarlar = [float(metraj.satir_miktari(r)) for r in satirlar]
    return {"miktarlar": miktarlar, "toplam": float(sum((metraj.satir_miktari(r) for r in satirlar), metraj.Decimal(0)))}


@app.put("/api/metraj/{sozlesme_id}/{kalem_uid}")
def metraj_kaydet(sozlesme_id: int, kalem_uid: str, veri: dict = Body(...)):
    s = db.getir("sozlesmeler", sozlesme_id)
    if not s or not any(k.get("uid") == kalem_uid for k in s.get("kalemler") or []):
        raise HTTPException(404, "Sözleşme ya da kalem bulunamadı")
    if s.get("akis") == "aylik":
        raise HTTPException(409, "Aylık akış sözleşmesi: ölçü satırları ay seçilerek Metraj ekranından girilir (/api/aylik)")
    eski = metraj.kayit(sozlesme_id, kalem_uid)
    yeni = {**(eski or {}), "sozlesme_id": sozlesme_id, "kalem_uid": kalem_uid,
            "satirlar": [{k: v for k, v in r.items() if k not in TURETILEN_SATIR} for r in veri.get("satirlar") or []],
            "ihzarat": veri.get("ihzarat") or []}
    _dogrula("metrajlar", yeni)
    hata = metraj.kilit_hatasi(eski, yeni, metraj.son_onayli_no(sozlesme_id))
    if hata:
        raise HTTPException(409, hata)
    db.kaydet("metrajlar", yeni)
    return next(k for k in metraj.defter(sozlesme_id)["kalemler"] if k["uid"] == kalem_uid)


def _onayli_son_ay(sozlesme_id):
    donemler = {d["id"]: d.get("kod") for d in db.liste("donemler") if d.get("sozlesme_id") == sozlesme_id}
    aylar = [donemler.get(h.get("donem_id")) for h in db.liste("hakedisler")
             if h.get("sozlesme_id") == sozlesme_id and h.get("durum") in metraj.ONAYLI_DURUMLAR]
    return max((a for a in aylar if a), default="")


@app.get("/api/puantaj/{sozlesme_id}")
def puantaj_ozet(sozlesme_id: int):
    return {**puantaj.ozet(sozlesme_id), "kilitli_son_ay": _onayli_son_ay(sozlesme_id)}


@app.put("/api/puantaj/{sozlesme_id}/{ay}")
def puantaj_kaydet(sozlesme_id: int, ay: str, veri: dict = Body(...)):
    if not db.getir("sozlesmeler", sozlesme_id):
        raise HTTPException(404, "Sözleşme bulunamadı")
    if ay <= _onayli_son_ay(sozlesme_id):
        raise HTTPException(409, f"{ay} puantajı onaylı hakedişin döneminde; değiştirilemez")
    eski = next((p for p in puantaj.kayitlar(sozlesme_id) if p.get("ay") == ay), None)
    yeni = {**(eski or {}), "sozlesme_id": sozlesme_id, "ay": ay, "satirlar": veri.get("satirlar") or []}
    _dogrula("puantajlar", yeni)
    db.kaydet("puantajlar", yeni)
    return puantaj_ozet(sozlesme_id)


# ------------------------------------------------------------------ R2: aylık yarı manuel akış (iş mantığı aylik.py / ilerleme.py)

def _aylik(f, *a, **k):
    """aylik.* çağrısı: LookupError → 404, PermissionError / FileExistsError → 409, ValueError / KeyError → 400."""
    try:
        return f(*a, **k)
    except LookupError as e:
        raise HTTPException(404, str(e).strip("'")) from None
    except (PermissionError, FileExistsError) as e:
        raise HTTPException(409, str(e)) from None
    except (ValueError, KeyError) as e:
        raise HTTPException(400, str(e).strip("'")) from None


@app.get("/api/aylik/uyarlama")
def aylik_uyarlama():
    return aylik.uyarlama_raporu()


@app.get("/api/aylik/{sozlesme_id}")
def aylik_liste(sozlesme_id: int):
    return _aylik(aylik.aylar, sozlesme_id)


@app.get("/api/aylik/{sozlesme_id}/{ay}")
def aylik_ozet(sozlesme_id: int, ay: str):
    return _aylik(aylik.ozet, sozlesme_id, ay)


@app.put("/api/aylik/{sozlesme_id}/{ay}/metraj/{kalem_uid}")
def aylik_metraj(sozlesme_id: int, ay: str, kalem_uid: str, veri: dict = Body(...)):
    return _aylik(aylik.metraj_kaydet, sozlesme_id, ay, kalem_uid, veri.get("satirlar") or [])


@app.post("/api/aylik/{sozlesme_id}/{ay}/onizle")
def aylik_onizle(sozlesme_id: int, ay: str, veri: dict = Body(...)):
    return _aylik(aylik.onizle, sozlesme_id, ay, veri.get("kalem_uid"), veri.get("satirlar") or [])


@app.put("/api/aylik/{sozlesme_id}/{ay}/bilgiler")
def aylik_bilgiler(sozlesme_id: int, ay: str, veri: dict = Body(...)):
    """No / tarih / not / aya özel kesintiler / `miktarlar {kalem_uid: bu ay}` (R7: hakediş miktarı elle)."""
    return _aylik(aylik.hakedis_kaydet, sozlesme_id, ay, veri)


@app.post("/api/aylik/{sozlesme_id}/{ay}/hakedis-onizle")
def aylik_hakedis_onizle(sozlesme_id: int, ay: str, veri: dict = Body(...)):
    return _aylik(aylik.hakedis_onizle, sozlesme_id, ay, veri)


@app.post("/api/aylik/{sozlesme_id}/{ay}")
def aylik_hakedis_ac(sozlesme_id: int, ay: str):
    return _aylik(aylik.hakedis_ac, sozlesme_id, ay)


@app.delete("/api/aylik/{sozlesme_id}/{ay}")
def aylik_hakedis_sil(sozlesme_id: int, ay: str):
    return _aylik(aylik.hakedis_sil, sozlesme_id, ay)


@app.post("/api/aylik/{sozlesme_id}/{ay}/kopyala")
def aylik_kopyala(sozlesme_id: int, ay: str, veri: dict = Body(...)):
    return _aylik(aylik.kopyala, sozlesme_id, ay, veri.get("hedef_uid"), int(veri.get("kaynak_sozlesme_id") or 0), veri.get("kaynak_uid"),
                  veri.get("satir_uidleri"), veri.get("kaynak_ay"), bool(veri.get("onizleme")))


@app.get("/api/aylik/{sozlesme_id}/{ay}/gecmis")
def aylik_gecmis(sozlesme_id: int, ay: str):
    return _aylik(aylik.gecmis, sozlesme_id, ay)


@app.get("/api/proje-takip/{proje_id}")
def proje_takip(proje_id: int, ay: str | None = None):
    return _aylik(ilerleme.proje_ozet, proje_id, ay or date.today().isoformat()[:7])


@app.get("/api/proje-takip/poz/{sozlesme_id}/{kalem_uid}")
def proje_takip_poz(sozlesme_id: int, kalem_uid: str, ay: str | None = None):
    """Proje Takibi poz detayı (R9): ay ay üretim + hakediş, açıklamalar."""
    return _aylik(ilerleme.poz_gecmisi, sozlesme_id, kalem_uid, ay or date.today().isoformat()[:7])


@app.get("/api/sozlesme/{sozlesme_id}/kartlar")
def sozlesme_kartlar(sozlesme_id: int, ay: str | None = None):
    return _aylik(aylik.sozlesme_kartlari, sozlesme_id, ay)


@app.get("/api/sozlesme/{sozlesme_id}/oranlar")
def sozlesme_oranlar(sozlesme_id: int, ay: str | None = None):
    return _aylik(aylik.sade_oranlar, sozlesme_id, ay)


@app.put("/api/sozlesme/{sozlesme_id}/oranlar")
def sozlesme_oran_degistir(sozlesme_id: int, veri: dict = Body(...)):
    return _aylik(aylik.oran_degistir, sozlesme_id, veri.get("ay"), veri.get("alanlar") or {}, veri.get("aciklama") or "")


@app.get("/api/sozlesme/{sozlesme_id}/yeni-fiyatli-poz/{kalem_uid}")
def yeni_fiyat_onerisi(sozlesme_id: int, kalem_uid: str, ay: str | None = None):
    return _aylik(aylik.yeni_fiyat_onerisi, sozlesme_id, kalem_uid, ay)


@app.post("/api/sozlesme/{sozlesme_id}/poz-aktar")
def poz_aktar(sozlesme_id: int, veri: dict = Body(...)):
    """R11: başka sözleşmenin pozundan pay aktar (kaynak bölünür)."""
    return _aylik(aylik.poz_aktar, sozlesme_id, int(veri.get("kaynak_sozlesme_id") or 0), veri.get("kaynak_uid"), veri.get("miktar"),
                  veri.get("ay"), veri.get("aciklama") or "", veri.get("bilesenler"))


@app.post("/api/sozlesme/{sozlesme_id}/yeni-fiyatli-poz")
def yeni_fiyatli_poz(sozlesme_id: int, veri: dict = Body(...)):
    return _aylik(aylik.yeni_fiyatli_poz, sozlesme_id, veri.get("eski_uid"), veri.get("aktarilan"), veri.get("yeni") or {},
                  veri.get("ay"), veri.get("aciklama") or "")


# ------------------------------------------------------------------ H3: Teklif İstasyonu'ndan aktarım (salt okunur)

def _teklif(f, *a, **kw):
    from . import teklif_aktar
    try:
        return getattr(teklif_aktar, f)(*a, **kw)
    except FileExistsError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@app.get("/api/teklif/liste")
def teklif_liste():
    return _teklif("liste")


@app.post("/api/teklif/onizle")
def teklif_onizle(veri: dict = Body(...)):
    """Seçilen teklifin Hakediş sözleşmesine dönüşmüş hali (kaydetmeden) + benzer işverenler."""
    from . import teklif_aktar
    tj = next(iter(_teklif("hesapla", [int(veri["teklif_id"])])), None)
    if not tj:
        raise HTTPException(404, "Teklif bulunamadı")
    if tj.get("hata"):
        raise HTTPException(400, f"Teklif hesaplanamadı: {tj['hata']}")
    s = teklif_aktar.sozlesme_taslagi(tj, None, None)
    return {"teklif": {a: tj.get(a) for a in ("id", "no", "durum", "firma", "firma_kisa", "proje", "konu", "tarih", "hatalar")},
            "sozlesme": s, **sozlesme.onizleme(s), "eslesen_isveren": teklif_aktar.eslesen_isveren(tj)}


@app.post("/api/teklif/aktar")
def teklif_aktar_(veri: dict = Body(...)):
    return _teklif("aktar", int(veri["teklif_id"]), proje_id=veri.get("proje_id"), yeni_proje=veri.get("yeni_proje"),
                   karsi_taraf_id=veri.get("karsi_taraf_id"), yeni_taraf=veri.get("yeni_taraf"))


@app.get("/api/teklif/fark/{sozlesme_id}")
def teklif_fark(sozlesme_id: int):
    s = db.getir("sozlesmeler", sozlesme_id)
    if not s:
        raise HTTPException(404, "Sözleşme bulunamadı")
    return _teklif("fark", s)


@app.get("/api/parametreler/gecerli")
def gecerli_parametreler(tarih: str | None = None):
    anahtarlar = sorted({p["anahtar"] for p in db.liste("parametreler")})
    cikti = {}
    for a in anahtarlar:
        try:
            k = vergi.kayit(a, tarih)
            cikti[a] = {"deger": k["deger"], "id": k["id"], "yururluk_bas": k["yururluk_bas"], "dogrulandi": k.get("dogrulandi")}
        except KeyError:
            cikti[a] = None
    return cikti


@app.get("/api/demo")
def demo_durum():
    return {"var": sahte_veri.var_mi(), "sayilar": sahte_veri.sayilar(), "liste": sahte_veri.durum_listesi()}


@app.post("/api/demo/yukle")
def demo_yukle(veri: dict = Body(default={})):
    return sahte_veri.yukle(veri.get("kodlar"))


@app.post("/api/demo/sil")
def demo_sil(veri: dict = Body(default={})):
    """`kod` verilirse yalnız o demo projesi (bağlı demo kayıtlarıyla), yoksa tüm demo kayıtları."""
    if veri.get("kod"):
        p = next((x for x in db.liste("projeler") if x.get("kod") == veri["kod"] and x.get("demo")), None)
        if not p:
            raise HTTPException(404, "Demo projesi bulunamadı")
        try:
            return sahte_veri.proje_sil(p["id"])
        except PermissionError as e:
            raise HTTPException(409, str(e)) from None
    return sahte_veri.sil()


# ------------------------------------------------------------------ yedek

# R13: Yedekleme ve güncelleme ekranı
@app.get("/api/yedekleme")
def yedekleme_durumu():
    from . import yedek
    return {"klasor": str(yedek.klasor()), "program_surumu": yedek.program_surumu(), "veri_surumu": goc.SURUM, "bilgisayar": __import__("platform").node(),
            "ozet": yedek.db_ozeti(), "dosyalar": yedek.liste()}


@app.post("/api/yedekleme/simdi")
def yedekleme_simdi():
    from . import yedek
    return {"elle": yedek.elle_yedek(), "otomatik": (lambda p: p.name if p else None)(yedek.otomatik_yedek("elle"))}


@app.get("/api/yedekleme/dosya/{tur}/{ad}")
def yedekleme_dosya(tur: str, ad: str):
    from . import yedek
    try:
        p = yedek.dosya_yolu(tur, ad)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    except LookupError as e:
        raise HTTPException(404, str(e)) from None
    return FileResponse(p, filename=p.name)


@app.post("/api/yedekleme/geri-don")
def yedekleme_geri_don(veri: dict = Body(...)):
    from . import yedek
    try:
        return yedek.db_geri_don(veri.get("tur"), veri.get("ad"))
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    except LookupError as e:
        raise HTTPException(404, str(e)) from None


@app.post("/api/yedek/onizle")
async def yedek_onizle(dosya: UploadFile):
    from . import yedek
    try:
        return yedek.onizle(json.loads((await dosya.read()).decode("utf-8")))
    except (ValueError, UnicodeDecodeError) as e:
        raise HTTPException(400, str(e)) from None


@app.post("/api/guncelleme/onizle")
async def guncelleme_onizle(dosya: UploadFile):
    from . import guncelleme
    try:
        return guncelleme.paket_oku(await dosya.read())
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@app.post("/api/guncelleme/uygula")
async def guncelleme_uygula(dosya: UploadFile):
    from . import guncelleme
    try:
        return guncelleme.paket_uygula(await dosya.read())
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@app.get("/api/yedek/indir")
def yedek_indir(varliklar: int = 1):
    from .yedek import yedek_olustur
    veri = yedek_olustur(varliklar=bool(varliklar))
    ad = f"hakedis-istasyonu-yedek-{__import__('datetime').datetime.now():%Y-%m-%d-%H%M}.json"
    return Response(json.dumps(veri, ensure_ascii=False, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{ad}"'})


@app.post("/api/yedek/yukle")
async def yedek_yukle(dosya: UploadFile):
    try:
        veri = json.loads((await dosya.read()).decode("utf-8"))
        return islemler.yedek_geri_yukle(veri)  # geri yükleme + göç
    except (ValueError, UnicodeDecodeError) as e:
        raise HTTPException(400, str(e)) from None


# ------------------------------------------------------------------ statik dosyalar

@app.get("/")
def ana_sayfa():
    return FileResponse(ARAYUZ / "index.html", headers={"Cache-Control": "no-cache"})


class NoCache(StaticFiles):
    async def get_response(self, path, scope):
        r = await super().get_response(path, scope)
        if not path.startswith("vendor"):
            r.headers["Cache-Control"] = "no-cache"
        return r


VARLIKLAR.mkdir(exist_ok=True)
app.mount("/varliklar", StaticFiles(directory=VARLIKLAR), name="varliklar")
app.mount("/", NoCache(directory=ARAYUZ), name="arayuz")


@app.exception_handler(Exception)
async def genel_hata(_, e):
    return JSONResponse({"detail": str(e)}, status_code=500)


def _pencere_kapanis_isleyicisi():
    """R13: Windows'ta konsol penceresi (X) kapatılınca / oturum kapanınca uvicorn kapanış olayı çalışmaz → yedek burada alınır
    (sistem ~5 sn tanır; yedek milisaniyeler sürer)."""
    import sys
    if sys.platform != "win32":
        return None
    import ctypes
    from . import yedek

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_uint)
    def isleyici(olay):
        if olay in (0, 1, 2, 5, 6):  # Ctrl+C, Ctrl+Break, pencere kapatma, oturum kapanışı, bilgisayar kapanışı
            try:
                yedek.otomatik_yedek("kapanis")
            except Exception:  # noqa: BLE001
                pass
        return False  # varsayılan davranış sürsün
    ctypes.windll.kernel32.SetConsoleCtrlHandler(isleyici, True)
    return isleyici  # referans tutulmalı (çöp toplanırsa işleyici düşer)


if __name__ == "__main__":
    import uvicorn
    _ISLEYICI = _pencere_kapanis_isleyicisi()
    uvicorn.run("uygulama.main:app", host="127.0.0.1", port=PORT, reload=False)
