# Destiny – Frontend

The interface is built from Streamlit Custom Components (v2): HTML, CSS and JavaScript that
render inside the Streamlit page (not in iframes). Python still owns all the data and rules.
The browser owns the look, the motion and the hover effects.

## What changed and what did not

| Kept as it was | Changed |
|---|---|
| `db.py`, `tools.py`, `pricing.py`, `travel.py`, `extraction.py`, `schemas.py`, `config.py`, `data/` | `app.py`, `views/profile.py`, `views/trip_finder.py` (the old `st.*` widgets became data passed to components) |
| Every rule: login and sign-up checks, trip validation, `find_trips`, `map_rows`, the colour modes | New `ui/` folder (the presentation layer) and `.streamlit/config.toml` |

The views still call the same functions. `show_card`, `show_trips` and `show_understood` became
`trip_card`, `trips_for` and `understood`, which return the same information as data instead of drawing it.

## Files

```
ui/
  components.py      registers the components, one Python wrapper per component
  assets/
    global.css       design tokens, hides Streamlit's chrome, cursor + curtain styles
    base.css         shared styles, prepended to every component (each has its own shadow root)
    runtime.js       the motion runtime: cursor, springs, Lenis, GSAP reveals, page curtain
    common.js        shared helpers, prepended to every page component (posters, formatting, map projection)
    shell.*          navigation, live Lisbon clock, page transitions, mobile menu
    auth.*           log in / create account
    journal.*        profile page: stats, log a trip, bio, trip list, other travellers
    finder.*         trip finder: describe it (Gemini) + the atlas (map) + result cards
    footer.*         sign-off, city marquee, back to top
    atlas.json       map geometry (Natural Earth, pre-projected), see ui/build
    vendor/          GSAP, ScrollTrigger, SplitText, Lenis (bundled, see vendor/NOTICE.md)
  build/make_atlas.mjs   rebuilds atlas.json (npm install && npm run atlas, inside ui/build)
```

## What reaches Python

Only real actions. Each one is a *trigger* (a one-off event) or a *state* value (a selection that persists).
They are handled in callbacks, so the page re-renders once with the new data.

| Component | Sends | Python does |
|---|---|---|
| auth | trigger `submit` {mode, username, password} | `db.login` / `db.create_user` |
| shell | triggers `navigate`, `logout` | `st.switch_page`, clear the session |
| journal | triggers `log`, `delete`, `bio`; state `traveller` | `db.add_trip` (same checks as the old form), `db.delete_trip`, `db.update_bio`, load that traveller |
| finder | triggers `prompt`, `price`; states `city`, `filters` | `extract_request`, build the `TripRequest`, `find_trips`, `map_rows` |

Never sent: mouse position, hover, scroll, cursor state, tab switches (Profile tabs and Finder A/B),
opening the log form, star hovering, map tooltips. These cause no rerun.

Each submit carries a `nonce`. Python echoes it back with the result, so the component knows
when *its* request has been answered and leaves its loading state.

## Motion system (`runtime.js`)

- **One `requestAnimationFrame` loop** drives everything that follows the mouse. Movement uses damped
  springs integrated in fixed 1/120 s steps, so it feels the same at 60 or 144 Hz.
- **Cursor:** a dot that follows the mouse closely and a ring that trails behind it. The ring stretches in the
  direction of travel, grows over links and buttons, turns into a caret over text fields, and shrinks while the
  mouse button is pressed. Elements with `data-cursor-label="Pick"` swap the ring for a solid badge with a word.
- **Magnetic** (`data-magnetic="0.3"`): the element moves towards the cursor by that fraction; a child with
  `data-magnetic-inner` moves further, which gives the label some depth.
- **Elastic tilt** (`data-tilt="5"`): rotates up to 5° towards the cursor, skews with the cursor's speed, and wobbles
  back into place when the cursor leaves (the springs are under-damped on purpose). It sets `--mx`/`--my`, which
  the posters use for an inner parallax.
- **Mouse parallax** (`data-depth="0.2"`): layers drift with the cursor at different strengths, only while visible.
- **Scroll:** Lenis smooth-scrolls Streamlit's own scroll container (`section[data-testid=stMain]`) and drives
  ScrollTrigger. Reveals are attributes: `data-reveal="lines|chars|up|stagger|clip|line"`, `data-count`, `data-speed`.
- **Page transitions:** a curtain covers the page, Python switches page behind it, the new page lifts it.
  The same curtain is the preloader on first load.

Hover events between two elements inside one shadow root never reach `document` (the browser trims them at
the shadow host), so the runtime also listens on each component's shadow root (`D.enhance`).

### Lifecycle

Streamlit calls a component's JavaScript on mount and again every time its data changes, without
unmounting it in between. `defineComponent()` (in `common.js`) keeps one instance per mount: the DOM is
built once and then updated, and the cleanup function (timers, ResizeObservers, ScrollTriggers, SplitText,
frame callbacks, shadow-root listeners) runs when Streamlit unmounts it.

## Accessibility and devices

- `prefers-reduced-motion: reduce`: no smooth scroll, no curtain, no cursor effects, everything is shown at once.
- Touch screens / no hover: the native cursor stays and magnetic, tilt and parallax effects are off.
- Small screens: one-column layouts, a small poster in each trip row (instead of the one that follows the cursor),
  and the nav becomes a full-screen menu.
- Everything is a real `<button>`, `<input>` or `<form>`. Map dots can be focused and picked with Enter, the city
  picker works with the arrow keys, and focus outlines are visible.
- If the runtime fails to load, content is never left hidden (failsafes in `global.css` and `common.js`).

## Deployment

Nothing is loaded from a third-party CDN except the Google Fonts stylesheet (with system-font fallbacks).
The libraries are inlined into the runtime component. Its content never changes, so Streamlit's message
cache sends it once per session and then only a reference. Requires Streamlit ≥ 1.63 (pinned in `pyproject.toml`).

## Adding a component

1. Create `ui/assets/<name>.js`: `export default defineComponent((root, api) => ({ update(data) {}, destroy() {} }));`
2. Create `ui/assets/<name>.css`.
3. Register it in `ui/components.py` with `_page_component("<name>", "<name>.js", "<name>.css")` and add a wrapper.
4. Use `api.trigger("name", payload)` for actions and `api.set("name", value)` for selections. In Python, add an
   `on_<name>_change` callback and read the value with `ui.value(KEY, "name")`.
