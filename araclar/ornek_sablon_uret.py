"""Örnek (boş) Excel değer şablonları: `sablon/excel/<ad>.json` eşlemesinden, motorun beklediği yapıda içi boş şablon üretir.

Gerçek şablonlar depoda yoktur. Bu betik yalnız eşlemedeki sayfa adlarını, tanıma / çapa etiketlerini ve tekrar bölgelerinin
ince çerçevesini yazar; firma adı, tutar, formül içermez. Tekrar çalıştırılabilir.

    python -X utf8 araclar/ornek_sablon_uret.py            (ornek_taseron, ornek_idari, ornek_sade)
    python -X utf8 araclar/ornek_sablon_uret.py ornek_sade
"""
import json
import sys
from pathlib import Path

import openpyxl
from openpyxl.styles import Border, Font, Side
from openpyxl.utils import column_index_from_string

KOK = Path(__file__).resolve().parent.parent
KLASOR = KOK / "sablon" / "excel"
VARSAYILAN = ("ornek_taseron", "ornek_idari", "ornek_sade")
INCE = Side(style="thin", color="888888")
KUTU = Border(left=INCE, right=INCE, top=INCE, bottom=INCE)


def _sutunlar(tekrar):
    adlar = set(tekrar.get("sutunlar") or {})
    for b in tekrar.get("birlestir") or []:
        if b.get("sutun"):
            adlar.add(b["sutun"])
        if b.get("aralik"):
            adlar.update(b["aralik"].split(":"))
    return sorted(adlar, key=column_index_from_string)


def _yaz(ws, hucre, metin, kalin=True):
    if ws[hucre].value is None:
        ws[hucre] = metin
        ws[hucre].font = Font(name="Calibri", size=10, bold=kalin)


def _sayfa(ws, spec):
    t = spec.get("tanima") or {}
    if t.get("hucre"):
        _yaz(ws, t["hucre"], t["metin"])
    for adres in (spec.get("hucreler") or {}):
        ws[adres].font = Font(name="Calibri", size=10)
    satir = 1
    for tek in spec.get("tekrarlar") or []:
        bas, bit = tek["bas"], tek.get("bit") or tek["bas"]
        if tek.get("bas_capa"):
            c = tek["bas_capa"]
            _yaz(ws, f"{c['sutun']}{bas - c.get('ofset', 1)}", c["metin"])
        for r in range(bas, bit + 1):
            for s in _sutunlar(tek):
                ws[f"{s}{r}"].border = KUTU
                ws[f"{s}{r}"].font = Font(name="Calibri", size=10)
        satir = max(satir, bit + 1)
        if tek.get("son"):
            _yaz(ws, f"{tek['son']['sutun']}{satir}", tek["son"]["metin"])
        else:  # bölge ile toplam çapası arasında not satırı (dolu bölge taşarsa motor satır ekler)
            _yaz(ws, f"B{satir}", "NOT:")
        satir += 1
    if t.get("sutun") and not t.get("hucre"):  # tanıma çapa ile (sütunda metin aranır)
        _yaz(ws, f"{t['sutun']}{satir}", t["metin"])
    for c in spec.get("capalar") or []:
        mevcut = [r for r in range(1, satir + 1) if ws[f"{c['sutun']}{r}"].value == c["metin"]]
        if not mevcut:
            _yaz(ws, f"{c['sutun']}{satir}", c["metin"])
            satir += 1
    ws.print_area = f"A1:{openpyxl.utils.get_column_letter(max(ws.max_column, 8))}{max(ws.max_row, satir)}"


def uret(ad, hedef_klasor=KLASOR):
    e = json.loads((KLASOR / f"{ad}.json").read_text(encoding="utf-8"))
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for spec in e["sayfalar"]:
        _sayfa(wb.create_sheet(spec.get("kopya") or spec["sayfa"]), spec)
    wb.properties.creator = wb.properties.lastModifiedBy = "Hakediş İstasyonu"
    wb.properties.title = f"{e.get('ad', ad)} (örnek boş şablon)"
    hedef = Path(hedef_klasor) / e["sablon"]
    hedef.parent.mkdir(parents=True, exist_ok=True)
    wb.save(hedef)
    return hedef


if __name__ == "__main__":
    for ad in sys.argv[1:] or VARSAYILAN:
        print(uret(ad))
