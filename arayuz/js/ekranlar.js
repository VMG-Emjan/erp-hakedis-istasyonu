/* H1 ekranları: Projeler (ekle/sil), Takip (salt okunur — düzenleme H12),
   Ayarlar (firma, parametreler, kural setleri, demo verisi, denetim, yedek). Yol haritası: kasada `Hakediş Yol Haritası`. */

/* Ortak yardımcılar (paraYaz, bedelYaz, gunKaldi, tablolar, ETIKET, DemoRozet): bilesenler.js */

/* ---------------------------------------------------------------- Projeler */
B.ProjelerEkrani = {
  components: { DemoRozet },
  setup() {
    const yeni = ref({ kod: "", ad: "", isveren: "" });
    const isverenler = computed(() => Depo.taraflar.filter((t) => t.tur === "isveren" && t.aktif !== false));
    // R8: işveren elle yazılır (ortak.js `tarafBul`): listede varsa o, yoksa yeni işveren tarafı
    const isverenAdi = tarafAdi;
    const isverenBul = (ad) => tarafBul("isveren", ad);
    async function ekle() {
      const kod = trBuyuk(yeni.value.kod.trim());
      if (!kod) { bildir("Proje kodu gerekli (ör. PRJ-001)", "hata"); return; }
      if (Depo.projeler.some((p) => p.kod === kod)) { bildir(`${kod} zaten var`, "hata"); return; }
      try {
        const isveren_id = await isverenBul(yeni.value.isveren);
        const p = await API.post("/api/kayit/projeler", { kod, ad: yeni.value.ad.trim(), isveren_id, durum: "aktif" });
        yeni.value = { kod: "", ad: "", isveren: "" };
        await depoYukle("projeler"); projeSec(p.id);
        bildir(`${kod} eklendi ve seçildi`, "basari");
      } catch (e) { bildir(e.message, "hata"); }
    }
    async function isverenDegis(p, e) {
      const ad = e.target.value.trim();
      if (ad === isverenAdi(p.isveren_id)) return;
      try { await guncelle(p, "isveren_id", await isverenBul(ad)); } catch (x) { bildir(x.message, "hata"); e.target.value = isverenAdi(p.isveren_id); }
    }
    async function guncelle(p, alan, deger) {
      try { await API.put(`/api/kayit/projeler/${p.id}`, { ...p, [alan]: deger }); await depoYukle("projeler"); }
      catch (e) { bildir(e.message, "hata"); }
    }
    async function sil(p) {
      const metin = p.demo ? `${p.kod} demo projesi, bağlı tüm demo kayıtlarıyla (sözleşme, metraj, hakediş, fatura …) silinsin mi? (Denetim geçmişi kalır.)`
                           : `${p.kod} silinsin mi?`;
      if (!confirm(metin)) return;
      try {
        const r = await API.sil(`/api/kayit/projeler/${p.id}`);
        await depoYukle(); if (Depo.secim.proje_id === p.id) projeSec(null);
        bildir(p.demo ? `${p.kod} silindi (${r.silinen} kayıt)` : `${p.kod} silindi`, "basari");
      } catch (e) {
        if (e.durum === 409 && !p.demo && confirm(e.message + "\n\nProje pasif (tamamlandı) yapılsın mı?")) guncelle(p, "durum", "tamamlandi");
        else bildir(e.message, "hata", 8000);
      }
    }
    function git(p, ekran) {
      if (Depo.secim.proje_id !== p.id && kirliVar() && !confirm("Kaydedilmemiş değişiklikler kaybolacak. Devam?")) return;
      projeSec(p.id); if (ekran) location.hash = `#/${ekran}`;
    }
    const sozSayisi = (p, yon) => Depo.sozlesmeler.filter((s) => s.proje_id === p.id && (!yon || s.yon === yon)).length;
    const taraf = (id) => Depo.taraflar.find((t) => t.id === id) || {};
    // R12: durum filtresi (ekranda; tercih tarayıcıda hatırlanır)
    const DURUMLAR = [["aktif", "aktif"], ["beklemede", "beklemede"], ["tamamlandi", "tamamlandı"], ["iptal", "iptal"]];
    let ilkDurum = "";
    try { ilkDurum = localStorage.getItem("hakedis.proje_durum") || ""; } catch (_) {}
    const durumSuz = ref(ilkDurum);
    watch(durumSuz, (d) => { try { localStorage.setItem("hakedis.proje_durum", d); } catch (_) {} });
    const durumSay = (d) => Depo.projeler.filter((p) => (p.durum || "aktif") === d).length;
    const projeler = computed(() => Depo.projeler.filter((p) => !durumSuz.value || (p.durum || "aktif") === durumSuz.value));
    return { Depo, yeni, isverenler, isverenAdi, isverenDegis, ekle, guncelle, sil, git, sozSayisi, taraf, DURUMLAR, durumSuz, durumSay, projeler };
  },
  template: `<div class="ust"><h1>Projeler</h1><span class="bosluk"></span><span class="kucuk">{{ Depo.projeler.length }} proje · seçili proje menüler arasında korunur</span></div>
    <div class="sayfa">
      <div class="panel" style="display:flex; gap:8px; align-items:flex-end; flex-wrap:wrap">
        <label class="alan" style="width:140px"><span>Proje kodu</span><input v-model="yeni.kod" placeholder="PRJ-001" @keydown.enter="ekle"></label>
        <label class="alan" style="flex:1; min-width:220px"><span>Proje adı</span><input v-model="yeni.ad" placeholder="İşin adı" @keydown.enter="ekle"></label>
        <label class="alan" style="width:260px"><span>İşveren (yazın ya da listeden seçin)</span>
          <input v-model="yeni.isveren" list="isveren-listesi" placeholder="ör. Örnek İnşaat" @keydown.enter="ekle"></label>
        <datalist id="isveren-listesi"><option v-for="t in isverenler" :key="t.id" :value="t.kisa || t.unvan">{{ t.kod }}</option></datalist>
        <button class="btn birincil" @click="ekle">+ Ekle</button>
      </div>
      <div class="satir" style="margin:4px 0 8px" v-if="Depo.projeler.length"><span class="kucuk">Durum</span>
        <div class="sekmeler" style="margin:0"><button :class="{aktif: !durumSuz}" @click="durumSuz = ''">Tümü<span class="sayi">{{ Depo.projeler.length }}</span></button>
          <button v-for="[d, a] in DURUMLAR" :key="d" v-show="durumSay(d) || durumSuz === d" :class="{aktif: durumSuz === d}" @click="durumSuz = d">{{ a }}<span class="sayi">{{ durumSay(d) }}</span></button></div></div>
      <div v-if="Depo.projeler.length && !projeler.length" class="bos">Bu durumda proje yok.</div>
      <table class="tablo" v-if="projeler.length">
        <thead><tr><th>Kod</th><th>Ad</th><th>İşveren</th><th>Sözleşme</th><th>Durum</th><th></th></tr></thead>
        <tbody><tr v-for="p in projeler" :key="p.id" class="tik" :style="p.id === Depo.secim.proje_id ? 'background:var(--vurgu-acik)' : ''" @click="git(p)">
          <td><b>{{ p.kod }}</b> <DemoRozet :k="p"/><span v-if="p.id === Depo.secim.proje_id" class="rozet verildi" style="margin-left:4px">seçili</span></td><td>{{ p.ad }}</td>
          <td @click.stop><input :value="isverenAdi(p.isveren_id)" list="isveren-listesi" placeholder="— yazın —" @change="e => isverenDegis(p, e)"
              @keydown.enter="e => e.target.blur()" style="min-width:200px"></td>
          <td>{{ sozSayisi(p, 'idari') }} idari · {{ sozSayisi(p, 'taseron') }} taşeron</td>
          <td @click.stop><select :value="p.durum || 'aktif'" @change="e => guncelle(p, 'durum', e.target.value)"><option value="aktif">aktif</option><option value="tamamlandi">tamamlandı</option><option value="beklemede">beklemede</option><option value="iptal">iptal</option></select></td>
          <td style="text-align:right; white-space:nowrap" @click.stop><button class="btn kucuk" @click="git(p, 'sozlesmeler')">Sözleşmeler →</button>
            <button class="btn kucuk" @click="git(p, 'proje-takip')">Takip →</button><button class="btn kucuk tehlike" @click="sil(p)"><Ikon ad="sil"/></button></td>
        </tr></tbody>
      </table>
      <div v-else class="bos">Henüz proje yok. Sözleşmeler ve hakedişler projeye bağlanır.</div>
    </div>`,
};

/* Sözleşmeler ve Taraflar ekranları: sozlesme.js (H2) */

/* Hakedişler ekranı: hakedis.js (H5) */

/* Takip ekranı: takip.js (H12) */

/* ---------------------------------------------------------------- Ayarlar */
B.AyarlarEkrani = {
  components: { KuralSetiDuzenleyici: B.KuralSetiDuzenleyici },
  setup() {
    const profil = ref(kopya(Depo.profil || {}));
    const v = ref(null), gecerli = ref({}), demo = ref(null);
    async function yenile() {
      v.value = await tablolar("parametreler", "kural_setleri", "denetim");
      gecerli.value = await API.get("/api/parametreler/gecerli");
      demo.value = await API.get("/api/demo");
    }
    onMounted(yenile);
    async function kaydet() {
      try { Depo.profil = await API.put("/api/profil", profil.value); bildir("Profil kaydedildi", "basari"); }
      catch (e) { bildir(e.message, "hata"); }
    }
    async function demoIslem(islem, kod) {
      if (islem === "sil" && !confirm(kod ? `${kod} ve bağlı demo kayıtları silinecek (denetim geçmişi kalır). Devam?`
                                           : "TÜM demo projeleri ve bağlı demo kayıtları silinecek (denetim geçmişi kalır). Devam?")) return;
      try {
        const r = await API.post(`/api/demo/${islem}`, islem === "sil" ? (kod ? { kod } : {}) : { kodlar: kod ? [kod] : null });
        await depoYukle(); await yenile();
        bildir(islem === "sil" ? `${r.silinen} demo kaydı silindi` : (r.yuklendi ? `Yüklendi: ${(r.yuklenen || []).join(", ")}` : r.neden), r.yuklendi === false ? "uyari" : "basari");
      } catch (e) { bildir(e.message, "hata", 8000); }
    }
    const degerYaz = (d, birim) => d && typeof d === "object" ? `${d.pay}/${d.payda}` : birim === "oran" ? yuzdeYazi(d) : sayiBicim(d);
    const sonDenetim = computed(() => v.value ? [...v.value.denetim].reverse().slice(0, 30) : []);
    const kuralAc = ref(null);
    return { profil, kaydet, v, gecerli, demo, demoIslem, degerYaz, sonDenetim, ETIKET, kuralAc, yenile };
  },
  template: `<div class="ust"><h1>Ayarlar</h1></div>
    <div class="sayfa" style="max-width:1100px">
      <h3>Firma</h3>
      <div style="display:flex; gap:8px; align-items:flex-end">
        <label class="alan" style="flex:2"><span>Unvan</span><input v-model="profil.unvan"></label>
        <label class="alan" style="flex:1"><span>Kısa ad</span><input v-model="profil.kisa"></label>
        <button class="btn birincil" @click="kaydet">Kaydet</button>
      </div>
      <template v-if="v">
      <h3 style="margin-top:24px">Vergi ve SGK parametreleri <span class="kucuk">(yürürlük tarihli; bugün geçerli olan kalın)</span></h3>
      <table class="tablo"><thead><tr><th>Parametre</th><th class="s">Değer</th><th>Yürürlük</th><th>Doğrulandı</th><th>Kaynak</th></tr></thead>
        <tbody><tr v-for="p in v.parametreler" :key="p.id" :style="gecerli[p.anahtar] && gecerli[p.anahtar].id===p.id ? 'font-weight:600' : 'color:var(--soluk)'">
          <td>{{ p.ad }}<div class="kucuk">{{ p.anahtar }}<span v-if="p.kod"> · kod {{ p.kod }}</span></div></td><td class="s">{{ degerYaz(p.deger, p.birim) }}</td>
          <td>{{ p.yururluk_bas }}<span v-if="p.yururluk_bit"> → {{ p.yururluk_bit }}</span></td><td>{{ p.dogrulandi ? '✓' : 'teyit bekliyor' }}</td>
          <td class="kucuk" style="max-width:380px">{{ p.kaynak }}</td></tr></tbody></table>
      <h3 style="margin-top:24px">Kural setleri <span class="kucuk">(şablon → işveren → sözleşme; satıra tıklayınca düzenlenir)</span></h3>
      <table class="tablo"><thead><tr><th>Kademe</th><th>Ad</th><th>Kesintiler</th><th>Kaynak</th></tr></thead>
        <tbody><tr v-for="k in v.kural_setleri" :key="k.id" class="tik" @click="kuralAc = k" title="Düzenle"><td>{{ k.kademe === 'sablon' ? 'Şablon: ' + ETIKET.form[k.form] : 'İşveren' }}</td><td>{{ k.ad }}</td>
          <td class="kucuk">{{ (k.kesintiler||[]).map(x => x.iptal ? '✕ ' + x.kod : x.kod).join(', ') || '—' }}</td><td class="kucuk">{{ k.kaynak }}</td></tr></tbody></table>
      <KuralSetiDuzenleyici v-if="kuralAc" :kayit="kuralAc" @kapat="kuralAc=null" @kaydedildi="yenile"/>
      <h3 style="margin-top:24px"><Ikon ad="deney"/> Demo verisi</h3>
      <p class="kucuk">Örnek projeler tek tek yüklenir / silinir. Tüm demo adları, kodları ve rakamları uydurmadır.</p>
      <table class="tablo" v-if="demo && demo.liste" style="max-width:900px"><tbody>
        <tr v-for="d in demo.liste" :key="d.kod"><td><b>{{ d.kod }}</b></td><td class="kucuk">{{ d.aciklama }}</td>
          <td><span :class="['rozet', d.var ? 'verildi' : 'taslak']">{{ d.var ? 'yüklü' : 'yok' }}</span></td>
          <td style="text-align:right"><button class="btn kucuk" v-if="!d.var" @click="demoIslem('yukle', d.kod)">Yükle</button>
            <button class="btn kucuk tehlike" v-else @click="demoIslem('sil', d.kod)">Sil</button></td></tr></tbody></table>
      <div v-if="demo && demo.var" style="margin-top:6px"><span class="kucuk">Yüklü demo: {{ Object.values(demo.sayilar).reduce((a,b)=>a+b,0) }} kayıt</span>
        <button class="btn kucuk tehlike" @click="demoIslem('sil')">Tüm demoları sil</button></div>
      <h3 style="margin-top:24px">Denetim kaydı <span class="kucuk">(son 30; değiştirilemez, silinemez — toplam {{ v.denetim.length }})</span></h3>
      <table class="tablo"><thead><tr><th>Zaman</th><th>Kaynak</th><th>İşlem</th><th>Tablo #</th><th>Değişen alanlar</th></tr></thead>
        <tbody><tr v-for="d in sonDenetim" :key="d.id"><td class="kucuk">{{ d.zaman.replace('T',' ') }}</td><td>{{ d.kaynak }}</td><td>{{ d.islem }}</td>
          <td>{{ d.tablo }} #{{ d.kayit_id }}</td><td class="kucuk">{{ (d.farklar||[]).slice(0,4).map(f => f.yol || '(kayıt)').join(', ') }}{{ (d.farklar||[]).length > 4 ? ' …' : '' }}</td></tr></tbody></table>
      </template>
      <h3 style="margin-top:24px"><Ikon ad="kaydet"/> Yedek</h3>
      <p class="kucuk">Yedekleme, yedekten yükleme ve program güncellemesi: <a href="#/yedekleme"><Ikon ad="kaydet"/> Yedekleme ekranı</a> (sol menü).</p>
    </div>`,
};
