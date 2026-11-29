"""H6 — Excel şablon motoru: tek eşleme tanımı iki yönde çalışır — `doldur` (bağlam → şablonun kopyası) ve `oku` (dolu dosya → bağlam).

Motor HESAP YAPMAZ: yazdığı her sayı bağlamdan (`cikti.py` ← `hakedis.hesapla()` ağacı) gelir. Şablonun orijinaline yazılmaz
(`sablon/excel/*.xlsx` yalnız okunur, çıktı yeni dosyadır). Eşleme `sablon/excel/<ad>.json`:

    {"sablon": "ornek_taseron.xlsx",
     "sayfalar": [
       {"sayfa": "KAPAK",
        "hucreler": {"E2": "is_adi", …},                                  # sabit adres (bölgelerin üstü)
        "tekrarlar": [{"bas": 15, "bit": 27, "kaynak": "kapak",            # şablon bölgesi (kapasite = bit-bas+1)
                       "sutunlar": {"B": "sira", "D": "ad", …},
                       "stil": {"alan": "tur", "satirlar": {"normal": 15, …}, "varsayilan": "normal"},
                       "birlestir": [{"sutun": "C", "alan": "grup"},    # ardışık aynı değer → dikey birleştir
                                     {"aralik": "C:F", "kosul": "genis"}],  # satır içi birleştir (koşul alanı doluysa)
                       "son": {"sutun": "B", "metin": "NOT :"}}],          # oku: bölge bu çapadan önce biter
        "capalar": [{"sutun": "H", "metin": "GENEL SÖZLEŞME TOPLAM", "yaz": {"I": "icmal_toplam.sozlesme"}}]},  # çapa satırı
       {"kopya": "METRAJ", "kaynak": "metraj_sayfalari", "ad": "ad", "tanima": {"hucre": "B1", "metin": "METRAJ RAPORU"}, …}]}

Satır sayısı kapasiteyi aşarsa satır eklenir (G14: kapasite sınırı yok), azsa silinir; birleşik hücreler, satır yükseklikleri ve
yazdırma alanı kaydırılır (openpyxl bunları kendisi kaydırmaz).

H10 — işveren şablonları (`sablon_klasoru: "isveren_sablonlari"`): işverenin formülleri korunur, yalnız giriş hücreleri yazılır.
- `"sabit": true` bölge: satır eklenmez / silinmez (işverenin formülleri satıra bağlı); fazla kalem → ValueError.
- Hücre değeri `{"formul": "=M{r}*N{r}", "alan": "tutar"}`: satıra (ve öğe alanlarına) göre formül yazılır; `oku` işverenin
  hesapladığı (Excel'in sakladığı) değeri `alan`a okur. `oku_hucreler`: yalnız okunan hesaplanmış hücreler (karşılaştırma).
"""
import json
from copy import copy
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import openpyxl
from openpyxl.utils import column_index_from_string, get_column_letter
from openpyxl.worksheet.cell_range import CellRange

from .ayar import KOK

SABLON_KLASORU = KOK / "sablon" / "excel"
YASAK_SAYFA_KARAKTERI = str.maketrans({c: "-" for c in '/\\?*[]:'})


def sayfa_adi(x):
    """Excel sayfa adı: yasak karakterler (/ \\ ? * [ ] :) “-” olur, en çok 31 karakter, boşsa “Sayfa”
    (ör. poz no “C-02/F” → “C-02-F”; önceden openpyxl “Invalid character / found in sheet title” ile Excel üretilmiyordu)."""
    return (str(x if x is not None else "").translate(YASAK_SAYFA_KARAKTERI).strip("'")[:31] or "Sayfa")


# ------------------------------------------------------------------ yol çözümü ("a.b.0.c")

def al(veri, yol):
    for p in str(yol).split("."):
        if veri is None:
            return None
        if isinstance(veri, list):
            try:
                veri = veri[int(p)]
            except (ValueError, IndexError):
                return None
        else:
            veri = veri.get(p)
    return veri


def koy(veri, yol, deger):
    parcalar = str(yol).split(".")
    for p in parcalar[:-1]:
        veri = veri.setdefault(p, {})
    veri[parcalar[-1]] = deger


def _hucre_degeri(v):
    if isinstance(v, Decimal):
        return v
    if isinstance(v, str) and len(v) == 10 and v[4] == "-" and v[7] == "-":
        try:
            return date.fromisoformat(v)
        except ValueError:
            return v
    return v


def _okunan(v):
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, float):
        return Decimal(str(v))
    if isinstance(v, int) and not isinstance(v, bool):
        return Decimal(v)
    return v


def _bicimle(ws, adres, yol, *baglamlar):
    """Sayı biçimi bağlamdan (ör. para birimine göre '#,##0.00 "€"'); ilk bulunan bağlam geçerli."""
    for b in baglamlar:
        f = al(b, yol)
        if f:
            c = ws[adres]
            if type(c).__name__ != "MergedCell":
                c.number_format = f
            return


class _Alanlar(dict):
    def __missing__(self, k):
        raise ValueError(f"formül şablonunda bilinmeyen alan: {{{k}}}")


def _formul(yol, baglam, r=None):
    """`{"formul": …}` ya da "=…" → satıra / öğeye göre formül metni; değilse None."""
    f = yol.get("formul") if isinstance(yol, dict) else (yol if isinstance(yol, str) and yol.startswith("=") else None)
    if f is None:
        return None
    alanlar = _Alanlar({k: v for k, v in (baglam or {}).items() if isinstance(v, (str, int, float, Decimal))})
    alanlar["r"] = r
    return f.format_map(alanlar)


def _deger(yol, baglam, r=None):
    f = _formul(yol, baglam, r)
    return f if f is not None else al(baglam, yol)


def _yaz(ws, adres, deger):
    c = ws[adres]
    if type(c).__name__ == "MergedCell":
        raise ValueError(f"{ws.title}!{adres} birleşik hücrenin içinde (sol üst hücreye yazılmalı)")
    c.value = _hucre_degeri(deger)


# ------------------------------------------------------------------ satır kaydırma (birleşik hücre + yükseklik + yazdırma alanı)

def _kaydir(ws, idx, fark):
    """fark > 0: idx'ten önce `fark` satır ekle; fark < 0: idx'ten başlayarak -fark satır sil."""
    if not fark:
        return
    araliklar = list(ws.merged_cells.ranges)
    for r in araliklar:
        ws.merged_cells.remove(r)
    yukseklik = {i: d.height for i, d in ws.row_dimensions.items() if d.height is not None}
    gizli = {i for i, d in ws.row_dimensions.items() if d.hidden}
    if fark > 0:
        ws.insert_rows(idx, fark)
    else:
        ws.delete_rows(idx, -fark)
    sil_son = idx - fark - 1  # silinen son satır (fark<0)

    def yeni_satir(r):
        if fark > 0:
            return r + fark if r >= idx else r
        if r < idx:
            return r
        return None if r <= sil_son else r + fark

    for r in araliklar:
        a, b = yeni_satir(r.min_row), yeni_satir(r.max_row)
        if fark < 0:
            if a is None and b is None:
                continue
            a = a if a is not None else idx
            b = b if b is not None else idx - 1
            if b < a:
                continue
        elif r.min_row < idx <= r.max_row:
            a, b = r.min_row, r.max_row + fark
        if a == b and r.min_col == r.max_col:
            continue
        ws.merge_cells(start_row=a, start_column=r.min_col, end_row=b, end_column=r.max_col)
    for i in list(ws.row_dimensions.keys()):
        if i >= idx:
            ws.row_dimensions[i].height = None
            ws.row_dimensions[i].hidden = False
    for i, h in yukseklik.items():
        y = yeni_satir(i)
        if y is not None and y >= idx:
            ws.row_dimensions[y].height = h
    for i in gizli:
        y = yeni_satir(i)
        if y is not None and y >= idx:
            ws.row_dimensions[y].hidden = True
    if ws.print_area:
        alanlar = []
        for pa in str(ws.print_area).split(","):
            cr = CellRange(pa.split("!")[-1].replace("$", ""))
            son = yeni_satir(cr.max_row)
            son = son if son is not None else idx - 1
            alanlar.append(f"{get_column_letter(cr.min_col)}{cr.min_row}:{get_column_letter(cr.max_col)}{max(son, cr.min_row)}")
        ws.print_area = alanlar


def _stil_al(ws, satir):
    return {"yukseklik": ws.row_dimensions[satir].height,
            "hucreler": {c: (copy(ws.cell(satir, c).font), copy(ws.cell(satir, c).border), copy(ws.cell(satir, c).fill),
                             ws.cell(satir, c).number_format, copy(ws.cell(satir, c).alignment), copy(ws.cell(satir, c).protection))
                         for c in range(1, ws.max_column + 1)}}


def _stil_uygula(ws, satir, stil):
    for c, (f, b, d, n, a, p) in stil["hucreler"].items():
        h = ws.cell(satir, c)
        if type(h).__name__ == "MergedCell":
            continue
        h.font, h.border, h.fill, h.number_format, h.alignment, h.protection = copy(f), copy(b), copy(d), n, copy(a), copy(p)
    ws.row_dimensions[satir].height = stil["yukseklik"]


def _satir_birlesimlerini_coz(ws, bas, bit):
    for r in list(ws.merged_cells.ranges):
        if r.min_row >= bas and r.max_row <= bit:
            ws.unmerge_cells(str(r))


def _sabit_yaz(ws, spec, liste, baglam):
    """İşveren şablonu bölgesi: satır eklenmez / silinmez, stil değişmez; kullanılmayan satırın eşlenen hücreleri boşaltılır."""
    bas, bit = spec["bas"], spec["bit"]
    if len(liste) > bit - bas + 1:
        raise ValueError(f"{ws.title}: {len(liste)} satır, şablonda {bit - bas + 1} satırlık yer var ({bas}–{bit})")
    for i in range(bit - bas + 1):
        r = bas + i
        oge = liste[i] if i < len(liste) else None
        for sutun, yol in spec["sutunlar"].items():
            if oge is None:
                h = ws[f"{sutun}{r}"]
                if type(h).__name__ != "MergedCell":
                    h.value = None
                continue
            v = _deger(yol, {**(baglam or {}), **oge}, r)
            _yaz(ws, f"{sutun}{r}", v)
    return len(liste)


def _tekrar_yaz(ws, spec, liste, baglam=None):
    if spec.get("sabit"):
        return _sabit_yaz(ws, spec, liste, baglam)
    bas, bit = spec["bas"], spec["bit"]
    stil_spec = spec.get("stil") or {}
    stiller = {ad: _stil_al(ws, s) for ad, s in (stil_spec.get("satirlar") or {"normal": bas}).items()}
    varsayilan = stil_spec.get("varsayilan") or next(iter(stiller))
    _satir_birlesimlerini_coz(ws, bas, bit)
    kapasite = bit - bas + 1
    n = max(len(liste), 1)
    if n > kapasite:
        _kaydir(ws, bit + 1, n - kapasite)
    elif n < kapasite:
        _kaydir(ws, bas + n, n - kapasite)
    for i in range(n):
        r = bas + i
        oge = liste[i] if i < len(liste) else {}
        _stil_uygula(ws, r, stiller.get(al(oge, stil_spec["alan"]) if stil_spec.get("alan") else varsayilan) or stiller[varsayilan])
        for c in range(1, ws.max_column + 1):
            h = ws.cell(r, c)
            if type(h).__name__ != "MergedCell":
                h.value = None
        for sutun, yol in spec["sutunlar"].items():
            v = al(oge, yol)
            if v is not None:
                _yaz(ws, f"{sutun}{r}", v)
        for sutun, yol in (spec.get("bicim") or {}).items():
            _bicimle(ws, f"{sutun}{r}", yol, oge, baglam or {})
        for sutun in spec.get("sigdir") or []:  # uzun etiket: yazı küçülerek hücreye sığar (satır yüksekliği şablondaki gibi kalır)
            h = ws[f"{sutun}{r}"]
            if type(h).__name__ != "MergedCell":
                a = copy(h.alignment)
                a.shrink_to_fit, a.wrap_text = True, False
                h.alignment = a
    for b in spec.get("birlestir") or []:
        if b.get("aralik"):
            c1, c2 = (column_index_from_string(x) for x in b["aralik"].split(":"))
            for i, oge in enumerate(liste):
                if not b.get("kosul") or al(oge, b["kosul"]):
                    ws.merge_cells(start_row=bas + i, start_column=c1, end_row=bas + i, end_column=c2)
        elif b.get("sutun"):
            c = column_index_from_string(b["sutun"])
            i = 0
            while i < len(liste):
                deger = al(liste[i], b["alan"])
                j = i
                while j + 1 < len(liste) and deger and al(liste[j + 1], b["alan"]) == deger:
                    j += 1
                if deger:
                    ws.cell(bas + i, c).value = deger
                    if j > i:
                        ws.merge_cells(start_row=bas + i, start_column=c, end_row=bas + j, end_column=c)
                i = j + 1
    return n


def _capa_bul(ws, sutun, metin, bas=1):
    c = column_index_from_string(sutun)
    for r in range(bas, ws.max_row + 1):
        v = ws.cell(r, c).value
        if isinstance(v, str) and v.strip().startswith(metin.strip()):
            return r
    return None


def _sayfa_doldur(ws, spec, baglam):
    for adres, yol in (spec.get("hucreler") or {}).items():
        _yaz(ws, adres, _deger(yol, baglam))
    for adres, yol in (spec.get("bicimler") or {}).items():
        _bicimle(ws, adres, yol, baglam)
    for t in sorted(spec.get("tekrarlar") or [], key=lambda t: -t["bas"]):  # alttan üste: üstteki adresler kaymaz
        _tekrar_yaz(ws, t, al(baglam, t["kaynak"]) or [], baglam)
    for c in spec.get("capalar") or []:
        r = _capa_bul(ws, c["sutun"], c["metin"])
        if r is None:
            raise ValueError(f"{ws.title}: çapa bulunamadı — {c['metin']}")
        for sutun, yol in c["yaz"].items():
            _yaz(ws, f"{sutun}{r + c.get('ofset', 0)}", al(baglam, yol))
        for sutun, yol in (c.get("bicim") or {}).items():
            _bicimle(ws, f"{sutun}{r + c.get('ofset', 0)}", yol, baglam)


def esleme_yukle(ad):
    return json.loads((SABLON_KLASORU / f"{ad}.json").read_text(encoding="utf-8"))


def sablon_yolu(esleme):
    """Örnek Yapı şablonları `sablon/excel/`, işveren şablonları `isveren_sablonlari/` (orijinal; motor yalnız kopyasına yazar)."""
    return (KOK / esleme["sablon_klasoru"] if esleme.get("sablon_klasoru") else SABLON_KLASORU) / esleme["sablon"]


def doldur(esleme, baglam, hedef):
    """Şablonun kopyasını bağlamla doldurur, `hedef`e yazar. Şablon dosyası değişmez."""
    wb = openpyxl.load_workbook(sablon_yolu(esleme))
    for ad in esleme.get("sil") or []:  # bu belge türünde kullanılmayan şablon sayfaları
        if ad in wb.sheetnames:
            del wb[ad]
    for spec in esleme["sayfalar"]:
        if spec.get("kopya"):
            sablon = wb[spec["kopya"]]
            sablon.title = f"_s{len(wb.sheetnames)}"  # kopya şablonun adını alabilsin (tek para: “KAPAK”)
            konum = wb.sheetnames.index(sablon.title)
            for i, oge in enumerate(al(baglam, spec["kaynak"]) or []):
                ws = wb.copy_worksheet(sablon)
                ws.title = sayfa_adi(al(oge, spec["ad"]))
                ws.print_area = sablon.print_area.split("!")[-1].replace("$", "") if sablon.print_area else None
                for cf in sablon.conditional_formatting:
                    for kural in cf.rules:
                        ws.conditional_formatting.add(str(cf.sqref), kural)
                ws.sheet_view.showGridLines = sablon.sheet_view.showGridLines
                ws.page_setup.orientation = sablon.page_setup.orientation
                ws.page_setup.paperSize = sablon.page_setup.paperSize
                ws.sheet_properties.pageSetUpPr = copy(sablon.sheet_properties.pageSetUpPr)
                wb.move_sheet(ws, offset=konum + 1 + i - wb.sheetnames.index(ws.title))
                _sayfa_doldur(ws, spec, {**baglam, "_": oge, **oge})
            del wb[sablon.title]
        else:
            _sayfa_doldur(wb[spec["sayfa"]], spec, baglam)
    wb.active = 0
    for ws in wb.worksheets:
        ws.sheet_view.tabSelected = ws is wb.worksheets[0]
    Path(hedef).parent.mkdir(parents=True, exist_ok=True)
    wb.save(hedef)
    return Path(hedef)


# ------------------------------------------------------------------ oku (dolu dosya → bağlam; karşılaştırma / H10 işveren Excel'i)

def _tekrar_oku(ws, spec):
    bas = spec["bas"]
    if spec.get("bas_capa"):  # üstünde değişken bölge olan bölge: başlangıç çapadan (doldur alttan üste çalıştığı için sabit `bas` yeter)
        c = spec["bas_capa"]
        r = _capa_bul(ws, c["sutun"], c["metin"])
        bas = r + c.get("ofset", 1) if r else bas
    son = spec.get("son")
    bit = (_capa_bul(ws, son["sutun"], son["metin"], bas) or ws.max_row + 1) - 1 if son else spec["bit"]
    liste = []
    for r in range(bas, bit + 1):
        oge = {}
        for sutun, yol in spec["sutunlar"].items():
            if isinstance(yol, dict):  # formül sütunu: hesaplanmış (saklı) değer `alan`a
                if not yol.get("alan"):
                    continue
                yol = yol["alan"]
            v = ws[f"{sutun}{r}"].value
            if v is not None and not (isinstance(v, str) and v.startswith("=")):
                koy(oge, yol, _okunan(v))
        for b in spec.get("birlestir") or []:
            if b.get("sutun"):
                v = ws[f"{b['sutun']}{r}"].value
                if v is not None:
                    koy(oge, b["alan"], v)
        if oge:
            liste.append(oge)
    return liste


def _sayfa_oku(ws, spec):
    sonuc = {}
    for adres, yol in list((spec.get("hucreler") or {}).items()) + list((spec.get("oku_hucreler") or {}).items()):
        if isinstance(yol, dict):
            if not yol.get("alan"):
                continue
            yol = yol["alan"]
        v = ws[adres].value
        if v is not None and not (isinstance(v, str) and v.startswith("=")):
            koy(sonuc, yol, _okunan(v))
    for t in spec.get("tekrarlar") or []:
        koy(sonuc, t.get("oku_kaynak") or t["kaynak"], _tekrar_oku(ws, t))  # aynı kaynağı iki sayfa yazıyorsa okumada ayrı ad
    for c in spec.get("capalar") or []:
        r = _capa_bul(ws, c["sutun"], c["metin"])
        if r is not None:
            for sutun, yol in c["yaz"].items():
                v = ws[f"{sutun}{r + c.get('ofset', 0)}"].value
                if v is not None:
                    koy(sonuc, yol, _okunan(v))
    return sonuc


def oku(esleme, dosya):
    wb = openpyxl.load_workbook(dosya, data_only=True, read_only=False)
    sonuc = {}
    for spec in esleme["sayfalar"]:
        if spec.get("kopya"):
            tan = spec.get("tanima") or {}

            def tanir(ws):  # sabit hücre ya da sütunda metin (satırları değişen sayfa)
                if tan.get("hucre"):
                    return str(ws[tan["hucre"]].value or "").strip() == tan["metin"]
                return _capa_bul(ws, tan["sutun"], tan["metin"]) is not None
            sayfalar = [ws for ws in wb.worksheets if tan and tanir(ws)]
            koy(sonuc, spec["kaynak"], [{**_sayfa_oku(ws, spec), spec["ad"]: ws.title} for ws in sayfalar])
        elif spec["sayfa"] in wb.sheetnames:
            for k, v in _sayfa_oku(wb[spec["sayfa"]], spec).items():
                sonuc[k] = v
    return sonuc


# ------------------------------------------------------------------ gerçek Excel ile yeniden hesaplama (doğrulama; Excel yoksa None)

def excel_ile_hesapla(dosya, hucreler, zaman_asimi=120):
    """İşveren şablonunun formüllerini gerçek Excel'e hesaplatır (`araclar/excel_hesapla.ps1`, COM). {"Sayfa!A1": değer} ya da
    Excel / PowerShell yoksa None. Yalnız doğrulama ve karşılaştırma için — hesap her zaman `hakedis.hesapla`'dır."""
    import subprocess
    betik = KOK / "araclar" / "excel_hesapla.ps1"
    try:
        c = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(betik), "-dosya", str(Path(dosya).resolve()),
                            "-hucreler", ";".join(hucreler)], capture_output=True, timeout=zaman_asimi)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if c.returncode != 0:
        return None
    try:
        return json.loads(c.stdout.decode("utf-8", "replace").strip() or "{}")
    except json.JSONDecodeError:
        return None
