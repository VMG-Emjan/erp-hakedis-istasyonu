"""R6 — Sade hakediş çıktı ailesi (idari + taşeron, aylık akış): referans `Desktop\\ORNEK 1 NOLU HAKEDIS.xlsx` → temiz değer şablonu
`sablon/excel/ornek_sade.xlsx`. Tekrar çalıştırılabilir; referans YALNIZ OKUNUR (openpyxl belleğe alır, kaynağa yazılmaz).

Alınan: KAPAK (`HAKEDİŞ İŞVEREN`), İCMAL (`İMALAT İCMALİ`, iki para sütun grubu yan yana: G/J/O–Q ve H/K/R–T), METRAJ (`1.1`:
AÇIKLAMALAR · BENZER · ADET · BOYU · ENİ · YÜK · AZI · ÇOĞU, G7 “Nakli yekün”, Ara toplam, Toplam = nakli + çoğu − azı).
Atılan: gizli `metrajlar (2)` ve `DEMİR` (başka projeden), `1.2`–`1.10` (motor poz başına kopyalar), 58 çöp tanımlı ad, TÜM formüller
(referansta `R = O × J` hatası, `R19` boş, KDV %20 / tevkifat 4/10 / teminat %5 / avans %25 formüle gömülü), örnek miktarlar, firma /
iş adları, oran yazan etiketler (“12 x %20”, “(4/10)”, “%05”, “% 25”). Tutarlar `hakedis.hesapla()` ağacından yazılır (tek hesap noktası).
    python -X utf8 araclar/sade_hazirla.py [referans.xlsx]
"""
import sys
from pathlib import Path

import openpyxl

KOK = Path(__file__).resolve().parent.parent
REFERANS = Path.home() / "Desktop" / "ORNEK 1 NOLU HAKEDIS.xlsx"
HEDEF = KOK / "sablon" / "excel" / "ornek_sade.xlsx"
sys.path.insert(0, str(KOK / "araclar"))
from r6_hazirla import coz, temizle  # noqa: E402


def _formulleri_sil(ws):
    for satir in ws.iter_rows():
        for c in satir:
            if type(c).__name__ != "MergedCell" and isinstance(c.value, str) and c.value.startswith("="):
                c.value = None


def hazirla(kaynak=REFERANS, hedef=HEDEF):
    wb = openpyxl.load_workbook(kaynak)
    for ad in list(wb.defined_names.keys()):
        del wb.defined_names[ad]
    wb._external_links = []
    for ws in wb.worksheets:
        for ad in list(getattr(ws, "defined_names", {}).keys()):
            del ws.defined_names[ad]
    for ad in ["metrajlar (2)", "DEMİR"] + [f"1.{i}" for i in range(2, 11)]:
        if ad in wb.sheetnames:
            del wb[ad]
    k, i, m = wb["HAKEDİŞ İŞVEREN"], wb["İMALAT İCMALİ"], wb["1.1"]
    k.title, i.title, m.title = "KAPAK", "İCMAL", "METRAJ"
    for ws in (k, i, m):
        _formulleri_sil(ws)
        ws.sheet_state = "visible"

    # KAPAK: kimlik değerleri (E1–E10) ve hesap bölgesi (14–35) bağlamdan; birleşik hücreler çözülür (motor grupları yeniden birleştirir)
    temizle(k, "E1:H10", "B14:H35", "B37")
    for r in list(k.merged_cells.ranges):
        if 14 <= r.min_row <= 35:
            k.unmerge_cells(str(r))
    k["G12"] = "TUTAR"
    k["H12"] = "TUTAR"
    k["G13"] = None
    k["H13"] = None
    for a in ("K38", "K39", "K40", "K41", "K42"):
        k[a] = None

    # İCMAL: kimlik (E3–E7), para başlıkları (G/H, J/K, O–Q, R–T) ve satırlar (11–20) bağlamdan
    temizle(i, "E3:E7", "T3", "B11:T20", "B21")
    for a in ("G8", "H8", "J8", "K8", "O8", "P8", "Q8", "R8", "S8", "T8"):
        i[a] = None
    for r in list(i.merged_cells.ranges):
        if 11 <= r.min_row <= 20:
            i.unmerge_cells(str(r))
    i["B21"] = "NOT:"

    # METRAJ: başlık değerleri, örnek ölçüler (8–32) ve yazdırma dışı I sütunu
    temizle(m, "A1", "A2", "H1:H3", "D4", "D5", "H7", "A8:I32", "G33:H34")
    for r in list(m.merged_cells.ranges):
        if 8 <= r.min_row <= 32:
            m.unmerge_cells(str(r))
    m.print_area = "A1:H38"

    wb.properties.creator = wb.properties.lastModifiedBy = "Hakediş İstasyonu"
    wb.properties.title = "Örnek Yapı sade hakediş (aylık)"
    wb.active = 0
    hedef.parent.mkdir(parents=True, exist_ok=True)
    wb.save(hedef)
    return hedef


if __name__ == "__main__":
    print(hazirla(Path(sys.argv[1]) if len(sys.argv) > 1 else REFERANS))
