import streamlit as st

from destiny import store as db
from destiny import tracing
from destiny.catalog import load_cities
from ui import components as ui

st.set_page_config(page_title="Destiny", page_icon="✈️", layout="wide", initial_sidebar_state="collapsed")
db.init_db()  # creates destiny.db and the tables the first time
tracing.setup()  # the process's one Langfuse client; off and quiet without keys
ui.runtime()  # global styles + motion runtime (cursor, smooth scroll, animations)

cities = load_cities()


def handle_auth():
    """The auth component submitted. Same checks as before: all of them live in db.py."""
    submitted = ui.value("d-auth", "submit") or {}
    username = submitted.get("username", "")
    password = submitted.get("password", "")
    st.session_state.auth_nonce = submitted.get("nonce")
    if submitted.get("mode") == "signup":
        user_id, error = db.create_user(username, password)
    else:
        user_id = db.login(username, password)
        error = None if user_id else "Wrong username or password."
    if user_id:
        st.session_state.user_id = user_id
        st.session_state.pop("auth_error", None)
    else:
        st.session_state.auth_error = error


# --- Gate: nobody gets past this point without logging in ---
if "user_id" not in st.session_state:
    ui.auth(
        error=st.session_state.get("auth_error"),
        nonce=st.session_state.get("auth_nonce"),
        cities=[{"id": c.id, "name": c.name, "lat": c.lat, "lon": c.lon} for c in cities],
        on_submit=handle_auth,
    )
    st.stop()

user = db.get_user(st.session_state.user_id)
if user is None:  # the account no longer exists (e.g. the database was reset)
    st.session_state.clear()
    st.rerun()

# --- The two options ---
PAGES = {
    "profile": st.Page("views/profile.py", title="Profile", url_path="profile", default=True),
    "finder": st.Page("views/trip_finder.py", title="Trip finder", url_path="finder"),
    "plans": st.Page("views/plans.py", title="My plans", url_path="plans"),
    "chat": st.Page("views/chat.py", title="Assistant", url_path="assistant"),
}
current = st.navigation(list(PAGES.values()), position="hidden")
page_id = next(key for key, page in PAGES.items() if page.title == current.title)

nav = ui.shell(
    username=user["username"],
    page=page_id,
    pages=[{"id": key, "title": page.title} for key, page in PAGES.items()],
)
if nav.navigate in PAGES and nav.navigate != page_id:
    st.switch_page(PAGES[nav.navigate])
if nav.logout:
    st.session_state.clear()
    st.rerun()

current.run()
if page_id != "chat":  # the chat page sticks to the bottom; the footer there would hide the conversation
    ui.footer(page_id, [c.name for c in cities])
