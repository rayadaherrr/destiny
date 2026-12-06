/* ==========================================================================
   Shared helpers, prepended to every page component's module by ui/components.py.
   ========================================================================== */
const DESTINY_MOTION = !matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Run cb with the motion runtime as soon as it exists (it is a separate component). */
function onRuntime(cb) {
  if (window.__destiny) cb(window.__destiny);
  else window.addEventListener("destiny:ready", () => cb(window.__destiny), { once: true });
}

/**
 * Streamlit calls the default export on mount and again every time `data` changes,
 * without unmounting in between. This wrapper keeps one instance per mount point,
 * so the DOM is built once and only updated afterwards; cleanup runs on unmount.
 */
function defineComponent(factory) {
  const instances = new WeakMap();
  return function (component) {
    const { parentElement, data } = component;
    let inst = instances.get(parentElement);
    if (!inst) {
      const root = parentElement.querySelector(".d-root") || parentElement.appendChild(document.createElement("div"));
      root.classList.add("d-root");
      if (DESTINY_MOTION) root.setAttribute("data-motion", "");
      const api = {
        _c: component,
        root,
        set: (k, v) => api._c.setStateValue(k, v),
        trigger: (k, v) => api._c.setTriggerValue(k, v === undefined ? Date.now() : v),
      };
      inst = factory(root, api) || {};
      inst.api = api; inst.root = root;
      instances.set(parentElement, inst);
      // Failsafe: if the runtime never arrives, never leave content invisible.
      setTimeout(() => { if (!window.__destiny) root.removeAttribute("data-motion"); }, 4000);
    }
    inst.api._c = component;
    try { inst.update && inst.update(data || {}); } catch (err) { console.error("[destiny]", err); }
    onRuntime((D) => D.enhance(inst.root));
    return () => {
      try { inst.destroy && inst.destroy(); } catch (err) { console.error("[destiny]", err); }
      if (window.__destiny) window.__destiny.release(inst.root);
      instances.delete(parentElement);
    };
  };
}

/* ---------------------------------------------------------------- text */
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const eur = (n, dec = 0) => "€" + Number(n || 0).toLocaleString("en-GB", { minimumFractionDigits: dec, maximumFractionDigits: dec });
const pad2 = (n) => String(n).padStart(2, "0");
const starsText = (n) => "★".repeat(n) + "☆".repeat(5 - n);
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

/** Split a word into masked letters for hover "roll" effects on links and buttons. */
function rollText(text) {
  const t = esc(text);
  return `<span class="roll"><span class="roll__a">${t}</span><span class="roll__b" aria-hidden="true">${t}</span></span>`;
}

/** Magnetic pill button with an inner label that moves further than the button. */
function btn(label, attrs = "", cls = "") {
  return `<button class="btn ${cls}" data-magnetic="0.32" ${attrs}><span class="btn__fill"></span><span class="btn__in" data-magnetic-inner>${rollText(label)}<span class="btn__arrow">→</span></span></button>`;
}

/* ---------------------------------------------------------------- generative city posters
   The data has no photos, so every city gets a deterministic poster built from
   its tags (motif) and summer climate (palette). Same city -> same poster. */
function hashStr(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
function rng(seed) { return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const PALETTES = {
  hot: ["#E4572E", "#F6EBDD", "#2A1712"],
  warm: ["#E9B04A", "#1C1915", "#FFF7E8"],
  mild: ["#8DAE9E", "#F3EFE6", "#18231F"],
  cold: ["#2C4868", "#E8EEF5", "#0C1622"],
};
function poster(city, opts = {}) {
  const r = rng(hashStr(city.id || city.name));
  const R = (a, b) => a + r() * (b - a);
  const [bg, fg, ac] = PALETTES[(city.climate && city.climate.summer) || "mild"] || PALETTES.mild;
  const motif = (city.tags && city.tags[0]) || "culture";
  const uid = "p" + hashStr((city.id || "") + (opts.uid || "")).toString(36);
  let art = "";
  if (motif === "beach") {
    const cx = R(90, 210), cy = R(105, 160), rad = R(46, 70);
    art += `<circle cx="${cx}" cy="${cy}" r="${rad}" fill="${fg}"/>`;
    for (let i = 0; i < 8; i++) {
      const y = 228 + i * 15, a = R(3, 7), f = R(0.03, 0.05), ph = R(0, 6);
      let d = `M-10 ${y}`;
      for (let x = -10; x <= 310; x += 10) d += ` L${x} ${(y + Math.sin(x * f + ph) * a).toFixed(1)}`;
      art += `<path d="${d}" fill="none" stroke="${fg}" stroke-width="${i < 2 ? 2.4 : 1.6}"/>`;
    }
  } else if (motif === "nature") {
    const cx = R(110, 190), cy = R(170, 230);
    for (let i = 1; i < 11; i++) {
      let d = "";
      for (let a = 0; a <= 64; a++) {
        const t = (a / 64) * Math.PI * 2;
        const rr = i * 17 + Math.sin(t * 3 + i * 0.7) * 6 + Math.cos(t * 5 + i) * 4;
        d += `${a ? "L" : "M"}${(cx + Math.cos(t) * rr * 1.15).toFixed(1)} ${(cy + Math.sin(t) * rr).toFixed(1)} `;
      }
      art += `<path d="${d}Z" fill="none" stroke="${fg}" stroke-width="${i === 4 ? 2.6 : 1.3}"/>`;
    }
  } else if (motif === "architecture") {
    const n = 3 + Math.floor(r() * 2), w = 260 / n;
    for (let i = 0; i < n; i++) {
      const x = 20 + i * w, rr = w / 2 - 6, top = R(120, 170);
      art += `<path d="M${x + 6} 372 V${top + rr} A${rr} ${rr} 0 0 1 ${x + 6 + rr * 2} ${top + rr} V372" fill="none" stroke="${fg}" stroke-width="2"/>`;
      art += `<path d="M${x + 18} 372 V${top + rr + 10} A${rr - 12} ${rr - 12} 0 0 1 ${x + 6 + rr * 2 - 12} ${top + rr + 10} V372" fill="${i % 2 ? fg : "none"}" stroke="${fg}" stroke-width="1.2" opacity="${i % 2 ? 0.9 : 1}"/>`;
    }
    art += `<line x1="14" y1="372" x2="286" y2="372" stroke="${fg}" stroke-width="2"/>`;
  } else if (motif === "nightlife") {
    const cx = R(120, 180), cy = R(170, 210);
    for (let i = 7; i > 0; i--) art += `<circle cx="${cx}" cy="${cy}" r="${i * 19}" fill="${i % 2 ? fg : bg}" opacity="${i % 2 ? 1 : 1}"/>`;
    for (let i = 0; i < 46; i++) art += `<circle cx="${R(10, 290).toFixed(1)}" cy="${R(60, 390).toFixed(1)}" r="${R(0.8, 2.2).toFixed(1)}" fill="${fg}"/>`;
  } else if (motif === "food") {
    for (let row = 0; row < 4; row++) for (let col = 0; col < 3; col++) {
      const cx = 62 + col * 88 + R(-6, 6), cy = 112 + row * 70 + R(-6, 6), rr = R(18, 30);
      art += r() > 0.45 ? `<circle cx="${cx}" cy="${cy}" r="${rr}" fill="${fg}"/>` : `<circle cx="${cx}" cy="${cy}" r="${rr}" fill="none" stroke="${fg}" stroke-width="2"/><circle cx="${cx}" cy="${cy}" r="${rr * 0.45}" fill="${fg}"/>`;
    }
  } else {
    const letter = esc((city.name || "?").charAt(0));
    art += `<text x="150" y="318" text-anchor="middle" font-family="Instrument Serif, Georgia, serif" font-style="italic" font-size="330" fill="${fg}">${letter}</text>`;
    art += `<circle cx="${R(60, 240)}" cy="${R(90, 130)}" r="9" fill="${ac}"/>`;
  }
  const lat = Math.abs(city.lat || 0).toFixed(2) + "°" + ((city.lat || 0) >= 0 ? "N" : "S");
  const lon = Math.abs(city.lon || 0).toFixed(2) + "°" + ((city.lon || 0) >= 0 ? "E" : "W");
  const name = esc(city.name || "");
  return `<svg class="poster__svg" viewBox="0 0 300 400" preserveAspectRatio="xMidYMid slice" role="img" aria-label="Generated poster for ${name}">
    <defs><filter id="${uid}g"><feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" stitchTiles="stitch"/><feColorMatrix values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 0.22 0"/></filter></defs>
    <rect width="300" height="400" fill="${bg}"/>
    <g class="poster__art">${art}</g>
    <g font-family="JetBrains Mono, monospace" font-size="9" letter-spacing="1" fill="${fg}">
      <text x="30" y="42">${esc(opts.label || (city.country || "").toUpperCase())}</text>
      <text x="270" y="42" text-anchor="end">${lat}</text>
      <text x="270" y="366" text-anchor="end">${lon}</text>
    </g>
    <text x="30" y="368" font-family="Instrument Serif, Georgia, serif" font-size="30" fill="${fg}">${name}</text>
    <rect width="300" height="400" filter="url(#${uid}g)"/>
  </svg>`;
}

/* ---------------------------------------------------------------- map projection
   Same Lambert azimuthal equal-area projection the atlas geometry was built with
   (constants come from atlas.json, loaded by the runtime component). */
function projectLL(lon, lat) {
  const A = window.__destinyAtlas;
  if (!A) return null;
  const r = Math.PI / 180, l = (lon - A.lon0) * r, p = lat * r, p0 = A.lat0 * r;
  const k = Math.sqrt(2 / (1 + Math.sin(p0) * Math.sin(p) + Math.cos(p0) * Math.cos(p) * Math.cos(l)));
  return [A.tx + A.k * k * Math.cos(p) * Math.sin(l), A.ty - A.k * k * (Math.cos(p0) * Math.sin(p) - Math.sin(p0) * Math.cos(p) * Math.cos(l))];
}
