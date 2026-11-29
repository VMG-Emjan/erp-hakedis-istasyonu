"""SQLite: her tablo (id, veri JSON). Basit belge deposu (Teklif İstasyonu ile aynı desen).

İki tür tablo:
- TABLOLAR: genel CRUD; her ekleme / güncelleme / silme `denetim`'e alan farkıyla yazılır (aynı işlemde).
- EKLEME_TABLOLARI (denetim, onaylar, hakedis_surumleri): yalnız eklenir; UPDATE / DELETE SQLite tetikleyicisiyle reddedilir.
  Yalnız yedek geri yükleme (`ekleme_tablolarini_yaz`) tetikleyiciyi aynı işlem içinde kaldırıp yeniden kurar.
- `islem()`: birden çok kaydı TEK işlemde yazar (R2: yeni fiyatlı poz, metraj + aylık kayıt). İçeride `baglan()` aynı bağlantıyı commit
  etmeyen bir vekille döner (sqlite3 bağlantısının `with`'i her çıkışta commit eder — iç içe kullanım atomikliği bozardı).
"""
import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime

from .ayar import DB_YOLU, VERI

TABLOLAR = ["projeler", "taraflar", "parametreler", "kural_setleri", "sozlesmeler", "degisiklikler", "metrajlar",
            "puantajlar", "donemler", "hakedisler", "kesinti_kayitlari", "resmi_maaslar", "avanslar", "cezalar", "kurlar",
            "faturalar", "odemeler", "teminatlar", "kabuller", "belgeler", "sablon_eslemeleri"]
EKLEME_TABLOLARI = ["denetim", "onaylar", "hakedis_surumleri"]
TUM_TABLOLAR = TABLOLAR + EKLEME_TABLOLARI

KAYNAK = "uygulama"  # denetim kaydının kaynağı (goc / seed / sahte_veri / yedek / uygulama); modül bunu geçici olarak değiştirir


_yerel = threading.local()


class _Vekil:
    """`islem()` içindeki bağlantı: `with` çıkışında commit / rollback ETMEZ (işlemin sonu `islem()`'de)."""
    def __init__(self, b):
        self.b = b

    def __enter__(self):
        return self.b

    def __exit__(self, *a):
        return False

    def __getattr__(self, ad):
        return getattr(self.b, ad)


@contextmanager
def islem():
    """Tek işlem: içerideki tüm `kaydet` / `sil` / `ekle` (denetim dahil) birlikte yazılır ya da hiçbiri. İç içe çağrı dıştakine katılır."""
    if getattr(_yerel, "b", None) is not None:
        yield
        return
    b = _ham_baglan()
    _yerel.b = b
    try:
        yield
        b.commit()
    except BaseException:
        b.rollback()
        raise
    finally:
        _yerel.b = None
        b.close()


def baglan():
    if getattr(_yerel, "b", None) is not None:
        return _Vekil(_yerel.b)
    return _ham_baglan()


def _ham_baglan():
    VERI.mkdir(exist_ok=True)
    DB_YOLU.parent.mkdir(parents=True, exist_ok=True)
    b = sqlite3.connect(DB_YOLU)
    b.row_factory = sqlite3.Row
    return b


def _tetikleyiciler(b, t):
    b.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_guncellenmez BEFORE UPDATE ON {t} "
              f"BEGIN SELECT RAISE(ABORT, 'yalnız ekleme: {t} kaydı değiştirilemez'); END")
    b.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_silinmez BEFORE DELETE ON {t} "
              f"BEGIN SELECT RAISE(ABORT, 'yalnız ekleme: {t} kaydı silinemez'); END")


def kur():
    with baglan() as b:
        for t in TUM_TABLOLAR:
            b.execute(f"CREATE TABLE IF NOT EXISTS {t} (id INTEGER PRIMARY KEY AUTOINCREMENT, veri TEXT NOT NULL)")
        for t in EKLEME_TABLOLARI:
            _tetikleyiciler(b, t)
        b.execute("CREATE TABLE IF NOT EXISTS ayarlar (anahtar TEXT PRIMARY KEY, veri TEXT NOT NULL)")
        b.execute("CREATE TABLE IF NOT EXISTS sayaclar (seri TEXT, yil INTEGER, son INTEGER, PRIMARY KEY (seri, yil))")


def _coz(satir):
    v = json.loads(satir["veri"])
    v["id"] = satir["id"]
    return v


def _zaman():
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def onbellek():
    """Okuma önbelleği (R1): içeride `liste` / `getir` tabloyu bir kez okur; aynı iş parçacığındaki yazma o tabloyu boşaltır.
    Aylık zincir (her ay önceki ayın canlı ağacı) ve proje takibi böyle O(ay × poz) kalır. İçeride dönen kayıtlar DEĞİŞTİRİLMEZ
    (paylaşılır) — değiştirmek için `{**kayit, …}` kopyası. İç içe çağrı dıştakine katılır."""
    if getattr(_yerel, "onb", None) is not None:
        yield
        return
    _yerel.onb = {}
    try:
        yield
    finally:
        _yerel.onb = None


def onbellek_ez(tablo, kayitlar):
    """Önbellekteki tabloyu geçici kayıtlarla değiştirir (kaydedilmemiş önizleme; yalnız `onbellek()` içinde, hiçbir şey yazılmaz)."""
    onb = getattr(_yerel, "onb", None)
    assert onb is not None, "onbellek_ez yalnız onbellek() içinde"
    onb[tablo] = (kayitlar, {k["id"]: k for k in kayitlar})


def _onbellek_bosalt(*tablolar):
    onb = getattr(_yerel, "onb", None)
    if onb is not None:
        for t in tablolar:
            onb.pop(t, None)


def liste(tablo):
    assert tablo in TUM_TABLOLAR
    onb = getattr(_yerel, "onb", None)
    if onb is not None and tablo in onb:
        return onb[tablo][0]
    with baglan() as b:
        kayitlar = [_coz(s) for s in b.execute(f"SELECT id, veri FROM {tablo} ORDER BY id")]
    if onb is not None:
        onb[tablo] = (kayitlar, {k["id"]: k for k in kayitlar})
    return kayitlar


def getir(tablo, id_):
    assert tablo in TUM_TABLOLAR
    onb = getattr(_yerel, "onb", None)
    if onb is not None:
        liste(tablo)
        return onb[tablo][1].get(id_)
    with baglan() as b:
        s = b.execute(f"SELECT id, veri FROM {tablo} WHERE id=?", (id_,)).fetchone()
        return _coz(s) if s else None


# ------------------------------------------------------------------ denetim (alan farkı)
YOK_SAY = {"guncelleme", "id"}


def fark(eski, yeni, yol=""):
    """İki JSON değeri arasındaki alan farkları: [{yol, eski, yeni}]. Liste öğeleri `uid` varsa uid ile, yoksa sırayla eşlenir."""
    if isinstance(eski, dict) and isinstance(yeni, dict):
        cikti = []
        for k in sorted(set(eski) | set(yeni), key=str):
            if not yol and k in YOK_SAY:
                continue
            cikti += fark(eski.get(k), yeni.get(k), f"{yol}.{k}" if yol else str(k))
        return cikti
    if isinstance(eski, list) and isinstance(yeni, list):
        if all(isinstance(x, dict) and "uid" in x for x in eski + yeni):
            e, y = {x["uid"]: x for x in eski}, {x["uid"]: x for x in yeni}
            cikti = []
            for u in list(e) + [u for u in y if u not in e]:
                cikti += fark(e.get(u), y.get(u), f"{yol}[{u}]")
            return cikti
        if len(eski) == len(yeni):
            cikti = []
            for i, (a, c) in enumerate(zip(eski, yeni)):
                cikti += fark(a, c, f"{yol}[{i}]")
            return cikti
    return [] if eski == yeni else [{"yol": yol, "eski": eski, "yeni": yeni}]


def _denetle(b, tablo, kayit_id, islem, farklar):
    kayit = {"zaman": _zaman(), "tablo": tablo, "kayit_id": kayit_id, "islem": islem, "kaynak": KAYNAK, "farklar": farklar}
    b.execute("INSERT INTO denetim (veri) VALUES (?)", (json.dumps(kayit, ensure_ascii=False),))


def kaydet(tablo, veri):
    """id varsa günceller, yoksa ekler (denetim aynı işlemde). Kaydedilen belgeyi döner."""
    assert tablo in TABLOLAR
    _onbellek_bosalt(tablo, "denetim")
    veri = dict(veri)
    id_ = veri.pop("id", None)
    veri["guncelleme"] = _zaman()
    metin = json.dumps(veri, ensure_ascii=False)
    with baglan() as b:
        if id_:
            s = b.execute(f"SELECT veri FROM {tablo} WHERE id=?", (id_,)).fetchone()
            eski = json.loads(s["veri"]) if s else {}
            b.execute(f"UPDATE {tablo} SET veri=? WHERE id=?", (metin, id_))
            farklar = fark(eski, veri)
            if farklar:
                _denetle(b, tablo, id_, "guncelle", farklar)
        else:
            id_ = b.execute(f"INSERT INTO {tablo} (veri) VALUES (?)", (metin,)).lastrowid
            _denetle(b, tablo, id_, "ekle", [])
    veri["id"] = id_
    return veri


def sil(tablo, id_):
    assert tablo in TABLOLAR
    _onbellek_bosalt(tablo, "denetim")
    with baglan() as b:
        s = b.execute(f"SELECT veri FROM {tablo} WHERE id=?", (id_,)).fetchone()
        if not s:
            return
        b.execute(f"DELETE FROM {tablo} WHERE id=?", (id_,))
        _denetle(b, tablo, id_, "sil", [{"yol": "", "eski": json.loads(s["veri"]), "yeni": None}])  # silinen kaydın tamamı


def ekle(tablo, veri):
    """Yalnız-ekleme tablosuna kayıt (onaylar, hakedis_surumleri, denetim). `zaman` yoksa yazılır."""
    assert tablo in EKLEME_TABLOLARI
    _onbellek_bosalt(tablo, "denetim")
    veri = {"zaman": _zaman(), **{k: v for k, v in veri.items() if k != "id"}}
    with baglan() as b:
        id_ = b.execute(f"INSERT INTO {tablo} (veri) VALUES (?)", (json.dumps(veri, ensure_ascii=False),)).lastrowid
    return {**veri, "id": id_}


def ekleme_tablolarini_yaz(veriler):
    """Yalnız yedek geri yükleme için: {tablo: [kayıt]} — tetikleyici aynı işlemde kaldırılır, tablo yazılır, yeniden kurulur."""
    with baglan() as b:
        for t, kayitlar in veriler.items():
            assert t in EKLEME_TABLOLARI
            b.execute(f"DROP TRIGGER IF EXISTS {t}_guncellenmez")
            b.execute(f"DROP TRIGGER IF EXISTS {t}_silinmez")
            b.execute(f"DELETE FROM {t}")
            for k in kayitlar or []:
                k = dict(k)
                id_ = k.pop("id", None)
                b.execute(f"INSERT INTO {t} (id, veri) VALUES (?, ?)", (id_, json.dumps(k, ensure_ascii=False)))
            _tetikleyiciler(b, t)


# ------------------------------------------------------------------ ayarlar / sayaçlar
def ayar_getir(anahtar, varsayilan=None):
    with baglan() as b:
        s = b.execute("SELECT veri FROM ayarlar WHERE anahtar=?", (anahtar,)).fetchone()
        return json.loads(s["veri"]) if s else varsayilan


def ayar_kaydet(anahtar, veri):
    with baglan() as b:
        b.execute("INSERT OR REPLACE INTO ayarlar (anahtar, veri) VALUES (?, ?)",
                  (anahtar, json.dumps(veri, ensure_ascii=False)))
    return veri


def sayac_artir(seri, yil):
    with baglan() as b:
        s = b.execute("SELECT son FROM sayaclar WHERE seri=? AND yil=?", (seri, yil)).fetchone()
        son = (s["son"] if s else 0) + 1
        b.execute("INSERT OR REPLACE INTO sayaclar (seri, yil, son) VALUES (?, ?, ?)", (seri, yil, son))
        return son


def sayac_getir(seri, yil):
    with baglan() as b:
        s = b.execute("SELECT son FROM sayaclar WHERE seri=? AND yil=?", (seri, yil)).fetchone()
        return s["son"] if s else 0


def sayac_listesi():
    with baglan() as b:
        return [dict(s) for s in b.execute("SELECT seri, yil, son FROM sayaclar ORDER BY seri, yil")]


def sayac_ayarla(seri, yil, son):
    with baglan() as b:
        b.execute("INSERT OR REPLACE INTO sayaclar (seri, yil, son) VALUES (?, ?, ?)", (seri, yil, son))
