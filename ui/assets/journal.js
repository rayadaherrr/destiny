/* ==========================================================================
   Journal (profile page)
   Python hears: log {…trip}, delete {trip_id}, bio {bio}, traveller (state: user id).
   Tabs, accordions, star hover, the cursor-following poster preview: browser only.
   ========================================================================== */
export default defineComponent((root, api) => {
  let D = window.__destiny || null;
  const cache = {};            // last rendered data per section, to update only what changed
  let tab = "mine";
  let logNonce = null;
  let shownFlash = null;
  let rating = 4;
  let cityPick = null;
  let cities = [];
  let today = "";

  root.innerHTML = `
    <section class="hero wrap">
      <div class="hero__top">
        <span class="k" data-reveal="up">[ Profile ]</span>
        <span class="k" data-reveal="up" data-delay="0.1">Trips you took, rated — Letterboxd for places</span>
      </div>
      <h1 class="display handle"></h1>
      <div class="hero__grid">
        <div class="bio-box" data-reveal="up" data-delay="0.25"></div>
        <div class="stats" data-reveal="stagger" data-delay="0.3"></div>
      </div>
    </section>

    <div class="tabs wrap">
      <div class="seg" role="tablist">
        <span class="seg__pill"></span>
        <button role="tab" data-tab="mine" class="is-on" aria-selected="true">My trips</button>
        <button role="tab" data-tab="others" aria-selected="false">Explore travellers</button>
      </div>
      <span class="rule tabs__rule" data-reveal="line"></span>
    </div>

    <section class="tab" data-pane="mine">
      <div class="suggest wrap"></div>
      <div class="log wrap">
        <button class="log__head" data-act="toggle-log" aria-expanded="false" data-cursor-label="Open">
          <span class="k">+ New entry</span>
          <span class="display log__title">Log a trip you took</span>
          <span class="log__icon" data-magnetic="0.25"><i></i><i></i></span>
        </button>
        <div class="log__body"><div class="log__inner"></div></div>
      </div>
      <div class="list wrap" data-list="mine"></div>
    </section>

    <section class="tab" data-pane="others" hidden>
      <div class="people wrap"></div>
      <div class="them"></div>
    </section>

    <div class="preview" aria-hidden="true"><div class="preview__in"></div></div>`;

  const $ = (s) => root.querySelector(s);
  const seg = $(".tabs .seg"), pill = $(".tabs .seg__pill");

  /* ------------------------------------------------------------ tabs (no rerun) */
  function placePill() {
    const on = seg.querySelector("button.is-on");
    if (!on) return;
    pill.style.width = on.offsetWidth + "px";
    pill.style.transform = `translateX(${on.offsetLeft - 4}px)`;
  }
  function setTab(next) {
    if (next === tab) return;
    tab = next;
    seg.querySelectorAll("button").forEach((b) => { const on = b.dataset.tab === tab; b.classList.toggle("is-on", on); b.setAttribute("aria-selected", String(on)); });
    placePill();
    root.querySelectorAll(".tab").forEach((p) => { p.hidden = p.dataset.pane !== tab; });
    const pane = root.querySelector(`[data-pane="${tab}"]`);
    if (D && D.motion()) D.gsap.fromTo(pane, { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out", clearProps: "transform" });
    if (D) { D.enhance(root); D.refresh(); }
  }

  /* ------------------------------------------------------------ hero */
  function renderHero(me) {
    const h = $(".handle");
    if (h.dataset.u !== me.username) {
      h.dataset.u = me.username;
      h.innerHTML = `<span class="handle__at">@</span><span class="handle__name" data-reveal="chars">${esc(me.username)}</span>`;
    }
    const box = $(".bio-box");
    if (box.dataset.bio !== me.bio || !box.firstChild) {
      box.dataset.bio = me.bio;
      box.innerHTML = `
        <p class="bio ${me.bio ? "" : "bio--empty"}">${me.bio ? esc(me.bio) : "No bio yet. Say where you're from, or where you're never going back to."}</p>
        <button class="textlink" data-act="edit-bio">${rollText("Edit bio")}</button>
        <form class="bio-form" hidden>
          <label class="field field--static"><textarea class="field__input" name="bio" maxlength="200" rows="3" placeholder=" ">${esc(me.bio)}</textarea>
          <span class="field__label">About you</span></label>
          <div class="row-actions"><span class="k counter"></span>
            <button type="button" class="textlink" data-act="cancel-bio">Cancel</button>
            ${btn("Save bio", 'type="submit"')}</div>
        </form>`;
      const ta = box.querySelector("textarea"), counter = box.querySelector(".counter");
      const count = () => (counter.textContent = `${ta.value.length}/200`);
      ta.addEventListener("input", count); count();
    }
    const s = me.stats;
    const stats = [
      ["trips", s.trips, 0, "", "Trips logged"],
      ["cities", s.cities, 0, "", "Cities"],
      ["avg", s.avg_rating == null ? null : s.avg_rating, 1, "", "Average rating"],
    ];
    const wrap = $(".stats");
    if (!wrap.children.length) {
      wrap.innerHTML = stats.map(([id, v, dec, suf, label]) => `
        <div class="stat" data-stat="${id}">
          <span class="stat__row"><span class="stat__n display" ${v == null ? "" : `data-count="${v}" data-decimals="${dec}"`}>${v == null ? "–" : v.toFixed(dec)}</span>${id === "avg" ? `<span class="stat__unit" ${v == null ? "hidden" : ""}>★</span>` : ""}</span>
          <span class="k">${label}</span>
        </div>`).join("");
    } else {
      stats.forEach(([id, v, dec, suf]) => {
        const el = wrap.querySelector(`[data-stat="${id}"] .stat__n`);
        const unit = wrap.querySelector(`[data-stat="${id}"] .stat__unit`);
        if (unit) unit.hidden = v == null;
        const old = parseFloat(el.dataset.count);
        if (v == null) { el.textContent = "–"; el.removeAttribute("data-count"); return; }
        if (old === v) return;
        el.dataset.count = v;
        const o = { v: isNaN(old) ? 0 : old };
        const set = () => (el.textContent = o.v.toFixed(dec) + suf);
        if (D && D.motion()) D.gsap.to(o, { v, duration: 1.1, ease: "expo.out", onUpdate: set });
        else { o.v = v; set(); }
      });
    }
  }

  /* ------------------------------------------------------------ log a trip form */
  function renderLog() {
    const maxAttr = today ? `max="${today}"` : "";
    $(".log__inner").innerHTML = `
      <form class="logform" novalidate>
        <div class="combo field field--static span2" data-combo>
          <input class="field__input combo__input" placeholder=" " autocomplete="off" role="combobox" aria-expanded="false" aria-controls="d-city-list">
          <span class="field__label">Where did you go?</span>
          <ul class="combo__list" id="d-city-list" role="listbox" data-lenis-prevent></ul>
        </div>
        <div class="ratefield span2">
          <span class="k k--ink">Your rating</span>
          <div class="stars" role="radiogroup" aria-label="Your rating">
            ${[1, 2, 3, 4, 5].map((n) => `<button type="button" class="star" role="radio" data-star="${n}" aria-label="${n} star${n > 1 ? "s" : ""}" data-magnetic="0.2">★</button>`).join("")}
          </div>
          <span class="k rate-word"></span>
        </div>
        <label class="field field--static"><input class="field__input" type="date" name="start" ${maxAttr}><span class="field__label">Start date (optional)</span></label>
        <label class="field field--static"><input class="field__input" type="date" name="end" ${maxAttr}><span class="field__label">End date (optional)</span></label>
        <label class="field field--static span2"><input class="field__input" type="number" name="budget" min="0" step="50" inputmode="decimal" placeholder=" "><span class="field__label">Spent per person, € (optional)</span></label>
        <label class="field field--static spanall"><textarea class="field__input" name="review" maxlength="500" rows="2" placeholder=" "></textarea>
          <span class="field__label">Short review (optional)</span><span class="field__hint counter">0/500</span></label>
        <div class="logform__end">
          <div class="msg" aria-live="polite"></div>
          ${btn("Save trip", 'type="submit"', "save")}
        </div>
      </form>`;
    const ta = $(".logform textarea"), counter = $(".logform .counter");
    ta.addEventListener("input", () => (counter.textContent = `${ta.value.length}/500`));
    setRating(rating, false);
    setupCombo();
  }

  const WORDS = ["", "Never again", "Meh", "Good", "Great", "Unforgettable"];
  function setRating(n, pop = true) {
    rating = n;
    root.querySelectorAll(".star").forEach((s) => {
      const on = +s.dataset.star <= n;
      s.classList.toggle("is-on", on);
      s.setAttribute("aria-checked", String(+s.dataset.star === n));
    });
    const w = $(".rate-word"); if (w) w.textContent = WORDS[n];
    if (pop && D && D.motion()) {
      const s = root.querySelector(`.star[data-star="${n}"]`);
      D.gsap.fromTo(s, { scale: 1.7, rotate: -18 }, { scale: 1, rotate: 0, duration: 1.1, ease: "elastic.out(1.2, 0.35)" });
    }
  }
  function previewRating(n) {
    root.querySelectorAll(".star").forEach((s) => s.classList.toggle("is-preview", n > 0 && +s.dataset.star <= n));
  }

  function setupCombo() {
    const box = $("[data-combo]"), input = box.querySelector("input"), list = box.querySelector("ul");
    let active = 0, shown = [];
    const draw = () => {
      const q = input.value.trim().toLowerCase();
      shown = cities.filter((c) => !q || c.name.toLowerCase().includes(q) || c.country.toLowerCase().includes(q) || (cityPick && c.id === cityPick && input.value === c.name));
      if (cityPick && shown.length > 1 && input.value === (cities.find((c) => c.id === cityPick) || {}).name) shown = cities;
      active = Math.max(0, Math.min(active, shown.length - 1));
      list.innerHTML = shown.length ? shown.map((c, i) => `<li role="option" data-id="${c.id}" class="${i === active ? "is-active" : ""} ${c.id === cityPick ? "is-picked" : ""}" aria-selected="${c.id === cityPick}">
          <span>${esc(c.name)}</span><span class="k">${esc(c.country)}</span></li>`).join("") : `<li class="combo__none k">No city called that yet</li>`;
    };
    const open = (on) => { box.classList.toggle("is-open", on); input.setAttribute("aria-expanded", String(on)); if (on) draw(); };
    const pick = (id) => {
      const c = cities.find((x) => x.id === id); if (!c) return;
      cityPick = id; input.value = c.name; box.classList.add("is-filled"); open(false);
    };
    input.addEventListener("focus", () => open(true));
    input.addEventListener("input", () => { cityPick = null; active = 0; box.classList.toggle("is-filled", !!input.value); open(true); });
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { active = Math.min(active + 1, shown.length - 1); draw(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { active = Math.max(active - 1, 0); draw(); e.preventDefault(); }
      else if (e.key === "Enter") { if (box.classList.contains("is-open") && shown[active]) { pick(shown[active].id); e.preventDefault(); } }
      else if (e.key === "Escape") open(false);
    });
    input.addEventListener("blur", () => setTimeout(() => {
      open(false);
      if (!cityPick) { const exact = cities.find((c) => c.name.toLowerCase() === input.value.trim().toLowerCase()); if (exact) pick(exact.id); }
    }, 160));
    list.addEventListener("pointerdown", (e) => { const li = e.target.closest("li[data-id]"); if (li) { e.preventDefault(); pick(li.dataset.id); } });
  }

  function toggleLog(force) {
    const log = $(".log");
    const open = force === undefined ? !log.classList.contains("is-open") : force;
    log.classList.toggle("is-open", open);
    $(".log__head").setAttribute("aria-expanded", String(open));
    $(".log__head").setAttribute("data-cursor-label", open ? "Close" : "Open");
    if (D) { D.cursor.refresh(); setTimeout(D.refresh, 700); }
    if (open && D && D.motion()) {
      D.gsap.fromTo(root.querySelectorAll(".logform > *"), { y: 26, opacity: 0 }, { y: 0, opacity: 1, duration: 0.8, ease: "power3.out", stagger: 0.05, delay: 0.15 });
    }
  }

  function submitLog(form) {
    if (logNonce) return;
    const msg = form.querySelector(".msg");
    if (!cityPick) { msg.innerHTML = flashHTML({ kind: "warn", text: "Choose where you went." }); shake(msg); return; }
    logNonce = String(Date.now());
    form.querySelector(".save").classList.add("is-busy");
    api.trigger("log", {
      nonce: logNonce, city_id: cityPick, rating,
      review: form.review.value, start: form.start.value || null, end: form.end.value || null,
      budget: form.budget.value === "" ? null : form.budget.value,
    });
  }
  const flashHTML = (f) => `<div class="flash flash--${f.kind === "good" ? "good" : "warn"}"><span class="k">${f.kind === "good" ? "Saved" : "Check"}</span><span>${esc(f.text)}</span></div>`;
  const shake = (el) => { const f = el.firstElementChild; if (!f) return; f.classList.remove("shake"); void f.offsetWidth; f.classList.add("shake"); };

  function handleFlash(f) {
    if (!f || !f.nonce || f.nonce === shownFlash) return;
    shownFlash = f.nonce;
    if (f.nonce !== logNonce) return;            // an old message from before a reload
    logNonce = null;
    const form = $(".logform");
    if (!form) return;
    form.querySelector(".save").classList.remove("is-busy");
    const msg = form.querySelector(".msg");
    msg.innerHTML = flashHTML(f);
    if (f.kind === "good") {
      form.reset(); cityPick = null; setRating(4, false);
      form.querySelector(".counter").textContent = "0/500";
      form.querySelectorAll(".field").forEach((x) => x.classList.remove("is-filled"));
      setTimeout(() => { if (msg.firstElementChild) msg.firstElementChild.classList.add("is-out"); }, 2600);
      setTimeout(() => { if (msg.querySelector(".is-out")) msg.innerHTML = ""; }, 3200);
    } else shake(msg);
  }

  /* ------------------------------------------------------------ suggested for you (from suggest.py) */
  function renderSuggest(s) {
    const el = $(".suggest");
    if (!s || !s.suggestions || !s.suggestions.length) { el.innerHTML = ""; return; }
    el.innerHTML = `
      <div class="suggest__head">
        <span class="k">${s.based_on_journal ? "Based on the trips you loved" : "To get you started"}</span>
        <h2 class="display suggest__title">Suggested for you</h2>
        ${s.note ? `<p class="suggest__note">${esc(s.note)}</p>` : ""}
      </div>
      <div class="suggest__grid">${s.suggestions.map((x, i) => `
        <article class="suggest__card">
          <span class="k">${pad2(i + 1)}</span>
          <h3 class="display suggest__city">${esc(x.city)}</h3>
          <p class="suggest__why">${esc(x.reason)}</p>
          <span class="k">about ${eur(x.per_day_eur)} a day</span>
        </article>`).join("")}
      </div>`;
  }

  /* ------------------------------------------------------------ trip list */
  function dateRange(t) {
    if (!t.start_date || !t.end_date) return "";
    const f = (s) => new Date(s + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
    return `${f(t.start_date)} → ${f(t.end_date)}`;
  }
  function rowHTML(t, i, own) {
    const meta = [esc(t.city.country), dateRange(t), t.budget_eur != null ? `${eur(t.budget_eur)} per person` : ""].filter(Boolean).join(" · ");
    return `
      <article class="row" data-trip="${t.id}" data-city="${esc(t.city.id)}">
        <span class="row__i k">${pad2(i + 1)}</span>
        <div class="row__thumb poster">${poster(t.city, { uid: "t" + t.id })}</div>
        <div class="row__main">
          <h3 class="row__city display">${esc(t.city.name)}</h3>
          <span class="row__meta k">${meta}</span>
        </div>
        <span class="row__stars" aria-label="Rated ${t.rating} out of 5">${starsText(t.rating)}</span>
        ${t.review ? `<p class="row__review">“${esc(t.review)}”</p>` : `<p class="row__review row__review--empty k">No review</p>`}
        ${own ? `<button class="textlink textlink--danger row__del" data-act="del" data-id="${t.id}">${rollText("Delete")}</button>` : ""}
      </article>`;
  }
  function renderList(el, trips, own, emptyText) {
    if (!trips.length) {
      el.innerHTML = `<div class="empty"><span class="display empty__t" data-reveal="lines">${emptyText}</span></div>`;
      return;
    }
    const before = new Set([...el.querySelectorAll(".row")].map((r) => r.dataset.trip));
    el.innerHTML = `<div class="list__head k"><span>N°</span><span>City</span><span>Rating</span><span>Review</span></div>` +
      `<div class="rows" data-reveal="stagger">${trips.map((t, i) => rowHTML(t, i, own)).join("")}</div>`;
    // Rows that were already on screen should not animate in again.
    if (before.size) {
      const rows = el.querySelector(".rows");
      rows.setAttribute("data-revealed", "");
      if (D && D.motion()) {
        el.querySelectorAll(".row").forEach((r) => {
          if (!before.has(r.dataset.trip)) D.gsap.from(r, { opacity: 0, y: 30, duration: 0.9, ease: "power3.out" });
        });
      }
    }
  }

  function askDelete(button) {
    if (button.classList.contains("is-confirm")) {
      const row = button.closest(".row");
      const id = +button.dataset.id;
      const done = () => api.trigger("delete", { trip_id: id, nonce: Date.now() });
      if (D && D.motion()) {
        D.gsap.to(row, { opacity: 0, x: 60, duration: 0.45, ease: "power2.in" });
        D.gsap.to(row, { height: 0, paddingTop: 0, paddingBottom: 0, marginTop: 0, duration: 0.55, delay: 0.35, ease: "expo.inOut", onComplete: done });
      } else done();
      return;
    }
    button.classList.add("is-confirm");
    button.innerHTML = rollText("Sure? Click again");
    clearTimeout(button._t);
    button._t = setTimeout(() => { button.classList.remove("is-confirm"); button.innerHTML = rollText("Delete"); }, 3200);
  }

  /* ------------------------------------------------------------ other travellers */
  function renderPeople(others, pickId) {
    const el = $(".people");
    if (!others.length) {
      el.innerHTML = `<div class="empty"><span class="display empty__t">No other travellers yet.</span><span class="k">Ask a friend to create an account!</span></div>`;
      $(".them").innerHTML = "";
      return;
    }
    el.innerHTML = `<span class="k">Choose a traveller</span><div class="chips">${others.map((u) =>
      `<button class="chip ${u.id === pickId ? "is-on" : ""}" data-user="${u.id}" data-magnetic="0.25">@${esc(u.username)}</button>`).join("")}</div>`;
  }
  function renderThem(p) {
    const el = $(".them");
    if (!p) { el.innerHTML = ""; return; }
    const s = p.stats;
    el.innerHTML = `
      <div class="them__head wrap">
        <h2 class="display them__name"><span class="handle__at">@</span>${esc(p.username)}</h2>
        <p class="bio ${p.bio ? "" : "bio--empty"}">${p.bio ? esc(p.bio) : "No bio yet."}</p>
        <div class="stats stats--small">
          <div class="stat"><span class="stat__n display">${s.trips}</span><span class="k">Trips logged</span></div>
          <div class="stat"><span class="stat__n display">${s.cities}</span><span class="k">Cities</span></div>
          <div class="stat"><span class="stat__row"><span class="stat__n display">${s.avg_rating == null ? "–" : s.avg_rating.toFixed(1)}</span><span class="stat__unit">★</span></span><span class="k">Average rating</span></div>
        </div>
      </div>
      <div class="list wrap" data-list="them"></div>`;
    renderList(el.querySelector("[data-list=them]"), p.trips, false, "No trips logged yet.");
    if (D && D.motion()) D.gsap.from(el.children, { opacity: 0, y: 24, duration: 0.8, ease: "power3.out", stagger: 0.08 });
  }

  /* ------------------------------------------------------------ cursor-following poster preview */
  const preview = $(".preview"), previewIn = $(".preview__in");
  const pv = { x: 0, y: 0, rot: 0, s: { x: 0, v: 0 }, on: false, city: null };
  let unsubFrame = null;
  function setPreview(row) {
    const id = row ? row.dataset.city : null;
    pv.on = !!row;
    if (!row || id === pv.city) return;
    pv.city = id;
    const t = (cache.allTrips || []).find((x) => x.city.id === id);
    if (!t) return;
    const card = document.createElement("div");
    card.className = "preview__card poster";
    card.innerHTML = poster(t.city, { uid: "pv" + t.id, label: starsText(t.rating) });
    previewIn.appendChild(card);
    if (D && D.motion()) {
      D.gsap.fromTo(card, { clipPath: "inset(100% 0 0 0)" }, { clipPath: "inset(0% 0 0 0)", duration: 0.6, ease: "expo.out" });
      D.gsap.fromTo(card.firstElementChild, { scale: 1.3 }, { scale: 1, duration: 0.9, ease: "expo.out" });
    }
    while (previewIn.children.length > 3) previewIn.firstElementChild.remove();
  }
  root.addEventListener("pointerover", (e) => {
    if (!D || !D.fine || D.reduced) return;
    setPreview(e.target.closest(".row"));
  });
  root.addEventListener("pointerleave", () => setPreview(null));
  onRuntime((rt) => {
    D = rt;
    if (!D.fine) return;
    unsubFrame = D.onFrame((dt) => {
      const m = D.mouse;
      D.spring(pv.s, pv.on && !D.reduced ? 1 : 0, 220, 20, dt);
      if (pv.s.x < 0.002 && !pv.on) { preview.style.opacity = "0"; return; }
      pv.x = D.damp(pv.x, m.x, 9, dt); pv.y = D.damp(pv.y, m.y, 9, dt);
      pv.rot = D.damp(pv.rot, D.clamp(m.vx / 90, -12, 12), 6, dt);
      preview.style.opacity = "1";
      preview.style.transform = `translate3d(${pv.x + 28}px, ${pv.y - 150}px, 0) rotate(${pv.rot}deg) scale(${Math.max(0, pv.s.x)})`;
    });
  });

  /* ------------------------------------------------------------ events */
  root.addEventListener("click", (e) => {
    const t = e.target.closest("[data-act],[data-tab],[data-user],[data-star]");
    if (!t) return;
    if (t.dataset.tab) return setTab(t.dataset.tab);
    if (t.dataset.star) return setRating(+t.dataset.star);
    if (t.dataset.user) {
      const id = +t.dataset.user;
      root.querySelectorAll(".people .chip").forEach((c) => c.classList.toggle("is-on", c === t));
      $(".them").classList.add("is-loading");
      return api.set("traveller", id);
    }
    const act = t.dataset.act;
    if (act === "toggle-log") toggleLog();
    else if (act === "del") askDelete(t);
    else if (act === "edit-bio" || act === "cancel-bio") {
      const f = $(".bio-form"), editing = act === "edit-bio";
      f.hidden = !editing; $(".bio").hidden = editing; $("[data-act=edit-bio]").hidden = editing;
      if (editing) f.querySelector("textarea").focus();
    }
  });
  root.addEventListener("pointerover", (e) => { const s = e.target.closest(".star"); previewRating(s ? +s.dataset.star : 0); });
  root.addEventListener("submit", (e) => {
    e.preventDefault();
    if (e.target.classList.contains("logform")) submitLog(e.target);
    else if (e.target.classList.contains("bio-form")) {
      e.target.querySelector(".btn").classList.add("is-busy");
      cache.me = null; $(".bio-box").dataset.bio = "\u0000";   // re-render the hero even if the text is unchanged
      api.trigger("bio", { bio: e.target.bio.value, nonce: Date.now() });
    }
  });
  const ro = new ResizeObserver(placePill); ro.observe(seg);
  onRuntime((rt) => rt.curtain.pageMounted());

  return {
    update(data) {
      D = window.__destiny || D;
      today = data.today || today;
      if (!same(cache.me, data.me)) {
        renderHero(data.me);
        const count = data.me.trips.length;
        seg.querySelector('[data-tab="mine"]').textContent = `My trips (${count})`;
        renderList(root.querySelector("[data-list=mine]"), data.me.trips, true, "No trips logged yet.");
        cache.me = data.me;
      }
      if (!same(cache.sug, data.suggestions)) { renderSuggest(data.suggestions); cache.sug = data.suggestions; }
      if (!same(cities, data.cities)) { cities = data.cities || []; renderLog(); }
      if (!same(cache.others, data.others) || cache.pick !== data.traveller_id) {
        renderPeople(data.others || [], data.traveller_id);
        cache.others = data.others; cache.pick = data.traveller_id;
      }
      if (!same(cache.them, data.traveller)) { renderThem(data.traveller); cache.them = data.traveller; }
      $(".them").classList.remove("is-loading");
      cache.allTrips = [...(data.me.trips || []), ...((data.traveller && data.traveller.trips) || [])];
      handleFlash(data.flash);
      requestAnimationFrame(placePill);
    },
    destroy() { ro.disconnect(); if (unsubFrame) unsubFrame(); },
  };
});