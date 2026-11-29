/* R4 Aylık yarı manuel akış: Metraj (proje → sözleşme → ay → aramalı “imalatın cinsi” → o ayın ölçü satırları) ve Hakedişler (ay kayıtları).
   R7 (2026-10-01): metraj ÜRETİM verisidir — hakedişe kendiliğinden geçmez; hakediş miktarı Hakedişler ekranında elle (bu ay) girilir,
   üretim orada ipucu olarak görünür. Önceki / birikmiş / kalan / aşım ve hesap SUNUCUDA (/api/aylik/…). Onay akışı sözleşmeleri Gelişmiş'te. */

const aylikSozlesmeler = () => Depo.sozlesmeler.filter((s) => (!Depo.secim.proje_id || s.proje_id === Depo.secim.proje_id) && s.aktif !== false);
const sozEtiket = (s) => {
  const t = Depo.taraflar.find((x) => x.id === s.karsi_taraf_id) || {};
  return `${s.yon === "taseron" ? "Taşeron" : "İdari"} · ${t.kisa || t.unvan || "—"} · ${s.no || "numarasız"}`;
};

/* ---------------------------------------------------------------- ay seçici (‹ ay ›) */
B.AySecici = {
  props: { modelValue: String },
  emits: ["update:modelValue"],
  setup(props, { emit }) { return { kaydir: (d) => emit("update:modelValue", ayKaydir(props.modelValue || buAy(), d)), ayAdi }; },
  template: `<div class="satir sikisik"><button class="btn kucuk" @click="kaydir(-1)" title="Önceki ay">‹</button>
    <input type="month" :value="modelValue" @change="e => e.target.value && $emit('update:modelValue', e.target.value)" style="width:150px">
    <button class="btn kucuk" @click="kaydir(1)" title="Sonraki ay">›</button></div>`,
};

/* ---------------------------------------------------------------- METRAJ */
B.AylikMetrajEkrani = {
  components: { SayiGirdi: B.SayiGirdi, Modal: B.Modal, AramaliSecim: B.AramaliSecim, AySecici: B.AySecici, Ilerleme: B.Ilerleme },
  setup() {
    const oz = ref(null), on = ref(null), t = ref([]), ilk = ref("[]"), kopyaAc = ref(null);
    if (!Depo.secim.ay) Depo.secim.ay = buAy();
    const sozlesmeler = computed(aylikSozlesmeler);
    const s = computed(() => Depo.sozlesmeler.find((x) => x.id === Depo.secim.sozlesme_id) || null);
    const aylik = computed(() => !!s.value && s.value.akis === "aylik");
    const degisti = computed(() => JSON.stringify(t.value) !== ilk.value);
    kirliKaydi("metraj", () => degisti.value);
    const kalem = computed(() => ((s.value || {}).kalemler || []).find((k) => k.uid === Depo.secim.poz_uid) || null);
    const poz = (uid) => ((on.value || oz.value || {}).pozlar || []).find((p) => p.uid === uid);
    const secenekler = computed(() => ((s.value || {}).kalemler || []).map((k) => {
      const p = ((oz.value || {}).pozlar || []).find((x) => x.uid === k.uid);
      return { deger: k.uid, etiket: `${k.poz_no || "—"} — ${k.tanim || ""}`, alt: k.birim, rozet: p && Number(p.uretim.bu) ? "bu ay" : "" };
    }));
    // R8: ölçü satırı yalnız açıklama + miktar (`benzer` alanı; eksi = düşülen). Eski çarpanlı / düşülenli satır, sunucunun hesapladığı
    // işaretli miktarla tek değere indirgenir (toplam değişmez); yalnız açıklamalı satır başlık olarak kalır.
    const OLCU_ALANLARI = ["adet", "boy", "en", "yuk", "oran", "carpanlar", "dusulen"];
    const temiz = (rs) => kopya(rs || []).map((r) => {
      const eski = OLCU_ALANLARI.some((a) => r[a] !== undefined && r[a] !== null && r[a] !== false && !(Array.isArray(r[a]) && !r[a].length));
      if (eski) { r.benzer = r.miktar === null || r.miktar === undefined ? null : Number(r.miktar); for (const a of OLCU_ALANLARI) delete r[a]; }
      delete r.miktar; return r;
    });
    async function yukle() {
      on.value = null;
      if (!aylik.value) { oz.value = null; t.value = []; ilk.value = "[]"; return; }
      try { oz.value = await API.get(`/api/aylik/${s.value.id}/${Depo.secim.ay}`); } catch (e) { bildir(e.message, "hata"); oz.value = null; }
      if (kalem.value === null && s.value.kalemler && s.value.kalemler.length && !Depo.secim.poz_uid) Depo.secim.poz_uid = s.value.kalemler[0].uid;
      satirlariAl();
    }
    function satirlariAl() { t.value = temiz(((oz.value || {}).olcu || {})[Depo.secim.poz_uid]); ilk.value = JSON.stringify(t.value); on.value = null; }
    function degistir(alan, deger) {
      if (degisti.value && !confirm("Bu pozun kaydedilmemiş ölçüleri kaybolacak. Devam?")) return false;
      Depo.secim[alan] = deger; return true;
    }
    const sozSec = (id) => { if (degistir("sozlesme_id", id)) { Depo.secim.poz_uid = null; yukle(); } };
    const aySec = (a) => { if (degistir("ay", a)) yukle(); };
    const pozSec = (uid) => { if (uid !== Depo.secim.poz_uid && degistir("poz_uid", uid)) satirlariAl(); };
    const onizle = debounce(async () => {
      if (!aylik.value || !kalem.value) return;
      try { on.value = await API.post(`/api/aylik/${s.value.id}/${Depo.secim.ay}/onizle`, { kalem_uid: kalem.value.uid, satirlar: t.value }); } catch (_) {}
    }, 300);
    watch(t, () => { if (degisti.value) onizle(); else on.value = null; }, { deep: true });
    const satirMiktar = (r) => { const x = ((on.value || oz.value || {}).olcu || {})[Depo.secim.poz_uid] || []; const m = x.find((y) => y.uid === r.uid); return m ? m.miktar : null; };
    function satirEkle() { t.value.push({ uid: uidUret(), aciklama: "", benzer: null }); }
    async function kaydet() {
      try {
        oz.value = await API.put(`/api/aylik/${s.value.id}/${Depo.secim.ay}/metraj/${kalem.value.uid}`, { satirlar: t.value });
        satirlariAl(); depoYukle("hakedisler");
        bildir(`${kalem.value.poz_no} · ${ayAdi(Depo.secim.ay)} üretim ölçüsü kaydedildi (hakediş miktarı Hakedişler ekranında girilir)`, "basari");
      } catch (e) { bildir(e.message, "hata", 9000); }
    }
    const geriAl = () => { t.value = JSON.parse(ilk.value); };
    const ayToplam = computed(() => t.value.reduce((a, r) => a + (Number(r.benzer) || 0), 0));
    const ayinPozlari = computed(() => ((on.value || oz.value || {}).pozlar || []).filter((p) => Number(p.uretim.bu) || p.uid === Depo.secim.poz_uid));

    // idari ↔ taşeron ölçü kopyası (eşlenmiş pozlar)
    const kaynaklar = computed(() => {
      if (!s.value || !kalem.value) return [];
      const l = [];
      for (const e of kalem.value.esleme || []) {  // taşeron → idari
        const ks = Depo.sozlesmeler.find((x) => x.id === e.sozlesme_id); const kk = ks && (ks.kalemler || []).find((x) => x.uid === e.kalem_uid);
        if (kk) l.push({ sid: ks.id, uid: kk.uid, etiket: `${sozEtiket(ks)} · ${kk.poz_no} ${kk.tanim}` });
      }
      for (const ks of Depo.sozlesmeler.filter((x) => x.proje_id === s.value.proje_id && x.id !== s.value.id)) {  // idari ← taşeron
        for (const kk of ks.kalemler || []) if ((kk.esleme || []).some((e) => e.sozlesme_id === s.value.id && e.kalem_uid === kalem.value.uid))
          l.push({ sid: ks.id, uid: kk.uid, etiket: `${sozEtiket(ks)} · ${kk.poz_no} ${kk.tanim}` });
      }
      return l;
    });
    async function kopyaOnizle() {
      const k = kopyaAc.value;
      try {
        const r = await API.post(`/api/aylik/${s.value.id}/${Depo.secim.ay}/kopyala`, { hedef_uid: kalem.value.uid, kaynak_sozlesme_id: k.kaynak.sid, kaynak_uid: k.kaynak.uid,
                                                                                        kaynak_ay: k.ay, onizleme: true });
        k.liste = r.eklenecek.map((x) => ({ ...x, sec: true })); k.atlanan = r.atlanan; k.uyarilar = r.uyarilar;
      } catch (e) { bildir(e.message, "hata", 7000); }
    }
    async function kopyaYap() {
      const k = kopyaAc.value;
      try {
        const r = await API.post(`/api/aylik/${s.value.id}/${Depo.secim.ay}/kopyala`, { hedef_uid: kalem.value.uid, kaynak_sozlesme_id: k.kaynak.sid, kaynak_uid: k.kaynak.uid,
          kaynak_ay: k.ay, satir_uidleri: k.liste.filter((x) => x.sec).map((x) => x.kopya_kaynagi.satir_uid) });
        oz.value = r; satirlariAl(); kopyaAc.value = null; bildir(`${r.eklenen} satır kopyalandı${r.atlanan.length ? ` · ${r.atlanan.length} satır zaten vardı` : ""}`, "basari");
      } catch (e) { bildir(e.message, "hata", 7000); }
    }
    function kopyaBaslat() {
      if (degisti.value) { bildir("Önce bu pozun ölçülerini kaydedin", "uyari"); return; }
      kopyaAc.value = { kaynak: kaynaklar.value[0], ay: Depo.secim.ay, liste: null, atlanan: [], uyarilar: [] };
    }
    onMounted(() => {
      if (!s.value || (Depo.secim.proje_id && s.value.proje_id !== Depo.secim.proje_id)) Depo.secim.sozlesme_id = (sozlesmeler.value.find((x) => x.akis === "aylik") || {}).id || null;
      yukle();
    });
    watch(() => Depo.secim.proje_id, () => { Depo.secim.sozlesme_id = (sozlesmeler.value.find((x) => x.akis === "aylik") || {}).id || null; Depo.secim.poz_uid = null; yukle(); });
    return { Depo, oz, on, t, sozlesmeler, s, aylik, degisti, kalem, poz, secenekler, sozSec, aySec, pozSec, satirMiktar, satirEkle,
             kaydet, geriAl, ayToplam, ayinPozlari, kaynaklar, kopyaAc, kopyaBaslat, kopyaOnizle, kopyaYap, sozEtiket, ayAdi, sayiBicim, paralar };
  },
  template: `<div class="ust"><h1>Metraj (üretim)</h1><span class="kucuk">aylık üretim ölçüsü — her ay yalnız o ay yapılan iş; hakedişe kendiliğinden geçmez</span><span class="bosluk"></span>
      <template v-if="kalem"><span class="kucuk" v-if="degisti">● kaydedilmedi</span><button class="btn" v-if="degisti" @click="geriAl">Vazgeç</button>
        <button class="btn birincil" :disabled="!degisti" @click="kaydet">Kaydet</button></template></div>
    <div class="sayfa">
      <div v-if="!Depo.secim.proje_id" class="bos">Soldaki menüden proje seçin.</div>
      <template v-else>
      <div class="secim-cubugu">
        <label class="alan"><span>Sözleşme</span><select :value="Depo.secim.sozlesme_id" @change="e => sozSec(Number(e.target.value) || null)" style="min-width:280px">
          <option :value="null">— seçin —</option>
          <option v-for="x in sozlesmeler" :key="x.id" :value="x.id" :disabled="x.akis !== 'aylik'">{{ sozEtiket(x) }}{{ x.akis !== 'aylik' ? ' (onay akışı — Gelişmiş)' : '' }}</option></select></label>
        <label class="alan"><span>Ay</span><AySecici :modelValue="Depo.secim.ay" @update:modelValue="aySec"/></label>
        <label class="alan" style="flex:1; min-width:300px" v-if="aylik"><span>İmalatın cinsi</span>
          <AramaliSecim :modelValue="Depo.secim.poz_uid" @update:modelValue="pozSec" :secenekler="secenekler" yer="Poz no ya da imalat adıyla ara…"/></label>
      </div>
      <div v-if="s && !aylik" class="bos">Bu sözleşme eski onay akışında. Metraj defteri: <a href="#/gelismis/metraj">Gelişmiş → Metraj defteri</a>.</div>
      <div v-else-if="aylik && !s.kalemler.length" class="bos">Sözleşmede poz yok — önce Sözleşmeler → Birim Fiyat Listesi.</div>
      <div v-else-if="kalem" class="iki-sutun">
        <div class="panel">
          <div class="satir" style="margin-bottom:6px"><b>{{ kalem.poz_no }}</b><span>{{ kalem.tanim }}</span><span class="rozet">{{ kalem.birim }}</span>
            <span class="kucuk">BF {{ paralar(poz(kalem.uid) && poz(kalem.uid).bf) }}</span><span class="bosluk" style="flex:1"></span>
            <button class="btn kucuk" v-if="kaynaklar.length" @click="kopyaBaslat" title="Eşlenmiş pozun ölçü satırlarını kopyala">⇄ Kopyala</button></div>
          <div class="kucuk" style="margin-bottom:4px">{{ ayAdi(Depo.secim.ay) }} — yalnız bu ayın üretimi: açıklama + miktar. Düşülecek iş için eksi miktar yazın (ör. −12,5); miktarsız satır başlıktır.</div>
          <table class="metraj"><thead><tr><th>Açıklama (aks, kot, mahal)</th><th class="s" style="width:160px">Miktar ({{ kalem.birim }})</th><th style="width:40px"></th></tr></thead>
            <tbody><tr v-for="(r, i) in t" :key="r.uid" :style="Number(r.benzer) < 0 ? 'color:var(--vurgu)' : ''">
              <td><input v-model="r.aciklama" style="width:100%"><span v-if="r.kopya_kaynagi" class="kucuk" title="Eşlenmiş pozdan kopya">⇄</span></td>
              <td><SayiGirdi v-model="r.benzer" :basamak="3"/></td>
              <td><button class="btn kucuk hayalet" @click="t.splice(i, 1)"><Ikon ad="sil"/></button></td></tr></tbody>
            <tfoot><tr><td class="s">Bu ay toplam</td><td class="s"><b>{{ sayiBicim(ayToplam, 3) }}</b></td><td></td></tr></tfoot></table>
          <button class="btn kucuk" style="margin-top:6px" @click="satirEkle">+ Satır</button>
        </div>
        <div>
          <div class="panel" v-if="poz(kalem.uid)"><h3>{{ kalem.poz_no }} üretim özeti <span class="kucuk" v-if="on">(kaydedilmemiş önizleme)</span></h3>
            <table class="ozet-tablo"><tbody>
              <tr><td>Bu ay üretim</td><td class="s"><b>{{ sayiBicim(poz(kalem.uid).uretim.bu, 3) }}</b> {{ kalem.birim }}</td></tr>
              <tr><td>Önceki aylar</td><td class="s">{{ sayiBicim(poz(kalem.uid).uretim.onceki, 3) }}</td></tr>
              <tr class="vurgu"><td>Birikmiş üretim</td><td class="s">{{ sayiBicim(poz(kalem.uid).uretim.birikmis, 3) }}</td></tr>
              <tr><td>Hakedişe giren (birikmiş)</td><td class="s">{{ sayiBicim(poz(kalem.uid).miktar.yapilan, 3) }}</td></tr>
              <tr :class="{kesinti: Number(poz(kalem.uid).uretim.fark) < 0}"><td>Hakedişe girmemiş üretim</td>
                <td class="s" :class="{'uretim-fark': Number(poz(kalem.uid).uretim.fark) > 0}">{{ sayiBicim(poz(kalem.uid).uretim.fark, 3) }}</td></tr>
              <tr><td>Sözleşme (güncel kapsam)</td><td class="s">{{ sayiBicim(poz(kalem.uid).miktar.guncel, 3) }}</td></tr>
              <tr><td>Üretime göre kalan</td><td class="s">{{ sayiBicim(Math.max(Number(poz(kalem.uid).miktar.guncel) - Number(poz(kalem.uid).uretim.birikmis), 0), 3) }}</td></tr>
              <tr><td>Bu ay üretim tutarı</td><td class="s">{{ paralar(poz(kalem.uid).tutar.uretim_bu, '0') }}</td></tr>
            </tbody></table>
            </div>
          <div class="panel"><h3>{{ ayAdi(Depo.secim.ay) }} — diğer pozlar</h3>
            <table class="ozet-tablo"><tbody><tr v-for="p in ayinPozlari" :key="p.uid" :style="p.uid === Depo.secim.poz_uid ? 'font-weight:700' : 'cursor:pointer'" @click="pozSec(p.uid)">
              <td>{{ p.poz_no }} <span class="kucuk">{{ p.tanim }}</span></td><td class="s">{{ sayiBicim(p.uretim.bu, 2) }} {{ p.birim }}</td></tr></tbody></table>
            <div v-if="!ayinPozlari.length" class="kucuk">Bu ay henüz ölçü yok.</div>
            <div class="kucuk" style="margin-top:6px">→ <a href="#/hakedisler">{{ ayAdi(Depo.secim.ay) }} hakedişi</a> (miktar orada elle girilir; “Üretimden doldur” ile aktarılır)</div></div>
        </div>
      </div>
      <div v-else-if="aylik" class="bos">Yukarıdan “İmalatın cinsi”ni seçin.</div>
      </template>
    </div>
    <Modal v-if="kopyaAc" baslik="Ölçü satırlarını kopyala" genislik="720px" @kapat="kopyaAc = null">
      <p class="kucuk">Eşlenmiş pozun ölçüleri bu poza YENİ satır olarak eklenir; mevcut satırlar değişmez, daha önce kopyalanan atlanır, kaynak sonradan değişirse buradaki satır değişmez.</p>
      <div class="izgara"><label class="alan" style="grid-column: 1 / -1"><span>Kaynak poz</span><select v-model="kopyaAc.kaynak"><option v-for="k in kaynaklar" :key="k.sid + k.uid" :value="k">{{ k.etiket }}</option></select></label>
        <label class="alan"><span>Kaynak ay</span><input type="month" v-model="kopyaAc.ay"></label></div>
      <button class="btn" @click="kopyaOnizle">Satırları getir</button>
      <table class="metraj" v-if="kopyaAc.liste" style="margin-top:8px"><thead><tr><th></th><th>Açıklama</th><th class="s">Miktar</th></tr></thead>
        <tbody><tr v-for="x in kopyaAc.liste" :key="x.uid"><td><input type="checkbox" v-model="x.sec"></td><td>{{ x.aciklama }}</td><td class="s">{{ sayiBicim(x.miktar, 3) }}</td></tr></tbody></table>
      <p class="kucuk" v-if="kopyaAc.liste && kopyaAc.atlanan.length">{{ kopyaAc.atlanan.length }} satır daha önce kopyalanmış (atlandı).</p>
      <p class="rozet uyari" v-for="u in kopyaAc.uyarilar" :key="u">{{ u }}</p>
      <template #alt><button class="btn" @click="kopyaAc = null">Vazgeç</button><button class="btn birincil" :disabled="!kopyaAc.liste || !kopyaAc.liste.some(x => x.sec)" @click="kopyaYap">Kopyala</button></template>
    </Modal>`,
};

/* ---------------------------------------------------------------- HAKEDİŞLER (aylık kayıtlar; R7: miktar ELLE, üretim ipucu) */
const OZET_SATIRLARI = { imalat: "İmalat", ihzarat: "İhzarat", ilave: "İlave işler", A: "Hakediş tutarı (KDV hariç)", kdv_dahil: "KDV dahil", fatura: "Fatura tutarı",
                         kesinti_toplami: "Kesinti toplamı", net: "Net", odenecek: "Ödenecek tutar" };
const hakedisTaslagi = (k) => ({ no: k.no, tarih: k.tarih, not: k.not || "", ek_kesintiler: kopya(k.ek_kesintiler || []),
  miktarlar: Object.fromEntries((k.satirlar || []).filter((r) => r.bu_ay !== undefined && r.bu_ay !== null).map((r) => [r.kalem_uid, r.bu_ay])) });

B.AylikHakedisEkrani = {
  components: { SayiGirdi: B.SayiGirdi, Modal: B.Modal, Ilerleme: B.Ilerleme, DemoRozet },
  setup() {
    const listeler = ref({}), oz = ref(null), on = ref(null), taslak = ref(null), ilk = ref("null"), gecmisAc = ref(null), onizlemeAc = ref(false), yeniAy = ref(null);
    const sozlesmeler = computed(() => aylikSozlesmeler().filter((s) => s.akis === "aylik"));
    const s = computed(() => Depo.sozlesmeler.find((x) => x.id === Depo.secim.sozlesme_id) || null);
    const degisti = computed(() => JSON.stringify(taslak.value) !== ilk.value);
    kirliKaydi("hakedis", () => degisti.value);
    // R10: sol liste üç açılır bölüm — İdari · İdariye bağlı taşeron · Bağımsız taşeron
    const bolumler = computed(() => {
      const a = sozlesmeAgaci(sozlesmeler.value);
      // R12: iki bölüm — İdari · Taşeron (önce idariye bağlılar, sonra bağımsızlar; her birinde bağlı olduğu idari / “bağımsız” yazar)
      return [{ ad: "idari", baslik: "İdari", sozlesmeler: a.idari.map((g) => g.s) },
              { ad: "taseron", baslik: "Taşeron", sozlesmeler: [...a.idari.flatMap((g) => g.taseronlar), ...a.bagimsiz] }];
    });
    const kapali = ref({});
    const bolumDegis = (ad) => { kapali.value = { ...kapali.value, [ad]: !kapali.value[ad] }; };
    const ustNo = (x) => (Depo.sozlesmeler.find((y) => y.id === x.ust_sozlesme_id) || {}).no;
    const tarafKisa = (x) => { const k = Depo.taraflar.find((y) => y.id === x.karsi_taraf_id) || {}; return k.kisa || k.unvan || "—"; };
    // R11: bölüm içinde her sözleşme de açılır / kapanır (varsayılan: yalnız seçili sözleşme açık)
    const sozAcik = ref({});
    const sozAcikMi = (x) => (sozAcik.value[x.id] === undefined ? x.id === Depo.secim.sozlesme_id : sozAcik.value[x.id]);
    const sozDegis = (x) => { sozAcik.value = { ...sozAcik.value, [x.id]: !sozAcikMi(x) }; };
    // R11: birim fiyatı girilmemiş (0) poz — tutar hesaplanmaz; neden açıkça söylenir
    const fiyatsiz = (r) => !Object.values(r.bf || {}).some((v) => Number(v));
    const fiyatsizSayi = computed(() => satirlar.value.filter(fiyatsiz).length);
    const fiyatsizMiktarli = computed(() => satirlar.value.filter((r) => fiyatsiz(r) && Number(r.miktar.bu)).length);
    const sozlesmeyeGit = () => { location.hash = "#/sozlesmeler"; };
    const g = computed(() => on.value || oz.value);  // görünen: kaydedilmemiş önizleme ya da kayıt
    async function listeYukle() {
      const l = {};
      await Promise.all(sozlesmeler.value.map(async (x) => { try { l[x.id] = (await API.get(`/api/aylik/${x.id}`)).aylar; } catch (_) { l[x.id] = []; } }));
      listeler.value = l;
    }
    function taslakAl() { taslak.value = hakedisTaslagi(oz.value.kayit); ilk.value = JSON.stringify(taslak.value); on.value = null; }
    async function ac() {
      oz.value = null; on.value = null; taslak.value = null; ilk.value = "null";
      if (!s.value || s.value.akis !== "aylik" || !Depo.secim.ay) return;
      try { oz.value = await API.get(`/api/aylik/${s.value.id}/${Depo.secim.ay}`); taslakAl(); } catch (e) { bildir(e.message, "hata"); }
    }
    function sec(sid, ay) {
      if (degisti.value && !confirm("Kaydedilmemiş değişiklikler kaybolacak. Devam?")) return;
      Object.assign(Depo.secim, { sozlesme_id: sid, ay }); gecmisAc.value = null; ac();
    }
    const onizle = debounce(async () => {
      if (!s.value || !oz.value || !degisti.value) return;
      try { on.value = await API.post(`/api/aylik/${s.value.id}/${Depo.secim.ay}/hakedis-onizle`, taslak.value); } catch (_) {}
    }, 350);
    watch(taslak, () => { if (degisti.value) onizle(); else on.value = null; }, { deep: true });
    async function kaydet() {
      const miktarlar = Object.fromEntries(((s.value || {}).kalemler || []).map((k) => [k.uid, taslak.value.miktarlar[k.uid] ?? null]));
      try {
        oz.value = await API.put(`/api/aylik/${s.value.id}/${Depo.secim.ay}/bilgiler`, { ...taslak.value, miktarlar });
        taslakAl(); listeYukle(); depoYukle("hakedisler"); bildir("Hakediş kaydedildi", "basari");
      } catch (e) { bildir(e.message, "hata", 8000); }
    }
    const geriAl = () => { taslak.value = JSON.parse(ilk.value); on.value = null; };
    async function gecmisGoster() { try { gecmisAc.value = await API.get(`/api/aylik/${s.value.id}/${Depo.secim.ay}/gecmis`); } catch (e) { bildir(e.message, "hata"); } }
    // yeni ay / sil
    function yeniAyAc(x) {
      if (degisti.value && !confirm("Kaydedilmemiş değişiklikler kaybolacak. Devam?")) return;
      const l = listeler.value[x.id] || [];
      yeniAy.value = { sozlesme: x, ay: l.length ? ayKaydir(l[l.length - 1].ay, 1) : buAy() };
    }
    async function yeniAyKaydet() {
      const v = yeniAy.value;
      if (!/^\d{4}-\d{2}$/.test(v.ay || "")) { bildir("Ay seçin", "uyari"); return; }
      ilk.value = JSON.stringify(taslak.value);  // onaylandı: açık taslak bırakılır
      if ((listeler.value[v.sozlesme.id] || []).some((a) => a.ay === v.ay)) { yeniAy.value = null; sec(v.sozlesme.id, v.ay); return; }
      try {
        await API.post(`/api/aylik/${v.sozlesme.id}/${v.ay}`, {});
        yeniAy.value = null; await listeYukle(); Object.assign(Depo.secim, { sozlesme_id: v.sozlesme.id, ay: v.ay }); await ac();
        bildir(`${ayAdi(v.ay)} hakedişi açıldı — pozların bu ay miktarını girin`, "basari");
      } catch (e) { bildir(e.message, "hata", 7000); }
    }
    async function sil() {
      const k = oz.value.kayit;
      if (!confirm(`${k.no}. Hakediş (${ayAdi(k.ay)}) silinsin mi? Sonraki ayların “önceki” değerleri yeniden hesaplanır.`)) return;
      try {
        await API.sil(`/api/aylik/${s.value.id}/${k.ay}`); await listeYukle(); depoYukle("hakedisler");
        const l = listeler.value[s.value.id] || []; if (l.length) Depo.secim.ay = l[l.length - 1].ay; await ac(); bildir("Silindi", "basari");
      } catch (e) { bildir(e.message, "hata", 8000); }
    }
    // tablo
    const satirlar = computed(() => (g.value ? g.value.agac.satirlar : []));
    const poz = (uid) => ((g.value || {}).pozlar || []).find((p) => p.uid === uid) || {};
    const uretimBu = (uid) => Number(((poz(uid).uretim) || {}).bu || 0);
    const gruplar = computed(() => { const x = {}; for (const r of satirlar.value) (x[r.grup || "sozlesme"] = x[r.grup || "sozlesme"] || []).push(r); return x; });
    const paraKalemleri = computed(() => Object.entries((g.value && g.value.agac.paralar) || {}));
    const tutarBu = (r) => Object.fromEntries(Object.entries(r.tutar || {}).map(([p, v]) => [p, v.bu]));
    const kesintiMi = (k) => !!k.tip;
    const satirAd = (k) => (k.tip || ["kdv", "kdv_net", "vergi_kaybi"].includes(k.kod) ? k.ad : OZET_SATIRLARI[k.kod] || k.ad);
    const bos = (v) => v === null || v === undefined || v === "";
    const uretimdenAl = (uid) => { taslak.value.miktarlar[uid] = uretimBu(uid); };
    const uretimVar = computed(() => !!taslak.value && satirlar.value.some((r) => uretimBu(r.uid) && bos(taslak.value.miktarlar[r.uid])));
    function uretimdenDoldur() { for (const r of satirlar.value) if (uretimBu(r.uid) && bos(taslak.value.miktarlar[r.uid])) uretimdenAl(r.uid); }
    const acik = ref({});  // R8: açılan poz satırları (o ayın metraj detayı)
    const ac_kapa = (uid) => { acik.value = { ...acik.value, [uid]: !acik.value[uid] }; };
    const olcu = (uid) => ((g.value || {}).olcu || {})[uid] || [];
    const hepsiAcik = computed(() => satirlar.value.length > 0 && satirlar.value.every((r) => acik.value[r.uid]));
    const hepsini = () => { const d = !hepsiAcik.value; acik.value = Object.fromEntries(satirlar.value.map((r) => [r.uid, d])); };
    const farkli = (uid) => !!uretimBu(uid) && !bos(taslak.value.miktarlar[uid]) && Math.abs(Number(taslak.value.miktarlar[uid]) - uretimBu(uid)) > 1e-9;
    // fatura (idari; onay adımı yok — sahte onay yazılmaz, kayıt “kayıtlı” kalır)
    const fat = ref(null);
    async function faturaAc() {
      try {
        const r = await API.get(`/api/hakedis/${oz.value.kayit.id}/fatura`);
        fat.value = { taslaklar: r.taslaklar, faturalar: r.faturalar, giris: Object.fromEntries(r.taslaklar.map((x) => [x.para, { no: "", tarih: new Date().toISOString().slice(0, 10), kur: (x.kur || {}).deger || null }])) };
      } catch (e) { bildir(e.message, "hata", 7000); }
    }
    async function faturaKes(pb) {
      const x = fat.value.giris[pb];
      try { await API.post(`/api/hakedis/${oz.value.kayit.id}/fatura`, { para: pb, no: x.no, tarih: x.tarih, kur: pb === "TL" ? null : x.kur }); bildir(`${pb} faturası kaydedildi`, "basari"); await ac(); await faturaAc(); }
      catch (e) { bildir(e.message, "hata", 8000); }
    }
    const kesintiEkle = () => taslak.value.ek_kesintiler.push({ uid: uidUret(), aciklama: "", para: Object.keys((oz.value && oz.value.agac.paralar) || { TL: 1 })[0] || "TL", tutar: null });
    onMounted(async () => {
      if (!s.value || s.value.akis !== "aylik" || (Depo.secim.proje_id && s.value.proje_id !== Depo.secim.proje_id)) Depo.secim.sozlesme_id = (sozlesmeler.value[0] || {}).id || null;
      await listeYukle();
      const l = listeler.value[Depo.secim.sozlesme_id] || [];
      if (!l.some((a) => a.ay === Depo.secim.ay) && l.length) Depo.secim.ay = l[l.length - 1].ay;
      ac();
    });
    watch(() => Depo.secim.proje_id, async () => { Depo.secim.sozlesme_id = (sozlesmeler.value[0] || {}).id || null; await listeYukle(); ac(); });
    const GRUP = { sozlesme: "SÖZLEŞME POZLARI", ilave: "İLAVE İŞLER", ybf: "YBF", zeyilname: "ZEYİLNAME", tutanak: "TUTANAK", yardimci: "YARDIMCI İŞLER" };
    return { fat, faturaAc, faturaKes, Depo, listeler, oz, on, g, taslak, degisti, gecmisAc, onizlemeAc, sozlesmeler, s, sec, kaydet, geriAl, gecmisGoster, satirlar, poz,
             gruplar, paraKalemleri, tutarBu, kesintiMi, satirAd, kesintiEkle, GRUP, sozEtiket, ayAdi, paralar, paraYaz, sayiBicim, S: computed(() => Depo.sabitler || {}),
             yeniAy, yeniAyAc, yeniAyKaydet, sil, bolumler, kapali, bolumDegis, ustNo, tarafKisa, sozAcikMi, sozDegis, fiyatsiz, fiyatsizSayi, fiyatsizMiktarli, sozlesmeyeGit, uretimBu, uretimdenAl, uretimdenDoldur, uretimVar, farkli, acik, ac_kapa, olcu, hepsiAcik, hepsini };
  },
  template: `<div class="ust"><h1>Hakedişler</h1><span class="kucuk">aylık kayıtlar — pozların bu ay miktarı elle girilir (metraj = üretim, ipucu)</span><span class="bosluk"></span>
      <template v-if="oz && !oz.kayit.sanal"><span class="kucuk" v-if="degisti">● kaydedilmedi</span><button class="btn" v-if="degisti" @click="geriAl">Vazgeç</button>
        <button class="btn" :disabled="degisti" @click="onizlemeAc = true"><Ikon ad="goz"/> Önizleme</button>
        <a class="btn" :class="{pasif: degisti}" :href="degisti ? null : '/api/hakedis/' + oz.kayit.id + '/excel'"><Ikon ad="tablo"/> Excel</a>
        <a class="btn" :class="{pasif: degisti}" :href="degisti ? null : '/api/hakedis/' + oz.kayit.id + '/pdf'" target="_blank"><Ikon ad="belge"/> PDF</a>
        <button class="btn" @click="gecmisGoster"><Ikon ad="gecmis"/> Geçmiş</button>
        <button class="btn" v-if="s && s.yon === 'idari'" :disabled="degisti" @click="faturaAc" title="Para birimi başına e-fatura bilgisi"><Ikon ad="fis"/> Fatura</button>
        <button class="btn tehlike" :disabled="degisti" @click="sil" title="Bu ayın hakedişini sil"><Ikon ad="sil"/></button>
        <button class="btn birincil" :disabled="!degisti" @click="kaydet">Kaydet</button></template></div>
    <div class="kutuphane dar">
      <div class="kayitlar">
        <div v-if="!Depo.secim.proje_id" class="bos">Soldaki menüden proje seçin.</div>
        <ul><template v-for="b in bolumler" :key="b.ad">
          <li class="bolum-baslik" :class="{acik: !kapali[b.ad]}" @click="bolumDegis(b.ad)"><span class="ok">▸</span>{{ b.baslik }}<span class="sayi">{{ b.sozlesmeler.length }}</span></li>
          <li class="bolum-govde"><div class="detay-kap" :class="{acik: !kapali[b.ad]}"><div class="detay-ic"><ul>
            <li v-if="!b.sozlesmeler.length" class="kucuk bos-satir">bu bölümde sözleşme yok</li>
            <template v-for="x in b.sozlesmeler" :key="x.id"><li class="grup soz-baslik" :class="{acik: sozAcikMi(x), secili_soz: x.id === Depo.secim.sozlesme_id}" @click="sozDegis(x)">
                <span class="ok">▸</span><span class="soz-ad" :title="sozEtiket(x)"><b>{{ tarafKisa(x) }}</b>
                  <small>{{ x.no || 'numarasız' }}<template v-if="b.ad === 'taseron'"> · {{ ustNo(x) ? '↳ ' + ustNo(x) : 'bağımsız' }}</template> · {{ (listeler[x.id] || []).length }} ay</small></span>
                <button class="btn kucuk" @click.stop="yeniAyAc(x)" title="Bu sözleşmeye yeni ay hakedişi aç">+ Yeni ay</button></li>
              <li class="bolum-govde"><div class="detay-kap" :class="{acik: sozAcikMi(x)}"><div class="detay-ic"><ul>
                <li v-for="a in (listeler[x.id] || [])" :key="a.ay" :class="{secili: x.id === Depo.secim.sozlesme_id && a.ay === Depo.secim.ay}" @click="sec(x.id, a.ay)">
                  <div>{{ a.no }}. Hakediş · {{ ayAdi(a.ay) }}</div><div class="k">{{ paralar(a.odenecek, '0') }}</div></li>
                <li v-if="!(listeler[x.id] || []).length" class="kucuk" style="cursor:default">henüz ay yok</li>
              </ul></div></div></li></template>
          </ul></div></div></li></template></ul>
      </div>
      <div class="form-panel" v-if="oz && taslak">
        <div v-if="oz.kayit.sanal" class="bos">{{ ayAdi(Depo.secim.ay) }} için hakediş yok — soldan “+ Yeni ay” ile açın.</div>
        <template v-else>
        <div class="satir" style="align-items:baseline; margin-bottom:8px"><h2 style="margin:0; font-size:18px">{{ oz.kayit.no }}. Hakediş · {{ ayAdi(oz.kayit.ay) }}</h2>
          <span class="rozet verildi">Kayıtlı</span><DemoRozet :k="oz.kayit"/><span class="kucuk">{{ sozEtiket(s) }}</span>
          <span class="kucuk" v-if="on">· kaydedilmemiş önizleme</span></div>
        <div class="izgara" style="margin-bottom:10px">
          <label class="alan"><span>Hakediş no</span><SayiGirdi v-model="taslak.no" :basamak="0"/></label>
          <label class="alan"><span>Hakediş tarihi</span><input type="date" v-model="taslak.tarih"></label>
          <label class="alan"><span>Dönem</span><input :value="ayAdi(oz.kayit.ay)" disabled></label>
          <label class="alan" style="grid-column: span 2"><span>Açıklama / not</span><input v-model="taslak.not"></label>
        </div>
        <div v-for="f in g.fatura_farklari" :key="f.no + f.para" class="rozet hata" style="white-space:normal; margin-bottom:4px">Kesilmiş fatura {{ f.no }} ({{ f.para }}) matrahı {{ paraYaz(Number(f.fatura_matrah), f.para) }};
          güncel hesap {{ paraYaz(Number(f.guncel_matrah), f.para) }} — fark {{ paraYaz(Number(f.fark), f.para) }}. Fatura değiştirilmedi; fark sonraki faturada ya da fiyat farkı / iade faturasıyla düzeltilir.</div>
        <div v-if="oz.faturalar.length" class="kucuk" style="margin-bottom:6px">Faturalar: <span v-for="f in oz.faturalar" :key="f.no">{{ f.no }} ({{ f.para }}, {{ f.tarih }}) </span></div>
        <div v-for="u in g.agac.uyarilar" :key="u" class="rozet uyari" style="white-space:normal; margin-bottom:4px">{{ u }}</div>
        <div v-if="fiyatsizSayi" class="rozet hata" style="white-space:normal; margin-bottom:6px; display:block">
          {{ fiyatsizSayi }} pozun birim fiyatı girilmemiş (0){{ fiyatsizMiktarli ? ' — ' + fiyatsizMiktarli + ' tanesine bu ay miktar yazıldı ama tutarı 0 hesaplanıyor' : '' }}.
          Birim fiyatı <a href="#/sozlesmeler" @click.prevent="sozlesmeyeGit">Sözleşmeler → Birim Fiyat Listesi</a>'nden girin{{ s && s.yon === 'taseron' && s.ust_sozlesme_id ? ' (bağlı taşeronda yalnız fiyat girilir; pozlar idariden gelir)' : '' }}.</div>
        <div class="panel"><div class="satir" style="margin-bottom:6px"><h3 style="margin:0">İmalat Kalemleri</h3>
            <span class="kucuk">“Bu ay” kutusuna o ay hakedişe girecek miktarı yazın; altındaki gri sayı metrajdaki üretimdir (↓ ile aktarılır).</span>
            <span class="bosluk" style="flex:1"></span><button class="btn kucuk" @click="hepsini">{{ hepsiAcik ? '− Tümünü kapat' : '+ Tümünü aç' }}</button>
            <button class="btn kucuk" :disabled="!uretimVar" @click="uretimdenDoldur" title="Boş kutulara bu ayın üretimini yaz">↓ Üretimden doldur (boşlar)</button></div>
          <table class="metraj"><thead><tr><th>Poz</th><th>İmalat</th><th class="s">Birim fiyat</th><th class="s">Sözleşme</th><th class="s">Önceki</th><th class="s">Bu ay</th>
            <th class="s">Toplam</th><th class="s">Bu ay tutar</th><th class="s">Kalan</th><th class="s">Aşım</th></tr></thead>
            <tbody><template v-for="(rs, gr) in gruplar" :key="gr"><tr><td colspan="10" class="kucuk"><b>{{ GRUP[gr] || gr }}</b> · {{ rs.length }} poz</td></tr>
              <template v-for="r in rs" :key="r.uid"><tr :style="Number(r.miktar.bu) ? '' : 'color:var(--soluk)'">
                <td style="white-space:nowrap"><button class="ac-kapa" :class="{acik: acik[r.uid]}" @click="ac_kapa(r.uid)" :title="acik[r.uid] ? 'Metraj detayını kapat' : 'Bu ayın metraj (üretim) satırlarını göster'">{{ acik[r.uid] ? '−' : '+' }}</button>{{ r.poz_no }}</td><td class="imalat">{{ r.tanim }} <span class="kucuk">{{ r.birim }}</span></td><td class="s kucuk"><span v-if="fiyatsiz(r)" class="fiyat-yok" title="Birim fiyat girilmemiş — tutar 0">fiyat yok</span><template v-else>{{ paralar(r.bf) }}</template></td>
                <td class="s">{{ sayiBicim(poz(r.uid).miktar && poz(r.uid).miktar.guncel, 2) }}</td><td class="s">{{ sayiBicim(r.miktar.onceki, 2) }}</td>
                <td class="s bu-ay" :class="{farkli: farkli(r.uid)}"><SayiGirdi v-model="taslak.miktarlar[r.uid]" :basamak="2" yer="0"/>
                  <div class="uretim" v-if="uretimBu(r.uid)" :title="'Bu ay metrajdaki üretim: ' + sayiBicim(uretimBu(r.uid), 3)">üretim {{ sayiBicim(uretimBu(r.uid), 2) }}
                    <button class="btn kucuk hayalet" @click="uretimdenAl(r.uid)" title="Üretimi bu ay miktarına yaz">↓</button></div></td>
                <td class="s"><b>{{ sayiBicim(r.miktar.toplam, 2) }}</b></td><td class="s kucuk">{{ paralar(tutarBu(r), '') }}</td>
                <td class="s">{{ sayiBicim(poz(r.uid).miktar && poz(r.uid).miktar.kalan, 2) }}</td>
                <td class="s" :style="poz(r.uid).miktar && Number(poz(r.uid).miktar.asim) ? 'color:var(--vurgu); font-weight:600' : ''">{{ poz(r.uid).miktar && Number(poz(r.uid).miktar.asim) ? sayiBicim(poz(r.uid).miktar.asim, 2) : '' }}</td>
                </tr>
                <tr class="detay-satir" :class="{acik: acik[r.uid]}"><td colspan="10"><div class="detay-kap"><div class="detay-ic"><div class="detay-icerik">
                  <div class="kucuk" style="margin-bottom:4px"><b>{{ r.poz_no }}</b> · {{ ayAdi(oz.kayit.ay) }} metraj (üretim) satırları</div>
                  <table class="detay-tablo" v-if="olcu(r.uid).length"><thead><tr><th>Açıklama</th><th class="s">Miktar ({{ r.birim }})</th></tr></thead>
                    <tbody><tr v-for="x in olcu(r.uid)" :key="x.uid" :style="x.miktar < 0 ? 'color:var(--vurgu)' : ''"><td>{{ x.aciklama || '—' }}</td><td class="s">{{ sayiBicim(x.miktar, 3) }}</td></tr></tbody>
                    <tfoot><tr><td class="s">Bu ay üretim</td><td class="s"><b>{{ sayiBicim(uretimBu(r.uid), 3) }}</b></td></tr></tfoot></table>
                  <div v-else class="kucuk">Bu ay bu poz için metraj girilmemiş — <a href="#/metraj">Metraj</a> ekranından eklenir.</div>
                </div></div></div></td></tr></template></template></tbody></table>
        </div>
        <div class="ozet-izgara">
          <div class="panel" v-for="[p, x] in paraKalemleri" :key="p"><h3>Hakediş Özeti ({{ p }})</h3>
            <table class="ozet-tablo"><tbody>
              <template v-for="k in x.kalemler" :key="k.kod">
                <template v-if="k.kod === 'A'">
                  <tr><td>Kümülatif imalat</td><td class="s">{{ paraYaz(Number(k.toplam), p) }}</td></tr>
                  <tr><td>Önceki hakedişler</td><td class="s">−{{ paraYaz(Number(k.onceki), p) }}</td></tr>
                  <tr class="vurgu"><td>Bu dönem (KDV hariç)</td><td class="s">{{ paraYaz(Number(k.bu), p) }}</td></tr></template>
                <tr v-else-if="!['imalat', 'net', 'fatura'].includes(k.kod) && (Number(k.bu) || k.kod === 'odenecek')" :class="{kesinti: kesintiMi(k), vurgu: k.kod === 'odenecek'}">
                  <td>{{ satirAd(k) }}<div class="kucuk" v-if="k.aciklamalar && k.aciklamalar.length">{{ k.aciklamalar.join(', ') }}</div></td>
                  <td class="s">{{ kesintiMi(k) ? '−' : '' }}{{ paraYaz(Number(k.bu), p) }}</td></tr></template>
            </tbody></table>
            <div class="kucuk" v-if="x.avans" style="margin-top:6px">Avans: verilen {{ paraYaz(Number(x.avans.verilen), p) }} · kalan {{ paraYaz(Number(x.avans.kalan), p) }}</div></div>
          <div class="panel"><h3>Aya özel diğer kesintiler</h3><div class="kucuk">Yalnız bu ayın hakedişinden düşülür (yemek, yakıt, ceza …).</div>
            <div v-for="(x, i) in taslak.ek_kesintiler" :key="x.uid" class="satir sikisik kesinti-satiri" style="margin-top:4px"><input v-model="x.aciklama" placeholder="açıklama (ör. yemek, yakıt)">
              <SayiGirdi v-model="x.tutar" :basamak="2" style="width:110px"/><select v-model="x.para" style="width:70px"><option v-for="pb in S.para_birimleri" :key="pb">{{ pb }}</option></select>
              <button class="btn kucuk hayalet" @click="taslak.ek_kesintiler.splice(i, 1)"><Ikon ad="sil"/></button></div>
            <button class="btn kucuk hayalet" style="margin-top:4px" @click="kesintiEkle">+ Kesinti</button></div>
        </div>
        </template>
      </div>
      <div class="form-panel bos" v-else>{{ sozlesmeler.length ? 'Soldan bir ay seçin ya da “+ Yeni ay” ile açın.' : 'Bu projede aylık akış sözleşmesi yok.' }}</div>
    </div>
    <Modal v-if="yeniAy" baslik="Yeni ay hakedişi" genislik="420px" @kapat="yeniAy = null">
      <p class="kucuk">{{ sozEtiket(yeniAy.sozlesme) }} — seçilen ay için boş hakediş açılır; pozların bu ay miktarını tabloya girersiniz.</p>
      <label class="alan"><span>Ay</span><input type="month" v-model="yeniAy.ay"></label>
      <template #alt><button class="btn" @click="yeniAy = null">Vazgeç</button><button class="btn birincil" @click="yeniAyKaydet">Aç</button></template>
    </Modal>
    <Modal v-if="onizlemeAc && oz" :baslik="oz.kayit.no + '. Hakediş — önizleme'" genislik="96vw" @kapat="onizlemeAc = false">
      <iframe :src="'/api/hakedis/' + oz.kayit.id + '/onizleme'" style="width:100%; height:78vh; border:0; background:#fff"></iframe></Modal>
    <Modal v-if="fat" baslik="Fatura (para birimi başına)" genislik="min(760px, 96vw)" @kapat="fat = null">
      <div v-for="x in fat.taslaklar" :key="x.para" class="panel"><h3>{{ x.para }} · {{ x.aciklama }}</h3>
        <table class="ozet-tablo"><tbody><tr><td>Matrah</td><td class="s">{{ paraYaz(x.matrah, x.para) }}</td></tr><tr><td>KDV</td><td class="s">{{ paraYaz(x.kdv, x.para) }}</td></tr>
          <tr v-if="x.tevkifat"><td>Tevkifat ({{ x.tevkifat.oran }})</td><td class="s">−{{ paraYaz(x.tevkifat.tutar, x.para) }}</td></tr>
          <tr class="vurgu"><td>Fatura tutarı</td><td class="s">{{ paraYaz(x.fatura_tutari, x.para) }}</td></tr></tbody></table>
        <div v-for="u in x.uyarilar" :key="u" class="rozet uyari" style="white-space:normal; margin-top:4px">{{ u }}</div>
        <div class="satir" style="margin-top:6px" v-if="!fat.faturalar.some(f => f.para === x.para)">
          <label class="alan"><span>E-fatura no</span><input v-model="fat.giris[x.para].no" placeholder="FTR2026…"></label>
          <label class="alan"><span>Tarih</span><input type="date" v-model="fat.giris[x.para].tarih"></label>
          <label class="alan" v-if="x.para !== 'TL'"><span>Kur</span><SayiGirdi v-model="fat.giris[x.para].kur" :basamak="4"/></label>
          <button class="btn birincil" @click="faturaKes(x.para)">Kaydet</button></div>
        <div v-else class="kucuk">Kesildi: {{ fat.faturalar.filter(f => f.para === x.para).map(f => f.no).join(', ') }}</div></div>
    </Modal>
    <Modal v-if="gecmisAc" baslik="Değişiklik geçmişi" genislik="720px" @kapat="gecmisAc = null">
      <table class="tablo"><thead><tr><th>Zaman</th><th>Konu</th><th>İşlem</th><th>Değişen</th></tr></thead>
        <tbody><tr v-for="d in gecmisAc" :key="d.id"><td class="kucuk">{{ d.zaman }}</td><td>{{ d.konu }}</td><td>{{ d.islem }}</td>
          <td class="kucuk">{{ (d.farklar || []).slice(0, 4).map(f => f.yol).join(', ') }}{{ (d.farklar || []).length > 4 ? ' …' : '' }}</td></tr></tbody></table>
      <div v-if="!gecmisAc.length" class="bos">Kayıt yok.</div></Modal>`,
};
