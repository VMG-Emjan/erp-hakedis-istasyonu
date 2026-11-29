/* R5 Proje Takibi (otomatik): seçili proje + rapor ayı → sözleşme bedeli (başlangıç / güncel), ay ay gerçekleşen, yapılan / kalan / aşım,
   R7: ÜRETİM (metraj) ↔ HAKEDİŞE GİREN (elle girilen miktar) karşılaştırması — fark = henüz hakedişe girmemiş üretim,
   poz kırılımı ve durumu, idari ↔ taşeron özetleri + eşlenen poz karşılaştırması. Para birimleri ayrı (kur çevrimi yok); birimler toplanmaz.
   Tüm tutarlar sunucuda (GET /api/proje-takip/{id}?ay=). Teminat / belge / ceza takibi: Gelişmiş → Takip.
   R15 (2026-10-07): bölümler açılır (B.AcilirBolum, kapalı gelir, başlıkta tek satır özet). R15b: genel süzgeç yerine her bölümün KENDİ süzgeci
   (B.BolumSuzgeci: görünen kart / sütun + bölüme özgü süzgeç; bölüm başına localStorage `hakedis.takip_suzgec`). */

const DURUM_AD = { baslanmadi: "Başlanmadı", devam: "Devam ediyor", tamam: "Tamamlandı", asan: "Kapsamı aştı" };

B.ProjeTakipEkrani = {
  components: { OzetKart: B.OzetKart, Ilerleme: B.Ilerleme, AySecici: B.AySecici, DemoRozet, Sekmeler: B.Sekmeler, AcilirBolum: B.AcilirBolum, BolumSuzgeci: B.BolumSuzgeci },
  setup() {
    const ay = ref(Depo.secim.ay || buAy()), v = ref(null), sozSuz = ref("");
    const pozYon = ref("idari");  // R12: Poz bazında ilerleme sekmesi — idari | taseron
    // R15b: her bölümün KENDİ süzgeci (görünen kart / sütun + bölüme özgü süzgeç); bölüm başına tarayıcıda hatırlanır. Bölümler her açılışta KAPALI gelir.
    const SUZGEC_ANAHTAR = "hakedis.takip_suzgec";
    const SECENEK = {
      ozet: [["guncel", "Sözleşme"], ["uretim", "Üretim"], ["yapilan", "Hakediş"], ["fark", "Girmemiş üretim"], ["kalan", "Kalan iş"], ["asim", "Aşım"]],
      soz: [["taraf", "İşveren / bağlı idari"], ["bedel", "Bedel"], ["uretim", "Üretim"], ["hakedis", "Hakediş"], ["fark", "Girmemiş"], ["kalan", "Kalan"], ["asim", "Aşım"], ["pozlar", "Poz durumları"]],
      aylik: [["idari_uretim", "İdari üretim"], ["idari", "İdari hakediş"], ["taseron_uretim", "Taşeron üretim"], ["taseron", "Taşeron hakediş"]],
      poz: [["miktar", "Miktar"], ["uretim", "Üretim"], ["hakedis", "Hakediş"], ["tutar", "Tutar"]],
      eslesme: [["miktar", "Miktar"], ["tutar", "Tutar"]],
    };
    const TUR = { "ozet-idari": "ozet", "ozet-taseron": "ozet", "soz-idari": "soz", "soz-taseron": "soz", aylik: "aylik", poz: "poz", eslesme: "eslesme" };
    const EK = { "soz-idari": { durum: "" }, "soz-taseron": { durum: "" }, aylik: { son: 0 }, poz: { durum: "" }, eslesme: { farkli: false } };
    const varsayilan = (b) => ({ ...Object.fromEntries(SECENEK[TUR[b]].map(([k]) => [k, true])), ...(EK[b] || {}) });
    const kayitli = (() => { try { return JSON.parse(localStorage.getItem(SUZGEC_ANAHTAR) || "{}"); } catch (_) { return {}; } })();
    const sg = reactive(Object.fromEntries(Object.keys(TUR).map((b) => {
      const vs = varsayilan(b), k = kayitli[b] || {};
      return [b, Object.fromEntries(Object.keys(vs).map((x) => [x, x in k ? k[x] : vs[x]]))];
    })));
    watch(sg, (x) => { try { localStorage.setItem(SUZGEC_ANAHTAR, JSON.stringify(x)); } catch (_) {} }, { deep: true });
    const secenek = (b) => SECENEK[TUR[b]];
    const suzgecVar = (b) => Object.entries(varsayilan(b)).some(([k, x]) => sg[b][k] !== x);
    const sifirla = (b) => Object.assign(sg[b], varsayilan(b));
    const suzgecIsareti = (b) => { if (!suzgecVar(b)) return ""; const t = secenek(b).length, n = secenek(b).filter(([k]) => sg[b][k]).length; return n < t ? ` ${n}/${t}` : " süzgeçli"; };  // yalnız seçim kutusu (durum / dönem / yalnız farklı) değiştiyse de işaret
    const durumSuz = computed({ get: () => sg.poz.durum, set: (x) => { sg.poz.durum = x; } });
    const bolumAcik = ref({});
    const yonSozlesmeleri = computed(() => (v.value ? v.value.sozlesmeler.filter((s) => (s.yon === "taseron" ? "taseron" : "idari") === pozYon.value) : []));
    const pozSekmeleri = computed(() => !v.value ? [] : ["idari", "taseron"].map((y) => ({ ad: y, etiket: y === "idari" ? "Poz bazında idari" : "Poz bazında taşeron",
      sayi: v.value.sozlesmeler.filter((s) => (s.yon === "taseron" ? "taseron" : "idari") === y).reduce((a, s) => a + s.satirlar.length, 0) })));
    watch(pozYon, () => { sozSuz.value = ""; });
    watch(v, (x) => {  // seçili yönde sözleşme yoksa (ör. yalnız taşeronu olan proje) öbür sekmeye geç
      if (!x) return;
      const var_ = (y) => x.sozlesmeler.some((s) => (s.yon === "taseron" ? "taseron" : "idari") === y);
      if (!var_(pozYon.value) && var_(pozYon.value === "idari" ? "taseron" : "idari")) pozYon.value = pozYon.value === "idari" ? "taseron" : "idari";
    });
    async function yukle() {
      v.value = null;
      if (!Depo.secim.proje_id) return;
      try { v.value = await API.get(`/api/proje-takip/${Depo.secim.proje_id}?ay=${ay.value}`); } catch (e) { bildir(e.message, "hata"); }
    }
    watch([ay, () => Depo.secim.proje_id], () => { acik.value = {}; detay.value = {}; yukle(); });
    // R9: poz satırı açılır — ay ay üretim / hakediş (sunucudan, açılınca bir kez yüklenir)
    const acik = ref({}), detay = ref({});
    const anahtar = (r) => `${r.sozlesme.sozlesme_id}:${r.uid}`;
    async function ac_kapa(r) {
      const a = anahtar(r);
      acik.value = { ...acik.value, [a]: !acik.value[a] };
      if (!acik.value[a] || detay.value[a] || r.ortak) return;
      try { detay.value = { ...detay.value, [a]: await API.get(`/api/proje-takip/poz/${r.sozlesme.sozlesme_id}/${r.uid}?ay=${ay.value}`) }; }
      catch (e) { detay.value = { ...detay.value, [a]: { hata: e.message } }; }
    }
    const olcuMetni = (x) => x.olcu.map((o) => `${o.aciklama || '—'} ${sayiBicim(o.miktar, 2)}`).join(' · ');
    onMounted(yukle);
    const taraf = (id) => Depo.taraflar.find((t) => t.id === id) || {};
    const YON = { idari: "İdari (Örnek Yapı → işveren)", taseron: "Taşeron (Örnek Yapı → montaj ekibi)" };
    // R11: ortak poz (aynı poz birden çok sözleşmede, aynı yön) tek satır: miktar / tutar toplamı, açılınca sözleşme payları
    const topla = (l, f) => l.reduce((a, x) => a + Number(f(x) || 0), 0);
    const paraTopla = (l, f) => { const t = {}; for (const x of l) for (const [p, v] of Object.entries(f(x) || {})) t[p] = (t[p] || 0) + Number(v); return t; };
    function ortakSatir(parcalar) {
      const ilk = parcalar[0], guncel = topla(parcalar, (x) => x.miktar.guncel), yapilan = topla(parcalar, (x) => x.miktar.yapilan);
      const uretim = topla(parcalar, (x) => x.uretim.birikmis), asim = topla(parcalar, (x) => x.miktar.asim);
      const durum = asim > 0 ? "asan" : guncel && yapilan >= guncel ? "tamam" : yapilan > 0 ? "devam" : "baslanmadi";
      return { ...ilk, uid: "ortak:" + ilk.ortak_poz, ortak: parcalar.map((x) => ({ ...x, pay: guncel ? (Number(x.miktar.guncel) / guncel) * 100 : 0 })),
               sozlesme: { sozlesme_id: "ortak", no: `${parcalar.length} sözleşme` }, durum,
               miktar: { guncel, yapilan, kalan: topla(parcalar, (x) => x.miktar.kalan), asim },
               uretim: { birikmis: uretim, fark: uretim - yapilan },
               oran: guncel ? yapilan / guncel : null, uretim_orani: guncel ? uretim / guncel : null,
               tutar: { yapilan: paraTopla(parcalar, (x) => x.tutar.yapilan), kalan: paraTopla(parcalar, (x) => x.tutar.kalan) } };
    }
    const pozlar = computed(() => {
      if (!v.value) return [];
      const l = [], ortak = {};
      for (const s of yonSozlesmeleri.value) {
        if (sozSuz.value && String(s.sozlesme_id) !== sozSuz.value) continue;
        for (const r of s.satirlar) {
          const x = { ...r, sozlesme: s };
          if (r.ortak_poz && !sozSuz.value) { const a = `${s.yon}:${r.ortak_poz}`; if (!ortak[a]) { ortak[a] = []; l.push(ortak[a]); } ortak[a].push(x); }
          else l.push(x);
        }
      }
      return l.map((x) => (Array.isArray(x) ? (x.length > 1 ? ortakSatir(x) : x[0]) : x)).filter((r) => !durumSuz.value || r.durum === durumSuz.value);
    });
    const aylar = computed(() => {
      if (!v.value) return [];
      const m = {};
      for (const s of v.value.sozlesmeler) for (const x of s.seri) {
        const r = (m[x.ay] = m[x.ay] || { ay: x.ay, idari: {}, taseron: {}, idari_uretim: {}, taseron_uretim: {} });
        for (const [p, t] of Object.entries(x.imalat || {})) r[s.yon][p] = (r[s.yon][p] || 0) + Number(t);
        for (const [p, t] of Object.entries(x.uretim || {})) r[s.yon + "_uretim"][p] = (r[s.yon + "_uretim"][p] || 0) + Number(t);
      }
      return Object.values(m).sort((a, b) => a.ay.localeCompare(b.ay));
    });
    const aylarGorunen = computed(() => (Number(sg.aylik.son) ? aylar.value.slice(-Number(sg.aylik.son)) : aylar.value));
    const ustNo = (s) => { const x = Depo.sozlesmeler.find((y) => y.id === s.sozlesme_id); const u = x && Depo.sozlesmeler.find((y) => y.id === x.ust_sozlesme_id); return u ? u.no : null; };
    const sozGruplari = computed(() => !v.value ? [] : [
      { yon: "idari", baslik: "İdari (Örnek Yapı → işveren)", liste: v.value.sozlesmeler.filter((s) => s.yon !== "taseron") },
      { yon: "taseron", baslik: "Taşeron (Örnek Yapı → montaj ekibi)", liste: v.value.sozlesmeler.filter((s) => s.yon === "taseron") }].filter((x) => x.liste.length));
    const sozListesi = (y) => { const d = sg["soz-" + y.yon].durum; return d ? y.liste.filter((s) => (s.durum_sayilari || {})[d]) : y.liste; };
    const eslesmeler = computed(() => !v.value ? [] : sg.eslesme.farkli
      ? v.value.karsilastirma.filter((k) => Math.abs(Number(k.taseron_yapilan || 0) - Number(k.idari_yapilan || 0)) > 1e-9) : v.value.karsilastirma);
    // R14: tek sözleşme varken ya da süzgeç seçiliyken “Sözleşme” sütunu gösterilmez (dar ekranda yer açar)
    const sozSutunu = computed(() => !sozSuz.value && yonSozlesmeleri.value.length > 1);
    // poz tablosu sütun grupları — Miktar (sözleşme, kalan, aşım) · Üretim (üretim, girmemiş, üretim %) · Hakediş (hakediş, hakediş %) · Tutar
    const pozSutunSayisi = computed(() => (sozSutunu.value ? 1 : 0) + 3 + (sg.poz.miktar ? 3 : 0) + (sg.poz.uretim ? 3 : 0) + (sg.poz.hakedis ? 2 : 0) + (sg.poz.tutar ? 2 : 0));
    const durumSayisi = (d) => (v.value ? yonSozlesmeleri.value.reduce((a, s) => a + (s.durum_sayilari[d] || 0), 0) : 0);
    // kapalı bölüm başlığında tek satır özet (açmadan ana rakam)
    const yonOzeti = (t) => `Hakediş ${paralar(t.yapilan, "0")} · Kalan ${paralar(t.kalan, "0")}` + (Object.values(t.asim || {}).some((x) => Number(x)) ? ` · Aşım ${paralar(t.asim)}` : "");
    const sozOzeti = (x) => { const t = (v.value.yonler || {})[x.yon] || {}; return `Bedel ${paralar(t.guncel, "0")} · Hakediş ${paralar(t.yapilan, "0")}`; };
    const durumOzeti = (liste) => { const n = {}; for (const s of liste) for (const [d, k] of Object.entries(s.durum_sayilari || {})) n[d] = (n[d] || 0) + k;
      return ["devam", "tamam", "asan", "baslanmadi"].filter((d) => n[d]).map((d) => `${n[d]} ${trKucuk(DURUM_AD[d])}`).join(" · "); };
    const aylikOzeti = computed(() => { const l = aylar.value; if (!l.length) return ""; const s = l[l.length - 1];
      return `${ayAdi(l[0].ay)} – ${ayAdi(s.ay)}` + (Object.values(s.idari).some((x) => Number(x)) ? ` · son ay idari hakediş ${paralar(s.idari)}` : ""); });
    const bolumAnahtarlari = computed(() => !v.value ? [] : [
      ...Object.keys(v.value.yonler).map((y) => "ozet-" + y), ...sozGruplari.value.map((x) => "soz-" + x.yon),
      ...(aylar.value.length ? ["aylik"] : []), ...(v.value.sozlesmeler.length ? ["poz"] : []), ...(v.value.karsilastirma.length ? ["eslesme"] : [])]);
    const hepsiniAc = (a) => { bolumAcik.value = Object.fromEntries(bolumAnahtarlari.value.map((k) => [k, a])); };
    const acikSayisi = computed(() => bolumAnahtarlari.value.filter((k) => bolumAcik.value[k]).length);
    const bolumDegis = (k, a) => { bolumAcik.value = { ...bolumAcik.value, [k]: a }; };
    try { localStorage.removeItem("hakedis.takip_gorunum"); } catch (_) {}  // R15 genel süzgeç kaldırıldı (R15b)
    return { Depo, ay, v, durumSuz, sozSuz, sozSutunu, pozYon, pozSekmeleri, yonSozlesmeleri, sozGruplari, sozListesi, ustNo, taraf, YON, pozlar, aylar, aylarGorunen, eslesmeler,
             durumSayisi, DURUM_AD, paralar, sayiBicim, ayAdi, acik, detay, anahtar, ac_kapa, olcuMetni, sg, secenek, suzgecVar, sifirla, suzgecIsareti, bolumAcik, bolumDegis,
             pozSutunSayisi, yonOzeti, sozOzeti, durumOzeti, aylikOzeti, bolumAnahtarlari, hepsiniAc, acikSayisi };
  },
  template: `<div class="ust"><h1>Proje Takibi</h1><span class="kucuk" v-if="v">{{ v.proje.kod }} · {{ v.proje.ad }}</span><span class="bosluk"></span>
      <span class="kucuk">Rapor ayı</span><AySecici v-model="ay"/></div>
    <div class="sayfa">
      <div v-if="!Depo.secim.proje_id" class="bos">Soldaki menüden proje seçin.</div>
      <template v-else-if="v">
        <div v-if="!v.sozlesmeler.length" class="bos">Bu projede sözleşme yok.</div>
        <div class="bolum-araclari" v-else><span class="kucuk">Bölüme tıklayın; her bölümün kendi süzgeci içinde (“Göster”).</span>
          <button type="button" class="btn kucuk" @click="hepsiniAc(acikSayisi < bolumAnahtarlari.length)">{{ acikSayisi < bolumAnahtarlari.length ? 'Tümünü aç' : 'Tümünü kapat' }}</button></div>

        <AcilirBolum v-for="(t, yon) in v.yonler" :key="'ozet-' + yon" :baslik="'Özet — ' + (YON[yon] || yon)" :ozet="yonOzeti(t)" :suzgec="suzgecIsareti('ozet-' + yon)"
                     :acik="!!bolumAcik['ozet-' + yon]" @update:acik="a => bolumDegis('ozet-' + yon, a)">
          <BolumSuzgeci :secenekler="secenek('ozet-' + yon)" :durum="sg['ozet-' + yon]" :degisti="suzgecVar('ozet-' + yon)" @sifirla="sifirla('ozet-' + yon)"/>
          <div class="kartlar">
            <OzetKart v-if="sg['ozet-' + yon].guncel" baslik="Sözleşme (güncel kapsam)" :deger="paralar(t.guncel, '0')" :alt="'başlangıç ' + paralar(t.ilk, '0')"/>
            <OzetKart v-if="sg['ozet-' + yon].uretim" baslik="Üretim (birikmiş)" :deger="paralar(t.uretim, '0')" :alt="'bu ay ' + paralar(t.uretim_bu, '0') + ' · metraj'"/>
            <OzetKart v-if="sg['ozet-' + yon].yapilan" baslik="Hakedişe giren (birikmiş)" :deger="paralar(t.yapilan, '0')" :alt="'bu ay ' + paralar(t.bu, '0')" tur="iyi"/>
            <OzetKart v-if="sg['ozet-' + yon].fark" baslik="Hakedişe girmemiş üretim" :deger="paralar(t.uretim_farki, '0')" alt="üretim − hakediş (sonraki hakedişe)"
                      :tur="Object.values(t.uretim_farki || {}).some(x => Number(x) > 0) ? 'uyari' : ''"/>
            <OzetKart v-if="sg['ozet-' + yon].kalan" baslik="Kalan iş" :deger="paralar(t.kalan, '0')" alt="pozların kalanları toplamı (KDV hariç)" tur="uyari"/>
            <OzetKart v-if="sg['ozet-' + yon].asim" baslik="Aşım (sözleşme üstü)" :deger="paralar(t.asim, '0')" alt="kapsamı aşan pozlar" :tur="Object.keys(t.asim || {}).some(p => Number(t.asim[p])) ? 'hata' : ''"/>
          </div>
        </AcilirBolum>

        <AcilirBolum v-for="y in sozGruplari" :key="'soz-' + y.yon" :baslik="'Sözleşmeler — ' + y.baslik" :sayi="y.liste.length" :suzgec="suzgecIsareti('soz-' + y.yon)"
                     :ozet="sozOzeti(y) + (durumOzeti(y.liste) ? ' · ' + durumOzeti(y.liste) : '')"
                     :acik="!!bolumAcik['soz-' + y.yon]" @update:acik="a => bolumDegis('soz-' + y.yon, a)">
          <BolumSuzgeci :secenekler="secenek('soz-' + y.yon)" :durum="sg['soz-' + y.yon]" :degisti="suzgecVar('soz-' + y.yon)" @sifirla="sifirla('soz-' + y.yon)">
            <select v-model="sg['soz-' + y.yon].durum" class="suzgec-secim" title="Yalnız bu durumda pozu olan sözleşmeler"><option value="">Tüm sözleşmeler</option>
              <option v-for="(a, d) in DURUM_AD" :key="d" :value="d">{{ a }} pozu olan</option></select></BolumSuzgeci>
          <table class="tablo"><thead><tr><th>Sözleşme</th><th v-if="sg['soz-' + y.yon].taraf">{{ y.yon === 'idari' ? 'İşveren' : 'Bağlı olduğu idari' }}</th>
            <th class="s" v-if="sg['soz-' + y.yon].bedel">Güncel bedel</th><th class="s" v-if="sg['soz-' + y.yon].uretim">Üretim</th><th class="s" v-if="sg['soz-' + y.yon].hakedis">Hakediş</th>
            <th class="s" v-if="sg['soz-' + y.yon].fark">Girmemiş üretim</th><th class="s" v-if="sg['soz-' + y.yon].kalan">Kalan</th><th class="s" v-if="sg['soz-' + y.yon].asim">Aşım</th>
            <th v-if="sg['soz-' + y.yon].pozlar">Pozlar</th></tr></thead>
            <tbody><tr v-for="s in sozListesi(y)" :key="s.sozlesme_id"><td class="soz-hucre"><b>{{ s.no }}</b> <DemoRozet :k="s"/><div class="kucuk">{{ taraf(s.karsi_taraf_id).kisa || taraf(s.karsi_taraf_id).unvan }}{{ s.akis !== 'aylik' ? ' · onay akışı' : '' }}</div></td>
              <td class="kucuk" v-if="sg['soz-' + y.yon].taraf">{{ y.yon === 'idari' ? (taraf(s.karsi_taraf_id).kisa || '—') : (ustNo(s) ? '↳ ' + ustNo(s) : 'bağımsız') }}</td>
              <td class="s" v-if="sg['soz-' + y.yon].bedel">{{ paralar(s.toplam.guncel) }}</td><td class="s" v-if="sg['soz-' + y.yon].uretim">{{ paralar(s.toplam.uretim, '0') }}</td>
              <td class="s" v-if="sg['soz-' + y.yon].hakedis">{{ paralar(s.toplam.yapilan, '0') }}</td><td class="s uretim-fark" v-if="sg['soz-' + y.yon].fark">{{ paralar(s.toplam.uretim_farki, '') }}</td>
              <td class="s" v-if="sg['soz-' + y.yon].kalan">{{ paralar(s.toplam.kalan, '0') }}</td><td class="s" v-if="sg['soz-' + y.yon].asim">{{ paralar(s.toplam.asim, '') }}</td>
              <td class="kucuk pozlar-hucre" v-if="sg['soz-' + y.yon].pozlar"><span v-for="(n, d) in s.durum_sayilari" :key="d" :class="['durum-rozet', d]" style="margin-right:4px">{{ DURUM_AD[d] }} {{ n }}</span></td></tr></tbody></table>
          <div v-if="!sozListesi(y).length" class="bos">Seçili durumda pozu olan sözleşme yok.</div>
        </AcilirBolum>

        <AcilirBolum v-if="aylar.length" baslik="Aylık ilerleme" :sayi="aylar.length + ' ay'" :ozet="aylikOzeti" :suzgec="suzgecIsareti('aylik')"
                     :acik="!!bolumAcik.aylik" @update:acik="a => bolumDegis('aylik', a)">
          <BolumSuzgeci :secenekler="secenek('aylik')" :durum="sg.aylik" :degisti="suzgecVar('aylik')" @sifirla="sifirla('aylik')">
            <select v-model.number="sg.aylik.son" class="suzgec-secim" title="Gösterilecek dönem"><option :value="0">Tüm aylar</option><option :value="3">Son 3 ay</option>
              <option :value="6">Son 6 ay</option><option :value="12">Son 12 ay</option></select></BolumSuzgeci>
          <table class="tablo"><thead><tr><th>Ay</th><th class="s" v-if="sg.aylik.idari_uretim">İdari üretim</th><th class="s" v-if="sg.aylik.idari">İdari hakediş</th>
            <th class="s" v-if="sg.aylik.taseron_uretim">Taşeron üretim</th><th class="s" v-if="sg.aylik.taseron">Taşeron hakediş</th></tr></thead>
            <tbody><tr v-for="a in aylarGorunen" :key="a.ay"><td>{{ ayAdi(a.ay) }}</td>
              <td class="s kucuk" v-if="sg.aylik.idari_uretim">{{ paralar(a.idari_uretim, '') }}</td><td class="s" v-if="sg.aylik.idari">{{ paralar(a.idari, '') }}</td>
              <td class="s kucuk" v-if="sg.aylik.taseron_uretim">{{ paralar(a.taseron_uretim, '') }}</td><td class="s" v-if="sg.aylik.taseron">{{ paralar(a.taseron, '') }}</td></tr></tbody></table>
        </AcilirBolum>

        <AcilirBolum v-if="v.sozlesmeler.length" baslik="Poz bazında ilerleme" :sayi="pozSekmeleri.reduce((a, s) => a + s.sayi, 0)" :suzgec="suzgecIsareti('poz')"
                     :ozet="durumOzeti(v.sozlesmeler)" :acik="!!bolumAcik.poz" @update:acik="a => bolumDegis('poz', a)">
          <div class="satir poz-arac"><Sekmeler v-model="pozYon" :sekmeler="pozSekmeleri" style="margin:0"/></div>
          <BolumSuzgeci :secenekler="secenek('poz')" :durum="sg.poz" :degisti="suzgecVar('poz')" @sifirla="sifirla('poz')">
            <select v-model="sozSuz" class="suzgec-secim"><option value="">Tüm sözleşmeler</option><option v-for="s in yonSozlesmeleri" :key="s.sozlesme_id" :value="String(s.sozlesme_id)">{{ s.no }} · {{ taraf(s.karsi_taraf_id).kisa || taraf(s.karsi_taraf_id).unvan }}</option></select>
            <select v-model="durumSuz" class="suzgec-secim"><option value="">Tüm durumlar</option><option v-for="(a, d) in DURUM_AD" :key="d" :value="d">{{ a }} ({{ durumSayisi(d) }})</option></select>
            <span class="kucuk">{{ pozlar.length }} poz</span></BolumSuzgeci>
          <table class="metraj" style="margin-top:6px"><thead><tr><th v-if="sozSutunu">Sözleşme</th><th>Poz</th><th>İmalat</th><th class="s" v-if="sg.poz.miktar">Sözleşme</th>
            <th class="s" v-if="sg.poz.uretim">Üretim</th><th class="s" v-if="sg.poz.hakedis">Hakediş</th><th class="s" v-if="sg.poz.uretim">Girmemiş</th>
            <template v-if="sg.poz.miktar"><th class="s">Kalan</th><th class="s">Aşım</th></template><th>Durum</th><th v-if="sg.poz.uretim">Üretim %</th><th v-if="sg.poz.hakedis">Hakediş %</th>
            <template v-if="sg.poz.tutar"><th class="s">Hakediş tutarı</th><th class="s">Kalan tutar</th></template></tr></thead>
            <tbody><template v-for="r in pozlar" :key="r.sozlesme.sozlesme_id + r.uid"><tr>
              <td class="kucuk soz-no" v-if="sozSutunu">{{ r.sozlesme.no }}</td><td class="poz-no"><button class="ac-kapa" :class="{acik: acik[anahtar(r)]}" @click="ac_kapa(r)"
                :title="acik[anahtar(r)] ? 'Ayrıntıyı kapat' : 'Ay ay üretim ve hakediş'">{{ acik[anahtar(r)] ? '−' : '+' }}</button>{{ r.poz_no }}</td><td class="imalat">{{ r.tanim }} <span class="kucuk">{{ r.birim }}</span></td>
              <td class="s" v-if="sg.poz.miktar">{{ sayiBicim(r.miktar.guncel, 2) }}</td><td class="s" v-if="sg.poz.uretim">{{ sayiBicim(r.uretim.birikmis, 2) }}</td>
              <td class="s" v-if="sg.poz.hakedis">{{ sayiBicim(r.miktar.yapilan, 2) }}</td>
              <td class="s" v-if="sg.poz.uretim" :class="{'uretim-fark': Number(r.uretim.fark) > 0}">{{ Number(r.uretim.fark) ? sayiBicim(r.uretim.fark, 2) : '' }}</td>
              <template v-if="sg.poz.miktar"><td class="s">{{ sayiBicim(r.miktar.kalan, 2) }}</td>
                <td class="s" :style="Number(r.miktar.asim) ? 'color:var(--vurgu); font-weight:600' : ''">{{ Number(r.miktar.asim) ? sayiBicim(r.miktar.asim, 2) : '' }}</td></template>
              <td><span :class="['durum-rozet', r.durum]">{{ DURUM_AD[r.durum] }}</span></td><td v-if="sg.poz.uretim"><Ilerleme :oran="r.uretim_orani"/></td><td v-if="sg.poz.hakedis"><Ilerleme :oran="r.oran"/></td>
              <template v-if="sg.poz.tutar"><td class="s kucuk">{{ paralar(r.tutar.yapilan, '0') }}</td><td class="s kucuk">{{ paralar(r.tutar.kalan, '0') }}</td></template></tr>
              <tr class="detay-satir" :class="{acik: acik[anahtar(r)]}"><td :colspan="pozSutunSayisi"><div class="detay-kap"><div class="detay-ic"><div class="detay-icerik">
                <template v-if="r.ortak">
                  <div class="kucuk" style="margin-bottom:4px"><b>{{ r.poz_no }}</b> {{ r.tanim }} — ortak poz: {{ r.ortak.length }} sözleşmeye bölünmüş (paylar sözleşme miktarından)</div>
                  <table class="detay-tablo"><thead><tr><th>Sözleşme</th><th class="s">Pay</th><th class="s">Sözleşme</th><th class="s">Üretim</th><th class="s">Hakediş</th>
                    <th class="s">Kalan</th><th class="s">Aşım</th><th>Hakediş %</th><th class="s">Hakediş tutarı</th></tr></thead>
                    <tbody><tr v-for="x in r.ortak" :key="x.sozlesme.sozlesme_id"><td><b>{{ x.sozlesme.no }}</b> <span class="kucuk">{{ taraf(x.sozlesme.karsi_taraf_id).kisa || taraf(x.sozlesme.karsi_taraf_id).unvan }}</span></td>
                      <td class="s"><b>%{{ sayiBicim(x.pay, 1) }}</b></td><td class="s">{{ sayiBicim(x.miktar.guncel, 2) }}</td><td class="s">{{ sayiBicim(x.uretim.birikmis, 2) }}</td>
                      <td class="s">{{ sayiBicim(x.miktar.yapilan, 2) }}</td><td class="s">{{ sayiBicim(x.miktar.kalan, 2) }}</td>
                      <td class="s">{{ Number(x.miktar.asim) ? sayiBicim(x.miktar.asim, 2) : '' }}</td><td><Ilerleme :oran="x.oran"/></td>
                      <td class="s">{{ paralar(x.tutar.yapilan, '0') }}</td></tr></tbody></table>
                </template>
                <template v-else-if="detay[anahtar(r)] && !detay[anahtar(r)].hata">
                  <div class="kucuk" style="margin-bottom:4px"><b>{{ r.sozlesme.no }} · {{ r.poz_no }}</b> {{ r.tanim }} — ay ay üretim (metraj) ve hakediş, {{ ayAdi(ay) }} sonuna kadar
                    · sözleşme {{ sayiBicim(detay[anahtar(r)].guncel, 2) }} {{ r.birim }}</div>
                  <table class="detay-tablo" v-if="detay[anahtar(r)].aylar.length"><thead><tr><th>Ay</th><th class="s">Üretim</th><th class="s">Hakediş</th><th class="s">Fark</th>
                    <th class="s">Birikmiş üretim</th><th class="s">Birikmiş hakediş</th><th class="s">Hakediş tutarı</th><th>Açıklama (metraj satırları · hakediş notu)</th></tr></thead>
                    <tbody><tr v-for="x in detay[anahtar(r)].aylar" :key="x.ay">
                      <td style="white-space:nowrap">{{ x.ay === 'gecis' ? 'Ayı yok (eski)' : ayAdi(x.ay) }}<span class="kucuk" v-if="x.hakedis_no"> · {{ x.hakedis_no }}. hak.</span></td>
                      <td class="s">{{ sayiBicim(x.uretim, 2) }}</td><td class="s"><b>{{ sayiBicim(x.hakedis, 2) }}</b></td>
                      <td class="s" :class="{'uretim-fark': Number(x.fark) > 0}" :style="Number(x.fark) < 0 ? 'color:var(--vurgu)' : ''">{{ Number(x.fark) ? sayiBicim(x.fark, 2) : '' }}</td>
                      <td class="s">{{ sayiBicim(x.uretim_kum, 2) }}</td><td class="s">{{ sayiBicim(x.hakedis_kum, 2) }}</td>
                      <td class="s" style="white-space:nowrap">{{ paralar(x.hakedis_tutar, '') }}</td>
                      <td class="kucuk" style="max-width:520px; white-space:normal">{{ olcuMetni(x) }}<i v-if="x.not">{{ x.olcu.length ? ' · ' : '' }}not: {{ x.not }}</i></td></tr></tbody>
                    <tfoot><tr><td class="s">Toplam</td><td class="s"><b>{{ sayiBicim(detay[anahtar(r)].toplam.uretim, 2) }}</b></td><td class="s"><b>{{ sayiBicim(detay[anahtar(r)].toplam.hakedis, 2) }}</b></td>
                      <td class="s uretim-fark">{{ Number(detay[anahtar(r)].toplam.fark) ? sayiBicim(detay[anahtar(r)].toplam.fark, 2) : '' }}</td>
                      <td colspan="4" class="kucuk">hakedişe göre kalan {{ sayiBicim(detay[anahtar(r)].toplam.kalan, 2) }} {{ r.birim }}</td></tr></tfoot></table>
                  <div v-else class="kucuk">Bu poz için {{ ayAdi(ay) }} sonuna kadar üretim ya da hakediş yok.</div>
                </template>
                <div v-else-if="detay[anahtar(r)]" class="rozet hata">{{ detay[anahtar(r)].hata }}</div>
                <div v-else class="kucuk">Yükleniyor…</div>
              </div></div></div></td></tr></template></tbody></table>
          <div v-if="!pozlar.length" class="bos">Seçili süzgeçte poz yok.</div>
        </AcilirBolum>

        <AcilirBolum v-if="v.karsilastirma.length" baslik="İdari ↔ taşeron (eşlenen pozlar)" :sayi="v.karsilastirma.length" :suzgec="suzgecIsareti('eslesme')"
                     ozet="taşeronun yaptığı ile idariye giren miktar ve tutar" :acik="!!bolumAcik.eslesme" @update:acik="a => bolumDegis('eslesme', a)">
          <BolumSuzgeci :secenekler="secenek('eslesme')" :durum="sg.eslesme" :degisti="suzgecVar('eslesme')" @sifirla="sifirla('eslesme')">
            <label class="onay kucuk"><input type="checkbox" v-model="sg.eslesme.farkli"> yalnız miktarı farklı olanlar</label>
            <span class="kucuk">{{ eslesmeler.length }} / {{ v.karsilastirma.length }}</span></BolumSuzgeci>
          <table class="tablo"><thead><tr><th>Taşeron poz</th><th>İdari poz</th><template v-if="sg.eslesme.miktar"><th class="s">Taşeron yapılan</th><th class="s">İdari yapılan</th></template>
            <template v-if="sg.eslesme.tutar"><th class="s">Taşeron tutar</th><th class="s">İdari tutar</th></template></tr></thead>
            <tbody><tr v-for="(k, i) in eslesmeler" :key="i"><td>{{ k.taseron_sozlesme }} · {{ k.poz_no }} <span class="kucuk">{{ k.tanim }}</span></td><td>{{ k.idari_sozlesme }} · {{ k.idari_poz_no }}</td>
              <template v-if="sg.eslesme.miktar"><td class="s">{{ sayiBicim(k.taseron_yapilan, 2) }} {{ k.birim }}</td><td class="s">{{ sayiBicim(k.idari_yapilan, 2) }}</td></template>
              <template v-if="sg.eslesme.tutar"><td class="s">{{ paralar(k.taseron_tutar, '0') }}</td><td class="s">{{ paralar(k.idari_tutar, '0') }}</td></template></tr></tbody></table>
          <div v-if="!eslesmeler.length" class="bos">Miktarı farklı eşleşme yok.</div>
        </AcilirBolum>
      </template>
      <div v-else class="bos">Yükleniyor…</div>
    </div>`,
};

/* ---------------------------------------------------------------- Gelişmiş: günlük akışı kesmeyen eski / ayrıntılı ekranlar */
B.GelismisEkrani = {
  setup() {
    const uyarlama = ref(null);
    onMounted(async () => { try { uyarlama.value = await API.get("/api/aylik/uyarlama"); } catch (_) {} });
    const OGELER = [
      ["#/gelismis/hakedis", "fis", "Onay akışı hakedişleri", "Gönder → işveren dönüşü → paraf → onay, fatura."],
      ["#/gelismis/metraj", "metraj", "Metraj defteri + puantaj + ihzarat", "Onay akışı sözleşmelerinin hakediş numaralı defteri; yevmiye puantajı."],
      ["#/gelismis/sozlesme", "belge", "Sözleşme (ayrıntılı)", "Kural seti katmanları, bileşenli / oranlı fiyat, zeyilname, zorunlu belgeler, Teklif'ten aktarım."],
      ["#/gelismis/takip", "takvim", "Teminat · belge · kabul · ceza", "Uyarı panosu, zorunlu belge engeli, teminat iadesi."],
      ["#/gelismis/tahsilat", "cuzdan", "Tahsilat / ödeme", "Alacak / borç yaşlandırma, FIFO eşleşme."],
      ["#/gelismis/rapor", "tablo", "Rapor ve muhasebe", "Marj, nakit projeksiyonu, taslak muhasebe fişi (CSV / XLSX)."],
      ["#/ayarlar", "ayar", "Parametreler · kural setleri · denetim", "Yürürlük tarihli oranlar, şablon / işveren kural setleri, denetim kaydı, yedek."],
    ];
    return { uyarlama, OGELER };
  },
  template: `<div class="ust"><h1>Gelişmiş</h1><span class="kucuk">günlük aylık girişi kesmeyen ayrıntılı ekranlar</span></div>
    <div class="sayfa">
      <div class="gelismis-izgara"><a v-for="[h, ik, b, a] in OGELER" :key="h" :href="h"><div class="ozet-kart"><div class="d" style="font-size:15px"><Ikon :ad="ik"/> {{ b }}</div><div class="a">{{ a }}</div></div></a></div>
      <div class="panel" style="margin-top:14px" v-if="uyarlama && uyarlama.length"><h3>Uyarlama raporu <span class="kucuk">(aylık akışa otomatik dönüştürülmeyen eski kayıtlar)</span></h3>
        <table class="tablo"><thead><tr><th>Sözleşme</th><th>Tür</th><th>Ayrıntı</th><th>Neden</th></tr></thead>
          <tbody><tr v-for="(u, i) in uyarlama" :key="i"><td>{{ u.sozlesme }}</td><td>{{ u.tur }}</td><td class="kucuk">{{ u.no ? u.no + ' nolu · ' + u.durum : (u.kalem_uid + ' · ' + u.satir + ' satır') }}</td><td class="kucuk">{{ u.neden }}</td></tr></tbody></table></div>
    </div>`,
};
