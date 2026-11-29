"""İşveren Excel şablonları (H10+): işverenin kendi formatının TEMİZ kopyası → `isveren_sablonlari/<ad>.xlsx`. Tekrar çalıştırılabilir.

Kaynak `kaynak_belgeler/` YALNIZ OKUNUR. Üretilen dosya “orijinal” sayılır: motor ona YAZMAZ, kopyasını doldurur (CLAUDE.md Asla).
Örnek Yapı R6'dan (değer şablonu) farkı: işverenin formülleri KORUNUR — hesap işverenin belgesinde onun formülüyle yapılır; motor yalnız giriş
hücrelerini yazar, sonuç Excel'le yeniden hesaplatılıp hesap ağacıyla karşılaştırılır (kuruş toleransı).
Temizlik: dış bağlantılar ve bunlara / #REF!'e bakan tanımlı adlar, giriş değerleri, KİŞİ ADLARI (imza satırları; CLAUDE.md Asla),
poz sayfaları tek şablona (motor kalem başına kopyalar).

    python -X utf8 araclar/isveren_sablonu_hazirla.py musteri_b
"""
import re
import sys
from pathlib import Path

import openpyxl

KOK = Path(__file__).resolve().parent.parent
HEDEF = KOK / "isveren_sablonlari"
MUSTERI_B_KAYNAK = KOK / "kaynak_belgeler" / "musteri_b_hakedis.xlsx"  # işverenin boş / örnek hakediş dosyası (repoda yok)
# “Ad SOYAD” ya da “Ad Soyad” (imza satırlarında); kesinti adları gibi etiketler beyaz listede
KISI = re.compile(r"^[A-ZÇĞİÖŞÜ][a-zçğıöşü]+( [A-ZÇĞİÖŞÜ][a-zçğıöşü]+)? [A-ZÇĞİÖŞÜ]([A-ZÇĞİÖŞÜ]+|[a-zçğıöşü]+)$")
ETIKET = re.compile(r"(Kesinti|Gider|Ödeme|Bedel|Fark|Malzeme|Hakediş|Sözleşme|Uzman|Müdür|Kurulum|Oluşturul|Bilgi|Hattı|Ağı|Edilen)", re.I)


def temizle(ws, *araliklar):
    for a in araliklar:
        for satir in ws[a] if ":" in a else ((ws[a],),):
            for c in satir:
                if type(c).__name__ != "MergedCell":
                    c.value = None


def kisileri_sil(wb):
    silinen = []
    for ws in wb.worksheets:
        for satir in ws.iter_rows():
            for c in satir:
                v = c.value
                if isinstance(v, str) and KISI.match(v.strip()) and not ETIKET.search(v):
                    silinen.append(f"{ws.title}!{c.coordinate}")
                    c.value = None
    return silinen


def _baglantisiz(wb):
    wb._external_links = []
    for ad in list(wb.defined_names.keys()):
        metin = str(wb.defined_names[ad].attr_text or "")
        if "[" in metin or "#REF!" in metin:
            del wb.defined_names[ad]
    for ws in wb.worksheets:
        for ad in list(getattr(ws, "defined_names", {}).keys()):
            metin = str(ws.defined_names[ad].attr_text or "")
            if "[" in metin or "#REF!" in metin:
                del ws.defined_names[ad]


def musteri_b(kaynak=MUSTERI_B_KAYNAK, hedef=HEDEF / "musteri_b.xlsx"):
    """Müşteri B “ALT YÜKLENİCİ HAKEDİŞ RAPORU”."""
    wb = openpyxl.load_workbook(kaynak)
    _baglantisiz(wb)
    silinen = kisileri_sil(wb)
    temizle(wb["Kapak"], "X17", "X18", "X20", "X21", "X23", "X24", "X29", "X32", "X33", "X34", "X37", "X38", "AC38", "X39")
    temizle(wb["Yeşil Defter"], "B9:C25", "G9:J25")
    temizle(wb["Hakediş Rapor"], "B9:O26")
    orr = wb["Ödeme Raporu"]
    for r in list(range(23, 32)) + list(range(33, 45)) + [47, 48, 49]:
        if not (isinstance(orr[f"Z{r}"].value, str) and orr[f"Z{r}"].value.startswith("=")):
            orr[f"Z{r}"].value = None  # önceki dönem (elle) — motor önceki onaylının saklı değerini yazar; formül (Z45, Z51) kalır
    temizle(wb["Kesintiler"], "C25:Z53")
    for ad in [str(i) for i in range(2, 9)]:
        del wb[ad]
    p = wb["1"]
    temizle(p, "B9:H44", "C5", "J5")
    wb.properties.title = "Müşteri B Alt Yüklenici Hakediş Raporu (şablon)"
    wb.properties.creator = "Hakediş İstasyonu"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    wb.save(hedef)
    return hedef, silinen


if __name__ == "__main__":
    ad = (sys.argv[1:] or ["musteri_b"])[0]
    yol, silinen = {"musteri_b": musteri_b}[ad]()
    print(yol, "· silinen kişi adı hücresi:", len(silinen))
