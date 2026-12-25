"""The pricing and travel rules: plain code, checked by hand once, then fixed by these tests."""

import datetime

from destiny.catalog import city_by_id
from destiny.pricing import count_nights, estimate_cost, season_of
from destiny.schemas import TripRequest
from destiny.travel import travel_between

CITIES = city_by_id()


def request(**fields):
    base = {
        "origin": "lisbon",
        "start_date": None,
        "end_date": None,
        "people": 1,
        "budget_per_person_eur": None,
        "max_travel_hours": None,
        "destination": None,
        "interests": [],
        "climate_wanted": None,
        "cheaper_than": None,
    }
    return TripRequest(**{**base, **fields})


def test_10_to_15_june_is_five_nights():
    assert count_nights(datetime.date(2027, 6, 10), datetime.date(2027, 6, 15)) == 5


def test_june_is_high_season_in_porto():
    assert season_of(CITIES["porto"], 6) == "high"


def test_the_total_is_the_sum_of_its_parts():
    porto = CITIES["porto"]
    estimate = estimate_cost(porto, request(people=2), travel_between(CITIES["lisbon"], porto))

    parts = estimate.travel_eur + estimate.stay_eur + estimate.food_eur + estimate.activities_eur
    assert abs(parts - estimate.total_eur) < 0.02


def test_sharing_the_place_lowers_the_stay_per_person():
    porto, travel = CITIES["porto"], travel_between(CITIES["lisbon"], CITIES["porto"])

    alone = estimate_cost(porto, request(people=1), travel)
    three = estimate_cost(porto, request(people=3), travel)

    assert three.stay_eur < alone.stay_eur
    assert three.food_eur == alone.food_eur  # food is per person anyway


def test_a_short_hop_is_a_train_and_a_long_one_a_flight():
    assert travel_between(CITIES["lisbon"], CITIES["porto"]).mode == "train"
    assert travel_between(CITIES["lisbon"], CITIES["berlin"]).mode == "flight"


def test_a_length_without_dates_is_used_instead_of_the_default():
    porto, travel = CITIES["porto"], travel_between(CITIES["lisbon"], CITIES["porto"])

    weekend = estimate_cost(porto, request(nights=2), travel)
    nothing = estimate_cost(porto, request(), travel)

    assert (weekend.nights, weekend.nights_assumed) == (2, False)
    assert (nothing.nights, nothing.nights_assumed) == (5, True)
    assert weekend.total_eur < nothing.total_eur


def test_a_month_without_dates_sets_the_season():
    porto, travel = CITIES["porto"], travel_between(CITIES["lisbon"], CITIES["porto"])

    assert estimate_cost(porto, request(month=6), travel).season == "high"
