/* H12 Takip: uyarı panosu (GET /api/takip — tutar ve gün hesapları sunucuda) + teminat / belge / kabul / ceza kayıtları (ekle, düzenle, sil).
   Kayıt yazma genel CRUD (/api/kayit/{tablo}); belgenin sahibi {tablo: "sozlesmeler", id}. */

const TAKIP_FORMLARI = {
  teminatlar: { baslik: "Teminat", alanlar: [
    ["sozlesme_id", "Sözleşme", "sozlesme"], ["tur", "Tür", "secim", { mektup_kesin: "Kesin teminat mektubu", mektup_avans: "Avans teminat mektubu", nakit: "Nakit teminat" }],
    ["banka", "Banka", "metin"], ["no", "Mektup no", "metin"], ["tutar", "Tutar", "sayi"], ["para", "Para", "para"],
    ["vade", "Vade", "tarih"], ["iade_tarihi", "İade tarihi", "tarih"], ["not", "Not", "metin"]] },
  belgeler: { baslik: "Belge", alanlar: [
    ["sozlesme_id", "Sözleşme", "sozlesme"], ["tur", "Tür", "belge"], ["ad", "Ad", "metin"],
    ["gecerlilik_bas", "Geçerlilik başı", "tarih"], ["gecerlilik_bit", "Geçerlilik sonu", "tarih"], ["not", "Not", "metin"]] },
  kabuller: { baslik: "Kabul", alanlar: [
    ["sozlesme_id", "Sözleşme", "sozlesme"], ["tur", "Tür", "secim", { gecici: "Geçici kabul", kesin: "Kesin kabul", idare_gecici: "İdare geçici kabul", idare_kesin: "İdare kesin kabul" }],
    ["plan", "Plan", "tarih"], ["gercek", "Gerçekleşen", "tarih"], ["not", "Not", "metin"]] },
  cezalar: { baslik: "Ceza", alanlar: [
    ["sozlesme_id", "Sözleşme", "sozlesme"], ["yon", "Yön", "secim", { bize_kesilen: "Bize kesilen (işveren)", bizim_kestigimiz: "Bizim kestiğimiz (taşeron)" }],
    ["tur", "Tür", "secim", { gecikme: "Gecikme (gün → hesapta)", isg: "İSG", personel: "Personel", diger: "Diğer" }],
    ["tarih", "Tarih", "tarih"], ["konu", "Konu", "metin"], ["gun", "Gecikme günü", "sayi"], ["adet", "Adet", "sayi"],
    ["birim_bedel", "Birim bedel", "sayi"], ["tekrar_katsayisi", "Tekrar katsayısı", "sayi"], ["tutar", "Tutar (varsa)", "sayi"], ["para", "Para", "para"],
    ["kesilecek_hakedis_no", "Kesilecek hakediş no", "sayi"]] },
};

B.TakipEkrani = {
  components: { DemoRozet, SayiGirdi: B.SayiGirdi, Modal: B.Modal },
  setup() {
    const v = ref(null);
    const filtre = ref("");
    const form = ref(null);  // {tablo, kayit}
    async function yukle() {
      try { v.value = await API.get("/api/takip"); } catch (e) { bildir(e.message, "hata"); }
    }
    onMounted(yukle);
    const soz = (id) => Depo.sozlesmeler.find((s) => s.id === id) || {};
    const sozEtiket = (s) => `${((Depo.projeler.find((p) => p.id === s.proje_id)) || {}).kod || "—"} · ${s.no || s.id}`;
    const uyarilar = computed(() => (v.value ? v.value.uyarilar.filter((u) => !filtre.value || u.sozlesme_id === filtre.value) : []));
    const suz = (liste) => (liste || []).filter((x) => !filtre.value || (x.sozlesme_id || (x.sahip && x.sahip.id)) === filtre.value);
    function ac(tablo, kayit) {
      const k = kayit ? JSON.parse(JSON.stringify(kayit)) : { sozlesme_id: filtre.value || null, para: "TL" };
      if (tablo === "belgeler" && k.sahip) k.sozlesme_id = k.sahip.id;
      form.value = { tablo, kayit: k };
    }
    async function kaydet() {
      const { tablo } = form.value;
      const k = { ...form.value.kayit };
      for (const a of ["belge_id", "durum", "kalan_gun", "sozlesme", "tur_ad", "tutar_hesap", "seviye"]) delete k[a];
      if (tablo === "belgeler") { k.sahip = { tablo: "sozlesmeler", id: k.sozlesme_id }; delete k.sozlesme_id; }
      try {
        if (k.id) await API.put(`/api/kayit/${tablo}/${k.id}`, k);
        else await API.post(`/api/kayit/${tablo}`, k);
        form.value = null;
        await yukle();
        bildir(`${TAKIP_FORMLARI[tablo].baslik} kaydedildi`, "basari");
      } catch (e) { bildir(e.message, "hata"); }
    }
    async function sil() {
      const { tablo, kayit } = form.value;
      if (!kayit.id || !confirm("Kayıt silinsin mi?")) return;
      try { await API.sil(`/api/kayit/${tablo}/${kayit.id}`); form.value = null; await yukle(); } catch (e) { bildir(e.message, "hata"); }
    }
    const SEVIYE = { kirmizi: "hata", sari: "uyari", bilgi: "taslak" };
    const IKON = { teminat: "🛡", belge: "📄", kabul: "🏁", onay_suresi: "⏳", teminat_iadesi: "↩", ceza: "⚖" };
    const BELGE_DURUM = { tamam: "✔ tamam", eksik: "✖ yok", suresi_doldu: "✖ süresi dolmuş", yakinda: "⚠ yakında" };
    return { Depo, v, filtre, form, ac, kaydet, sil, soz, sozEtiket, uyarilar, suz, SEVIYE, IKON, BELGE_DURUM, TAKIP_FORMLARI, paraYaz, sayiBicim, SEMBOL };
  },
  template: `<div class="ust"><h1>Takip</h1><span class="bosluk"></span>
      <select v-model="filtre" style="max-width:280px"><option value="">Tüm sözleşmeler</option>
        <option v-for="s in Depo.sozlesmeler" :key="s.id" :value="s.id">{{ sozEtiket(s) }}</option></select>
      <span class="kucuk" v-if="v">bugün {{ v.bugun }}</span></div>
    <div class="sayfa" v-if="v">
      <div style="display:flex; gap:8px; margin-bottom:8px">
        <span class="rozet hata">{{ v.ozet.kirmizi }} acil</span><span class="rozet uyari">{{ v.ozet.sari }} yaklaşan / eksik</span><span class="rozet taslak">{{ v.ozet.bilgi }} bilgi</span></div>
      <table class="tablo" v-if="uyarilar.length"><thead><tr><th></th><th>Sözleşme</th><th>Uyarı</th><th>Tarih</th><th class="s">Gün</th></tr></thead>
        <tbody><tr v-for="(u, i) in uyarilar" :key="i"><td><span :class="['rozet', SEVIYE[u.seviye]]">{{ IKON[u.tur] || '•' }}</span></td>
          <td>{{ u.sozlesme }}</td><td>{{ u.mesaj }}</td><td>{{ u.tarih || '' }}</td><td class="s">{{ u.kalan_gun ?? '' }}</td></tr></tbody></table>
      <div v-else class="bos">Uyarı yok.</div>

      <h3>Teminat mektupları <button class="btn kucuk" @click="ac('teminatlar')">+ Ekle</button></h3>
      <table class="tablo"><thead><tr><th>Sözleşme</th><th>Tür</th><th>Banka / no</th><th class="s">Tutar</th><th>Vade</th><th class="s">Kalan gün</th><th>İade</th></tr></thead>
        <tbody><tr v-for="t in suz(v.teminatlar)" :key="t.id" class="tik" @click="ac('teminatlar', t)"><td>{{ t.sozlesme }} <DemoRozet :k="t"/></td><td>{{ t.tur_ad }}</td>
          <td>{{ t.banka }} {{ t.no }}</td><td class="s">{{ paraYaz(t.tutar, t.para) }}</td><td>{{ t.vade }}</td><td class="s">{{ t.kalan_gun ?? '' }}</td><td>{{ t.iade_tarihi || '' }}</td></tr></tbody></table>

      <h3>Zorunlu belgeler <button class="btn kucuk" @click="ac('belgeler')">+ Belge ekle</button></h3>
      <table class="tablo"><thead><tr><th>Sözleşme</th><th>Belge</th><th>Seviye</th><th>Durum</th><th class="s">Kalan gün</th></tr></thead>
        <tbody><tr v-for="(b, i) in suz(v.belgeler)" :key="i"><td>{{ b.sozlesme }}</td><td>{{ b.ad }}</td><td>{{ b.seviye }}</td>
          <td><span :class="['rozet', b.durum === 'tamam' ? 'verildi' : b.seviye === 'engeller' && b.durum !== 'yakinda' ? 'hata' : 'uyari']">{{ BELGE_DURUM[b.durum] }}</span></td>
          <td class="s">{{ b.kalan_gun ?? '' }}</td></tr></tbody></table>
      <p class="kucuk">Zorunlu belgeler sözleşmede tanımlanır (engeller / uyarır / gerekmez). “Engeller” seviyesinde eksik belge hakediş onayını durdurur; gerekçeyle geçilebilir (onay kaydına yazılır).</p>

      <h3>Kabuller <button class="btn kucuk" @click="ac('kabuller')">+ Ekle</button></h3>
      <table class="tablo"><thead><tr><th>Sözleşme</th><th>Tür</th><th>Plan</th><th>Gerçekleşen</th><th class="s">Kalan gün</th></tr></thead>
        <tbody><tr v-for="k in suz(v.kabuller)" :key="k.id" class="tik" @click="ac('kabuller', k)"><td>{{ k.sozlesme }}</td><td>{{ k.tur_ad }}</td>
          <td>{{ k.plan }}</td><td>{{ k.gercek || '—' }}</td><td class="s">{{ k.kalan_gun ?? '' }}</td></tr></tbody></table>

      <h3>Cezalar <button class="btn kucuk" @click="ac('cezalar')">+ Ekle</button></h3>
      <table class="tablo"><thead><tr><th>Sözleşme</th><th>Yön</th><th>Tür</th><th>Tarih</th><th>Konu</th><th class="s">Tutar</th><th class="s">Hak. no</th></tr></thead>
        <tbody><tr v-for="c in suz(v.cezalar)" :key="c.id" class="tik" @click="ac('cezalar', c)"><td>{{ c.sozlesme }}</td>
          <td>{{ c.yon === 'bize_kesilen' ? 'Bize kesilen' : 'Taşerona' }}</td><td>{{ c.tur || '' }}</td><td>{{ c.tarih }}</td><td>{{ c.konu }}</td>
          <td class="s">{{ c.tur === 'gecikme' && c.gun ? c.gun + ' gün' : paraYaz(Number(c.tutar_hesap), c.para || 'TL') }}</td><td class="s">{{ c.kesilecek_hakedis_no || '' }}</td></tr></tbody></table>
      <p class="kucuk">Gecikme cezası (gün) hakedişte hesaplanır: gün × günlük oran × sözleşme bedeli, tavanla (kural setindeki “gecikme” kesintisi).</p>
    </div>
    <div class="sayfa bos" v-else>Yükleniyor…</div>

    <Modal v-if="form" :baslik="TAKIP_FORMLARI[form.tablo].baslik + (form.kayit.id ? ' — düzenle' : ' — yeni')" genislik="560px" @kapat="form = null">
      <div class="izgara">
        <label class="alan" v-for="[a, et, tip, sec] in TAKIP_FORMLARI[form.tablo].alanlar" :key="a" :style="tip === 'sozlesme' || a === 'konu' || a === 'not' ? 'grid-column: 1 / -1' : ''">
          <span>{{ et }}</span>
          <select v-if="tip === 'sozlesme'" v-model="form.kayit[a]"><option :value="null">— seçin —</option>
            <option v-for="s in Depo.sozlesmeler" :key="s.id" :value="s.id">{{ sozEtiket(s) }}</option></select>
          <select v-else-if="tip === 'secim'" v-model="form.kayit[a]"><option :value="undefined">—</option><option v-for="(ad, k) in sec" :key="k" :value="k">{{ ad }}</option></select>
          <select v-else-if="tip === 'belge'" v-model="form.kayit[a]"><option v-for="(ad, k) in v.belge_turleri" :key="k" :value="k">{{ ad }}</option></select>
          <select v-else-if="tip === 'para'" v-model="form.kayit[a]"><option v-for="p in ['TL','USD','EUR']" :key="p">{{ p }}</option></select>
          <input v-else-if="tip === 'tarih'" type="date" v-model="form.kayit[a]">
          <SayiGirdi v-else-if="tip === 'sayi'" v-model="form.kayit[a]" :basamak="2"/>
          <input v-else v-model="form.kayit[a]">
        </label>
      </div>
      <template #alt><button class="btn tehlike" v-if="form.kayit.id" @click="sil" style="margin-right:auto"><Ikon ad="sil"/> Sil</button>
        <button class="btn" @click="form = null">Vazgeç</button><button class="btn birincil" @click="kaydet">Kaydet</button></template>
    </Modal>`,
};
