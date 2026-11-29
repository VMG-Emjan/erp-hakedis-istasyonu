"""Parametre çözümü: yürürlük tarihine göre değer. Oranlar koda gömülmez; `parametreler` tablosundan okunur."""
from datetime import date
from decimal import Decimal

from . import db


def _tarih(t):
    if t is None:
        return date.today().isoformat()
    return t.isoformat() if isinstance(t, date) else str(t)[:10]


def kayit(anahtar, tarih=None):
    """Tarihte geçerli parametre kaydı (yürürlük başı ≤ tarih ≤ yürürlük sonu; birden çoksa en geç başlayan)."""
    t = _tarih(tarih)
    adaylar = [p for p in db.liste("parametreler") if p.get("anahtar") == anahtar and p.get("aktif") is not False
               and str(p["yururluk_bas"]) <= t and (not p.get("yururluk_bit") or t <= str(p["yururluk_bit"]))]
    if not adaylar:
        raise KeyError(f"{anahtar}: {t} tarihinde geçerli parametre yok")
    return max(adaylar, key=lambda p: (str(p["yururluk_bas"]), p["id"]))


def deger(anahtar, tarih=None):
    """Oran / tutar → Decimal; kesir {pay, payda} → Decimal(pay/payda)."""
    d = kayit(anahtar, tarih)["deger"]
    if isinstance(d, dict) and "pay" in d:
        return Decimal(d["pay"]) / Decimal(d["payda"])
    return Decimal(str(d))


def coz(x, tarih=None):
    """Kural değerindeki {"param": anahtar} başvurusunu tarihteki değere çevirir; başka değeri olduğu gibi döner."""
    if isinstance(x, dict) and set(x) == {"param"}:
        return deger(x["param"], tarih)
    return x
