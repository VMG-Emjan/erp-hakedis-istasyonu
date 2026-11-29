"""Örnek Yapı taşeron hakediş şablonu R5 → temizlenmiş R6 (`sablon/excel/ornek_taseron.xlsx`). Tekrar çalıştırılabilir.

Kaynak `kaynak_belgeler/taseron_hakedis_format_r5.xlsx` YALNIZ OKUNUR (openpyxl belleğe alır, kaynağa yazılmaz).
R6 = R5'in görünümü (sayfalar, sütunlar, biçimler, imza blokları) + şu temizlik:
- 159 tanımlı ad (çoğu `#REF!` ve dış dosya) ve 7 dış bağlantı silinir.
- Hesap formülleri kaldırılır: R6 bir DEĞER şablonudur. Tutarların hepsi `hakedis.hesapla()` ağacından yazılır (tek hesap noktası);
  R5'in “önceki kesintiyi bugünkü oranla yeniden hesaplama”, `*0` yamaları ve gömülü KDV / teminat / vergi kaybı oranları taşınmaz.
- Başka projeden kalan veri (eski proje kodu, “ADI SOYADI” örnek satırları, POZ yer tutucuları) temizlenir.
- 11 metraj sayfası yerine tek `METRAJ` şablon sayfası (tek blok, 37 satır); motor poz başına kopyalar, satır yetmezse ekler.
- KAPAK hesap bölgesindeki birleşik hücreler çözülür (satırlar hesap ağacından dinamik gelir; motor grupları yeniden birleştirir).

H8: aynı temizlikten `sablon/excel/ornek_idari.xlsx` (Örnek Yapı → işveren). Örnek Yapı'nın idari formatı R5 ile aynı kökten: kimlik
bölümü aynı, “Taşeron” = Örnek Yapı. Farkı: puantaj / resmi maaş / avans sayfaları yok, DİĞER KESİNTİLER → SAİR KESİNTİLER, imza unvanları
Örnek Yapı + işveren, ek formlar için antetli `EK FORM` (YBF analiz formu, zarar verilen imalat tutanağı).
Karma parada (Müşteri A EUR + TL) KAPAK ve İCMAL para birimi başına ayrı sayfa (motor kopyalar) — iki sütunlu düzen yerine.
"""
import sys
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

KOK = Path(__file__).resolve().parent.parent
KAYNAK = KOK / "kaynak_belgeler" / "taseron_hakedis_format_r5.xlsx"  # boş taşeron hakediş formatı (repoda yok)
HEDEF = KOK / "sablon" / "excel" / "ornek_taseron.xlsx"
HEDEF_IDARI = KOK / "sablon" / "excel" / "ornek_idari.xlsx"


def temizle(ws, *araliklar):
    for a in araliklar:
        hucreler = ws[a]
        if not isinstance(hucreler, tuple):
            hucreler = ((hucreler,),)
        elif hucreler and not isinstance(hucreler[0], tuple):
            hucreler = (hucreler,)
        for satir in hucreler:
            for c in satir:
                if type(c).__name__ != "MergedCell":
                    c.value = None


def coz(ws, *araliklar):
    for a in araliklar:
        if a in {str(r) for r in ws.merged_cells.ranges}:
            ws.unmerge_cells(a)


def _temiz(kaynak):
    wb = openpyxl.load_workbook(kaynak)
    for ad in list(wb.defined_names.keys()):
        del wb.defined_names[ad]
    wb._external_links = []
    for ws in wb.worksheets:  # sayfa düzeyindeki tanımlı adlar (yazdırma alanı ws.print_area'da ayrı durur)
        for ad in list(getattr(ws, "defined_names", {}).keys()):
            del ws.defined_names[ad]

    for ad in [str(i) for i in range(2, 12)]:
        del wb[ad]
    m = wb["1"]
    m.title = "METRAJ"
    m.delete_rows(51, 200)
    for r in list(m.merged_cells.ranges):
        if r.min_row > 50:
            m.merged_cells.remove(r)
    temizle(m, "A1", "H1", "H2", "H3", "A4", "D4", "D5", "A8:AO44", "G45:H45", "H46", "H7")
    for i, col in enumerate(range(11, 42)):  # K7:AO7 gün başlıkları → sabit 1…31
        m.cell(7, col).value = i + 1
    m.print_area = "A1:H50"

    k = wb["KAPAK"]
    temizle(k, "E2", "E3", "E5", "E6", "E7", "E8", "E9", "E10", "F10", "H14:J14", "B15:J27", "L22:M22")
    coz(k, "C15:C19", "C20:C25", "C27:E27", "D25:E25", "D26:E26")
    k["B11"], k["D11"] = "Kalan Avans", ":"
    for a, b in (("B11", "B10"), ("D11", "D10"), ("E11", "E9")):
        k[a].font, k[a].alignment, k[a].number_format = copy(k[b].font), copy(k[b].alignment), k[b].number_format
    k["E10"].number_format = "dd.mm.yyyy"
    k["E7"].number_format = "dd.mm.yyyy"

    i = wb["İCMAL"]
    temizle(i, "E2:E6", "B10:O21", "I22", "M22:O22")
    i["E6"].number_format = "dd.mm.yyyy"

    ilv = wb["İLAVE YAPILAN İŞLER"]
    temizle(ilv, "A1", "D1", "G2", "A4:G29", "G30:G32")
    dk = wb["DİĞER KESİNTİLER"]
    temizle(dk, "A1", "G1", "J2", "A4:J37", "J38:J40")
    rm = wb["RESMİ MAAŞ"]
    temizle(rm, "B1", "B2", "H1", "H2", "B4:H35", "D36:H38")
    rm["C3"] = "PERSONEL KODU"  # kişisel veri tutulmaz (CLAUDE.md Asla)
    pu = wb["PUANTAJ"]
    temizle(pu, "B1", "E1", "P1", "E2:P2", "B3:P25", "D26:P26")
    pu["C2"] = "PERSONEL KODU"
    av = wb["AVANS"]
    temizle(av, "B1", "D1", "G1", "G2", "B4:G26", "E27:F27", "E28")
    nt = wb["NOTLAR"]
    temizle(nt, "B1", "D1")
    for r in range(3, 23):  # 1…20 sıra numarası (formül yerine değer)
        nt.cell(r, 2).value = r - 2
    wb.properties.creator = "Hakediş İstasyonu"
    wb.properties.lastModifiedBy = "Hakediş İstasyonu"
    return wb


def hazirla(kaynak=KAYNAK, hedef=HEDEF):
    wb = _temiz(kaynak)
    wb.properties.title = "Örnek Yapı Taşeron Hakediş R6"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    wb.save(hedef)
    return hedef


def _ek_form(wb):
    """Antetli ek form (A1:H42): YBF analiz formu / zarar verilen imalat tutanağı. Satırlar 10–29, toplamlar 31–34 (motor bölgeleri)."""
    ws = wb.create_sheet("EK FORM")
    ince = Side(style="thin", color="555555")
    kutu = Border(left=ince, right=ince, top=ince, bottom=ince)
    gri = PatternFill("solid", fgColor="E9E9E4")
    for sutun, gen in zip("ABCDEFGH", (13, 22, 40, 8, 16, 13, 7, 15)):
        ws.column_dimensions[sutun].width = gen
    ws.merge_cells("A1:H1")
    ws["A1"].font = Font(name="Calibri", size=14, bold=True)
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 26
    kimlik = [(3, "Sayın :", "Form No / Tarih :"), (4, "Proje No :", "Proje Adı :"), (7, "Sözleşme No :", "Hakediş :")]
    for r, sol, sag in kimlik:
        ws[f"A{r}"], ws[f"E{r}"] = sol, sag
        ws.merge_cells(f"B{r}:D{r}")
        ws.merge_cells(f"F{r}:H{r}")
    for r, et in ((5, "Yapılacak İş :"), (6, "İşin Miktarı :")):
        ws[f"A{r}"] = et
        ws.merge_cells(f"B{r}:H{r}")
    for r in range(3, 8):
        for c in "AE":
            ws[f"{c}{r}"].font = Font(name="Calibri", size=10, bold=True)
        for c in "BF":
            ws[f"{c}{r}"].font = Font(name="Calibri", size=10)
            ws[f"{c}{r}"].alignment = Alignment(wrap_text=True, vertical="center")
    for c, b in zip("ABCDEFGH", ("SIRA", "BLOK", "AÇIKLAMA", "BİRİM", "MİKTAR", "B.FİYAT", "PARA", "TUTAR")):
        h = ws[f"{c}9"]
        h.value, h.font, h.fill, h.border = b, Font(name="Calibri", size=10, bold=True), gri, kutu
        h.alignment = Alignment(horizontal="center", vertical="center")
    for r in range(10, 30):
        for c in "ABCDEFGH":
            h = ws[f"{c}{r}"]
            h.font, h.border = Font(name="Calibri", size=10), kutu
            h.number_format = {"E": "#,##0.00##", "F": "#,##0.00##", "H": "#,##0.00"}.get(c, "General")
            h.alignment = Alignment(horizontal="center" if c in "ADG" else None, vertical="center", wrap_text=c == "C")
    ws["A30"] = "BİRİM FİYAT TOPLAMLARI"
    ws.merge_cells("A30:H30")
    ws["A30"].font, ws["A30"].fill = Font(name="Calibri", size=10, bold=True), gri
    for r in range(31, 35):
        ws.merge_cells(f"A{r}:F{r}")
        for c in "AGH":
            h = ws[f"{c}{r}"]
            h.font, h.border = Font(name="Calibri", size=10, bold=True), kutu
            h.number_format = "#,##0.00##" if c == "H" else "General"
            h.alignment = Alignment(horizontal="right" if c == "A" else "center" if c == "G" else None)
    ws["A35"] = "NOT :"
    ws.merge_cells("A35:H37")
    ws["A35"].alignment = Alignment(wrap_text=True, vertical="top")
    ws["A35"].font = Font(name="Calibri", size=10)
    for aralik, ad in (("A39:C39", "HAZIRLAYAN (ÖRNEK YAPI)"), ("D39:E39", "KONTROL"), ("F39:H39", "ONAY (İŞVEREN)")):
        ws.merge_cells(aralik)
        ilk = ws[aralik.split(":")[0]]
        ilk.value, ilk.font, ilk.alignment = ad, Font(name="Calibri", size=10, bold=True), Alignment(horizontal="center")
        ws.merge_cells(f"{aralik[0]}40:{aralik.split(':')[1][0]}42")
    for r in range(39, 43):
        for c in "ABCDEFGH":
            ws[f"{c}{r}"].border = kutu
    ws.print_area = "A1:H42"
    ws.page_setup.orientation = "portrait"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    return ws


def idari_hazirla(kaynak=KAYNAK, hedef=HEDEF_IDARI):
    wb = _temiz(kaynak)
    for ad in ("PUANTAJ", "RESMİ MAAŞ", "AVANS"):
        del wb[ad]
    dk = wb["DİĞER KESİNTİLER"]
    dk.title = "SAİR KESİNTİLER"
    dk["A2"] = "SAİR KESİNTİLER (şantiye: yemek, barınma, elektrik / su, İSG …)"
    k = wb["KAPAK"]
    temizle(k, "E1")
    for adres, ad in (("B31", "ÖRNEK YAPI (YÜKLENİCİ)"), ("F31", "SAHA ŞEFİ"), ("I31", "KONTROL"),
                      ("B33", "ŞANTİYE ŞEFİ"), ("F33", "İŞVEREN KONTROL"), ("I33", "İŞVEREN ONAY")):
        k[adres] = ad
    wb["İCMAL"]["B23"] = "ÖRNEK YAPI"
    wb["METRAJ"]["A47"] = "ÖRNEK YAPI"
    _ek_form(wb)
    wb.properties.title = "Örnek Yapı İdari Hakediş R6"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    wb.save(hedef)
    return hedef


if __name__ == "__main__":
    print(hazirla(*(Path(a) for a in sys.argv[1:3])))
    print(idari_hazirla(*(Path(a) for a in sys.argv[1:2])))
