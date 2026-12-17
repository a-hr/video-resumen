(() => {
  const KEY = "resumen.album-view";
  const body = document.body, root = document.documentElement;
  let st = {};
  try { st = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { st = {}; }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (e) {} };
  const mmPx = () => parseFloat(getComputedStyle(root).getPropertyValue("--mm")) || 2;
  // Lo que tapa la barra fija (alto real: con la ventana estrecha ocupa dos filas)
  const bar = document.querySelector(".bar");
  const barH = () => (bar ? bar.getBoundingClientRect().height : 0) + 12;
  const syncPad = () => { root.style.scrollPaddingTop = barH() + "px"; };
  syncPad();
  window.addEventListener("resize", syncPad);

  // Textos que no caben en su caja (medidos con las fuentes ya cargadas). Primero se mide
  // todo y después se escribe: así hay un solo reflujo, no uno por texto.
  const nOver = document.getElementById("n-over");
  function checkTexts() {
    const tol = 0.3 * mmPx();
    document.querySelectorAll(".spread li.js").forEach(li => li.remove());
    const over = [...document.querySelectorAll(".spread .tx")].filter(tx => {
      const box = tx.getBoundingClientRect();
      const fs = parseFloat(getComputedStyle(tx).fontSize) || 0;
      const tr = (parseFloat(tx.style.getPropertyValue("--tr")) || 0) * fs;
      const lines = tx.querySelectorAll(".ln");
      let bad = false;
      tx.querySelectorAll(".ln > span").forEach(s => {
        const r = s.getBoundingClientRect();
        if (r.width - tr > box.width + tol) bad = true;
      });
      if (lines.length) {
        const top = lines[0].getBoundingClientRect().top, bottom = lines[lines.length - 1].getBoundingClientRect().bottom;
        if (bottom - top > box.height + tol) bad = true;
      }
      return bad;
    });
    document.querySelectorAll(".spread .tx.overflow").forEach(tx => tx.classList.remove("overflow"));
    over.forEach(tx => {
      tx.classList.add("overflow");
      const sec = tx.closest(".spread");
      const li = document.createElement("li");
      li.className = "js";
      li.textContent = "El texto «" + tx.textContent.replace(/​/g, "").slice(0, 40) + "» no cabe en su caja";
      sec.querySelector(".warns").appendChild(li);
      sec.classList.add("warn");
      const a = document.querySelector('nav.index a[href="#' + sec.id + '"]');
      if (a) a.classList.add("warn");
    });
    if (nOver) nOver.textContent = over.length;
  }
  // Fotos giradas: de la imagen (0–1) al marco (0–1), con ambos en píxeles
  function warp() {
    document.querySelectorAll(".ph img[data-h]").forEach(im => {
      const h = im.dataset.h.split(",").map(Number), F = im.parentElement;
      const fw = F.clientWidth, fh = F.clientHeight, w = im.offsetWidth, g = im.offsetHeight;
      im.style.transform = "matrix3d(" + [h[0]*fw/w, h[3]*fh/w, 0, h[6]/w, h[1]*fw/g, h[4]*fh/g, 0, h[7]/g,
        0, 0, 1, 0, h[2]*fw, h[5]*fh, 0, h[8]].join(",") + ")";
    });
  }
  let timer = 0;
  const schedule = () => { clearTimeout(timer); timer = setTimeout(checkTexts, 250); };

  // Guías conmutables
  document.querySelectorAll("input[data-g]").forEach(cb => {
    const g = cb.dataset.g;
    if (g in st) cb.checked = !!st[g];
    body.classList.toggle(g, cb.checked);
    cb.addEventListener("change", () => { body.classList.toggle(g, cb.checked); st[g] = cb.checked; save(); });
  });

  // Zoom en px por mm, conservando el pliego que se está mirando: el punto que queda bajo la
  // barra o, si el pliego empieza más abajo (arriba del todo), su borde superior. Sin esa
  // cota, alejar el zoom (o recargar con un zoom guardado menor) desplazaba la página.
  const zoom = document.getElementById("zoom"), zv = document.getElementById("zoomv");
  function setMM(v) {
    v = Math.max(0.5, Math.min(8, +v || 2));
    const y0 = barH();
    const ref = [...document.querySelectorAll(".spread")].find(s => s.getBoundingClientRect().bottom > y0);
    let frac = 0, before = 0;
    if (ref) {
      const r = ref.getBoundingClientRect();
      frac = Math.max(0, (y0 - r.top) / Math.max(1, r.height));
      before = r.top + frac * r.height;
    }
    root.style.setProperty("--mm", v + "px");
    warp();
    zoom.value = v;
    zv.textContent = v.toFixed(2).replace(".", ",") + " px/mm";
    if (ref) { const r = ref.getBoundingClientRect(); window.scrollBy(0, r.top + frac * r.height - before); }
    st.mm = v; save(); schedule();
  }
  zoom.addEventListener("input", () => setMM(zoom.value));
  document.getElementById("fit").addEventListener("click", () => {
    const main = document.querySelector("main"), cs = getComputedStyle(main);
    const w = main.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    setMM(w / parseFloat(body.dataset.sw));
  });
  document.getElementById("real").addEventListener("click", () => setMM(96 / 25.4));
  setMM(st.mm || parseFloat(body.dataset.mm) || 2);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(checkTexts); else checkTexts();
})();
