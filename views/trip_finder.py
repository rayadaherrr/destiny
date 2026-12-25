"""
Trip finder: describe a trip (Gemini reads it), or pick a city on the map.

The logic is the same as before: extract_request() turns text into a TripRequest,
search_trips() prices every city, map_rows() colours the map. This file only turns
their results into plain data for the finder component and handles its actions.
"""

import datetime

import streamlit as st

from destiny import config
from destiny import store as db
from destiny.catalog import load_cities
from destiny.pricing import estimate_cost
from destiny.schemas import TripRequest
from destiny.tools import search_trips
from destiny.travel import travel_between
from ui import components as ui

KEY = "d-finder"  # the component's key: its actions are read from st.session_state[KEY]

cities = load_cities()
by_id = {c.id: c for c in cities}
my_id = st.session_state.user_id

# A typical trip, used only to colour the map: 1 person, no dates (5 nights, normal season)
BASELINE = TripRequest(
    origin="lisbon",
    start_date=None,
    end_date=None,
    people=1,
    budget_per_person_eur=None,
    max_travel_hours=None,
    destination=None,
    interests=[],
    climate_wanted=None,
    cheaper_than=None,
)

# colour mode -> (which number to use, is lower better?, colour-bar title)
COLOR_MODES = {
    "Average Price (Low to High)": ("price", True, "Price (green = cheaper)"),
    "Your Past Ratings": ("rating", False, "Your rating (green = higher)"),
    "Travel Time from Origin": ("hours", True, "Travel time (green = faster)"),
}

EXAMPLES = [
    "Me and 2 friends, 10 to 15 June, 500 euros each, great food, cheaper than Barcelona",
    "Somewhere warm with beaches, max 3 hours away",
    "A weekend of museums and architecture in Vienna, 2 people",
    "From Madrid, nightlife and good food, 400 euros",
]


# ------------------------------------------------------------ helpers (same rules as before)
def my_ratings():
    """city_id -> average of the ratings the logged-in user gave it (one database query)."""
    ratings = {}
    for trip in db.user_trips(my_id):
        ratings.setdefault(trip["city_id"], []).append(trip["rating"])
    return {city_id: sum(r) / len(r) for city_id, r in ratings.items()}


def city_info(city):
    return {
        "id": city.id,
        "name": city.name,
        "country": city.country,
        "lat": city.lat,
        "lon": city.lon,
        "description": city.description,
        "tags": list(city.tags),
        "climate": city.climate.model_dump(),
    }


def trip_card(t, budget, mine):
    """One result card: the old show_card(), as data."""
    total = t["total_eur"]
    if budget is None:
        status, text = "info", f"Total about €{total:.0f} per person"
    elif total <= budget:
        status, text = "fits", f"Total about €{total:.0f} per person: fits your budget"
    else:
        status, text = "over", f"Total about €{total:.0f} per person: €{total - budget:.0f} over budget"
    rating = mine.get(t["city_id"])
    return {
        "city": city_info(by_id[t["city_id"]]),
        "nights": t["nights"],
        "nights_assumed": t["nights_assumed"],
        "people": t["people"],
        "season": t["season"],
        "travel_hours": t["travel_hours"],
        "travel_mode": t["travel_mode"],
        "tags": t["tags"],
        "travel_eur": t["travel_eur"],
        "stay_eur": t["stay_eur"],
        "food_eur": t["food_eur"],
        "activities_eur": t["activities_eur"],
        "total_eur": total,
        "status": status,
        "status_text": text,
        "my_rating": round(rating) if rating else None,
    }


def trips_for(request):
    """Search with the same tool the agent will use (the old show_trips(), as data)."""
    result = search_trips(request)
    if not result["found"]:
        problems = result.get("problems", [])
        return {
            "found": False,
            "problems": problems,
            "note": None if problems else "No city matches every limit. Try relaxing one.",
        }
    mine = my_ratings()
    return {
        "found": True,
        "budget": request.budget_per_person_eur,
        "trips": [trip_card(t, request.budget_per_person_eur, mine) for t in result["trips"]],
    }


def understood(r):
    """What Gemini understood, as short parts (the old show_understood())."""
    parts = [f"{r.people} {'person' if r.people == 1 else 'people'}"]
    if r.destination:
        parts.append(f"to {r.destination.title()}")
    if r.start_date and r.end_date:
        parts.append(f"{r.start_date:%d %b} – {r.end_date:%d %b %Y}")
    elif r.nights:
        parts.append(f"{r.nights} {'night' if r.nights == 1 else 'nights'}")
    else:
        parts.append("no dates (rough 5-night estimate)")
    if r.month and not r.start_date:
        parts.append(f"in {datetime.date(2000, r.month, 1):%B}")
    if r.budget_per_person_eur:
        parts.append(f"€{r.budget_per_person_eur:.0f} each")
    if r.interests:
        parts.append(", ".join(r.interests))
    if r.max_travel_hours:
        parts.append(f"max {r.max_travel_hours:g} h away")
    if r.cheaper_than:
        parts.append(f"cheaper than {r.cheaper_than.title()}")
    if r.origin and r.origin != "lisbon":
        parts.append(f"from {r.origin.title()}")
    return parts


def map_rows(cities_to_show, color_mode):
    """One row per city for the map, using real data from cities.json and your ratings."""
    my_trips = db.user_trips(my_id)  # one database query, not one per city
    metrics = {}
    for c in cities_to_show:
        mine = [t["rating"] for t in my_trips if t["city_id"] == c.id]
        travel = travel_between(by_id[BASELINE.origin], c)
        estimate = estimate_cost(c, BASELINE, travel)
        metrics[c.id] = {
            "price": estimate.total_eur if estimate else None,
            "rating": sum(mine) / len(mine) if mine else None,
            "hours": travel.hours if travel else None,
        }

    key, lower_is_better, scale_label = COLOR_MODES[color_mode]
    known = [m[key] for m in metrics.values() if m[key] is not None]
    if key == "rating":
        low, high = 1, 5  # ratings always use the full 1-5 scale
    else:
        low, high = (min(known), max(known)) if known else (0, 1)
    span = (high - low) or 1.0

    rows = []
    for c in cities_to_show:
        m = metrics[c.id]
        if m[key] is None:
            score = 0.5  # no data: neutral middle colour
        else:
            score = (m[key] - low) / span
            if lower_is_better:
                score = 1 - score
        details = " · ".join(
            [
                f"€{m['price']:.0f} for a typical 5-night trip"
                if m["price"] is not None
                else "no price data",
                f"{m['hours']:g} h from {BASELINE.origin.title()}"
                if m["hours"] is not None
                else "no travel data",
                f"you: {m['rating']:.1f} ★" if m["rating"] is not None else "you: not rated yet",
            ]
        )
        rows.append(
            {
                "id": c.id,
                "city": c.name,
                "country": c.country,
                "lat": c.lat,
                "lon": c.lon,
                "metric_val": score,
                "details": details,
                "scale_label": scale_label,
            }
        )
    return rows


# ------------------------------------------------------------ actions (run before the page re-renders)
def on_prompt():
    """Option 1: the user described a trip. One Gemini call turns it into a TripRequest."""
    submitted = ui.value(KEY, "prompt") or {}
    text = (submitted.get("text") or "").strip()
    st.session_state.prompt_nonce = submitted.get("nonce")
    st.session_state.prompt_error = None
    if not text:
        return
    st.session_state.prompt_text = text
    try:
        # Imported here, not at the top: extraction.py creates the Gemini client on import,
        # which raises when there is no key, and the page should show the "no API key" message instead.
        from destiny.extraction import extract_request

        st.session_state.prompt_request = extract_request(text)
    except Exception as e:  # noqa: BLE001 - any failure becomes a message on the page
        st.session_state.prompt_error = {
            "title": f"Gemini call failed: {type(e).__name__}",
            "detail": str(e)[:300],
        }


def on_price():
    """Option 2: price a trip to the city picked on the map."""
    form = ui.value(KEY, "price") or {}
    st.session_state.price_nonce = form.get("nonce")
    city_id = form.get("city")
    if city_id not in by_id:
        return

    def as_date(value):
        try:
            return datetime.date.fromisoformat(value) if value else None
        except ValueError:
            return None

    try:
        people = min(max(int(form.get("people") or 1), 1), 20)
    except (TypeError, ValueError):
        people = 1
    try:
        budget = float(form["budget"]) if form.get("budget") not in (None, "") else None
    except (TypeError, ValueError):
        budget = None
    st.session_state.map_request = TripRequest(
        origin="lisbon",
        destination=city_id,
        start_date=as_date(form.get("start")),
        end_date=as_date(form.get("end")),
        people=people,
        budget_per_person_eur=budget or None,
        max_travel_hours=None,
        interests=[],
        climate_wanted=None,
        cheaper_than=None,
    )


def on_selection():
    pass  # the picked city and the map filters are state values: they are read below


# ------------------------------------------------------------ render
all_tags = sorted({tag for c in cities for tag in c.tags})
filters = ui.value(KEY, "filters") or {}
selected_tags = [t for t in (filters.get("tags") or []) if t in all_tags]
color_mode = filters.get("color") if filters.get("color") in COLOR_MODES else next(iter(COLOR_MODES))

filtered_cities = [
    c
    for c in cities
    if c.id != BASELINE.origin and (not selected_tags or any(tag in selected_tags for tag in c.tags))
]
rows = map_rows(filtered_cities, color_mode)
for row in rows:
    row["info"] = city_info(by_id[row["id"]])

# One selection for the map and the list, so a map click can't override a later list choice
city_id = ui.value(KEY, "city")
if city_id not in {row["id"] for row in rows}:
    city_id = None

prompt_request = st.session_state.get("prompt_request")
map_request = st.session_state.get("map_request")
today = datetime.date.today()
origin = by_id[BASELINE.origin]

ui.finder(
    ui.to_json_safe(
        {
            "api_key": bool(config.API_KEY),
            "examples": EXAMPLES,
            "prompt": {
                "text": st.session_state.get("prompt_text", ""),
                "nonce": st.session_state.get("prompt_nonce"),
                "error": st.session_state.get("prompt_error"),
                "understood": understood(prompt_request) if prompt_request else None,
                "results": trips_for(prompt_request) if prompt_request else None,
            },
            "atlas": {
                "rows": rows,
                "modes": [{"id": name, "scale": label} for name, (_, _, label) in COLOR_MODES.items()],
                "all_tags": all_tags,
                "filters": {"tags": selected_tags, "color": color_mode},
                "selected": city_id,
                "origin": {"id": origin.id, "name": origin.name, "lat": origin.lat, "lon": origin.lon},
                "defaults": {
                    "start": (today + datetime.timedelta(days=30)).isoformat(),
                    "end": (today + datetime.timedelta(days=35)).isoformat(),
                    "people": 1,
                },
                "price_nonce": st.session_state.get("price_nonce"),
                "results": trips_for(map_request)
                if map_request and map_request.destination == city_id
                else None,
                "request": {
                    "start": map_request.start_date,
                    "end": map_request.end_date,
                    "people": map_request.people,
                    "budget": map_request.budget_per_person_eur,
                }
                if map_request and map_request.destination == city_id
                else None,
            },
        }
    ),
    on_prompt=on_prompt,
    on_price=on_price,
    on_city=on_selection,
    on_filters=on_selection,
)
