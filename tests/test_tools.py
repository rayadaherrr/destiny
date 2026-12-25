"""Each tool's contract, as docs/TOOLS.md writes it, through run_tool(): the only way they run."""

import datetime
import sqlite3

import pytest

from destiny import config, store, tools


def search(**fields):
    request = {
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
    return tools.run_tool("search_trips", {**request, **fields}, None, lambda question: None)


def never_asked(question):
    raise AssertionError("this tool must not ask the user")


# ---------------------------------------------------------------- run_tool
def test_an_unknown_tool_is_a_result_not_a_crash(user):
    result = tools.run_tool("book_flight", {}, user, never_asked)

    assert "There is no tool called book_flight" in result["error"]


def test_invalid_arguments_name_the_field(user):
    result = tools.run_tool("delete_trip", {"id": "the last one"}, user, never_asked)

    assert result["error"].startswith("Invalid id")


def test_a_tool_that_raises_comes_back_as_a_result(user, monkeypatch):
    def broken(user_id):
        raise RuntimeError("disk full")

    monkeypatch.setattr(store, "user_trips", broken)

    result = tools.run_tool("list_my_trips", {}, user, never_asked)

    assert "list_my_trips failed: disk full" in result["error"]


def test_a_read_that_fails_transiently_is_tried_once_more(user, monkeypatch):
    real, calls = store.user_trips, []

    def flaky(user_id):
        calls.append(user_id)
        if len(calls) == 1:
            raise sqlite3.OperationalError("database is locked")
        return real(user_id)

    monkeypatch.setattr(store, "user_trips", flaky)

    result = tools.run_tool("list_my_trips", {}, user, never_asked)

    assert len(result["trips"]) == 2
    assert len(calls) == 2


def test_a_tool_on_the_users_data_needs_a_logged_in_user():
    result = tools.run_tool("list_my_trips", {}, None, never_asked)

    assert "needs a logged-in user" in result["error"]


# ---------------------------------------------------------------- search_trips
def test_cheaper_than_keeps_only_cities_below_the_reference():
    everything = {t["city_id"]: t["total_eur"] for t in search()["trips"]}

    result = search(cheaper_than="barcelona")

    totals = [trip["total_eur"] for trip in result["trips"]]
    assert "barcelona" not in {trip["city_id"] for trip in result["trips"]}
    assert all(total < everything["barcelona"] for total in totals)
    assert totals == sorted(totals)  # cheapest first


def test_a_search_with_one_date_is_refused_without_bending_it():
    result = search(start_date="2030-06-10")

    assert result["found"] is False
    assert "give both dates, or neither" in result["problems"]
    assert "Do not change what the user said" in result["what_to_do"]


def test_an_unknown_origin_lists_our_cities():
    result = search(origin="ibiza")

    assert result["found"] is False
    assert "lisbon" in result["our_cities"]


# ---------------------------------------------------------------- list_my_trips and log_trip
def test_list_my_trips_returns_the_users_trips_with_their_ids(user):
    result = tools.run_tool("list_my_trips", {}, user, never_asked)

    assert {trip["city_id"] for trip in result["trips"]} == {"barcelona", "rome"}
    assert all(isinstance(trip["id"], int) for trip in result["trips"])


def test_log_trip_saves_a_past_trip(user):
    trip = {
        "city": "porto",
        "rating": 4,
        "review": "Rainy but lovely.",
        "start_date": "2026-02-01",
        "end_date": "2026-02-03",
        "spent_eur": 180,
    }

    result = tools.run_tool("log_trip", trip, user, never_asked)

    assert result["saved"]["city"] == "porto"
    assert len(store.user_trips(user)) == 3


def test_log_trip_refuses_a_future_trip_and_saves_nothing(user):
    tomorrow = datetime.date.today() + datetime.timedelta(days=1)
    trip = {"city": "porto", "rating": 4, "start_date": str(tomorrow), "end_date": str(tomorrow)}

    result = tools.run_tool("log_trip", trip, user, never_asked)

    assert result["saved"] is False
    assert "Do not change" in result["what_to_do"]
    assert len(store.user_trips(user)) == 2


def test_log_trip_refuses_a_rating_out_of_range(user):
    result = tools.run_tool("log_trip", {"city": "porto", "rating": 7}, user, never_asked)

    assert "the rating must be from 1 to 5 stars" in result["problems"]


# ---------------------------------------------------------------- delete_trip
def first_trip(user_id):
    return store.user_trips(user_id)[0]["id"]


def test_delete_waits_for_the_users_answer(user):
    trip_id = first_trip(user)

    result = tools.run_tool("delete_trip", {"id": trip_id}, user, lambda question: None)

    assert result["deleted"] is False
    assert store.get_trip(user, trip_id) is not None


def test_a_no_deletes_nothing(user):
    trip_id = first_trip(user)

    result = tools.run_tool("delete_trip", {"id": trip_id}, user, lambda question: False)

    assert "declined" in result["reason"]
    assert store.get_trip(user, trip_id) is not None


def test_a_yes_deletes_and_a_second_delete_finds_nothing(user):
    trip_id = first_trip(user)

    first = tools.run_tool("delete_trip", {"id": trip_id}, user, lambda question: True)
    second = tools.run_tool("delete_trip", {"id": trip_id}, user, lambda question: True)

    assert first["deleted"]["id"] == trip_id
    assert store.get_trip(user, trip_id) is None
    assert "no trip with id" in second["error"]


def test_another_users_trip_cannot_be_deleted(user):
    other, _ = store.create_user("bruno", "secret123")
    assert other is not None
    trip_id = first_trip(user)

    result = tools.run_tool("delete_trip", {"id": trip_id}, other, lambda question: True)

    assert "no trip with id" in result["error"]
    assert store.get_trip(user, trip_id) is not None


def test_the_question_names_the_trip(user):
    asked = []
    trip_id = first_trip(user)

    tools.run_tool("delete_trip", {"id": trip_id}, user, lambda question: asked.append(question))

    assert asked and "Rome" in asked[0]


# ---------------------------------------------------------------- city_guide
def test_city_guide_returns_the_sections_asked_for():
    result = tools.run_tool("city_guide", {"city": "porto", "sections": ["eat"]}, None, never_asked)

    assert result["found"] is True
    assert list(result["sections"]) == ["eat"]
    assert "Francesinha" in result["sections"]["eat"]


def test_city_guide_trims_each_section(monkeypatch):
    monkeypatch.setattr(config, "GUIDE_SECTION_CHARS", 40)

    result = tools.run_tool("city_guide", {"city": "porto"}, None, never_asked)

    assert all(len(text) <= 40 for text in result["sections"].values())


def test_a_city_without_a_guide_gives_only_its_description(monkeypatch, tmp_path):
    monkeypatch.setattr("destiny.catalog.GUIDES_DIR", tmp_path)  # an empty folder: no guides

    result = tools.run_tool("city_guide", {"city": "rome"}, None, never_asked)

    assert result["found"] is False
    assert "never from memory" in result["what_to_do"]


@pytest.mark.parametrize("city", ["ibiza", "Porto "])
def test_an_unknown_city_lists_the_valid_ones(city):
    result = tools.run_tool("city_guide", {"city": city}, None, never_asked)

    assert result["found"] is False
    assert "porto" in result["our_cities"]


def test_somewhere_warm_keeps_only_cities_warm_in_that_season():
    result = search(climate_wanted="warm", start_date="2030-01-10", end_date="2030-01-14")

    assert result["climate_checked_for"] == "winter"
    assert {trip["city_id"] for trip in result["trips"]} <= {"las-palmas", "valletta", "malaga", "athens"}


def test_without_dates_or_length_the_agent_is_told_the_nights_were_assumed():
    assert "assumes 5 nights" in search()["note"]
    assert "note" not in search(nights=3)
    assert {trip["nights"] for trip in search(nights=3)["trips"]} == {3}


def test_a_zero_night_trip_is_refused():
    assert "a trip is at least 1 night" in search(nights=0)["problems"]
