# Hakediş İstasyonu

İnşaat taahhüt işleri için yerel (tek bilgisayarda çalışan) hakediş yönetim uygulaması. Sözleşme ve poz listesinden
aylık metraja, hakediş hesabından faturaya ve tahsilata kadar akışı tek yerde toplar.

## Ne yapar

- **Sözleşme ve poz yönetimi:** idari (işveren) ve taşeron sözleşmeleri, çok para birimli birim fiyatlar (ör. malzeme EUR + işçilik TL),
  oranlı bileşenler, yeni fiyatlı poz ve fiyat farkı.
- **Metraj ve aylık akış:** ölçü satırları (benzer × adet × boy × en × yük, düşülen satırlar), aylık üretim, hakediş miktarı, aşım uyarıları.
- **Hesap çekirdeği:** kümülatif / önceki / bu dönem ağacı; KDV, tevkifat, avans mahsubu, teminat, damga, SGK blokesi, gecikme cezası,
  yürürlük tarihli vergi parametreleri ve kademeli kural setleri (şablon → işveren → sözleşme → oran dönemi).
- **Onay akışı:** gönderim, işveren dönüşü, revizyon (R0, R1 …), paraf, onay; onaylanan hesabın dondurulması ve sürüm geçmişi.
- **Çıktılar:** HTML önizleme, PDF (Playwright) ve Excel (şablon eşlemeli doldurma motoru).
- **Takip ve raporlar:** fatura, tahsilat (FIFO eşleme, yaşlandırma), nakit / marj raporu, muhasebe fişi CSV'si, proje takip panosu.
- **Bakım:** idempotent veri göçleri, yedekleme ve güncelleme paketi.

## Teknolojiler

- Python 3.12, FastAPI, Uvicorn, Jinja2, SQLite (JSON belge deposu)
- openpyxl (Excel), PyMuPDF ve Playwright (PDF)
- Vue 3 (derlemesiz, tarayıcıda), SortableJS

## Kurulum

```bash
python -m pip install -r requirements.txt
python -m uygulama.seed          # veritabanını ve örnek veriyi kurar
python -m uygulama.main          # http://127.0.0.1:8775
```

Windows'ta `baslat.bat` paket denetimi, ilk kurulum ve başlatmayı tek adımda yapar.

Ortam değişkenleri (isteğe bağlı): `HAKEDIS_DB` (veritabanı yolu), `HAKEDIS_PORT` (port), `HAKEDIS_CIKTI` (çıktı klasörü).

Testler: `python -X utf8 testler/test_cekirdek.py`

## Veri

Uygulama **örnek verilerle çalışır**: tüm firma, kişi, proje adları, kodlar, miktarlar ve fiyatlar uydurmadır; gerçek bir kayda dayanmaz.
Excel değer şablonları (`sablon/excel/*.xlsx`) depoda yoktur; içi boş örnek şablonlar eşleme dosyalarından üretilir:

```bash
python -X utf8 araclar/ornek_sablon_uret.py
```

Şablon yoksa ona bağlı testler atlanır. İşverene özel şablon (`isveren_sablonlari/`) ve logo depoda yoktur
(`varliklar/antet_logo.svg` adsız yer tutucudur).
