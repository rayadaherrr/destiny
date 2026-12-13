"""
Destiny's tools: what the agent may call, and the only place they run.

Built on the course's Week 5 tools.py, with the same shape:
- each tool has an argument model (Pydantic), whose JSON Schema is what the model reads;
- run_tool() is the only place a tool runs, and every failure comes back as a result;
- a tool that destroys data asks the user first, in code.
"""
import datetime
import json
import db
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from pricing import estimate_cost
from travel import travel_between
from schemas import City, TripRequest

CITIES_FILE = Path(__file__).parent / "data" / "cities.json"


def load_cities():
    with open(CITIES_FILE, encoding="utf-8") as f:
        return [City.model_validate(c) for c in json.load(f)]


# ---------------------------------------------------------------- business rules
def fix_year(request):
    """A trip can't start in the past: move it one year forward (a rule in code, Week 5)."""
    today = datetime.date.today()
    start, end = request.start_date, request.end_date
    while start and start < today:
        start = start.replace(year=start.year + 1)
        end = end.replace(year=end.year + 1) if end else None
    return request.model_copy(update={"start_date": start, "end_date": end})


def check(request):
    """Rules checked in code after the model has filled in the arguments (Week 3)."""
    today = datetime.date.today()
    problems = []
    if request.people < 1:
        problems.append("people must be at least 1")
    if request.budget_per_person_eur is not None and request.budget_per_person_eur <= 0:
        problems.append("budget is not positive")
    if (request.start_date is None) != (request.end_date is None):
        problems.append("give both dates, or neither")
    if request.start_date and request.end_date:
        if request.end_date < request.start_date:
            problems.append("the end date is before the start date")
        if request.start_date < today:
            problems.append("the start date is in the past")
    return problems


# ---------------------------------------------------------------- tools

def find_trips(args):
    """Price every city for this request, keep the ones that match, cheapest first."""
    args = fix_year(args)          # ← new: the same rule as in extraction.py
    problems = check(args)
    if problems:
        # Like the teacher's add_expense: say what is wrong, and do not let the agent bend the user's facts
        return {"found": False, "problems": problems,
                "what_to_do": "Nothing was searched. Tell the user what is wrong and ask them to correct it. "
                              "Do not change what they said to make it pass."}

    cities = load_cities()
    by_id = {city.id: city for city in cities}
    if args.origin not in by_id:
        return {"found": False, "problems": [f"{args.origin} is not one of our starting cities yet"],
                "our_cities": sorted(by_id),
                "what_to_do": "Tell the user we cannot start from that city yet, and offer the cities we have."}
    origin_city = by_id[args.origin]

    if args.destination and args.destination not in by_id:
        return {"found": False, "problems": [f"{args.destination} is not one of our cities yet"],
                "our_cities": sorted(by_id),
                "what_to_do": "Tell the user we do not cover that city yet, and offer the cities we have."}

    # "Cheaper than Barcelona": price Barcelona first, then keep only cities below it
    limit = None
    if args.cheaper_than in by_id:
        reference = estimate_cost(by_id[args.cheaper_than], args,
                         travel_between(origin_city, by_id[args.cheaper_than]))
        limit = reference.total_eur if reference else None

    trips = []
    for city in cities:
        if args.destination and city.id != args.destination:
            continue
        if city.id == args.cheaper_than:
            continue
        if city.id == args.origin:                # don't suggest a trip to where they already are
            continue
        travel = travel_between(origin_city, city)
        estimate = estimate_cost(city, args, travel)
        if args.max_travel_hours is not None and travel.hours > args.max_travel_hours:
            continue
        if limit is not None and estimate.total_eur >= limit:
            continue
        if args.interests and not set(args.interests) & set(city.tags):
            continue
        fits = None if args.budget_per_person_eur is None else estimate.total_eur <= args.budget_per_person_eur
        trips.append({**estimate.model_dump(), "travel_hours": travel.hours, "travel_mode": travel.mode,
                      "tags": city.tags, "fits_budget": fits})

    trips.sort(key=lambda trip: trip["total_eur"])
    if not trips:
        return {"found": False, "trips": [],
                "what_to_do": "No city matches every limit. Tell the user which limit ruled them out, "
                              "and suggest relaxing one."}
    return {"found": True, "trips": trips}


class NoArguments(BaseModel):
    """For tools the model calls without any arguments."""
    pass


class LogTripArgs(BaseModel):
    """A trip the user already took, to save in their journal."""
    city: str = Field(description="City id of the trip, lowercase, e.g. 'rome' (typos corrected)")
    rating: int = Field(description="The user's rating of the trip, a whole number from 1 to 5 stars")
    review: str | None = Field(description="What the user said about the trip, in their own words, or null if they said nothing")
    start_date: datetime.date | None = Field(description="First day of the trip, or null if the user gave no date")
    end_date: datetime.date | None = Field(description="Last day of the trip, or null if the user gave no end date")
    spent_per_person_eur: float | None = Field(description="Money the user spent on the trip per person, in euros, or null if not said")


def log_trip(args, user_id):
    """Save a trip the user already took. Rules are checked in code first."""
    today = datetime.date.today()
    city_ids = {city.id for city in load_cities()}
    problems = []
    if args.city not in city_ids:
        problems.append(f"{args.city} is not one of our cities")
    if not 1 <= args.rating <= 5:
        problems.append("the rating must be from 1 to 5")
    if (args.start_date is None) != (args.end_date is None):
        problems.append("give both dates, or neither")
    if args.start_date and args.end_date and args.end_date < args.start_date:
        problems.append("the end date is before the start date")
    if (args.start_date and args.start_date > today) or (args.end_date and args.end_date > today):
        problems.append("the dates can't be in the future: this is for trips already taken")
    if args.spent_per_person_eur is not None and args.spent_per_person_eur < 0:
        problems.append("the money spent can't be negative")
    if problems:
        return {"saved": False, "problems": problems,
                "what_to_do": "Nothing was saved. Tell the user what is wrong and ask them to correct it. "
                              "Do not change what they said to make it pass."}

    db.add_trip(
        user_id, args.city, args.rating, (args.review or "")[:500],
        args.start_date.isoformat() if args.start_date else None,
        args.end_date.isoformat() if args.end_date else None,
        args.spent_per_person_eur,
    )
    return {"saved": True, "city": args.city, "rating": args.rating,
            "start_date": args.start_date, "end_date": args.end_date}


class DeleteTripArgs(BaseModel):
    """Which of the user's logged trips to delete."""
    trip_id: int = Field(description="The id of the trip to delete, from list_my_trips. Never guess an id")


def delete_trip(args, user_id, confirm):
    """Delete one of the user's own trips, but only after the user says yes."""
    names = {city.id: city.name for city in load_cities()}
    trip = None
    for row in db.user_trips(user_id):
        if row["id"] == args.trip_id:
            trip = row
    if trip is None:
        return {"deleted": False, "problems": [f"there is no trip with id {args.trip_id} in this user's journal"],
                "what_to_do": "Call list_my_trips to find the right id. Never guess an id."}

    city = names.get(trip["city_id"], trip["city_id"])
    question = f"Delete your trip to {city} ({trip['rating']} stars)? This can't be undone."
    if not confirm(question):
        return {"deleted": False, "note": "The user said no. Nothing was deleted. Do not ask again."}

    db.delete_trip(user_id, args.trip_id)
    return {"deleted": True, "trip_id": args.trip_id, "city": city}


def list_my_trips(args, user_id):
    """The user's logged past trips, newest first, with the ids that delete_trip needs."""
    names = {city.id: city.name for city in load_cities()}
    trips = []
    for row in db.user_trips(user_id):
        trips.append({
            "id": row["id"],
            "city": names.get(row["city_id"], row["city_id"]),
            "rating": row["rating"],
            "review": row["review"],
            "start_date": row["start_date"],
            "end_date": row["end_date"],
            "spent_per_person_eur": row["budget_eur"],
        })
    if not trips:
        return {"trips": [], "note": "This user has not logged any trips yet."}
    return {"trips": trips}


# ---------------------------------------------------------------- the tool list (from the teacher's Week 5 tools.py)

# name: (argument model, function, description). The declarations are built from it.
TOOLS = {
    "find_trips": (TripRequest, find_trips,
                   "Find and price trips from the user's starting city: every city we cover that matches their "
                   "dates, group size, budget, maximum travel time, interests, destination and 'cheaper than' city, "
                   "cheapest first. Use it whenever the user asks where to go or how much a trip would cost."),
    "list_my_trips": (NoArguments, list_my_trips,
                      "List the trips the user has already taken and logged: city, rating 1-5, review, "
                      "dates and money spent, with the id of each trip. Use it when the user asks about "
                      "their past trips, and to find a trip's id before deleting it."),
    "log_trip": (LogTripArgs, log_trip,
                 "Save a trip the user has already taken to their journal: city, rating 1-5, and if they "
                 "said them, a review, dates and money spent. Use it when the user tells you about a past "
                 "trip and wants it saved. Never invent a rating or a review the user did not give."),
    "delete_trip": (DeleteTripArgs, delete_trip,
                    "Delete one trip from the user's journal, by its id. Call list_my_trips first to find the id. "
                    "The user is asked to confirm before anything is deleted; if they say no, do not ask again."),
}


# Tools that work on the logged-in user's own data. They receive user_id from the app, never from the model.
USER_TOOLS = {"list_my_trips", "log_trip", "delete_trip"}

# Tools that destroy what the user already has. They receive confirm() and must get a yes before acting.
ASK_FIRST = {"delete_trip"}

DECLARATIONS = [
    {"type": "function", "name": name, "description": description, "parameters": model.model_json_schema()}
    for name, (model, _, description) in TOOLS.items()
]


def run_tool(name, arguments, confirm, user_id=None):
    """Run one call the model asked for. Every failure comes back as a result; nothing raises."""
    if name not in TOOLS:
        return {"error": f"There is no tool called {name}. The tools are: {', '.join(TOOLS)}."}
    model, function, _ = TOOLS[name]
    try:
        args = model.model_validate(arguments)
    except ValidationError as error:
        problem = error.errors()[0]
        field = ".".join(str(part) for part in problem["loc"]) or "arguments"
        return {"error": f"Invalid {field}: {problem['msg']}. Fix it and call again."}
    try:
        extra = {}
        if name in ASK_FIRST:
            extra["confirm"] = confirm
        if name in USER_TOOLS:
            if user_id is None:
                return {"error": f"{name} needs a logged-in user, and nobody is logged in. Ask the user to log in."}
            extra["user_id"] = user_id
        result = function(args, **extra)
    except Exception as error:
        # A write that failed half-way may or may not have changed the data. Say so,
        # or the agent will repeat it blindly and write it twice.
        return {"error": f"{name} failed: {str(error).rstrip('.')}. If it writes, it may or may not "
                         "have changed the data: read the data again before repeating it."}
    # The API takes a dict of JSON values: wrap anything else, and turn dates into text.
    if not isinstance(result, dict):
        result = {"result": result}
    return json.loads(json.dumps(result, default=str))