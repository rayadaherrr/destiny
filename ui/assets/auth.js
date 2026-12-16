/* ==========================================================================
   Auth: editorial hero + log in / create account.
   Python hears one trigger, `submit` = {mode, username, password, nonce}.
   ========================================================================== */
export default defineComponent((root, api) => {
  let mode = "login";
  let busyNonce = null;
  let lastError = null;
  let cities = [];

  root.innerHTML = `
    <section class="hero">
      <div class="atlas" aria-hidden="true">
        <svg class="atlas__svg" viewBox="0 0 1000 820" preserveAspectRatio="xMidYMid slice">
          <g class="layer layer--land" data-depth="0.12"></g>
          <g class="layer layer--lines" data-depth="0.28"></g>
          <g class="layer layer--dots" data-depth="0.45"></g>
        </svg>
      </div>
      <header class="top wrap">
        <span class="k k--ink">Destiny<sup>®</sup></span>
        <span class="k" data-reveal="up" data-delay="0.5">Travel journal &amp; trip finder</span>
        <span class="k top__right" data-reveal="up" data-delay="0.6">[ 30 cities · Est. Lisbon ]</span>
      </header>
      <div class="grid wrap">
        <h1 class="display headline" data-reveal="lines">
          Log the places<br>that <em>made</em> you.<br>Find the <em>next</em> one.
        </h1>
        <div class="panel" data-reveal="up" data-delay="0.35">
          <div class="seg" role="tablist">
            <span class="seg__pill"></span>
            <button role="tab" data-mode="login" class="is-on" aria-selected="true">Log in</button>
            <button role="tab" data-mode="signup" aria-selected="false">Create account</button>
          </div>
          <form class="form" autocomplete="on" novalidate>
            <label class="field">
              <input class="field__input" name="username" autocomplete="username" placeholder=" " required>
              <span class="field__label" data-l-login="Username" data-l-signup="Choose a username">Username</span>
            </label>
            <label class="field">
              <input class="field__input" name="password" type="password" autocomplete="current-password" placeholder=" " required>
              <span class="field__label" data-l-login="Password" data-l-signup="Choose a password (6+ characters)">Password</span>
            </label>
            <div class="msg" aria-live="polite"></div>
            <div class="actions">
              ${btn("Log in", 'type="submit"', "submit")}
              <span class="k actions__note">Your password is stored as a salted hash.</span>
            </div>
            <p class="k privacy-note">Destiny stores your username, a salted hash of your password and the trips you log. Other travellers see your trips and reviews, not what you spent. What you type in the trip finder is sent to Google Gemini, an AI system.</p>
          </form>
        </div>
      </div>
      <footer class="bottom wrap">
        <span class="k">Capstone · NOVA IMS</span>
        <span class="k scrollhint">Rate the trips you took — ★ to ★★★★★</span>
      </footer>
    </section>`;

  const form = root.querySelector("form");
  const msg = root.querySelector(".msg");
  const submit = root.querySelector(".submit");
  const seg = root.querySelector(".seg");
  const pill = root.querySelector(".seg__pill");

  function placePill() {
    const on = seg.querySelector("button.is-on");
    if (!on) return;
    pill.style.width = on.offsetWidth + "px";
    pill.style.transform = `translateX(${on.offsetLeft}px)`;
  }
  function setMode(next) {
    mode = next;
    seg.querySelectorAll("button").forEach((b) => { const on = b.dataset.mode === mode; b.classList.toggle("is-on", on); b.setAttribute("aria-selected", String(on)); });
    root.querySelectorAll(".field__label").forEach((l) => (l.textContent = l.dataset["l" + (mode === "login" ? "Login" : "Signup")]));
    form.password.autocomplete = mode === "login" ? "current-password" : "new-password";
    const label = mode === "login" ? "Log in" : "Create account";
    submit.querySelector(".btn__in").innerHTML = `${rollText(label)}<span class="btn__arrow">→</span>`;
    msg.innerHTML = "";
    placePill();
  }
  seg.addEventListener("click", (e) => { const b = e.target.closest("[data-mode]"); if (b) setMode(b.dataset.mode); });
  root.querySelectorAll(".field__input").forEach((inp) => {
    const sync = () => inp.closest(".field").classList.toggle("is-filled", !!inp.value);
    inp.addEventListener("input", sync); sync();
  });

  function showError(text) {
    msg.innerHTML = `<div class="flash flash--warn"><span class="k">Hmm</span><span>${esc(text)}</span></div>`;
    const f = msg.firstElementChild;
    f.classList.remove("shake"); void f.offsetWidth; f.classList.add("shake");
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    if (busyNonce) return;
    const username = form.username.value, password = form.password.value;
    if (!username.trim() || !password) return showError("Fill in both fields.");
    busyNonce = String(Date.now());
    submit.classList.add("is-busy");
    const payload = { mode, username, password, nonce: busyNonce };
    const D = window.__destiny;
    // Cover the page while Python checks; an error lifts the curtain again.
    if (D) D.curtain.cover(mode === "login" ? "Welcome back" : "Welcome").then(() => api.trigger("submit", payload));
    else api.trigger("submit", payload);
  });

  function drawAtlas() {
    const A = window.__destinyAtlas;
    if (!A || !cities.length || root.querySelector(".layer--land path")) return;
    root.querySelector(".layer--land").innerHTML = `<path d="${A.land}"/>`;
    const pts = cities.map((c) => ({ ...c, p: projectLL(c.lon, c.lat) })).filter((c) => c.p);
    // Each city links to its two nearest neighbours: a "constellation" of everywhere you could go.
    const seen = new Set(); let lines = "";
    pts.forEach((a) => {
      pts.filter((b) => b !== a).map((b) => [b, Math.hypot(a.p[0] - b.p[0], a.p[1] - b.p[1])])
        .sort((x, y) => x[1] - y[1]).slice(0, 2).forEach(([b]) => {
          const key = [a.id, b.id].sort().join("|");
          if (seen.has(key)) return; seen.add(key);
          lines += `<line x1="${a.p[0].toFixed(1)}" y1="${a.p[1].toFixed(1)}" x2="${b.p[0].toFixed(1)}" y2="${b.p[1].toFixed(1)}"/>`;
        });
    });
    root.querySelector(".layer--lines").innerHTML = lines;
    root.querySelector(".layer--dots").innerHTML = pts.map((c, i) =>
      `<g class="dot" style="--i:${i}"><circle cx="${c.p[0].toFixed(1)}" cy="${c.p[1].toFixed(1)}" r="${c.id === "lisbon" ? 6 : 3.2}" class="${c.id === "lisbon" ? "home" : ""}"/>` +
      (i % 3 === 0 || c.id === "lisbon" ? `<text x="${(c.p[0] + 9).toFixed(1)}" y="${(c.p[1] + 3).toFixed(1)}">${esc(c.name)}</text>` : "") + `</g>`).join("");
    const D = window.__destiny;
    if (D && D.motion()) {
      D.intro.then(() => {
        D.gsap.from(root.querySelectorAll(".layer--lines line"), { opacity: 0, duration: 1.4, stagger: 0.015, ease: "power2.out" });
        D.gsap.from(root.querySelectorAll(".dot"), { scale: 0, transformOrigin: "center", duration: 0.9, stagger: 0.02, ease: "back.out(3)" });
      });
    }
  }

  let ro = new ResizeObserver(placePill);
  ro.observe(seg);
  onRuntime((D) => { drawAtlas(); D.curtain.pageMounted(); });

  return {
    update(data) {
      if (!same(cities, data.cities)) { cities = data.cities || []; drawAtlas(); }
      // Python answered our submit: show the error (a success unmounts this component).
      if (data.error && data.nonce && data.nonce !== lastError) {
        lastError = data.nonce;
        busyNonce = null;
        submit.classList.remove("is-busy");
        const D = window.__destiny;
        (D ? D.curtain.reveal() : Promise.resolve()).then(() => showError(data.error));
        form.password.value = ""; form.password.dispatchEvent(new Event("input"));
      }
      requestAnimationFrame(placePill);
    },
    destroy() { ro.disconnect(); },
  };
});
