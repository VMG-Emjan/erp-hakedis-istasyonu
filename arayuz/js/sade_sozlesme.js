/* R3 Sade sözleşme ekranı (video düzeni): seçili projenin sözleşmeleri · 4 özet kart · sekmeler Poz Listesi | Hakedişler | Sözleşme Koşulları.
   Poz: tek birim fiyat ya da malzeme + işçilik, her bileşene para birimi; tutar / bedel / gerçekleşme / oranlar SUNUCUDAN
   (/api/sozlesme/onizle, /kartlar, /oranlar). Ölçüsü girilmiş pozun fiyatı kilitli → “Yeni fiyatlı poz”. Oran değişikliği geçerlilik ayıyla.
   Onay akışındaki (eski) sözleşme burada salt okunur; ayrıntılı düzenleyici Gelişmiş → Sözleşme (ayrıntılı). */

const FIYAT_MODU = { tek: "Tek birim fiyat", mi: "Malzeme + işçilik", gelismis: "Ayrıntılı (Gelişmiş)" };
const TEVKIFAT_SECENEK = [[0, "Yok"], ...[2, 3, 4, 5, 7, 9, 10].map((n) => [n / 10, `${n}/10`])];

function sadeSozlesme(proje_id, yon = "idari") {
  return { proje_id, yon, akis: "aylik", karsi_taraf_id: null, form: yon === "taseron" ? "TASERON_MONTAJ" : "ALT_YUKLENICI", fiyat_tipi: "BIRIM_FIYAT",
           no: "", tarih: new Date().toISOString().slice(0, 10), durum: "taslak", kalemler: [], kural_ezme: {}, kesinti_ezme: [], zorunlu_belgeler: [] };
}
function fiyatModu(k) {
  const b = k.bilesenler || [];
  if (b.some((x) => x.oran !== undefined)) return "gelismis";
  if (b.length === 1) return "tek";
  if (b.length === 2 && b.map((x) => x.anahtar).sort().join() === "iscilik,malzeme") return "mi";
  return "gelismis";
}

B.SadeSozlesmeEkrani = {
  components: { DemoRozet, SayiGirdi: B.SayiGirdi, Modal: B.Modal, OzetKart: B.OzetKart, Ilerleme: B.Ilerleme, Sekmeler: B.Sekmeler },
  setup() {
    const taslak = ref(null), on = ref(null), kart = ref(null), oran = ref(null), aylar = ref([]), avanslar = ref([]);
    const sekme = ref("poz"), ara = ref("");
    const kayit = computed(() => Depo.sozlesmeler.find((s) => s.id === Depo.secim.sozlesme_id) || null);
    const degisti = computed(() => !!taslak.value && JSON.stringify(taslak.value) !== JSON.stringify(kayit.value || null));
    kirliKaydi("sozlesme", () => degisti.value);
    const gecmis = gecmisKullan(taslak);
    const S = computed(() => Depo.sabitler || {});
    const taraf = (id) => Depo.taraflar.find((t) => t.id === id) || {};
    const proje = computed(() => Depo.projeler.find((p) => p.id === Depo.secim.proje_id) || null);
    const liste = computed(() => Depo.sozlesmeler.filter((s) => (!Depo.secim.proje_id || s.proje_id === Depo.secim.proje_id)
      && (!ara.value || iceriyor(`${s.no} ${taraf(s.karsi_taraf_id).unvan} ${taraf(s.karsi_taraf_id).kisa}`, ara.value)))
      .sort((a, b) => (a.yon === b.yon ? 0 : a.yon === "idari" ? -1 : 1) || String(a.no).localeCompare(String(b.no))));
    const agac = computed(() => sozlesmeAgaci(liste.value));  // R10: idari → bağlı taşeronları; bağımsız taşeronlar ayrı
    // R10: aylık akışta idariye bağlı taşeron — pozlar idariden (poz no, tanım, birim, miktar kilitli), yalnız birim fiyat girilir
    const bagli = computed(() => !!taslak.value && taslak.value.yon === "taseron" && !!taslak.value.ust_sozlesme_id && taslak.value.akis === "aylik");
    const bagliKayitli = computed(() => bagli.value && !!kayit.value && kayit.value.ust_sozlesme_id === taslak.value.ust_sozlesme_id);
    const ayna = (k) => bagli.value && !!k.bagli;
    // R11: karşı taraf elle (yoksa yeni işveren / taşeron tarafı açılır)
    async function karsiTarafDegis(e) {
      const ad = e.target.value.trim();
      if (ad === tarafAdi(taslak.value.karsi_taraf_id)) return;
      try { taslak.value.karsi_taraf_id = await tarafBul(taslak.value.yon === "taseron" ? "taseron" : "isveren", ad); }
      catch (x) { bildir(x.message, "hata"); e.target.value = tarafAdi(taslak.value.karsi_taraf_id); }
    }
    // R11: ortak poz (aynı poz birden çok sözleşmede, kaynak bölünerek) — paylar miktar oranından
    const ortakPaylar = (k) => {
      if (!k.ortak_poz || !taslak.value) return [];
      const l = [];
      for (const s of Depo.sozlesmeler) {
        if (s.proje_id !== taslak.value.proje_id || s.yon !== taslak.value.yon || (s.yon === "taseron" && s.ust_sozlesme_id)) continue;
        const kalemler = s.id === taslak.value.id ? taslak.value.kalemler : s.kalemler || [];
        for (const x of kalemler) if (x.ortak_poz === k.ortak_poz) l.push({ no: s.no || "(bu sözleşme)", m: Number(x.sozlesme_miktari) || 0, bu: s.id === taslak.value.id });
      }
      const top = l.reduce((a, x) => a + x.m, 0);
      return l.map((x) => ({ ...x, pay: top ? (x.m / top) * 100 : 0 }));
    };
    // R11: Pozu aktar (başka sözleşmenin pozundan pay; kaynak bölünür)
    const pa = ref(null);
    const aktarKaynaklari = computed(() => !taslak.value ? [] : Depo.sozlesmeler.filter((s) => s.proje_id === taslak.value.proje_id && s.id !== taslak.value.id
      && s.yon === taslak.value.yon && s.akis === "aylik" && !(s.yon === "taseron" && s.ust_sozlesme_id) && (s.kalemler || []).length));
    function aktarAc() {
      if (degisti.value) { bildir("Önce değişiklikleri kaydedin", "uyari"); return; }
      const k = aktarKaynaklari.value[0];
      pa.value = { kaynak_id: k ? k.id : null, kaynak_uid: null, oneri: null, pay: 15, miktar: null, ay: buAy(), aciklama: "", bilesenler: [] };
    }
    const paKaynak = computed(() => pa.value && Depo.sozlesmeler.find((s) => s.id === pa.value.kaynak_id));
    async function aktarPozSec() {
      const v = pa.value; v.oneri = null;
      const k = ((paKaynak.value || {}).kalemler || []).find((x) => x.uid === v.kaynak_uid);
      if (!k) return;
      v.bilesenler = kopya(k.bilesenler || []);
      try { v.oneri = await API.get(`/api/sozlesme/${v.kaynak_id}/yeni-fiyatli-poz/${k.uid}`); aktarPayDegis(); } catch (e) { bildir(e.message, "hata"); }
    }
    function aktarPayDegis() { const v = pa.value; if (v.oneri && v.pay !== null) v.miktar = Math.round(Number(v.oneri.guncel) * v.pay / 100 * 1000) / 1000; }
    function aktarMiktarDegis() { const v = pa.value; if (v.oneri && Number(v.oneri.guncel)) v.pay = Math.round(v.miktar / Number(v.oneri.guncel) * 100 * 100) / 100; }
    async function aktarKaydet() {
      const v = pa.value;
      try {
        await API.post(`/api/sozlesme/${taslak.value.id}/poz-aktar`, { kaynak_sozlesme_id: v.kaynak_id, kaynak_uid: v.kaynak_uid, miktar: v.miktar,
                                                                          ay: v.ay, aciklama: v.aciklama, bilesenler: v.bilesenler });
        pa.value = null; await depoYukle("sozlesmeler"); taslak.value = kopya(Depo.sozlesmeler.find((s) => s.id === Depo.secim.sozlesme_id)); gecmis.sifirla(); yukleEk();
        bildir("Poz aktarıldı — kaynak sözleşmenin miktarı aktarılan kadar azaldı", "basari", 6000);
      } catch (e) { bildir(e.message, "hata", 8000); }
    }
    const salt = computed(() => !!taslak.value && taslak.value.id && taslak.value.akis !== "aylik");
    const karsiTaraflar = computed(() => Depo.taraflar.filter((t) => t.tur === (taslak.value && taslak.value.yon === "taseron" ? "taseron" : "isveren") && t.aktif !== false));
    const ustAdaylar = computed(() => Depo.sozlesmeler.filter((s) => s.yon === "idari" && taslak.value && s.proje_id === taslak.value.proje_id && s.id !== taslak.value.id));
    const ust = computed(() => taslak.value && Depo.sozlesmeler.find((s) => s.id === taslak.value.ust_sozlesme_id));
    const pozDurum = (uid) => ((kart.value && kart.value.pozlar) || []).find((p) => p.uid === uid);
    const kullanildi = (k) => !!(on.value && on.value.kullanim && on.value.kullanim[k.uid]);
    const kilitli = (k) => !!(on.value && (on.value.fiyat_kilitli || []).includes(k.uid));  // R7: yalnız hakedişe girmiş poz (üretim kilitlemez)

    async function yukleEk() {
      const id = taslak.value && taslak.value.id;
      kart.value = oran.value = null; aylar.value = []; avanslar.value = [];
      if (!id) return;
      try {
        [kart.value, oran.value] = await Promise.all([API.get(`/api/sozlesme/${id}/kartlar`), API.get(`/api/sozlesme/${id}/oranlar`).catch((e) => ({ hata: e.message }))]);
        avanslar.value = (await API.get("/api/kayit/avanslar")).filter((a) => a.sozlesme_id === id).sort((a, b) => String(a.tarih).localeCompare(b.tarih));
        if (taslak.value.akis === "aylik") aylar.value = (await API.get(`/api/aylik/${id}`)).aylar;
      } catch (e) { bildir(e.message, "hata"); }
    }
    function sec(s) {
      if (degisti.value && !confirm("Kaydedilmemiş değişiklikler kaybolacak. Devam?")) return;
      Depo.secim.sozlesme_id = s ? s.id : null;
      taslak.value = s ? kopya(s) : null; on.value = null; gecmis.sifirla(); yukleEk();
    }
    function yeni(yon) {
      if (!Depo.secim.proje_id) { bildir("Önce soldaki menüden proje seçin", "uyari"); return; }
      if (degisti.value && !confirm("Kaydedilmemiş değişiklikler kaybolacak. Devam?")) return;
      Depo.secim.sozlesme_id = null; taslak.value = sadeSozlesme(Depo.secim.proje_id, yon); sekme.value = "kosul"; gecmis.sifirla(); yukleEk();
    }
    const onizle = debounce(async () => {
      if (!taslak.value) return;
      try { on.value = await API.post("/api/sozlesme/onizle", taslak.value); } catch (e) { on.value = { hata: e.message }; }
    }, 350);
    watch(taslak, onizle, { deep: true });
    watch(() => Depo.secim.proje_id, () => { if (taslak.value && taslak.value.proje_id !== Depo.secim.proje_id && !degisti.value) sec(liste.value[0] || null); });

    // kaydet (kullanılmış pozda miktar değiştiyse geçerlilik ayı + açıklama sorulur → kapsam geçmişi)
    const kapsamSor = ref(null);
    function kapsamDegisenler() {
      const eski = Object.fromEntries(((kayit.value || {}).kalemler || []).map((k) => [k.uid, k]));
      return taslak.value.kalemler.filter((k) => kullanildi(k) && eski[k.uid] && Number(eski[k.uid].sozlesme_miktari) !== Number(k.sozlesme_miktari));
    }
    async function kaydet(onayli = false) {
      const t = { ...taslak.value };
      if (!onayli && t.id && kapsamDegisenler().length) { kapsamSor.value = { ay: buAy(), aciklama: "" }; return; }
      if (kapsamSor.value) { t._kapsam_ayi = kapsamSor.value.ay; t._kapsam_aciklama = kapsamSor.value.aciklama; kapsamSor.value = null; }
      try {
        const r = t.id ? await API.put(`/api/kayit/sozlesmeler/${t.id}`, t) : await API.post("/api/kayit/sozlesmeler", t);
        await depoYukle("sozlesmeler");
        Depo.secim.sozlesme_id = r.id; taslak.value = kopya(Depo.sozlesmeler.find((s) => s.id === r.id)); gecmis.sifirla(); yukleEk();
        bildir("Sözleşme kaydedildi", "basari");
      } catch (e) { bildir(e.message, "hata", 9000); }
    }
    async function sil() {
      const t = taslak.value; if (!t.id || !confirm(`${t.no || "Sözleşme"} silinsin mi?`)) return;
      try { await API.sil(`/api/kayit/sozlesmeler/${t.id}`); await depoYukle("sozlesmeler"); taslak.value = null; Depo.secim.sozlesme_id = null; bildir("Silindi", "basari"); }
      catch (e) { if (e.durum === 409 && confirm(e.message + "\n\nPasif yapılsın mı?")) { t.aktif = false; await kaydet(true); } else if (e.durum !== 409) bildir(e.message, "hata"); }
    }

    // pozlar
    const varsayilanPara = () => (taslak.value.yon === "taseron" ? "TL" : (kayit.value && Object.keys(kayit.value.bedel || {})[0]) || "TL");
    function pozEkle() {
      taslak.value.kalemler.push({ uid: uidUret(), poz_no: "", tanim: "", birim: "M2", sozlesme_miktari: null, fiyat_tipi: "birim", grup: "sozlesme",
                                   bilesenler: [{ anahtar: "toplam", para: varsayilanPara(), bf: null }] });
    }
    function modDegis(k, mod) {
      const b = k.bilesenler || [];
      if (mod === "tek") k.bilesenler = [{ anahtar: "toplam", para: (b[0] || {}).para || varsayilanPara(), bf: (b[0] || {}).bf ?? null }];
      if (mod === "mi") k.bilesenler = [{ anahtar: "malzeme", para: (b.find((x) => x.anahtar === "malzeme") || b[0] || {}).para || "EUR", bf: null },
                                        { anahtar: "iscilik", para: (b.find((x) => x.anahtar === "iscilik") || {}).para || "TL", bf: null }];
    }
    function pozSil(i) {
      const k = taslak.value.kalemler[i];
      if (kullanildi(k)) { bildir(`${k.poz_no} kullanılıyor (${[...new Set(on.value.kullanim[k.uid])].join(", ")}); silinemez`, "hata", 6000); return; }
      taslak.value.kalemler.splice(i, 1);
    }
    const eslemeUid = (k) => ((k.esleme || [])[0] || {}).kalem_uid || "";
    function eslemeSec(k, uid) { k.esleme = uid ? [{ sozlesme_id: taslak.value.ust_sozlesme_id, kalem_uid: uid, oran: 1 }] : []; }

    // yeni fiyatlı poz
    const yf = ref(null);
    async function yeniFiyatAc(k) {
      if (degisti.value) { bildir("Önce değişiklikleri kaydedin", "uyari"); return; }
      try {
        const o = await API.get(`/api/sozlesme/${taslak.value.id}/yeni-fiyatli-poz/${k.uid}`);
        yf.value = { kalem: k, oneri: o, aktarilan: Number(o.kalan), poz_no: `${k.poz_no}-Y`, tanim: k.tanim, ay: buAy(), aciklama: "",
                     bilesenler: k.bilesenler.map((b) => ({ anahtar: b.anahtar, para: b.para, bf: null })) };
      } catch (e) { bildir(e.message, "hata"); }
    }
    async function yeniFiyatKaydet() {
      const v = yf.value;
      try {
        await API.post(`/api/sozlesme/${taslak.value.id}/yeni-fiyatli-poz`, { eski_uid: v.kalem.uid, aktarilan: v.aktarilan, ay: v.ay, aciklama: v.aciklama,
                                                                            yeni: { poz_no: v.poz_no, tanim: v.tanim, bilesenler: v.bilesenler } });
        yf.value = null; await depoYukle("sozlesmeler"); taslak.value = kopya(Depo.sozlesmeler.find((s) => s.id === Depo.secim.sozlesme_id)); gecmis.sifirla(); yukleEk();
        bildir("Yeni fiyatlı poz açıldı; kalan kapsam aktarıldı", "basari");
      } catch (e) { bildir(e.message, "hata", 8000); }
    }

    // oranlar (geçerlilik ayıyla)
    const od = ref(null);
    const yuzde = (x) => (x === null || x === undefined || x === "" ? null : Number(x) * 100);
    function oranAc() {
      const o = oran.value || {};
      od.value = { ay: "", kdv: yuzde(o.kdv), kdv_konumu: o.kdv_konumu || "brut", tevkifat: o.tevkifat === null || o.tevkifat === undefined ? 0 : Number(o.tevkifat),
                   nakit_teminat: yuzde((o.nakit_teminat || {}).oran) ?? 0, kesin_teminat: yuzde((o.kesin_teminat || {}).oran) ?? 0, avans: yuzde(o.avans),
                   diger: (o.diger || []).filter((d) => d.tip === "yuzde").map((d) => ({ kod: d.kod, ad: d.ad, oran: yuzde(d.oran), ozel: d.ozel, sil: false })),
                   ekler: [], aciklama: "" };
    }
    async function oranKaydet() {
      const v = od.value, b = (x) => (x === null || x === undefined ? null : x / 100);
      try {
        oran.value = await API.put(`/api/sozlesme/${taslak.value.id}/oranlar`, { ay: v.ay || null, aciklama: v.aciklama,
          alanlar: { kdv: b(v.kdv), kdv_konumu: v.kdv_konumu, tevkifat: v.tevkifat, nakit_teminat: b(v.nakit_teminat) ?? 0, kesin_teminat: b(v.kesin_teminat) ?? 0,
                     avans: b(v.avans) ?? 0, diger: Object.fromEntries(v.diger.map((d) => [d.kod, { ad: d.ad, oran: d.sil ? 0 : b(d.oran) ?? 0 }])),
                     ekler: v.ekler.filter((e) => (e.ad || "").trim() || e.oran).map((e) => ({ ad: e.ad, oran: b(e.oran) })) } });
        od.value = null; await depoYukle("sozlesmeler"); taslak.value = kopya(Depo.sozlesmeler.find((s) => s.id === Depo.secim.sozlesme_id)); gecmis.sifirla(); yukleEk();
        bildir(v.ay ? `${ayAdi(v.ay)} ve sonrası için oranlar güncellendi` : "Sözleşme oranları güncellendi", "basari");
      } catch (e) { bildir(e.message, "hata", 8000); }
    }
    const yeniAvans = ref(null);
    async function avansKaydet() {
      try { await API.post("/api/kayit/avanslar", { ...yeniAvans.value, sozlesme_id: taslak.value.id }); yeniAvans.value = null; yukleEk(); bildir("Avans eklendi", "basari"); }
      catch (e) { bildir(e.message, "hata", 7000); }
    }
    async function avansSil(a) { if (!confirm("Avans kaydı silinsin mi?")) return; try { await API.sil(`/api/kayit/avanslar/${a.id}`); yukleEk(); } catch (e) { bildir(e.message, "hata"); } }

    function hakedisAc(a) { Object.assign(Depo.secim, { sozlesme_id: taslak.value.id, ay: a.ay }); location.hash = "#/hakedisler"; }
    onMounted(() => { sec(kayit.value && (!Depo.secim.proje_id || kayit.value.proje_id === Depo.secim.proje_id) ? kayit.value : liste.value[0] || null); });
    const yuzdeMetin = (x) => (x === null || x === undefined ? "—" : `%${sayiBicim(Number(x) * 100, Number(x) * 100 % 1 ? 2 : 0)}`);
    const tevMetin = (x) => (x === null || x === undefined || Number(x) === 0 ? "Yok" : `${sayiBicim(Number(x) * 10, 0)}/10`);
    const toplam = computed(() => paralar(on.value && on.value.bedel));
    const teminatAlt = computed(() => {
      const o = oran.value || {}, l = [];
      if (o.kesin_teminat && Number(o.kesin_teminat.oran)) l.push("kesin " + yuzdeMetin(o.kesin_teminat.oran));
      if (o.nakit_teminat && Number(o.nakit_teminat.oran)) l.push("nakit " + yuzdeMetin(o.nakit_teminat.oran));
      return l.length ? l.join(" + ") : "teminat kesintisi yok";
    });
    return { Depo, S, taslak, on, kart, oran, aylar, avanslar, sekme, ara, degisti, gecmis, taraf, proje, liste, agac, bagli, bagliKayitli, ayna, salt, karsiTaraflar, ustAdaylar, ust,
             tarafAdi, karsiTarafDegis, ortakPaylar, pa, aktarKaynaklari, aktarAc, paKaynak, aktarPozSec, aktarPayDegis, aktarMiktarDegis, aktarKaydet,
             pozDurum, kullanildi, kilitli, sec, yeni, kaydet, sil, kapsamSor, pozEkle, modDegis, pozSil, eslemeUid, eslemeSec, fiyatModu, FIYAT_MODU,
             yf, yeniFiyatAc, yeniFiyatKaydet, od, oranAc, oranKaydet, yeniAvans, avansKaydet, avansSil, TEVKIFAT_SECENEK,
             yuzdeMetin, tevMetin, toplam, teminatAlt, hakedisAc, paralar, paraYaz, sayiBicim, ayAdi, ETIKET, buAy };
  },
  template: `<div class="ust"><h1>Sözleşmeler</h1><span class="kucuk" v-if="proje">{{ proje.kod }} · {{ proje.ad }}</span><span class="bosluk"></span>
      <template v-if="taslak && !salt"><span class="kucuk" v-if="degisti">● kaydedilmedi</span>
        <button class="btn" :disabled="!gecmis.durum.geri" @click="gecmis.geriAl" title="Geri al (Ctrl+Z)">↶</button>
        <button class="btn" :disabled="!gecmis.durum.ileri" @click="gecmis.yinele" title="Yinele">↷</button>
        <button class="btn tehlike" v-if="taslak.id" @click="sil"><Ikon ad="sil"/></button>
        <button class="btn birincil" :disabled="!degisti" @click="kaydet()">Kaydet</button></template></div>
    <div class="kutuphane">
      <div class="kayitlar">
        <div class="ara"><input v-model="ara" placeholder="Ara: no, taraf"><div class="satir">
          <button class="btn birincil" @click="yeni('idari')">+ İdari</button><button class="btn" @click="yeni('taseron')">+ Taşeron</button></div></div>
        <div v-if="!Depo.secim.proje_id" class="bos">Soldaki menüden proje seçin.</div>
        <ul>
          <template v-for="g in agac.idari" :key="g.s.id">
            <li :class="{secili: g.s.id === Depo.secim.sozlesme_id}" :style="g.s.aktif===false ? 'opacity:.5' : ''" @click="sec(g.s)">
              <div><b>{{ taraf(g.s.karsi_taraf_id).kisa || taraf(g.s.karsi_taraf_id).unvan || '—' }}</b> <DemoRozet :k="g.s"/>
                <span v-if="g.s.akis !== 'aylik'" class="rozet taslak" title="Onay akışı (Gelişmiş)">onay akışı</span></div>
              <div class="k">İdari · {{ g.s.no || '(numarasız)' }} · {{ paralar(g.s.bedel) }}</div></li>
            <li v-for="t in g.taseronlar" :key="t.id" class="alt-soz" :class="{secili: t.id === Depo.secim.sozlesme_id}" :style="t.aktif===false ? 'opacity:.5' : ''" @click="sec(t)">
              <div>↳ {{ taraf(t.karsi_taraf_id).kisa || taraf(t.karsi_taraf_id).unvan || '—' }} <DemoRozet :k="t"/></div>
              <div class="k">Bağlı taşeron · {{ t.no || '(numarasız)' }} · {{ paralar(t.bedel) }}</div></li>
          </template>
          <li class="grup" v-if="agac.bagimsiz.length">Bağımsız taşeronlar</li>
          <li v-for="t in agac.bagimsiz" :key="t.id" :class="{secili: t.id === Depo.secim.sozlesme_id}" :style="t.aktif===false ? 'opacity:.5' : ''" @click="sec(t)">
            <div>{{ taraf(t.karsi_taraf_id).kisa || taraf(t.karsi_taraf_id).unvan || '—' }} <DemoRozet :k="t"/>
              <span v-if="t.akis !== 'aylik'" class="rozet taslak" title="Onay akışı (Gelişmiş)">onay akışı</span></div>
            <div class="k">Taşeron · {{ t.no || '(numarasız)' }} · {{ paralar(t.bedel) }}</div></li>
        </ul>
      </div>
      <div class="form-panel" v-if="taslak">
        <div class="satir" style="margin-bottom:8px; align-items:baseline">
          <h2 style="margin:0; font-size:18px">{{ taslak.no || 'Yeni sözleşme' }}</h2>
          <span class="rozet" :class="taslak.yon === 'idari' ? 'verildi' : 'uyari'">{{ ETIKET.yon[taslak.yon] }}</span>
          <span class="kucuk">{{ taraf(taslak.karsi_taraf_id).unvan || 'karşı taraf seçilmedi' }}</span>
          <span class="bosluk" style="flex:1"></span><a class="kucuk" href="#/gelismis/sozlesme">Ayrıntılı düzenleyici (Gelişmiş) →</a></div>
        <div v-if="salt" class="rozet uyari" style="white-space:normal; margin-bottom:8px">Bu sözleşme eski <b>onay akışında</b> (gönder → işveren dönüşü → onay); burada salt okunur.
          Düzenleme ve hakedişleri: <a href="#/gelismis/sozlesme">Gelişmiş → Sözleşme</a> · <a href="#/gelismis/hakedis">Gelişmiş → Onay akışı hakedişleri</a>.</div>
        <div v-if="on && on.hatalar && on.hatalar.length && !salt" class="rozet uyari" style="white-space:normal; margin-bottom:8px">Kaydetmeden önce: {{ on.hatalar.join(' · ') }}</div>

        <div class="kartlar" v-if="kart">
          <OzetKart baslik="Sözleşme bedeli" :deger="paralar(kart.bedel)" :alt="kart.poz_sayisi + ' poz' + (JSON.stringify(kart.ilk_bedel) !== JSON.stringify(kart.bedel) ? ' · başlangıç ' + paralar(kart.ilk_bedel) : '')"/>
          <OzetKart baslik="Hakedişe giren" :deger="paralar(kart.gerceklesen, '0')" alt="KDV hariç birikmiş · yüzdeler Proje Takibi'nde" tur="iyi"/>
          <OzetKart baslik="Mahsup edilmemiş avans" :deger="paralar(Object.fromEntries(Object.entries(kart.avans).map(([p, a]) => [p, a.kalan])), '0')"
                    :alt="'toplam avans ' + paralar(Object.fromEntries(Object.entries(kart.avans).map(([p, a]) => [p, a.verilen])), '0')" tur="uyari"/>
          <OzetKart baslik="Kesilen teminat" :deger="paralar(Object.fromEntries(Object.entries(kart.avans).map(([p, a]) => [p, a.teminat])), '0')"
                    :alt="teminatAlt"/>
        </div>
        <Sekmeler v-model="sekme" :sekmeler="[{ad: 'poz', etiket: 'Birim Fiyat (Poz) Listesi', sayi: taslak.kalemler.length}, {ad: 'hakedis', etiket: 'Hakedişler', sayi: aylar.length}, {ad: 'kosul', etiket: 'Sözleşme Koşulları'}]"/>

        <!-- POZ LİSTESİ -->
        <div v-if="sekme === 'poz'" class="panel">
          <div v-if="bagli" class="rozet verildi" style="white-space:normal; margin-bottom:8px; display:block">
            <Ikon ad="baglanti"/> Bu taşeron <b>{{ ust ? (ust.no || 'idari sözleşme') : 'idari sözleşme' }}</b> sözleşmesine bağlı: poz no, imalat, birim ve miktar idariden gelir ve
            idaride değişince burada da değişir. Burada yalnız taşeronun <b>birim fiyatını</b> girin. Metraj ve hakediş miktarı yine bu sözleşmede ayrı girilir.
            <span v-if="!bagliKayitli"> — <b>Kaydedince</b> idarinin pozları gelir.</span></div>
          <div class="satir" style="margin-bottom:6px"><b>Birim Fiyat Listesi</b><span class="kucuk">Hakediş satırları bu pozlara bağlanır; hakedişe girmiş pozun fiyatı değişmez (<Ikon ad="kilit"/> → yeni fiyatlı poz).</span>
            <span class="bosluk" style="flex:1"></span><span class="kucuk">Toplam <b>{{ toplam }}</b></span>
            <button class="btn kucuk" v-if="!salt && !bagli && taslak.id && taslak.akis === 'aylik'" :disabled="!aktarKaynaklari.length" @click="aktarAc"
              :title="aktarKaynaklari.length ? 'Aynı projede aynı yöndeki başka sözleşmenin pozundan pay al (kaynak bölünür)' : 'Aktarılacak pozu olan başka sözleşme yok'">⇄ Pozu aktar</button>
            <button class="btn kucuk" v-if="!salt && !bagli" @click="pozEkle">+ Poz ekle</button></div>
          <table class="metraj poz-tablosu"><thead><tr><th>Poz no</th><th>İmalatın cinsi</th><th>Birim</th><th class="s">Miktar</th><th>Birim fiyat</th><th class="s">Tutar</th>
            <th></th></tr></thead>
            <tbody><tr v-for="(k, i) in taslak.kalemler" :key="k.uid">
              <td class="poz-no"><input v-model="k.poz_no" :disabled="salt || ayna(k)"></td>
              <td class="poz-adi-hucre"><textarea class="poz-adi" v-model="k.tanim" rows="2" style="width:100%" :disabled="salt || ayna(k)"></textarea><div class="kucuk" v-if="k.onceki_poz_uid">↳ yeni fiyatlı poz ({{ (taslak.kalemler.find(x => x.uid === k.onceki_poz_uid) || {}).poz_no }})</div>
                <div class="kucuk" v-if="ayna(k) && !Number((k.bilesenler[0] || {}).bf)" style="color:var(--turuncu)">⚠ taşeron birim fiyatı girilmedi</div>
                <div class="rozet uyari" v-if="k.idaride_yok">idaride artık yok (hakedişte kullanıldığı için kaldı)</div>
                <div class="kucuk ortak-poz" v-if="ortakPaylar(k).length > 1">⇄ ortak poz: <span v-for="x in ortakPaylar(k)" :key="x.no" :style="x.bu ? 'font-weight:600' : ''">{{ x.no }} %{{ sayiBicim(x.pay, 1) }} </span></div></td>
              <td class="birim-hucre"><select v-model="k.birim" :disabled="salt || ayna(k)"><option v-for="b in S.birimler" :key="b">{{ b }}</option></select></td>
              <td class="miktar-hucre"><SayiGirdi v-model="k.sozlesme_miktari" :basamak="2" :disabled="salt || ayna(k)"/></td>
              <td class="bf-hucre"><select class="fiyat-modu" :value="fiyatModu(k)" @change="e => modDegis(k, e.target.value)" :disabled="salt || kilitli(k) || fiyatModu(k) === 'gelismis'" title="Fiyat türü">
                <option value="tek">{{ FIYAT_MODU.tek }}</option><option value="mi">{{ FIYAT_MODU.mi }}</option><option value="gelismis" disabled>{{ FIYAT_MODU.gelismis }}</option></select>
                <div v-for="(b, j) in k.bilesenler" :key="j" class="satir sikisik bilesen-satiri" style="margin-bottom:2px">
                <span class="kucuk" style="width:52px" v-if="k.bilesenler.length > 1">{{ b.anahtar === 'malzeme' ? 'Malzeme' : b.anahtar === 'iscilik' ? 'İşçilik' : b.anahtar }}</span>
                <span v-if="b.oran !== undefined" class="kucuk">%{{ sayiBicim(b.oran * 100, 2) }} taban</span>
                <SayiGirdi v-else class="bf-girdi" v-model="b.bf" :basamak="2" yer="BF" :disabled="salt || kilitli(k)"/>
                <select class="para-secim" v-model="b.para" :disabled="salt || kilitli(k)"><option v-for="pb in S.para_birimleri" :key="pb">{{ pb }}</option></select>
                <span v-if="kilitli(k) && j === 0" title="Hakedişe girdi: fiyat kilitli"><Ikon ad="kilit"/></span></div>
                <button class="btn kucuk yeni-fiyat" v-if="!salt && !bagli && kilitli(k) && taslak.akis === 'aylik'" @click="yeniFiyatAc(k)" title="Fiyat değişikliği: kalan miktarı yeni fiyatlı poza aktar">Yeni fiyat →</button></td>
              <td class="s kucuk">{{ on && on.kalem_tutar && on.kalem_tutar[k.uid] ? paralar(on.kalem_tutar[k.uid]) : '' }}</td>
              <td style="white-space:nowrap"><button class="btn kucuk hayalet" v-if="!salt && !ayna(k)" @click="pozSil(i)"><Ikon ad="sil"/></button></td>
            </tr></tbody></table>
          <div v-if="!taslak.kalemler.length" class="bos">{{ bagli ? (bagliKayitli ? 'Bağlı olduğu idari sözleşmede henüz poz yok — pozlar idari sözleşmeye girilince burada görünür.' : 'Sözleşmeyi kaydedince idarinin pozları gelir.') : 'Henüz poz yok. “+ Poz ekle” ile sözleşme pozlarını girin.' }}</div>
        </div>

        <!-- HAKEDİŞLER -->
        <div v-if="sekme === 'hakedis'" class="panel">
          <table class="tablo" v-if="aylar.length"><thead><tr><th>Ay</th><th>No</th><th class="s">İmalat (bu ay)</th><th class="s">Ödenecek (bu ay)</th><th></th></tr></thead>
            <tbody><tr v-for="a in aylar" :key="a.ay" class="tik" @click="hakedisAc(a)">
              <td>{{ ayAdi(a.ay) }}</td><td>{{ a.no }} Nolu</td><td class="s">{{ paralar(a.imalat) }}</td><td class="s">{{ paralar(a.odenecek) }}</td><td class="kucuk">aç →</td></tr></tbody></table>
          <div v-else class="bos">{{ taslak.akis === 'aylik' ? 'Henüz aylık hakediş yok — Metraj ekranında ölçü girildiğinde o ayın hakedişi kendiliğinden oluşur.' : 'Onay akışı hakedişleri: Gelişmiş → Onay akışı hakedişleri.' }}</div>
        </div>

        <!-- KOŞULLAR -->
        <div v-if="sekme === 'kosul'" class="iki-sutun">
          <div class="panel">
            <div class="satir"><h3 style="margin:0">Sözleşme Bilgileri</h3></div>
            <div class="izgara" style="margin-top:8px">
              <label class="alan"><span>Proje</span><select v-model="taslak.proje_id" :disabled="salt || !!taslak.id"><option v-for="p in Depo.projeler" :key="p.id" :value="p.id">{{ p.kod }} — {{ p.ad }}</option></select></label>
              <label class="alan"><span>Yön</span><select v-model="taslak.yon" :disabled="salt || !!taslak.id" @change="taslak.karsi_taraf_id = null; taslak.form = taslak.yon === 'taseron' ? 'TASERON_MONTAJ' : 'ALT_YUKLENICI'">
                <option value="idari">İdari (Örnek Yapı → işveren)</option><option value="taseron">Taşeron (Örnek Yapı → montaj ekibi)</option></select></label>
              <label class="alan"><span>{{ taslak.yon === 'taseron' ? 'Taşeron' : 'İşveren' }} <span class="kucuk">(yazın ya da seçin)</span></span>
                <input :value="tarafAdi(taslak.karsi_taraf_id)" list="karsi-taraf-listesi" :disabled="salt" placeholder="— yazın —"
                  @change="e => karsiTarafDegis(e)" @keydown.enter="e => e.target.blur()">
                <datalist id="karsi-taraf-listesi"><option v-for="t in karsiTaraflar" :key="t.id" :value="t.kisa || t.unvan">{{ t.kod }}</option></datalist></label>
              <label class="alan"><span>Sözleşme no</span><input v-model="taslak.no" :disabled="salt"></label>
              <label class="alan"><span>Sözleşme tarihi</span><input type="date" v-model="taslak.tarih" :disabled="salt"></label>
              <label class="alan"><span>İşe başlama</span><input type="date" v-model="taslak.ise_baslama" :disabled="salt"></label>
              <label class="alan"><span>Bitiş</span><input type="date" v-model="taslak.bitis" :disabled="salt"></label>
              <label class="alan" v-if="taslak.yon === 'taseron'"><span>Üst (idari) sözleşme <span class="kucuk">— boş = bağımsız taşeron</span></span><select v-model="taslak.ust_sozlesme_id" :disabled="salt"><option :value="null">— bağımsız —</option>
                <option v-for="s in ustAdaylar" :key="s.id" :value="s.id">{{ s.no }} · {{ taraf(s.karsi_taraf_id).kisa }}</option></select></label>
            </div>
            <label class="alan"><span>İşin kapsamı</span><textarea v-model="taslak.kapsam_metni" rows="2" :disabled="salt"></textarea></label>
            <label class="alan"><span>Ödeme koşulları</span><textarea v-model="taslak.odeme_plani" rows="2" :disabled="salt"></textarea></label>
          </div>
          <div class="panel">
            <div class="satir"><h3 style="margin:0">Kesinti ve Vergi Oranları</h3><span class="bosluk" style="flex:1"></span>
              <button class="btn kucuk" v-if="taslak.id && !salt" :disabled="degisti" @click="oranAc" :title="degisti ? 'Önce kaydedin' : ''">✎ Değiştir</button></div>
            <div v-if="!taslak.id" class="kucuk">Oranlar sözleşme kaydedilince girilir (varsayılanlar sözleşme biçiminden gelir).</div>
            <div v-else-if="oran && oran.hata" class="rozet uyari">{{ oran.hata }}</div>
            <table class="ozet-tablo" v-else-if="oran"><tbody>
              <tr><td>KDV oranı</td><td class="s">{{ yuzdeMetin(oran.kdv) }} <span class="kucuk">({{ oran.kdv_konumu === 'net' ? 'kesintiler sonrası' : 'brüt' }})</span></td></tr>
              <tr><td>KDV tevkifatı</td><td class="s">{{ tevMetin(oran.tevkifat) }}</td></tr>
              <tr><td>Kesin teminat kesintisi</td><td class="s">{{ oran.kesin_teminat ? yuzdeMetin(oran.kesin_teminat.oran) : 'Yok' }}</td></tr>
              <tr><td>Nakit teminat kesintisi</td><td class="s">{{ oran.nakit_teminat ? yuzdeMetin(oran.nakit_teminat.oran) : 'Yok' }}</td></tr>
              <tr v-for="d in oran.diger" :key="d.kod"><td>{{ d.ad }} <span v-if="d.ozel" class="rozet" title="Elle eklenen kesinti">ek</span></td><td class="s">{{ yuzdeMetin(d.oran) }}</td></tr>
              <tr><td>Avans mahsup oranı</td><td class="s">{{ oran.avans ? yuzdeMetin(oran.avans) : 'Yok' }}</td></tr>
              <template v-for="(a, p) in oran.avans_durumu" :key="p">
                <tr><td>Verilen avans ({{ p }})</td><td class="s">{{ paraYaz(Number(a.verilen), p) }}</td></tr>
                <tr><td>Mahsup edilen</td><td class="s">{{ paraYaz(Number(a.mahsup), p) }}</td></tr>
                <tr class="vurgu"><td>Kalan avans</td><td class="s">{{ paraYaz(Number(a.kalan), p) }}</td></tr></template>
            </tbody></table>
            <div v-if="oran && oran.donemler && oran.donemler.length" class="kucuk" style="margin-top:8px"><b>Oran değişiklikleri:</b>
              <div v-for="d in oran.donemler" :key="d.ay">{{ ayAdi(d.ay) }} ve sonrası — {{ d.aciklama || '' }} <span class="kucuk">({{ d.kayit_tarihi }})</span></div></div>
            <div v-if="taslak.id && !salt" style="margin-top:10px"><b class="kucuk">Avanslar</b>
              <div v-for="a in avanslar" :key="a.id" class="satir sikisik kucuk"><span>{{ a.tarih }}</span><b>{{ paraYaz(Number(a.tutar), a.para) }}</b><span>{{ a.not }}</span>
                <button class="btn kucuk hayalet" @click="avansSil(a)"><Ikon ad="sil"/></button></div>
              <div v-if="yeniAvans" class="satir sikisik"><input type="date" v-model="yeniAvans.tarih"><SayiGirdi v-model="yeniAvans.tutar" :basamak="2" style="width:110px"/>
                <select v-model="yeniAvans.para"><option v-for="pb in S.para_birimleri" :key="pb">{{ pb }}</option></select>
                <button class="btn kucuk birincil" @click="avansKaydet">Ekle</button><button class="btn kucuk" @click="yeniAvans = null">✕</button></div>
              <button v-else class="btn kucuk hayalet" @click="yeniAvans = {tarih: new Date().toISOString().slice(0, 10), tutar: null, para: 'TL', not: ''}">+ Avans</button></div>
          </div>
        </div>
      </div>
      <div class="form-panel bos" v-else>{{ Depo.secim.proje_id ? 'Soldan bir sözleşme seçin ya da yeni sözleşme ekleyin.' : 'Soldaki menüden proje seçin.' }}</div>
    </div>

    <Modal v-if="kapsamSor" baslik="Kapsam değişikliği" genislik="460px" @kapat="kapsamSor = null">
      <p class="kucuk">Ölçüsü girilmiş pozların sözleşme miktarı değişti. Başlangıç kapsamı saklanır; değişiklik geçmişe yazılır ve kalan iş bu aydan itibaren yeni kapsamla hesaplanır.</p>
      <label class="alan"><span>Geçerlilik ayı</span><input type="month" v-model="kapsamSor.ay"></label>
      <label class="alan"><span>Açıklama</span><input v-model="kapsamSor.aciklama" placeholder="ör. iş artışı, zeyilname no"></label>
      <template #alt><button class="btn" @click="kapsamSor = null">Vazgeç</button><button class="btn birincil" @click="kaydet(true)">Kaydet</button></template>
    </Modal>
    <Modal v-if="pa" baslik="Pozu aktar (pay al)" genislik="620px" @kapat="pa = null">
      <p class="kucuk">Seçilen pozun bir kısmı bu sözleşmeye geçer; <b>kaynak sözleşmenin miktarı aktarılan kadar azalır</b> (toplam aynı kalır).
        İki sözleşmede aynı poz “ortak poz” olarak işaretlenir; Proje Takibi'nde tek satır, açılınca paylar görünür. Kaynağın hakedişe girmiş miktarı aktarılamaz.</p>
      <div class="izgara">
        <label class="alan" style="grid-column: 1 / -1"><span>Kaynak sözleşme</span><select v-model="pa.kaynak_id" @change="pa.kaynak_uid = null; pa.oneri = null">
          <option v-for="s in aktarKaynaklari" :key="s.id" :value="s.id">{{ s.no || '(numarasız)' }} · {{ tarafAdi(s.karsi_taraf_id) }}</option></select></label>
        <label class="alan" style="grid-column: 1 / -1"><span>Kaynak poz</span><select v-model="pa.kaynak_uid" @change="aktarPozSec"><option :value="null">— seçin —</option>
          <option v-for="k in (paKaynak ? paKaynak.kalemler : [])" :key="k.uid" :value="k.uid">{{ k.poz_no }} — {{ k.tanim }} ({{ sayiBicim(k.sozlesme_miktari, 2) }} {{ k.birim }})</option></select></label>
        <template v-if="pa.oneri">
          <div class="kucuk" style="grid-column: 1 / -1">Kaynakta güncel {{ sayiBicim(pa.oneri.guncel, 2) }} · hakedişe giren {{ sayiBicim(pa.oneri.yapilan, 2) }} · aktarılabilir en çok <b>{{ sayiBicim(pa.oneri.kalan, 2) }}</b></div>
          <label class="alan"><span>Pay %</span><SayiGirdi v-model="pa.pay" :basamak="2" @update:modelValue="aktarPayDegis"/></label>
          <label class="alan"><span>Aktarılacak miktar</span><SayiGirdi v-model="pa.miktar" :basamak="3" @update:modelValue="aktarMiktarDegis"/></label>
          <label class="alan"><span>Geçerlilik ayı</span><input type="month" v-model="pa.ay"></label>
          <label class="alan" v-for="b in pa.bilesenler" :key="b.anahtar + b.para"><span>Bu sözleşmede BF ({{ b.para }})</span><SayiGirdi v-model="b.bf" :basamak="2"/></label>
          <label class="alan" style="grid-column: 1 / -1"><span>Açıklama</span><input v-model="pa.aciklama" placeholder="ör. iş bölümü protokolü"></label>
        </template>
      </div>
      <template #alt><button class="btn" @click="pa = null">Vazgeç</button><button class="btn birincil" :disabled="!pa.oneri || !pa.miktar" @click="aktarKaydet">Aktar</button></template>
    </Modal>
    <Modal v-if="yf" baslik="Yeni fiyatlı poz" genislik="560px" @kapat="yf = null">
      <p class="kucuk"><b>{{ yf.kalem.poz_no }}</b> güncel {{ sayiBicim(yf.oneri.guncel, 2) }} · yapılan {{ sayiBicim(yf.oneri.yapilan, 2) }} · kalan <b>{{ sayiBicim(yf.oneri.kalan, 2) }}</b> {{ yf.kalem.birim }}.
        Aktarılan miktar eski pozun kapsamından düşülür, yeni poza yeni fiyatla eklenir; geçmiş imalat eski fiyatında kalır.</p>
      <div class="izgara">
        <label class="alan"><span>Aktarılacak miktar</span><SayiGirdi v-model="yf.aktarilan" :basamak="2"/></label>
        <label class="alan"><span>Geçerlilik ayı</span><input type="month" v-model="yf.ay"></label>
        <label class="alan"><span>Yeni poz no</span><input v-model="yf.poz_no"></label>
        <label class="alan" style="grid-column: 1 / -1"><span>İmalatın cinsi</span><input v-model="yf.tanim"></label>
        <label class="alan" v-for="b in yf.bilesenler" :key="b.anahtar"><span>Yeni BF — {{ b.anahtar === 'malzeme' ? 'malzeme' : b.anahtar === 'iscilik' ? 'işçilik' : 'birim fiyat' }} ({{ b.para }})</span><SayiGirdi v-model="b.bf" :basamak="2"/></label>
        <label class="alan" style="grid-column: 1 / -1"><span>Açıklama</span><input v-model="yf.aciklama" placeholder="ör. fiyat farkı protokolü"></label>
      </div>
      <template #alt><button class="btn" @click="yf = null">Vazgeç</button><button class="btn birincil" @click="yeniFiyatKaydet">Oluştur</button></template>
    </Modal>
    <Modal v-if="od" baslik="Kesinti ve vergi oranları" genislik="600px" @kapat="od = null">
      <p class="kucuk">Seçilen aydan itibaren geçerli olur; önceki aylar korunur, sonraki kayıtlı ayların hesabı güncellenir. Boş ay = sözleşme başından itibaren.</p>
      <div class="izgara">
        <label class="alan" style="grid-column: 1 / -1"><span>Geçerlilik ayı</span><input type="month" v-model="od.ay"></label>
        <label class="alan"><span>KDV %</span><SayiGirdi v-model="od.kdv" :basamak="2"/></label>
        <label class="alan"><span>KDV matrahı</span><select v-model="od.kdv_konumu"><option value="brut">Brüt (A × KDV, sonra kesinti)</option><option value="net">Net (kesintiler sonrası)</option></select></label>
        <label class="alan"><span>KDV tevkifatı</span><select v-model="od.tevkifat"><option v-for="[v, a] in TEVKIFAT_SECENEK" :key="v" :value="v">{{ a }}</option></select></label>
        <label class="alan"><span>Kesin teminat %</span><SayiGirdi v-model="od.kesin_teminat" :basamak="2"/></label>
        <label class="alan"><span>Nakit teminat %</span><SayiGirdi v-model="od.nakit_teminat" :basamak="2"/></label>
        <label class="alan"><span>Avans mahsup %</span><SayiGirdi v-model="od.avans" :basamak="2"/></label>
      </div>
      <div style="margin-top:10px"><b class="kucuk">Diğer kesintiler</b> <span class="kucuk">(KDV hariç tutar üzerinden %; 0 ya da <Ikon ad="sil"/> → bu aydan itibaren kalkar)</span>
        <div v-for="d in od.diger" :key="d.kod" class="satir sikisik" style="margin-top:4px" :style="d.sil ? 'opacity:.45; text-decoration:line-through' : ''">
          <input v-model="d.ad" :disabled="!d.ozel" style="flex:1"><SayiGirdi v-model="d.oran" :basamak="3" style="width:90px" yer="%"/><span class="kucuk">%</span>
          <button class="btn kucuk hayalet" @click="d.sil = !d.sil" :title="d.sil ? 'Geri al' : 'Kaldır'"><template v-if="d.sil">↶</template><Ikon v-else ad="sil"/></button></div>
        <div v-for="(e, i) in od.ekler" :key="i" class="satir sikisik" style="margin-top:4px">
          <input v-model="e.ad" placeholder="kesinti adı (ör. sosyal tesis payı)" style="flex:1"><SayiGirdi v-model="e.oran" :basamak="3" style="width:90px" yer="%"/><span class="kucuk">%</span>
          <button class="btn kucuk hayalet" @click="od.ekler.splice(i, 1)"><Ikon ad="sil"/></button></div>
        <button class="btn kucuk" style="margin-top:6px" @click="od.ekler.push({ ad: '', oran: null })">+ Kesinti ekle</button></div>
      <label class="alan" style="margin-top:10px"><span>Açıklama</span><input v-model="od.aciklama"></label>
      <template #alt><button class="btn" @click="od = null">Vazgeç</button><button class="btn birincil" @click="oranKaydet">Kaydet</button></template>
    </Modal>`,
};
