"""Teklif İstasyonu'nun KENDİ kodu ve veritabanı KOPYASI üzerinde çalışan okuyucu (ayrı süreç; Hakediş bunu import etmez).
Çağıran: `uygulama/teklif_aktar.hesapla` → python araclar/teklif_oku.py <Teklif kökü> <[id…] JSON>, ortam TEKLIF_DB=<kopya>.
Çıktı (stdout, JSON): teklif başına kimlik + kalemler (bileşen fiyatları Teklif'in `kalem_fiyatlari` ile, tutar Teklif'in kalem hesabı).
İki uygulamanın paket adı da `uygulama` — bu betik yalnız Teklif kökünü sys.path'e koyar; Hakediş kodu burada yüklenmez."""
import json
import sys

kok, istenen = sys.argv[1], json.loads(sys.argv[2] if len(sys.argv) > 2 else "[]")
sys.path.insert(0, kok)

from uygulama import belge, db, numara  # noqa: E402  (Teklif İstasyonu)
from uygulama.bicim import D, yuvarla  # noqa: E402


def _s(x):
    return None if x is None else str(x)


profil = db.ayar_getir("profil", {})
cikti = []
for t in db.liste("teklifler"):
    if istenen and t["id"] not in istenen:
        continue
    kut = belge.Kutuphane()
    try:
        b, uyarilar = belge.olustur(t, profil, kut)
    except Exception as e:  # noqa: BLE001
        cikti.append({"id": t["id"], "hata": f"{type(e).__name__}: {e}"})
        continue
    kalemler = []
    for i, k in enumerate(t.get("kalemler") or []):
        uid = k.get("uid") or f"k{i}"
        fiyatlar, kpb = belge.kalem_fiyatlari(k, t, kut)
        kh = b["kalem_hesap"].get(uid, {})
        miktar = D(k.get("miktar"))
        degerler = {a: s.deger for a, s in fiyatlar.items()}
        toplam_bf = sum(degerler.values(), D(0)) if degerler and all(v is not None for v in degerler.values()) else None
        kalemler.append({"uid": uid, "poz": kh.get("poz"), "kod": k.get("kod"), "kisa_ad": kh.get("kisa_ad"), "baslik": kh.get("baslik"),
                         "birim": k.get("birim"), "miktar": _s(miktar), "para": kpb,
                         "bilesenler": {a: _s(v) for a, v in degerler.items()},
                         "tutar": _s(yuvarla(toplam_bf * miktar)) if (toplam_bf is not None and miktar is not None) else None})
    cikti.append({"id": t["id"], "no": numara.teklif_no(t, profil), "durum": t.get("durum"), "revizyon": t.get("revizyon") or 0,
                  "firma": t.get("firma"), "firma_kisa": t.get("firma_kisa"), "proje": t.get("proje"), "konu": t.get("konu"),
                  "tarih": t.get("tarih"), "para_birimi": t.get("para_birimi"),
                  "hatalar": [u["mesaj"] for u in uyarilar if u.get("seviye") == "hata"], "kalemler": kalemler})
sys.stdout.write(json.dumps(cikti, ensure_ascii=False))
