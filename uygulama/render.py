"""H6 / H8 — Çıktı dosyaları: bağlam (`cikti.py`) → HTML önizleme (Jinja2, `sablon/taseron.html` · `idari.html`), PDF (Playwright +
yerel Chrome), Excel (`excel_motoru` + `sablon/excel/ornek_taseron.json` · `ornek_idari.json`). Üçü de aynı bağlamdan; burada hesap yok.
Dosyalar `cikti/{yıl}/`'a yazılır; `kaynak_belgeler/` ve şablon orijinalleri hiçbir zaman hedef olmaz."""
import os
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, Undefined, select_autoescape

from . import bicim, cikti, db, excel_motoru, hakedis
from .ayar import CHROME, CIKTI, SABLON, SEMBOL

AY_KISA = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def _bos(x):
    """Boş hücre: None, "" ya da şablonda tanımsız (ör. çok para birimli icmalde satırda olmayan para: `t2` = {} → t.onceki)."""
    return x is None or isinstance(x, Undefined) or x == ""


def _sayi(x, basamak=2):
    return "" if _bos(x) else bicim.sayi(x, basamak)


def _bf(x):
    """Birim fiyat: en az 2, en çok 4 ondalık (Örnek Yapı'da BF yuvarlanmaz: 12,345 · 123,4567)."""
    if _bos(x):
        return ""
    s = bicim.sayi(x, 4)
    while s.endswith("0") and len(s.split(",")[-1]) > 2:
        s = s[:-1]
    return s


def _para(x, pb="TL"):
    return "" if _bos(x) else f"{bicim.sayi(x)} {SEMBOL.get(pb, pb)}"


def _tarih(t):
    return t.strftime("%d.%m.%Y") if isinstance(t, date) else (bicim.tarih(t) if t else "")


def _ay(t):
    return f"{AY_KISA[t.month - 1]} {t.year}" if isinstance(t, date) else (t or "")


def _yuzde(x):
    return bicim.sayi(Decimal(str(x)) * 100, 2).rstrip("0").rstrip(",") if x is not None else ""


ORTAM = Environment(loader=FileSystemLoader(SABLON), autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)
ORTAM.filters.update(sayi=_sayi, bf=_bf, para=_para, tarih=_tarih, ay=_ay, yuzde=_yuzde)


def baglam(h):
    if hakedis.aylik_mi(h):  # R6: aylık kayıt → sade aile (idari ve taşeron aynı düzen)
        return cikti.sade_baglami(h)
    s = db.getir("sozlesmeler", h["sozlesme_id"]) or {}
    return cikti.idari_baglami(h) if s.get("yon") == "idari" else cikti.taseron_baglami(h)


def _idari(b):
    return b.get("belge") == "idari"


def html(b):
    return ORTAM.get_template("sade.html" if b.get("belge") == "sade" else "idari.html" if _idari(b) else "taseron.html").render(**b)


def dosya_adi(b, h):
    """Örnek Yapı adı — taşeron `<N>.HAK-<TAŞERON KODU>-<PROJE>`, idari `ORNEK-<İŞVEREN>-<PROJE> <N> NOLU HAKEDİŞ` (+ `-TASLAK` onaysızsa).
    Windows'ta geçersiz karakter atılır."""
    s = db.getir("sozlesmeler", h["sozlesme_id"]) or {}
    taraf = db.getir("taraflar", s.get("karsi_taraf_id")) or {}
    proje = db.getir("projeler", s.get("proje_id")) or {}
    taslak = "" if b["onayli"] else "-TASLAK"
    if b.get("belge") == "sade":  # aylık kayıt: onay yok, TASLAK eki yok; ay adı eklenir
        on = f"ORNEK-{taraf.get('kisa') or taraf.get('kod') or ''}" if b.get("yon") == "idari" else f"HAK-{taraf.get('kod') or 'TASERON'}"
        ad = f"{on}-{proje.get('kod') or ''} {h.get('no')} NOLU HAKEDİŞ {cikti.donem_metni(h.get('ay'))}"
    elif _idari(b):
        ad = f"ORNEK-{taraf.get('kisa') or taraf.get('kod') or 'ISVEREN'}-{proje.get('kod') or ''} {h.get('no')} NOLU HAKEDİŞ{taslak}"
    else:
        ad = f"{h.get('no')}.HAK-{taraf.get('kod') or 'TASERON'}-{proje.get('kod') or ''}{taslak}"
    return re.sub(r'[<>:"/\\|?*]', "-", ad)


def hedef_klasor(h):
    yil = str(h.get("tarih") or date.today().isoformat())[:4]
    k = CIKTI / yil
    k.mkdir(parents=True, exist_ok=True)
    return k


def isveren_excel(h, hedef=None):
    """İşverenin kendi şablonu (sözleşmede `isveren_sablonu`, ör. Müşteri B): `isveren_sablonlari/` orijinalinin DOLU KOPYASI; işverenin
    formülleri korunur. Dosya adı işverenin düzeni: `<PROJE>_ORNEK_HK02` (Müşteri B: ORNEK-PROJE_ORNEK_HK02)."""
    s = db.getir("sozlesmeler", h["sozlesme_id"]) or {}
    sablon = s.get("isveren_sablonu")
    if sablon != "musteri_b":
        raise ValueError("Bu sözleşmede doldurulabilir işveren Excel şablonu yok (Müşteri B; Müşteri C yalnız karşılaştırma)")
    b = cikti.musteri_b_baglami(h)
    proje = db.getir("projeler", s.get("proje_id")) or {}
    ad = re.sub(r'[<>:"/\\|?*]', "-", f"{proje.get('kod') or 'PROJE'}_ORNEK_HK{int(h.get('no') or 0):02d}{'' if b['onayli'] else '-TASLAK'}")
    hedef = Path(hedef) if hedef else hedef_klasor(h) / f"{ad}.xlsx"
    return excel_motoru.doldur(excel_motoru.esleme_yukle("musteri_b"), b, hedef)


def excel(h, hedef=None):
    b = baglam(h)
    hedef = Path(hedef) if hedef else hedef_klasor(h) / f"{dosya_adi(b, h)}.xlsx"
    esleme = "ornek_sade" if b.get("belge") == "sade" else "ornek_idari" if _idari(b) else "ornek_taseron"
    return excel_motoru.doldur(excel_motoru.esleme_yukle(esleme), b, hedef)


def pdf(h, hedef=None):
    import pymupdf
    from playwright.sync_api import sync_playwright
    b = baglam(h)
    hedef = Path(hedef) if hedef else hedef_klasor(h) / f"{dosya_adi(b, h)}.pdf"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        tarayici = p.chromium.launch(**({"executable_path": CHROME} if os.path.exists(CHROME) else {}))
        try:
            sayfa = tarayici.new_page()
            sayfa.set_content(html(b), wait_until="load")
            sayfa.pdf(path=str(hedef), prefer_css_page_size=True, print_background=True)
        finally:
            tarayici.close()
    d = pymupdf.open(hedef)
    d.set_metadata({**d.metadata, "title": f"{b['hakedis_etiketi']} — {b['isveren_adi'] if _idari(b) else b['taseron_adi']}",
                    "author": b["firma"] or "Örnek Yapı", "subject": "İdari hakediş" if _idari(b) else "Taşeron hakedişi",
                    "creator": "Hakediş İstasyonu"})
    gecici = hedef.with_suffix(".tmp")
    d.save(gecici, garbage=4, deflate=True, clean=True)
    d.close()
    gecici.replace(hedef)
    return hedef
