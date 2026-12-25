/* ==========================================================================
   Trip finder
   A — Describe it: textarea -> Python (Gemini) -> "I understood" + results
   B — Atlas: custom SVG map of Europe, filters, city panel -> Python prices it
   Python hears: prompt {text}, price {city, start, end, people, budget},
   city (state), filters (state). Everything else stays in the browser.
   ========================================================================== */
export default defineComponent((root, api) => {
  let D = window.__destiny || null;
  const S = {
    mode: window.__destinyFinderMode || "describe",
    promptNonce: null, priceNonce: null,
    selected: null, rows: [], filters: { tags: [], color: "" }, modes: [], allTags: [],
    origin: null, defaults: {}, hover: null, examples: [],
  };
  const last = {};

  root.innerHTML = `
    <section class="hero wrap">
      <div class="hero__top">
        <span class="k" data-reveal="up">[ Trip finder ]</span>
        <span class="k" data-reveal="up" data-delay="0.1">From Lisbon · prices per person, estimated</span>
      </div>
      <h1 class="display title" data-reveal="lines">Where to,<br><em>next?</em></h1>
      <div class="hero__row">
        <p class="lede" data-reveal="up" data-delay="0.3">Say it the way you'd text a friend, or wander the atlas and pick a city. Every number comes from the same pricing rules.</p>
        <p class="k ai-note" data-reveal="up" data-delay="0.35">Destiny uses an AI system (Google Gemini) to understand what you write. It can make mistakes. Prices are estimates from our own data, not live prices.</p>
        <div class="seg modes" role="tablist" data-reveal="up" data-delay="0.4">
          <span class="seg__pill"></span>
          <button role="tab" data-mode="describe">A — Describe it</button>
          <button role="tab" data-mode="atlas">B — Pick on the atlas</button>
        </div>
      </div>
    </section>

    <section class="pane" data-pane="describe">
      <div class="composer wrap"></div>
      <div class="understood wrap" aria-live="polite"></div>
      <div class="results" data-results="prompt"></div>
    </section>

    <section class="pane" data-pane="atlas" hidden>
      <div class="controls wrap">
        <div class="ctl"><span class="k">Filter by interest</span><div class="chips tags"></div></div>
        <div class="ctl"><span class="k">Colour the map by</span><div class="seg colors"><span class="seg__pill"></span></div></div>
      </div>
      <div class="stage wrap">
        <div class="map">
          <svg class="map__svg" viewBox="0 0 1000 820" role="img" aria-label="Map of the cities we cover">
            <g class="m-depth m-depth--land" data-depth="0.05"><path class="m-grat"/><path class="m-land"/><path class="m-borders"/></g>
            <g class="m-depth m-depth--dots" data-depth="0.09"><path class="m-arc m-arc--hover"/><path class="m-arc m-arc--pick"/><g class="m-origin"></g><g class="m-dots"></g></g>
          </svg>
          <div class="tip" aria-hidden="true"><span class="tip__city display"></span><span class="tip__country k"></span><span class="tip__lines"></span></div>
          <div class="legend"><span class="k legend__t"></span><span class="legend__bar"></span><span class="legend__ends k"><span>Low / Worst</span><span>Medium</span><span>High / Best</span></span></div>
        </div>
        <aside class="panel" aria-live="polite"></aside>
      </div>
      <div class="results" data-results="atlas"></div>
    </section>`;

  const $ = (s) => root.querySelector(s);
  const modesSeg = $(".modes");

  /* ------------------------------------------------------------ segmented pills */
  function placePill(seg) {
    const pill = seg.querySelector(".seg__pill"), on = seg.querySelector("button.is-on");
    if (!pill || !on) return;
    pill.style.width = on.offsetWidth + "px";
    pill.style.transform = `translateX(${on.offsetLeft - 4}px)`;
  }
  const placePills = () => root.querySelectorAll(".seg").forEach(placePill);

  /* ------------------------------------------------------------ A / B mode (client-side, no rerun) */
  function setMode(mode, animate = true) {
    S.mode = mode; window.__destinyFinderMode = mode;
    modesSeg.querySelectorAll("button").forEach((b) => { const on = b.dataset.mode === mode; b.classList.toggle("is-on", on); b.setAttribute("aria-selected", String(on)); });
    placePill(modesSeg);
    root.querySelectorAll(".pane").forEach((p) => (p.hidden = p.dataset.pane !== mode));
    const pane = root.querySelector(`[data-pane="${mode}"]`);
    if (animate && D && D.motion()) {
      D.gsap.fromTo(pane, { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.8, ease: "power3.out", clearProps: "transform,opacity" });
    }
    requestAnimationFrame(placePills);
    if (D) { D.enhance(root); D.refresh(); }
  }

  /* ============================================================ A — composer */
  let typer = null;
  function renderComposer(hasKey, examples) {
    const el = $(".composer");
    if (!hasKey) {
      el.innerHTML = `<div class="flash flash--warn"><span class="k">Setup</span><span>No API key found. Fill in the GOOGLE_API_KEY line of your .env file.</span></div>`;
      return;
    }
    el.innerHTML = `
      <form class="compose" novalidate>
        <label class="k compose__label" for="d-prompt">What kind of trip do you want?</label>
        <div class="compose__box">
          <textarea id="d-prompt" class="compose__input" rows="2" maxlength="600" spellcheck="false"></textarea>
          <span class="compose__ghost" aria-hidden="true"></span>
        </div>
        <div class="compose__foot">
          <div class="chips examples">${examples.map((x, i) => `<button type="button" class="chip" data-example="${i}" data-magnetic="0.2">${esc(x.length > 38 ? x.slice(0, 36) + "…" : x)}</button>`).join("")}</div>
          ${btn("Find trips", 'type="submit"', "go")}
        </div>
        <div class="compose__status" aria-live="polite"></div>
      </form>`;
    const ta = el.querySelector("textarea");
    ta.value = S.promptText || "";
    autoGrow(ta);
    ta.addEventListener("input", () => { autoGrow(ta); syncGhost(); });
    ta.addEventListener("focus", syncGhost);
    ta.addEventListener("blur", syncGhost);
    ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); submitPrompt(); } });
    startTyper(examples);
  }
  function autoGrow(ta) { ta.style.height = "auto"; ta.style.height = Math.min(ta.scrollHeight + 2, 420) + "px"; }
  function syncGhost() {
    const ta = $(".compose__input"), ghost = $(".compose__ghost");
    if (ta && ghost) ghost.style.opacity = ta.value ? "0" : "1";
  }
  // Placeholder that types out example requests, letter by letter.
  function startTyper(examples) {
    stopTyper();
    const ghost = $(".compose__ghost");
    if (!ghost || !examples.length) return;
    if (!DESTINY_MOTION) { ghost.textContent = examples[0]; syncGhost(); return; }
    let i = 0, n = 0, dir = 1;
    const step = () => {
      const text = examples[i % examples.length];
      n += dir;
      ghost.textContent = text.slice(0, n);
      let wait = dir > 0 ? 28 + Math.random() * 40 : 12;
      if (n >= text.length) { dir = -1; wait = 2200; }
      if (n <= 0 && dir < 0) { dir = 1; i++; wait = 400; }
      typer = setTimeout(step, wait);
    };
    step(); syncGhost();
  }
  function stopTyper() { clearTimeout(typer); typer = null; }

  function fillExample(text) {
    const ta = $(".compose__input"); if (!ta) return;
    stopTyper(); ta.focus();
    if (!D || !D.motion()) { ta.value = text; autoGrow(ta); syncGhost(); return; }
    let n = 0; ta.value = "";
    const t = setInterval(() => { n += 2; ta.value = text.slice(0, n); autoGrow(ta); syncGhost(); if (n >= text.length) clearInterval(t); }, 14);
  }

  function setComposerBusy(on, label) {
    const form = $(".compose"); if (!form) return;
    form.classList.toggle("is-busy", on);
    form.querySelector(".go").classList.toggle("is-busy", on);
    form.querySelector(".compose__input").readOnly = on;
    const st = form.querySelector(".compose__status");
    st.innerHTML = on ? `<span class="pending"><span class="dots"><i></i><i></i><i></i></span><span class="k k--ink">${esc(label)}</span></span>` : "";
  }
  function submitPrompt() {
    const ta = $(".compose__input");
    if (!ta || S.promptNonce) return;
    const text = ta.value.trim();
    if (!text) { ta.focus(); const box = $(".compose__box"); box.classList.remove("shake"); void box.offsetWidth; box.classList.add("shake"); return; }
    S.promptNonce = String(Date.now());
    setComposerBusy(true, "Reading your request…");
    $(".understood").classList.add("is-stale"); $("[data-results=prompt]").classList.add("is-stale");
    api.trigger("prompt", { text, nonce: S.promptNonce });
  }

  function renderUnderstood(parts) {
    const el = $(".understood");
    el.classList.remove("is-stale");
    if (!parts) { el.innerHTML = ""; return; }
    el.innerHTML = `<span class="k">I understood</span><div class="chips">${parts.map((p) => `<span class="chip chip--static">${esc(p)}</span>`).join("")}</div>`;
    if (D && D.motion()) D.gsap.from(el.querySelectorAll(".chip"), { y: 18, opacity: 0, scale: 0.9, duration: 0.7, ease: "back.out(2)", stagger: 0.06 });
  }

  /* ============================================================ results (shared) */
  const SEG = [["travel_eur", "Travel"], ["stay_eur", "Stay"], ["food_eur", "Food"], ["activities_eur", "Activities"]];
  function tripCard(t, i) {
    const word = t.people === 1 ? "person" : "people";
    const meta = `${t.nights} nights${t.nights_assumed ? " (assumed)" : ""} · ${t.people} ${word} · ${t.season} season · ${+t.travel_hours} h by ${t.travel_mode} · ${t.tags.join(", ")}`;    const total = t.total_eur || 1;
    const segs = SEG.map(([k, label], j) => `<span class="bar__seg bar__seg--${j}" style="flex-grow:${Math.max(0.001, t[k] / total)}" data-reveal="line" data-delay="${0.15 + j * 0.08}"></span>`).join("");
    const legend = SEG.map(([k, label], j) => `<div class="cost"><span class="cost__dot bar__seg--${j}"></span><span class="k">${label}</span><span class="cost__v">${eur(t[k])}</span></div>`).join("");
    return `
      <article class="trip">
        <div class="trip__in" data-tilt="2.4">
          <div class="trip__poster poster" data-reveal="clip"><div class="poster__wrap" data-reveal-inner>${poster(t.city, { uid: "r" + i + t.city.id })}</div></div>
          <div class="trip__body">
            <div class="trip__top"><span class="k">N° ${pad2(i + 1)}${i === 0 ? " · Cheapest" : ""}</span><span class="k">${esc(t.city.country)}</span></div>
            <h3 class="display trip__city">${esc(t.city.name)}</h3>
            <p class="trip__desc">${esc(t.city.description)}</p>
            <p class="k trip__meta">${esc(meta)}</p>
            ${t.my_rating ? `<p class="trip__mine"><span class="star-badge">★</span> You rated ${esc(t.city.name)} ${t.my_rating}/5 on a past trip</p>` : ""}
            <div class="bar" aria-hidden="true">${segs}</div>
            <div class="costs">${legend}</div>
            <div class="trip__total">
              <span class="display trip__sum">${eur(t.total_eur)}<span class="k"> per person</span></span>
              <span class="status status--${t.status}">${esc(t.status_text)}</span>
            </div>
          </div>
        </div>
      </article>`;
  }
  function renderResults(el, res) {
    el.classList.remove("is-stale");
    if (!res) { el.innerHTML = ""; return; }
    if (!res.found) {
      const items = (res.problems || []).map((p) => `<div class="flash flash--warn"><span class="k">Check</span><span>${esc(p)}</span></div>`);
      if (res.note) items.push(`<div class="flash"><span class="k">Nothing</span><span>${esc(res.note)}</span></div>`);
      el.innerHTML = `<div class="wrap problems" data-reveal="stagger">${items.join("")}</div>`;
      return;
    }
    el.innerHTML = `
      <div class="wrap results__head">
        <h2 class="display results__title" data-reveal="lines">${res.trips.length} ${res.trips.length === 1 ? "trip" : "trips"}, <em>cheapest first</em></h2>
        <span class="k">Travel · stay · food · activities, per person</span>
      </div>
      <div class="wrap trips">${res.trips.map(tripCard).join("")}</div>`;
  }

  /* ============================================================ B — atlas */
  const COLORS = [[210, 73, 42], [233, 178, 74], [47, 122, 79]];   // worst -> middle -> best
  function scoreColor(v) {
    const t = Math.max(0, Math.min(1, v)) * 2, i = Math.min(1, Math.floor(t)), f = t - i;
    const a = COLORS[i], b = COLORS[i + 1];
    return `rgb(${a.map((x, k) => Math.round(x + (b[k] - x) * f)).join(",")})`;
  }
  function arcPath(a, b) {
    if (!a || !b) return "";
    const mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2, dx = b[0] - a[0], dy = b[1] - a[1];
    const len = Math.hypot(dx, dy), lift = Math.min(160, len * 0.32);
    return `M${a[0].toFixed(1)} ${a[1].toFixed(1)} Q${(mx + (dy / len) * lift).toFixed(1)} ${(my - (dx / len) * lift).toFixed(1)} ${b[0].toFixed(1)} ${b[1].toFixed(1)}`;
  }
  function drawBase() {
    const A = window.__destinyAtlas;
    if (!A || $(".m-land").getAttribute("d")) return;
    $(".m-land").setAttribute("d", A.land);
    $(".m-borders").setAttribute("d", A.borders);
    $(".m-grat").setAttribute("d", A.graticule);
  }
  function renderControls() {
    $(".tags").innerHTML = S.allTags.map((t) => `<button class="chip ${S.filters.tags.includes(t) ? "is-on" : ""}" data-tag="${esc(t)}" data-magnetic="0.2" aria-pressed="${S.filters.tags.includes(t)}">${esc(t)}</button>`).join("");
    const seg = $(".colors");
    seg.innerHTML = `<span class="seg__pill"></span>` + S.modes.map((m) => {
      const short = m.id.startsWith("Average") ? "Price" : m.id.startsWith("Your") ? "Your ratings" : "Travel time";
      return `<button data-color="${esc(m.id)}" class="${m.id === S.filters.color ? "is-on" : ""}" title="${esc(m.id)}">${short}</button>`;
    }).join("");
    requestAnimationFrame(() => placePill(seg));
    const mode = S.modes.find((m) => m.id === S.filters.color);
    $(".legend__t").textContent = mode ? mode.scale : "";
  }

  const dotEls = new Map();   // city id -> <g>
  function renderDots() {
    drawBase();
    const layer = $(".m-dots");
    const ids = new Set(S.rows.map((r) => r.id));
    dotEls.forEach((g, id) => {   // cities filtered out shrink away
      if (ids.has(id)) return;
      dotEls.delete(id);
      if (D && D.motion()) D.gsap.to(g, { scale: 0, opacity: 0, duration: 0.4, ease: "power2.in", transformOrigin: "center", onComplete: () => g.remove() });
      else g.remove();
    });
    S.rows.forEach((r, i) => {
      const p = projectLL(r.lon, r.lat); if (!p) return;
      let g = dotEls.get(r.id);
      const fresh = !g;
      if (fresh) {
        g = document.createElementNS("http://www.w3.org/2000/svg", "g");
        g.setAttribute("class", "city");
        g.setAttribute("data-city", r.id);
        g.setAttribute("tabindex", "0");
        g.setAttribute("role", "button");
        g.innerHTML = `<circle class="city__halo" r="16"/><circle class="city__dot" r="7"/><text class="city__label" dy="-14"></text>`;
        layer.appendChild(g);
        dotEls.set(r.id, g);
      }
      g.setAttribute("transform", `translate(${p[0].toFixed(1)} ${p[1].toFixed(1)})`);
      g.setAttribute("aria-label", `${r.city}, ${r.country}: ${r.details}`);
      g.setAttribute("data-cursor-label", "Pick");
      g.querySelector(".city__label").textContent = r.city;
      const color = scoreColor(r.metric_val), rad = 4.5 + r.metric_val * 6;
      const dot = g.querySelector(".city__dot");
      if (fresh || !D || !D.motion()) {
        dot.setAttribute("r", rad); dot.style.fill = color;
        if (fresh && D && D.motion()) D.gsap.from(dot, { attr: { r: 0 }, duration: 1.1, delay: 0.2 + i * 0.025, ease: "elastic.out(1, 0.45)" });
      } else {
        // Colour mode or filters changed: every dot springs to its new size and colour.
        D.gsap.to(dot, { attr: { r: rad }, fill: color, duration: 0.9, ease: "elastic.out(1, 0.5)", delay: i * 0.012, overwrite: "auto" });
      }
      g.classList.toggle("is-picked", r.id === S.selected);
    });
    const o = S.origin && projectLL(S.origin.lon, S.origin.lat);
    if (o && !$(".m-origin").childElementCount) {
      $(".m-origin").innerHTML = `<g transform="translate(${o[0].toFixed(1)} ${o[1].toFixed(1)})"><circle class="origin__pulse" r="10"/><circle class="origin__dot" r="5"/><text class="origin__label" dx="12" dy="4">${esc(S.origin.name)} · start</text></g>`;
    }
    drawArc($(".m-arc--pick"), S.selected, true);
  }
  function drawArc(path, id, animate) {
    const r = S.rows.find((x) => x.id === id);
    const a = S.origin && projectLL(S.origin.lon, S.origin.lat), b = r && projectLL(r.lon, r.lat);
    const d = r ? arcPath(a, b) : "";
    if (path.getAttribute("d") === d) return;
    path.setAttribute("d", d);
    if (!d) return;
    if (animate && D && D.motion()) {
      const len = path.getTotalLength();
      D.gsap.fromTo(path, { strokeDasharray: len, strokeDashoffset: len }, { strokeDashoffset: 0, duration: 1.1, ease: "expo.inOut" });
    } else { path.style.strokeDasharray = ""; path.style.strokeDashoffset = ""; }
  }

  // Tooltip that trails the cursor inside the map (positioned every frame, no Python).
  const tip = $(".tip"), map = $(".map");
  const tp = { x: 0, y: 0, s: { x: 0, v: 0 } };
  function setHover(id) {
    if (id === S.hover) return;
    S.hover = id;
    const r = S.rows.find((x) => x.id === id);
    root.querySelectorAll(".city.is-hover").forEach((g) => g.classList.remove("is-hover"));
    if (r) {
      dotEls.get(id) && dotEls.get(id).classList.add("is-hover");
      tip.querySelector(".tip__city").textContent = r.city;
      tip.querySelector(".tip__country").textContent = r.country;
      tip.querySelector(".tip__lines").innerHTML = r.details.split(" · ").map((l) => `<span>${esc(l)}</span>`).join("");
    }
    drawArc($(".m-arc--hover"), id && id !== S.selected ? id : null, false);
  }
  map.addEventListener("pointerover", (e) => { const g = e.target.closest && e.target.closest(".city"); setHover(g ? g.dataset.city : null); });
  map.addEventListener("pointerleave", () => setHover(null));
  map.addEventListener("click", (e) => { const g = e.target.closest(".city"); if (g) pick(g.dataset.city); });
  map.addEventListener("keydown", (e) => { const g = e.target.closest(".city"); if (g && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); pick(g.dataset.city); } });
  let unsubFrame = null;

  /* ------------------------------------------------------------ city panel */
  function pick(id) {
    if (id === S.selected) return;
    S.selected = id;
    root.querySelectorAll(".city").forEach((g) => g.classList.toggle("is-picked", g.dataset.city === id));
    drawArc($(".m-arc--pick"), id, true);
    renderPanel(true);
    $("[data-results=atlas]").innerHTML = "";
    api.set("city", id);     // one selection for map and list: Python reads it on the rerun
  }
  function renderPanel(animate) {
    const el = $(".panel");
    const r = S.rows.find((x) => x.id === S.selected);
    if (!r) {
      el.innerHTML = `
        <div class="panel__empty">
          <span class="k">Step 1</span>
          <p class="display panel__hint">Click a city on the map to start.</p>
          <span class="k">…or choose from the list</span>
          <ul class="citylist" data-lenis-prevent>${S.rows.map((x) => `<li><button data-pick="${esc(x.id)}"><span>${esc(x.city)}</span><span class="k">${esc(x.country)}</span><i style="background:${scoreColor(x.metric_val)}"></i></button></li>`).join("")}</ul>
        </div>`;
    } else {
      const req = S.request || {};
      const dv = S.defaults;
      el.innerHTML = `
        <div class="panel__city">
          <button class="textlink back" data-pick="">${rollText("← All cities")}</button>
          <div class="panel__poster poster" data-tilt="5"><div class="poster__wrap">${poster(r.info, { uid: "panel" })}</div></div>
          <h3 class="display panel__name">${esc(r.city)}<span class="k">, ${esc(r.country)}</span></h3>
          <p class="panel__desc">${esc(r.info.description)}</p>
          <form class="price" novalidate>
            <label class="field field--static"><input class="field__input" type="date" name="start" value="${esc(req.start || dv.start)}"><span class="field__label">Start date</span></label>
            <label class="field field--static"><input class="field__input" type="date" name="end" value="${esc(req.end || dv.end)}"><span class="field__label">End date</span></label>
            <div class="field field--static stepper"><span class="field__label">People</span>
              <div class="stepper__row"><button type="button" data-step="-1" aria-label="One person fewer" data-magnetic="0.3">−</button>
              <input class="field__input" type="number" name="people" min="1" max="20" value="${esc(req.people || dv.people || 1)}">
              <button type="button" data-step="1" aria-label="One more person" data-magnetic="0.3">+</button></div></div>
            <label class="field field--static"><input class="field__input" type="number" name="budget" min="0" step="50" placeholder="no budget" value="${req.budget != null ? esc(req.budget) : ""}"><span class="field__label">Budget per person (€)</span></label>
            <div class="price__go">${btn(`Price a trip to ${r.city}`, 'type="submit"', "go")}</div>
          </form>
        </div>`;
    }
    if (animate && D && D.motion()) {
      D.gsap.fromTo(el.firstElementChild.children, { y: 26, opacity: 0 }, { y: 0, opacity: 1, duration: 0.8, ease: "power3.out", stagger: 0.05 });
      const ph = el.querySelector(".panel__poster");
      if (ph) D.gsap.fromTo(ph, { clipPath: "inset(0 0 100% 0)" }, { clipPath: "inset(0 0 0% 0)", duration: 1.1, ease: "expo.inOut" });
    }
    if (D) D.enhance(root);
  }
  function submitPrice(form) {
    if (S.priceNonce) return;
    S.priceNonce = String(Date.now());
    form.querySelector(".go").classList.add("is-busy");
    $("[data-results=atlas]").innerHTML = `<div class="wrap pending pending--block"><span class="dots"><i></i><i></i><i></i></span><span class="k k--ink">Pricing the trip…</span></div>`;
    api.trigger("price", {
      nonce: S.priceNonce, city: S.selected,
      start: form.start.value || null, end: form.end.value || null,
      people: form.people.value, budget: form.budget.value === "" ? null : form.budget.value,
    });
  }

  /* ------------------------------------------------------------ events */
  root.addEventListener("click", (e) => {
    const t = e.target.closest("[data-mode],[data-example],[data-tag],[data-color],[data-pick],[data-step]");
    if (!t) return;
    if (t.dataset.mode) return setMode(t.dataset.mode);
    if (t.dataset.example !== undefined) return fillExample(S.examples[+t.dataset.example]);
    if (t.dataset.pick !== undefined) {
      if (!t.dataset.pick) { S.selected = null; root.querySelectorAll(".city").forEach((g) => g.classList.remove("is-picked")); drawArc($(".m-arc--pick"), null); renderPanel(true); $("[data-results=atlas]").innerHTML = ""; return api.set("city", null); }
      return pick(t.dataset.pick);
    }
    if (t.dataset.step) {
      const inp = t.parentElement.querySelector("input");
      inp.value = Math.min(20, Math.max(1, (+inp.value || 1) + +t.dataset.step));
      if (D && D.motion()) D.gsap.fromTo(inp, { scale: 1.25 }, { scale: 1, duration: 0.6, ease: "elastic.out(1, 0.4)" });
      return;
    }
    if (t.dataset.tag) {
      const tags = S.filters.tags.includes(t.dataset.tag) ? S.filters.tags.filter((x) => x !== t.dataset.tag) : [...S.filters.tags, t.dataset.tag];
      S.filters = { ...S.filters, tags };
      t.classList.toggle("is-on"); t.setAttribute("aria-pressed", String(tags.includes(t.dataset.tag)));
      return api.set("filters", S.filters);
    }
    if (t.dataset.color && t.dataset.color !== S.filters.color) {
      S.filters = { ...S.filters, color: t.dataset.color };
      t.parentElement.querySelectorAll("button").forEach((b) => b.classList.toggle("is-on", b === t));
      placePill(t.parentElement);
      return api.set("filters", S.filters);
    }
  });
  root.addEventListener("submit", (e) => {
    e.preventDefault();
    if (e.target.classList.contains("compose")) submitPrompt();
    else if (e.target.classList.contains("price")) submitPrice(e.target);
  });
  const ro = new ResizeObserver(placePills); ro.observe(root);

  onRuntime((rt) => {
    D = rt;
    drawBase();
    rt.curtain.pageMounted();
    unsubFrame = rt.onFrame((dt) => {
      const on = !!S.hover && rt.fine;
      rt.spring(tp.s, on ? 1 : 0, 260, 22, dt);
      if (tp.s.x < 0.003 && !on) { tip.style.opacity = "0"; return; }
      const b = map.getBoundingClientRect();
      const tx = rt.mouse.x - b.left + 56, ty = rt.mouse.y - b.top + 36;   // clear of the cursor badge
      tp.x = rt.damp(tp.x, Math.min(tx, b.width - 250), 14, dt); tp.y = rt.damp(tp.y, Math.min(ty, b.height - 130), 14, dt);
      tip.style.opacity = "1";
      tip.style.transform = `translate3d(${tp.x}px, ${tp.y}px, 0) scale(${Math.max(0, tp.s.x)})`;
    });
  });
  setMode(S.mode, false);

  return {
    update(data) {
      D = window.__destiny || D;
      S.examples = data.examples || [];
      const P = data.prompt || {};
      S.promptText = P.text;

      if (last.hasKey !== data.api_key) { renderComposer(data.api_key, S.examples); last.hasKey = data.api_key; }
      // Python finished the prompt we sent: leave the pending state.
      if (S.promptNonce && P.nonce === S.promptNonce) { S.promptNonce = null; setComposerBusy(false); }
      const status = $(".compose__status");
      if (status && P.error && P.nonce !== last.errorNonce) {
        last.errorNonce = P.nonce;
        status.innerHTML = `<div class="flash flash--warn shake"><span class="k">Error</span><span><strong>${esc(P.error.title)}</strong><br><span class="muted">${esc(P.error.detail)}</span></span></div>`;
      }
      if (!same(last.understood, P.understood)) { renderUnderstood(P.understood); last.understood = P.understood; }
      if (!same(last.promptResults, P.results)) { renderResults($("[data-results=prompt]"), P.results); last.promptResults = P.results; }
      $(".understood").classList.remove("is-stale"); $("[data-results=prompt]").classList.remove("is-stale");

      const A = data.atlas;
      S.rows = A.rows; S.modes = A.modes; S.allTags = A.all_tags; S.origin = A.origin; S.defaults = A.defaults;
      S.filters = A.filters; S.request = A.request;
      if (!same(last.controls, [A.all_tags, A.filters, A.modes])) { renderControls(); last.controls = [A.all_tags, A.filters, A.modes]; }
      const selChanged = S.selected !== A.selected;
      S.selected = A.selected;
      if (!same(last.rows, A.rows) || selChanged) { renderDots(); last.rows = A.rows; }
      if (selChanged || !same(last.panelRows, A.rows.map((r) => [r.id, r.metric_val])) || !same(last.request, A.request)) {
        if (!(S.priceNonce && A.price_nonce !== S.priceNonce)) renderPanel(selChanged);
        last.panelRows = A.rows.map((r) => [r.id, r.metric_val]); last.request = A.request;
      }
      if (S.priceNonce && A.price_nonce === S.priceNonce) { S.priceNonce = null; const go = root.querySelector(".price .go"); if (go) go.classList.remove("is-busy"); last.atlasResults = undefined; }
      if (!S.priceNonce && !same(last.atlasResults, A.results)) { renderResults($("[data-results=atlas]"), A.results); last.atlasResults = A.results; }
      requestAnimationFrame(placePills);
    },
    destroy() { stopTyper(); ro.disconnect(); if (unsubFrame) unsubFrame(); },
  };
});
