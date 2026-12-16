# Destiny – Data model

What data Destiny uses, where each part comes from, and the rules that turn it into prices,
travel times and suggestions.

## 1. cities.json – one entry per city (30 cities)

| Field | Meaning | Source |
|---|---|---|
| id | Short lowercase name used everywhere in the code, e.g. `las-palmas` | ours |
| name, country | Display name and country | – |
| lat, lon | Location of the city centre (west of Greenwich is negative) | Shaahir's geo.py / Google Maps |
| description | One line about the city, shown on the cards | written by us |
| avg_night_price_eur | Price per night for a **whole place** (not per person) | first 6 cities: Airbnb averages; Lisbon: Inside Airbnb median for entire homes (Dec 2025); the 23 cities added on 25 Nov: estimates of relative price levels |
| food_per_day_eur | Food per person per day | first 6 cities: 2.5 × Numbeo cheap-meal price, 1 June 2026 (see section 3); other cities: estimate |
| activities_per_day_eur | Activities per person per day | estimate |
| tags | What the city is good for: food, culture, architecture, nightlife, beach, nature | chosen by us |
| climate | Weather in each season (see the rule in section 2) | average daily high temperature of each season |
| seasons | Months with higher (`high`) or lower (`low`) prices; all other months are normal | estimate |

Adding a city means adding one block to `cities.json`; no code changes. The list of city ids
Gemini knows is built from this file, so a new city is understood automatically.

## 2. Climate rule
Average daily high temperature of the season (spring = Mar–May, summer = Jun–Aug,
autumn = Sep–Nov, winter = Dec–Feb):
- 28 °C or more → **hot**
- 22–27 °C → **warm**
- 15–21 °C → **mild**
- below 15 °C → **cold**

For the suggestions (`suggest.py`) the words become numbers: cold 0, mild 1, warm 2, hot 3.

## 3. Pricing rules (`pricing.py`)
Every amount is **per person, for the whole trip**.

| Rule | Value | Why / source |
|---|---|---|
| Season multiplier | high ×1.3, normal ×1.0, low ×0.8 | assumption: prices in busy months are higher |
| Booking multiplier (travel only) | 60+ days before ×0.8; 21+ ×1.0; 7+ ×1.3; last week ×1.6 | assumption: flights and trains get dearer close to the date |
| Stay | night price × season × nights ÷ people | the night price is for the whole place, shared by the group (decided 21 Oct) |
| Travel | one-way cost × 2 (return) × season × booking | return trips only (see limitations) |
| Food, activities | per day × days, where days = max(nights, 1) | a day trip still has one day of food and activities |
| No dates given | 5 nights, normal season, booking ×1.0 | a rough estimate, shown as such |

The multipliers are our own assumptions, not measured values; they are the same for every city.

### Food per day (demo cities)
food_per_day_eur = 2.5 × "Meal at an inexpensive restaurant" (Numbeo), rounded.
2.5 = light breakfast + lunch + dinner (our own assumption).
Source: Numbeo, snapshot 1 June 2026, read via Expatica cost-of-living pages (checked 16 Dec 2026).
Applied to: Porto, Lisbon, Madrid, Rome, Paris, Barcelona. The other cities are still our estimates.

## 4. Travel between any two cities (`travel.py`)
- Distance: straight-line (haversine) distance between the two cities' lat/lon.
- Under 400 km → **train**: hours = km ÷ 90, cost = €0.12 per km.
- 400 km or more → **flight**: hours = 0.75 + km ÷ 800, cost = €50 + €0.027 per km.
- The numbers were fitted to the old hand-made routes from Lisbon (e.g. Lisbon → Porto 274 km, 3.0 h, €33).

## 5. City guides (`data/guides/<city id>.md`)
One Markdown file per city with five sections: Overview, See, Eat, Drink, Areas. The agent
reads a guide through a tool instead of answering from the model's memory. The guides are our
own short text (drafted with an AI assistant and checked by us), with a link to Wikivoyage
for more detail. An import from Wikivoyage (`scripts/import_guides.py`) was tried first and
not used (DEVLOG Step 20).

## 6. User data (`db.py`; MongoDB Atlas planned)
| Table | Fields |
|---|---|
| users | id, username, salted password hash, bio |
| trips | id, user id, city id, rating 1–5, review (≤ 500 characters), start date, end date, amount spent per person |

- The amount spent is shown only to its owner; other travellers see trips and reviews without amounts.
- Passwords are never stored in plain text and never sent to the model.

## 7. Limitations
- Prices are estimates from averages and assumed multipliers, not live prices.
- Travel uses straight-line distance: one mode per route, the same price both ways; routes under 400 km across the sea (e.g. Athens–Mykonos, Dublin–Edinburgh) come out as "train".
- Return trips only; a solo traveller pays the whole apartment.
- 30 cities, all in Europe.