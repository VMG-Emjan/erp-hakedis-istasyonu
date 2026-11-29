/* Uygulama: hash yönlendirici + menü (R3). Günlük menü: Projeler · Sözleşmeler · Metraj · Hakedişler · Proje Takibi · Taraflar · Ayarlar · Gelişmiş.
   Eski ekranlar (onay akışı, metraj defteri, ayrıntılı sözleşme, takip, tahsilat, rapor) `#/gelismis/<alt>` altında. Seçili proje: Depo.secim. */
const ROTALAR = {
  projeler: B.ProjelerEkrani,
  sozlesmeler: B.SadeSozlesmeEkrani,
  metraj: B.AylikMetrajEkrani,
  hakedisler: B.AylikHakedisEkrani,
  "proje-takip": B.ProjeTakipEkrani,
  taraflar: B.TaraflarEkrani,
  ayarlar: B.AyarlarEkrani,
  yedekleme: B.YedeklemeEkrani,
  gelismis: B.GelismisEkrani,
  "gelismis/hakedis": B.HakedislerEkrani,
  "gelismis/metraj": B.MetrajEkrani,
  "gelismis/sozlesme": B.SozlesmelerEkrani,
  "gelismis/takip": B.TakipEkrani,
  "gelismis/tahsilat": B.TahsilatEkrani,
  "gelismis/rapor": B.RaporEkrani,
};
const ESKI_ROTALAR = { takip: "gelismis/takip", tahsilat: "gelismis/tahsilat", rapor: "gelismis/rapor" };
const MENU = [
  ["projeler", "Projeler", "bina"], ["sozlesmeler", "Sözleşmeler", "belge"], ["metraj", "Metraj", "metraj"], ["hakedisler", "Hakedişler", "fis"],
  ["proje-takip", "Proje Takibi", "grafik"], ["taraflar", "Taraflar", "kisiler"], ["ayarlar", "Ayarlar", "ayar"], ["yedekleme", "Yedekleme", "veritabani"],
  ["gelismis", "Gelişmiş", "gelismis"],
];

function rotaCoz() {
  const [yol, sorgu] = location.hash.replace(/^#\/?/, "").split("?");
  let ad = (yol || "projeler").replace(/\/$/, "");
  if (ESKI_ROTALAR[ad]) ad = ESKI_ROTALAR[ad];
  const parametre = Object.fromEntries(new URLSearchParams(sorgu || ""));
  return { ad: ROTALAR[ad] ? ad : "projeler", parametre: {}, sorgu: parametre, anahtar: location.hash };
}

const uygulama = Vue.createApp({
  setup() {
    const rota = ref(rotaCoz());
    const hazir = ref(false);
    let onceki = location.hash;
    window.addEventListener("hashchange", () => {
      if (location.hash !== onceki && kirliVar() && !confirm("Kaydedilmemiş değişiklikler kaybolacak. Sayfadan çıkılsın mı?")) {
        history.replaceState(null, "", onceki); return;
      }
      onceki = location.hash;
      // R14 (Ö5): ekran değişimi 160 ms yumuşak geçiş; desteklemeyen tarayıcı ya da “hareketi azalt” tercihinde anında
      const gec = () => { rota.value = rotaCoz(); document.querySelector("main")?.classList.remove("kaydirildi"); return nextTick(); };
      if (document.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches) document.startViewTransition(gec); else gec();
      const q = rotaCoz().sorgu;  // ör. #/hakedisler?sozlesme=12&ay=2026-03
      if (q.proje) projeSec(Number(q.proje));
      if (q.sozlesme) Depo.secim.sozlesme_id = Number(q.sozlesme);
      if (q.ay) Depo.secim.ay = q.ay;
    });
    const ekran = computed(() => ROTALAR[rota.value.ad]);
    const aktif = (ad) => rota.value.ad === ad || rota.value.ad.startsWith(ad + "/");
    function projeDegis(e) {
      const id = Number(e.target.value) || null;
      if (kirliVar() && !confirm("Kaydedilmemiş değişiklikler kaybolacak. Proje değiştirilsin mi?")) { e.target.value = Depo.secim.proje_id || ""; return; }
      projeSec(id);
    }
    // R7: sol menü gizle / göster (animasyon CSS'te; tercih tarayıcıda)
    function menuDegis(acik) {
      document.body.classList.toggle("menu-kapali", !acik);
      try { localStorage.setItem("hakedis.menu", acik ? "acik" : "kapali"); } catch (_) {}
    }
    try { if (localStorage.getItem("hakedis.menu") === "kapali") document.body.classList.add("menu-kapali"); } catch (_) {}
    // R14 (Ö6): içerik aşağı kayınca üst çubuk gölgeyle ayrışır (main.kaydirildi)
    document.addEventListener("scroll", (e) => {
      const m = e.target instanceof Element ? e.target.closest("main") : null;
      if (m) m.classList.toggle("kaydirildi", e.target.scrollTop > 4);
    }, true);
    onMounted(async () => {
      try {
        await depoYukle(); hazir.value = true;
        if (Depo.secim.proje_id && !Depo.projeler.some((p) => p.id === Depo.secim.proje_id)) projeSec(null);
        if (!Depo.secim.proje_id && Depo.projeler.length) projeSec((Depo.projeler.find((p) => !p.demo) || Depo.projeler[0]).id);
      } catch (e) { bildir("Sunucuya bağlanılamadı: " + e.message, "hata", 20000); }
    });
    return { rota, ekran, hazir, Depo, MENU, aktif, projeDegis, menuDegis };
  },
});
uygulama.directive("sirala", siralaDirektifi);
uygulama.component("Ikon", B.Ikon);  // R14: tüm ekranlarda <Ikon ad="…"/>
uygulama.mount("#app");
