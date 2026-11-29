"""H3 — Teklif İstasyonu'ndan başlangıç verisi (kullanıcı S4: “Orası tamamlanmadı ama başlangıç verisi olarak alabilirsin”).

- Liste: Teklif DB'si YALNIZ `sqlite3 …?mode=ro` ile açılır (Teklif sunucusu açıkken de güvenli). Teklif kodu import edilmez.
- Fiyat: Teklif'te birim fiyat saklanmaz (bileşen / reçete / kur ile hesaplanır) → DB `_calisma/`'ya kopyalanır, Teklif'in kendi
  kodu ayrı süreçte o kopya üzerinde çalışır (`araclar/teklif_oku.py`), kopya silinir. Taslak teklif de alınır, uyarılı (plan kararı).
- Aktarım yeni sözleşme açar (biçim: teklif onayı); yeniden aktarım yok — değişiklik `fark` ile gösterilir, üzerine yazılmaz.
- Bileşen eşlemesi: malzeme → malzeme, montaj → işçilik, vinç → ekipman, anahtar teslim → toplam.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from . import ayar, bicim, db, sema, sozlesme

ANAHTAR = {"malzeme": "malzeme", "montaj": "iscilik", "vinc": "ekipman", "anahtar": "toplam"}
OKUYUCU = ayar.KOK / "araclar" / "teklif_oku.py"


def _ro():
    yol = Path(ayar.TEKLIF_DB)
    if not yol.exists():
        raise ValueError(f"Teklif İstasyonu veritabanı bulunamadı: {yol}")
    b = sqlite3.connect(yol.resolve().as_uri() + "?mode=ro", uri=True)
    b.row_factory = sqlite3.Row
    return b


def _teklif_no(t, profil):
    """Teklif numarası (Teklif'teki `numara.teklif_no` ile aynı kural; kodu import edilmediği için burada)."""
    seri = next((s for s in profil.get("seriler", []) if s["kod"] == t.get("seri")), None)
    try:
        no = numara_bicimle(seri["desen"] if seri else "{sira}", t.get("sira") or 0, t.get("numara_tarihi") or t.get("tarih"))
    except (ValueError, KeyError, TypeError):
        no = str(t.get("sira") or t["id"])
    return no + (f".R{t['revizyon']}" if t.get("revizyon") else "")


def numara_bicimle(desen, sira, tarih):
    tarih = date.fromisoformat(str(tarih)[:10]) if tarih else date.today()
    return desen.format(sira=int(sira), yy=f"{tarih.year % 100:02d}", mm=f"{tarih.month:02d}", yyyy=tarih.year)


def aktarilanlar():
    """teklif_id → Hakediş sözleşmesi."""
    return {s["teklif_kaynak"]["teklif_id"]: s for s in db.liste("sozlesmeler") if (s.get("teklif_kaynak") or {}).get("teklif_id")}


def liste():
    b = _ro()
    try:
        s = b.execute("SELECT veri FROM ayarlar WHERE anahtar='profil'").fetchone()
        profil = json.loads(s["veri"]) if s else {}
        teklifler = [{**json.loads(r["veri"]), "id": r["id"]} for r in b.execute("SELECT id, veri FROM teklifler ORDER BY id")]
    finally:
        b.close()
    aktarilan = aktarilanlar()
    return [{"id": t["id"], "no": _teklif_no(t, profil), "durum": t.get("durum"), "firma": t.get("firma"), "firma_kisa": t.get("firma_kisa"),
             "proje": t.get("proje"), "konu": t.get("konu"), "tarih": t.get("tarih"), "para_birimi": t.get("para_birimi"),
             "kalem_sayisi": len(t.get("kalemler") or []),
             "aktarilan_sozlesme": ({"id": aktarilan[t["id"]]["id"], "no": aktarilan[t["id"]].get("no")} if t["id"] in aktarilan else None)}
            for t in reversed(teklifler)]


def hesapla(idler=None):
    """Teklif'in kendi koduyla (ayrı süreç, DB kopyası) teklif + kalem fiyatları. Dönüş: [teklif JSON]."""
    kaynak = Path(ayar.TEKLIF_DB)
    if not kaynak.exists():
        raise ValueError(f"Teklif İstasyonu veritabanı bulunamadı: {kaynak}")
    kok = Path(ayar.TEKLIF_KOK)
    if not (kok / "uygulama" / "belge.py").exists():
        raise ValueError(f"Teklif İstasyonu kodu bulunamadı: {kok}")
    calisma = ayar.KOK / "_calisma"
    calisma.mkdir(exist_ok=True)
    kopya = calisma / f"teklif_kopya_{os.getpid()}.db"
    shutil.copy2(kaynak, kopya)  # kaynak yalnız okunur
    try:
        ortam = {**os.environ, "TEKLIF_DB": str(kopya), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        r = subprocess.run([sys.executable, "-X", "utf8", str(OKUYUCU), str(kok), json.dumps(list(idler or []))], cwd=str(kok),
                           env=ortam, capture_output=True, timeout=180)
    finally:
        kopya.unlink(missing_ok=True)
    if r.returncode != 0:
        satirlar = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ValueError("Teklif okunamadı" + (f": {satirlar[-1]}" if satirlar else ""))
    return json.loads(r.stdout.decode("utf-8"))


def _D(x):
    return Decimal(str(x)) if x not in (None, "") else None


def kalemleri_cevir(tj):
    """Teklif kalemleri → Hakediş sözleşme kalemleri (+ uyarılar)."""
    kalemler, uyarilar = [], []
    for i, k in enumerate(tj.get("kalemler") or []):
        bil = [{"anahtar": ANAHTAR.get(a, "toplam"), "para": k["para"], "bf": float(v)} for a, v in (k.get("bilesenler") or {}).items() if v is not None]
        if len(bil) < len(k.get("bilesenler") or {}):
            uyarilar.append(f"{k.get('poz')}: fiyatı olmayan bileşen alınmadı")
        if not bil:
            bil = [{"anahtar": "toplam", "para": k["para"], "bf": 0.0}]
        birim = k.get("birim") if k.get("birim") in ayar.BIRIMLER else "AD"
        miktar = _D(k.get("miktar"))
        kalemler.append({"uid": f"tk-{k['uid']}", "poz_no": k.get("kod") or k.get("poz") or f"1.{i + 1}",
                         "tanim": k.get("kisa_ad") or k.get("baslik") or "", "birim": birim,
                         "sozlesme_miktari": float(miktar) if miktar is not None else 0,
                         "fiyat_tipi": "goturu" if birim == "GÖTÜRÜ" else "birim", "grup": "sozlesme", "bilesenler": bil,
                         "teklif_kalem_uid": k["uid"], "teklif_poz": k.get("poz")})
    return kalemler, uyarilar


def sozlesme_taslagi(tj, proje_id, karsi_taraf_id):
    kalemler, uyarilar = kalemleri_cevir(tj)
    if tj.get("durum") != "verildi":
        uyarilar.insert(0, "Taslak tekliften alındı: fiyatlar teklif verilince değişebilir")
    paralar = sorted({b["para"] for k in kalemler for b in k["bilesenler"]}, key=lambda p: ayar.PARA_BIRIMLERI.index(p) if p in ayar.PARA_BIRIMLERI else 9)
    s = {"proje_id": proje_id, "yon": "idari", "karsi_taraf_id": karsi_taraf_id, "form": "TEKLIF_ONAY", "fiyat_tipi": "BIRIM_FIYAT",
         "no": tj.get("no") or "", "tarih": str(tj.get("tarih") or date.today())[:10], "durum": "taslak", "para_birimleri": paralar or ["TL"],
         "kalemler": kalemler, "kural_ezme": {}, "kesinti_ezme": [], "zorunlu_belgeler": [],
         "teklif_kaynak": {"teklif_id": tj["id"], "no": tj.get("no"), "durum": tj.get("durum"), "revizyon": tj.get("revizyon"),
                           "alinma": date.today().isoformat(), "uyarilar": uyarilar,
                           "teklif_tutar": teklif_toplami(tj)}}
    s["bedel"] = sozlesme.bedel_hesapla(kalemler)
    return s


def teklif_toplami(tj):
    """Teklif'in kendi kalem tutarlarının para birimi başına toplamı (karşılaştırma için)."""
    t = {}
    for k in tj.get("kalemler") or []:
        if k.get("tutar") is not None:
            t[k["para"]] = t.get(k["para"], Decimal(0)) + Decimal(k["tutar"])
    return {p: float(v) for p, v in t.items()}


def eslesen_isveren(tj):
    """Teklifteki firmaya benzeyen işveren tarafları (kısa ad / unvan içeriyor)."""
    anahtarlar = [bicim.kucuk(x).strip() for x in (tj.get("firma_kisa"), tj.get("firma")) if x]
    cikti = []
    for t in db.liste("taraflar"):
        if t.get("tur") != "isveren" or t.get("aktif") is False:
            continue
        adlar = [bicim.kucuk(x) for x in (t.get("kisa"), t.get("unvan"), t.get("kod")) if x]
        if any(a and (a in ad or ad in a) for a in anahtarlar for ad in adlar if len(ad) >= 3):
            cikti.append(t["id"])
    return cikti


def aktar(teklif_id, proje_id=None, yeni_proje=None, karsi_taraf_id=None, yeni_taraf=None):
    onceki = aktarilanlar().get(teklif_id)
    if onceki:
        raise FileExistsError(f"Bu teklif zaten aktarıldı: sözleşme {onceki.get('no') or onceki['id']} — değişiklikleri “Teklifle karşılaştır” gösterir")
    tj = next(iter(hesapla([teklif_id])), None)
    if not tj:
        raise ValueError("Teklif bulunamadı")
    if tj.get("hata"):
        raise ValueError(f"Teklif hesaplanamadı: {tj['hata']}")
    eski, db.KAYNAK = db.KAYNAK, "teklif_aktar"
    try:
        if not proje_id:
            p = {"durum": "aktif", **(yeni_proje or {})}
            p["kod"] = bicim.buyuk((p.get("kod") or "").strip())
            h = sema.dogrula("projeler", p) or ([f"{p['kod']} proje kodu zaten var"] if sozlesme.benzersizlik_hatasi("projeler", p) else [])
            if h:
                raise ValueError("Proje: " + "; ".join(h))
            proje_id = db.kaydet("projeler", p)["id"]
        if not karsi_taraf_id:
            t = {"tur": "isveren", "aktif": True, "kod": "", "unvan": tj.get("firma") or "", "kisa": tj.get("firma_kisa") or "", **(yeni_taraf or {})}
            h = sema.dogrula("taraflar", t) or ([sozlesme.benzersizlik_hatasi("taraflar", t)] if sozlesme.benzersizlik_hatasi("taraflar", t) else [])
            if h:
                raise ValueError("İşveren: " + "; ".join(h))
            karsi_taraf_id = db.kaydet("taraflar", t)["id"]
        s = sozlesme_taslagi(tj, proje_id, karsi_taraf_id)
        h = sema.dogrula("sozlesmeler", s)
        if h:
            raise ValueError("Sözleşme: " + "; ".join(h))
        return db.kaydet("sozlesmeler", s)
    finally:
        db.KAYNAK = eski


def fark(s):
    """Aktarılmış sözleşme ↔ teklifin bugünkü hali (üzerine yazmaz): yeni / çıkan / değişen kalemler, toplamlar."""
    tid = (s.get("teklif_kaynak") or {}).get("teklif_id")
    if not tid:
        raise ValueError("Bu sözleşme tekliften aktarılmadı")
    tj = next(iter(hesapla([tid])), None)
    if not tj:
        raise ValueError("Teklif artık yok (Teklif İstasyonu'nda silinmiş olabilir)")
    teklif_k = {k["teklif_kalem_uid"]: k for k in kalemleri_cevir(tj)[0]}
    soz_k = {k.get("teklif_kalem_uid"): k for k in s.get("kalemler") or [] if k.get("teklif_kalem_uid")}
    degisen = []
    for uid in set(teklif_k) & set(soz_k):
        a, b = soz_k[uid], teklif_k[uid]
        farklar = {}
        if (a.get("sozlesme_miktari") or 0) != (b.get("sozlesme_miktari") or 0):
            farklar["miktar"] = [a.get("sozlesme_miktari"), b.get("sozlesme_miktari")]
        bfa = {p: float(v) for p, v in sozlesme.kalem_bf(a).items()}
        bfb = {p: float(v) for p, v in sozlesme.kalem_bf(b).items()}
        if bfa != bfb:
            farklar["birim_fiyat"] = [bfa, bfb]
        if farklar:
            degisen.append({"poz_no": a.get("poz_no"), "tanim": a.get("tanim"), "farklar": farklar})
    return {"teklif": {"no": tj.get("no"), "durum": tj.get("durum"), "revizyon": tj.get("revizyon")},
            "yeni": [teklif_k[u] for u in teklif_k if u not in soz_k],
            "cikan": [{"poz_no": soz_k[u].get("poz_no"), "tanim": soz_k[u].get("tanim")} for u in soz_k if u not in teklif_k],
            "degisen": degisen, "sozlesme_bedel": sozlesme.bedel_hesapla(s.get("kalemler")),
            "teklif_bedel": sozlesme.bedel_hesapla(list(teklif_k.values()))}
