"""Sayı / para / tarih biçimi ve Türkçe harf dönüşümü (Teklif İstasyonu bicim.py'nin hesapla ilgili kısmı).
Tutarlar Decimal; kuruş yuvarlaması ROUND_HALF_UP (bugünkü Excel'lerdeki kayan nokta artıkları olmaz)."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .ayar import SEMBOL

IKI = Decimal("0.01")


def D(x):
    if x is None or x == "":
        return None
    if isinstance(x, Decimal):
        return x
    if isinstance(x, str):
        x = x.strip().replace(" ", "")
        if "," in x:  # TR yazımı: 1.234,56
            x = x.replace(".", "").replace(",", ".")
    return Decimal(str(x))


def yuvarla(x, basamak=2):
    return D(x).quantize(Decimal(1).scaleb(-basamak), rounding=ROUND_HALF_UP)


def sayi(x, basamak=2):
    """1234.5 → '1.234,50'"""
    if x is None:
        return ""
    x = yuvarla(x, basamak)
    isaret = "-" if x < 0 else ""
    tam, _, ondalik = f"{abs(x):.{basamak}f}".partition(".")
    tam = f"{int(tam):,}".replace(",", ".")
    return isaret + tam + ("," + ondalik if basamak else "")


def para(x, birim):
    if x is None:
        return "—"
    return f"{sayi(x)} {SEMBOL.get(birim, birim)}"


def tarih(t):
    if not t:
        return ""
    if isinstance(t, str):
        t = date.fromisoformat(t[:10])
    return t.strftime("%d.%m.%Y")


def buyuk(s):
    """Türkçe büyük harf: i→İ, ı→I"""
    return (s or "").replace("i", "İ").replace("ı", "I").upper()


def kucuk(s):
    """Türkçe küçük harf: İ→i, I→ı"""
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


_BIRLER = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
_ONLAR = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]


def yaziyla(n):
    """0–999 arası tam sayıyı yazıya çevirir: 2 → 'iki', 15 → 'on beş'"""
    try:
        n = int(D(n))
    except Exception:  # noqa: BLE001
        return str(n)
    if n == 0:
        return "sıfır"
    if not 0 < n < 1000:
        return str(n)
    yuz, kalan = divmod(n, 100)
    on, bir = divmod(kalan, 10)
    kel = []
    if yuz:
        kel += ([] if yuz == 1 else [_BIRLER[yuz]]) + ["yüz"]
    if on:
        kel.append(_ONLAR[on])
    if bir:
        kel.append(_BIRLER[bir])
    return " ".join(kel)
