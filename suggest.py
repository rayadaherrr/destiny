"""
Suggested trips: cities the user has not been to yet, ranked by how much they look like
the trips they rated 4 or 5 stars.

A small content-based recommender, done in code and not by the model, so the answer is
the same every time, can be tested, and costs no API calls.
Version 2: cosine similarity of tags (80%) + a similar price level (20%). Next: the season's climate.
"""
from collections import Counter
import math

MIN_FAVOURITES = 2   # with fewer loved trips there is nothing to learn from
TOP = 3              # how many suggestions to show
TAG_WEIGHT = 0.8     # how much the match of tags counts
PRICE_WEIGHT = 0.2   # how much a similar price level counts


def daily_cost(city):
    """Rough cost per person per day: half the night price (two people share), food and activities."""
    return city.avg_night_price_eur / 2 + city.food_per_day_eur + city.activities_per_day_eur


def nice_list(words):
    """['food', 'beach', 'culture'] -> 'food, beach and culture'."""
    if len(words) == 1:
        return words[0]
    return ", ".join(words[:-1]) + " and " + words[-1]


def reason(shared, like, city):
    """One line saying why: the tags it shares with a loved city, and how its price compares."""
    text = f"{nice_list(shared[:3])}, like {like.name}"
    difference = round(daily_cost(city) - daily_cost(like))
    if difference <= -10:
        text += f", about €{-difference} a day cheaper"
    elif difference >= 10:
        text += f", about €{difference} a day more"
    return text


def suggest(trips, cities, top=TOP):
    """trips: the user's logged trips (each with 'city_id' and 'rating'). cities: the City list."""
    by_id = {city.id: city for city in cities}
    visited = {trip["city_id"] for trip in trips}
    favourites = [by_id[trip["city_id"]] for trip in trips
                  if trip["rating"] >= 4 and trip["city_id"] in by_id]

    # 1. Not enough loved trips yet: show the cheapest cities they have not visited
    if len(favourites) < MIN_FAVOURITES:
        cheapest = sorted((city for city in cities if city.id not in visited), key=daily_cost)[:top]
        return {"based_on_journal": False,
                "note": "Rate at least two trips with 4 or 5 stars to get suggestions based on your taste.",
                "suggestions": [{"city_id": city.id, "city": city.name, "per_day_eur": round(daily_cost(city)),
                                 "reason": "one of our cheapest cities"} for city in cheapest]}

    # 2. What they love: how often each tag appears among their favourite cities
    liked = Counter(tag for city in favourites for tag in city.tags)
    target = sum(daily_cost(city) for city in favourites) / len(favourites)
    taste_size = math.sqrt(sum(count * count for count in liked.values()))   # how "big" the user's taste is, for cosine



    # 3. Score every city they have not visited
    scored = []
    for city in cities:
        if city.id in visited:
            continue
        shared = sorted((tag for tag in city.tags if tag in liked), key=lambda tag: -liked[tag])
        if not shared:
            continue
        tag_score = sum(liked[tag] for tag in shared) / (taste_size * math.sqrt(len(city.tags)))   # cosine: 0 to 1
        price_score = 1 - min(abs(daily_cost(city) - target) / target, 1)   # 1 = same price level, 0 = far off
        scored.append((TAG_WEIGHT * tag_score + PRICE_WEIGHT * price_score, city, shared))

    # 4. Best first, keep the top ones, each with its reason
    scored.sort(key=lambda item: item[0], reverse=True)
    suggestions = []
    for score, city, shared in scored[:top]:
        like = max(favourites, key=lambda fav: len(set(fav.tags) & set(shared)))
        suggestions.append({"city_id": city.id, "city": city.name, "score": round(score, 2),
                            "per_day_eur": round(daily_cost(city)), "reason": reason(shared, like, city)})
    return {"based_on_journal": True, "suggestions": suggestions}