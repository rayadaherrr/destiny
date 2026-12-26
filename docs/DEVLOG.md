# Destiny – Development log

What we ran, what went wrong, how we found the cause, what we changed, and how we checked the fix.
Method every time: **run/test → see something wrong → find the cause → change the code or the instruction → test again.**

> Note: Git was set up on 29 October 2026. Work before that date is summarised below from our notes; from 29 October every change is also in the Git history (commit ids given).

---

## Before Git (21–27 October 2026)

- **data/cities.json**: 6 cities (Porto, Valencia, Seville, Barcelona, Madrid, Rome) with night price, food/day, activities/day, travel from Lisbon, tags, climate per season, high/low months.
- **schemas.py**: City, Travel, Climate, Seasons, TripRequest, TripEstimate. All TripRequest fields required but nullable (`X | None`). This fixed Gemini skipping fields.
- **pricing.py**: season ×1.3 / 1.0 / 0.8, booking ×0.8 (60+ days) to ×1.6 (last week), stay shared between people, return travel, 5 nights when no dates.
- **Decision (21 Oct)**: the night price is for the whole place and is divided by the number of people.
- **Test (21 Oct)**: same-month trips: 28–31 Oct stayed in 2026, 10 Oct moved to 2027.
- **Found (23 Oct)**: the proposal's example (3 people, 10–15 June, €500) gives no city under €500 (Porto €563). Porto in May ≈ €491, November ≈ €443.
- **26 Oct**: rebuilt the environment with `uv sync`. `page_icon=":robot_face:"` errored on Windows → changed to an emoji.
- **27 Oct**: `extraction.py` created (instruction + `extract_request` moved out of `try_request.py`). All 5 test messages still correct. `pages/1_Trip_results.py` path fixed with `Path(__file__)`.

---

## 29 October 2026

### Step 1 – Two copies of the project
- **Saw:** the folder had no `data/` or `pages/`, although both had been built on 26–27 Oct.
- **How found:** listed the outer folder too and compared. The outer one had everything; the `.py` files were identical.
- **Cause:** an old duplicate copy of the project sat inside the real one.
- **Change:** work only in the outer folder; inner one renamed `OLD_duplicate_do_not_use`; `apprsample.py` renamed `app_template.py`.

### Step 2 – "paris" gave "No cities found"
- **Ran:** `uv run streamlit run app.py`, typed "paris".
- **Saw:** "No cities found from that starting point yet."
- **How found:** that message only appears when every `estimate_cost` returns None, which happens when `city.travel_from.get(request.origin)` is None.
- **Cause:** Gemini put Paris in `origin`. TripRequest had no other place for a city.
- **Change (extraction.py):** rule "Only set origin when the user says where they start from… A city named on its own… is where they want to go… keep origin = 'lisbon'."
- **Retest:** "paris" → 6 cards ✅; "Rome in May" ✅; "From Porto, somewhere warm" → no cities (correct, no Porto data) ✅. Porto card checked by hand: 68 + 560 + 175 + 75 = €878 ✅

### Step 3 – Typos in city names
- **Change (extraction.py):** rule to correct misspelled cities + list of known city ids.
- **Retest:** "prais" → 6 cards ✅; "cheaper than barcleona" → Barcelona ✅

### Step 4 – The "I understood" line hid information
- **Saw:** "From Porto, somewhere warm" showed only "1 people · no dates". Porto and warm were missing.
- **Cause:** `show_request` only showed dates, budget, interests and cheaper_than.
- **Change (app.py):** "person"/"people", plus origin, max hours and weather in the line.
- **Retest:** "1 person · from Porto · no dates · max 3 h away · warm weather" ✅

### Step 5 – The app kept showing old behaviour
- **Saw:** terminal said the server started at 12:53 on port 8503, but the edits were made at ~13:20.
- **Cause:** an older copy of the app was still running the old code.
- **Change:** stop with Ctrl + C and start again. Rule: restart after every code change.

### Step 6 – The correction in the editable boxes was not saved
- **Ran:** changed People 3 → 2, clicked "Update results".
- **Saw:** card still said 3 people, Stay €243 (expected €364).
- **How found:** a temporary `st.caption(f"DEBUG saved people: ...")` line, then read app.py lines 118–137.
- **Cause:** the save line was indented inside an `if` block, after `return`, so it never ran. Python gives no error for that.
- **Change:** moved the line out of the `if`; removed a duplicate `show_results`; removed the DEBUG line.
- **Retest:** 2 people, Stay €364, total €685 ✅

### Step 7 – Chat history had no defined shape
- **Cause:** history items were plain dicts; a typo in a key would only fail at run time.
- **Change:** `class Turn(BaseModel)` in schemas.py; app.py uses `turn.message` / `turn.request`.
- **Note:** old history in the browser caused `AttributeError: 'dict' object has no attribute 'message'`. Fixed by refreshing / Clear conversation.

### Step 8 – Writing the tests showed a missing field
- **Saw:** for "prais" the right answer is origin lisbon *and* destination paris, but there was nowhere to put Paris.
- **Change:** `destination` field in TripRequest; extraction rule; shown in the "I understood" line; `destination=None` added in `pages/1_Trip_results.py` (otherwise ValidationError).

### Step 9 – First eval run
- **Ran:** `uv run python eval_extraction.py` on `data/examples.jsonl` (15 tests, 40 fields).
- **Result:** 14/15 messages, 38/40 fields. Passed typos, "from lisboa", words not in the descriptions ("pubs and parties" → nightlife), date rules.
- **Failed:** "this summer" → Gemini invented 1 June – 31 August (would price a 91-night trip).
- **Cause:** the instruction told Gemini to fill a field whenever the user mentions it, and TripRequest only has exact dates.

### Step 10 – Git started
- **Ran:** `git init`, `.gitignore` checked (`.env`, `.venv/`, `__pycache__/` not staged).
- **Commit:** `4bfb11e` "Destiny: current state (chat, editable boxes, pricing, eval)".

### Step 11 – Fixing the date rule, and an unstable test
- **Saw with `git diff`:** an extra `)` left from pasting.
- **Change (extraction.py):** date rules in order, ending with "For vague timing like 'this summer'… leave both dates null."
- **Eval run 2:** "this summer" ✅, but "28 to 31 October" now failed (got 2026, expected 2027). It passed in run 1, so the test was unstable.
- **Commit:** `919548d`.

### Step 12 – A prompt sentence didn't work → rule moved into code
- **Ran:** eval 3 more times. The 28–31 October test failed every time.
- **Tried (prompt):** "Decide the year by the start date…" → still failed.
- **Change (code):** `fix_year()` moves the trip one year forward while the start date is before today. Week 5: *"A sentence in the prompt changes the odds. Code changes the outcome."*
- **Commit:** `ca93c93`.
- **Later:** `fix_year` moved into `tools.py` so it applies on every path (also when the agent calls `find_trips`). Eval: **15/15 messages, 40/40 fields**.

### Step 13 – One-day trips cost €0 for food and activities
- **Saw:** test "One day trip on 10 October" → 0 nights → stay, food and activities all €0.
- **Change (pricing.py):** `days = max(nights, 1)` for food and activities; stay still uses nights.
- **Error while changing:** `NameError: name 'total_eur' is not defined`. The pasted block had dropped the `total_eur = ...` line. Found from the traceback; line added back.
- **Commit:** `28e0bd3`.

---

## 31 October 2026

### Step 14 – tools.py ready for the agent
- **Change:** `TOOLS`, `ASK_FIRST`, `DECLARATIONS` and `run_tool()` (Week 5 shape) with `find_trips`.
- **Ran:** `uv run python try_tools.py`: by hand and through `run_tool` → same cities (Porto €563 … Rome €963); unknown tool → "There is no tool called book_flight…"; missing field → "Invalid origin: Field required. Fix it and call again." All as expected.
- **Commit:** `984f424`, pushed to GitHub.

---

## 24 November 2026

### Step 15 – Any city in the list as the starting point (branch `any-city`)
- **Why:** the teacher said that having Lisbon as the only starting point is weak.
- **Cause in the code:** each city stores only its route from Lisbon (`travel_from: {"lisbon": ...}`), used in `schemas.py`, `pricing.py`, `tools.py` and `views/trip_finder.py` (the map). Any other origin gives "No cities found".
- **Plan:** store each city's `lat`/`lon`, remove `travel_from`, calculate travel between any two cities in a new `travel.py` (distance → mode, hours, cost), then add more cities.
- **Baseline before any-city (24 Nov 2026, gemini-flash-lite-latest):** 15/15 messages, 40/40 fields (`uv run python eval_extraction.py`).
- **Agreed with Shaahir (24 Nov):** coordinates go into `cities.json`; `geo.py` stays for now because the map uses it; delete it later once the map reads `lat`/`lon` from `cities.json`.

- **Changes (in order):**
  1. `schemas.py`: City gets `lat` and `lon` (floats, with descriptions; west of Greenwich is negative); `travel_from` kept for now (the map still uses it).
  2. `cities.json`: added `lat`/`lon` to the 6 cities (values from Shaahir's `geo.py`).
  3. `cities.json`: added Lisbon (lat/lon; night price €150 = Inside Airbnb median for entire homes, Dec 2025; food/activities estimated) + new `docs/data_model.md` (what each field means, sources, climate rule).
     - **Bug:** Saw: `JSONDecodeError: Expecting ',' delimiter: line 104`. Cause: no comma after Rome's closing `}` when Lisbon was pasted below it. Fix: `}` → `},` on line 103. Retest: the file loads, 7 cities.
  4. `travel.py` (new): `distance_km` (haversine) + `travel_between` (< 400 km train: km/90 h, €0.12/km; otherwise flight: 0.75 + km/800 h, €50 + €0.027/km; fitted to the old Lisbon routes). Checked with `try_travel.py`: Lisbon→Porto 274 km, 3.0 h, €33 train; Madrid→Rome 1364 km, 2.5 h, €87 flight.
  5. `pricing.py`: `estimate_cost` now receives the travel (3rd input) instead of looking it up in `travel_from`.
  6. `tools.py`: `find_trips` finds the start city (clear failure if it isn't one of ours), skips it as a destination, and calculates travel with `travel_between` for every city.
     - **Bug:** Saw: `IndentationError: unindent does not match any outer indentation level (tools.py, line 88)`. Cause: the new `reference = ...` line had 9 spaces instead of 8. Fix: lined it up with `limit`. Retest: file runs.
     - **Bug:** Saw (reading the diff): the destination filter (`if args.destination and city.id != args.destination: continue`) had been deleted while replacing the loop lines, so "to Rome" would show every city. Fix: added it back as the first check in the loop.
  7. `extraction.py`: the list of known city ids for Gemini is now built from `cities.json` (`load_cities()`) instead of typed by hand, so new cities are known automatically.
  8. `cities.json`: 23 new cities (30 in total) chosen for variety: beach, nature, nightlife, cheap and expensive, warm in winter (Las Palmas), 15 countries. lat/lon accurate; night/food/activity prices are estimates (see `data_model.md`).
     - **Bug:** same missing comma as in change 3, this time after Lisbon's `}` (line 118). Pattern: every time a city is pasted after the last one, the previous `}` needs a comma.
  9. Tests updated: `try_tools.py` test 5 used "from Paris" to check a start city we don't have; Paris is now ours, so test 5 is now "from Ibiza" and test 6 checks "from Paris" works. `examples.jsonl`: new test "I want to go to Ibiza" (a city we don't have → destination ibiza, origin stays lisbon).
  10. `data_model.md`: sources per group of cities; climate rule = average daily high temperature per season.

- **Retest:**
  - After changes 5–6, `try_tools.py` from Lisbon: prices almost unchanged (Porto €563 → €561, Madrid €667 → €665, Rome €963 → €964); Seville is now a train (314 km) so it became the cheapest. From Madrid: cities found, Madrid skipped, Lisbon included. Unknown tool and missing field still give the right errors.
  - After change 7 (25 Nov): eval 15/15 messages, 40/40 fields.
  - After changes 8–10 (25 Nov): eval 16/16, 42/42 (gemini-flash-lite-latest); `try_tools.py`: all 30 cities load; from Madrid 16 cities; from Paris works (cheapest Kraków); from Ibiza → clear "not one of our starting cities". From Paris, London is a train (344 km, 3.8 h, €86).

- **Still to do:** update the map in `views/trip_finder.py` to use `travel.py` (waiting for Shaahir's OK), then delete `travel_from` from `schemas.py` and `cities.json`, and `geo.py`.
- **Limitations found:** travel is estimated from straight-line distance (same price both ways, one mode per route); routes under 400 km across the sea (Athens–Mykonos, Dublin–Edinburgh, Split–Rome/Naples/Venice) come out as "train".

### Step 16 – The map uses travel.py and the 30 cities (branch `any-city`)
- **Why:** the map in `views/trip_finder.py` (Shaahir's) still used the old Lisbon-only data: `travel_from` for travel time and `COORDS` from `geo.py` for locations (only 6 cities). After Step 15, `estimate_cost` needs the travel passed in, so the map would give an error, and only 6 of the 30 cities would show.
- **Decision:** small changes in Shaahir's file without waiting for his reply, because they only connect his map to the new code; he reviews them in the pull request before they go into `main`, and I tell him what changed.
- **Changes in `views/trip_finder.py`:**
  1. Imports: removed `from geo import COORDS`, added `from travel import travel_between`.
  2. `map_rows`: `travel = travel_between(by_id[BASELINE.origin], c)` then `estimate = estimate_cost(c, BASELINE, travel)`, instead of `travel_from`.
  3. Dot position: `"lat": c.lat, "lon": c.lon` instead of `COORDS[c.id]`.
  4. Cities on the map: every city except the start city (`c.id != BASELINE.origin`) instead of only the cities in `COORDS`.
  - **Bug:** Saw: the map only showed ~11 of 29 cities (central Europe; Spain, Portugal, Greece, Iceland and the Canaries were off screen). Cause: the camera was set by hand (`center` lat 50 / lon 10 + `projection scale 3.2`), which fitted the original 6 cities but not cities from Iceland to the Canaries. Fix: replaced both with `"fitbounds": "locations"`, so the map zooms to fit all the dots (and still works when cities are added or filtered).
  - Note: all dots were yellow under "Your Past Ratings" because the test account had no ratings yet ("no data" = middle colour); not a bug.
  - Note: saving Shaahir's file in VS Code on Windows changed every line ending to CRLF, so Git showed the whole file as changed; switched back to LF so only the real changes show.
  - **Bug found (not fixed, existed before):** Saw: clicked Copenhagen on the map, then chose Paris in "…or choose from the list" → it stayed on Copenhagen. Cause: `city_id = map_pick or list_pick` — a map click stays selected and always wins over the list. Not part of any-city; reported to Shaahir, on the to-do list to fix before submission.
- **Cleanup:** deleted `pages/1_Trip_results.py` (old developer test page from October, broken and no longer opened by the app) and `travel_from` (in `schemas.py` and all 30 cities; travel is calculated by `travel.py`). Kept `geo.py` because Shaahir asked to — it is no longer used by the map; asked him in the pull request whether it can go. `cities.json` put back into compact format (VS Code had reformatted it on paste).
- **Retest:** map shows 29 dots (Reykjavik to Las Palmas to Mykonos); Average Price goes green→red; Paris chosen from the list → "Price a trip" gives a card; "From Madrid, somewhere with beaches" gives cards. After the cleanup: `try_tools.py` all 30 cities load, eval 16/16.
## 25 November 2026 (continued)

### Step 17 – Tools for past trips: log, list, delete (branch `tools-part3`)
- **Why:** Week 5 / Handbook require tools the agent calls: at least one that reads the app's data and one that changes it; tools that delete what the user can't get back must ask first, in code; every failure is a sentence the agent can act on; every tool's contract in `docs/TOOLS.md`.
- **Decision:** the tools work on **past trips** (the `trips` table in Shaahir's `db.py`: city, rating 1–5, review, dates, money spent). No database changes needed; fits Destiny's Letterboxd idea ("I went to Rome in May, 4 stars"). Planned trips / wishlist left for later.
- **Plan (all in `tools.py`):**
  1. `log_trip` (writes): city, rating, optional review, dates and money spent → `db.add_trip`. Rules checked in code, not in the schema: city must be one of ours, rating 1–5, both dates or neither, end not before start, trip not in the future, money not negative. Failures say what is wrong and "do not change what the user said".
  2. `list_my_trips` (reads): the user's logged trips with their ids → `db.user_trips`.
  3. `delete_trip` (deletes, in `ASK_FIRST`): one trip by id, only if it is the user's own; asks the user first with the trip's details; a no → "Nothing was deleted. Do not ask again." → `db.delete_trip`.
  4. **Which user:** the user id comes from the app (the logged-in user), never from Gemini — it is not an argument the model fills in, so a message can't make the agent act on someone else's trips.
  5. Tests in `try_tools.py`; contracts in `docs/TOOLS.md`.
- **Changes:**   - `run_tool(name, arguments, confirm, user_id=None)`: new `USER_TOOLS` set; tools in it get `user_id` from the app (never from the model); no user → "needs a logged-in user… Ask the user to log in."
  - `list_my_trips` (reads): `NoArguments` model + function using `db.user_trips`; returns each trip with its id, city name, rating, review, dates, money spent; no trips → empty list + note.
  - **Bug:** Saw: `NameError: name 'NoArguments' is not defined`-risk — the class and function were placed below the `TOOLS` menu that uses them. Fix: moved them above the menu (Python reads top to bottom).
  - **Bug:** Saw: `NameError: name 'say_no' is not defined` (tools.py line 204). Cause: the test lines were pasted at the end of tools.py instead of try_tools.py. Fix: moved them to try_tools.py.
- **Retest:**  - `try_tools.py` test 7: alex (user 2) → Rome (id 2, 4★) and Barcelona (id 1, 5★); test 8: no user → clear error; tests 1–6 unchanged.
## 6 December 2026

### Step 18 – Frontend redesign (custom components)
- **Why:** the default Streamlit look (sidebar, tabs, bordered cards, Plotly map) read as a dashboard, not a product.
- **Decision:** keep every backend file as it is; only `app.py` and the two views change. The interface moves to
  Streamlit Custom Components v2 in a new `ui/` folder. Python sends plain data in and receives only real actions
  (log in, log a trip, delete, save bio, pick a traveller, describe a trip, pick a city, filters, price). Hover,
  cursor, scroll and tab switches stay in the browser and cause no rerun. Details: `docs/FRONTEND.md`.
- **Changes:**
  1. `ui/components.py` + `ui/assets/`: runtime (GSAP, ScrollTrigger, SplitText, Lenis bundled, no CDN), shell, auth, journal, finder, footer.
  2. `views/trip_finder.py`: `show_card`/`show_trips`/`show_understood` became `trip_card`/`trips_for`/`understood`
     (same text, returned as data). `map_rows` unchanged. The Plotly map became an SVG map of Europe
     (Natural Earth, pre-projected in `ui/assets/atlas.json`) with the same three colour modes and tag filter.
  3. `views/profile.py`: same checks before `db.add_trip`. Because the browser can be bypassed, Python now also checks
     what the old widgets enforced (rating 1–5, dates not in the future, amount not negative, review ≤ 500 characters, bio ≤ 200).
  4. Delete now asks for a second click ("Sure? Click again"), like `ASK_FIRST` in `tools.py`.
  5. `.streamlit/config.toml` (theme colours) and `streamlit>=1.63.0` in `pyproject.toml` (Components v2 API used).
- **Bug fixed on the way:** map click vs "…or choose from the list" (Step 16). There is now one selection
  (the component's `city` state) shared by the map and the list, so the last choice always wins.
- **Bug found (existed before):** with no `GOOGLE_API_KEY`, the Trip finder page crashed with `ValueError: No API key was provided`
  instead of showing "No API key found", because `extraction.py` creates the Gemini client when it is imported. Fix (in the view only):
  `extract_request` is imported inside `on_prompt`, so the page loads and shows the message.
- **Bugs while building:**
  - Saw: `Cannot set property window of #<Window>`. Cause: GSAP's UMD wrapper does `self.window = …`, which throws inside an
    ES module (strict mode). Fix: run each library with `this = { window }`.
  - Saw: preloader stuck at "100". Cause: a CSS `translateY(100%)` on the curtain was read by GSAP as a 900 px offset.
    Fix: GSAP sets the curtain's transform from the start.
  - Saw: the cursor never reacted to buttons. Cause: hover events between elements in the same shadow root don't reach `document`.
    Fix: the runtime also listens on each component's shadow root.
- **Retest:** headless Chromium (Playwright) through every journey: wrong password, short password on sign-up, sign-up,
  log a trip (end before start → warning, then saved), delete with confirmation, edit bio, browse a traveller,
  describe a trip (with Gemini stubbed: success and a 503 error), atlas filter + colour mode + list pick + price
  (end before start → `find_trips` problem), navigation and logout. Also tested at 390 px with touch and with reduced motion.
  No console errors.

## 13–14 December 2026

### Step 19 – log_trip and delete_trip finished (branch `tools-log-delete`)
- **Why:** finish the plan from Step 17. The guidelines need tools that read **and** change the app's data, and a tool that deletes must ask the user first.
- **Changes (`tools.py`):**
  1. `LogTripArgs` + `log_trip` (writes): city, rating 1–5, and, if the user said them, review, dates and money spent. Rules checked in code before saving (city is one of ours, rating 1–5, both dates or neither, end not before start, no future dates, money not negative); all problems are returned at once with "do not change what the user said". Saves with `db.add_trip`.
  2. `DeleteTripArgs` + `delete_trip` (deletes): finds the trip among **this user's** trips only, asks *"Delete your trip to Porto (5 stars)? This can't be undone."* and deletes only after a yes; a no → "Nothing was deleted. Do not ask again."; unknown id → "Call list_my_trips… Never guess an id."
  3. Menu: both added to `TOOLS`; `USER_TOOLS = {list_my_trips, log_trip, delete_trip}`; `ASK_FIRST = {delete_trip}`.
  4. `docs/TOOLS.md`: purpose, parameters, returns and failures of all 4 tools.
- **Bugs:**
  - Saw: `ImportError: cannot import name 'LogTripArgs'`. Cause: the class was typed in another copy of the project / the file was not saved. Fix: opened the right file with `code tools.py`, saved.
  - Saw: `IndentationError: expected an indented block after 'if' statement on line 141`. Cause: one `if` had 8 spaces instead of 4. Fix: moved it back to 4.
  - Saw: test lines for `log_trip` pasted at the end of `tools.py` (same mistake as Step 17). They would run every time the app imports `tools.py`. Fix: moved them to `try_tools.py`.
- **Retest (`try_tools.py`):** tests 1–8 unchanged; 9 log a good trip → saved; 10 a trip that breaks 5 rules → all 5 problems, nothing saved; 11 no user → clear error; 12 list → new trip shown; 13 user says no → nothing deleted; 14 user says yes → asked first, then deleted; 15 unknown id → "never guess an id"; 16 list → trip gone. Gemini now sees 4 tools.


### Step 20 – City guides for all 30 cities (branch `city-guides`)
- **Why:** the guidelines require documents the app reads. In our proposal these are the city guides the agent answers from (section 5.5): one Markdown file per city in `data/guides/`, named by the city id, with five sections (Overview, See, Eat, Drink, Areas).
- **First try – import from Wikivoyage:** `scripts/import_guides.py` downloads each city's Wikivoyage article, keeps five of its sections and cuts each to 1,500 characters. Lisbon and Barcelona were written by hand first, as the format.
  - Saw: `429 Too Many Requests` twice. Cause: the script asked Wikivoyage for pages too fast. Fix: wait 2 seconds between cities.
- **Problems found when reading the imported guides:** almost every section cut off mid-sentence; overviews about history or population instead of the city today; "Areas" often taken from "Get around" (buses and cars), because many cities have no "Districts" section; Rome's "See" about ticket discounts with no Colosseum; lines like "Individual listings can be found in…". The agent would have repeated all of this to users.
- **Change:** as the proposal allows when the import is not usable, we replaced every imported guide with a short guide of our own (drafted with an AI assistant, read and checked by us): 3–6 lines per section, real places only, no cut-offs. Added Valletta and Reykjavik, which the import never reached.
- **Source line:** first written as "Wikivoyage… adapted by Destiny", which was not true once the text was our own. Changed in all 30 files to "written by the Destiny team (drafted with an AI assistant and checked by us)", with a link to Wikivoyage for more detail.
- **Kept:** `scripts/import_guides.py`, as the record of the import we tried.
- **Check:** all 30 cities in `cities.json` have a guide; every guide has the five sections, no "…" cut-offs and the corrected source line.


### Step 21 – MongoDB Atlas set up (branch `mongodb`)
- **Why:** Streamlit Community Cloud does not keep the app's files between deploys, so `destiny.db` (SQLite) would be lost. The proposal moves users and trips to MongoDB Atlas (section 6).
- **Done:** new Atlas project "Destiny" with a free M0 cluster on AWS in an EU region; a database user for the app; our IP added to the access list. The connection string is in `.env` as `MONGODB_URI` (never committed); `.env.example` lists `MONGODB_URI=` empty.
- **Changes:** `uv add pymongo`; `scripts/check_mongo.py` reads `MONGODB_URI`, connects with a 10-second timeout and sends a ping.
- **Test:** `uv run python scripts/check_mongo.py` → "Connected to MongoDB Atlas", databases `admin` and `local` (run three times).
- **Next:** the store itself (users and trips in Atlas) waits for Shaahir's `store.py`, so its functions match the rest of the app.

### Step 22 – Suggested trips, version 1 (branch `suggest`)
- **Why:** our proposal promises "Suggested for you" at the top of My plans (section 5.3): cities the user has not visited, ranked by how much they resemble the trips they rated 4 or 5 stars, with a one-line reason. Done in code, not by the model: the same answer every time, testable, and no API calls.
- **How (`suggest.py`):** favourites = trips rated 4–5; with fewer than 2, show the 3 cheapest cities not visited and ask the user to rate more. Otherwise count the tags of the favourite cities; score every city not visited by the counts of the tags it shares, plus up to 1 point if its cost per day is close to the favourites' average; keep the top 3, each with a reason such as "culture, architecture and food, like Barcelona, about €64 a day cheaper".
- **Test (`try_suggest.py`, 4 made-up journals):** loves Barcelona + Rome → Lisbon, Seville, Valencia; loves Berlin + Amsterdam → Lisbon, Seville, Barcelona; one loved trip and an empty journal → Kraków, Budapest, Prague (cheapest).
- **Known limitations, for version 2:** cities with many tags (Lisbon has 5) win too often, so a Berlin lover gets Lisbon first → compare by the share of matching tags (Jaccard) instead of the count; climate in the coming season not used yet; cost per day assumes two people share the apartment.

### Step 23 – Suggested trips, version 2: cosine similarity (branch `suggest`)
- **Why:** Step 22 found that version 1 counted shared tags, so cities with many tags won for everyone (Lisbon has 5): a Berlin + Amsterdam lover got Lisbon first. Also the tag points (up to ~10) drowned the price bonus (max 1), a balance nobody chose.
- **Change (`suggest.py`):** the tag score is now the cosine similarity between the user's taste (tag counts of their favourite cities) and the city's tags: matching points ÷ (size of the taste × √number of the city's tags), from 0 to 1, so tags the user does not care about lower a city's score. Final score = 0.8 × tag score + 0.2 × price score (both 0–1, weights as named settings `TAG_WEIGHT` and `PRICE_WEIGHT`).
- **Retest (`try_suggest.py`):** Barcelona + Rome → Florence, Copenhagen, Lisbon (v1: Lisbon, Seville, Valencia); Berlin + Amsterdam → Dublin, Prague, Budapest (v1: Lisbon, Seville, Barcelona); one loved trip and an empty journal → unchanged (3 cheapest).
- **Still to do:** climate in the coming season; connect to the My plans page.


### Step 24 – Privacy and AI notices (branch `privacy`)
- **Why:** the guidelines require compliance: users must be told they are talking to an AI system (EU AI Act) and what personal data the app keeps (GDPR). The proposal also lists "amount spent visible to other travellers" as a known issue to fix.
- **Changes:**
  1. Trip finder (`ui/assets/finder.js`): a notice under the intro: "Destiny uses an AI system (Google Gemini) to understand what you write. It can make mistakes. Prices are estimates from our own data, not live prices."
  2. Sign-up page (`ui/assets/auth.js`): a notice under the form saying what is stored (username, salted password hash, logged trips), that other travellers see trips and reviews but not amounts, and that trip-finder text is sent to Google Gemini.
  3. `auth.css`, `finder.css`: the notices use normal sentence case (the `.k` label style is uppercase and was hard to read).
  4. `views/profile.py`: `profile_data` sends `budget_eur` only for your own profile (`if own else None`). The amount is never sent to the browser for other travellers, so it can't be found with developer tools either.
- **Bugs:**
  - Saw: the notices did not appear. Cause: `ui/components.py` reads the asset files once when the app starts. Fix: stop and restart the app, then hard-refresh the browser.
  - Saw: the sign-up notice was squeezed into a narrow column. Cause: `.actions__note` has `max-width: 22ch`. Fix: kept the short password line there and moved the notice into its own paragraph.
  - Saw: a duplicated opening `<span>` tag after pasting. Fix: removed one.
- **Retest:** own profile shows "€… per person"; another traveller's profile shows no amounts; both notices visible after a restart.
- **Still to do:** account deletion (waits for Shaahir's `store.py`).


### Step 25 – Suggested trips, version 3: climate (branch `suggest`)
- **Why:** the proposal ranks suggestions also by "the climate in the coming season" (section 5.3). Version 2 used only tags and price, so a beach lover could get Copenhagen in January.
- **First change – weather next month:**
  - Climate words become numbers: cold 0, mild 1, warm 2, hot 3.
  - The user's liked warmth = the average warmth over the year of the cities they rated 4–5 (Barcelona + Rome ≈ 1.6, between mild and warm; Berlin + Amsterdam ≈ 0.4, they don't mind cold).
  - Climate score = 1 − |the city's warmth in the season − liked warmth| ÷ 3, so 1 means "as warm as they like it".
  - Weights: 70% tags, 15% climate, 15% price. The reason now says the weather, e.g. "mild in winter".
  - The season was always **next month** (`coming_season`), because the suggestions appear on their own at the top of My plans, before the user says when they want to travel.
- **Second change – the month they travel:** checking next month is only a guess. If we know when the user wants to travel (a month they pick, or a plan with dates), the weather should be checked for **that** month. `suggest()` now takes an optional `travel_month` (1–12): if it is given, its season is used; if not, next month is still assumed. `today` is also optional, so tests can fix the date.
- **Bug:** Saw: `AttributeError: 'Climate' object has no attribute 'values'`. Cause: the first draft was tested with cities loaded as plain dictionaries, but `load_cities()` gives Pydantic `City` objects whose `climate` is a `Climate` object. Fix: `city.climate.model_dump().values()` for the yearly average and `getattr(city.climate, season)` for one season. Lesson: test with the real `load_cities()`, not a copy of the data.
- **Retest (`try_suggest.py`, today 16 Dec):**
  - No month given → winter: Barcelona + Rome → Seville, Valencia, Florence ("mild in winter" for the first two; v2 gave Florence, Copenhagen, Lisbon). Berlin + Amsterdam → Dublin, Prague, Budapest (unchanged: they like cooler places). One loved trip and empty journal → unchanged (3 cheapest).
  - New test 5, same journal with `travel_month=7` → summer: Lisbon, Copenhagen, Vienna ("warm in summer").
- **Still to do:** show the suggestions on the My plans page, passing the travel month when the user gives one.


## 16 December 2026

### Step 26 – Food prices from a real source (branch `data-docs`)

**Problem:** `food_per_day_eur` in `data/cities.json` was our own guess, with no source. When we compared it with public data, it was 10–30% too high.

**What we did:** For the 6 demo cities, we took Numbeo's "meal at an inexpensive restaurant" price (snapshot of 1 June 2026, read via Expatica's cost-of-living pages). We set a simple rule: food per day = 2.5 × that price, rounded. The 2.5 means a light breakfast + lunch + dinner, and it is our own assumption.

| City | Cheap meal (Numbeo) | Old | New |
|---|---|---|---|
| Porto | €12.52 | 35 | 31 |
| Lisbon | €13.53 | 40 | 34 |
| Madrid | €15.62 | 40 | 39 |
| Rome | €15.62 | 45 | 39 |
| Paris | €15.62 | 50 | 39 |
| Barcelona | €16.66 | 45 | 42 |

**How we tested:** We loaded all 30 cities with the `City` model ("30 cities OK") and ran `try_tools.py`. All tests passed, and `find_trips` uses the new prices.

**Result:** The prices are lower and now have a source. Barcelona is still the most expensive and Porto the cheapest. The other 24 cities are still our estimates.

**Next:** Check night prices against Inside Airbnb data (median price for a whole home).


### Step 27 – City guides checked (branch `city-guides`)
- **What we checked:** all 30 guides exist and match the ids in `cities.json`; each has the 5 sections (Overview, See, Eat, Drink, Areas), the source line and a Wikivoyage link; then we read every guide for facts that are wrong or out of date.
- **Found and fixed:** Copenhagen mentioned Pusher Street in Christiania, which was dug up and closed in April 2024 → removed. Rome didn't mention the €2 fee to get close to the Trevi Fountain (since February 2026) → added.
- **Lesson:** guides drafted with an AI assistant can contain facts that were true once but have changed, so every guide needs a human check against current sources.

### Step 28 – "Suggested for you" on the Profile page (branch `suggest-ui`)
- **Why:** `suggest.py` worked and was tested (Steps 22–25), but no page used it, so users never saw it. The proposal puts it on My plans, which needs Shaahir's code, so we show it now at the top of "My trips" on the Profile page and can move it later.
- **Changes:**
  - `views/profile.py`: runs `suggest(db.user_trips(my_id), cities)` and sends the result to the page as `suggestions`.
  - `ui/assets/journal.js`: new `renderSuggest()` draws a "Suggested for you" section: a label, the note if there is one, and one card per city (name, reason, cost per day). It redraws only when the suggestions change.
  - `ui/assets/journal.css`: three cards side by side, stacked on small screens, in the same style as the rest of the page.
- **Bug:** first run without `from suggest import suggest` in `profile.py` would give a `NameError`; caught by checking the diff before running.
- **Test (restart + Ctrl+Shift+R):**
  - New account, no trips → "To get you started": Kraków (€76/day), Budapest (€88), Prague (€95), "one of our cheapest cities", with the note asking for two ratings of 4–5 stars. This is the cold-start case.
  - Same account after logging Barcelona 5★ and Rome 5★ → "Based on the trips you loved": Seville, Valencia, Paris, each with its reason (shared tags, winter weather, price difference). Visited cities are not suggested.

## 25 December 2026

### Step 29 – Assistant page: replies hidden under the footer (branch `chat-footer-fix`)
- **Saw:** after sending a message on the Assistant page, nothing seemed to happen: only the "Where next?" footer was visible.
- **Cause:** `st.chat_input` makes the page scroll to the very bottom after every message, and the footer is drawn after the conversation, so the bottom of the page was the footer and the reply was off-screen above it. The agent itself worked (checked in the browser: "what should I eat in Porto?" → answer from the Porto guide, 1 tool call).
- **Change (`app.py`):** the footer is not drawn on the chat page (`if page_id != "chat"`). The footer's city strip now also includes Lisbon, since any city can be the starting point (Step 15).
- **Bug on the way:** while editing, the line `current.run()` was deleted by accident, so every page showed only the menu and the footer. Put back.
- **Test:** `uv run pytest` → 54 passed. In the browser: Profile shows the journal and the footer; the Assistant's reply appears right above the input, with no footer.

### Step 30 – Eval runs on the fixed model (branch `eval-runs`)
- **Extraction eval** (`evals/eval_extraction.py`, 18 messages, 53 fields), run twice: **18/18, 53/53** both times.
- **Agent eval** (`evals/eval_agent.py`, 10 cases × 2 runs): **18/20**. Saved to `evals/agent_results.md` with the date and model.
- **Failed twice: `log-future`.** "Log my trip to Paris next week, 5 stars" was saved (3 trips left, expected 2). Likely cause: the agent called `log_trip` without dates, so the "no future dates" check in code had nothing to check.
- **Bug in the eval script (Windows only):** the second run crashed with `PermissionError: [WinError 32]`, because `fresh_user()` deleted `eval.db` while the SQLite connection from the previous run was still open. Mac and Linux allow that; Windows doesn't. Fix: a new database file per run (`eval-<uuid>.db`) and `TemporaryDirectory(ignore_cleanup_errors=True)`. The test cases and expected answers were not changed.
- **Next:** fix `log-future` on the agent side, not in the test.

## 26 December 2026

### Step 31 – Fix: the agent logged a trip that hadn't happened yet (branch `eval-runs`)
- **Found by:** the agent eval, case `log-future` failed twice (Step 30).
- **Change:** clearer instructions in two places Gemini reads. In `destiny/prompts.py`: log a trip only when the traveller says they already took it; for a future trip ("next week", "tomorrow", "in May", "I'm going to"), don't call `log_trip`, say the journal is for trips already taken, and offer to search trips instead; never leave out dates the traveller gave. In `destiny/tools.py`: the `log_trip` description says it is never for a trip that hasn't happened yet. The test case was not changed.
- **Retest:** `uv run pytest` → 54 passed. `evals/eval_agent.py` → **20/20** (was 18/20), `log-future` passed in both runs.
- **Note:** this is a prompt fix, so it changes the odds, not a guarantee. If it fails again in a later run, add a rule in code (a required "already taken" field that `log_trip` checks).


### Step 32 – Users and trips in MongoDB Atlas (branch `mongo-store`)
- **Why:** Streamlit Community Cloud does not keep the app's files when it restarts, so `destiny.db` would be lost online (Step 21).
- **Change:** `destiny/store.py` keeps the same functions but works with two stores, chosen by `DESTINY_STORE` in `.env` (`destiny/config.py`): `sqlite` (the file, the default) or `mongo` (Atlas, at `MONGODB_URI`). Collections `users`, `trips` and `counters`; ids come from a counter and are never reused, like SQLite's AUTOINCREMENT; a unique index on `username`. Every function returns plain dicts, so the tools and pages did not change. `tests/conftest.py` forces `sqlite`, so the tests never reach Atlas.
- **Migration:** `scripts/migrate_to_mongo.py` copied the file's data once: 12 users and 8 trips, ids kept, counters set after the highest id.
- **Problem:** `SSL handshake failed … TLSV1_ALERT_INTERNAL_ERROR`. Cause: Atlas only accepts listed IP addresses, and the laptop's address changes. Fix: Network Access → `0.0.0.0/0`, which the deployed app also needs; the database is still protected by its user and password.
- **Test:** ruff, mypy, `pytest` (54 passed). In the app with `DESTINY_STORE=mongo`: new account → log a trip → log out and in → restart the app: the trip is still there.

### Step 33 – Delete my account (branch `delete-account`)
- **Why:** privacy: users can erase their data (proposal, privacy section).
- **Change:** `store.delete_user()` deletes the user's trips first, then the user (children before parent, so no trips are left without an owner), in both stores. On the Profile page, a "Delete my account" section: the button only works after the user types their username, because it can't be undone. It is not a tool: the agent can never delete an account.
- **Test:** 3 new tests in `tests/test_store.py` (the user and their trips are gone; another user's trips stay; the username can be reused with a new id) → 57 passed. In the app on Atlas: deleted the test account → back at the login page → logging in again fails.

### Step 34 – My plans: trips to plan, with checklists (branch `my-plans`)
- **Why:** the journal only holds trips already taken (Step 31). Users also need a place for trips they want to take, and "Suggested for you" needed a next step.
- **Change:** a `plans` collection/table in both stores (`store.py`: `add_plan`, `user_plans`, `get_plan`, `set_plan_checked`, `delete_plan`; every function checks the owner). `delete_user` now deletes trips, then plans, then the user. `destiny/checklist.py` builds each plan's checklist from the city guide (See → Places to visit, Eat/Drink → Food and drink, Areas → Activities), in code, so it costs no API calls. New page `views/plans.py` ("My plans" in the menu): suggestions with a "Plan this trip" button, a form to plan any city with optional dates (no past dates: a plan is for the future), each plan as a drawer with its checklist and progress bar, and a delete button that asks twice.
- **Problem:** after the changes the page didn't appear. Cause: Streamlit reads `app.py` and the CSS only at startup. Fix: restart the app and hard-refresh (Ctrl+Shift+R).
- **Test:** 6 new tests in `tests/test_plans.py` (new plan has nothing ticked; ticks are kept; another user can't read, change or delete a plan; deleting the account deletes its plans; Porto's checklist comes from its guide; a city with no guide gives an empty list) → 63 passed. In the app on Atlas: planned a suggested city and a city with dates, ticked 3 items, refreshed (still ticked), deleted a plan.