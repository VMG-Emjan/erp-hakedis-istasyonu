/* H14 Rapor: proje brüt marjı (idari gelir − taşeron hakedişi), aylık nakit projeksiyonu, muhasebe dışa aktarımı (taslak fiş CSV / XLSX).
   Tüm tutarlar sunucuda (GET /api/rapor/…); ekran yalnız gösterir. */

B.RaporEkrani = {
  components: { DemoRozet },
  setup() {
    const marj = ref(null), nakit = ref(null), fis = ref(null);
    const aralik = ref({ bas: "", bit: "" });
    async function yukle() {
      try {
        [marj.value, nakit.value] = await Promise.all([API.get("/api/rapor/marj"), API.get("/api/rapor/nakit")]);
      } catch (e) { bildir(e.message, "hata"); }
    }
    async function fisOnizle() {
      const q = new URLSearchParams({ ...(aralik.value.bas ? { bas: aralik.value.bas } : {}), ...(aralik.value.bit ? { bit: aralik.value.bit } : {}) });
      try { fis.value = await API.get(`/api/rapor/muhasebe?${q}`); } catch (e) { bildir(e.message, "hata"); }
    }
    const indir = (bicim) => {
      const q = new URLSearchParams({ bicim, ...(aralik.value.bas ? { bas: aralik.value.bas } : {}), ...(aralik.value.bit ? { bit: aralik.value.bit } : {}) });
      return `/api/rapor/muhasebe?${q}`;
    };
    onMounted(yukle);
    const para = (x, p) => (x === null || x === undefined || x === "" ? "—" : paraYaz(Number(x), p));
    const yuzde = (x) => (x === null || x === undefined ? "—" : `%${sayiBicim(Number(x) * 100, 1)}`);
    const SUTUN = (s) => (s === "gecikmis" ? "Gecikmiş" : s === "sonra" ? "Sonra" : s);
    return { marj, nakit, fis, aralik, fisOnizle, indir, para, yuzde, SUTUN, sayiBicim };
  },
  template: `<div class="ust"><h1>Rapor</h1><span class="bosluk"></span><span class="kucuk" v-if="marj">bugün {{ marj.bugun }}</span></div>
    <div class="sayfa">
      <h3>Proje brüt marjı <span class="kucuk">(son onaylı hakedişlerin kümülatif A'sı)</span></h3>
      <table class="tablo" v-if="marj"><thead><tr><th>Proje</th><th>İdari gelir</th><th>Taşeron maliyeti</th><th class="s">Gelir (TL, tahmini)</th>
        <th class="s">Maliyet (TL)</th><th class="s">Brüt marj (TL)</th><th class="s">Oran</th></tr></thead>
        <tbody><template v-for="p in marj.projeler" :key="p.proje"><tr><td><b>{{ p.proje }}</b> <DemoRozet :k="p"/><div class="kucuk">{{ p.ad }}</div></td>
          <td><div v-for="(v, pb) in p.gelir" :key="pb">{{ para(v, pb) }}</div></td><td><div v-for="(v, pb) in p.gider" :key="pb">{{ para(v, pb) }}</div><span class="kucuk" v-if="p.not">{{ p.not }}</span></td>
          <td class="s">{{ para(p.tl_gelir, 'TL') }}</td><td class="s">{{ para(p.tl_gider, 'TL') }}</td><td class="s"><b>{{ para(p.tl_marj, 'TL') }}</b></td><td class="s">{{ yuzde(p.tl_marj_orani) }}</td></tr>
          <tr v-if="p.kalemler.length"><td colspan="7" style="background:#fafaf8"><table class="metraj"><thead><tr><th>Taşeron kalemi</th><th>İdari poz</th><th class="s">İdari BF</th><th class="s">Taşeron BF</th><th class="s">Birim marj</th><th class="s">Oran</th></tr></thead>
            <tbody><tr v-for="(k, i) in p.kalemler" :key="i"><td>{{ k.taseron_sozlesme }} · {{ k.poz }} {{ k.tanim }}</td><td>{{ k.idari_poz }}</td>
              <td class="s">{{ para(k.idari_bf, k.para) }}</td><td class="s">{{ para(k.taseron_bf, k.para) }}</td><td class="s">{{ para(k.birim_marj, k.para) }}</td><td class="s">{{ yuzde(k.marj_orani) }}</td></tr></tbody></table></td></tr></template></tbody></table>
      <p class="kucuk" v-if="marj">{{ marj.not }}</p>

      <h3>Nakit projeksiyonu <span class="kucuk">(alacak / borç kalanı vade ayına göre)</span></h3>
      <template v-if="nakit"><table class="tablo" v-for="(t, pb) in nakit.tablo" :key="pb" style="margin-bottom:8px">
        <thead><tr><th>{{ pb }}</th><th v-for="s in nakit.sutunlar" :key="s" class="s">{{ SUTUN(s) }}</th></tr></thead>
        <tbody><tr><td>Giriş (tahsilat)</td><td v-for="s in nakit.sutunlar" :key="s" class="s">{{ Number(t[s].giris) ? para(t[s].giris, pb) : '' }}</td></tr>
          <tr><td>Çıkış (taşeron)</td><td v-for="s in nakit.sutunlar" :key="s" class="s">{{ Number(t[s].cikis) ? para(t[s].cikis, pb) : '' }}</td></tr>
          <tr style="font-weight:600"><td>Net</td><td v-for="s in nakit.sutunlar" :key="s" class="s">{{ Number(t[s].net) ? para(t[s].net, pb) : '' }}</td></tr></tbody></table></template>

      <h3>Muhasebe dışa aktarımı <span class="kucuk">(TASLAK yevmiye fişleri — hesap kodları muhasebe teyidi bekler)</span></h3>
      <div style="display:flex; gap:8px; align-items:flex-end; flex-wrap:wrap">
        <label class="alan"><span>Başlangıç</span><input type="date" v-model="aralik.bas"></label>
        <label class="alan"><span>Bitiş</span><input type="date" v-model="aralik.bit"></label>
        <button class="btn" @click="fisOnizle">Önizle</button>
        <a class="btn" :href="indir('csv')">⬇ CSV (Excel, ;)</a><a class="btn birincil" :href="indir('xlsx')">⬇ XLSX</a></div>
      <table class="tablo" v-if="fis" style="margin-top:8px"><thead><tr><th>Tarih</th><th>Fiş</th><th>Belge</th><th>Hesap</th><th>Cari</th><th>Açıklama</th>
        <th class="s">Borç</th><th class="s">Alacak</th><th>Para</th><th class="s">TL borç</th><th class="s">TL alacak</th></tr></thead>
        <tbody><tr v-for="(s, i) in fis.satirlar" :key="i"><td>{{ s.tarih }}</td><td>{{ s.fis }}</td><td>{{ s.belge }}</td><td>{{ s.hesap }}</td><td>{{ s.cari }}</td>
          <td class="kucuk">{{ s.aciklama }}</td><td class="s">{{ Number(s.borc) ? sayiBicim(Number(s.borc)) : '' }}</td><td class="s">{{ Number(s.alacak) ? sayiBicim(Number(s.alacak)) : '' }}</td>
          <td>{{ s.para }}</td><td class="s">{{ Number(s.tl_borc) ? sayiBicim(Number(s.tl_borc)) : '' }}</td><td class="s">{{ Number(s.tl_alacak) ? sayiBicim(Number(s.tl_alacak)) : '' }}</td></tr></tbody></table>
    </div>`,
};
