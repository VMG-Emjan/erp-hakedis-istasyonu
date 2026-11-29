/* H4: metraj defteri (yeşil defter), ihzarat, puantaj. Satır miktarı ve toplamlar sunucudan (/api/metraj/onizle, /api/metraj/{id}). */

const GUNLER = Array.from({ length: 31 }, (_, i) => String(i + 1));
const AY_ADI = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
const ayYaz = (a) => { const [y, m] = String(a || "").split("-"); return m ? `${AY_ADI[Number(m) - 1]} ${y}` : a; };
const ayGunSayisi = (a) => { const [y, m] = String(a).split("-").map(Number); return new Date(y, m, 0).getDate(); };

/* ---------------------------------------------------------------- tek kalemin defteri */
B.MetrajKalemi = {
  components: { SayiGirdi: B.SayiGirdi },
  props: { kalem: Object, sozlesmeId: Number, yeniNo: Number, puantajGunu: Number },
  emits: ["kaydedildi"],
  setup(props, { emit }) {
    const temiz = (k) => ({ satirlar: kopya(k.satirlar || []).map((r) => { delete r.miktar; delete r.kilitli; return r; }), ihzarat: kopya(k.ihzarat || []) });
    const t = ref(temiz(props.kalem));
    const ilk = ref(JSON.stringify(t.value));
    const on = ref({ miktarlar: props.kalem.satirlar.map((r) => r.miktar), toplam: props.kalem.olculen });
    const degisti = computed(() => JSON.stringify(t.value) !== ilk.value);
    const kilitli = (r) => (r.ilk_hakedis_no || 1) < props.yeniNo;
    const onizle = debounce(async () => { try { on.value = await API.post("/api/metraj/onizle", { satirlar: t.value.satirlar }); } catch (_) {} }, 300);
    watch(t, onizle, { deep: true });
    function satirEkle() { t.value.satirlar.push({ uid: uidUret(), aciklama: "", benzer: 1, adet: 1, boy: null, katman: "olculen", dusulen: false, kaynak: "olcum", ilk_hakedis_no: props.yeniNo }); }
    function carpanYaz(r, metin) { r.carpanlar = String(metin || "").split(/[;\s]+/).map(sayiCoz).filter((x) => x !== null); if (!r.carpanlar.length) delete r.carpanlar; }
    function ihzaratEkle() { if (!t.value.ihzarat.some((x) => x.hakedis_no === props.yeniNo)) t.value.ihzarat.push({ hakedis_no: props.yeniNo, miktar: 0, not: "" }); }
    async function kaydet() {
      try {
        const k = await API.put(`/api/metraj/${props.sozlesmeId}/${props.kalem.uid}`, t.value);
        t.value = temiz(k); ilk.value = JSON.stringify(t.value); bildir(`${props.kalem.poz_no} metrajı kaydedildi`, "basari"); emit("kaydedildi", k);
      } catch (e) { bildir(e.message, "hata", 9000); }
    }
    function geriAl() { t.value = JSON.parse(ilk.value); }
    const oran = computed(() => props.kalem.sozlesme_miktari ? on.value.toplam / props.kalem.sozlesme_miktari : null);
    return { t, on, degisti, kilitli, satirEkle, carpanYaz, ihzaratEkle, kaydet, geriAl, oran, sayiBicim, yuzdeYazi };
  },
  template: `<details class="kart" :open="degisti || null">
    <summary><b>{{ kalem.poz_no }}</b> {{ kalem.tanim }}
      <span class="ozet">ölçülen {{ sayiBicim(on.toplam, 2) }} · onaylı {{ sayiBicim(kalem.onayli, 2) }} / sözleşme {{ sayiBicim(kalem.sozlesme_miktari, 2) }} {{ kalem.birim }}
        <span v-if="oran !== null" class="rozet" :class="{hata: oran > 1}">{{ yuzdeYazi(oran) }}</span><span v-if="degisti"> ● kaydedilmedi</span></span></summary>
    <div class="ic">
      <div v-if="kalem.fiyat_tipi==='yevmiye'" class="rozet uyari">Yevmiye kalemi: miktar puantajdan gelir — {{ sayiBicim(puantajGunu, 1) }} gün (aşağıdaki Puantaj bölümü).</div>
      <table class="metraj"><thead><tr><th style="width:26%">Açıklama (aks, kot, mahal)</th><th class="s">Benzer</th><th class="s">Adet</th><th class="s">Boy</th><th class="s">En</th><th class="s">Yük.</th>
        <th class="s">Oran</th><th>Çarpan</th><th>Düşülen</th><th>Katman</th><th class="s">Hak.</th><th class="s">Miktar</th><th></th></tr></thead>
        <tbody><tr v-for="(r, i) in t.satirlar" :key="r.uid" :style="r.dusulen ? 'color:var(--vurgu)' : ''">
          <template v-if="kilitli(r)">
            <td><Ikon ad="kilit"/> {{ r.aciklama }}</td><td class="s">{{ sayiBicim(r.benzer, 2) }}</td><td class="s">{{ sayiBicim(r.adet, 2) }}</td><td class="s">{{ sayiBicim(r.boy, 3) }}</td>
            <td class="s">{{ sayiBicim(r.en, 3) }}</td><td class="s">{{ sayiBicim(r.yuk, 3) }}</td><td class="s">{{ sayiBicim(r.oran, 3) }}</td><td class="kucuk">{{ (r.carpanlar||[]).join(' × ') }}</td>
            <td>{{ r.dusulen ? '−' : '' }}</td><td class="kucuk">{{ r.katman === 'onayli' ? 'onaylı' : 'ölçülen' }}</td><td class="s">{{ r.ilk_hakedis_no || 1 }}</td>
            <td class="s"><b>{{ sayiBicim(on.miktarlar[i], 3) }}</b></td><td></td></template>
          <template v-else>
            <td><input v-model="r.aciklama" style="width:100%"></td>
            <td style="width:64px"><SayiGirdi v-model="r.benzer" :basamak="2"/></td><td style="width:64px"><SayiGirdi v-model="r.adet" :basamak="2"/></td>
            <td style="width:84px"><SayiGirdi v-model="r.boy" :basamak="3"/></td><td style="width:74px"><SayiGirdi v-model="r.en" :basamak="3"/></td>
            <td style="width:74px"><SayiGirdi v-model="r.yuk" :basamak="3"/></td><td style="width:64px"><SayiGirdi v-model="r.oran" :basamak="3"/></td>
            <td style="width:80px"><input :value="(r.carpanlar||[]).map(x => sayiBicim(x, 2)).join(' ')" @change="e => carpanYaz(r, e.target.value)" placeholder="7,86" title="Boşlukla ayrılmış çarpanlar (ör. aksesuar kg: 7,86)"></td>
            <td style="text-align:center"><input type="checkbox" v-model="r.dusulen" title="Düşülen satır (boşluk, pencere …)"></td>
            <td><select v-model="r.katman"><option value="olculen">ölçülen</option><option value="onayli">onaylı</option></select></td>
            <td class="s">{{ r.ilk_hakedis_no || 1 }}</td><td class="s"><b>{{ sayiBicim(on.miktarlar[i], 3) }}</b></td>
            <td><button class="btn kucuk hayalet" @click="t.satirlar.splice(i,1)"><Ikon ad="sil"/></button></td></template>
        </tr></tbody>
        <tfoot><tr><td colspan="11">Toplam (kümülatif, ölçülen)</td><td class="s">{{ sayiBicim(on.toplam, 3) }}</td><td></td></tr></tfoot></table>
      <div class="satir"><button class="btn kucuk" @click="satirEkle">+ Satır ({{ yeniNo }} nolu hakedişe)</button>
        <span class="bosluk" style="flex:1"></span><button class="btn kucuk" v-if="degisti" @click="geriAl">Vazgeç</button>
        <button class="btn birincil kucuk" :disabled="!degisti" @click="kaydet">Kaydet</button></div>
      <div><b class="kucuk">İhzarat</b> <span class="kucuk">(hakediş anında sahada bekleyen, monte edilmemiş malzeme — anlık sayım)</span>
        <div v-for="x in t.ihzarat" :key="x.hakedis_no" class="satir sikisik"><span class="kucuk" style="width:110px">{{ x.hakedis_no }} nolu hakediş</span>
          <template v-if="x.hakedis_no < yeniNo"><span><Ikon ad="kilit"/> {{ sayiBicim(x.miktar, 3) }} {{ kalem.birim }}</span><span class="kucuk">{{ x.not }}</span></template>
          <template v-else><SayiGirdi v-model="x.miktar" :basamak="3" style="width:110px"/><span class="kucuk">{{ kalem.birim }}</span><input v-model="x.not" placeholder="not (irsaliye no …)" style="flex:1"></template></div>
        <button class="btn kucuk hayalet" @click="ihzaratEkle" v-if="!t.ihzarat.some(x => x.hakedis_no === yeniNo)">+ {{ yeniNo }} nolu hakedişe ihzarat</button></div>
    </div></details>`,
};

/* ---------------------------------------------------------------- puantaj ızgarası */
B.PuantajIzgarasi = {
  props: { sozlesme: Object },
  setup(props) {
    const oz = ref(null), ay = ref(""), t = ref(null), ilk = ref("");
    const yevmiyeKalemleri = computed(() => (props.sozlesme.kalemler || []).filter((k) => k.fiyat_tipi === "yevmiye"));
    async function yukle(secilecek) {
      oz.value = await API.get(`/api/puantaj/${props.sozlesme.id}`);
      const aylar = oz.value.aylar.map((a) => a.ay);
      ay.value = secilecek || aylar[aylar.length - 1] || new Date().toISOString().slice(0, 7);
      ac();
    }
    function ac() {
      const k = oz.value.aylar.find((a) => a.ay === ay.value);
      t.value = { satirlar: kopya(k ? k.satirlar : []) }; ilk.value = JSON.stringify(t.value);
    }
    const kilitli = computed(() => oz.value && ay.value <= (oz.value.kilitli_son_ay || ""));
    const degisti = computed(() => t.value && JSON.stringify(t.value) !== ilk.value);
    const gunSayisi = computed(() => ayGunSayisi(ay.value));
    function hucre(s, g) { if (kilitli.value) return; const v = (s.gunler || {})[g]; s.gunler = s.gunler || {}; if (!v) s.gunler[g] = 1; else if (v === 1) s.gunler[g] = 0.5; else delete s.gunler[g]; }
    const satirGun = (s) => Object.values(s.gunler || {}).reduce((a, b) => a + b, 0);
    function kisiEkle() { t.value.satirlar.push({ kisi_kod: `P${t.value.satirlar.length + 1}`, kalem_uid: (yevmiyeKalemleri.value[0] || {}).uid, gunler: {} }); }
    async function kaydet() {
      try { oz.value = await API.put(`/api/puantaj/${props.sozlesme.id}/${ay.value}`, t.value); ac(); bildir(`${ayYaz(ay.value)} puantajı kaydedildi`, "basari"); }
      catch (e) { bildir(e.message, "hata", 8000); }
    }
    function ayDegis(yeni) { if (degisti.value && !confirm("Kaydedilmemiş puantaj değişikliği var. Vazgeçilsin mi?")) return; ay.value = yeni; ac(); }
    onMounted(() => yukle());
    watch(() => props.sozlesme.id, () => yukle());
    return { oz, ay, t, yevmiyeKalemleri, kilitli, degisti, gunSayisi, hucre, satirGun, kisiEkle, kaydet, ayDegis, ayYaz, GUNLER, sayiBicim };
  },
  template: `<details class="kart" open v-if="oz && (yevmiyeKalemleri.length || oz.aylar.length)">
    <summary>Puantaj <span class="ozet">yevmiye kalemlerinin günü · tık: 1 → ½ → boş</span></summary><div class="ic">
      <div class="satir"><select :value="ay" @change="e => ayDegis(e.target.value)"><option v-for="a in oz.aylar" :key="a.ay" :value="a.ay">{{ ayYaz(a.ay) }}</option>
          <option v-if="!oz.aylar.some(a => a.ay === ay)" :value="ay">{{ ayYaz(ay) }} (yeni)</option></select>
        <input type="month" @change="e => e.target.value && ayDegis(e.target.value)" title="Yeni ay">
        <span v-if="kilitli" class="rozet"><Ikon ad="kilit"/> onaylı hakediş dönemi</span><span v-if="degisti" class="kucuk">● kaydedilmedi</span></div>
      <div v-for="u in oz.uyarilar" :key="u" class="rozet uyari" style="white-space:normal">{{ u }}</div>
      <div style="overflow:auto"><table class="metraj puantaj"><thead><tr><th>Kişi</th><th>Kalem</th>
          <th v-for="g in GUNLER.slice(0, gunSayisi)" :key="g" class="s">{{ g }}</th><th class="s">Gün</th><th></th></tr></thead>
        <tbody><tr v-for="(s, i) in t.satirlar" :key="i">
          <td style="width:70px"><input v-model="s.kisi_kod" :disabled="kilitli" style="width:60px"></td>
          <td><select v-model="s.kalem_uid" :disabled="kilitli"><option v-for="k in yevmiyeKalemleri" :key="k.uid" :value="k.uid">{{ k.poz_no }}</option></select></td>
          <td v-for="g in GUNLER.slice(0, gunSayisi)" :key="g" class="gun" :class="{dolu: (s.gunler||{})[g] === 1, yarim: (s.gunler||{})[g] === 0.5}" @click="hucre(s, g)">{{ (s.gunler||{})[g] === 0.5 ? '½' : (s.gunler||{})[g] ? '●' : '' }}</td>
          <td class="s"><b>{{ sayiBicim(satirGun(s), 1) }}</b></td>
          <td><button class="btn kucuk hayalet" v-if="!kilitli" @click="t.satirlar.splice(i,1)"><Ikon ad="sil"/></button></td></tr></tbody></table></div>
      <div class="satir" v-if="!kilitli"><button class="btn kucuk" @click="kisiEkle" :disabled="!yevmiyeKalemleri.length">+ Kişi</button>
        <span class="kucuk">Kişi kodu (P1…) — gerçek ad / TC yazılmaz.</span><span style="flex:1"></span>
        <button class="btn birincil kucuk" :disabled="!degisti" @click="kaydet">Puantajı kaydet</button></div>
    </div></details>`,
};

/* ---------------------------------------------------------------- Metraj ekranı */
B.MetrajEkrani = {
  components: { DemoRozet, MetrajKalemi: B.MetrajKalemi, PuantajIzgarasi: B.PuantajIzgarasi },
  setup() {
    const secili = ref(null), d = ref(null), gunler = ref({}), ara = ref("");
    const taraf = (id) => Depo.taraflar.find((t) => t.id === id) || {};
    const proje = (id) => Depo.projeler.find((p) => p.id === id) || {};
    const sozlesme = computed(() => Depo.sozlesmeler.find((s) => s.id === secili.value));
    const gruplu = computed(() => {
      const g = {};
      for (const s of Depo.sozlesmeler.filter((x) => x.akis !== "aylik")) {  // aylık akış: Metraj (ana menü)
        if (ara.value && !iceriyor([s.no, proje(s.proje_id).kod, taraf(s.karsi_taraf_id).kisa, taraf(s.karsi_taraf_id).unvan].join(" "), ara.value)) continue;
        (g[proje(s.proje_id).kod || "—"] = g[proje(s.proje_id).kod || "—"] || []).push(s);
      }
      return g;
    });
    async function yukle() {
      d.value = await API.get(`/api/metraj/${secili.value}`);
      const p = await API.get(`/api/puantaj/${secili.value}`);
      const g = {};
      for (const a of p.aylar) for (const [i, s] of a.satirlar.entries()) g[s.kalem_uid] = (g[s.kalem_uid] || 0) + a.satir_gunleri[i];
      gunler.value = g;
    }
    function sec(s) { secili.value = s.id; d.value = null; yukle(); }
    onMounted(() => { const s = Depo.sozlesmeler.find((x) => x.akis !== "aylik"); if (s) sec(s); });
    return { Depo, secili, d, gunler, ara, gruplu, taraf, sozlesme, sec, yukle, bedelYaz };
  },
  template: `<div class="ust"><h1>Metraj</h1><span class="bosluk"></span><span class="kucuk" v-if="d">son onaylı hakediş: {{ d.son_onayli_no || '—' }} · yeni satırlar {{ d.yeni_satir_no }} nolu hakedişe girer · <Ikon ad="kilit"/> onaylı dönem</span></div>
    <div class="kutuphane">
      <div class="kayitlar"><div class="ara"><input v-model="ara" placeholder="Ara: no, proje, taraf"></div>
        <ul><template v-for="(liste, kod) in gruplu" :key="kod"><li class="grup">{{ kod }}</li>
          <li v-for="s in liste" :key="s.id" :class="{secili: s.id===secili}" @click="sec(s)">
            <div>{{ s.yon==='taseron' ? '↳ ' : '' }}{{ taraf(s.karsi_taraf_id).kisa || taraf(s.karsi_taraf_id).unvan }} <DemoRozet :k="s"/></div><div class="k">{{ s.no }}</div></li></template></ul></div>
      <div class="form-panel" v-if="d && sozlesme">
        <MetrajKalemi v-for="k in d.kalemler" :key="secili + ':' + k.uid" :kalem="k" :sozlesme-id="secili" :yeni-no="d.yeni_satir_no" :puantaj-gunu="gunler[k.uid] || 0" @kaydedildi="yukle"/>
        <PuantajIzgarasi :sozlesme="sozlesme" :key="'p' + secili"/>
      </div>
      <div class="form-panel bos" v-else>Soldan bir sözleşme seçin.</div>
    </div>`,
};
