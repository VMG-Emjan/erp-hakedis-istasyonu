/* Yeniden kullanılan bileşenler (Teklif İstasyonu bilesenler.js'ten): sayı / fiyat girdisi, modal, sıralama.
   Önizleme paneli ve iki panel düzeni (IkiPanel) çıktılar gelince (H6) eklenecek. */
const B = {};

/* ---------------------------------------------------------------- v-sirala: SortableJS + Vue dizisi */
const siralaDirektifi = {
  mounted(el, binding) {
    el._sortable = Sortable.create(el, {
      handle: ".tutamac", animation: 140, ghostClass: "sortable-ghost",
      onEnd(e) {
        const dizi = el._dizi;
        if (!dizi || e.oldIndex === e.newIndex) return;
        e.from.removeChild(e.item);
        e.from.insertBefore(e.item, e.from.children[e.oldIndex] || null);
        const [x] = dizi.splice(e.oldIndex, 1);
        dizi.splice(e.newIndex, 0, x);
      },
    });
    el._dizi = binding.value;
  },
  updated(el, binding) { el._dizi = binding.value; },
  unmounted(el) { el._sortable && el._sortable.destroy(); },
};

/* ---------------------------------------------------------------- sayı girdisi (TR biçimi) */
B.SayiGirdi = {
  props: { modelValue: [Number, String, null], basamak: { type: Number, default: 2 }, yer: String },
  emits: ["update:modelValue"],
  setup(props, { emit }) {
    const odak = ref(false);
    const ham = ref("");
    const goster = computed(() => odak.value ? ham.value
      : (props.modelValue === null || props.modelValue === undefined || props.modelValue === "" ? "" : sayiBicim(props.modelValue, props.basamak)));
    function giris(e) { ham.value = e.target.value; emit("update:modelValue", sayiCoz(e.target.value)); }
    function odaklan() { odak.value = true; ham.value = props.modelValue == null || props.modelValue === "" ? "" : String(props.modelValue).replace(".", ","); }
    return { goster, giris, odaklan, odak };
  },
  template: `<input type="text" inputmode="decimal" :value="goster" :placeholder="yer" @input="giris" @focus="odaklan" @blur="odak=false" style="text-align:right">`,
};

/* ---------------------------------------------------------------- TL / USD / EUR fiyat girdisi */
B.FiyatGirdi = {
  components: { SayiGirdi: B.SayiGirdi },
  props: { modelValue: Object, aktif: String },
  emits: ["update:modelValue"],
  setup(props, { emit }) {
    function ayarla(pb, v) { emit("update:modelValue", { TL: null, USD: null, EUR: null, ...(props.modelValue || {}), [pb]: v }); }
    return { ayarla, SEMBOL };
  },
  template: `<div class="fiyat-girdi">
    <label v-for="pb in ['TL','USD','EUR']" :key="pb" :class="{aktif: pb===aktif}">
      <SayiGirdi :modelValue="(modelValue||{})[pb]" @update:modelValue="v=>ayarla(pb,v)" :yer="pb" /><b>{{ SEMBOL[pb] }}</b>
    </label></div>`,
};

/* ---------------------------------------------------------------- modal */
B.Modal = {
  props: { baslik: String, genislik: String },
  emits: ["kapat"],
  template: `<div class="modal-arka" @mousedown.self="$emit('kapat')">
    <div class="modal" :style="genislik ? {width: genislik} : {}">
      <header><h2>{{ baslik }}</h2><slot name="baslik"></slot><span class="sag"></span><button class="btn hayalet" @click="$emit('kapat')">✕</button></header>
      <div class="govde"><slot></slot></div>
      <footer v-if="$slots.alt"><slot name="alt"></slot></footer>
    </div></div>`,
};

/* ---------------------------------------------------------------- ekranların ortak yardımcıları */
/* R14: tutar ile simge arasında bölünmez boşluk (“2.050.831,75 / TL” kırılmaz); çok para birimi yalnız “+” önünde satır atlar */
const PARA_ARA = " +\u00a0";
function paraYaz(v, pb) { return v === null || v === undefined ? "—" : `${sayiBicim(v)}\u00a0${SEMBOL[pb] || pb}`; }
function bedelYaz(b) { return Object.entries(b || {}).map(([pb, v]) => paraYaz(v, pb)).join(PARA_ARA) || "—"; }
function gunKaldi(t) { if (!t) return null; return Math.round((new Date(t) - new Date(new Date().toISOString().slice(0, 10))) / 86400000); }
async function tablolar(...adlar) {
  const s = await Promise.all(adlar.map((a) => API.get(`/api/kayit/${a}`)));
  return Object.fromEntries(adlar.map((a, i) => [a, s[i]]));
}
const ETIKET = {
  yon: { idari: "İdari (işveren)", taseron: "Taşeron" },
  form: { ALT_YUKLENICI: "Alt yüklenici", SIPARIS_PO: "Sipariş (PO)", TEKLIF_ONAY: "Teklif onayı", MALZEME_SATIS: "Malzeme satış",
          TASERON_MONTAJ: "Taşeron montaj" },
  durum: { taslak: "Taslak", gonderildi: "Gönderildi", isveren_incelemede: "İşveren inceliyor", duzeltme: "Düzeltme",
           onayli: "Onaylı", faturalandi: "Faturalandı", odendi: "Ödendi", imzali: "İmzalı" },
};
const DemoRozet = { props: { k: Object }, template: `<span v-if="k && k.demo" class="rozet-demo" title="Demo verisi (Ayarlar → Demo verisi)">demo</span>` };

/* ---------------------------------------------------------------- R3: aylık akış bileşenleri */
/* Para birimi başına tutar sözlüğü → "1.200,00 € + 9.000,00 TL" (kur çevrimi yok). */
function paralar(d, bos = "—") { const e = Object.entries(d || {}).filter(([, v]) => v !== null && v !== undefined && Number(v) !== 0);
  return e.length ? e.map(([pb, v]) => paraYaz(Number(v), pb)).join(PARA_ARA) : bos; }
const AY_ADLARI = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
const ayAdi = (a) => { const [y, m] = String(a || "").split("-"); return m ? `${AY_ADLARI[Number(m) - 1]} ${y}` : (a || ""); };
const ayKaydir = (a, d) => { const [y, m] = String(a).split("-").map(Number); const t = new Date(y, m - 1 + d, 1); return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}`; };

/* Aramalı seçim (poz no + tanım): yazarak süz, ↑↓ / Enter / Esc. secenekler: [{deger, etiket, alt, rozet}] */
B.AramaliSecim = {
  props: { modelValue: [String, Number, null], secenekler: Array, yer: String },
  emits: ["update:modelValue"],
  setup(props, { emit }) {
    const acik = ref(false), metin = ref(""), imlec = ref(0);
    const secili = computed(() => (props.secenekler || []).find((s) => s.deger === props.modelValue));
    const suzulmus = computed(() => (props.secenekler || []).filter((s) => !metin.value || iceriyor(`${s.etiket} ${s.alt || ""}`, metin.value)).slice(0, 200));
    function ac() { acik.value = true; metin.value = ""; imlec.value = Math.max(0, suzulmus.value.findIndex((s) => s.deger === props.modelValue)); }
    function sec(s) { if (s) emit("update:modelValue", s.deger); acik.value = false; metin.value = ""; }
    function tus(e) {
      if (!acik.value && ["ArrowDown", "Enter"].includes(e.key)) { ac(); e.preventDefault(); return; }
      if (e.key === "ArrowDown") { imlec.value = Math.min(imlec.value + 1, suzulmus.value.length - 1); e.preventDefault(); }
      else if (e.key === "ArrowUp") { imlec.value = Math.max(imlec.value - 1, 0); e.preventDefault(); }
      else if (e.key === "Enter") { sec(suzulmus.value[imlec.value]); e.preventDefault(); }
      else if (e.key === "Escape") { acik.value = false; }
    }
    watch(metin, () => { imlec.value = 0; });
    const kapat = () => setTimeout(() => { acik.value = false; }, 150);
    return { acik, metin, imlec, secili, suzulmus, ac, sec, tus, kapat };
  },
  template: `<div class="arama aramali">
    <input :value="acik ? metin : (secili ? secili.etiket : '')" :placeholder="secili && acik ? secili.etiket : (yer || 'Ara…')"
      @focus="ac" @click="ac" @input="e => { acik = true; metin = e.target.value }" @keydown="tus" @blur="kapat">
    <div class="arama-sonuc" v-if="acik">
      <div v-for="(s, i) in suzulmus" :key="s.deger" :class="{secili: i === imlec}" @mousedown.prevent="sec(s)">
        <span>{{ s.etiket }}</span><small v-if="s.alt">{{ s.alt }}</small><span v-if="s.rozet" class="rozet verildi" style="margin-left:auto">{{ s.rozet }}</span></div>
      <div v-if="!suzulmus.length" class="kucuk">Eşleşen yok</div>
    </div></div>`,
};

/* Özet kart (video düzeni): başlık · büyük değer · alt satır */
B.OzetKart = {
  props: { baslik: String, deger: String, alt: String, tur: String },
  setup(props) {  // R14: çok para birimli değer (“130.593,68 € + 2.050.831,75 TL”) her para birimi ayrı satırda, kırılmadan
    return { parcalar: computed(() => String(props.deger ?? "").split(/\s\+\s/)) };
  },
  template: `<div class="ozet-kart" :class="tur"><div class="b">{{ baslik }}</div><div class="d" :class="{coklu: parcalar.length > 1}"><span v-for="(p, i) in parcalar" :key="i"><i v-if="i">+ </i>{{ p }}</span></div><div class="a" v-if="alt">{{ alt }}</div><slot></slot></div>`,
};

/* İlerleme çubuğu: oran (0–1+), aşımda kırmızı */
B.Ilerleme = {
  props: { oran: [Number, String, null], yazi: String },
  setup(props) {
    const o = computed(() => (props.oran === null || props.oran === undefined || props.oran === "" ? null : Number(props.oran)));
    return { o, yuzde: (x) => `%${sayiBicim(x * 100, 0)}` };
  },
  template: `<div class="ilerleme" :title="yazi"><div class="cubuk"><i :class="{asim: o > 1}" :style="{width: Math.min(100, Math.max(0, (o || 0) * 100)) + '%'}"></i></div>
    <span class="kucuk">{{ o === null ? '—' : yuzde(o) }}</span><span class="kucuk" v-if="yazi" style="display:block">{{ yazi }}</span></div>`,
};

/* R15 Açılır bölüm: başlık çubuğu (ok · ad · sayı · tek satır özet) + aşağı kayarak açılan içerik (grid 0fr → 1fr). v-model:acik */
B.AcilirBolum = {
  props: { baslik: String, ozet: String, sayi: [Number, String], acik: Boolean, suzgec: String },  // suzgec: bölüm süzgeci etkinse kısa işaret (ör. “4/6”)
  emits: ["update:acik"],
  template: `<section class="acilir-bolum" :class="{acik}">
    <button type="button" class="acilir-baslik" :aria-expanded="acik" @click="$emit('update:acik', !acik)">
      <span class="ok" aria-hidden="true">›</span><span class="ad">{{ baslik }}</span><span v-if="sayi !== undefined && sayi !== null" class="sayi">{{ sayi }}</span>
      <span v-if="suzgec" class="suzgec-isaret" title="Bu bölümde süzgeç var — bazı veriler gizli"><Ikon ad="gelismis"/>{{ suzgec }}</span>
      <span class="ozet" :title="ozet">{{ ozet }}</span></button>
    <div class="acilir-kap"><div class="acilir-ic"><div class="acilir-icerik"><slot></slot></div></div></div></section>`,
};

/* R15b Bölüm süzgeci: “Göster” çipleri (secenekler [[anahtar, etiket]], durum {anahtar: bool}) + yuva (ek süzgeç: seçim kutusu vb.).
   Son açık çip kapatılamaz (bölüm boş kalmasın); “Tümünü göster” varsayılana döner. */
B.BolumSuzgeci = {
  props: { secenekler: Array, durum: Object, degisti: Boolean },
  emits: ["sifirla"],
  setup(props) {
    const degistir = (k) => { const acik = props.secenekler.filter(([a]) => props.durum[a]).length; if (props.durum[k] && acik <= 1) return; props.durum[k] = !props.durum[k]; };
    return { degistir };
  },
  template: `<div class="bolum-suzgeci" role="toolbar" aria-label="Bölüm süzgeci"><span class="suzgec-etiket"><Ikon ad="gelismis"/> Göster</span>
    <div class="cip-grup"><button v-for="[k, a] in secenekler" :key="k" type="button" class="cip" :class="{aktif: durum[k]}" :aria-pressed="!!durum[k]" @click="degistir(k)">{{ a }}</button></div>
    <slot></slot><span class="bosluk"></span>
    <button v-if="degisti" type="button" class="btn kucuk hayalet" @click="$emit('sifirla')">Tümünü göster</button></div>`,
};

/* Sekmeler: [{ad, etiket}] + v-model */
B.Sekmeler = {
  props: { modelValue: String, sekmeler: Array },
  emits: ["update:modelValue"],
  template: `<div class="sekmeler"><button v-for="s in sekmeler" :key="s.ad" :class="{aktif: s.ad === modelValue}" @click="$emit('update:modelValue', s.ad)">
    {{ s.etiket }}<span v-if="s.sayi !== undefined" class="sayi">{{ s.sayi }}</span></button></div>`,
};


/* R14 (Stitch tasarımı): tek renkli çizgi ikonlar (Lucide / Feather biçimi, 24×24, stroke = currentColor). <Ikon ad="sil"/> — app.js'te global kayıtlı.
   Renkli emoji yerine; metin içindeki oklar (→ ↓ ✕ ✔) metin karakteri olarak kalır. */
const IKONLAR = {
  bina: '<rect x="4" y="2" width="16" height="20" rx="2"/><path d="M9 22v-4h6v4M8 6h.01M12 6h.01M16 6h.01M8 10h.01M12 10h.01M16 10h.01M8 14h.01M12 14h.01M16 14h.01"/>',
  belge: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M16 13H8M16 17H8M10 9H8"/>',
  metraj: '<path d="M21.3 15.3a2.4 2.4 0 0 1 0 3.4l-2.6 2.6a2.4 2.4 0 0 1-3.4 0L2.7 8.7a2.41 2.41 0 0 1 0-3.4l2.6-2.6a2.41 2.41 0 0 1 3.4 0z"/><path d="m14.5 12.5 2-2M11.5 9.5l2-2M8.5 6.5l2-2M17.5 15.5l2-2"/>',
  fis: '<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1z"/><path d="M8 8h8M8 12h8M8 16h5"/>',
  grafik: '<path d="M3 3v18h18"/><path d="M18 17V9M13 17V5M8 17v-3"/>',
  kisiler: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
  ayar: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
  veritabani: '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/><path d="M3 12c0 1.66 4 3 9 3s9-1.34 9-3"/>',
  gelismis: '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
  sil: '<path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M10 11v6M14 11v6"/>',
  kilit: '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  yukle: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5M12 3v12"/>',
  indir: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5M12 15V3"/>',
  gonder: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
  tablo: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M3 15h18M9 3v18"/>',
  goz: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  gecmis: '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5M12 7v5l4 2"/>',
  kalem: '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  kaydet: '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><path d="M17 21v-8H7v8M7 3v5h8"/>',
  deney: '<path d="M9 3h6M10 3v6L4.5 19a1.5 1.5 0 0 0 1.3 2h12.4a1.5 1.5 0 0 0 1.3-2L14 9V3"/><path d="M7 15h10"/>',
  baglanti: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
  takvim: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  cuzdan: '<rect x="2" y="6" width="20" height="14" rx="2"/><path d="M2 10h20M16 15h2"/>',
  menu_kapat: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18M16 15l-3-3 3-3"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
};
B.Ikon = {
  props: { ad: String },
  setup() { return { IKONLAR }; },
  template: `<svg class="ikon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" v-html="IKONLAR[ad] || ''"></svg>`,
};
