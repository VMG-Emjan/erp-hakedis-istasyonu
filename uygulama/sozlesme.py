"""Sözleşme yardımcıları (H2): kalem birim fiyatı (bileşenli, oranlı bileşen dahil), sözleşme bedeli, kullanım / silme engeli.

Bileşen: {"anahtar", "para", "bf"} ya da oranlı {"anahtar", "para", "oran", "taban": [anahtar, …]} — oranlı bileşenin fiyatı
aynı para birimindeki taban bileşenlerin toplamı × oran (ör. Müşteri C: GG + kâr = (malzeme + işçilik) × %15; iç notlar).
Tutar satırda kuruşa yuvarlanır (bicim.yuvarla); birim fiyat yuvarlanmaz (Örnek Yapı belgelerinde 4+ ondalık var)."""
from decimal import Decimal

from . import bicim, db


def _D(x):
    return Decimal(str(x)) if x not in (None, "") else Decimal(0)


def kalem_bf(kalem):
    """Para birimi başına birim fiyat: {"TL": Decimal, "EUR": Decimal}.
    `bf_yuvarla: 2` (Müşteri C sözleşmesi, H11): her bileşen (oranlı GG-kâr dahil; oran yuvarlanmamış tabandan) kuruşa yuvarlanıp toplanır —
    bileşenler ayrı ayrı yuvarlanıp toplanır (düz yuvarlama bir kuruş farklı verebilir)."""
    n = kalem.get("bf_yuvarla")
    bilesenler = kalem.get("bilesenler") or []
    duz = {}
    for b in bilesenler:
        if b.get("oran") is None:
            duz[(b.get("anahtar"), b.get("para"))] = _D(b.get("bf"))
    bf = {}
    for b in bilesenler:
        p = b.get("para")
        if b.get("oran") is not None:
            taban = b.get("taban") or [a for (a, pp) in duz if pp == p]
            deger = sum((v for (a, pp), v in duz.items() if pp == p and a in taban), Decimal(0)) * _D(b["oran"])
        else:
            deger = _D(b.get("bf"))
        if n is not None:
            deger = bicim.yuvarla(deger, int(n))
        bf[p] = bf.get(p, Decimal(0)) + deger
    return bf


ANALIZ_BLOKLARI = {"malzeme": "MALZEME VE NAKLİYE", "iscilik": "İŞÇİLİK", "ekipman": "EKİPMAN"}


def analiz(kalem):
    """Kalemin birim fiyat analizi (isteğe bağlı `analiz` listesi): satır tutarı = miktar × BF (yuvarlanmaz), blok ve para toplamları,
    bileşenlerden gelen BF ile fark. Satır: {blok, tanim, birim, miktar | kisi × gun (× saat), bf, para}.
    ör. YBF: malzeme 6 × 10,00 + 4 × 5,00 = 80,00 €; işçilik (2 × 3 + 2 × 2) × 1.000 = 10.000 ₺."""
    satirlar, bloklar, paralar = [], {}, {}
    for i, a in enumerate(kalem.get("analiz") or []):
        if a.get("miktar") not in (None, ""):
            mik = _D(a["miktar"])
        else:
            mik = Decimal(1)
            for c in ("kisi", "gun", "saat"):
                if a.get(c) not in (None, ""):
                    mik *= _D(a[c])
        p = a.get("para") or "TL"
        tutar = mik * _D(a.get("bf"))  # birim fiyat analizi yuvarlanmaz (BF yuvarlanmaz; gösterimde kuruş)
        satirlar.append({**a, "sira": i + 1, "miktar": mik, "bf": _D(a.get("bf")), "para": p, "tutar": tutar})
        b = bloklar.setdefault(a.get("blok") or "malzeme", {})
        b[p] = b.get(p, Decimal(0)) + tutar
        paralar[p] = paralar.get(p, Decimal(0)) + tutar
    bf = kalem_bf(kalem)
    fark = {p: bf.get(p, Decimal(0)) - paralar.get(p, Decimal(0)) for p in set(bf) | set(paralar) if satirlar}
    return {"satirlar": satirlar, "bloklar": bloklar, "toplam": paralar, "bf": bf, "fark": {p: v for p, v in fark.items() if v}}


def bedel_hesapla(kalemler):
    """Sözleşme bedeli, para birimi başına (grup sözleşme + yardımcı iş — ör. keşifte usta / işçi / vinç bedele dahil;
    YBF / zeyilname / tutanak sonradan eklenir, bedele girmez; satır = yuvarla(BF × sözleşme miktarı))."""
    t = {}
    for k in kalemler or []:
        if k.get("grup") not in ("sozlesme", "yardimci") or not k.get("sozlesme_miktari"):
            continue
        for p, bf in kalem_bf(k).items():
            t[p] = t.get(p, Decimal(0)) + bicim.yuvarla(bf * _D(k["sozlesme_miktari"]))
    return {p: float(v) for p, v in t.items()}


def bedel(sozlesme):
    """Sözleşme bedeli: anahtar teslim / götürü sözleşmede `bedel_elle` (ör. 100.000 $ + KDV), yoksa kalemlerden türetilir."""
    if sozlesme.get("bedel_elle"):
        return {p: float(v) for p, v in sozlesme["bedel_elle"].items() if v not in (None, "")}
    return bedel_hesapla(sozlesme.get("kalemler"))


def onizleme(sozlesme):
    """Kaydedilmemiş taslak için sunucu tarafı türetilmiş değerler (arayüz tutar hesaplamaz)."""
    kalemler = sozlesme.get("kalemler") or []
    return {"bedel": bedel(sozlesme), "kalem_bedeli": bedel_hesapla(kalemler),
            "kalem_bf": {k.get("uid"): {p: float(v) for p, v in kalem_bf(k).items()} for k in kalemler},
            "kalem_tutar": {k.get("uid"): {p: float(bicim.yuvarla(v * _D(k.get("sozlesme_miktari")))) for p, v in kalem_bf(k).items()}
                            for k in kalemler}}


def kalem_kullanimi(sozlesme_id, eslemesiz=False):
    """Kalem uid → nerede kullanıldığı (hakediş satırı, metraj, puantaj, alt sözleşme eşlemesi). R10: bağlı taşeronun aynası olan kalem
    idari kalemi yalnız taşeronda KULLANILMIŞSA tutar (kullanılmamış ayna idari pozu silinince birlikte kalkar)."""
    k = {}

    def ekle(uid, neden):
        k.setdefault(uid, []).append(neden)
    for h in db.liste("hakedisler"):
        if h.get("sozlesme_id") == sozlesme_id:
            for r in h.get("satirlar") or []:
                if h.get("akis") == "aylik" and not r.get("bu_ay"):
                    continue  # R7: aylık kayıtta yalnız bu ay miktarı girilmiş satır kullanımdır (eski taslaktan kalan talep sayılmaz)
                ekle(r.get("kalem_uid"), f"{h.get('no')} nolu hakediş")
    for m in db.liste("metrajlar"):
        if m.get("sozlesme_id") == sozlesme_id and m.get("satirlar"):
            ekle(m.get("kalem_uid"), "metraj")
    for p in db.liste("puantajlar"):
        if p.get("sozlesme_id") == sozlesme_id:
            for r in p.get("satirlar") or []:
                ekle(r.get("kalem_uid"), f"{p.get('ay')} puantajı")
    if eslemesiz:
        return k
    for s in db.liste("sozlesmeler"):
        alt = None
        for kal in s.get("kalemler") or []:
            for e in kal.get("esleme") or []:
                if e.get("sozlesme_id") == sozlesme_id:
                    if kal.get("bagli"):
                        alt = kalem_kullanimi(s["id"], eslemesiz=True) if alt is None else alt
                        if kal.get("uid") not in alt:
                            continue
                    ekle(e.get("kalem_uid"), f"{s.get('no') or 'alt sözleşme'} eşlemesi")
    return k


# ---------------------------------------------------------------- R10: idariye bağlı taşeron (karar 2026-10-01)
BAGLI_ALANLAR = ("poz_no", "tanim", "birim", "grup", "fiyat_tipi", "sozlesme_miktari", "ilk_miktar", "kapsam_gecmisi", "kapsam_kaynagi", "ortak_poz")


def bagli_mi(s):
    """Aylık akışta idariye bağlı taşeron (onay akışı sözleşmeleri — demo zincirleri, altın testler — eski eşleme düzeninde kalır)."""
    return (s or {}).get("yon") == "taseron" and bool((s or {}).get("ust_sozlesme_id")) and (s or {}).get("akis") == "aylik"


def bagli_esitle(t, idari, kullanim=None):
    """Bağlı taşeronun kalemlerini idariyle eşitler (saf): idarinin HER pozu taşeronda bir “ayna” kalem (poz no, tanım, birim, grup, sözleşme
    miktarı, kapsam geçmişi idariden; `esleme` idari kalemine; `bagli: True`); taşeronun birim fiyatı (`bilesenler`) KORUNUR, yeni aynada 0
    TL (şema sayı ister; arayüz “fiyat girin” der). İdaride karşılığı olmayan taşeron kalemi kullanılmışsa `idaride_yok` işaretiyle kalır, kullanılmamışsa çıkar. Miktar / hakediş
    eşitlenmez (karar: her sözleşme kendi ölçüsü; toplam Proje Takibi'nde)."""
    import uuid
    kullanim = kullanim if kullanim is not None else (kalem_kullanimi(t["id"], eslemesiz=True) if t.get("id") else {})
    eslenen, digerleri = {}, []
    for k in t.get("kalemler") or []:
        e = next((e for e in k.get("esleme") or [] if e.get("sozlesme_id") == idari["id"]), None)
        if e and e.get("kalem_uid") not in eslenen:
            eslenen[e["kalem_uid"]] = k
        else:
            digerleri.append(k)
    yeni, ayna = [], {}
    for ik in idari.get("kalemler") or []:
        tk = eslenen.pop(ik["uid"], None) or {"uid": uuid.uuid4().hex[:10], "bilesenler": [{"anahtar": "toplam", "para": "TL", "bf": 0}]}
        ortak = {a: ik.get(a) for a in BAGLI_ALANLAR if ik.get(a) is not None}
        k = {a: v for a, v in tk.items() if a not in ("idaride_yok", "onceki_poz_uid", "kapsam_gecmisi", "kapsam_kaynagi", "ortak_poz")}
        k.update(ortak)
        k.update({"esleme": [{"sozlesme_id": idari["id"], "kalem_uid": ik["uid"], "oran": 1}], "bagli": True})
        ayna[ik["uid"]] = k["uid"]
        yeni.append((ik, k))
    sonuc = []
    for ik, k in yeni:
        if ik.get("onceki_poz_uid") in ayna:
            k["onceki_poz_uid"] = ayna[ik["onceki_poz_uid"]]
        sonuc.append(k)
    for k in list(eslenen.values()) + digerleri:  # idaride karşılığı yok
        if k.get("uid") in kullanim:
            sonuc.append({**{a: v for a, v in k.items() if a != "bagli"}, "idaride_yok": True})
    return {**t, "kalemler": sonuc}


def bag_kaldir(t):
    """Üst sözleşmesi boşaltılan taşeron bağımsızdır: kalemler kalır, elle düzenlenir (ayna işaretleri silinir)."""
    return {**t, "kalemler": [{a: v for a, v in k.items() if a not in ("bagli", "idaride_yok")} for k in t.get("kalemler") or []]}


def bagli_taseronlari_esitle(idari_id):
    """İdari kaydedildikten / yeni fiyatlı poz açıldıktan sonra ona bağlı taşeronları eşitler ve yazar. Dönüş: değişen sayı."""
    idari = db.getir("sozlesmeler", idari_id)
    if not idari or idari.get("yon") != "idari" or idari.get("akis") != "aylik":
        return 0
    n = 0
    for t in db.liste("sozlesmeler"):
        if bagli_mi(t) and t.get("ust_sozlesme_id") == idari_id:
            t2 = bagli_esitle(t, idari)
            t2["bedel"] = bedel(t2)
            if t2 != t:
                db.kaydet("sozlesmeler", t2)
                n += 1
    return n


def bagli_gecisi():
    """Göç 7 (idempotent): üst sözleşmesi olan her taşeron idariyle eşitlenir (eşlenmiş kalemin fiyatı korunur, eksik idari pozu fiyatsız
    eklenir); hakediş / metraj dokunulmaz → tutarlar aynı. Dönüş: değişen sayı."""
    n = 0
    for s in db.liste("sozlesmeler"):
        if s.get("yon") == "idari":
            n += bagli_taseronlari_esitle(s["id"])
    return n


def kaldirilan_kalem_engeli(eski, yeni):
    """PUT'ta çıkarılan kalem kullanılıyorsa hata metni (409)."""
    kalan = {k.get("uid") for k in yeni.get("kalemler") or []}
    kullanim = kalem_kullanimi(eski["id"])
    engel = [f"{k.get('poz_no')} ({', '.join(sorted(set(kullanim[k['uid']])))})" for k in eski.get("kalemler") or []
             if k.get("uid") not in kalan and k.get("uid") in kullanim]
    return f"Kullanılan kalem silinemez: {'; '.join(engel)}" if engel else None


def silme_engeli(tablo, id_):
    """Kayıt başka kayıtlarca kullanılıyorsa hata metni (409; arayüz pasif yapmayı önerir)."""
    def bagli(t, alan, deger=id_):
        return [r for r in db.liste(t) if r.get(alan) == deger]
    nedenler = []
    if tablo == "projeler":
        nedenler += [f"sözleşme {s.get('no') or s['id']}" for s in bagli("sozlesmeler", "proje_id")]
    elif tablo == "taraflar":
        nedenler += [f"sözleşme {s.get('no') or s['id']}" for s in bagli("sozlesmeler", "karsi_taraf_id")]
        nedenler += [f"kural seti {k.get('ad')}" for k in bagli("kural_setleri", "taraf_id")]
        nedenler += ["ödeme kaydı"] if bagli("odemeler", "taraf_id") else []
    elif tablo == "sozlesmeler":
        for t, ad in (("hakedisler", "hakediş"), ("metrajlar", "metraj"), ("faturalar", "fatura"), ("teminatlar", "teminat"),
                      ("avanslar", "avans"), ("degisiklikler", "zeyilname / YBF"), ("donemler", "dönem")):
            if bagli(t, "sozlesme_id"):
                nedenler.append(ad)
        nedenler += [f"alt sözleşme {s.get('no') or s['id']}" for s in bagli("sozlesmeler", "ust_sozlesme_id")]
    elif tablo == "hakedisler":
        h = db.getir("hakedisler", id_) or {}
        if h.get("durum") in ("onayli", "faturalandi", "odendi"):
            nedenler.append(f"{h.get('no')} nolu hakediş onaylı (onay kaydı ve saklı hesap)")
        if any(x.get("sozlesme_id") == h.get("sozlesme_id") and (x.get("no") or 0) > (h.get("no") or 0) for x in db.liste("hakedisler")):
            nedenler.append("sonraki hakediş var")
    elif tablo == "kural_setleri":
        k = db.getir("kural_setleri", id_) or {}
        if k.get("kademe") == "sablon":
            nedenler += [f"sözleşme {s.get('no') or s['id']}" for s in db.liste("sozlesmeler") if s.get("form") == k.get("form")]
        elif k.get("kademe") == "isveren":
            nedenler += [f"sözleşme {s.get('no') or s['id']}" for s in db.liste("sozlesmeler")
                         if s.get("karsi_taraf_id") == k.get("taraf_id") and s.get("yon") == "idari"]
    if not nedenler:
        return None
    return f"Kullanılıyor: {', '.join(nedenler[:6])}{' …' if len(nedenler) > 6 else ''}. Silmek yerine pasif yapın."


def benzersizlik_hatasi(tablo, veri, id_=None):
    """Proje kodu tekil; taraf kodu türü içinde tekil (409)."""
    if tablo == "projeler" and veri.get("kod"):
        if any(p.get("kod") == veri["kod"] and p["id"] != id_ for p in db.liste("projeler")):
            return f"{veri['kod']} proje kodu zaten var"
    if tablo == "taraflar" and veri.get("kod"):
        if any(t.get("kod") == veri["kod"] and t.get("tur") == veri.get("tur") and t["id"] != id_ for t in db.liste("taraflar")):
            return f"{veri['kod']} kodlu {veri.get('tur')} zaten var"
    return None


# ====================================================================== R2: aylık akış — fiyat kilidi, kapsam geçmişi
def _bilesen_imzasi(k):
    return sorted((b.get("anahtar"), b.get("para"), str(b.get("bf")), str(b.get("oran")), tuple(b.get("taban") or [])) for b in k.get("bilesenler") or [])


def fiyat_kilitli_kalemler(sozlesme_id):
    """Fiyatı kilitli kalemler: bir hakedişe miktarıyla girmiş olanlar (R7: metraj üretimi fiyatı kilitlemez)."""
    return {u for u, nedenler in kalem_kullanimi(sozlesme_id).items() if any("hakediş" in n for n in nedenler)}


def fiyat_degisim_engeli(eski, yeni):
    """Aylık sözleşmede hakedişe girmiş pozun fiyatı / parası değişemez (geçmiş tutar yeniden fiyatlanmaz) → “Yeni fiyatlı poz” (409)."""
    if (yeni.get("akis") or eski.get("akis")) != "aylik":
        return None
    kullanim = fiyat_kilitli_kalemler(eski["id"])
    esk = {k.get("uid"): k for k in eski.get("kalemler") or []}
    engel = [k.get("poz_no") for k in yeni.get("kalemler") or []
             if k.get("uid") in esk and k.get("uid") in kullanim and _bilesen_imzasi(k) != _bilesen_imzasi(esk[k["uid"]])]
    return (f"Hakedişe girmiş pozun birim fiyatı değiştirilemez: {', '.join(map(str, engel))} — “Yeni fiyatlı poz” ile kalan miktarı "
            "yeni fiyata aktarın (geçmiş imalat eski fiyatında kalır)") if engel else None


def kapsam_izle(eski, yeni, ay=None, aciklama=""):
    """Sözleşme PUT/POST'unda kalem kapsamını izler: kullanılmamış kalemde `ilk_miktar` = güncel miktar (kurulum sürüyor);
    kullanılan kalemde miktar değişirse `kapsam_gecmisi`'ne {tarih, ay, eski, yeni, neden: elle} eklenir (ilk değer saklı kalır);
    sözleşme kullanımdayken eklenen kalem `ilk_miktar` 0 (`kapsam_kaynagi: ek`) — başlangıç bütçesine girmez."""
    from datetime import date
    kullanim = kalem_kullanimi(eski["id"]) if eski and eski.get("id") else {}
    kullanimda = bool(kullanim)
    esk = {k.get("uid"): k for k in (eski or {}).get("kalemler") or []}
    bugun = date.today().isoformat()
    kalemler = []
    for k in yeni.get("kalemler") or []:
        k = dict(k)
        e = esk.get(k.get("uid"))
        if k.get("uid") not in kullanim:
            if e is None and kullanimda and k.get("ilk_miktar") is None:
                k.update(ilk_miktar=0, kapsam_kaynagi="ek")
            elif not k.get("kapsam_gecmisi") and k.get("kapsam_kaynagi") not in ("ek", "aktarim"):
                k["ilk_miktar"] = k.get("sozlesme_miktari")
                k.setdefault("kapsam_kaynagi", "ilk")
        elif e is not None and _D(e.get("sozlesme_miktari")) != _D(k.get("sozlesme_miktari")):
            k["ilk_miktar"] = e.get("ilk_miktar", e.get("sozlesme_miktari"))
            k["kapsam_gecmisi"] = list(e.get("kapsam_gecmisi") or []) + [
                {"tarih": bugun, "ay": ay or bugun[:7], "eski": e.get("sozlesme_miktari"), "yeni": k.get("sozlesme_miktari"),
                 "neden": "elle", "aciklama": aciklama}]
        kalemler.append(k)
    return {**yeni, "kalemler": kalemler}
