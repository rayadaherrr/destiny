"""Destiny's tools: what the agent may call, and the only place they run.

- Each tool has an argument model in schemas.py; its JSON Schema is what the model reads.
- run_tool() is the only way a tool runs, and every failure comes back as a result: nothing raises.
- The user id comes from the logged-in session, never from the model.
- A tool that destroys what the user cannot get back asks first, in code, through confirm().
Each tool's contract is in docs/TOOLS.md.
"""

import datetime
import json
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ValidationError

from destiny import config, store, tracing
from destiny.catalog import city_by_id, load_cities, load_guide
from destiny.pricing import DEFAULT_NIGHTS, estimate_cost
from destiny.schemas import (
    CityGuide,
    DeleteTrip,
    LogTrip,
    NoArguments,
    TripRequest,
    check_log,
    check_request,
    fix_year,
)
from destiny.travel import travel_between

Result = dict[str, Any]
Confirm = Callable[[str], bool | None]  # the user's answer to a question; None: not answered yet

DONT_BEND = "Do not change what the user said to make it pass."
# "Somewhere warm" accepts these climates in the season of the trip.
CLIMATE_OK = {"hot": {"hot"}, "warm": {"warm", "hot"}, "mild": {"mild", "warm"}, "cold": {"cold"}}
SEASONS = {
    12: "winter",
    1: "winter",
    2: "winter",
    3: "spring",
    4: "spring",
    5: "spring",
    6: "summer",
    7: "summer",
    8: "summer",
    9: "autumn",
    10: "autumn",
    11: "autumn",
}


def trip_season(request: TripRequest) -> str:
    """The season of the trip's start, of the month the user named, or of next month."""
    if request.start_date:
        return SEASONS[request.start_date.month]
    if request.month:
        return SEASONS[request.month]
    return SEASONS[(datetime.date.today() + datetime.timedelta(days=30)).month]


# ---------------------------------------------------------------- reads
def search_trips(args: TripRequest) -> Result:
    """Price every city for this request, keep the ones that match, cheapest first."""
    args = fix_year(args)
    if problems := check_request(args, datetime.date.today()):
        return {
            "found": False,
            "problems": problems,
            "what_to_do": "Nothing was searched. Tell the user what is wrong and ask them to correct "
            "it. " + DONT_BEND,
        }

    by_id = city_by_id()
    if args.origin not in by_id:
        return {
            "found": False,
            "problems": [f"{args.origin} is not one of our starting cities yet"],
            "our_cities": sorted(by_id),
            "what_to_do": "Tell the user we cannot start from that city yet, and offer the cities we have.",
        }
    origin_city = by_id[args.origin]
    if args.destination and args.destination not in by_id:
        return {
            "found": False,
            "problems": [f"{args.destination} is not one of our cities yet"],
            "our_cities": sorted(by_id),
            "what_to_do": "Tell the user we do not cover that city yet, and offer the cities we have.",
        }

    # "Cheaper than Barcelona": price Barcelona first, then keep only the cities below it.
    limit = None
    if args.cheaper_than in by_id:
        reference = by_id[args.cheaper_than]
        limit = estimate_cost(reference, args, travel_between(origin_city, reference)).total_eur

    season = trip_season(args)
    trips = []
    for city in by_id.values():
        if args.destination and city.id != args.destination:
            continue
        if city.id in (args.cheaper_than, args.origin):  # not the reference, not where they are
            continue
        travel = travel_between(origin_city, city)
        estimate = estimate_cost(city, args, travel)
        if args.max_travel_hours is not None and travel.hours > args.max_travel_hours:
            continue
        if limit is not None and estimate.total_eur >= limit:
            continue
        if args.interests and not set(args.interests) & set(city.tags):
            continue
        if args.climate_wanted and getattr(city.climate, season) not in CLIMATE_OK[args.climate_wanted]:
            continue
        fits = (
            None if args.budget_per_person_eur is None else estimate.total_eur <= args.budget_per_person_eur
        )
        trips.append(
            {
                **estimate.model_dump(),
                "travel_hours": travel.hours,
                "travel_mode": travel.mode,
                "tags": city.tags,
                "fits_budget": fits,
            }
        )

    trips.sort(key=lambda trip: trip["total_eur"])
    if not trips:
        return {
            "found": False,
            "trips": [],
            "what_to_do": "No city matches every limit. Tell the user which limit ruled them out, "
            "and suggest relaxing one.",
        }
    found: Result = {"found": True, "prices_are": "estimates from Destiny's rules", "trips": trips}
    if args.climate_wanted:
        found["climate_checked_for"] = season + (
            "" if args.start_date or args.month else " (no dates: next month)"
        )
    if trips[0]["nights_assumed"]:
        found["note"] = (
            f"No dates or length given: every price assumes {DEFAULT_NIGHTS} nights. Say so, and ask how "
            "long they want to go."
        )
    return found


def list_my_trips(args: NoArguments, user_id: int) -> Result:
    """The user's logged trips, newest first, with the ids that delete_trip needs."""
    names = {city.id: city.name for city in load_cities()}
    trips = [
        {
            "id": row["id"],
            "city": names.get(row["city_id"], row["city_id"]),
            "city_id": row["city_id"],
            "rating": row["rating"],
            "review": row["review"],
            "start_date": row["start_date"],
            "end_date": row["end_date"],
            "spent_eur": row["budget_eur"],
        }
        for row in store.user_trips(user_id)
    ]
    if not trips:
        return {"trips": [], "note": "This user has not logged any trips yet."}
    return {"trips": trips}


def city_guide(args: CityGuide) -> Result:
    """Sections of one city's guide, each trimmed to a fixed length."""
    by_id = city_by_id()
    if args.city not in by_id:
        tracing.tool_failed("unknown_city")
        return {
            "found": False,
            "error": f"{args.city} is not one of our cities.",
            "our_cities": sorted(by_id),
        }
    city = by_id[args.city]
    guide = load_guide(city.id)
    if guide is None:
        tracing.tool_failed("no_guide")
        return {
            "found": False,
            "city": city.name,
            "description": city.description,
            "what_to_do": f"There is no guide for {city.name} yet. Say so. Describe it only with "
            "this one-line description, never from memory.",
        }
    wanted = args.sections or ["overview", "see", "eat", "drink", "areas"]
    passages = {name: guide[name][: config.GUIDE_SECTION_CHARS] for name in wanted if guide.get(name)}
    return {"found": True, "city": city.name, "guide_source": guide["source"], "sections": passages}


# ---------------------------------------------------------------- writes
def log_trip(args: LogTrip, user_id: int) -> Result:
    """Add a trip the user took to their journal. Not asked first: a delete undoes it."""
    if problems := check_log(args, datetime.date.today(), set(city_by_id())):
        return {
            "saved": False,
            "problems": problems,
            "what_to_do": "Nothing was saved. Tell the user why. Do not change the city, the "
            "rating, the dates or the amount they gave to make it pass.",
        }
    trip_id = store.add_trip(
        user_id,
        args.city,
        args.rating,
        args.review.strip(),
        args.start_date.isoformat() if args.start_date else None,
        args.end_date.isoformat() if args.end_date else None,
        args.spent_eur,
    )
    return {"saved": {"id": trip_id, **args.model_dump(mode="json")}}


def delete_trip(args: DeleteTrip, user_id: int, confirm: Confirm) -> Result:
    """Delete one of the user's trips, only after a yes the code receives from the page."""
    trip = store.get_trip(user_id, args.id)
    if trip is None:  # also when the id belongs to another user
        tracing.tool_failed("not_found")
        return {
            "deleted": False,
            "error": f"You have no trip with id {args.id}. Nothing was deleted. "
            "Call list_my_trips to find the right id.",
        }
    city = city_by_id().get(trip["city_id"])
    when = f" ({trip['start_date']} to {trip['end_date']})" if trip["start_date"] else ""
    question = (  # built from the stored trip, so a changed trip gets a different question
        f"Delete your trip to {city.name if city else trip['city_id']}{when}, "
        f"rated {trip['rating']} of 5 (trip {trip['id']})?"
    )
    approved = confirm(question)
    tracing.confirmation(question, approved)
    if approved is None:  # the page cannot wait: the click arrives in a later run
        return {"deleted": False, "reason": "Waiting for the user's answer. Nothing was deleted yet."}
    if not approved:
        return {
            "deleted": False,
            "reason": "The user declined. Nothing was deleted. Do not ask again unless the user asks you to.",
        }
    store.delete_trip(user_id, args.id)
    return {"deleted": {"id": trip["id"], "city": trip["city_id"], "start_date": trip["start_date"]}}


# ---------------------------------------------------------------- the registry
# name: (argument model, function, the description the model reads)
TOOLS: dict[str, tuple[type[BaseModel], Callable[..., Result], str]] = {
    "search_trips": (
        TripRequest,
        search_trips,
        (
            "Find and price trips from the user's starting city: every city we cover that matches "
            "their dates, group size, budget, maximum travel time, interests, destination and "
            "'cheaper than' city, cheapest first. Use it whenever the user asks where to go or how "
            "much a trip would cost."
        ),
    ),
    "list_my_trips": (
        NoArguments,
        list_my_trips,
        (
            "List the trips the user has already taken and logged: city, rating 1-5, review, dates "
            "and money spent, with the id of each trip. Use it when the user mentions their past "
            "trips or what they liked, and to find a trip's id before deleting it."
        ),
    ),
    "city_guide": (
        CityGuide,
        city_guide,
        (
            "Read sections of one city's travel guide: overview, sights, food, bars and "
            "neighbourhoods. Use it before describing a city or explaining why it fits."
        ),
    ),
    "log_trip": (
        LogTrip,
        log_trip,
        (
            "Add a trip the user already took to their journal: city, rating 1-5, review, dates and "
            "money spent. Never for a trip that has not happened yet (next week, in May): that is a "
            "plan, not a journal entry."
        ),
    ),
    "delete_trip": (
        DeleteTrip,
        delete_trip,
        (
            "Ask the user to delete one of their logged trips, by its id. The user answers outside "
            "this conversation; the result says whether it was deleted."
        ),
    ),
}
READS = {
    "search_trips",
    "list_my_trips",
    "city_guide",
}  # safe to repeat: retried once if they fail transiently
USER_TOOLS = {"list_my_trips", "log_trip", "delete_trip"}  # they get user_id from the session
ASK_FIRST = {"delete_trip"}  # they get confirm() and must have a yes before acting
DECLARATIONS = [
    {"type": "function", "name": name, "description": text, "parameters": model.model_json_schema()}
    for name, (model, _, text) in TOOLS.items()
]


def _run(function: Callable[..., Result], args: BaseModel, extra: dict[str, Any], repeatable: bool) -> Result:
    try:
        return function(args, **extra)
    except store.TRANSIENT:
        if not repeatable:  # a write is never repeated blindly: it may have happened
            raise
        return function(args, **extra)  # a read that failed transiently is tried once more


def run_tool(name: str, arguments: dict[str, Any], user_id: int | None, confirm: Confirm) -> Result:
    """Run one call the model asked for. Every failure comes back as a result; nothing raises."""
    if name not in TOOLS:
        tracing.tool_failed("unknown_tool")
        return {"error": f"There is no tool called {name}. The tools are: {', '.join(TOOLS)}."}
    model, function, _ = TOOLS[name]
    try:
        args = model.model_validate(arguments)
    except ValidationError as error:
        tracing.tool_failed("invalid_arguments")
        problem = error.errors()[0]
        field = ".".join(str(part) for part in problem["loc"]) or "arguments"
        return {"error": f"Invalid {field}: {problem['msg']}. Fix it and call again."}
    extra: dict[str, Any] = {}
    if name in USER_TOOLS:
        if user_id is None:
            tracing.tool_failed("no_user")
            return {
                "error": f"{name} needs a logged-in user, and nobody is logged in. Ask the user to log in."
            }
        extra["user_id"] = user_id
    if name in ASK_FIRST:
        extra["confirm"] = confirm
    try:
        result = _run(function, args, extra, repeatable=name in READS)
    except Exception as error:  # noqa: BLE001 - the contract: a tool failure is a result
        tracing.tool_failed(error)
        return {  # a write that failed half-way may have changed the data: say so
            "error": f"{name} failed: {str(error).rstrip('.')}. If it writes, it may or may not "
            "have changed the data: read the data again before repeating it."
        }
    # The API takes a dict of JSON values: wrap anything else, and turn dates into text.
    if not isinstance(result, dict):
        result = {"result": result}
    return json.loads(json.dumps(result, default=str))
