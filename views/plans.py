"""My plans: trips the user is planning, each with a checklist made from the city's guide, and
"Suggested for you" on top. The page shows and collects; store.py keeps the plans and
checklist.py makes the lists."""

import datetime
from typing import Any

import streamlit as st

from destiny import store as db
from destiny.catalog import load_cities
from destiny.checklist import checklist
from destiny.suggest import suggest

cities = load_cities()
names = {city.id: city.name for city in cities}
my_id: int = st.session_state.user_id
today = datetime.date.today()


def plan_trip(city_id: str, start: datetime.date | None = None, end: datetime.date | None = None) -> None:
    db.add_plan(my_id, city_id, start.isoformat() if start else None, end.isoformat() if end else None)


def tick(plan_id: int, item: str) -> None:
    """A checkbox changed: put the item in the plan's ticked list, or take it out."""
    plan = db.get_plan(my_id, plan_id)
    if plan is None:
        return
    checked = set(plan["checked"]) ^ {item}  # ^ : in if it was out, out if it was in
    db.set_plan_checked(my_id, plan_id, sorted(checked))


def nice_date(iso: str) -> str:
    return datetime.date.fromisoformat(iso).strftime("%d %b %Y")


def when(plan: dict[str, Any]) -> str:
    if plan["start_date"] and plan["end_date"]:
        return f"{nice_date(plan['start_date'])} → {nice_date(plan['end_date'])}"
    return "dates not set yet"


with st.container(key="d-plans"):
    st.html(
        '<div class="d-chat-head"><p class="d-chat-kicker">My plans</p>'
        '<h1 class="d-chat-title">Where <em>to?</em></h1>'
        '<p class="d-chat-lede">Trips you are planning, each with a checklist from our city guide.</p></div>'
    )

    # 1. Suggested for you (suggest.py): one click turns a suggestion into a plan
    found = suggest(db.user_trips(my_id), cities)
    st.subheader("Suggested for you")
    if found.get("note"):
        st.caption(found["note"])
    if found["suggestions"]:
        for column, s in zip(st.columns(len(found["suggestions"])), found["suggestions"], strict=True):
            with column, st.container(border=True):
                st.markdown(f"**{s['city']}**")
                st.caption(s["reason"])
                st.write(f"About €{s['per_day_eur']} a day")
                st.button(
                    "Plan this trip",
                    key=f"suggested-{s['city_id']}",
                    on_click=plan_trip,
                    args=(s["city_id"],),
                )

    # 2. Plan a trip to any of our cities, with or without dates
    st.subheader("Plan a trip")
    with st.form("new-plan", clear_on_submit=True):
        city_id = st.selectbox("Where to?", list(names), format_func=names.get)
        dates = st.date_input("When? Optional: pick the first and the last day", value=[], min_value=today)
        if st.form_submit_button("Add to my plans"):
            if len(dates) == 2:
                plan_trip(city_id, dates[0], dates[1])
            else:
                plan_trip(city_id)
            st.rerun()

    # 3. My plans, each with its checklist. The expander's title never changes, so a tick
    #    does not close it.
    plans = db.user_plans(my_id)
    st.subheader(f"My plans ({len(plans)})")
    if not plans:
        st.caption("No plans yet. Pick a suggestion above, or plan a trip.")
    for plan in plans:
        groups = checklist(plan["city_id"])
        items = [f"{group}: {thing}" for group, things in groups.items() for thing in things]
        done = [item for item in items if item in plan["checked"]]
        with st.expander(f"{names.get(plan['city_id'], plan['city_id'])} · {when(plan)}"):
            if items:
                st.progress(len(done) / len(items), text=f"{len(done)} of {len(items)} done")
            for group, things in groups.items():
                st.markdown(f"**{group}**")
                for thing in things:
                    item = f"{group}: {thing}"
                    st.checkbox(
                        thing,
                        value=item in plan["checked"],
                        key=f"plan-{plan['id']}-{item}",
                        on_change=tick,
                        args=(plan["id"], item),
                    )
            with st.popover("Delete this plan"):  # it can't be undone: a second click confirms
                st.write("Delete this plan and its checklist?")
                st.button(
                    "Yes, delete it",
                    key=f"delete-plan-{plan['id']}",
                    on_click=db.delete_plan,
                    args=(my_id, plan["id"]),
                )

    st.caption("Checklists come from Destiny's city guides. Your ticks are saved as you go.")
