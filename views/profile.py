"""
Profile page: your trip journal, your bio, and other travellers' journals.

Same data and rules as before (all database work is in db.py). The page only
gathers plain data for the journal component and handles the actions it sends.
"""

import datetime

import streamlit as st

from destiny import store as db
from destiny.catalog import load_cities
from destiny.suggest import suggest
from ui import components as ui

KEY = "d-journal"  # the component's key: its actions are read from st.session_state[KEY]

cities = load_cities()
by_id = {c.id: c for c in cities}
city_names = {c.id: c.name for c in cities}
my_id = st.session_state.user_id


# ------------------------------------------------------------ data for the component
def city_info(city_id):
    """What a poster needs about a city (falls back gracefully for a city we no longer list)."""
    c = by_id.get(city_id)
    if c is None:
        return {
            "id": city_id,
            "name": city_id.title(),
            "country": "",
            "lat": 0,
            "lon": 0,
            "tags": [],
            "climate": {"summer": "mild"},
        }
    return {
        "id": c.id,
        "name": c.name,
        "country": c.country,
        "lat": c.lat,
        "lon": c.lon,
        "tags": list(c.tags),
        "climate": c.climate.model_dump(),
    }


def profile_data(user_id, own):
    user = db.get_user(user_id)
    stats = db.user_stats(user_id)
    trips = []
    for trip in db.user_trips(user_id):
        trips.append(
            {
                "id": trip["id"],
                "city": city_info(trip["city_id"]),
                "rating": trip["rating"],
                "review": trip["review"],
                "start_date": trip["start_date"],
                "end_date": trip["end_date"],
                "budget_eur": trip["budget_eur"]
                if own
                else None,  # amounts are private: only you see what you spent
            }
        )
    return {
        "id": user["id"],
        "username": user["username"],
        "bio": user["bio"],
        "own": own,
        "stats": {"trips": stats["trips"], "cities": stats["cities"], "avg_rating": stats["avg_rating"]},
        "trips": trips,
    }


# ------------------------------------------------------------ actions (run before the page re-renders)
def flash(kind, text, nonce):
    st.session_state.journal_flash = {"kind": kind, "text": text, "nonce": nonce}


def on_log():
    """Log a trip you took: the same checks the old form made, then db.add_trip."""
    form = ui.value(KEY, "log") or {}
    nonce = form.get("nonce")
    city_id = form.get("city_id")
    try:
        rating = int(form.get("rating") or 0)
        start = datetime.date.fromisoformat(form["start"]) if form.get("start") else None
        end = datetime.date.fromisoformat(form["end"]) if form.get("end") else None
        budget = float(form["budget"]) if form.get("budget") not in (None, "") else None
    except (TypeError, ValueError):
        return flash("warn", "Some of the values could not be read. Check the dates and the amount.", nonce)
    today = datetime.date.today()

    if city_id not in city_names:
        flash("warn", "Choose where you went.", nonce)
    elif not 1 <= rating <= 5:
        flash("warn", "Give the trip a rating from 1 to 5 stars.", nonce)
    elif (start is None) != (end is None):
        flash("warn", "Give both dates, or neither.", nonce)
    elif start and end and end < start:
        flash("warn", "The end date is before the start date.", nonce)
    elif (start and start > today) or (end and end > today):
        flash("warn", "This is for trips you already took: the dates can't be in the future.", nonce)
    elif budget is not None and budget < 0:
        flash("warn", "The amount spent can't be negative.", nonce)
    else:
        db.add_trip(
            my_id,
            city_id,
            rating,
            (form.get("review") or "").strip()[:500],
            start.isoformat() if start else None,
            end.isoformat() if end else None,
            budget,
        )
        flash("good", "Trip saved!", nonce)


def on_delete():
    action = ui.value(KEY, "delete") or {}
    if action.get("trip_id") is not None:
        db.delete_trip(my_id, int(action["trip_id"]))  # db.delete_trip only deletes your own trips


def on_bio():
    action = ui.value(KEY, "bio") or {}
    db.update_bio(my_id, (action.get("bio") or "").strip()[:200])


def on_traveller():
    pass  # the selected traveller is a state value: it is read below


# ------------------------------------------------------------ render
others = [{"id": u["id"], "username": u["username"]} for u in db.list_users() if u["id"] != my_id]
other_ids = {u["id"] for u in others}
picked = ui.value(KEY, "traveller")
if picked not in other_ids:
    picked = others[0]["id"] if others else None

ui.journal(
    {
        "me": profile_data(my_id, own=True),
        "suggestions": suggest(db.user_trips(my_id), cities),
        "cities": [{"id": c.id, "name": c.name, "country": c.country} for c in cities],
        "today": datetime.date.today().isoformat(),
        "flash": st.session_state.get("journal_flash"),
        "others": others,
        "traveller_id": picked,
        "traveller": profile_data(picked, own=False) if picked else None,
    },
    on_log=on_log,
    on_delete=on_delete,
    on_bio=on_bio,
    on_traveller=on_traveller,
)


# ------------------------------------------------------------ delete account
# The user can erase their data (GDPR). Not a tool: the agent can never delete an account.
with st.container(key="d-danger"), st.expander("Delete my account"):
    st.write(
        "This deletes your account and every trip you logged. It can't be undone. "
        "Type your username to confirm."
    )
    me = db.get_user(my_id)
    typed = st.text_input("Your username", key="delete-confirm")
    confirmed = me is not None and typed.strip().lower() == me["username"]
    if st.button("Delete my account and my trips", type="primary", disabled=not confirmed):
        db.delete_user(my_id)
        st.session_state.clear()  # logged out: the app shows the login page
        st.rerun()
