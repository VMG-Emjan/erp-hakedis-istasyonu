"""R13 program güncellemesi (karar 2026-10-01): veri iş bilgisayarında kalır, yalnız program taşınır.

Paket = zip: kökte `guncelleme.json` {uygulama, surum, tarih, dosyalar[{yol, sha256}]} + yalnız PROGRAM dosyaları (`PAKET_KLASORLERI`,
`PAKET_DOSYALARI`). Veri / yedek / çıktı / logo / kaynak belgeler / geçici dosyalar pakete GİRMEZ ve uygulanırken ASLA yazılmaz
(`KORUNAN`). Uygulamadan önce: veritabanı güvenlik kopyası + mevcut program dosyalarının zip'i (`yedekleme/guncelleme/onceki-…zip`, geri
dönüş). Dosyalar yerine yazılır; yeni kod `baslat.bat` yeniden açılınca çalışır (göç o zaman veriyi yeni sürüme çevirir).
"""
import hashlib
import io
import json
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

from . import ayar, yedek

UYGULAMA = "hakedis-istasyonu"
PAKET_KLASORLERI = ("uygulama", "arayuz", "sablon", "isveren_sablonlari", "araclar", "testler")
PAKET_DOSYALARI = ("baslat.bat", "requirements.txt")
KORUNAN = ("veri", "yedekleme", "cikti", "varliklar", "kaynak_belgeler", "_calisma", ".claude", ".git")
ATLANAN = ("__pycache__",)
ATLANAN_UZANTI = (".pyc", ".pyo")


def _program_dosyalari(kok):
    for k in PAKET_KLASORLERI:
        for p in sorted((kok / k).rglob("*")):
            if p.is_file() and not any(a in p.parts for a in ATLANAN) and p.suffix not in ATLANAN_UZANTI:
                yield p
    for d in PAKET_DOSYALARI:
        if (kok / d).is_file():
            yield kok / d


def paket_olustur(hedef_klasor=None, kok=None):
    """Geliştirme bilgisayarında: program dosyalarından güncelleme zip'i. Dönüş: zip yolu."""
    from .surum import SURUM
    kok = Path(kok or ayar.KOK)
    hedef_klasor = Path(hedef_klasor or kok / "dagitim")  # kurulum zip'iyle aynı yer (2026-10-07; önceden yedekleme/guncelleme-paketleri)
    hedef_klasor.mkdir(parents=True, exist_ok=True)
    dosyalar = list(_program_dosyalari(kok))
    zip_yolu = hedef_klasor / f"hakedis-guncelleme-{SURUM}.zip"
    with zipfile.ZipFile(zip_yolu, "w", zipfile.ZIP_DEFLATED) as z:
        liste = []
        for p in dosyalar:
            yol = p.relative_to(kok).as_posix()
            veri = p.read_bytes()
            z.writestr(yol, veri)
            liste.append({"yol": yol, "sha256": hashlib.sha256(veri).hexdigest()})
        z.writestr("guncelleme.json", json.dumps({"uygulama": UYGULAMA, "surum": SURUM, "tarih": datetime.now().isoformat(timespec="seconds"),
                                                  "dosyalar": liste}, ensure_ascii=False, indent=1))
    return zip_yolu


def surum_anahtari(surum):
    """“2026.10.01-10” → (2026, 10, 1, 10): sayısal karşılaştırma (metin karşılaştırmasında “-10” < “-9” olurdu)."""
    import re
    return tuple(int(x) for x in re.findall(r"\d+", str(surum or ""))) or (0,)


def _guvenli_yol(yol):
    """Paket içi yol: göreli, kaçışsız, yalnız program klasörleri / dosyaları; korunan klasöre asla."""
    p = PurePosixPath(yol)
    if p.is_absolute() or ".." in p.parts or not p.parts or ":" in p.parts[0]:
        raise ValueError(f"Pakette geçersiz yol: {yol}")
    if p.parts[0] in KORUNAN or (p.parts[0] not in PAKET_KLASORLERI and str(p) not in PAKET_DOSYALARI):
        raise ValueError(f"Pakette program dışı dosya: {yol}")
    return p


def paket_oku(icerik):
    """Yüklenen zip'in bilgisi (uygulamadan önce gösterilir); bozuk / yabancı / yol kaçışlı paket reddedilir."""
    from .surum import SURUM
    try:
        z = zipfile.ZipFile(io.BytesIO(icerik))
        bilgi = json.loads(z.read("guncelleme.json").decode("utf-8"))
    except (zipfile.BadZipFile, KeyError, ValueError) as e:
        raise ValueError(f"Geçerli bir Hakediş İstasyonu güncelleme paketi değil ({e})") from None
    if bilgi.get("uygulama") != UYGULAMA:
        raise ValueError("Bu paket Hakediş İstasyonu'na ait değil")
    adlar = {i.filename for i in z.infolist() if not i.is_dir()} - {"guncelleme.json"}
    for a in adlar:
        _guvenli_yol(a)
    beklenen = {d["yol"]: d["sha256"] for d in bilgi.get("dosyalar") or []}
    if set(beklenen) != adlar or any(hashlib.sha256(z.read(a)).hexdigest() != h for a, h in beklenen.items()):
        raise ValueError("Paket bozuk: dosya listesi / özetleri tutmuyor")
    eski = surum_anahtari(bilgi.get("surum")) < surum_anahtari(SURUM)
    return {"surum": bilgi.get("surum"), "tarih": bilgi.get("tarih"), "dosya_sayisi": len(adlar), "mevcut_surum": SURUM,
            "uyarilar": [f"Paket ({bilgi.get('surum')}) mevcut programdan ({SURUM}) ESKİ — yine de uygulanabilir (geri dönüş)."] if eski else []}


def paket_uygula(icerik, kok=None):
    """Paketi program klasörüne yazar: önce veritabanı güvenlik kopyası + mevcut program dosyalarının zip'i. Dönüş: özet."""
    kok = Path(kok or ayar.KOK)
    bilgi = paket_oku(icerik)
    from .surum import SURUM
    yedek.guvenlik_kopyasi("guncelleme-oncesi")
    onceki = yedek.klasor() / "guncelleme" / f"onceki-program-{SURUM}-{datetime.now():%Y%m%d-%H%M%S}.zip"
    onceki.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(onceki, "w", zipfile.ZIP_DEFLATED) as z:
        for p in _program_dosyalari(kok):
            z.write(p, p.relative_to(kok).as_posix())
    z = zipfile.ZipFile(io.BytesIO(icerik))
    yazilan = 0
    for i in z.infolist():
        if i.is_dir() or i.filename == "guncelleme.json":
            continue
        hedef = kok.joinpath(*_guvenli_yol(i.filename).parts)
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_bytes(z.read(i))
        yazilan += 1
    return {**bilgi, "yazilan": yazilan, "onceki_program": onceki.name,
            "mesaj": "Güncelleme yazıldı. Programı kapatıp baslat.bat ile yeniden açın — yeni sürüm o zaman çalışır."}
