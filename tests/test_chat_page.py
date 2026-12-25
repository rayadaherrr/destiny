"""The Assistant page, run by Streamlit's AppTest with a scripted model: no browser, no network.
It checks the data, not the reply: Yes deletes, No deletes nothing, a typed message drops the question."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from destiny import config, llm, store
from destiny.llm import Call, Reply

PAGE = Path(__file__).resolve().parents[1] / "views" / "chat.py"


def open_page(user_id, model, monkeypatch):
    monkeypatch.setattr(llm, "make_model", lambda declarations: model)
    at = AppTest.from_file(str(PAGE), default_timeout=30)  # 30 s: the first run imports a lot
    at.session_state["user_id"] = user_id  # app.py's login gate has already let the user in
    return at.run()


def test_the_page_opens_by_saying_it_is_an_ai(user, script, monkeypatch):
    at = open_page(user, script(), monkeypatch)

    assert "AI system" in at.chat_message[0].markdown[0].value
    assert any("AI system" in caption.value for caption in at.caption)


@pytest.fixture
def asked(user, script, monkeypatch):
    """The page after "Delete my Rome trip.": the delete waits for a Yes or No click."""
    rome = next(trip["id"] for trip in store.user_trips(user) if trip["city_id"] == "rome")
    model = script(
        Reply("r1", calls=[Call("c1", "delete_trip", {"id": rome})]),
        Reply("r2", text="Please confirm below."),
        Reply("r3", text="OK."),  # for a message typed next
    )
    at = open_page(user, model, monkeypatch)
    at.chat_input[0].set_value("Delete my Rome trip.").run()
    return at, rome


def test_the_delete_waits_for_a_click(user, asked):
    at, rome = asked

    assert "Rome" in at.warning[0].value
    assert store.get_trip(user, rome) is not None


def test_yes_deletes(user, asked):
    at, rome = asked

    at.button(key="yes0").click().run()

    assert store.get_trip(user, rome) is None
    assert not at.warning  # the question is gone


def test_no_deletes_nothing(user, asked):
    at, rome = asked

    at.button(key="no0").click().run()

    assert store.get_trip(user, rome) is not None
    assert not at.warning


def test_a_typed_message_drops_the_question(user, asked):
    at, rome = asked

    at.chat_input[0].set_value("Yes, delete it.").run()

    assert not at.warning  # no old button is left to delete later
    assert store.get_trip(user, rome) is not None


def test_found_trips_are_shown_with_their_real_numbers(user, script, monkeypatch):
    search = {
        "origin": "lisbon",
        "start_date": None,
        "end_date": None,
        "people": 2,
        "budget_per_person_eur": 600,
        "max_travel_hours": None,
        "destination": None,
        "interests": ["food"],
        "climate_wanted": None,
        "cheaper_than": None,
    }
    model = script(
        Reply("r1", calls=[Call("c1", "search_trips", search)]), Reply("r2", text="Porto is the cheapest.")
    )
    at = open_page(user, model, monkeypatch)

    at.chat_input[0].set_value("Two of us, good food, 600 each").run()

    table = at.dataframe[0].value
    assert "Total per person (€)" in table.columns
    assert list(table["Total per person (€)"]) == sorted(table["Total per person (€)"])


def test_a_message_over_the_limit_is_not_sent(user, script, monkeypatch):
    model = script()  # no replies: a request would fail the test
    at = open_page(user, model, monkeypatch)

    at.chat_input[0].set_value("x" * (config.MAX_MESSAGE_CHARS + 1)).run()

    assert "longer than" in at.warning[0].value
    assert model.sent == []
