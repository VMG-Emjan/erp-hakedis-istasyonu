"""İş kuralları (yaşam döngüsü). H0: yalnız yedek geri yükleme + göç. Onay / kilit / sürüm H5 ve H9'da (durum.py, denetim.py)."""


def yedek_geri_yukle(veri):
    """Yedeği geri yükler, ardından göçü çalıştırır: eski sürümün yedeği de bugünkü veri biçimine taşınır."""
    from . import goc, yedek
    sonuc = yedek.geri_yukle(veri)
    sonuc["goc"] = goc.calistir()
    return sonuc
