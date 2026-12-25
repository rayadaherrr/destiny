"""
Destiny's presentation layer.

Registers the Streamlit Custom Components (v2) once and gives each one a small
Python wrapper. The wrappers only pass plain data in and hand user *actions*
back (trigger values for one-off actions, state values for selections).

Cursor tracking, hover effects, smooth scrolling and animations stay entirely
in the browser: they never send anything to Python and never cause a rerun.
"""

import json
import re
from pathlib import Path

import streamlit as st

ASSETS = Path(__file__).parent / "assets"
_SOURCE_MAP = re.compile(r"^//# sourceMappingURL=.*$", re.MULTILINE)


def _read(*names):
    return "\n".join(_SOURCE_MAP.sub("", (ASSETS / name).read_text(encoding="utf-8")) for name in names)


def _page_component(name, js_file, css_file):
    """A page-level component: shared helpers + its own JS, base styles + its own CSS, in a shadow root."""
    return st.components.v2.component(
        f"destiny_{name}",
        html='<div class="d-root"></div>',
        css=_read("base.css", css_file),
        js=_read("common.js", js_file),
    )


# ---------------------------------------------------------------- registration (runs once per process)
# The runtime bundles GSAP, ScrollTrigger, SplitText and Lenis with the motion code and the
# map geometry. Its content never changes, so after the first run Streamlit's message cache
# sends only a reference to it instead of the ~200 KB again.
def _umd(name):
    """Run a UMD library inside the ES module. Modules are strict, and the UMD wrapper's
    `self.window = ...` would throw, so `this` is an object whose `window` is the real one."""
    source = _read(name)
    # Lenis' UMD build re-assigns the class prototype, which strict mode forbids (and is a no-op).
    source = source.replace(",globalThis.Lenis.prototype=m.prototype", "")
    return "(function () {\n" + source + "\n}).call({ window: window });\n"


_RUNTIME = st.components.v2.component(
    "destiny_runtime",
    js=(
        "window.__destinyAtlas = "
        + _read("atlas.json")
        + ";\n"
        + "".join(
            _umd(f"vendor/{name}")
            for name in ("gsap.min.js", "ScrollTrigger.min.js", "SplitText.min.js", "lenis.min.js")
        )
        + _read("runtime.js")
        + "\nexport default function () { if (window.__destiny) window.__destiny.boot(); }\n"
    ),
)
_GLOBAL_CSS = _read("global.css")
_SHELL = _page_component("shell", "shell.js", "shell.css")
_AUTH = _page_component("auth", "auth.js", "auth.css")
_JOURNAL = _page_component("journal", "journal.js", "journal.css")
_FINDER = _page_component("finder", "finder.js", "finder.css")
_FOOTER = _page_component("footer", "footer.js", "footer.css")


def _noop():
    pass


# ---------------------------------------------------------------- mounts
def runtime():
    """Global CSS + the motion runtime. Call once, at the top of every run."""
    st.html(f"<style>{_GLOBAL_CSS}</style>")
    _RUNTIME(key="d-runtime", data={"v": 1}, height="content")


def auth(*, error=None, nonce=None, cities=(), on_submit=_noop):
    """Log in / create account. Sends {mode, username, password, nonce} on submit."""
    return _AUTH(
        key="d-auth",
        data={"error": error, "nonce": nonce, "cities": list(cities)},
        on_submit_change=on_submit,
    )


def shell(*, username, page, pages):
    """Fixed navigation. Returns triggers `navigate` (page id) and `logout`."""
    return _SHELL(
        key="d-shell",
        data={"username": username, "page": page, "pages": pages},
        on_navigate_change=_noop,
        on_logout_change=_noop,
    )


def journal(data, *, on_log, on_delete, on_bio, on_traveller):
    return _JOURNAL(
        key="d-journal",
        data=data,
        default={"traveller": data.get("traveller_id")},
        on_log_change=on_log,
        on_delete_change=on_delete,
        on_bio_change=on_bio,
        on_traveller_change=on_traveller,
    )


def finder(data, *, on_prompt, on_price, on_city, on_filters):
    return _FINDER(
        key="d-finder",
        data=data,
        default={"city": data["atlas"]["selected"], "filters": data["atlas"]["filters"]},
        on_prompt_change=on_prompt,
        on_price_change=on_price,
        on_city_change=on_city,
        on_filters_change=on_filters,
    )


def footer(page, cities):
    _FOOTER(key=f"d-footer-{page}", data={"page": page, "cities": list(cities)})


def value(key, name):
    """Read a component's trigger/state value inside its callback."""
    result = st.session_state.get(key)
    try:
        return result[name] if result is not None else None
    except (KeyError, TypeError):
        return None


def to_json_safe(obj):
    """Dates and other values become text, the same way tools.run_tool does it."""
    return json.loads(json.dumps(obj, default=str))
