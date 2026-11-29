/* H5 Hakedişler: sözleşme başına hakediş listesi, satır tablosu (önceki / bu dönem / kümülatif), para birimi başına ödeme hesabı,
   yeni hakediş, metrajdan güncelle, onayla (hesap dondurulur), onaylı → faturalandı → ödendi.
   H9: gönder (sürüm R0, R1 …) → işveren dönüşü (kalem kararları) / revizyona al → düzeltme; paraf; geçmiş + sürüm farkı.
   Tutar istemcide hesaplanmaz: kayıtlı → GET /api/hakedis/{id}/hesap, taslak → POST /api/hakedis/onizle (350 ms). */

const ONAYLI_DURUMLAR = ["onayli", "faturalandi", "odendi"];
const ACIK_DURUM_SECENEK = ["taslak", "gonderildi", "isveren_incelemede", "duzeltme"];
const ILERLEME = { onayli: "faturalandi", faturalandi: "odendi" };
const KAYNAK_ETIKET = { metraj: "metraj", puantaj: "puantaj", talep: "elle", onay: "işveren" };

B.HakedislerEkrani = {
  components: { DemoRozet, SayiGirdi: B.SayiGirdi, Modal: B.Modal },
  setup() {
    const secili = ref(null);
    const kayit = computed(() => Depo.hakedisler.find((h) => h.id === secili.value) || null);
    const taslak = ref(null);
    const hesap = ref(null);
    const ara = ref("");
    const yeniAc = ref(false);
    const yeniVeri = ref({ sozlesme_id: null, tarih: new Date().toISOString().slice(0, 10), tur: "ara" });
    const onayAc = ref(false);
    const onayVeri = ref({ rol: "Proje müdürü", onaylayan: "", not: "", belge_gerekce: "" });
    const gecmis = gecmisKullan(taslak);
    const degisti = computed(() => taslak.value && JSON.stringify(taslak.value) !== JSON.stringify(kayit.value || null));
    const kilitli = computed(() => !!taslak.value && ONAYLI_DURUMLAR.includes(taslak.value.durum));
    const duzenlenir = computed(() => !!taslak.value && ["taslak", "duzeltme"].includes(taslak.value.durum));
    const gonderilmis = computed(() => !!taslak.value && ["gonderildi", "isveren_incelemede"].includes(taslak.value.durum));

    const soz = (id) => (Depo.sozlesmeler.find((s) => s.id === id) || {});
    const taraf = (id) => (Depo.taraflar.find((t) => t.id === id) || {});
    const proje = (id) => (Depo.projeler.find((p) => p.id === id) || {});
    const TUR_AD = { kesin: "Kesin", teminat_iadesi: "Teminat iadesi", avans: "Avans", duzeltme: "Düzeltme" };
    const etiket = (h) => `${h.no} Nolu${h.tur && h.tur !== "ara" ? ` (${TUR_AD[h.tur] || h.tur})` : ""}`;
    const tarafAdi = (s) => taraf(s.karsi_taraf_id).kisa || taraf(s.karsi_taraf_id).unvan || "—";

    const gruplu = computed(() => {
      const q = trKucuk(ara.value.trim());
      const g = {};
      for (const h of [...Depo.hakedisler].filter((x) => x.akis !== "aylik").sort((a, b) => (a.sozlesme_id - b.sozlesme_id) || (b.no - a.no))) {
        const s = soz(h.sozlesme_id);
        const baslik = `${proje(s.proje_id).kod || "—"} · ${s.no || "?"}`;
        if (q && !trKucuk(`${baslik} ${tarafAdi(s)} ${h.no}`).includes(q)) continue;
        (g[baslik] = g[baslik] || []).push(h);
      }
      return g;
    });

    async function hesapGetir() {
      if (!taslak.value) { hesap.value = null; return; }
      try {
        hesap.value = degisti.value || !taslak.value.id ? await API.post("/api/hakedis/onizle", taslak.value)
          : await API.get(`/api/hakedis/${taslak.value.id}/hesap`);
      } catch (e) { hesap.value = { hata: e.message }; }
    }
    let zaman = null;
    watch(taslak, () => { clearTimeout(zaman); zaman = setTimeout(hesapGetir, 350); }, { deep: true });

    function sec(h) {
      if (degisti.value && !confirm("Kaydedilmemiş değişiklikler kaybolacak. Devam?")) return;
      gcm.value = null;
      secili.value = h.id;
      taslak.value = JSON.parse(JSON.stringify(h));
      gecmis.sifirla();
      hesapGetir();
    }
    async function tazele(h) {
      await depoYukle("hakedisler", "metrajlar", "puantajlar", "donemler");
      if (h) { secili.value = h.id; taslak.value = JSON.parse(JSON.stringify(Depo.hakedisler.find((x) => x.id === h.id) || h)); }
      hesapGetir();
    }

    // ---- satır düzenleme: talep / işveren onayı (kümülatif miktar; boş = metraj / puantajdan)
    function satir(uid, olustur) {
      let r = (taslak.value.satirlar || []).find((x) => x.kalem_uid === uid);
      if (!r && olustur) { r = { kalem_uid: uid, talep: {} }; (taslak.value.satirlar = taslak.value.satirlar || []).push(r); }
      return r;
    }
    const talepDeger = (uid) => { const r = satir(uid); return r && r.talep ? r.talep.toplam_miktar ?? null : null; };
    function talepYaz(uid, v) {
      const r = satir(uid, true);
      r.talep = { ...(r.talep || {}) };
      if (v === null || v === "" || v === undefined) delete r.talep.toplam_miktar; else r.talep.toplam_miktar = v;
    }
    const onayDeger = (uid) => { const r = satir(uid); return r && r.onay ? r.onay.toplam_miktar ?? null : null; };
    function onayYaz(uid, v) {
      const r = satir(uid, true);
      if (v === null || v === "" || v === undefined) { if (r.onay) { delete r.onay.toplam_miktar; if (!r.onay.gerekce) delete r.onay; } return; }
      r.onay = { karar: "kismi", ...(r.onay || {}), toplam_miktar: v };
    }
    const onayNotu = (uid) => { const r = satir(uid); return r && r.onay ? [r.onay.karar, r.onay.gerekce].filter(Boolean).join(" — ") : ""; };

    // ---- işlemler
    async function kaydet() {
      try {
        const h = await API.put(`/api/kayit/hakedisler/${taslak.value.id}`, taslak.value);
        await tazele(h);
        bildir(`${h.no} nolu hakediş kaydedildi`, "basari");
      } catch (e) { bildir(e.message, "hata"); }
    }
    async function metrajdan() {
      if (degisti.value && !confirm("Kaydedilmemiş değişiklikler kaybolacak; talepler metraj ve puantajdan yeniden alınsın mı?")) return;
      try {
        const h = await API.post(`/api/hakedis/${taslak.value.id}/metrajdan`, {});
        await tazele(h);
        bildir("Talepler metraj ve puantajdan güncellendi (işveren kararları korundu)", "basari");
      } catch (e) { bildir(e.message, "hata"); }
    }
    function yeniAcKapa() {
      const s = soz(taslak.value ? taslak.value.sozlesme_id : null);
      yeniVeri.value = { sozlesme_id: s.id || null, tarih: new Date().toISOString().slice(0, 10), tur: "ara" };
      yeniAc.value = true;
    }
    async function yeniOlustur() {
      if (!yeniVeri.value.sozlesme_id) { bildir("Sözleşme seçin", "hata"); return; }
      try {
        const h = await API.post("/api/hakedis/yeni", yeniVeri.value);
        yeniAc.value = false;
        await tazele(h);
        bildir(`${h.no} nolu hakediş açıldı (dönem ${h.tarih.slice(0, 7)})`, "basari");
      } catch (e) { bildir(e.message, "hata"); }
    }
    async function onayla() {
      if (!onayVeri.value.onaylayan.trim()) { bildir("Onaylayan adı / kodu gerekli", "hata"); return; }
      try {
        const h = await API.post(`/api/hakedis/${taslak.value.id}/onayla`, onayVeri.value);
        onayAc.value = false;
        await tazele(h);
        bildir(`${h.no} nolu hakediş onaylandı; hesap donduruldu`, "basari");
      } catch (e) { bildir(e.message, "hata"); }
    }
    async function ilerle() {
      const yeni = ILERLEME[taslak.value.durum];
      if (!yeni || !confirm(`Durum “${ETIKET.durum[yeni]}” olsun mu?`)) return;
      try { const h = await API.put(`/api/kayit/hakedisler/${taslak.value.id}`, { ...kayit.value, durum: yeni }); await tazele(h); }
      catch (e) { bildir(e.message, "hata"); }
    }
    async function sil() {
      if (!confirm(`${taslak.value.no} nolu hakediş silinsin mi?`)) return;
      try {
        await API.sil(`/api/kayit/hakedisler/${taslak.value.id}`);
        secili.value = null; taslak.value = null; hesap.value = null;
        await depoYukle("hakedisler");
      } catch (e) { bildir(e.message, "hata"); }
    }

    const acikSozlesmeler = computed(() => Depo.sozlesmeler.filter((s) => s.aktif !== false));
    const oncekiVar = computed(() => hesap.value && hesap.value.onceki_no);
    const idari = computed(() => taslak.value && soz(taslak.value.sozlesme_id).yon === "idari");
    const taseron = computed(() => taslak.value && soz(taslak.value.sozlesme_id).yon === "taseron");
    const isverenDoldur = computed(() => {
      const kod = taslak.value && soz(taslak.value.sozlesme_id).isveren_sablonu;
      return !!kod && ((Depo.sabitler || {}).isveren_sablonlari || []).some((x) => x.kod === kod && x.doldur !== false);
    });
    const onizleAc = ref(false);

    // ---- H7 fatura (onaylı idari hakediş): taslak sunucuda (fatura.taslak), kayıt POST
    const faturaAc = ref(false);
    const fv = ref({ taslaklar: [], faturalar: [] });
    const ff = ref({});
    const bugun = () => new Date().toISOString().slice(0, 10);
    async function faturaYukle() {
      try {
        fv.value = await API.get(`/api/hakedis/${taslak.value.id}/fatura`);
        for (const t of fv.value.taslaklar) {
          ff.value[t.para] = { no: "", tarih: (ff.value[t.para] || {}).tarih || bugun(), kur: t.kur ? t.kur.deger : null };
        }
      } catch (e) { bildir(e.message, "hata"); }
    }
    async function faturaAcKapa() { ff.value = {}; faturaAc.value = true; await faturaYukle(); }
    async function faturaYenile(pb) {
      const f = ff.value[pb];
      try {
        const q = new URLSearchParams({ para: pb, tarih: f.tarih || bugun(), ...(f.kur ? { kur: f.kur } : {}) });
        const r = await API.get(`/api/hakedis/${taslak.value.id}/fatura?${q}`);
        const i = fv.value.taslaklar.findIndex((t) => t.para === pb);
        fv.value.taslaklar[i] = r.taslaklar[0];
        if (!f.kur && r.taslaklar[0].kur) f.kur = r.taslaklar[0].kur.deger;
      } catch (e) { bildir(e.message, "hata"); }
    }
    async function faturaKes(pb) {
      const f = ff.value[pb];
      try {
        const r = await API.post(`/api/hakedis/${taslak.value.id}/fatura`, { para: pb, no: f.no, tarih: f.tarih, kur: pb === "TL" ? null : f.kur });
        bildir(`${r.no} kaydedildi (${pb})`, "basari");
        await tazele(kayit.value);
        await faturaYukle();
      } catch (e) { bildir(e.message, "hata"); }
    }
    // ---- H9: gönder / işveren dönüşü / revizyon / paraf / geçmiş
    const islemAc = ref(null);  // "gonder" | "isveren" | "paraf"
    const iv = ref({ not: "", rol: "", onaylayan: "", onayla: false, belge_gerekce: "", kararlar: {} });
    function islemBaslat(tur) {
      iv.value = { not: "", rol: tur === "paraf" ? "Şantiye şefi" : "İşveren", onaylayan: "", onayla: false, belge_gerekce: "", kararlar: {} };
      kars.value = null;
      if (tur === "isveren") {
        for (const r of (hesap.value && hesap.value.satirlar) || []) {
          if (sifirMi(r.miktar.toplam) && sifirMi(r.miktar.onceki)) continue;
          iv.value.kararlar[r.uid] = { karar: "kabul", toplam_miktar: Number(r.miktar.toplam), gonderilen: Number(r.miktar.toplam), gerekce: "",
                                        poz_no: r.poz_no, tanim: r.tanim, birim: r.birim };
        }
      }
      islemAc.value = tur;
    }
    async function islemYap() {
      const tur = islemAc.value, id = taslak.value.id;
      try {
        let h;
        if (tur === "gonder") h = await API.post(`/api/hakedis/${id}/gonder`, { not: iv.value.not });
        else if (tur === "paraf") { await API.post(`/api/hakedis/${id}/paraf`, iv.value); h = kayit.value; }
        else {
          const kararlar = {};
          for (const [uid, k] of Object.entries(iv.value.kararlar)) {
            if (k.karar === "kabul" && k.toplam_miktar === k.gonderilen) kararlar[uid] = { karar: "kabul", gerekce: k.gerekce };
            else kararlar[uid] = { karar: k.karar === "kabul" ? "kismi" : k.karar, toplam_miktar: k.karar === "red" ? 0 : k.toplam_miktar, gerekce: k.gerekce };
          }
          h = await API.post(`/api/hakedis/${id}/isveren`, { kararlar, not: iv.value.not, onayla: iv.value.onayla, rol: iv.value.rol, onaylayan: iv.value.onaylayan,
                                                              belge_gerekce: iv.value.onayla ? iv.value.belge_gerekce : "" });
        }
        islemAc.value = null;
        await tazele(h);
        gecmisYukle();
        bildir({ gonder: `Gönderildi (R${h.revizyon ?? 0})`, paraf: "Paraf kaydedildi", isveren: `İşveren dönüşü girildi · ${ETIKET.durum[h.durum]}` }[tur], "basari");
      } catch (e) { bildir(e.message, "hata"); }
    }
    async function revizeEt() {
      if (!confirm("Gönderilmiş hakediş düzeltmeye alınsın mı? (Yeniden gönderimde R+1 olur)")) return;
      try { const h = await API.post(`/api/hakedis/${taslak.value.id}/revize`, {}); await tazele(h); gecmisYukle(); }
      catch (e) { bildir(e.message, "hata"); }
    }
    const kars = ref(null);
    async function gelenExcel(e) {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append("dosya", f);
      try {
        const r = await fetch(`/api/hakedis/${taslak.value.id}/karsilastir`, { method: "POST", body: fd });
        const j = await r.json();
        if (!r.ok) throw new Error(j.detail || r.statusText);
        kars.value = j;
        for (const [uid, k] of Object.entries(j.kararlar)) {
          if (iv.value.kararlar[uid]) Object.assign(iv.value.kararlar[uid], { karar: k.karar, toplam_miktar: k.toplam_miktar, gerekce: k.gerekce });
        }
        bildir(`${f.name}: ${j.ozet}`, j.kararlar && Object.keys(j.kararlar).length ? "uyari" : "basari");
      } catch (err) { bildir(err.message, "hata"); }
      e.target.value = "";
    }
    const gcm = ref(null);
    async function gecmisYukle() {
      if (!taslak.value || !taslak.value.id) return;
      try { gcm.value = await API.get(`/api/hakedis/${taslak.value.id}/gecmis`); } catch (e) { bildir(e.message, "hata"); }
    }
    const SURUM_ETIKET = { gonderim: "📤 Gönderim", isveren_donusu: "↩ İşveren dönüşü", revizyon: "✎ Revizyona alındı" };
    const kisaZaman = (z) => (z || "").replace("T", " ").slice(0, 16);
    const pozAdi = (uid) => (((hesap.value && hesap.value.satirlar) || []).find((r) => r.uid === uid) || {}).poz_no || uid;
    const FATURA_SATIR = [["matrah", "Mal hizmet toplamı"], ["kdv", "KDV"], ["tevkifat", "Tevkifat"], ["vergiler_dahil", "Vergiler dahil toplam"], ["odenecek", "Ödenecek"]];
    const faturaDeger = (t, a) => (a === "tevkifat" ? (t.tevkifat ? t.tevkifat.tutar : 0) : t[a]);
    const sayi = (v, b = 2) => (v === null || v === undefined || v === "" ? "" : sayiBicim(Number(v), b));
    const sifirMi = (v) => !v || Number(v) === 0;
    const tutarBu = (r) => Object.entries(r.tutar || {}).map(([p, t]) => paraYaz(Number(t.bu), p)).join(" + ");

    return { Depo, ETIKET, KAYNAK_ETIKET, ACIK_DURUM_SECENEK, ONAYLI_DURUMLAR, ILERLEME, secili, taslak, hesap, ara, gruplu, soz, taraf, proje, etiket, tarafAdi,
             sec, degisti, kilitli, gecmis, kaydet, metrajdan, yeniAc, yeniVeri, yeniAcKapa, yeniOlustur, onayAc, onayVeri, onayla, ilerle, sil,
             acikSozlesmeler, oncekiVar, idari, taseron, isverenDoldur, onizleAc, duzenlenir, gonderilmis, islemAc, iv, islemBaslat, islemYap, revizeEt,
             gcm, gecmisYukle, SURUM_ETIKET, kisaZaman, pozAdi, kars, gelenExcel, faturaAc, fv, ff, faturaAcKapa, faturaYenile, faturaKes, FATURA_SATIR, faturaDeger, sayi, sifirMi, tutarBu, talepDeger, talepYaz, onayDeger, onayYaz, onayNotu, paraYaz, SEMBOL };
  },
  template: `<div class="ust"><h1>Hakedişler</h1><span class="bosluk"></span>
      <template v-if="taslak"><span class="kucuk" v-if="degisti">● kaydedilmedi</span>
        <button class="btn" :disabled="!gecmis.durum.geri" @click="gecmis.geriAl" title="Geri al (Ctrl+Z)">↶</button>
        <button class="btn" :disabled="!gecmis.durum.ileri" @click="gecmis.yinele" title="Yinele (Ctrl+Y)">↷</button>
        <template v-if="taslak.id"><button class="btn" :disabled="degisti" @click="onizleAc = true" title="Örnek Yapı hakediş belgesi (önce kaydedin)"><Ikon ad="goz"/> Önizle</button>
          <a class="btn" :class="{pasif: degisti}" :href="degisti ? null : '/api/hakedis/' + taslak.id + '/excel'" title="Örnek Yapı R6 Excel (cikti/ klasörüne de yazılır)"><Ikon ad="tablo"/> Excel</a>
          <a class="btn" :class="{pasif: degisti}" :href="degisti ? null : '/api/hakedis/' + taslak.id + '/pdf'" title="PDF (cikti/ klasörüne de yazılır)"><Ikon ad="belge"/> PDF</a>
          <a class="btn" v-if="isverenDoldur" :class="{pasif: degisti}" :href="degisti ? null : '/api/hakedis/' + taslak.id + '/excel?bicim=isveren'"
             title="İşverenin kendi Excel şablonu (formülleri korunur)"><Ikon ad="tablo"/> İşveren Excel ({{ (soz(taslak.sozlesme_id).isveren_sablonu || '').toLocaleUpperCase('tr-TR') }})</a></template>
        <button class="btn" v-if="idari && kilitli" @click="faturaAcKapa" title="Para birimi başına e-fatura bilgisi (kur, TL karşılıkları)"><Ikon ad="fis"/> Fatura</button>
        <button class="btn tehlike" v-if="duzenlenir" @click="sil"><Ikon ad="sil"/> Sil</button>
        <button class="btn" v-if="duzenlenir" @click="metrajdan" title="Talepleri metraj defteri ve puantajdan yeniden al"><Ikon ad="metraj"/> Metrajdan güncelle</button>
        <button class="btn" v-if="ILERLEME[taslak.durum]" @click="ilerle">→ {{ ETIKET.durum[ILERLEME[taslak.durum]] }}</button>
        <button class="btn" v-if="!kilitli && taslak.id" :disabled="degisti" @click="islemBaslat('paraf')" title="Ara onay: kim, ne zaman, hangi hesabı gördü (dondurmaz)"><Ikon ad="kalem"/> Paraf</button>
        <button class="btn" v-if="duzenlenir && taslak.id" :disabled="degisti" @click="islemBaslat('gonder')" title="İşverene gönder: hesap sürüm olarak dondurulur (R0, R1 …)"><Ikon ad="gonder"/> Gönder</button>
        <template v-if="gonderilmis"><button class="btn" @click="revizeEt" title="Düzeltmeye al (işveren dönüşü beklemeden)">✎ Revizyona al</button>
          <button class="btn birincil" @click="islemBaslat('isveren')" title="İşverenin kalem kararları (kabul / kısmi / red)">↩ İşveren dönüşü</button></template>
        <button class="btn" v-if="!kilitli" :disabled="degisti" @click="onayAc = true" :title="degisti ? 'Önce kaydedin' : 'Hesap dondurulur, onay kaydı yazılır'">✔ Onayla</button>
        <button class="btn birincil" v-if="duzenlenir" :disabled="!degisti" @click="kaydet">Kaydet</button></template></div>
    <div class="kutuphane">
      <div class="kayitlar">
        <div class="ara"><input v-model="ara" placeholder="Ara: proje, sözleşme, taraf"><div class="satir"><button class="btn birincil" @click="yeniAcKapa">+ Yeni hakediş</button></div></div>
        <ul><template v-for="(liste, baslik) in gruplu" :key="baslik"><li class="grup">{{ baslik }}</li>
          <li v-for="h in liste" :key="h.id" :class="{secili: h.id===secili}" @click="sec(h)">
            <div>{{ etiket(h) }} · {{ tarafAdi(soz(h.sozlesme_id)) }} <DemoRozet :k="h"/></div>
            <div class="k">{{ h.tarih }} · <span :class="['rozet', ONAYLI_DURUMLAR.includes(h.durum) ? 'verildi' : 'taslak']">{{ ETIKET.durum[h.durum] || h.durum }}</span></div></li></template></ul>
        <div v-if="!Depo.hakedisler.length" class="bos">Hakediş yok. “+ Yeni hakediş” ile açın.</div>
      </div>
      <div class="form-panel" v-if="taslak">
        <div style="display:flex; gap:12px; align-items:baseline; flex-wrap:wrap; margin-bottom:8px">
          <h2 style="margin:0">{{ etiket(taslak) }} hakediş</h2>
          <span>{{ soz(taslak.sozlesme_id).no }} · {{ ETIKET.yon[soz(taslak.sozlesme_id).yon] }} · {{ tarafAdi(soz(taslak.sozlesme_id)) }}</span>
          <span class="kucuk">dönem {{ hesap && hesap.donem }} · önceki: {{ oncekiVar ? hesap.onceki_no + ' nolu (saklı değer)' : 'yok' }}</span>
          <span class="bosluk"></span>
          <span v-if="kilitli" class="rozet verildi" title="Onaylı hakediş değiştirilemez; düzeltme sonraki hakedişte"><Ikon ad="kilit"/> {{ ETIKET.durum[taslak.durum] }} · hesap dondurulmuş</span>
          <span v-else class="rozet taslak">{{ ETIKET.durum[taslak.durum] }}<template v-if="taslak.revizyon !== undefined"> · R{{ taslak.revizyon }}{{ taslak.gonderim_tarihi ? ' · ' + taslak.gonderim_tarihi : '' }}</template></span>
        </div>
        <div class="izgara" v-if="duzenlenir" style="margin-bottom:8px">
          <label class="alan"><span>Tarih</span><input type="date" v-model="taslak.tarih"></label>
          <label class="alan"><span>Tür</span><select v-model="taslak.tur"><option value="ara">Ara</option><option value="kesin">Kesin</option></select></label>
          <label class="alan" style="grid-column: span 3"><span>Not</span><input v-model="taslak.not"></label>
        </div>
        <div v-else-if="gonderilmis" class="rozet uyari" style="white-space:normal; display:block; margin-bottom:8px"><Ikon ad="gonder"/> İşverene gönderildi (R{{ taslak.revizyon || 0 }}). Değişiklik için “Revizyona al”; işverenin kararları için “İşveren dönüşü”.</div>
        <div v-else-if="taslak.not" class="kucuk" style="margin-bottom:8px">{{ taslak.not }}</div>
        <div v-if="hesap && hesap.hata" class="rozet hata" style="white-space:normal; margin-bottom:8px">{{ hesap.hata }}</div>
        <div v-if="hesap && hesap.uyarilar && hesap.uyarilar.length" class="rozet uyari" style="white-space:normal; margin-bottom:8px; display:block">
          ⚠ <span v-for="(u, i) in hesap.uyarilar" :key="i">{{ u }}<br v-if="i < hesap.uyarilar.length - 1"></span></div>

        <details class="kart" open v-if="hesap && hesap.satirlar"><summary>İmalat ve miktarlar <span class="ozet">{{ hesap.satirlar.length }} kalem · kümülatif; boş kutu = metraj / puantajdan</span></summary><div class="ic" style="overflow-x:auto">
          <table class="metraj"><thead><tr><th>Poz</th><th>Tanım</th><th>Birim</th><th class="s">Sözleşme</th><th class="s">Önceki</th><th class="s">Bu dönem</th>
            <th class="s">Kümülatif</th><th class="s">%</th><th>Kaynak</th><th class="s" v-if="duzenlenir">Talep (küm.)</th><th class="s" v-if="duzenlenir && idari">İşveren onayı (küm.)</th>
            <th class="s">Bu dönem tutar</th></tr></thead>
            <tbody><tr v-for="r in hesap.satirlar" :key="r.uid" :style="sifirMi(r.miktar.toplam) && sifirMi(r.miktar.onceki) ? 'opacity:.55' : ''">
              <td>{{ r.poz_no }}</td><td>{{ r.tanim }}<div class="kucuk" v-if="onayNotu(r.uid)">işveren: {{ onayNotu(r.uid) }}</div></td><td>{{ r.birim }}</td>
              <td class="s">{{ sayi(r.sozlesme_miktari) }}</td><td class="s">{{ sayi(r.miktar.onceki) }}</td><td class="s"><b>{{ sayi(r.miktar.bu) }}</b></td>
              <td class="s">{{ sayi(r.miktar.toplam) }}</td><td class="s">{{ r.oran !== null ? sayi(r.oran * 100, 1) : '' }}</td>
              <td class="kucuk">{{ KAYNAK_ETIKET[r.kaynak] || r.kaynak }}<span v-if="!sifirMi(r.ihzarat)"> · ihzarat {{ sayi(r.ihzarat) }}</span></td>
              <td class="s" v-if="duzenlenir" style="width:110px"><SayiGirdi :modelValue="talepDeger(r.uid)" @update:modelValue="v => talepYaz(r.uid, v)" :basamak="2" yer="oto"/></td>
              <td class="s" v-if="duzenlenir && idari" style="width:110px"><SayiGirdi :modelValue="onayDeger(r.uid)" @update:modelValue="v => onayYaz(r.uid, v)" :basamak="2" yer="—"/></td>
              <td class="s">{{ tutarBu(r) }}</td></tr></tbody></table>
        </div></details>

        <div v-if="hesap && hesap.paralar" style="display:flex; gap:12px; flex-wrap:wrap">
          <details class="kart" open v-for="(x, p) in hesap.paralar" :key="p" style="flex:1; min-width:420px"><summary>Ödeme hesabı — {{ p }} <span class="ozet" v-if="x.kalemler.some(k => k.kod === 'kdv' || k.kod === 'kdv_net')">KDV {{ hesap.kdv_konumu === 'net' ? 'kesintiler sonrası net üzerinden' : 'brüt üzerinden' }}</span></summary><div class="ic">
            <table class="metraj"><thead><tr><th></th><th class="s">Önceki</th><th class="s">Bu dönem</th><th class="s">Kümülatif</th></tr></thead>
              <tbody><tr v-for="k in x.kalemler" :key="k.kod" :style="k.bilgi ? 'font-style:italic; color:#777' : ['A','net','odenecek'].includes(k.kod) ? 'font-weight:600; background:#f6f6f2' : ''">
                <td>{{ k.ad }}<span class="kucuk" v-if="k.katman" :title="'Kural katmanı: ' + k.katman"> · {{ k.katman.split(':')[0] }}</span></td>
                <td class="s">{{ sayi(k.onceki) }}</td><td class="s">{{ sayi(k.bu) }}</td><td class="s">{{ sayi(k.toplam) }} {{ SEMBOL[p] || p }}</td></tr></tbody></table>
          </div></details>
        </div>
              <details class="kart" v-if="taslak.id" @toggle="$event.target.open && gecmisYukle()"><summary><Ikon ad="gecmis"/> Geçmiş, sürümler ve onaylar
            <span class="ozet" v-if="gcm">{{ gcm.surumler.filter(x => x.tur === 'gonderim').length }} gönderim · {{ gcm.onaylar.length }} onay / paraf · {{ gcm.denetim.length }} denetim kaydı</span></summary>
          <div class="ic" v-if="gcm">
            <table class="metraj" v-if="gcm.surumler.length"><thead><tr><th>Zaman</th><th>İşlem</th><th>Belge</th><th>Not / kararlar</th></tr></thead>
              <tbody><tr v-for="x in gcm.surumler" :key="x.id"><td class="kucuk">{{ kisaZaman(x.zaman) }}</td><td>{{ SURUM_ETIKET[x.tur] || x.tur }}</td>
                <td>{{ x.belge || ('R' + (x.revizyon || 0)) }}</td>
                <td class="kucuk">{{ x.not_ }}<template v-if="x.kararlar"> · <span v-for="(k, uid) in x.kararlar" :key="uid" v-show="k.karar !== 'kabul'">{{ pozAdi(uid) }}: {{ k.karar }}{{ k.toplam_miktar !== undefined ? ' ' + sayi(k.toplam_miktar) : '' }}{{ k.gerekce ? ' (' + k.gerekce + ')' : '' }}; </span></template></td></tr></tbody></table>
            <div v-else class="kucuk">Henüz gönderilmedi.</div>
            <div v-for="(f, i) in gcm.farklar" :key="i" style="margin-top:8px"><b>{{ f.eski }} → {{ f.yeni }}</b>
              <div class="kucuk" v-for="k in f.kalemler" :key="k.uid">{{ k.poz_no }} {{ k.tanim }}: {{ sayi(k.eski) }} → {{ sayi(k.yeni) }} ({{ Number(k.fark) > 0 ? '+' : '' }}{{ sayi(k.fark) }})</div>
              <div class="kucuk" v-for="t in f.tutarlar" :key="t.para + t.kod">{{ t.kod === 'A' ? 'Hakediş tutarı' : t.kod === 'odenecek' ? 'Ödenecek' : 'Kesintiler' }} ({{ t.para }}): {{ sayi(t.eski) }} → {{ sayi(t.yeni) }} ({{ Number(t.fark) > 0 ? '+' : '' }}{{ sayi(t.fark) }})</div></div>
            <h4 style="margin:10px 0 4px">Onay zinciri</h4>
            <table class="metraj" v-if="gcm.onaylar.length"><thead><tr><th>Zaman</th><th>Karar</th><th>Rol</th><th>Kim</th><th>Not</th><th>Hesap özeti</th></tr></thead>
              <tbody><tr v-for="o in gcm.onaylar" :key="o.id"><td class="kucuk">{{ kisaZaman(o.zaman) }}</td><td>{{ o.karar === 'paraf' ? '✍ paraf' : '✔ onay' }}</td>
                <td>{{ o.rol }}</td><td>{{ o.onaylayan }}</td><td class="kucuk">{{ o.not }}<span v-if="o.gecmis_kayit" class="rozet uyari">göçle eklendi</span></td>
                <td class="kucuk" :title="o.sha256">{{ (o.sha256 || '').slice(0, 10) }}</td></tr></tbody></table>
            <div v-else class="kucuk">Onay / paraf yok.</div>
            <h4 style="margin:10px 0 4px">Denetim (son 10)</h4>
            <div class="kucuk" v-for="d in gcm.denetim.slice(-10).reverse()" :key="d.id">{{ kisaZaman(d.zaman) }} · {{ d.islem }} · {{ d.kaynak }} ·
              {{ (d.farklar || []).map(f => f.yol).filter(Boolean).slice(0, 5).join(', ') }}</div>
          </div>
        </details>
</div>
      <div class="form-panel bos" v-else>Soldan bir hakediş seçin ya da “+ Yeni hakediş”.</div>
    </div>

    <Modal v-if="onizleAc" :baslik="etiket(taslak) + ' hakediş — önizleme'" genislik="min(1100px, 96vw)" @kapat="onizleAc = false">
      <iframe :src="'/api/hakedis/' + taslak.id + '/onizleme'" style="width:100%; height:72vh; border:1px solid #ddd; background:#fff"></iframe>
      <template #alt><span class="kucuk" style="margin-right:auto">Excel ve PDF aynı hesap ağacından üretilir; onaysız hakedişte “TASLAK” damgası.</span>
        <a class="btn" :href="'/api/hakedis/' + taslak.id + '/excel'"><Ikon ad="tablo"/> Excel</a><a class="btn birincil" :href="'/api/hakedis/' + taslak.id + '/pdf'"><Ikon ad="belge"/> PDF</a></template>
    </Modal>
    <Modal v-if="islemAc === 'gonder'" baslik="İşverene gönder" genislik="480px" @kapat="islemAc = null">
      <p class="kucuk">Hesap ve satırlar sürüm olarak dondurulur (R{{ taslak.revizyon === undefined ? 0 : taslak.revizyon + 1 }}). Gönderilmiş hakediş değişmez;
        işveren dönüşü ya da “Revizyona al” ile düzeltmeye geçer.</p>
      <label class="alan"><span>Not (kanal, alıcı …)</span><input v-model="iv.not" placeholder="ör. e-posta ile şantiye şefine"></label>
      <template #alt><button class="btn" @click="islemAc = null">Vazgeç</button><button class="btn birincil" @click="islemYap"><Ikon ad="gonder"/> Gönder</button></template>
    </Modal>
    <Modal v-if="islemAc === 'paraf'" baslik="Paraf (ara onay)" genislik="460px" @kapat="islemAc = null">
      <p class="kucuk">Hesap dondurulmaz; kimin hangi hesabı gördüğü (sha256) onay zincirine yazılır.</p>
      <label class="alan"><span>Rol</span><input v-model="iv.rol"></label>
      <label class="alan"><span>Paraf atan</span><input v-model="iv.onaylayan" placeholder="ad ya da kod"></label>
      <label class="alan"><span>Not</span><input v-model="iv.not"></label>
      <template #alt><button class="btn" @click="islemAc = null">Vazgeç</button><button class="btn birincil" @click="islemYap"><Ikon ad="kalem"/> Paraf at</button></template>
    </Modal>
    <Modal v-if="islemAc === 'isveren'" baslik="İşveren dönüşü (GELEN)" genislik="min(920px, 96vw)" @kapat="islemAc = null">
      <p class="kucuk">Kalem başına işverenin kararı. Kabul: gönderilen kümülatif miktar geçerli; kısmi: onaylanan miktar; red: 0. Kısmi / red varsa hakediş düzeltmeye geçer.</p>
      <div v-if="soz(taslak.sozlesme_id).isveren_sablonu" style="display:flex; gap:8px; align-items:center; margin-bottom:8px">
        <label class="btn"><Ikon ad="indir"/> İşverenin Excel'inden oku<input type="file" accept=".xlsx,.xlsm" style="display:none" @change="gelenExcel"></label>
        <span class="kucuk" v-if="kars">{{ kars.ozet }}<template v-for="t in kars.tutarlar.filter(x => !x.esit)" :key="t.alan"> · {{ t.alan }} {{ sayi(t.bizim) }} → {{ sayi(t.isveren) }}</template></span></div>
      <div v-if="kars && kars.uyarilar.length" class="rozet uyari" style="white-space:normal; display:block; margin-bottom:6px">⚠ {{ kars.uyarilar.join(' · ') }}</div>
      <table class="metraj"><thead><tr><th>Poz</th><th>Tanım</th><th class="s">Gönderilen (küm.)</th><th>Karar</th><th class="s">Onaylanan (küm.)</th><th>Gerekçe</th></tr></thead>
        <tbody><tr v-for="(k, uid) in iv.kararlar" :key="uid">
          <td>{{ k.poz_no }}</td><td>{{ k.tanim }}</td><td class="s">{{ sayi(k.gonderilen) }} {{ k.birim }}</td>
          <td><select v-model="k.karar" @change="k.karar === 'red' ? k.toplam_miktar = 0 : k.karar === 'kabul' ? k.toplam_miktar = k.gonderilen : null">
            <option value="kabul">kabul</option><option value="kismi">kısmi</option><option value="red">red</option></select></td>
          <td class="s" style="width:120px"><SayiGirdi v-model="k.toplam_miktar" :basamak="2" @change="k.karar = k.toplam_miktar === k.gonderilen ? 'kabul' : (k.toplam_miktar ? 'kismi' : 'red')"/></td>
          <td><input v-model="k.gerekce" placeholder="gerekçe"></td></tr></tbody></table>
      <label class="alan" style="margin-top:8px"><span>Not (gelen belge)</span><input v-model="iv.not" placeholder="ör. 2026.08.24 GELEN, işveren r1"></label>
      <label style="display:flex; gap:6px; align-items:center; margin-top:8px"><input type="checkbox" v-model="iv.onayla"> İşveren bu kararlarla <b>onayladı</b> (notla onay → hesap dondurulur)</label>
      <div class="izgara" v-if="iv.onayla"><label class="alan"><span>Rol</span><input v-model="iv.rol"></label><label class="alan"><span>Onaylayan</span><input v-model="iv.onaylayan"></label>
        <label class="alan" style="grid-column: 1 / -1"><span>Belge istisnası gerekçesi <span class="kucuk">(yalnız “engeller” seviyesinde eksik belge varsa)</span></span>
          <input v-model="iv.belge_gerekce" placeholder="ör. SGK makbuzu ödeme gününde gelecek"></label></div>
      <template #alt><button class="btn" @click="islemAc = null">Vazgeç</button><button class="btn birincil" @click="islemYap">{{ iv.onayla ? '✔ Kaydet ve onayla' : '↩ Dönüşü kaydet' }}</button></template>
    </Modal>
    <Modal v-if="faturaAc" :baslik="etiket(taslak) + ' hakediş — fatura'" genislik="min(980px, 96vw)" @kapat="faturaAc = false">
      <div v-if="fv.faturalar.length" style="margin-bottom:10px"><b>Kayıtlı faturalar:</b>
        <span v-for="f in fv.faturalar" :key="f.id" class="rozet verildi" style="margin-left:6px">{{ f.no }} · {{ f.tarih }} · {{ paraYaz(f.fatura_tutari, f.para) }}</span></div>
      <div style="display:flex; gap:12px; flex-wrap:wrap">
        <div v-for="t in fv.taslaklar" :key="t.para" class="kart" style="flex:1; min-width:400px; padding:10px">
          <div style="display:flex; justify-content:space-between; align-items:baseline"><b>{{ t.para }} · {{ t.tip }}</b><span class="kucuk">{{ t.aciklama }}</span></div>
          <table class="metraj" style="margin:6px 0"><thead><tr><th></th><th class="s">{{ t.para }}</th><th class="s" v-if="t.tl">TL</th></tr></thead>
            <tbody><tr v-for="[a, ad] in FATURA_SATIR" :key="a" :style="a === 'odenecek' ? 'font-weight:600' : ''">
              <td>{{ ad }}<span class="kucuk" v-if="a === 'tevkifat' && t.tevkifat"> ({{ t.tevkifat.oran }}{{ t.tevkifat.kod ? ' · kod ' + t.tevkifat.kod : '' }})</span></td>
              <td class="s">{{ sayi(faturaDeger(t, a)) }}</td><td class="s" v-if="t.tl">{{ sayi(t.tl[a]) }}</td></tr></tbody></table>
          <div class="kucuk" v-if="t.not" style="margin-bottom:6px">{{ t.not }}</div>
          <div v-for="(u, i) in t.uyarilar" :key="i" class="rozet uyari" style="white-space:normal; display:block; margin-bottom:4px">⚠ {{ u }}</div>
          <div class="izgara" v-if="ff[t.para]" style="grid-template-columns: 1.4fr 1fr 1fr; gap:6px">
            <label class="alan"><span>Fatura no</span><input v-model="ff[t.para].no" placeholder="FTR2026…"></label>
            <label class="alan"><span>Tarih</span><input type="date" v-model="ff[t.para].tarih" @change="ff[t.para].kur = null; faturaYenile(t.para)"></label>
            <label class="alan" v-if="t.para !== 'TL'"><span>Kur (TL)</span><SayiGirdi v-model="ff[t.para].kur" :basamak="4" @change="faturaYenile(t.para)"/></label>
          </div>
          <div style="display:flex; gap:6px; justify-content:flex-end; margin-top:6px">
            <button class="btn" v-if="t.para !== 'TL'" @click="faturaYenile(t.para)">↻ TL karşılığı</button>
            <button class="btn birincil" @click="faturaKes(t.para)">Faturayı kaydet</button></div>
        </div>
      </div>
      <template #alt><span class="kucuk">Tutarlar onaylı hakedişin bu dönem değerleri; dövizde her toplam kurla ayrı çevrilir (e-fatura düzeni). Bütün paralar faturalanınca durum “Faturalandı” olur.</span></template>
    </Modal>
    <Modal v-if="yeniAc" baslik="Yeni hakediş" genislik="460px" @kapat="yeniAc = false">
      <label class="alan"><span>Sözleşme</span><select v-model="yeniVeri.sozlesme_id"><option :value="null">— seçin —</option>
        <option v-for="s in acikSozlesmeler" :key="s.id" :value="s.id">{{ proje(s.proje_id).kod }} · {{ s.no }} · {{ tarafAdi(s) }}</option></select></label>
      <div class="izgara" style="margin-top:8px"><label class="alan"><span>Tarih</span><input type="date" v-model="yeniVeri.tarih"></label>
        <label class="alan"><span>Tür</span><select v-model="yeniVeri.tur"><option value="ara">Ara</option><option value="kesin">Kesin</option>
          <option value="teminat_iadesi">Teminat iadesi</option></select></label></div>
      <p class="kucuk">Sıradaki numara verilir; talepler metraj defteri ve puantajdan gelir. Açık (onaylanmamış) hakediş varken yenisi açılmaz.</p>
      <template #alt><button class="btn" @click="yeniAc = false">Vazgeç</button><button class="btn birincil" @click="yeniOlustur">Aç</button></template>
    </Modal>
    <Modal v-if="onayAc" baslik="Hakedişi onayla" genislik="460px" @kapat="onayAc = false">
      <p class="kucuk">Onayla: hesap dondurulur (sonraki hakedişin “önceki”si olur), sözleşme ve kural anlık görüntüsüyle onay kaydı yazılır.
        Onaylı hakediş değiştirilemez; düzeltme sonraki hakedişte yapılır.</p>
      <label class="alan"><span>Rol</span><input v-model="onayVeri.rol"></label>
      <label class="alan"><span>Onaylayan</span><input v-model="onayVeri.onaylayan" placeholder="ad ya da kod"></label>
      <label class="alan"><span>Not</span><input v-model="onayVeri.not"></label>
      <label class="alan"><span>Belge istisnası gerekçesi <span class="kucuk">(yalnız “engeller” seviyesinde eksik belge varsa)</span></span>
        <input v-model="onayVeri.belge_gerekce" placeholder="ör. SGK makbuzu ödeme gününde gelecek"></label>
      <template #alt><button class="btn" @click="onayAc = false">Vazgeç</button><button class="btn birincil" @click="onayla">✔ Onayla</button></template>
    </Modal>`,
};
