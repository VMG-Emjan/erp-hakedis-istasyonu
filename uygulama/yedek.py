"""JSON yedek: oluşturma ve geri yükleme (Teklif İstasyonu yedek.py deseni) + R13 yedekleme klasörü.
`kaynak_belgeler/` yedeğe GİRMEZ (salt okunur kaynak). Başka uygulamanın (ör. Teklif İstasyonu) yedeği reddedilir: `uygulama` alanı denetlenir.

R13 (karar 2026-10-01): veri iş bilgisayarında kalır, yalnız program taşınır (güncelleme paketi). Program klasöründeki `yedekleme/`:
  otomatik/  — açılışta ve kapanışta veritabanı kopyası (`.db`, SQLite yedek API'si; içerik değişmediyse yeni dosya yok; son 30 tutulur)
  elle/      — “Şimdi yedekle”: taşınabilir JSON (başka bilgisayara / USB'ye)
  guvenlik/  — her geri yükleme / güncelleme / veri dönüştüren göçten ÖNCEKİ veritabanı (geri dönüş)
Yedek klasörü: `HAKEDIS_YEDEK` ya da canlı veritabanında program klasöründeki `yedekleme/`, başka veritabanında (test) onun yanındaki
`yedekleme/` — test asla gerçek klasöre yazmaz."""
import base64
import hashlib
import json
import os
import platform
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from . import ayar, db, numara
from .ayar import DB_YOLU

UYGULAMA = "hakedis-istasyonu"
SURUM = 2  # 2: yalnız-ekleme tabloları (denetim, onaylar, hakedis_surumleri); 1'de yoksa mevcutlar korunur
RESIM_UZANTILARI = (".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif")
EN_BUYUK_BAYT = 20 * 1024 * 1024  # tek resim sınırı (yedek dosyası şişmesin)
EK_AYARLAR = ("goc_surumu", "baslangic_eklenen")  # profil dışında yedeklenen ayarlar (yoksa atlanır)
# yedekte yoksa geri yüklemede sıfırlanır: başlangıç verisi olmayan eski yedek → göç 2 eksikleri yeniden ekler (Teklif #89)
SIFIRLANAN_AYARLAR = {"baslangic_eklenen": []}


def varliklari_topla(kok=None):
    """varliklar/ altındaki resimler: {"logo.png": base64}."""
    kok = kok or ayar.VARLIKLAR
    if not kok.exists():
        return {}
    return {p.relative_to(kok).as_posix(): base64.b64encode(p.read_bytes()).decode("ascii")
            for p in sorted(kok.rglob("*"))
            if p.is_file() and p.suffix.lower() in RESIM_UZANTILARI and p.stat().st_size <= EN_BUYUK_BAYT}


def varliklari_geri_yukle(harita, kok=None, onceki=None):
    """Yedekteki resimleri yazar: olmayan eklenir, aynısı atlanır, farklıysa var olan önce veri/varlik-onceki-<zaman>/'a
    taşınır. varliklar/ dışına ya da resim olmayan yola yazmaz."""
    kok = (kok or ayar.VARLIKLAR).resolve()
    onceki = onceki or DB_YOLU.parent / f"varlik-onceki-{datetime.now():%Y%m%d-%H%M%S}"
    sayi = {"eklenen": 0, "ayni": 0, "yedeklenen": 0, "atlanan": 0}
    for yol, b64 in (harita or {}).items():
        hedef = (kok / str(yol)).resolve()
        if kok not in hedef.parents or hedef.suffix.lower() not in RESIM_UZANTILARI:
            sayi["atlanan"] += 1
            continue
        try:
            veri = base64.b64decode(b64, validate=True)
        except (ValueError, TypeError):
            sayi["atlanan"] += 1
            continue
        if hedef.exists():
            if hedef.read_bytes() == veri:
                sayi["ayni"] += 1
                continue
            eski = onceki / hedef.relative_to(kok)
            eski.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(hedef), str(eski))
            sayi["yedeklenen"] += 1
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_bytes(veri)
        sayi["eklenen"] += 1
    return sayi


def yedek_olustur(varliklar=True):
    from .goc import SURUM as GOC_SURUMU
    return {"uygulama": UYGULAMA, "surum": SURUM, "tarih": datetime.now().isoformat(timespec="seconds"),
            "bilgisayar": platform.node(), "program_surumu": program_surumu(), "veri_surumu": GOC_SURUMU, "son_degisiklik": son_degisiklik(),
            "profil": db.ayar_getir("profil", {}), "sayaclar": db.sayac_listesi(), **{t: db.liste(t) for t in db.TUM_TABLOLAR},
            "ayarlar": {a: db.ayar_getir(a) for a in EK_AYARLAR if db.ayar_getir(a) is not None},
            **({"varliklar": varliklari_topla()} if varliklar else {})}


def geri_yukle(veri):
    if not isinstance(veri, dict) or veri.get("uygulama") != UYGULAMA or "profil" not in veri:
        raise ValueError("Geçerli bir Hakediş İstasyonu yedeği değil")
    surum_engeli(veri)
    if Path(DB_YOLU).exists():
        guvenlik_kopyasi("yukleme-oncesi")
    with db.baglan() as b:
        for t in db.TABLOLAR:
            b.execute(f"DELETE FROM {t}")
            for kayit in veri.get(t) or []:
                kayit = dict(kayit)
                id_ = kayit.pop("id", None)
                b.execute(f"INSERT INTO {t} (id, veri) VALUES (?, ?)", (id_, json.dumps(kayit, ensure_ascii=False)))
    # yalnız-ekleme tabloları: yedekte varsa yedektekiyle değişir, yoksa (sürüm 1) mevcut geçmiş korunur
    db.ekleme_tablolarini_yaz({t: veri[t] for t in db.EKLEME_TABLOLARI if t in veri})
    db.ekle("denetim", {"tablo": "*", "kayit_id": None, "islem": "yedek_geri_yukle", "kaynak": "yedek",
                        "farklar": [], "yedek_tarihi": veri.get("tarih"), "yedek_surumu": veri.get("surum")})
    db.ayar_kaydet("profil", veri["profil"])
    numara.sayaclari_duzelt(veri.get("sayaclar") or [])  # sayaçlar geri gitmez
    for a, v in (veri.get("ayarlar") or {}).items():
        if a in EK_AYARLAR:
            db.ayar_kaydet(a, v)
    for a, v in SIFIRLANAN_AYARLAR.items():
        if a not in (veri.get("ayarlar") or {}):
            db.ayar_kaydet(a, v)
    sonuc = {"ok": True, "sayilar": {t: len(veri.get(t) or []) for t in db.TABLOLAR}}
    if veri.get("varliklar"):
        sonuc["varliklar"] = varliklari_geri_yukle(veri["varliklar"])
    return sonuc


# ====================================================================== R13: yedekleme klasörü
KLASOR = None  # testte ezilebilir
SAKLANAN_OTOMATIK = 30
OZET_TABLOLARI = ("projeler", "sozlesmeler", "hakedisler", "metrajlar", "taraflar", "faturalar")


def klasor():
    if KLASOR:
        return Path(KLASOR)
    if os.environ.get("HAKEDIS_YEDEK"):
        return Path(os.environ["HAKEDIS_YEDEK"])
    db_yolu = Path(ayar.DB_YOLU).resolve()
    return ayar.KOK / "yedekleme" if db_yolu == (ayar.VERI / "hakedis.db").resolve() else db_yolu.parent / "yedekleme"


def program_surumu():
    try:
        from .surum import SURUM as P
        return P
    except ImportError:
        return "bilinmiyor"


def son_degisiklik(yol=None):
    """Veride son değişikliğin zamanı (denetim kaydı) — yol verilirse o .db dosyasından (salt okunur)."""
    try:
        if yol:
            b = sqlite3.connect(f"file:{Path(yol).as_posix()}?mode=ro", uri=True)
        else:
            b = sqlite3.connect(ayar.DB_YOLU)
        try:
            r = b.execute("SELECT veri FROM denetim ORDER BY id DESC LIMIT 1").fetchone()
        finally:
            b.close()
        return json.loads(r[0]).get("zaman") if r else None
    except sqlite3.Error:
        return None


def db_ozeti(yol=None):
    """{tablo: kayıt sayısı} + son değişiklik — yol verilirse o .db dosyasından (salt okunur)."""
    b = sqlite3.connect(f"file:{Path(yol).as_posix()}?mode=ro", uri=True) if yol else sqlite3.connect(ayar.DB_YOLU)
    try:
        sayilar = {}
        for t in OZET_TABLOLARI:
            try:
                sayilar[t] = b.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            except sqlite3.Error:
                sayilar[t] = 0
    finally:
        b.close()
    return {"sayilar": sayilar, "son_degisiklik": son_degisiklik(yol)}


def _sha(yol):
    """İÇERİK özeti (tablolar + satırlar): aynı veride SQLite dosya baytları değişebilir (sayaç / sayfa düzeni), içerik değişmez."""
    h = hashlib.sha256()
    b = sqlite3.connect(f"file:{Path(yol).as_posix()}?mode=ro", uri=True)
    try:
        for (t,) in b.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"):
            h.update(t.encode())
            for satir in b.execute(f'SELECT * FROM "{t}" ORDER BY rowid'):
                h.update(repr(satir).encode())
    finally:
        b.close()
    return h.hexdigest()


def _db_kopyala(hedef):
    hedef.parent.mkdir(parents=True, exist_ok=True)
    kaynak, kopya = sqlite3.connect(ayar.DB_YOLU), sqlite3.connect(hedef)
    try:
        kaynak.backup(kopya)
    finally:
        kopya.close()
        kaynak.close()
    return hedef


def _zaman():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def otomatik_yedek(neden="otomatik"):
    """Açılış / kapanış yedeği: veritabanının kopyası `otomatik/`'e; son otomatik yedekle içerik aynıysa yazılmaz (None). Son 30 tutulur.
    Hata sessizce yutulmaz ama programı da düşürmez (kapanışta)."""
    if not Path(ayar.DB_YOLU).exists():
        return None
    k = klasor() / "otomatik"
    gecici = _db_kopyala(k / f".gecici-{os.getpid()}.db")
    onceki = sorted(k.glob("hakedis-*.db"))
    if onceki and _sha(onceki[-1]) == _sha(gecici):
        gecici.unlink()
        return None
    hedef = k / f"hakedis-{_zaman()}-{neden}.db"
    n = 1
    while hedef.exists():
        hedef = k / f"hakedis-{_zaman()}-{neden}-{n}.db"
        n += 1
    gecici.replace(hedef)
    for eski in sorted(k.glob("hakedis-*.db"))[:-SAKLANAN_OTOMATIK]:
        eski.unlink()
    return hedef


def guvenlik_kopyasi(neden):
    """Geri yükleme / güncelleme / veri dönüştüren göç ÖNCESİ veritabanı (her zaman yazılır)."""
    if not Path(ayar.DB_YOLU).exists():
        return None
    return _db_kopyala(klasor() / "guvenlik" / f"hakedis-{_zaman()}-{neden}.db")


def elle_yedek():
    """“Şimdi yedekle”: taşınabilir JSON `elle/`'e (adında tarih + bilgisayar). Dönüş: dosya bilgisi."""
    veri = yedek_olustur(varliklar=True)
    bilgisayar = "".join(c for c in platform.node() if c.isalnum() or c in "-_")[:20] or "pc"
    hedef = klasor() / "elle" / f"hakedis-yedek-{_zaman()}-{bilgisayar}.json"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
    return _bilgi(hedef, "elle")


def _bilgi(p, tur):
    st = p.stat()
    return {"tur": tur, "ad": p.name, "boyut": st.st_size, "zaman": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")}


TURLER = {"otomatik": "*.db", "elle": "*.json", "guvenlik": "*.db"}


def liste():
    k = klasor()
    return {tur: sorted((_bilgi(p, tur) for p in (k / tur).glob(desen) if not p.name.startswith(".")), key=lambda x: x["zaman"], reverse=True)
            for tur, desen in TURLER.items()}


def dosya_yolu(tur, ad):
    """Yedek dosyasının yolu (yalnız yedek klasörünün kendi alt klasöründeki dosya — yol kaçışı yok)."""
    if tur not in TURLER or not ad or "/" in ad or "\\" in ad or ".." in ad:
        raise ValueError("Geçersiz yedek dosyası")
    p = klasor() / tur / ad
    if not p.is_file():
        raise LookupError("Yedek dosyası bulunamadı")
    return p


def surum_engeli(veri):
    """Yeni sürümün yedeği eski programa yüklenmez (veri biçimi bilinmiyor)."""
    from .goc import SURUM as GOC_SURUMU
    vs = veri.get("veri_surumu") or (veri.get("ayarlar") or {}).get("goc_surumu") or 0
    if int(vs) > GOC_SURUMU:
        raise ValueError(f"Bu yedek daha yeni bir program sürümünden (veri sürümü {vs}; bu program {GOC_SURUMU}). Önce programı güncelleyin.")


def onizle(veri):
    """Yüklemeden önce karşılaştırma: yedeğin tarihi / bilgisayarı / sayıları ↔ mevcut; mevcut veride yedekten sonra değişiklik varsa uyarı."""
    if not isinstance(veri, dict) or veri.get("uygulama") != UYGULAMA or "profil" not in veri:
        raise ValueError("Geçerli bir Hakediş İstasyonu yedeği değil")
    surum_engeli(veri)
    mevcut = db_ozeti()
    yedek_son = veri.get("son_degisiklik") or max((d.get("zaman") or "" for d in veri.get("denetim") or []), default=None)
    uyarilar = []
    if mevcut["son_degisiklik"] and yedek_son and mevcut["son_degisiklik"] > yedek_son:
        sonra = sum(1 for d in db.liste("denetim") if (d.get("zaman") or "") > yedek_son and d.get("kaynak") not in ("goc", "yedek"))
        uyarilar.append(f"Bu bilgisayarda yedekten SONRA {sonra} değişiklik yapılmış (son: {mevcut['son_degisiklik']}). Yüklerseniz bunlar kaybolur.")
    return {"yedek": {"tarih": veri.get("tarih"), "bilgisayar": veri.get("bilgisayar"), "program_surumu": veri.get("program_surumu"),
                      "son_degisiklik": yedek_son, "sayilar": {t: len(veri.get(t) or []) for t in OZET_TABLOLARI}},
            "mevcut": {**mevcut, "bilgisayar": platform.node(), "program_surumu": program_surumu()}, "uyarilar": uyarilar}


def db_geri_don(tur, ad):
    """Klasördeki .db yedeğine dönüş (otomatik / güvenlik): önce mevcut veritabanı güvenliğe, sonra yedek canlı veritabanına (SQLite yedek
    API'si) + göç. JSON yedeği (elle) `geri_yukle` ile döner."""
    p = dosya_yolu(tur, ad)
    if p.suffix == ".json":
        from . import islemler
        return islemler.yedek_geri_yukle(json.loads(p.read_text(encoding="utf-8")))
    guvenlik_kopyasi("geri-donus-oncesi")
    kaynak, hedef = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True), sqlite3.connect(ayar.DB_YOLU)
    try:
        kaynak.backup(hedef)
    finally:
        hedef.close()
        kaynak.close()
    db.ekle("denetim", {"tablo": "*", "kayit_id": None, "islem": "yedege_donus", "kaynak": "yedek", "farklar": [], "dosya": f"{tur}/{ad}"})
    from . import goc
    return {"ok": True, "goc": goc.calistir(), "ozet": db_ozeti()}
