/* H2: sözleşme düzenleme (genel · kalemler · kural seti · belgeler · zeyilname), taraflar, kural seti düzenleyici.
   Tutar / bedel / birim fiyat ve kural çözümü sunucudan gelir (/api/sozlesme/onizle) — istemci hesap yapmaz. */

const ANAHTAR_ETIKET = { malzeme: "Malzeme", iscilik: "İşçilik", iscilik_gg_kar: "İşçilik + GG + kâr", gg_kar: "GG + kâr", ekipman: "Ekipman", toplam: "Toplam" };
const GRUP_ETIKET = { sozlesme: "Sözleşme", ilave: "İlave iş", ybf: "YBF", zeyilname: "Zeyilname", tutanak: "Tutanak", yardimci: "Yardımcı" };
const TIP_ETIKET = { birim: "Birim fiyat", goturu: "Götürü", yevmiye: "Yevmiye" };
const KATMAN_ETIKET = (k) => !k ? "" : k === "sozlesme" ? "sözleşme" : k.startsWith("sablon:") ? "şablon" : "işveren " + k.split(":")[1];
function degerYazi(v) { return v === null || v === undefined ? "" : typeof v === "object" ? JSON.stringify(v) : String(v); }
function degerCoz(t) { const s = String(t ?? "").trim(); if (s === "") return null; try { return JSON.parse(s); } catch (_) { const n = sayiCoz(s); return n !== null && /^[\d.,\s-]+$/.test(s) ? n : s; } }
function yuzdeYazi(x) {  // 0.07 → %7 (kayan nokta artığı: 7.000000000000001 → 7)
  if (x === null || x === undefined) return "";
  return "%" + (Math.round(x * 100 * 1000) / 1000).toLocaleString("tr-TR", { maximumFractionDigits: 3 });
}

/* ---------------------------------------------------------------- kural paneli: çözülmüş değerler + kesintiler, katmanıyla; sözleşmede ezme */
B.KuralPaneli = {
  props: { taslak: Object, kural: Object },
  setup(props) {
    const ezme = () => (props.taslak.kural_ezme = props.taslak.kural_ezme || {});
    const kezme = () => (props.taslak.kesinti_ezme = props.taslak.kesinti_ezme || []);
    const degerler = computed(() => Object.entries((props.kural || {}).degerler || {}));
    const ezildi = (a) => Object.prototype.hasOwnProperty.call(props.taslak.kural_ezme || {}, a);
    function degerEz(a, v) { ezme()[a] = typeof v === "string" && /^[\d.]+$/.test(v) ? Number(v) : v; }
    function degerGeri(a) { delete ezme()[a]; }
    const kesintiEzmesi = (kod) => (props.taslak.kesinti_ezme || []).find((k) => k.kod === kod);
    function kesintiEz(k) { if (!kesintiEzmesi(k.kod)) kezme().push({ kod: k.kod, ad: k.ad, tip: k.tip, oran: k.oran ?? null }); }
    function kesintiIptal(k) { const e = kesintiEzmesi(k.kod); if (e) e.iptal = true; else kezme().push({ kod: k.kod, ad: k.ad, tip: k.tip, iptal: true }); }
    function kesintiGeri(kod) { const l = kezme(); const i = l.findIndex((k) => k.kod === kod); if (i >= 0) l.splice(i, 1); }
    const iptaller = computed(() => (props.taslak.kesinti_ezme || []).filter((k) => k.iptal));
    const oranSet = (kod, v) => { const e = kesintiEzmesi(kod); if (e) e.oran = v === null ? null : v / 100; };
    return { degerler, ezildi, degerEz, degerGeri, kesintiEzmesi, kesintiEz, kesintiIptal, kesintiGeri, iptaller, oranSet,
             degerYazi, degerCoz, yuzdeYazi, KATMAN_ETIKET, sayiBicim };
  },
  components: { SayiGirdi: B.SayiGirdi },
  template: `<div>
    <div v-if="kural && kural.hata" class="rozet hata">{{ kural.hata }}</div>
    <table class="metraj" v-if="kural">
      <thead><tr><th>Değer</th><th>Geçerli</th><th>Katman</th><th style="width:34%">Bu sözleşmede</th></tr></thead>
      <tbody><tr v-for="[a, v] in degerler" :key="a">
        <td><code>{{ a }}</code></td><td>{{ degerYazi(v) }}</td>
        <td><span class="rozet" :class="{taslak: kural.kaynak[a]==='sozlesme'}">{{ KATMAN_ETIKET(kural.kaynak[a]) }}</span></td>
        <td><div class="satir sikisik" v-if="ezildi(a)">
              <input :value="degerYazi(taslak.kural_ezme[a])" @change="e => degerEz(a, degerCoz(e.target.value))" style="flex:1">
              <button class="btn kucuk hayalet" title="Üst katmana dön" @click="degerGeri(a)">↺</button></div>
            <button v-else class="btn kucuk" @click="degerEz(a, v)">Ez</button></td>
      </tr></tbody>
    </table>
    <div class="satir" style="margin-top:6px"><span class="kucuk">Yeni değer:</span>
      <input placeholder="anahtar (ör. sunma_gunu)" style="width:180px" @keydown.enter="e => { if (e.target.value.trim()) { degerEz(e.target.value.trim(), null); e.target.value=''; } }">
      <span class="kucuk">Enter → ezme satırı açılır</span></div>
    <table class="metraj" v-if="kural" style="margin-top:10px">
      <thead><tr><th>Sıra</th><th>Kesinti</th><th>Tip</th><th>Değer</th><th>Katman</th><th style="width:30%">Bu sözleşmede</th></tr></thead>
      <tbody>
        <tr v-for="k in kural.kesintiler" :key="k.kod">
          <td>{{ k.sira }}</td><td><b>{{ k.kod }}</b> <span class="kucuk">{{ k.ad }}</span></td><td class="kucuk">{{ k.tip }}</td>
          <td>{{ k.oran !== undefined && k.oran !== null ? yuzdeYazi(k.oran) : k.gunluk_oran ? yuzdeYazi(k.gunluk_oran) + '/gün' : (k.param || k.aio_param || k.kaynak || '') }}</td>
          <td><span class="rozet" :class="{taslak: k.katman==='sozlesme'}">{{ KATMAN_ETIKET(k.katman) }}</span></td>
          <td><div class="satir sikisik">
            <template v-if="kesintiEzmesi(k.kod)">
              <span class="kucuk">oran %</span><SayiGirdi style="width:80px" :basamak="3" :modelValue="kesintiEzmesi(k.kod).oran == null ? null : kesintiEzmesi(k.kod).oran * 100" @update:modelValue="v => oranSet(k.kod, v)"/>
              <button class="btn kucuk hayalet" title="Üst katmana dön" @click="kesintiGeri(k.kod)">↺</button></template>
            <button v-else class="btn kucuk" @click="kesintiEz(k)">Ez</button>
            <button class="btn kucuk tehlike" title="Bu sözleşmede uygulanmaz" @click="kesintiIptal(k)">✕</button></div></td>
        </tr>
        <tr v-for="k in iptaller" :key="'x'+k.kod" style="opacity:.6"><td></td><td><s>{{ k.kod }}</s> <span class="kucuk">bu sözleşmede iptal</span></td>
          <td colspan="3"></td><td><button class="btn kucuk hayalet" @click="kesintiGeri(k.kod)">↺ geri al</button></td></tr>
      </tbody>
    </table>
  </div>`,
};

/* ---------------------------------------------------------------- kural seti düzenleyici (şablon / işveren) */
B.KuralSetiDuzenleyici = {
  components: { Modal: B.Modal, SayiGirdi: B.SayiGirdi },
  props: { kayit: Object },
  emits: ["kapat", "kaydedildi"],
  setup(props, { emit }) {
    const k = ref(kopya(props.kayit));
    k.value.degerler = k.value.degerler || {}; k.value.kesintiler = k.value.kesintiler || [];
    const satirlar = ref(Object.entries(k.value.degerler).map(([a, v]) => ({ a, v: degerYazi(v) })));
    const S = computed(() => Depo.sabitler || {});
    function kesintiEkle() { k.value.kesintiler.push({ kod: "", ad: "", tip: "yuzde", matrah: "kdv_haric", oran: null, sira: 100, donemsellik: "her", mod: "donemsel" }); }
    async function kaydet() {
      k.value.degerler = Object.fromEntries(satirlar.value.filter((s) => s.a.trim()).map((s) => [s.a.trim(), degerCoz(s.v)]));
      try {
        const r = k.value.id ? await API.put(`/api/kayit/kural_setleri/${k.value.id}`, k.value) : await API.post("/api/kayit/kural_setleri", k.value);
        bildir("Kural seti kaydedildi", "basari"); emit("kaydedildi", r); emit("kapat");
      } catch (e) { bildir(e.message, "hata", 8000); }
    }
    return { k, satirlar, S, kesintiEkle, kaydet };
  },
  template: `<Modal :baslik="'Kural seti — ' + (k.ad || '')" genislik="min(1100px, 96vw)" @kapat="$emit('kapat')">
    <label class="alan"><span>Ad</span><input v-model="k.ad"></label>
    <p class="kucuk" v-if="k.kaynak">Kaynak: {{ k.kaynak }}</p>
    <h3>Değerler <span class="kucuk">(sayı, metin ya da JSON; parametreye bağlamak için {"param": "kdv_genel"})</span></h3>
    <table class="metraj"><tbody>
      <tr v-for="(s, i) in satirlar" :key="i"><td style="width:30%"><input v-model="s.a"></td><td><input v-model="s.v" style="width:100%"></td>
        <td style="width:40px"><button class="btn kucuk hayalet" @click="satirlar.splice(i,1)"><Ikon ad="sil"/></button></td></tr></tbody></table>
    <button class="btn kucuk" @click="satirlar.push({a:'', v:''})">+ Değer</button>
    <h3>Kesintiler <span class="kucuk">(sıra küçükten büyüğe uygulanır; ✕ = bu kademede iptal)</span></h3>
    <table class="metraj"><thead><tr><th>Sıra</th><th>Kod</th><th>Ad</th><th>Tip</th><th>Matrah</th><th>Oran %</th><th>Parametre</th><th>Dönem</th><th>İptal</th><th></th></tr></thead>
      <tbody><tr v-for="(x, i) in k.kesintiler" :key="i">
        <td style="width:60px"><SayiGirdi v-model="x.sira" :basamak="0"/></td><td><input v-model="x.kod" style="width:100px"></td><td><input v-model="x.ad"></td>
        <td><select v-model="x.tip"><option v-for="t in S.kesinti_tipleri" :key="t">{{ t }}</option></select></td>
        <td><select v-model="x.matrah"><option v-for="t in S.matrahlar" :key="t">{{ t }}</option></select></td>
        <td style="width:80px"><SayiGirdi :basamak="3" :modelValue="x.oran == null ? null : x.oran*100" @update:modelValue="v => x.oran = v == null ? null : v/100"/></td>
        <td><input v-model="x.param" style="width:130px"></td>
        <td><select v-model="x.donemsellik"><option v-for="t in S.donemsellik" :key="t">{{ t }}</option></select></td>
        <td><input type="checkbox" v-model="x.iptal"></td>
        <td><button class="btn kucuk hayalet" @click="k.kesintiler.splice(i,1)"><Ikon ad="sil"/></button></td></tr></tbody></table>
    <button class="btn kucuk" @click="kesintiEkle">+ Kesinti</button>
    <template #alt><button class="btn" @click="$emit('kapat')">Vazgeç</button><button class="btn birincil" @click="kaydet">Kaydet</button></template>
  </Modal>`,
};

/* ---------------------------------------------------------------- H3: Teklif İstasyonu'ndan al (salt okunur kaynak) */
B.TekliftenAl = {
  components: { Modal: B.Modal },
  emits: ["kapat", "aktarildi"],
  setup(props, { emit }) {
    const liste = ref(null), hata = ref(""), on = ref(null), yukleniyor = ref(false);
    const secim = ref({ proje: "yeni", proje_id: null, proje_kod: "", proje_ad: "", taraf: "yeni", karsi_taraf_id: null, taraf_kod: "", unvan: "", kisa: "" });
    onMounted(async () => { try { liste.value = await API.get("/api/teklif/liste"); } catch (e) { hata.value = e.message; } });
    async function sec(t) {
      if (t.aktarilan_sozlesme) { bildir(`Bu teklif zaten ${t.aktarilan_sozlesme.no || "bir sözleşmeye"} aktarıldı`, "hata"); return; }
      yukleniyor.value = true; on.value = null;
      try {
        on.value = await API.post("/api/teklif/onizle", { teklif_id: t.id });
        const e = on.value.eslesen_isveren;
        secim.value = { proje: "yeni", proje_id: Depo.projeler[0] ? Depo.projeler[0].id : null, proje_kod: "", proje_ad: t.proje || t.konu || "",
                        taraf: e.length ? "mevcut" : "yeni", karsi_taraf_id: e[0] || null, taraf_kod: "", unvan: t.firma || "", kisa: t.firma_kisa || "" };
      } catch (e) { bildir(e.message, "hata", 8000); }
      yukleniyor.value = false;
    }
    async function aktar() {
      const x = secim.value, g = { teklif_id: on.value.teklif.id };
      if (x.proje === "mevcut") g.proje_id = x.proje_id; else g.yeni_proje = { kod: x.proje_kod, ad: x.proje_ad };
      if (x.taraf === "mevcut") g.karsi_taraf_id = x.karsi_taraf_id; else g.yeni_taraf = { kod: x.taraf_kod, unvan: x.unvan, kisa: x.kisa };
      try {
        const s = await API.post("/api/teklif/aktar", g);
        await depoYukle("projeler", "taraflar", "sozlesmeler"); bildir(`${s.no} sözleşme olarak aktarıldı`, "basari"); emit("aktarildi", s); emit("kapat");
      } catch (e) { bildir(e.message, "hata", 9000); }
    }
    const isverenler = computed(() => Depo.taraflar.filter((t) => t.tur === "isveren" && t.aktif !== false));
    return { liste, hata, on, yukleniyor, secim, sec, aktar, isverenler, Depo, paraYaz, bedelYaz, sayiBicim, ANAHTAR_ETIKET };
  },
  template: `<Modal baslik="Teklif İstasyonu'ndan al" genislik="min(1100px, 96vw)" @kapat="$emit('kapat')">
    <p class="kucuk">Teklif veritabanı yalnız okunur; fiyatlar Teklif İstasyonu'nun kendi hesabıyla (kopya üzerinde) alınır. Aktarım yeni bir <b>teklif onayı</b> sözleşmesi açar.</p>
    <div v-if="hata" class="rozet hata">{{ hata }}</div>
    <table class="tablo" v-if="liste && !on"><thead><tr><th>Teklif no</th><th>Firma</th><th>Proje / konu</th><th>Tarih</th><th>Durum</th><th>Para</th><th>Kalem</th><th></th></tr></thead>
      <tbody><tr v-for="t in liste" :key="t.id" class="tik" @click="sec(t)" :style="t.aktarilan_sozlesme ? 'opacity:.55' : ''">
        <td><b>{{ t.no }}</b></td><td>{{ t.firma }}</td><td>{{ t.proje || t.konu }}</td><td>{{ t.tarih }}</td>
        <td><span class="rozet" :class="t.durum==='verildi' ? 'verildi' : 'taslak'">{{ t.durum }}</span></td><td>{{ t.para_birimi }}</td><td>{{ t.kalem_sayisi }}</td>
        <td class="kucuk">{{ t.aktarilan_sozlesme ? '✓ ' + (t.aktarilan_sozlesme.no || 'aktarıldı') : 'seç →' }}</td></tr></tbody></table>
    <div v-if="yukleniyor" class="bos">Teklif hesaplanıyor…</div>
    <template v-if="on">
      <div class="satir"><button class="btn kucuk" @click="on=null">← Liste</button><b>{{ on.teklif.no }}</b> · {{ on.teklif.firma }} · bedel {{ bedelYaz(on.bedel) }}</div>
      <div v-for="u in on.sozlesme.teklif_kaynak.uyarilar" :key="u" class="rozet uyari" style="white-space:normal; margin-top:6px">{{ u }}</div>
      <div v-for="u in on.teklif.hatalar" :key="u" class="rozet hata" style="white-space:normal; margin-top:6px">Teklif İstasyonu: {{ u }}</div>
      <table class="metraj" style="margin-top:8px"><thead><tr><th>Poz</th><th>Tanım</th><th>Birim</th><th class="s">Miktar</th><th>Bileşenler</th><th class="s">BF</th><th class="s">Tutar</th></tr></thead>
        <tbody><tr v-for="k in on.sozlesme.kalemler" :key="k.uid"><td>{{ k.poz_no }}</td><td>{{ k.tanim }}</td><td>{{ k.birim }}</td><td class="s">{{ sayiBicim(k.sozlesme_miktari, 2) }}</td>
          <td class="kucuk">{{ k.bilesenler.map(b => ANAHTAR_ETIKET[b.anahtar] + ' ' + paraYaz(b.bf, b.para)).join(' + ') }}</td>
          <td class="s">{{ Object.entries(on.kalem_bf[k.uid]||{}).map(([p,v]) => paraYaz(v,p)).join(' + ') }}</td>
          <td class="s">{{ Object.entries(on.kalem_tutar[k.uid]||{}).map(([p,v]) => paraYaz(v,p)).join(' + ') }}</td></tr></tbody></table>
      <div class="izgara iki" style="margin-top:12px">
        <div><h3>Proje</h3>
          <label class="onay"><input type="radio" value="yeni" v-model="secim.proje"> Yeni proje</label>
          <label class="onay" style="margin-left:12px"><input type="radio" value="mevcut" v-model="secim.proje" :disabled="!Depo.projeler.length"> Mevcut</label>
          <div class="satir" v-if="secim.proje==='yeni'" style="margin-top:6px"><input v-model="secim.proje_kod" placeholder="Kod (ör. PRJ-024)" style="width:140px"><input v-model="secim.proje_ad" placeholder="Proje adı" style="flex:1"></div>
          <select v-else v-model="secim.proje_id" style="margin-top:6px; width:100%"><option v-for="p in Depo.projeler" :key="p.id" :value="p.id">{{ p.kod }} — {{ p.ad }}</option></select></div>
        <div><h3>İşveren</h3>
          <label class="onay"><input type="radio" value="mevcut" v-model="secim.taraf" :disabled="!isverenler.length"> Mevcut</label>
          <label class="onay" style="margin-left:12px"><input type="radio" value="yeni" v-model="secim.taraf"> Yeni işveren</label>
          <select v-if="secim.taraf==='mevcut'" v-model="secim.karsi_taraf_id" style="margin-top:6px; width:100%"><option v-for="t in isverenler" :key="t.id" :value="t.id">{{ t.kod }} · {{ t.kisa || t.unvan }}{{ on.eslesen_isveren.includes(t.id) ? '  (benzer)' : '' }}</option></select>
          <div class="satir" v-else style="margin-top:6px"><input v-model="secim.taraf_kod" placeholder="Kod" style="width:90px"><input v-model="secim.kisa" placeholder="Kısa ad" style="width:120px"><input v-model="secim.unvan" placeholder="Unvan" style="flex:1"></div></div>
      </div>
    </template>
    <template #alt><button class="btn" @click="$emit('kapat')">Kapat</button><button class="btn birincil" v-if="on" @click="aktar">Sözleşme olarak aktar</button></template>
  </Modal>`,
};

B.TeklifFarki = {
  components: { Modal: B.Modal },
  props: { sozlesme: Object },
  emits: ["kapat"],
  setup(props) {
    const f = ref(null), hata = ref("");
    onMounted(async () => { try { f.value = await API.get(`/api/teklif/fark/${props.sozlesme.id}`); } catch (e) { hata.value = e.message; } });
    const yaz = (x) => typeof x === "object" && x ? Object.entries(x).map(([p, v]) => paraYaz(v, p)).join(" + ") : sayiBicim(x, 2);
    return { f, hata, bedelYaz, yaz };
  },
  template: `<Modal :baslik="'Teklifle karşılaştır — ' + (sozlesme.teklif_kaynak||{}).no" @kapat="$emit('kapat')">
    <div v-if="hata" class="rozet hata">{{ hata }}</div>
    <div v-else-if="!f" class="bos">Teklif hesaplanıyor…</div>
    <template v-else>
      <p>Teklif bugün: <b>{{ f.teklif.no }}</b> ({{ f.teklif.durum }}) · bedel {{ bedelYaz(f.teklif_bedel) }} — sözleşme {{ bedelYaz(f.sozlesme_bedel) }}. Sözleşmenin üzerine yazılmaz.</p>
      <div v-if="!f.yeni.length && !f.cikan.length && !f.degisen.length" class="rozet verildi">Fark yok</div>
      <h3 v-if="f.degisen.length">Değişen kalemler</h3>
      <table class="metraj" v-if="f.degisen.length"><thead><tr><th>Poz</th><th>Tanım</th><th>Alan</th><th>Sözleşmede</th><th>Teklifte</th></tr></thead>
        <tbody><template v-for="d in f.degisen" :key="d.poz_no"><tr v-for="(v, alan) in d.farklar" :key="alan"><td>{{ d.poz_no }}</td><td>{{ d.tanim }}</td><td>{{ alan }}</td><td>{{ yaz(v[0]) }}</td><td>{{ yaz(v[1]) }}</td></tr></template></tbody></table>
      <h3 v-if="f.yeni.length">Teklifte olup sözleşmede olmayan</h3><div v-for="k in f.yeni" :key="k.uid" class="kucuk">+ {{ k.poz_no }} {{ k.tanim }}</div>
      <h3 v-if="f.cikan.length">Sözleşmede olup teklifte olmayan</h3><div v-for="k in f.cikan" :key="k.poz_no" class="kucuk">− {{ k.poz_no }} {{ k.tanim }}</div>
    </template>
  </Modal>`,
};

/* ---------------------------------------------------------------- Sözleşmeler */
function bosSozlesme(proje_id) {
  return { proje_id: proje_id || (Depo.projeler[0] || {}).id || null, yon: "idari", karsi_taraf_id: null, form: "ALT_YUKLENICI",
           fiyat_tipi: "BIRIM_FIYAT", no: "", tarih: new Date().toISOString().slice(0, 10), durum: "taslak", para_birimleri: ["TL"],
           kalemler: [], kural_ezme: {}, kesinti_ezme: [], zorunlu_belgeler: [] };
}

B.SozlesmelerEkrani = {
  components: { DemoRozet, SayiGirdi: B.SayiGirdi, KuralPaneli: B.KuralPaneli, TekliftenAl: B.TekliftenAl, TeklifFarki: B.TeklifFarki },
  setup() {
    const secili = ref(null), taslak = ref(null), on = ref(null), ara = ref(""), zeyil = ref([]), yeniZ = ref(null);
    const tekliftenAc = ref(false), farkAc = ref(false);
    const gecmis = gecmisKullan(taslak);
    const S = computed(() => Depo.sabitler || {});
    const kayit = computed(() => Depo.sozlesmeler.find((s) => s.id === secili.value));
    const degisti = computed(() => taslak.value && JSON.stringify(taslak.value) !== JSON.stringify(kayit.value || null));
    const proje = (id) => Depo.projeler.find((p) => p.id === id) || {};
    const taraf = (id) => Depo.taraflar.find((t) => t.id === id) || {};
    const gruplu = computed(() => {
      const g = {};
      for (const s of Depo.sozlesmeler) {
        const metin = [s.no, proje(s.proje_id).kod, taraf(s.karsi_taraf_id).unvan, taraf(s.karsi_taraf_id).kisa].join(" ");
        if (ara.value && !iceriyor(metin, ara.value)) continue;
        (g[proje(s.proje_id).kod || "—"] = g[proje(s.proje_id).kod || "—"] || []).push(s);
      }
      return g;
    });
    const karsiTaraflar = computed(() => Depo.taraflar.filter((t) => t.tur === (taslak.value && taslak.value.yon === "taseron" ? "taseron" : "isveren") && t.aktif !== false));
    const ustAdaylar = computed(() => Depo.sozlesmeler.filter((s) => s.yon === "idari" && taslak.value && s.proje_id === taslak.value.proje_id && s.id !== taslak.value.id));
    const ust = computed(() => taslak.value && Depo.sozlesmeler.find((s) => s.id === taslak.value.ust_sozlesme_id));
    async function zeyilYukle() { zeyil.value = secili.value ? (await API.get("/api/kayit/degisiklikler")).filter((d) => d.sozlesme_id === secili.value) : []; }
    function sec(s) {
      if (degisti.value && !confirm("Kaydedilmemiş değişiklikler var. Vazgeçilsin mi?")) return;
      secili.value = s ? s.id : null; taslak.value = s ? kopya(s) : null; on.value = null; gecmis.sifirla(); zeyilYukle();
    }
    function yeni() { if (degisti.value && !confirm("Kaydedilmemiş değişiklikler var. Vazgeçilsin mi?")) return; secili.value = null; taslak.value = bosSozlesme(); gecmis.sifirla(); zeyil.value = []; }
    const onizle = debounce(async () => {
      if (!taslak.value) return;
      try { on.value = await API.post("/api/sozlesme/onizle", taslak.value); } catch (e) { on.value = { hata: e.message }; }
    }, 350);
    watch(taslak, onizle, { deep: true });
    async function kaydet() {
      const t = taslak.value;
      try {
        const r = t.id ? await API.put(`/api/kayit/sozlesmeler/${t.id}`, t) : await API.post("/api/kayit/sozlesmeler", t);
        await depoYukle("sozlesmeler"); secili.value = r.id; taslak.value = kopya(Depo.sozlesmeler.find((s) => s.id === r.id)); gecmis.sifirla();
        bildir("Sözleşme kaydedildi", "basari"); zeyilYukle();
      } catch (e) { bildir(e.message, "hata", 9000); }
    }
    async function sil() {
      const t = taslak.value; if (!t.id || !confirm(`${t.no || "Sözleşme"} silinsin mi?`)) return;
      try { await API.sil(`/api/kayit/sozlesmeler/${t.id}`); await depoYukle("sozlesmeler"); secili.value = null; taslak.value = null; bildir("Silindi", "basari"); }
      catch (e) {
        if (e.durum === 409 && confirm(e.message + "\n\nPasif yapılsın mı?")) { t.aktif = false; await kaydet(); }
        else if (e.durum !== 409) bildir(e.message, "hata");
      }
    }
    // kalemler
    function kalemEkle() {
      const pb = (taslak.value.para_birimleri || ["TL"])[0];
      taslak.value.kalemler.push({ uid: uidUret(), poz_no: "", tanim: "", birim: "M2", sozlesme_miktari: null, fiyat_tipi: "birim", grup: "sozlesme",
                                   bilesenler: [{ anahtar: taslak.value.yon === "taseron" ? "iscilik" : "toplam", para: pb, bf: null }] });
    }
    const tasi = (i, d) => { const l = taslak.value.kalemler; const j = i + d; if (j < 0 || j >= l.length) return; [l[i], l[j]] = [l[j], l[i]]; };
    function kalemSil(i) {
      const k = taslak.value.kalemler[i]; const kul = on.value && on.value.kullanim && on.value.kullanim[k.uid];
      if (kul) { bildir(`${k.poz_no} kullanılıyor (${[...new Set(kul)].join(", ")}); silinemez`, "hata", 6000); return; }
      taslak.value.kalemler.splice(i, 1);
    }
    const bilesenEkle = (k) => k.bilesenler.push({ anahtar: "malzeme", para: (taslak.value.para_birimleri || ["TL"])[0], bf: null });
    function oranModu(b, acik) { if (acik) { b.oran = 0.15; delete b.bf; } else { delete b.oran; delete b.taban; b.bf = null; } }
    function eslemeSec(k, uid) { k.esleme = uid ? [{ sozlesme_id: taslak.value.ust_sozlesme_id, kalem_uid: uid, oran: 1 }] : []; }
    const eslemeUid = (k) => ((k.esleme || [])[0] || {}).kalem_uid || "";
    function paraDegis(pb, acik) { const l = taslak.value.para_birimleri = taslak.value.para_birimleri || []; const i = l.indexOf(pb); if (acik && i < 0) l.push(pb); if (!acik && i >= 0) l.splice(i, 1); }
    // zeyilname / YBF onayı
    async function zeyilKaydet() {
      try { await API.post("/api/kayit/degisiklikler", { ...yeniZ.value, sozlesme_id: secili.value }); yeniZ.value = null; zeyilYukle(); bildir("Eklendi", "basari"); }
      catch (e) { bildir(e.message, "hata", 7000); }
    }
    onMounted(() => { if (Depo.sozlesmeler.length) sec(Depo.sozlesmeler[0]); });
    function aktarildi(s) { secili.value = null; taslak.value = null; sec(Depo.sozlesmeler.find((x) => x.id === s.id)); }
    return { tekliftenAc, farkAc, aktarildi, Depo, S, secili, taslak, on, ara, gruplu, degisti, gecmis, proje, taraf, karsiTaraflar, ustAdaylar, ust, sec, yeni, kaydet, sil,
             kalemEkle, tasi, kalemSil, bilesenEkle, oranModu, eslemeSec, eslemeUid, paraDegis, zeyil, yeniZ, zeyilKaydet,
             ETIKET, ANAHTAR_ETIKET, GRUP_ETIKET, TIP_ETIKET, bedelYaz, paraYaz, sayiBicim };
  },
  template: `<div class="ust"><h1>Sözleşmeler</h1><span class="bosluk"></span>
      <template v-if="taslak"><span class="kucuk" v-if="degisti">● kaydedilmedi</span>
        <button class="btn" :disabled="!gecmis.durum.geri" @click="gecmis.geriAl" title="Geri al (Ctrl+Z)">↶</button>
        <button class="btn" :disabled="!gecmis.durum.ileri" @click="gecmis.yinele" title="Yinele (Ctrl+Y)">↷</button>
        <button class="btn tehlike" v-if="taslak.id" @click="sil"><Ikon ad="sil"/> Sil</button>
        <button class="btn birincil" :disabled="!degisti" @click="kaydet">Kaydet</button></template></div>
    <div class="kutuphane">
      <div class="kayitlar">
        <div class="ara"><input v-model="ara" placeholder="Ara: no, proje, taraf"><div class="satir"><button class="btn birincil" @click="yeni">+ Yeni sözleşme</button><button class="btn" @click="tekliftenAc = true" title="Teklif İstasyonu'ndan (salt okunur)"><Ikon ad="indir"/> Tekliften al</button></div></div>
        <ul><template v-for="(liste, kod) in gruplu" :key="kod"><li class="grup">{{ kod }}</li>
          <li v-for="s in liste" :key="s.id" :class="{secili: s.id===secili}" :style="s.aktif===false ? 'opacity:.5' : ''" @click="sec(s)">
            <div>{{ s.yon==='taseron' ? '↳ ' : '' }}{{ taraf(s.karsi_taraf_id).kisa || taraf(s.karsi_taraf_id).unvan }} <DemoRozet :k="s"/></div>
            <div class="k">{{ s.no }} · {{ bedelYaz(s.bedel) }}</div></li></template></ul>
      </div>
      <div class="form-panel" v-if="taslak">
        <div v-if="on && on.hatalar && on.hatalar.length" class="rozet uyari" style="white-space:normal; margin-bottom:8px">Kaydetmeden önce: {{ on.hatalar.join(' · ') }}</div>
        <div v-if="taslak.teklif_kaynak" class="rozet uyari" style="white-space:normal; margin-bottom:8px; display:flex; gap:8px; align-items:center">
          <span><Ikon ad="indir"/> Teklif <b>{{ taslak.teklif_kaynak.no }}</b> ({{ taslak.teklif_kaynak.durum }}) üzerinden {{ taslak.teklif_kaynak.alinma }} tarihinde alındı. {{ (taslak.teklif_kaynak.uyarilar||[]).join(' · ') }}</span>
          <button class="btn kucuk" v-if="taslak.id" @click="farkAc = true">Teklifle karşılaştır</button></div>
        <details class="kart" open><summary>Genel <span class="ozet">{{ ETIKET.yon[taslak.yon] }} · {{ bedelYaz(on ? on.bedel : taslak.bedel) }}</span></summary><div class="ic">
          <div class="izgara">
            <label class="alan"><span>Proje</span><select v-model="taslak.proje_id"><option v-for="p in Depo.projeler" :key="p.id" :value="p.id">{{ p.kod }} — {{ p.ad }}</option></select></label>
            <label class="alan"><span>Yön</span><select v-model="taslak.yon" @change="taslak.karsi_taraf_id=null; taslak.form = taslak.yon==='taseron' ? 'TASERON_MONTAJ' : 'ALT_YUKLENICI'">
              <option value="idari">İdari (Örnek Yapı → işveren)</option><option value="taseron">Taşeron (Örnek Yapı → montaj ekibi)</option></select></label>
            <label class="alan"><span>Karşı taraf</span><select v-model="taslak.karsi_taraf_id"><option :value="null">— seçin —</option>
              <option v-for="t in karsiTaraflar" :key="t.id" :value="t.id">{{ t.kod }} · {{ t.kisa || t.unvan }}</option></select></label>
            <label class="alan"><span>Biçim</span><select v-model="taslak.form"><option v-for="f in S.formlar" :key="f" :value="f">{{ ETIKET.form[f] }}</option></select></label>
            <label class="alan" v-if="taslak.yon === 'idari'" title="İşverenin kendi Excel formatı: doldurulur ve gelen Excel karşılaştırılır"><span>İşveren Excel şablonu</span>
              <select v-model="taslak.isveren_sablonu"><option :value="undefined">— (Örnek Yapı formatı)</option>
                <option v-for="x in S.isveren_sablonlari || []" :key="x.kod" :value="x.kod">{{ x.ad }}</option></select></label>
            <label class="alan"><span>Fiyat tipi</span><select v-model="taslak.fiyat_tipi"><option v-for="f in S.fiyat_tipleri" :key="f">{{ f }}</option></select></label>
            <label class="alan"><span>Sözleşme no</span><input v-model="taslak.no"></label>
            <label class="alan"><span>Tarih</span><input type="date" v-model="taslak.tarih"></label>
            <label class="alan"><span>Süre (gün)</span><SayiGirdi v-model="taslak.sure_gun" :basamak="0"/></label>
            <label class="alan"><span>Durum</span><select v-model="taslak.durum"><option value="taslak">Taslak</option><option value="imzali">İmzalı</option><option value="tamamlandi">Tamamlandı</option><option value="fesih">Fesih</option></select></label>
            <label class="alan" v-if="taslak.yon==='taseron'"><span>Üst (işveren) sözleşmesi</span><select v-model="taslak.ust_sozlesme_id"><option :value="null">—</option>
              <option v-for="s in ustAdaylar" :key="s.id" :value="s.id">{{ s.no }} · {{ taraf(s.karsi_taraf_id).kisa }}</option></select></label>
          </div>
          <div class="satir"><span class="kucuk">Para birimleri:</span>
            <label class="onay" v-for="pb in S.para_birimleri" :key="pb"><input type="checkbox" :checked="(taslak.para_birimleri||[]).includes(pb)" @change="e => paraDegis(pb, e.target.checked)"> {{ pb }}</label></div>
          <label class="alan"><span>Ödeme planı / not</span><textarea v-model="taslak.odeme_plani" rows="2"></textarea></label>
        </div></details>

        <details class="kart" open><summary>Kalemler <span class="ozet">{{ taslak.kalemler.length }} kalem · bedel {{ bedelYaz(on ? on.bedel : taslak.bedel) }}</span></summary><div class="ic">
          <table class="metraj"><thead><tr><th></th><th>Poz</th><th>Tanım</th><th>Grup</th><th>Birim</th><th>Tip</th><th class="s">Sözleşme miktarı</th><th>Birim fiyat bileşenleri</th><th class="s">BF</th><th class="s">Tutar</th><th v-if="taslak.yon==='taseron'">Eşleme (işveren pozu)</th><th></th></tr></thead>
            <tbody><tr v-for="(k, i) in taslak.kalemler" :key="k.uid">
              <td class="kucuk" style="white-space:nowrap"><button class="btn kucuk hayalet" @click="tasi(i,-1)">⬆</button><button class="btn kucuk hayalet" @click="tasi(i,1)">⬇</button></td>
              <td style="width:90px"><input v-model="k.poz_no"></td><td style="min-width:200px"><input v-model="k.tanim" style="width:100%"></td>
              <td><select v-model="k.grup"><option v-for="g in S.kalem_gruplari" :key="g" :value="g">{{ GRUP_ETIKET[g] }}</option></select></td>
              <td><select v-model="k.birim"><option v-for="b in S.birimler" :key="b">{{ b }}</option></select></td>
              <td><select v-model="k.fiyat_tipi"><option v-for="t in S.kalem_fiyat_tipleri" :key="t" :value="t">{{ TIP_ETIKET[t] }}</option></select></td>
              <td style="width:110px"><SayiGirdi v-model="k.sozlesme_miktari" :basamak="3"/></td>
              <td style="min-width:320px"><div v-for="(b, j) in k.bilesenler" :key="j" class="satir sikisik" style="margin-bottom:2px">
                  <select v-model="b.anahtar" style="width:120px"><option v-for="a in S.bilesen_anahtarlari" :key="a" :value="a">{{ ANAHTAR_ETIKET[a] }}</option></select>
                  <select v-model="b.para" style="width:62px"><option v-for="pb in S.para_birimleri" :key="pb">{{ pb }}</option></select>
                  <template v-if="b.oran !== undefined"><span class="kucuk">%</span><SayiGirdi style="width:70px" :basamak="2" :modelValue="b.oran*100" @update:modelValue="v => b.oran = v == null ? 0 : v/100"/><span class="kucuk">tabanın</span></template>
                  <SayiGirdi v-else style="width:100px" v-model="b.bf" :basamak="4" yer="BF"/>
                  <label class="onay kucuk" title="Aynı para birimindeki diğer bileşenlerin yüzdesi (ör. GG + kâr %15)"><input type="checkbox" :checked="b.oran !== undefined" @change="e => oranModu(b, e.target.checked)">%</label>
                  <button class="btn kucuk hayalet" @click="k.bilesenler.splice(j,1)" v-if="k.bilesenler.length>1">✕</button></div>
                <button class="btn kucuk hayalet" @click="bilesenEkle(k)">+ bileşen</button></td>
              <td class="s kucuk">{{ on && on.kalem_bf[k.uid] ? Object.entries(on.kalem_bf[k.uid]).map(([p,v]) => paraYaz(v,p)).join(' + ') : '' }}</td>
              <td class="s kucuk">{{ on && on.kalem_tutar[k.uid] ? Object.entries(on.kalem_tutar[k.uid]).map(([p,v]) => paraYaz(v,p)).join(' + ') : '' }}</td>
              <td v-if="taslak.yon==='taseron'"><select :value="eslemeUid(k)" @change="e => eslemeSec(k, e.target.value)" :disabled="!ust"><option value="">—</option>
                <option v-for="u in (ust ? ust.kalemler : [])" :key="u.uid" :value="u.uid">{{ u.poz_no }} {{ u.tanim }}</option></select></td>
              <td><button class="btn kucuk hayalet" :title="on && on.kullanim[k.uid] ? 'Kullanılıyor: ' + [...new Set(on.kullanim[k.uid])].join(', ') : 'Sil'" @click="kalemSil(i)"><Ikon ad="sil"/></button></td>
            </tr></tbody></table>
          <button class="btn" @click="kalemEkle">+ Kalem</button>
        </div></details>

        <details class="kart" open><summary>Kural seti <span class="ozet">şablon → işveren → sözleşme; “Ez” bu sözleşmeye özel değer yazar</span></summary><div class="ic">
          <KuralPaneli v-if="on" :taslak="taslak" :kural="on.kural"/><div v-else class="bos">Hesaplanıyor…</div>
        </div></details>

        <details class="kart"><summary>Zorunlu belgeler <span class="ozet">{{ (taslak.zorunlu_belgeler||[]).length }} belge · engeller = eksikse ödeme bloke (H12)</span></summary><div class="ic">
          <div v-for="(b, i) in taslak.zorunlu_belgeler" :key="i" class="satir"><input v-model="b.tur" placeholder="belge türü (ör. sgk_bildirge_makbuz)" style="flex:1">
            <select v-model="b.seviye"><option v-for="s in S.belge_seviyeleri" :key="s">{{ s }}</option></select>
            <button class="btn kucuk hayalet" @click="taslak.zorunlu_belgeler.splice(i,1)"><Ikon ad="sil"/></button></div>
          <button class="btn kucuk" @click="(taslak.zorunlu_belgeler = taslak.zorunlu_belgeler || []).push({tur:'', seviye:'engeller'})">+ Belge</button>
        </div></details>

        <details class="kart"><summary>Zeyilname / değişiklik / YBF onayı <span class="ozet">{{ zeyil.length }} kayıt</span></summary><div class="ic">
          <div v-if="!taslak.id" class="bos">Önce sözleşmeyi kaydedin.</div>
          <table class="metraj" v-if="zeyil.length"><thead><tr><th>Tür</th><th>No</th><th>Tarih</th><th>Durum</th><th>Açıklama</th></tr></thead>
            <tbody><tr v-for="z in zeyil" :key="z.id"><td>{{ z.tur }}</td><td>{{ z.no }}</td><td>{{ z.tarih }}</td><td>{{ z.durum }}</td><td class="kucuk">{{ z.aciklama }} {{ z.not }}</td></tr></tbody></table>
          <div v-if="taslak.id && yeniZ" class="satir">
            <select v-model="yeniZ.tur"><option value="zeyilname">Zeyilname</option><option value="degisiklik_emri">Değişiklik emri</option><option value="ybf_onayi">YBF onayı</option></select>
            <input v-model="yeniZ.no" placeholder="No" style="width:90px"><input type="date" v-model="yeniZ.tarih">
            <select v-model="yeniZ.durum"><option value="taslak">Taslak</option><option value="onaylandi">Onaylandı</option><option value="reddedildi">Reddedildi</option></select>
            <input v-model="yeniZ.aciklama" placeholder="Açıklama" style="flex:1"><button class="btn birincil kucuk" @click="zeyilKaydet">Ekle</button></div>
          <button v-else-if="taslak.id" class="btn kucuk" @click="yeniZ = {tur:'zeyilname', no:'', tarih: new Date().toISOString().slice(0,10), durum:'taslak', aciklama:''}">+ Kayıt</button>
        </div></details>
      </div>
      <div class="form-panel bos" v-else>Soldan bir sözleşme seçin, “+ Yeni sözleşme” ya da “<Ikon ad="indir"/> Tekliften al”.</div>
    </div>
    <TekliftenAl v-if="tekliftenAc" @kapat="tekliftenAc=false" @aktarildi="aktarildi"/>
    <TeklifFarki v-if="farkAc && taslak && taslak.id" :sozlesme="taslak" @kapat="farkAc=false"/>`,
};

/* ---------------------------------------------------------------- Taraflar */
B.TaraflarEkrani = {
  components: { DemoRozet, KuralSetiDuzenleyici: B.KuralSetiDuzenleyici },
  setup() {
    const secili = ref(null), taslak = ref(null), ara = ref(""), kuralAc = ref(null), kurallar = ref([]);
    const kayit = computed(() => Depo.taraflar.find((t) => t.id === secili.value));
    const degisti = computed(() => taslak.value && JSON.stringify(taslak.value) !== JSON.stringify(kayit.value || null));
    const TUR = { isveren: "İşverenler", taseron: "Taşeronlar", idare: "İdareler", cari: "Cariler" };
    const gruplu = computed(() => {
      const g = {};
      for (const t of Depo.taraflar) { if (ara.value && !iceriyor([t.kod, t.unvan, t.kisa].join(" "), ara.value)) continue; (g[t.tur] = g[t.tur] || []).push(t); }
      return g;
    });
    async function kuralYukle() { kurallar.value = await API.get("/api/kayit/kural_setleri"); }
    const kuralSeti = computed(() => taslak.value && kurallar.value.find((k) => k.kademe === "isveren" && k.taraf_id === taslak.value.id));
    const sozSayisi = computed(() => taslak.value ? Depo.sozlesmeler.filter((s) => s.karsi_taraf_id === taslak.value.id).length : 0);
    function sec(t) { if (degisti.value && !confirm("Kaydedilmemiş değişiklikler var. Vazgeçilsin mi?")) return; secili.value = t ? t.id : null; taslak.value = t ? kopya(t) : null; }
    function yeni(tur) { if (degisti.value && !confirm("Kaydedilmemiş değişiklikler var. Vazgeçilsin mi?")) return; secili.value = null; taslak.value = { tur, kod: "", unvan: "", kisa: "", sahis: false, faturali: true, aktif: true }; }
    async function kaydet() {
      try {
        const r = taslak.value.id ? await API.put(`/api/kayit/taraflar/${taslak.value.id}`, taslak.value) : await API.post("/api/kayit/taraflar", taslak.value);
        await depoYukle("taraflar"); secili.value = r.id; taslak.value = kopya(Depo.taraflar.find((t) => t.id === r.id)); bildir("Kaydedildi", "basari");
      } catch (e) { bildir(e.message, "hata", 8000); }
    }
    async function sil() {
      if (!confirm(`${taslak.value.unvan} silinsin mi?`)) return;
      try { await API.sil(`/api/kayit/taraflar/${taslak.value.id}`); await depoYukle("taraflar"); secili.value = null; taslak.value = null; }
      catch (e) { if (e.durum === 409 && confirm(e.message + "\n\nPasif yapılsın mı?")) { taslak.value.aktif = false; await kaydet(); } else if (e.durum !== 409) bildir(e.message, "hata"); }
    }
    function kuralDuzenle() {
      kuralAc.value = kuralSeti.value || { kademe: "isveren", ad: `${taslak.value.kisa || taslak.value.unvan} varsayılanları`, taraf_id: taslak.value.id,
                                           isveren_kod: taslak.value.kod, degerler: {}, kesintiler: [] };
    }
    onMounted(kuralYukle);
    return { Depo, secili, taslak, ara, gruplu, TUR, degisti, sec, yeni, kaydet, sil, kuralSeti, kuralAc, kuralDuzenle, kuralYukle, sozSayisi };
  },
  template: `<div class="ust"><h1>Taraflar</h1><span class="bosluk"></span>
      <template v-if="taslak"><span class="kucuk" v-if="degisti">● kaydedilmedi</span>
        <button class="btn tehlike" v-if="taslak.id" @click="sil"><Ikon ad="sil"/> Sil</button><button class="btn birincil" :disabled="!degisti" @click="kaydet">Kaydet</button></template></div>
    <div class="kutuphane">
      <div class="kayitlar">
        <div class="ara"><input v-model="ara" placeholder="Ara: kod, unvan"><div class="satir"><button class="btn kucuk" @click="yeni('isveren')">+ İşveren</button><button class="btn kucuk" @click="yeni('taseron')">+ Taşeron</button></div></div>
        <ul><template v-for="(liste, tur) in gruplu" :key="tur"><li class="grup">{{ TUR[tur] || tur }}</li>
          <li v-for="t in liste" :key="t.id" :class="{secili: t.id===secili}" :style="t.aktif===false ? 'opacity:.5' : ''" @click="sec(t)">
            <div>{{ t.kisa || t.unvan }} <DemoRozet :k="t"/></div><div class="k">{{ t.kod }}</div></li></template></ul>
      </div>
      <div class="form-panel" v-if="taslak" style="max-width:820px">
        <div class="izgara">
          <label class="alan"><span>Tür</span><select v-model="taslak.tur"><option value="isveren">İşveren</option><option value="taseron">Taşeron</option><option value="idare">İdare</option><option value="cari">Cari</option></select></label>
          <label class="alan"><span>Kod <small>{{ taslak.tur==='taseron' ? 'cari kodu, ör. 03' : 'ör. MA' }}</small></span><input v-model="taslak.kod"></label>
          <label class="alan"><span>Kısa ad</span><input v-model="taslak.kisa"></label>
        </div>
        <label class="alan" style="margin-top:8px"><span>Unvan</span><input v-model="taslak.unvan"></label>
        <label class="alan" style="margin-top:8px" v-if="taslak.tur==='isveren'"><span>Nihai idare</span><input v-model="taslak.nihai_idare"></label>
        <div class="satir" style="margin-top:10px" v-if="taslak.tur==='taseron'">
          <label class="onay"><input type="checkbox" v-model="taslak.sahis"> Şahıs</label>
          <label class="onay"><input type="checkbox" v-model="taslak.faturali"> Faturalı</label>
          <label class="onay"><input type="checkbox" v-model="taslak.vergi_levhasi"> Vergi levhası var</label>
          <label class="onay"><input type="checkbox" v-model="taslak.mukellef"> KDV mükellefi</label></div>
        <div class="satir" style="margin-top:10px"><label class="onay"><input type="checkbox" :checked="taslak.aktif !== false" @change="e => taslak.aktif = e.target.checked"> Aktif</label>
          <span class="kucuk">{{ sozSayisi }} sözleşme</span></div>
        <div v-if="taslak.tur==='isveren' && taslak.id" style="margin-top:16px">
          <h3>Kural seti (işveren varsayılanları)</h3>
          <p class="kucuk" v-if="kuralSeti">{{ (kuralSeti.kesintiler||[]).map(x => x.iptal ? '✕ ' + x.kod : x.kod).join(', ') || 'kesinti yok' }} · {{ Object.keys(kuralSeti.degerler||{}).length }} değer<span v-if="kuralSeti.kaynak"> · kaynak: {{ kuralSeti.kaynak }}</span></p>
          <button class="btn" @click="kuralDuzenle">{{ kuralSeti ? 'Kural setini düzenle' : '+ Kural seti oluştur' }}</button>
        </div>
      </div>
      <div class="form-panel bos" v-else>Soldan bir taraf seçin.</div>
    </div>
    <KuralSetiDuzenleyici v-if="kuralAc" :kayit="kuralAc" @kapat="kuralAc=null" @kaydedildi="kuralYukle"/>`,
};
