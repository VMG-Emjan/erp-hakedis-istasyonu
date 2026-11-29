/* H13 Tahsilat: alacaklar (satış faturası ↔ işveren tahsilatı) ve taşeron borçları, yaşlandırma, tahsilat / ödeme girişi.
   Tüm tutar ve gün hesapları sunucuda (GET /api/tahsilat); giriş POST /api/tahsilat (eşleşme verilmezse vade sırasıyla FIFO). */

B.TahsilatEkrani = {
  components: { DemoRozet, SayiGirdi: B.SayiGirdi, Modal: B.Modal },
  setup() {
    const v = ref(null);
    const giris = ref(null);
    async function yukle() {
      try { v.value = await API.get("/api/tahsilat"); } catch (e) { bildir(e.message, "hata"); }
    }
    onMounted(yukle);
    const taraf = (id) => Depo.taraflar.find((t) => t.id === id) || {};
    const KOVA = { vadesi_gelmedi: "Vadesi gelmedi", "0-30": "0–30 gün", "31-60": "31–60 gün", "61-90": "61–90 gün", "90+": "90+ gün", kapandi: "Kapandı" };
    const kovaSinif = (k) => ({ vadesi_gelmedi: "taslak", "0-30": "uyari", "31-60": "uyari", "61-90": "hata", "90+": "hata", kapandi: "verildi" }[k]);
    const para = (x, p) => paraYaz(Number(x), p);
    function ac(yon, kalem) {
      giris.value = { yon, taraf_id: kalem ? kalem.taraf_id : null, para: kalem ? kalem.para : "TL", tarih: new Date().toISOString().slice(0, 10),
                      tutar: kalem ? Number(kalem.kalan) : null, arac: "havale", not: "",
                      eslesme: kalem ? [{ [yon === "tahsilat" ? "fatura_id" : "hakedis_id"]: kalem.fatura_id || kalem.hakedis_id, tutar: Number(kalem.kalan) }] : null };
    }
    async function kaydet() {
      try {
        const g = { ...giris.value };
        if (g.eslesme && g.eslesme.length === 1) g.eslesme[0].tutar = g.tutar;
        const r = await API.post("/api/tahsilat", g);
        giris.value = null;
        await yukle();
        bildir(r.uyari || (g.yon === "tahsilat" ? "Tahsilat kaydedildi" : "Ödeme kaydedildi"), r.uyari ? "uyari" : "basari");
      } catch (e) { bildir(e.message, "hata"); }
    }
    const taraflar = (yon) => Depo.taraflar.filter((t) => (yon === "tahsilat" ? t.tur === "isveren" : t.tur === "taseron"));
    return { Depo, v, giris, ac, kaydet, taraf, KOVA, kovaSinif, para, taraflar };
  },
  template: `<div class="ust"><h1>Tahsilat</h1><span class="bosluk"></span><span class="kucuk" v-if="v">bugün {{ v.bugun }}</span>
      <button class="btn" @click="ac('odeme')">+ Taşeron ödemesi</button><button class="btn birincil" @click="ac('tahsilat')">+ Tahsilat</button></div>
    <div class="sayfa" v-if="v">
      <h3>Alacak yaşlandırması <span class="kucuk">(beklenen = hakedişin net ödeneceği; fatura tutarından avans / teminat / sair düşülmüş)</span></h3>
      <table class="tablo"><thead><tr><th>Para</th><th v-for="k in v.kovalar" :key="k" class="s">{{ KOVA[k] }}</th></tr></thead>
        <tbody><tr v-for="(d, p) in v.alacak_yaslandirma" :key="p"><td><b>{{ p }}</b></td><td v-for="k in v.kovalar" :key="k" class="s">{{ para(d[k], p) }}</td></tr></tbody></table>
      <h3>Alacaklar (satış faturaları)</h3>
      <table class="tablo"><thead><tr><th>Fatura</th><th>Sözleşme / hak.</th><th>İşveren</th><th class="s">Fatura</th><th class="s">Beklenen (net)</th>
        <th class="s">Tahsil</th><th class="s">Kalan</th><th>Vade</th><th></th><th></th></tr></thead>
        <tbody><tr v-for="a in v.alacaklar" :key="a.fatura_id"><td>{{ a.no }} <DemoRozet :k="a"/><div class="kucuk">{{ a.tarih }}</div></td>
          <td>{{ a.sozlesme }} · {{ a.hakedis_no }}</td><td>{{ taraf(a.taraf_id).kisa || taraf(a.taraf_id).unvan }}</td>
          <td class="s">{{ para(a.fatura_tutari, a.para) }}</td><td class="s">{{ para(a.beklenen, a.para) }}</td><td class="s">{{ para(a.tahsil, a.para) }}</td>
          <td class="s"><b>{{ para(a.kalan, a.para) }}</b></td><td :title="a.vade_notu">{{ a.vade }}<div class="kucuk">{{ a.vade_notu }}</div></td>
          <td><span :class="['rozet', kovaSinif(a.kova)]">{{ KOVA[a.kova] }}<template v-if="a.gecikme_gun > 0 && a.kova !== 'kapandi'"> · {{ a.gecikme_gun }} g</template></span></td>
          <td><button class="btn kucuk" v-if="Number(a.kalan) > 0" @click="ac('tahsilat', a)">Tahsil</button></td></tr></tbody></table>

      <h3>Taşeron borçları <span class="kucuk">(net ödenecek; vade onayı izleyen ayın 25'i)</span></h3>
      <table class="tablo" v-if="v.borclar.length"><thead><tr><th>Sözleşme / hak.</th><th>Taşeron</th><th class="s">Net ödenecek</th><th class="s">Ödenen</th><th class="s">Kalan</th><th>Vade</th><th></th><th></th></tr></thead>
        <tbody><tr v-for="b in v.borclar" :key="b.hakedis_id + b.para"><td>{{ b.sozlesme }} · {{ b.no }} <DemoRozet :k="b"/></td>
          <td>{{ taraf(b.taraf_id).kisa || taraf(b.taraf_id).unvan }}</td><td class="s">{{ para(b.beklenen, b.para) }}</td><td class="s">{{ para(b.odenen, b.para) }}</td>
          <td class="s"><b>{{ para(b.kalan, b.para) }}</b></td><td>{{ b.vade }}</td>
          <td><span :class="['rozet', kovaSinif(b.kova)]">{{ KOVA[b.kova] }}</span></td>
          <td><button class="btn kucuk" v-if="Number(b.kalan) > 0" @click="ac('odeme', b)">Öde</button></td></tr></tbody></table>
      <div v-else class="bos">Onaylı taşeron hakedişi yok.</div>
    </div>
    <div class="sayfa bos" v-else>Yükleniyor…</div>

    <Modal v-if="giris" :baslik="giris.yon === 'tahsilat' ? 'Tahsilat' : 'Taşeron ödemesi'" genislik="480px" @kapat="giris = null">
      <div class="izgara">
        <label class="alan" style="grid-column: 1 / -1"><span>{{ giris.yon === 'tahsilat' ? 'İşveren' : 'Taşeron' }}</span>
          <select v-model="giris.taraf_id"><option :value="null">— seçin —</option>
            <option v-for="t in taraflar(giris.yon)" :key="t.id" :value="t.id">{{ t.kod }} · {{ t.kisa || t.unvan }}</option></select></label>
        <label class="alan"><span>Tarih</span><input type="date" v-model="giris.tarih"></label>
        <label class="alan"><span>Araç</span><select v-model="giris.arac"><option v-for="a in ['havale','cek','dbs','senet','nakit']" :key="a">{{ a }}</option></select></label>
        <label class="alan"><span>Tutar</span><SayiGirdi v-model="giris.tutar" :basamak="2"/></label>
        <label class="alan"><span>Para</span><select v-model="giris.para"><option v-for="p in ['TL','USD','EUR']" :key="p">{{ p }}</option></select></label>
        <label class="alan" style="grid-column: 1 / -1"><span>Not</span><input v-model="giris.not"></label>
      </div>
      <p class="kucuk">{{ giris.eslesme ? 'Seçili kaleme eşlenir.' : 'Eşleşme verilmedi: tarafın açık kalemlerine vade sırasıyla (FIFO) dağıtılır.' }}</p>
      <template #alt><button class="btn" @click="giris = null">Vazgeç</button><button class="btn birincil" @click="kaydet">Kaydet</button></template>
    </Modal>`,
};
