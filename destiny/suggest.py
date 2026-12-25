"""
Suggested trips: cities the user has not been to yet, ranked by how much they look like
the trips they rated 4 or 5 stars.

A small content-based recommender, done in code and not by the model, so the answer is
the same every time, can be tested, and costs no API calls.
Version 3: cosine similarity of tags (70%) + similar weather in the season they travel (15%)
+ a similar price level (15%).
"""

import datetime
import math
from collections import Counter

MIN_FAVOURITES = 2  # with fewer loved trips there is nothing to learn from
TOP = 3  # how many suggestions to show
TAG_WEIGHT = 0.7  # how much the match of tags counts
CLIMATE_WEIGHT = 0.15  # how much similar weather in the travel season counts
PRICE_WEIGHT = 0.15  # how much a similar price level counts

WARMTH = {"cold": 0, "mild": 1, "warm": 2, "hot": 3}  # the climate words from cities.json, as numbers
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


def daily_cost(city):
    """Rough cost per person per day: half the night price (two people share), food and activities."""
    return city.avg_night_price_eur / 2 + city.food_per_day_eur + city.activities_per_day_eur


def coming_season(today):
    """The season of next month: what the weather will be like if they travel soon."""
    next_month = today.month % 12 + 1
    return SEASONS[next_month]


def average_warmth(city):
    """How warm a city is over the whole year, from 0 (cold) to 3 (hot)."""
    return sum(WARMTH[weather] for weather in city.climate.model_dump().values()) / 4


def nice_list(words):
    """['food', 'beach', 'culture'] -> 'food, beach and culture'."""
    if len(words) == 1:
        return words[0]
    return ", ".join(words[:-1]) + " and " + words[-1]


def reason(shared, like, city, season):
    """One line saying why: the tags it shares with a loved city, its weather, and how its price compares."""
    text = f"{nice_list(shared[:3])}, like {like.name}; {getattr(city.climate, season)} in {season}"
    difference = round(daily_cost(city) - daily_cost(like))
    if difference <= -10:
        text += f", about €{-difference} a day cheaper"
    elif difference >= 10:
        text += f", about €{difference} a day more"
    return text


def suggest(trips, cities, top=TOP, today=None, travel_month=None):
    """trips: the user's logged trips (each with 'city_id' and 'rating'). cities: the City list.
    travel_month: 1-12 if we know when they want to travel; otherwise we assume next month.
    today: only for tests; normally today's date."""
    today = today or datetime.date.today()
    # the season they will travel in: the month they gave us, or next month if we don't know
    season = SEASONS[travel_month] if travel_month else coming_season(today)
    by_id = {city.id: city for city in cities}
    visited = {trip["city_id"] for trip in trips}
    favourites = [
        by_id[trip["city_id"]] for trip in trips if trip["rating"] >= 4 and trip["city_id"] in by_id
    ]

    # 1. Not enough loved trips yet: show the cheapest cities they have not visited
    if len(favourites) < MIN_FAVOURITES:
        cheapest = sorted((city for city in cities if city.id not in visited), key=daily_cost)[:top]
        return {
            "based_on_journal": False,
            "note": "Rate at least two trips with 4 or 5 stars to get suggestions based on your taste.",
            "suggestions": [
                {
                    "city_id": city.id,
                    "city": city.name,
                    "per_day_eur": round(daily_cost(city)),
                    "reason": "one of our cheapest cities",
                }
                for city in cheapest
            ],
        }

    # 2. What they love: their tags, their usual price level, and how warm they like it
    liked = Counter(tag for city in favourites for tag in city.tags)
    target = sum(daily_cost(city) for city in favourites) / len(favourites)
    liked_warmth = sum(average_warmth(city) for city in favourites) / len(favourites)
    taste_size = math.sqrt(
        sum(count * count for count in liked.values())
    )  # how "big" the user's taste is, for cosine

    # 3. Score every city they have not visited
    scored = []
    for city in cities:
        if city.id in visited:
            continue
        shared = sorted((tag for tag in city.tags if tag in liked), key=lambda tag: -liked[tag])
        if not shared:
            continue
        tag_score = sum(liked[tag] for tag in shared) / (
            taste_size * math.sqrt(len(city.tags))
        )  # cosine: 0 to 1
        price_score = 1 - min(abs(daily_cost(city) - target) / target, 1)  # 1 = same price level, 0 = far off
        climate_score = (
            1 - abs(WARMTH[getattr(city.climate, season)] - liked_warmth) / 3
        )  # 1 = as warm as they like it
        scored.append(
            (
                TAG_WEIGHT * tag_score + CLIMATE_WEIGHT * climate_score + PRICE_WEIGHT * price_score,
                city,
                shared,
            )
        )

    # 4. Best first, keep the top ones, each with its reason
    scored.sort(key=lambda item: item[0], reverse=True)
    suggestions = []
    for score, city, shared in scored[:top]:
        like = max(favourites, key=lambda fav: len(set(fav.tags) & set(shared)))
        suggestions.append(
            {
                "city_id": city.id,
                "city": city.name,
                "score": round(score, 2),
                "per_day_eur": round(daily_cost(city)),
                "reason": reason(shared, like, city, season),
            }
        )
    return {"based_on_journal": True, "suggestions": suggestions}
