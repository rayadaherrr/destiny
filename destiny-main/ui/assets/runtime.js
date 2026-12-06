/* ==========================================================================
   Destiny motion runtime
   Loaded once per browser page (the "runtime" component). Every other
   component talks to it through window.__destiny.

   - One requestAnimationFrame loop drives the cursor, magnetic buttons,
     elastic tilt cards and mouse parallax with spring physics.
   - GSAP + ScrollTrigger + SplitText handle reveals, Lenis handles smooth
     scrolling on Streamlit's own scroll container (section[data-testid=stMain]).
   - Nothing here talks to Python: hover, cursor and scroll never cause a rerun.
   ========================================================================== */
(function () {
  if (window.__destiny) return;

  const gsap = window.gsap;
  const ST = window.ScrollTrigger;
  const Split = window.SplitText;
  const LenisCtor = window.Lenis;
  if (gsap && ST) gsap.registerPlugin(ST);
  if (gsap && Split) gsap.registerPlugin(Split);

  const doc = document.documentElement;
  const mqReduce = matchMedia("(prefers-reduced-motion: reduce)");
  const mqFine = matchMedia("(hover: hover) and (pointer: fine)");

  const D = {
    gsap, ST, Split,
    reduced: mqReduce.matches,
    fine: mqFine.matches,
    lenis: null,
    mouse: { x: innerWidth / 2, y: innerHeight / 2, vx: 0, vy: 0, speed: 0, nx: 0, ny: 0, inside: false, down: false },
  };
  D.motion = () => !D.reduced && !!gsap;

  /* ---------------------------------------------------------------- fonts */
  if (!document.getElementById("d-fonts")) {
    const pre = document.createElement("link");
    pre.rel = "preconnect"; pre.href = "https://fonts.gstatic.com"; pre.crossOrigin = "";
    const link = document.createElement("link");
    link.id = "d-fonts"; link.rel = "stylesheet";
    link.href = "https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1" +
      "&family=Inter+Tight:wght@300..700&family=JetBrains+Mono:wght@400;500&display=swap";
    document.head.append(pre, link);
  }
  const fontsReady = Promise.race([
    document.fonts ? document.fonts.ready : Promise.resolve(),
    new Promise((r) => setTimeout(r, 2500)),
  ]);

  /* ---------------------------------------------------------------- tiny event bus */
  const bus = new EventTarget();
  D.on = (name, fn) => { bus.addEventListener(name, fn); return () => bus.removeEventListener(name, fn); };
  D.emit = (name, detail) => bus.dispatchEvent(new CustomEvent(name, { detail }));

  /* ---------------------------------------------------------------- frame loop */
  const frameFns = new Set();
  D.onFrame = (fn) => { frameFns.add(fn); return () => frameFns.delete(fn); };
  let raf = 0, last = performance.now();
  function loop(now) {
    const dt = Math.min(0.05, (now - last) / 1000) || 0.016;
    last = now;
    stepMouse(dt);
    stepCursor(dt);
    stepMagnetic(dt);
    stepTilt(dt);
    stepDepth(dt);
    frameFns.forEach((fn) => fn(dt, now));
    raf = requestAnimationFrame(loop);
  }
  function startLoop() { if (!raf) { last = performance.now(); raf = requestAnimationFrame(loop); } }
  function stopLoop() { cancelAnimationFrame(raf); raf = 0; }

  // Damped spring, integrated in small fixed steps so it is stable at any frame rate.
  function spring(s, target, k, c, dt) {
    let t = dt;
    while (t > 0) {
      const h = Math.min(t, 1 / 120);
      const a = (target - s.x) * k - s.v * c;
      s.v += a * h; s.x += s.v * h; t -= h;
    }
  }
  const sp = (x = 0) => ({ x, v: 0 });
  const damp = (a, b, lambda, dt) => a + (b - a) * (1 - Math.exp(-lambda * dt));
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  D.spring = spring; D.sp = sp; D.damp = damp; D.clamp = clamp;

  /* ---------------------------------------------------------------- pointer */
  const m = D.mouse;
  let rawX = m.x, rawY = m.y, prevX = m.x, prevY = m.y;
  function onMove(e) {
    if (e.pointerType && e.pointerType !== "mouse" && e.pointerType !== "pen") return;
    rawX = e.clientX; rawY = e.clientY;
    if (!m.inside) { m.inside = true; m.x = prevX = rawX; m.y = prevY = rawY; }
  }
  function stepMouse(dt) {
    m.x = rawX; m.y = rawY;
    const vx = (m.x - prevX) / dt, vy = (m.y - prevY) / dt;
    m.vx = damp(m.vx, vx, 18, dt); m.vy = damp(m.vy, vy, 18, dt);
    m.speed = Math.hypot(m.vx, m.vy);
    prevX = m.x; prevY = m.y;
    m.nx = damp(m.nx, (m.x / innerWidth) * 2 - 1, 4, dt);
    m.ny = damp(m.ny, (m.y / innerHeight) * 2 - 1, 4, dt);
  }

  /* ---------------------------------------------------------------- hover targets (one delegated listener) */
  const INTERACTIVE = "a,button,[role=button],select,summary,[data-magnetic],[data-cursor],[data-cursor-label]";
  const TEXTY = "textarea,input:not([type]),input[type=text],input[type=password],input[type=search],input[type=number],input[type=email],[contenteditable=true]";
  let hover = { magnetic: null, tilt: null, cursor: null };

  function pathTargets(e) {
    const out = { magnetic: null, tilt: null, cursor: null };
    const path = e.composedPath ? e.composedPath() : [e.target];
    for (const n of path) {
      if (!(n instanceof Element)) continue;
      if (!out.magnetic && n.hasAttribute("data-magnetic")) out.magnetic = n;
      if (!out.tilt && n.hasAttribute("data-tilt")) out.tilt = n;
      if (!out.cursor && (n.matches(TEXTY) || n.matches(INTERACTIVE))) out.cursor = n;
      if (n.matches("[data-cursor-zone]")) { out.cursor = out.cursor || n; }
    }
    return out;
  }
  function onOver(e) {
    if (e.pointerType && e.pointerType !== "mouse" && e.pointerType !== "pen") return;
    const next = pathTargets(e);
    if (next.magnetic !== hover.magnetic) { if (hover.magnetic) leaveMagnetic(hover.magnetic); if (next.magnetic) enterMagnetic(next.magnetic); }
    if (next.tilt !== hover.tilt) { if (hover.tilt) leaveTilt(hover.tilt); if (next.tilt) enterTilt(next.tilt); }
    if (next.cursor !== hover.cursor) setCursorTarget(next.cursor);
    hover = next;
  }
  function onLeaveWindow() {
    m.inside = false;
    if (hover.magnetic) leaveMagnetic(hover.magnetic);
    if (hover.tilt) leaveTilt(hover.tilt);
    setCursorTarget(null);
    hover = { magnetic: null, tilt: null, cursor: null };
  }
  const onDown = () => { m.down = true; };
  const onUp = () => { m.down = false; };

  /* ---------------------------------------------------------------- custom cursor */
  let cur = null;
  const C = {
    size: sp(34), h: sp(34), radius: sp(17), badge: sp(0), scale: sp(1), dot: sp(1),
    rx: 0, ry: 0, dx: 0, dy: 0, angle: 0, stretch: 0, label: "", mode: "default", target: null,
  };
  function buildCursor() {
    if (cur) return;
    cur = document.createElement("div");
    cur.className = "d-cursor";
    cur.setAttribute("aria-hidden", "true");
    // Ring + dot blend with the page (difference); the label badge is a normal solid disc on top.
    cur.innerHTML = '<div class="d-cursor__ring"></div><div class="d-cursor__dot"></div><div class="d-cursor__badge"><span class="d-cursor__label"></span></div>';
    document.body.appendChild(cur);
    C.ringEl = cur.children[0]; C.dotEl = cur.children[1]; C.badgeEl = cur.children[2]; C.labelEl = C.badgeEl.firstChild;
    C.rx = C.dx = m.x; C.ry = C.dy = m.y;
  }
  function setCursorTarget(el) {
    C.target = el;
    let mode = "default", label = "";
    if (el) {
      if (el.matches(TEXTY)) mode = "text";
      else {
        label = el.getAttribute("data-cursor-label") || "";
        const explicit = el.getAttribute("data-cursor");
        mode = explicit === "hide" ? "hide" : label ? "label" : "link";
      }
      if (el.disabled) mode = "default";
    }
    C.mode = mode;
    if (C.labelEl && label !== C.label) { C.label = label; C.labelEl.textContent = label; }
  }
  function stepCursor(dt) {
    if (!cur) return;
    const on = m.inside && cursorEnabled;
    cur.style.opacity = on && C.mode !== "hide" ? "1" : "0";
    // Trailing: the dot is almost locked to the pointer, the ring follows with a delay.
    C.dx = damp(C.dx, m.x, 40, dt); C.dy = damp(C.dy, m.y, 40, dt);
    C.rx = damp(C.rx, m.x, 11, dt); C.ry = damp(C.ry, m.y, 11, dt);
    const M = C.mode;
    // link: hollow ring grows; label: solid badge with a word; text: ring becomes a caret.
    const tSize = M === "label" ? 18 : M === "link" ? 64 : M === "text" ? 2 : 34;
    const tH = M === "label" ? 18 : M === "link" ? 64 : M === "text" ? 28 : 34;
    spring(C.size, tSize, 260, 22, dt);
    spring(C.h, tH, 260, 22, dt);
    spring(C.radius, M === "text" ? 1 : tH / 2, 260, 22, dt);
    spring(C.badge, M === "label" ? 1 : 0, 240, 20, dt);
    spring(C.scale, m.down ? 0.8 : 1, 420, 20, dt);
    spring(C.dot, M === "default" ? 1 : 0, 300, 26, dt);
    // Velocity stretch along the direction of travel (less when the ring is big).
    const s = M === "default" ? clamp(m.speed / 2600, 0, 0.45) : M === "link" ? clamp(m.speed / 6000, 0, 0.18) : 0;
    C.stretch = damp(C.stretch, s, 14, dt);
    if (m.speed > 40) C.angle = Math.atan2(m.vy, m.vx) * 180 / Math.PI;
    const w = Math.max(1.5, C.size.x), h = Math.max(1.5, C.h.x);
    C.ringEl.style.width = w + "px";
    C.ringEl.style.height = h + "px";
    C.ringEl.style.borderRadius = Math.max(1, C.radius.x) + "px";
    C.ringEl.style.background = M === "text" ? "currentColor" : "transparent";
    C.ringEl.style.opacity = M === "label" ? clamp(1 - C.badge.x, 0, 1) : 1;
    C.ringEl.style.transform =
      `translate3d(${C.rx - w / 2}px, ${C.ry - h / 2}px, 0) rotate(${C.angle}deg) scale(${(1 + C.stretch) * C.scale.x}, ${(1 - C.stretch * 0.6) * C.scale.x}) rotate(${-C.angle}deg)`;
    const b = Math.max(0, C.badge.x);
    C.badgeEl.style.transform = `translate3d(${C.rx - 44}px, ${C.ry - 44}px, 0) scale(${b * C.scale.x})`;
    C.labelEl.style.opacity = clamp(b * 1.4 - 0.4, 0, 1);
    const d = clamp(C.dot.x, 0, 1.2) * 6;
    C.dotEl.style.transform = `translate3d(${C.dx - d / 2}px, ${C.dy - d / 2}px, 0)`;
    C.dotEl.style.width = C.dotEl.style.height = d + "px";
  }
  let cursorEnabled = false;
  function enableCursor(on) {
    cursorEnabled = on && D.fine;
    doc.classList.toggle("d-cursor-on", cursorEnabled);
    if (cursorEnabled) buildCursor();
    else if (cur) cur.style.opacity = "0";
  }
  D.cursor = { state: () => ({ mode: C.mode, size: C.size.x, target: C.target && C.target.tagName, enabled: cursorEnabled }), enable: enableCursor, refresh: () => setCursorTarget(C.target && C.target.isConnected ? C.target : null) };

  /* ---------------------------------------------------------------- magnetic */
  const magnets = new Map(); // el -> {x, y, ix, iy, active}
  function enterMagnetic(el) {
    if (!interactiveMotion()) return;
    let s = magnets.get(el);
    if (!s) { s = { x: sp(), y: sp(), active: false, inner: el.querySelector("[data-magnetic-inner]") }; magnets.set(el, s); }
    s.active = true;
  }
  function leaveMagnetic(el) { const s = magnets.get(el); if (s) s.active = false; }
  function stepMagnetic(dt) {
    magnets.forEach((s, el) => {
      if (!el.isConnected) { magnets.delete(el); return; }
      let tx = 0, ty = 0;
      if (s.active) {
        const r = el.getBoundingClientRect();
        const cx = r.left + r.width / 2 - s.x.x, cy = r.top + r.height / 2 - s.y.x;
        const k = parseFloat(el.getAttribute("data-magnetic")) || 0.3;
        // Wide buttons would travel too far: cap the pull at a fraction of the element's short side.
        const cap = Math.max(10, Math.min(r.width, r.height) * 0.45);
        tx = clamp((m.x - cx) * k, -cap, cap); ty = clamp((m.y - cy) * k, -cap, cap);
      }
      spring(s.x, tx, 170, 14, dt); spring(s.y, ty, 170, 14, dt);
      el.style.translate = `${s.x.x.toFixed(2)}px ${s.y.x.toFixed(2)}px`;
      if (s.inner) s.inner.style.translate = `${(s.x.x * 0.45).toFixed(2)}px ${(s.y.x * 0.45).toFixed(2)}px`;
      if (!s.active && Math.abs(s.x.x) < 0.05 && Math.abs(s.y.x) < 0.05 && Math.abs(s.x.v) < 0.05) {
        el.style.translate = ""; if (s.inner) s.inner.style.translate = ""; magnets.delete(el);
      }
    });
  }

  /* ---------------------------------------------------------------- elastic tilt */
  const tilts = new Map();
  function enterTilt(el) {
    if (!interactiveMotion()) return;
    let s = tilts.get(el);
    if (!s) { s = { rx: sp(), ry: sp(), sk: sp(), sc: sp(1), mx: 0.5, my: 0.5, active: false }; tilts.set(el, s); }
    s.active = true;
    el.classList.add("is-hover");
  }
  function leaveTilt(el) { const s = tilts.get(el); if (s) s.active = false; el.classList.remove("is-hover"); }
  function stepTilt(dt) {
    tilts.forEach((s, el) => {
      if (!el.isConnected) { tilts.delete(el); return; }
      const max = parseFloat(el.getAttribute("data-tilt")) || 6;
      let rx = 0, ry = 0, sk = 0, sc = 1;
      if (s.active) {
        const r = el.getBoundingClientRect();
        const px = clamp((m.x - r.left) / r.width, 0, 1), py = clamp((m.y - r.top) / r.height, 0, 1);
        s.mx = damp(s.mx, px, 10, dt); s.my = damp(s.my, py, 10, dt);
        rx = -(py - 0.5) * 2 * max; ry = (px - 0.5) * 2 * max;
        sk = clamp(m.vx / 900, -1, 1) * (max * 0.45);   // stretch with pointer velocity -> "jelly"
        sc = 1 + max * 0.0025;
      } else { s.mx = damp(s.mx, 0.5, 6, dt); s.my = damp(s.my, 0.5, 6, dt); }
      // Under-damped springs: they overshoot a little and wobble back into place.
      spring(s.rx, rx, 150, 9, dt); spring(s.ry, ry, 150, 9, dt);
      spring(s.sk, sk, 120, 8, dt); spring(s.sc, sc, 200, 12, dt);
      el.style.transform = `perspective(900px) rotateX(${s.rx.x.toFixed(3)}deg) rotateY(${s.ry.x.toFixed(3)}deg) skewX(${s.sk.x.toFixed(3)}deg) scale(${s.sc.x.toFixed(4)})`;
      el.style.setProperty("--mx", s.mx.toFixed(3));
      el.style.setProperty("--my", s.my.toFixed(3));
      const still = !s.active && Math.abs(s.rx.x) + Math.abs(s.ry.x) + Math.abs(s.sk.x) + Math.abs(s.sc.x - 1) < 0.01 &&
        Math.abs(s.rx.v) + Math.abs(s.ry.v) < 0.05;
      if (still) { el.style.transform = ""; tilts.delete(el); }
    });
  }

  /* ---------------------------------------------------------------- mouse parallax layers */
  const depths = new Map(); // el -> {x, y, visible}
  const io = "IntersectionObserver" in window
    ? new IntersectionObserver((entries) => entries.forEach((en) => { const s = depths.get(en.target); if (s) s.visible = en.isIntersecting; }))
    : null;
  function addDepth(el) {
    if (depths.has(el)) return;
    depths.set(el, { x: 0, y: 0, visible: !io });
    if (io) io.observe(el);
  }
  function stepDepth(dt) {
    if (!depths.size) return;
    const on = interactiveMotion() && m.inside;
    depths.forEach((s, el) => {
      if (!el.isConnected) { depths.delete(el); if (io) io.unobserve(el); return; }
      if (!s.visible) return;
      const d = parseFloat(el.getAttribute("data-depth")) || 0.2;
      const tx = on ? m.nx * d * 60 : 0, ty = on ? m.ny * d * 40 : 0;
      s.x = damp(s.x, tx, 5, dt); s.y = damp(s.y, ty, 5, dt);
      el.style.translate = `${s.x.toFixed(2)}px ${s.y.toFixed(2)}px`;
    });
  }
  const interactiveMotion = () => D.fine && !D.reduced;

  /* ---------------------------------------------------------------- Lenis smooth scroll on Streamlit's scroller */
  let scroller = null;
  D.scroller = () => document.querySelector('section[data-testid="stMain"]') || document.scrollingElement;
  function ensureScroll() {
    const el = D.scroller();
    if (el === scroller && (!D.lenis || el.isConnected)) return;
    if (D.lenis) { D.lenis.destroy(); D.lenis = null; }
    scroller = el;
    if (ST) ST.defaults({ scroller: el });
    if (!LenisCtor || D.reduced || !el || el === document.scrollingElement) return;
    D.lenis = new LenisCtor({
      wrapper: el, content: el.firstElementChild || el,
      lerp: 0.095, smoothWheel: true, wheelMultiplier: 1, touchMultiplier: 1, autoRaf: false,
      prevent: (node) => node && node.closest && !!node.closest("[data-lenis-prevent]"),
    });
    if (ST) D.lenis.on("scroll", ST.update);
  }
  if (gsap) {
    gsap.ticker.add((t) => { if (D.lenis) D.lenis.raf(t * 1000); });
    gsap.ticker.lagSmoothing(500, 33);
  }
  D.scrollTo = (target, opts = {}) => {
    ensureScroll();
    if (D.lenis) D.lenis.scrollTo(target, { duration: 1.2, ...opts });
    else if (typeof target === "number") scroller.scrollTo({ top: target, behavior: opts.immediate || D.reduced ? "auto" : "smooth" });
    else if (target && target.scrollIntoView) target.scrollIntoView({ behavior: D.reduced ? "auto" : "smooth" });
  };

  /* ---------------------------------------------------------------- reveals */
  const roots = new Map(); // component root -> {anims: [], splits: []}
  let refreshTimer = 0;
  D.refresh = () => { clearTimeout(refreshTimer); refreshTimer = setTimeout(() => { ensureScroll(); if (ST) ST.refresh(); if (D.lenis) D.lenis.resize(); }, 120); };

  let introResolve;
  D.intro = new Promise((r) => (introResolve = r));
  D.ready = fontsReady;

  function revealAll(root) {
    root.querySelectorAll("[data-reveal]").forEach((el) => { el.style.opacity = ""; el.style.visibility = "visible"; el.setAttribute("data-revealed", ""); });
    root.querySelectorAll("[data-count]").forEach((el) => { el.textContent = formatCount(el, parseFloat(el.getAttribute("data-count"))); });
  }
  function formatCount(el, v) {
    const dec = parseInt(el.getAttribute("data-decimals") || "0", 10);
    return (el.getAttribute("data-prefix") || "") + v.toLocaleString("en-GB", { minimumFractionDigits: dec, maximumFractionDigits: dec }) + (el.getAttribute("data-suffix") || "");
  }
  function trig(el, start) { return { trigger: el, start: start || "top 90%", once: true }; }

  function setupReveals(root, reg) {
    if (!D.motion() || !ST) { revealAll(root); return; }
    root.querySelectorAll("[data-reveal]:not([data-revealed])").forEach((el) => {
      el.setAttribute("data-revealed", "");
      const kind = el.getAttribute("data-reveal");
      const delay = parseFloat(el.getAttribute("data-delay") || "0");
      const start = el.getAttribute("data-start");
      gsap.set(el, { opacity: 1, visibility: "visible" });
      if (kind === "lines" && Split) {
        const split = Split.create(el, {
          type: "lines", mask: "lines", linesClass: "d-line", autoSplit: true,
          onSplit(self) {
            return gsap.from(self.lines, { yPercent: 115, rotate: 2.5, duration: 1.15, ease: "expo.out", stagger: 0.085, delay, scrollTrigger: trig(el, start) });
          },
        });
        reg.splits.push(split);
      } else if (kind === "chars" && Split) {
        const split = Split.create(el, { type: "chars,words", mask: "words", charsClass: "d-char" });
        reg.splits.push(split);
        reg.anims.push(gsap.from(split.chars, { yPercent: 120, duration: 1, ease: "expo.out", stagger: 0.025, delay, scrollTrigger: trig(el, start) }));
      } else if (kind === "stagger") {
        reg.anims.push(gsap.from(el.children, { y: 34, opacity: 0, duration: 0.9, ease: "power3.out", stagger: 0.07, delay, scrollTrigger: trig(el, start) }));
      } else if (kind === "clip") {
        const inner = el.querySelector("[data-reveal-inner]");
        const tl = gsap.timeline({ delay, scrollTrigger: trig(el, start) });
        tl.fromTo(el, { clipPath: "inset(100% 0% 0% 0%)" }, { clipPath: "inset(0% 0% 0% 0%)", duration: 1.25, ease: "expo.inOut" });
        if (inner) tl.fromTo(inner, { scale: 1.35 }, { scale: 1, duration: 1.6, ease: "expo.out" }, 0.1);
        reg.anims.push(tl);
      } else if (kind === "line") {
        reg.anims.push(gsap.fromTo(el, { scaleX: 0 }, { scaleX: 1, transformOrigin: "left center", duration: 1.2, ease: "expo.inOut", delay, scrollTrigger: trig(el, start) }));
      } else {
        reg.anims.push(gsap.from(el, { y: 40, opacity: 0, duration: 1, ease: "power3.out", delay, scrollTrigger: trig(el, start) }));
      }
    });
    root.querySelectorAll("[data-count]:not([data-counted])").forEach((el) => {
      el.setAttribute("data-counted", "");
      const to = parseFloat(el.getAttribute("data-count")) || 0;
      const o = { v: 0 };
      el.textContent = formatCount(el, 0);
      reg.anims.push(gsap.to(o, { v: to, duration: 1.6, ease: "expo.out", scrollTrigger: trig(el), onUpdate: () => (el.textContent = formatCount(el, o.v)) }));
    });
    root.querySelectorAll("[data-speed]:not([data-sped])").forEach((el) => {
      el.setAttribute("data-sped", "");
      const s = parseFloat(el.getAttribute("data-speed")) || 0.2;
      reg.anims.push(gsap.fromTo(el, { yPercent: s * 30 }, { yPercent: -s * 30, ease: "none", scrollTrigger: { trigger: el, start: "top bottom", end: "bottom top", scrub: true } }));
    });
  }

  /** Register a component's DOM: parallax layers, reveals, counters. Safe to call after every render. */
  D.enhance = (root) => {
    let reg = roots.get(root);
    if (!reg) {
      reg = { anims: [], splits: [], shadow: null };
      roots.set(root, reg);
      // pointerover between two elements of the same shadow tree never reaches the document
      // (the browser trims boundary events at the shadow host), so listen on the shadow root too.
      const rn = root.getRootNode();
      if (rn instanceof ShadowRoot) { rn.addEventListener("pointerover", onOver, { passive: true }); reg.shadow = rn; }
    }
    root.querySelectorAll("[data-depth]").forEach(addDepth);
    D.intro.then(() => D.ready).then(() => { if (roots.get(root) === reg) { setupReveals(root, reg); D.refresh(); } });
    D.refresh();
    D.cursor.refresh();
  };
  /** Undo everything enhance() created for this root (called from component cleanup). */
  D.release = (root) => {
    const reg = roots.get(root);
    if (!reg) return;
    reg.anims.forEach((a) => { if (a.scrollTrigger) a.scrollTrigger.kill(); a.kill(); });
    reg.splits.forEach((s) => s.revert && s.revert());
    if (reg.shadow) reg.shadow.removeEventListener("pointerover", onOver);
    roots.delete(root);
    D.refresh();
  };

  /* ---------------------------------------------------------------- page curtain + preloader */
  let curtain = null, covered = false, coverAnim = null, safety = 0;
  function buildCurtain() {
    if (curtain) return;
    curtain = document.createElement("div");
    curtain.className = "d-curtain";
    curtain.innerHTML = '<div class="d-curtain__inner"><span class="d-curtain__label"></span><span class="d-curtain__count">00</span></div>';
    document.body.appendChild(curtain);
    // GSAP owns the transform from the start (a CSS transform would be read as a pixel offset).
    if (gsap) gsap.set(curtain, { yPercent: 100, y: 0, visibility: "visible" });
    else curtain.style.visibility = "visible";
  }
  D.curtain = {
    /** Slide the curtain over the page. Resolves when the page is hidden. */
    cover(label = "") {
      buildCurtain();
      curtain.querySelector(".d-curtain__label").textContent = label;
      curtain.querySelector(".d-curtain__count").textContent = "";
      covered = true;
      clearTimeout(safety); safety = setTimeout(() => D.curtain.reveal(), 5000);
      if (!D.motion()) { curtain.style.transform = "translateY(0%)"; curtain.style.opacity = "1"; return Promise.resolve(); }
      if (coverAnim) coverAnim.kill();
      gsap.set(curtain, { opacity: 1 });
      return new Promise((res) => {
        coverAnim = gsap.timeline({ onComplete: res })
          .fromTo(curtain, { yPercent: 100 }, { yPercent: 0, duration: 0.75, ease: "expo.inOut" })
          .fromTo(curtain.querySelector(".d-curtain__label"), { yPercent: 100, opacity: 0 }, { yPercent: 0, opacity: 1, duration: 0.6, ease: "expo.out" }, 0.35);
      });
    },
    reveal() {
      if (!curtain || !covered) return Promise.resolve();
      covered = false; clearTimeout(safety);
      if (D.lenis) D.lenis.scrollTo(0, { immediate: true, force: true });
      if (!D.motion()) { curtain.style.opacity = "0"; curtain.style.transform = "translateY(-100%)"; D.refresh(); return Promise.resolve(); }
      return new Promise((res) => {
        const go = () => {
          if (coverAnim) coverAnim.kill();
          coverAnim = gsap.timeline({ onComplete: () => { D.refresh(); res(); } })
            .to(curtain.querySelector(".d-curtain__inner"), { yPercent: -40, opacity: 0, duration: 0.5, ease: "power3.in" })
            .to(curtain, { yPercent: -100, duration: 0.9, ease: "expo.inOut" }, 0.1)
            .set(curtain.querySelector(".d-curtain__inner"), { yPercent: 0, opacity: 1 });
        };
        if (coverAnim && coverAnim.isActive()) coverAnim.then(go); else go();
      });
    },
    get covered() { return covered; },
    /** Called by a page component when it mounts: lift a navigation curtain (not the preloader). */
    pageMounted() { if (covered && !D.preloading) setTimeout(() => D.curtain.reveal(), 260); },
  };

  D.preloading = false;
  function preload() {
    if (!D.motion()) { introResolve(); return; }
    buildCurtain();
    covered = true;
    D.preloading = true;
    const count = curtain.querySelector(".d-curtain__count");
    curtain.querySelector(".d-curtain__label").textContent = "Destiny";
    gsap.set(curtain, { yPercent: 0, opacity: 1 });
    const o = { v: 0 };
    const minTime = gsap.to(o, { v: 100, duration: 1.3, ease: "power2.inOut", onUpdate: () => (count.textContent = String(Math.round(o.v)).padStart(2, "0")) });
    Promise.all([fontsReady, new Promise((r) => minTime.eventCallback("onComplete", r))]).then(() => {
      D.preloading = false;
      D.curtain.reveal();
      setTimeout(introResolve, 350);   // start the page's intro while the curtain is still lifting
    });
  }

  /* ---------------------------------------------------------------- media query changes */
  function onPrefs() {
    D.reduced = mqReduce.matches; D.fine = mqFine.matches;
    doc.classList.toggle("d-reduced", D.reduced);
    enableCursor(D.fine);
    ensureScroll();
    if (D.reduced) roots.forEach((reg, root) => revealAll(root));
  }

  /* ---------------------------------------------------------------- boot / teardown */
  let booted = false;
  D.boot = () => {
    ensureScroll();
    if (booted) return;
    booted = true;
    doc.classList.toggle("d-reduced", D.reduced);
    preload();                         // the curtain covers the page before it is shown
    doc.classList.add("d-ready");
    addEventListener("pointermove", onMove, { passive: true });
    document.addEventListener("pointerover", onOver, { passive: true });
    document.documentElement.addEventListener("pointerleave", onLeaveWindow);
    addEventListener("blur", onLeaveWindow);
    addEventListener("pointerdown", onDown, { passive: true });
    addEventListener("pointerup", onUp, { passive: true });
    addEventListener("resize", D.refresh, { passive: true });
    mqReduce.addEventListener("change", onPrefs);
    mqFine.addEventListener("change", onPrefs);
    fontsReady.then(D.refresh);
    enableCursor(true);
    startLoop();
  };
  D.teardown = () => {
    if (!booted) return;
    booted = false;
    stopLoop();
    removeEventListener("pointermove", onMove);
    document.removeEventListener("pointerover", onOver);
    document.documentElement.removeEventListener("pointerleave", onLeaveWindow);
    removeEventListener("blur", onLeaveWindow);
    removeEventListener("pointerdown", onDown);
    removeEventListener("pointerup", onUp);
    removeEventListener("resize", D.refresh);
    mqReduce.removeEventListener("change", onPrefs);
    mqFine.removeEventListener("change", onPrefs);
    enableCursor(false);
    if (D.lenis) { D.lenis.destroy(); D.lenis = null; }
    scroller = null;
  };

  D.atlas = window.__destinyAtlas || null;
  window.__destiny = D;
  window.dispatchEvent(new Event("destiny:ready"));
})();
