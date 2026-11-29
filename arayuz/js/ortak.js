/* Ortak yardımcılar: API, depo (önbellek), bildirim, sayı biçimi, geri al (Teklif İstasyonu ortak.js'in genel kısmı). */
const { reactive, ref, computed, watch, nextTick, onMounted, onBeforeUnmount, toRaw } = Vue;

const API = {
  async istek(yontem, url, govde) {
    const r = await fetch(url, {
      method: yontem,
      headers: govde !== undefined ? { "Content-Type": "application/json" } : {},
      body: govde !== undefined ? JSON.stringify(govde) : undefined,
    });
    if (!r.ok) {
      let m = r.statusText;
      try { m = (await r.json()).detail || m; } catch (_) {}
      throw Object.assign(new Error(m), { durum: r.status });
    }
    const tip = r.headers.get("content-type") || "";
    return tip.includes("json") ? r.json() : r.text();
  },
  get: (u) => API.istek("GET", u),
  post: (u, g = {}) => API.istek("POST", u, g),
  put: (u, g) => API.istek("PUT", u, g),
  sil: (u) => API.istek("DELETE", u),
  async yukle(url, dosya) {
    const fd = new FormData();
    fd.append("dosya", dosya);
    const r = await fetch(url, { method: "POST", body: fd });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    return r.json();
  },
};

const Depo = reactive({
  sabitler: null, profil: null,
  projeler: [], taraflar: [], sozlesmeler: [], hakedisler: [],
  bildirimler: [],
});

/* ---------------------------------------------------------------- R3: seçili proje (menüler arasında korunur) + kaydedilmemiş değişiklik koruması */
const SECIM_ANAHTAR = "hakedis.secim";
Depo.secim = (() => { try { return { proje_id: null, sozlesme_id: null, ay: null, poz_uid: null, ...JSON.parse(localStorage.getItem(SECIM_ANAHTAR) || "{}") }; }
                      catch (_) { return { proje_id: null, sozlesme_id: null, ay: null, poz_uid: null }; } })();
watch(() => ({ ...Depo.secim }), (v) => { try { localStorage.setItem(SECIM_ANAHTAR, JSON.stringify(v)); } catch (_) {} });
function projeSec(id) {
  if (Depo.secim.proje_id === id) return;
  Object.assign(Depo.secim, { proje_id: id, sozlesme_id: null, poz_uid: null });  // proje değişince sözleşme / poz seçimi temizlenir
}
const buAy = () => new Date().toISOString().slice(0, 7);

/* Ekran kaydedilmemiş değişiklik bildirir: kirliKaydi(ad, () => degisti). Menü / sayfa değişiminde sorulur (app.js, beforeunload). */
const KIRLI = new Map();
function kirliKaydi(ad, fn) { KIRLI.set(ad, fn); onBeforeUnmount(() => KIRLI.delete(ad)); }
const kirliVar = () => [...KIRLI.values()].some((f) => { try { return !!f(); } catch (_) { return false; } });
window.addEventListener("beforeunload", (e) => { if (kirliVar()) { e.preventDefault(); e.returnValue = ""; } });

async function depoYukle(...anahtarlar) {
  const is = anahtarlar.length ? anahtarlar : ["sabitler", "profil", "projeler", "taraflar", "sozlesmeler", "hakedisler"];
  await Promise.all(is.map(async (a) => {
    if (a === "sabitler") Depo.sabitler = await API.get("/api/sabitler");
    else if (a === "profil") Depo.profil = await API.get("/api/profil");
    else Depo[a] = await API.get(`/api/kayit/${a}`);
  }));
}

function bildir(mesaj, tur = "bilgi", sure = 3500, html = false) {
  const b = { id: Math.random(), mesaj, tur, html };
  Depo.bildirimler.push(b);
  setTimeout(() => { const i = Depo.bildirimler.indexOf(b); if (i >= 0) Depo.bildirimler.splice(i, 1); }, sure);
}

function debounce(fn, ms) {
  let z;
  return (...a) => { clearTimeout(z); z = setTimeout(() => fn(...a), ms); };
}

const uidUret = () => Math.random().toString(16).slice(2, 10);
const kopya = (x) => JSON.parse(JSON.stringify(x ?? null));

const SEMBOL = { TL: "TL", USD: "$", EUR: "€" };
function sayiBicim(x, basamak = 2) {
  if (x === null || x === undefined || x === "" || isNaN(Number(x))) return "";
  return Number(x).toLocaleString("tr-TR", { minimumFractionDigits: basamak, maximumFractionDigits: basamak });
}
/* R8/R11: karşı taraf elle yazılır — aynı türde kısa ad / unvan / kod eşleşirse o, yoksa yeni taraf açılır (kod addan). Dönüş: id. */
const TARAF_TUR_AD = { isveren: "işveren", taseron: "taşeron" };
const tarafAdi = (id) => { const t = Depo.taraflar.find((x) => x.id === id); return t ? (t.kisa || t.unvan) : ""; };
async function tarafBul(tur, ad) {
  ad = String(ad || "").trim().replace(/\s+/g, " ");
  if (!ad) return null;
  const k = trKucuk(ad);
  const var_ = Depo.taraflar.find((t) => t.tur === tur && t.aktif !== false && [t.kisa, t.unvan, t.kod].some((x) => x && trKucuk(x) === k));
  if (var_) return var_.id;
  const kok = trBuyuk(ad).replace(/[ÇĞİÖŞÜ]/g, (c) => ({ Ç: "C", Ğ: "G", İ: "I", Ö: "O", Ş: "S", Ü: "U" })[c]).replace(/[^A-Z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "").slice(0, 14) || trBuyuk(tur);
  let kod = kok, n = 2;
  while (Depo.taraflar.some((t) => t.kod === kod)) kod = `${kok}-${n++}`;
  const t = await API.post("/api/kayit/taraflar", { tur, kod, unvan: ad, kisa: ad, aktif: true });
  await depoYukle("taraflar");
  bildir(`Yeni ${TARAF_TUR_AD[tur] || tur} eklendi: ${ad} (${kod}) — ayrıntıları Taraflar'dan düzenleyebilirsiniz`, "basari", 6000);
  return t.id;
}

/* R10: sözleşme ağacı — her idarinin altında ona bağlı taşeronlar, sonra bağımsız taşeronlar (üst sözleşmesi boş ya da projede yok). */
function sozlesmeAgaci(liste) {
  const no = (a, b) => String(a.no || "").localeCompare(String(b.no || ""), "tr", { numeric: true });
  const idari = liste.filter((s) => s.yon !== "taseron").sort(no);
  const idler = new Set(idari.map((s) => s.id));
  const bagli = (id) => liste.filter((s) => s.yon === "taseron" && s.ust_sozlesme_id === id).sort(no);
  return { idari: idari.map((s) => ({ s, taseronlar: bagli(s.id) })),
           bagimsiz: liste.filter((s) => s.yon === "taseron" && !idler.has(s.ust_sozlesme_id)).sort(no) };
}

function sayiCoz(s) {
  if (s === null || s === undefined) return null;
  if (typeof s === "number") return s;
  s = String(s).trim().replace(/\s/g, "");
  if (!s) return null;
  if (s.includes(",")) s = s.replace(/\./g, "").replace(",", ".");
  const n = Number(s);
  return isNaN(n) ? null : n;
}
function trBuyuk(s) { return (s || "").replace(/i/g, "İ").replace(/ı/g, "I").toLocaleUpperCase("tr-TR"); }
function trKucuk(s) { return (s || "").toLocaleLowerCase("tr-TR"); }
function iceriyor(metin, aranan) { return trKucuk(metin).includes(trKucuk(aranan)); }

/* ---------------------------------------------------------------- geri al / yinele
   kaynak: ref (nesne). Metin kutularının içindeyken tarayıcının kendi geri alması çalışır;
   dışarıdayken (ya da ↶ düğmesiyle) nesnenin önceki hâline dönülür. Hızlı ardışık değişiklikler (400 ms) tek adım. */
let GECMIS_SAATI = 0;
function gecmisKullan(kaynak, secenek = {}) {
  const geri = [], ileri = [];
  let son = null, uygulaniyor = false;
  const durum = reactive({ geri: 0, ileri: 0 });
  let bekleyen = null, zaman = null;
  function bosalt() {
    clearTimeout(zaman);
    if (bekleyen === null) return;
    geri.push(bekleyen); if (geri.length > 150) geri.shift();
    bekleyen = null; ileri.length = 0; durum.geri = geri.length; durum.ileri = 0;
  }
  function kaydet(onceki) {
    if (bekleyen === null) bekleyen = { json: onceki, no: ++GECMIS_SAATI };
    durum.geri = geri.length + 1;
    clearTimeout(zaman); zaman = setTimeout(bosalt, 400);
  }
  function sifirla() { bekleyen = null; clearTimeout(zaman); geri.length = 0; ileri.length = 0; son = kaynak.value ? JSON.stringify(kaynak.value) : null; durum.geri = durum.ileri = 0; }
  watch(kaynak, () => {
    if (!kaynak.value) return;
    const simdi = JSON.stringify(kaynak.value);
    if (son === null) { son = simdi; return; }
    if (simdi === son) return;
    if (!uygulaniyor) kaydet(son);
    uygulaniyor = false;
    son = simdi;
  }, { deep: true });
  function uygula(json) { uygulaniyor = true; kaynak.value = JSON.parse(json); }
  function geriAl() {
    bosalt(); if (!geri.length) return;
    const a = geri.pop();
    ileri.push({ json: JSON.stringify(kaynak.value), no: a.no }); uygula(a.json); durum.geri = geri.length; durum.ileri = ileri.length;
  }
  function yinele() {
    if (!ileri.length) return;
    const a = ileri.pop();
    geri.push({ json: JSON.stringify(kaynak.value), no: a.no }); uygula(a.json); durum.geri = geri.length; durum.ileri = ileri.length;
  }
  const sonGeri = () => (bekleyen ? bekleyen.no : geri.length ? geri[geri.length - 1].no : 0);
  const sonIleri = () => (ileri.length ? ileri[ileri.length - 1].no : 0);
  function tus(e) {
    if (!(e.ctrlKey || e.metaKey)) return;
    const yazi = e.target.closest && e.target.closest("input,textarea,[contenteditable=true],[contenteditable='']");
    const t = e.key.toLowerCase();
    if (yazi) return;
    if (t === "z" && !e.shiftKey) { geriAl(); e.preventDefault(); }
    else if (t === "y" || (t === "z" && e.shiftKey)) { yinele(); e.preventDefault(); }
  }
  if (secenek.klavye !== false) {
    onMounted(() => window.addEventListener("keydown", tus));
    onBeforeUnmount(() => window.removeEventListener("keydown", tus));
  }
  return { geriAl, yinele, sifirla, durum, sonGeri, sonIleri };
}
