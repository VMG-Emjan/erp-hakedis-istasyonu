"""H7 — Döviz kuru. Hakediş sözleşme para biriminde kalır; kur yalnız faturada (TL karşılıkları) ve eşik karşılaştırmasında kullanılır.

Örnek Yapı e-faturası (ör. “Uygulanan Kur: 40,0000”): her döviz TOPLAMI ayrı ayrı kurla çarpılıp kuruşa yuvarlanır
(TL KDV dahil toplam = yuvarla(USD KDV dahil × kur), TL matrah + TL KDV'nin toplamı değil). `cevir` bunu yapar.
Kur kaynağı (TCMB alış / satış / efektif, fatura mı ödeme günü mü) sözleşmeye göre değişir → `kur_kurali` kural setinde; kayıt `kurlar`.
"""
from decimal import Decimal

from . import bicim, db


def bul(para, tarih, kaynak=None):
    """(kur, kayıt): `tarih`e kadarki en yakın kayıt (aynı gün önce). TL → (1, None). Kayıt yoksa (None, None)."""
    if not para or para == "TL":
        return Decimal(1), None
    adaylar = [k for k in db.liste("kurlar") if k.get("para") == para and str(k.get("tarih") or "") <= str(tarih or "9999")
               and (kaynak is None or k.get("kaynak") == kaynak)]
    if not adaylar:
        return None, None
    k = max(adaylar, key=lambda k: (str(k["tarih"]), k["id"]))
    return Decimal(str(k["deger"])), k


def cevir(tutar, kur):
    """Tek bir tutarın TL karşılığı (kuruşa yuvarlı)."""
    return bicim.yuvarla(Decimal(str(tutar)) * Decimal(str(kur)))
