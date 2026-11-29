"""İlk kurulum paketi (R13): başka bilgisayara (USB ile) tek zip — program + mevcut veri. Python paketleri iş bilgisayarında baslat.bat ile
İNTERNETTEN kurulur (kurulum bilgisayarı internete açık; araclar/paket_denetle.py sürümleri her açılışta denetler).
İnternetsiz bilgisayar için `--paketli`: çevrimdışı tekerlekler `paketler/` klasörüyle zip'e girer (~60 MB).
İçine GİRMEZ: kaynak_belgeler/ (örnek kaynak belgeler; program çalışırken kullanılmaz, salt okunur kaynak), _calisma/, cikti/, yedekleme/
içeriği, .claude/ ve geliştirme notları. Sonraki sürümler: araclar/guncelleme_paketi.py (yalnız program; veri asla taşınmaz).

Kullanım:  python -X utf8 araclar/kurulum_paketi.py            (veri dahil: bu bilgisayardaki veritabanının anlık kopyası)
           python -X utf8 araclar/kurulum_paketi.py --verisiz  (boş kurulum: ilk açılışta başlangıç verisi + demo kurulur)
           python -X utf8 araclar/kurulum_paketi.py --paketli  (internetsiz bilgisayar: Python paketleri zip'e girer)
Çıktı: dagitim/HakedisIstasyonu-kurulum-<sürüm>.zip"""
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

from uygulama import ayar, guncelleme  # noqa: E402
from uygulama.surum import SURUM  # noqa: E402

KLASOR_ADI = "Hakedis Istasyonu"  # zip içindeki kök klasör (Türkçe harfsiz: her Windows sıkıştırıcısı doğru açar)
DAGITIM = KOK / "dagitim"
PAKETLER = DAGITIM / "paketler"

KURULUM_METNI = f"""HAKEDİŞ İSTASYONU — KURULUM (sürüm {SURUM}, paket tarihi {{tarih}})

1) Bu bilgisayarda Python 3.12 (64 bit) yoksa kurun: https://www.python.org/downloads/
   Kurulumun ilk ekranında "Add python.exe to PATH" kutusunu İŞARETLEYİN.
2) Zip içindeki "{KLASOR_ADI}" klasörünü USB'den bilgisayarın diskine kopyalayın
   (ör. Masaüstü). USB üzerinden ÇALIŞTIRMAYIN — veri USB'de kalır, USB çıkarılınca program bozulur.
3) Klasördeki baslat.bat'a çift tıklayın. İlk açılışta gerekli Python paketleri İNTERNETTEN kurulur
   (1-3 dakika; internet bağlantısı gerekir). Tarayıcıda http://127.0.0.1:8775 açılır.
   Sonraki açılışlarda paket sürümleri denetlenir; güncelleme yeni sürüm isterse kendiliğinden kurulur.
4) Kapatmak için siyah pencereyi kapatın; kapanışta otomatik yedek alınır (yedekleme\\otomatik).

VERİ: {{veri}}
GÜNCELLEME: Yeni sürümler "hakedis-guncelleme-<sürüm>.zip" olarak gelir. Programda sol menü
  💾 Yedekleme → Program güncellemesi → zip'i seçin → Güncellemeyi uygula → baslat.bat'ı kapatıp açın.
  Veri, yedekler ve logo güncellemede DEĞİŞMEZ.
YEDEK: Haftada bir 💾 Yedekleme → "Şimdi yedekle" ile alınan .json dosyasını USB / OneDrive'a kopyalayın.
"""


def paketleri_indir():
    """requirements.txt'teki sabit sürümlerin Windows / Python 3.12 tekerlekleri (her üretimde klasör temizlenip yeniden indirilir; pip önbelleği hızlandırır)."""
    import shutil
    shutil.rmtree(PAKETLER, ignore_errors=True)  # yalnız requirements.txt'teki GÜNCEL sürümler (eski tekerlek pakete girmesin; pip önbelleği hızlandırır)
    PAKETLER.mkdir(parents=True, exist_ok=True)
    komut = [sys.executable, "-m", "pip", "download", "-r", str(KOK / "requirements.txt"), "-d", str(PAKETLER), "--only-binary=:all:",
             "--platform", "win_amd64", "--python-version", "3.12", "--implementation", "cp"]
    subprocess.run(komut, check=True)
    return sorted(PAKETLER.glob("*.whl"))


def veri_kopyasi():
    """Canlı veritabanının tutarlı anlık kopyası (program açıkken de güvenli: SQLite yedek API'si)."""
    hedef = Path(tempfile.mkdtemp()) / "hakedis.db"
    kaynak, kopya = sqlite3.connect(ayar.VERI / "hakedis.db"), sqlite3.connect(hedef)
    try:
        kaynak.backup(kopya)
    finally:
        kopya.close()
        kaynak.close()
    return hedef


def olustur(verili=True, paketli=False):
    tekerlekler = paketleri_indir() if paketli else []
    DAGITIM.mkdir(exist_ok=True)
    zip_yolu = DAGITIM / f"HakedisIstasyonu-kurulum-{SURUM}{'' if verili else '-verisiz'}{'-paketli' if paketli else ''}.zip"
    kok = KLASOR_ADI
    with zipfile.ZipFile(zip_yolu, "w", zipfile.ZIP_DEFLATED) as z:
        for p in guncelleme._program_dosyalari(KOK):
            z.write(p, f"{kok}/{p.relative_to(KOK).as_posix()}")
        for p in sorted((KOK / "varliklar").rglob("*")):
            if p.is_file():
                z.write(p, f"{kok}/{p.relative_to(KOK).as_posix()}")
        for w in tekerlekler:
            z.write(w, f"{kok}/paketler/{w.name}")
        if verili:
            z.write(veri_kopyasi(), f"{kok}/veri/hakedis.db")
        z.writestr(f"{kok}/yedekleme/", "")
        veri = ("Bu paketteki veri, paketin hazırlandığı andaki veridir. Kurulumdan sonra ASIL VERİ bu bilgisayardadır; "
                "geliştirme bilgisayarına geri taşınmaz." if verili else "Boş kurulum: ilk açılışta başlangıç verisi ve demo projeler kurulur.")
        z.writestr(f"{kok}/KURULUM.txt", KURULUM_METNI.format(tarih=datetime.now().strftime("%d.%m.%Y %H:%M"), veri=veri).replace("\n", "\r\n"))
    return zip_yolu, len(tekerlekler)


if __name__ == "__main__":
    yol, n = olustur(verili="--verisiz" not in sys.argv, paketli="--paketli" in sys.argv)
    print(f"Kurulum paketi hazır: {yol} ({yol.stat().st_size / (1024 * 1024):.1f} MB" + (f", {n} Python paketi" if n else ", paketler internetten kurulur") + ")")
