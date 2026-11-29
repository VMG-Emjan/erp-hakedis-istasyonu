/* R13 Yedekleme ve güncelleme (karar 2026-10-01): veri bu bilgisayarda kalır, yalnız program taşınır.
   Otomatik yedek: program açılırken ve kapanırken (pencere kapatma dahil) `yedekleme/otomatik/` (son 30, içerik aynıysa yeni dosya yok).
   Şimdi yedekle: taşınabilir JSON `yedekleme/elle/` + indir. Veriyi yükle: önce karşılaştırma (yedekten sonraki değişiklik uyarısı), sonra
   yükleme; her geri yüklemeden / güncellemeden önce `yedekleme/guvenlik/` kopyası (geri dönüş). Güncelleme: zip paketi → önizle → uygula. */

const YEDEK_TUR = { otomatik: "Otomatik (açılış / kapanış)", elle: "Elle (taşınabilir JSON)", guvenlik: "Güvenlik (yükleme / güncelleme öncesi)" };
const OZET_AD = { projeler: "Proje", sozlesmeler: "Sözleşme", hakedisler: "Hakediş", metrajlar: "Metraj", taraflar: "Taraf", faturalar: "Fatura" };
const boyutYaz = (b) => (b > 1048576 ? `${sayiBicim(b / 1048576, 1)} MB` : `${sayiBicim(b / 1024, 0)} KB`);
const zamanYaz = (z) => (z ? String(z).replace("T", " ").slice(0, 16) : "—");
const dosyaNeden = (ad) => { const m = /-(\d{8}-\d{6})-(.+?)(-\d+)?\.(db|json)$/.exec(ad); return m ? m[2] : ""; };

B.YedeklemeEkrani = {
  components: { Modal: B.Modal, OzetKart: B.OzetKart, Sekmeler: B.Sekmeler },
  setup() {
    const v = ref(null), sekme = ref("otomatik"), yukOn = ref(null), gunOn = ref(null), son = ref(null), mesgul = ref(false);
    const yedekDosya = ref(null), paketDosya = ref(null);
    async function yenile() { try { v.value = await API.get("/api/yedekleme"); } catch (e) { bildir(e.message, "hata"); } }
    onMounted(yenile);
    const sonOtomatik = computed(() => (v.value && v.value.dosyalar.otomatik[0]) || null);
    async function simdiYedekle() {
      mesgul.value = true;
      try { const r = await API.post("/api/yedekleme/simdi"); son.value = r.elle; await yenile(); sekme.value = "elle"; bildir(`Yedek alındı: ${r.elle.ad}`, "basari", 6000); }
      catch (e) { bildir(e.message, "hata", 8000); } finally { mesgul.value = false; }
    }
    // veriyi yükle: önce karşılaştır
    async function yedekSecildi(e) {
      const d = e.target.files[0]; yukOn.value = null;
      if (!d) return;
      try { yukOn.value = { dosya: d, ...(await API.yukle("/api/yedek/onizle", d)), anladim: false }; }
      catch (x) { bildir(x.message, "hata", 9000); e.target.value = ""; }
    }
    async function yedekYukle() {
      const o = yukOn.value;
      if (o.uyarilar.length && !o.anladim) { bildir("Uyarıyı okuyup onay kutusunu işaretleyin", "uyari"); return; }
      mesgul.value = true;
      try {
        await API.yukle("/api/yedek/yukle", o.dosya);
        yukOn.value = null; if (yedekDosya.value) yedekDosya.value.value = "";
        await depoYukle(); await yenile();
        bildir("Yedek yüklendi. Önceki veri yedekleme/guvenlik klasörüne kopyalandı (Güvenlik sekmesinden geri dönülebilir).", "basari", 9000);
      } catch (e) { bildir(e.message, "hata", 9000); } finally { mesgul.value = false; }
    }
    async function geriDon(d) {
      if (!confirm(`Veriler “${d.ad}” yedeğindeki hâline dönecek.\nŞu anki veri önce Güvenlik klasörüne kopyalanır. Devam?`)) return;
      mesgul.value = true;
      try { await API.post("/api/yedekleme/geri-don", { tur: d.tur, ad: d.ad }); await depoYukle(); await yenile(); bildir("Yedeğe dönüldü", "basari", 7000); }
      catch (e) { bildir(e.message, "hata", 9000); } finally { mesgul.value = false; }
    }
    // güncelleme
    async function paketSecildi(e) {
      const d = e.target.files[0]; gunOn.value = null;
      if (!d) return;
      try { gunOn.value = { dosya: d, ...(await API.yukle("/api/guncelleme/onizle", d)) }; }
      catch (x) { bildir(x.message, "hata", 9000); e.target.value = ""; }
    }
    async function guncelle() {
      if (!confirm(`Program ${gunOn.value.surum} sürümüne güncellenecek.\nÖnce veritabanı ve mevcut program yedeklenir; veri klasörüne dokunulmaz. Devam?`)) return;
      mesgul.value = true;
      try {
        const r = await API.yukle("/api/guncelleme/uygula", gunOn.value.dosya);
        gunOn.value = { ...gunOn.value, sonuc: r }; await yenile();
      } catch (e) { bildir(e.message, "hata", 9000); } finally { mesgul.value = false; }
    }
    const sekmeler = computed(() => ["otomatik", "elle", "guvenlik"].map((t) => ({ ad: t, etiket: YEDEK_TUR[t].split(" (")[0], sayi: v.value ? v.value.dosyalar[t].length : 0 })));
    return { v, sekme, sekmeler, yukOn, gunOn, son, mesgul, yedekDosya, paketDosya, sonOtomatik, simdiYedekle, yedekSecildi, yedekYukle, geriDon,
             paketSecildi, guncelle, YEDEK_TUR, OZET_AD, boyutYaz, zamanYaz, dosyaNeden, sayiBicim };
  },
  template: `<div class="ust"><h1>Yedekleme ve güncelleme</h1><span class="kucuk">veri bu bilgisayarda kalır — yalnız program güncellenir</span>
      <span class="bosluk"></span><span class="kucuk" v-if="v">sürüm {{ v.program_surumu }} · veri sürümü {{ v.veri_surumu }} · {{ v.bilgisayar }}</span></div>
    <div class="sayfa" v-if="v">
      <div class="kartlar">
        <OzetKart baslik="Son otomatik yedek" :deger="sonOtomatik ? zamanYaz(sonOtomatik.zaman) : 'henüz yok'" :alt="sonOtomatik ? dosyaNeden(sonOtomatik.ad) + ' · ' + boyutYaz(sonOtomatik.boyut) : 'program kapanınca alınır'" :tur="sonOtomatik ? 'iyi' : 'uyari'"/>
        <OzetKart baslik="Verideki son değişiklik" :deger="zamanYaz(v.ozet.son_degisiklik)" :alt="Object.entries(v.ozet.sayilar).filter(([t]) => ['projeler','sozlesmeler','hakedisler'].includes(t)).map(([t, n]) => n + ' ' + OZET_AD[t].toLowerCase()).join(' · ')"/>
        <OzetKart baslik="Yedek klasörü" :deger="v.dosyalar.otomatik.length + v.dosyalar.elle.length + v.dosyalar.guvenlik.length + ' yedek'" :alt="v.klasor"/>
      </div>

      <div class="iki-sutun esit">
        <div class="panel"><h3><Ikon ad="kaydet"/> Veriyi yedekle</h3>
          <p class="kucuk">Program her <b>açılışta</b> ve <b>kapanışta</b> (pencereyi kapatınca da) kendiliğinden yedek alır; veri değişmediyse yeni dosya açmaz, son 30 kopya tutulur.
            Başka bilgisayara / USB'ye taşımak için buradan <b>taşınabilir yedek</b> alın.</p>
          <button class="btn birincil" :disabled="mesgul" @click="simdiYedekle"><Ikon ad="kaydet"/> Şimdi yedekle</button>
          <div v-if="son" class="rozet verildi" style="display:block; white-space:normal; margin-top:8px">Alındı: <b>{{ son.ad }}</b> ({{ boyutYaz(son.boyut) }}) —
            <a :href="'/api/yedekleme/dosya/elle/' + encodeURIComponent(son.ad)">⬇ indir</a> ya da klasörden kopyalayın: <code>{{ v.klasor }}\\elle</code></div>
        </div>
        <div class="panel"><h3><Ikon ad="indir"/> Veriyi yükle</h3>
          <p class="kucuk">Taşınabilir yedeği (<code>.json</code>) seçin; yüklemeden önce mevcut veriyle karşılaştırılır. Yüklenirse şu anki veri <b>tamamen</b> yedektekiyle değişir
            (önce Güvenlik klasörüne kopyalanır).</p>
          <input type="file" accept=".json" ref="yedekDosya" @change="yedekSecildi">
          <template v-if="yukOn">
            <table class="tablo" style="margin-top:8px"><thead><tr><th></th><th>Yedek</th><th>Bu bilgisayar (şu an)</th></tr></thead><tbody>
              <tr><td>Tarih / son değişiklik</td><td>{{ zamanYaz(yukOn.yedek.tarih) }}<div class="kucuk">son değişiklik {{ zamanYaz(yukOn.yedek.son_degisiklik) }}</div></td>
                <td>{{ zamanYaz(yukOn.mevcut.son_degisiklik) }}</td></tr>
              <tr><td>Bilgisayar · sürüm</td><td>{{ yukOn.yedek.bilgisayar || '—' }} · {{ yukOn.yedek.program_surumu || 'eski' }}</td><td>{{ yukOn.mevcut.bilgisayar }} · {{ yukOn.mevcut.program_surumu }}</td></tr>
              <tr v-for="(ad, t) in OZET_AD" :key="t"><td>{{ ad }}</td><td class="s">{{ yukOn.yedek.sayilar[t] }}</td>
                <td class="s" :style="yukOn.yedek.sayilar[t] !== yukOn.mevcut.sayilar[t] ? 'font-weight:700; color:var(--turuncu)' : ''">{{ yukOn.mevcut.sayilar[t] }}</td></tr>
            </tbody></table>
            <div v-for="u in yukOn.uyarilar" :key="u" class="rozet hata" style="display:block; white-space:normal; margin-top:6px">⚠ {{ u }}</div>
            <label v-if="yukOn.uyarilar.length" class="onay kucuk" style="margin-top:6px"><input type="checkbox" v-model="yukOn.anladim"> Anladım, bu değişikliklerin kaybolmasını kabul ediyorum</label>
            <div class="satir" style="margin-top:8px"><button class="btn" @click="yukOn = null; yedekDosya.value = ''">Vazgeç</button>
              <button class="btn tehlike" :disabled="mesgul || (yukOn.uyarilar.length && !yukOn.anladim)" @click="yedekYukle"><Ikon ad="indir"/> Bu yedeği yükle</button></div>
          </template>
        </div>
      </div>

      <div class="panel"><div class="satir" style="align-items:flex-end"><h3 style="margin:0 6px 8px 0">Yedekler</h3><Sekmeler v-model="sekme" :sekmeler="sekmeler"/></div>
        <p class="kucuk" style="margin:6px 0">{{ YEDEK_TUR[sekme] }} — <code>{{ v.klasor }}\\{{ sekme }}</code></p>
        <table class="tablo" v-if="v.dosyalar[sekme].length"><thead><tr><th>Zaman</th><th>Neden</th><th>Dosya</th><th class="s">Boyut</th><th></th></tr></thead>
          <tbody><tr v-for="d in v.dosyalar[sekme]" :key="d.ad"><td>{{ zamanYaz(d.zaman) }}</td><td class="kucuk">{{ dosyaNeden(d.ad) }}</td><td class="kucuk"><code>{{ d.ad }}</code></td>
            <td class="s">{{ boyutYaz(d.boyut) }}</td>
            <td style="white-space:nowrap; text-align:right"><a class="btn kucuk" :href="'/api/yedekleme/dosya/' + d.tur + '/' + encodeURIComponent(d.ad)"><Ikon ad="indir"/> İndir</a>
              <button class="btn kucuk tehlike" :disabled="mesgul" @click="geriDon(d)" title="Verileri bu yedekteki hâline döndür">↶ Bu yedeğe dön</button></td></tr></tbody></table>
        <div v-else class="bos">Bu türde yedek yok.</div>
      </div>

      <div class="panel"><h3><Ikon ad="yukle"/> Program güncellemesi</h3>
        <p class="kucuk">Size verilen <code>hakedis-guncelleme-….zip</code> paketini seçin. Paket yalnız program dosyalarını içerir; <b>veri, yedekler, logo ve çıktılar değişmez</b>.
          Uygulamadan önce veritabanı ve mevcut program yedeklenir. Sonra programı kapatıp <b>baslat.bat</b> ile yeniden açın — veri yeni sürüme kendiliğinden taşınır.</p>
        <input type="file" accept=".zip" ref="paketDosya" @change="paketSecildi">
        <template v-if="gunOn">
          <table class="ozet-tablo" style="margin-top:8px; max-width:520px"><tbody>
            <tr><td>Paket sürümü</td><td class="s"><b>{{ gunOn.surum }}</b> <span class="kucuk">({{ zamanYaz(gunOn.tarih) }})</span></td></tr>
            <tr><td>Şu anki sürüm</td><td class="s">{{ gunOn.mevcut_surum }}</td></tr>
            <tr><td>Dosya sayısı</td><td class="s">{{ gunOn.dosya_sayisi }}</td></tr></tbody></table>
          <div v-for="u in gunOn.uyarilar" :key="u" class="rozet uyari" style="display:block; white-space:normal; margin-top:6px">{{ u }}</div>
          <div v-if="gunOn.sonuc" class="rozet verildi" style="display:block; white-space:normal; margin-top:8px">✔ {{ gunOn.sonuc.yazilan }} dosya yazıldı.
            <b>{{ gunOn.sonuc.mesaj }}</b><div class="kucuk">Önceki program: yedekleme\\guncelleme\\{{ gunOn.sonuc.onceki_program }}</div></div>
          <div v-else class="satir" style="margin-top:8px"><button class="btn" @click="gunOn = null; paketDosya.value = ''">Vazgeç</button>
            <button class="btn birincil" :disabled="mesgul" @click="guncelle"><Ikon ad="yukle"/> Güncellemeyi uygula</button></div>
        </template>
      </div>
    </div>
    <div v-else class="sayfa bos">Yükleniyor…</div>`,
};
