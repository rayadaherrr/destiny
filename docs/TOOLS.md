# Destiny – Tools

The tools the agent can call. They all live in `tools.py` and run only through `run_tool()`.

## How every tool works
- **Arguments:** each tool has a Pydantic model. Its JSON Schema is what Gemini reads (`DECLARATIONS`), and `run_tool()` validates Gemini's arguments against it before the tool runs.
- **Failures never crash the chat:** an unknown tool, invalid arguments or an error inside a tool all come back as a result with a sentence the agent can act on.
- **Which user:** tools in `USER_TOOLS` get `user_id` from the logged-in user in the app, never from the model.
- **Asking first:** tools in `ASK_FIRST` get a `confirm(question)` function and do nothing until the user says yes.

| Tool | Reads or writes | Needs a user | Asks first |
|---|---|---|---|
| `find_trips` | reads | no | no |
| `list_my_trips` | reads | yes | no |
| `log_trip` | writes | yes | no |
| `delete_trip` | deletes | yes | **yes** |

---

## find_trips
**Purpose:** find and price trips from the user's starting city: every city that matches their dates, group size, budget, max travel time, interests, destination and "cheaper than" city, cheapest first.

**Parameters:** `TripRequest` (in `schemas.py`): origin, destination, start_date, end_date, people, budget_per_person_eur, max_travel_hours, interests, climate_wanted, cheaper_than.

**Returns:** `{"found": true, "trips": [...]}`: each trip with its cost breakdown, travel hours and mode, tags and `fits_budget`.

**Failures:**
- rules broken (people < 1, budget ≤ 0, only one date, end before start, start in the past) → `found: false` + `problems` + "do not change what the user said"
- origin or destination not one of our cities → `found: false` + the list of our cities
- no city matches every limit → `found: false` + "tell the user which limit ruled them out"

---

## list_my_trips
**Purpose:** show the trips the user has already taken and logged in their journal, newest first. The agent also uses it to find a trip's id before deleting it.

**Parameters:** none (`NoArguments`). The user comes from the app.

**Returns:** `{"trips": [...]}`: each trip with its `id`, city name, rating (1–5), review, start and end dates and money spent per person.

**Failures:**
- the user has no trips yet → `{"trips": [], "note": "This user has not logged any trips yet."}`
- nobody is logged in → error: "needs a logged-in user… Ask the user to log in."

---

## log_trip
**Purpose:** save a trip the user has already taken to their journal, so they can log it just by telling the chatbot.

**Parameters:** `LogTripArgs`: `city` (city id), `rating` (1–5), and, only if the user said them, `review`, `start_date`, `end_date`, `spent_per_person_eur`.

**Returns:** `{"saved": true, "city": ..., "rating": ..., "start_date": ..., "end_date": ...}`

**Failures:** the rules are checked in code before anything is saved. If any are broken, it returns `saved: false` with **all** the problems at once and "do not change what the user said to make it pass":
- the city is not one of ours
- the rating is not 1–5
- only one of the two dates
- the end date is before the start date
- a date in the future (this is for trips already taken)
- negative money

Nobody logged in → error: "needs a logged-in user".

---

## delete_trip
**Purpose:** delete one trip from the user's journal.

**Parameters:** `DeleteTripArgs`: `trip_id`, taken from `list_my_trips`, never guessed.

**Asks first:** yes (`ASK_FIRST`). Deleting can't be undone, so the user is asked, e.g. *"Delete your trip to Porto (5 stars)? This can't be undone."*, and nothing is deleted unless they say yes. It only looks at the logged-in user's own trips, so nobody can delete someone else's.

**Returns:** `{"deleted": true, "trip_id": ..., "city": ...}`

**Failures:**
- the user says no → `deleted: false`, "Nothing was deleted. Do not ask again."
- no trip with that id in this user's journal → `deleted: false` + "Call list_my_trips to find the right id. Never guess an id."
- nobody logged in → error: "needs a logged-in user"
