/* ==========================================================================
   Footer: big sign-off, a marquee of cities, back to top. No Python traffic.
   ========================================================================== */
export default defineComponent((root) => {
  root.innerHTML = `
    <footer class="foot">
      <div class="marquee" aria-hidden="true"><div class="marquee__track"></div></div>
      <div class="wrap foot__main">
        <h2 class="display foot__title" data-reveal="lines">Where <em>next?</em></h2>
        <button class="top-btn" data-magnetic="0.4" data-cursor-label="Top" aria-label="Back to top">
          <span data-magnetic-inner>↑</span>
        </button>
      </div>
      <div class="wrap foot__row">
        <span class="k">© 2026 Destiny — Capstone project, NOVA IMS</span>
        <span class="k">Built with Streamlit · Gemini · GSAP · Lenis</span>
        <span class="k">Prices are estimates, not quotes</span>
      </div>
    </footer>`;
  root.querySelector(".top-btn").addEventListener("click", () => onRuntime((D) => D.scrollTo(0)));

  // The marquee speeds up with scroll velocity, then eases back.
  let off = 0, speed = 0, unsub = null;
  const track = root.querySelector(".marquee__track");
  onRuntime((D) => {
    if (!D.motion()) return;
    unsub = D.onFrame((dt) => {
      const v = D.lenis ? Math.abs(D.lenis.velocity) : 0;
      speed = D.damp(speed, 40 + v * 14, 3, dt);
      off = (off + speed * dt) % (track.scrollWidth / 2 || 1);
      track.style.transform = `translate3d(${-off}px,0,0)`;
    });
  });
  let names = null;
  return {
    update(data) {
      if (same(names, data.cities)) return;
      names = data.cities || [];
      const row = names.map((n) => `<span>${esc(n)}</span><i>✳</i>`).join("");
      track.innerHTML = row + row;
    },
    destroy() { if (unsub) unsub(); },
  };
});
