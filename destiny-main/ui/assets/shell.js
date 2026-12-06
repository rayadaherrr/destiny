/* ==========================================================================
   Shell: fixed navigation, live Lisbon clock, page transitions, mobile menu.
   Python hears only `navigate` and `logout`.
   ========================================================================== */
export default defineComponent((root, api) => {
  root.innerHTML = `
    <nav class="nav" aria-label="Main">
      <button class="brand" data-magnetic="0.25" data-go="profile" aria-label="Destiny home">
        <span class="brand__word">Destiny</span><sup>®</sup>
      </button>
      <div class="links" role="list"></div>
      <div class="meta">
        <span class="k k--inv clock" aria-label="Time in Lisbon"></span>
        <span class="k k--inv user"></span>
        <button class="navlink" data-magnetic="0.3" data-act="logout">${rollText("Log out")}</button>
      </div>
      <button class="menu-btn" data-act="menu" aria-expanded="false" aria-controls="d-menu">
        <span class="menu-btn__t">${rollText("Menu")}</span><span class="menu-btn__icon"><i></i><i></i></span>
      </button>
    </nav>
    <div class="overlay" id="d-menu" aria-hidden="true">
      <div class="overlay__links"></div>
      <div class="overlay__foot k">
        <span class="user"></span>
        <button class="navlink navlink--light" data-act="logout">Log out</button>
      </div>
    </div>`;

  const linksEl = root.querySelector(".links");
  const overLinks = root.querySelector(".overlay__links");
  const overlay = root.querySelector(".overlay");
  const menuBtn = root.querySelector(".menu-btn");
  const clock = root.querySelector(".clock");
  let state = { page: null, pages: [] };
  let pendingNav = null;
  let menuOpen = false;

  const fmt = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Lisbon", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  const tick = () => { clock.textContent = "Lisbon, PT — " + fmt.format(new Date()); };
  tick();
  const timer = setInterval(tick, 1000);

  function renderLinks() {
    linksEl.innerHTML = state.pages.map((p, i) => `
      <button class="navlink ${p.id === state.page ? "is-on" : ""}" role="listitem" data-go="${esc(p.id)}" data-magnetic="0.3"
        aria-current="${p.id === state.page ? "page" : "false"}">
        <span class="navlink__i">${pad2(i + 1)}</span>${rollText(p.title)}
      </button>`).join("");
    overLinks.innerHTML = state.pages.map((p, i) => `
      <button class="bigline ${p.id === state.page ? "is-on" : ""}" data-go="${esc(p.id)}">
        <span class="k">${pad2(i + 1)}</span><span class="bigline__t">${esc(p.title)}</span>
      </button>`).join("");
  }

  function setMenu(open) {
    menuOpen = open;
    root.classList.toggle("menu-open", open);
    menuBtn.setAttribute("aria-expanded", String(open));
    overlay.setAttribute("aria-hidden", String(!open));
    const D = window.__destiny;
    if (D && D.lenis) open ? D.lenis.stop() : D.lenis.start();
    if (D && D.motion() && open) {
      D.gsap.fromTo(overLinks.querySelectorAll(".bigline__t"), { yPercent: 110 }, { yPercent: 0, duration: 0.9, ease: "expo.out", stagger: 0.07, delay: 0.15 });
    }
  }

  function go(id) {
    if (menuOpen) setMenu(false);
    if (!id || id === state.page || pendingNav) return;
    const page = state.pages.find((p) => p.id === id);
    pendingNav = id;
    const D = window.__destiny;
    // Cover first, then tell Python: the new page renders behind the curtain.
    if (D) D.curtain.cover(page ? page.title : "").then(() => api.trigger("navigate", id));
    else api.trigger("navigate", id);
  }

  root.addEventListener("click", (e) => {
    const t = e.target.closest("[data-go],[data-act]");
    if (!t) return;
    if (t.dataset.go) return go(t.dataset.go);
    if (t.dataset.act === "menu") return setMenu(!menuOpen);
    if (t.dataset.act === "logout") {
      if (menuOpen) setMenu(false);
      const D = window.__destiny;
      if (D) D.curtain.cover("See you").then(() => api.trigger("logout", true));
      else api.trigger("logout", true);
    }
  });
  const onKey = (e) => { if (e.key === "Escape" && menuOpen) setMenu(false); };

  // The nav steps out of the way while you scroll down and comes back when you scroll up.
  const nav = root.querySelector(".nav");
  let lastY = 0, hidden = false, unsub = null;
  onRuntime((D) => {
    unsub = D.onFrame(() => {
      const el = D.scroller(); if (!el) return;
      const y = el.scrollTop, dy = y - lastY;
      if (Math.abs(dy) > 4) {
        const hide = dy > 0 && y > 160 && !menuOpen;
        if (hide !== hidden) { hidden = hide; nav.classList.toggle("is-hidden", hide); }
        lastY = y;
      }
    });
  });
  window.addEventListener("keydown", onKey);

  return {
    update(data) {
      const changedPage = state.page !== null && data.page !== state.page;
      const changed = !same(state.pages, data.pages) || data.page !== state.page;
      state = { page: data.page, pages: data.pages || [] };
      root.querySelectorAll(".user").forEach((el) => (el.textContent = "@" + (data.username || "")));
      if (changed) renderLinks();
      if (changedPage || (pendingNav && pendingNav === data.page)) {
        pendingNav = null;
        onRuntime((D) => {
          // Give the new page a moment to mount behind the curtain, then lift it.
          requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(() => D.curtain.reveal(), 220)));
        });
      }
    },
    destroy() {
      clearInterval(timer);
      if (unsub) unsub();
      window.removeEventListener("keydown", onKey);
      const D = window.__destiny;
      if (D && D.lenis) D.lenis.start();
    },
  };
});
