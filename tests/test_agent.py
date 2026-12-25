"""The loop, with a scripted model: no key, no network, the same result on every run."""

import pytest

from destiny import agent, store, tools
from destiny.llm import Call, Reply, ToolResult


def run_nothing(name, arguments):
    return {"ran": name}


def test_a_reply_without_calls_is_the_answer(script):
    model = script(Reply("r1", text="Porto fits your budget."))

    turn = agent.ask(model, "Where can I go for 300 euros?", None, run_nothing, max_rounds=8)

    assert turn.reply == "Porto fits your budget."
    assert turn.outcome == "answer"
    assert turn.log == []


def test_the_message_is_sent_inside_message_tags(script):
    model = script(Reply("r1", text="Hi."))

    agent.ask(model, "Hello", None, run_nothing, max_rounds=8)

    assert model.sent[0] == "<message>Hello</message>"


def test_each_call_runs_in_order_and_its_result_goes_back(script):
    calls = [Call("c1", "log_trip", {"city": "porto"}), Call("c2", "list_my_trips", {})]
    # Text next to calls is not the answer: the calls decide.
    model = script(Reply("r1", calls=calls, text="Logging it."), Reply("r2", text="Done."))

    turn = agent.ask(model, "Log Porto, then list my trips.", None, run_nothing, max_rounds=8)

    assert model.sent[1] == [
        ToolResult(calls[0], {"ran": "log_trip"}),
        ToolResult(calls[1], {"ran": "list_my_trips"}),
    ]
    assert turn.reply == "Done."


def test_one_request_chains_three_tools_on_real_data(script, user):
    """'Somewhere like the trips I rated highest, but cheaper, and tell me what to eat.'"""
    search = {
        "origin": "lisbon",
        "start_date": None,
        "end_date": None,
        "people": 1,
        "budget_per_person_eur": None,
        "max_travel_hours": None,
        "destination": None,
        "interests": ["food"],
        "climate_wanted": None,
        "cheaper_than": "barcelona",
    }
    model = script(
        Reply("r1", calls=[Call("c1", "list_my_trips", {})]),
        Reply("r2", calls=[Call("c2", "search_trips", search)]),
        Reply("r3", calls=[Call("c3", "city_guide", {"city": "porto", "sections": ["eat"]})]),
        Reply("r4", text="Porto: cheaper than Barcelona, and the guide says try a francesinha."),
    )

    def run_tool(name, arguments):
        return tools.run_tool(name, arguments, user, lambda question: None)

    turn = agent.ask(model, "Like my best trips but cheaper, and what to eat?", None, run_tool, 8)

    assert [r.call.name for r in turn.results] == ["list_my_trips", "search_trips", "city_guide"]
    assert turn.results[0].result["trips"][0]["city_id"] in {"barcelona", "rome"}
    assert turn.results[1].result["found"] is True
    assert "Francesinha" in turn.results[2].result["sections"]["eat"]
    assert turn.rounds == 3


def test_a_declined_delete_keeps_the_trip_whatever_the_reply_says(script, user):
    trip_id = store.user_trips(user)[0]["id"]
    model = script(
        Reply("r1", calls=[Call("c1", "delete_trip", {"id": trip_id})]),
        Reply("r2", text="I deleted it."),  # a reply can claim what never happened
    )

    def run_tool(name, arguments):  # the user answers no
        return tools.run_tool(name, arguments, user, lambda question: False)

    turn = agent.ask(model, "Delete my last trip.", None, run_tool, max_rounds=8)

    assert store.get_trip(user, trip_id) is not None  # the data: what happened
    assert turn.reply == "I deleted it."  # the reply: what the model wrote
    assert "not deleted" in turn.log[0]  # the tool log, shown beside it, says the truth


def test_the_round_cap_stops_a_model_that_keeps_calling(script):
    again = Reply("r1", calls=[Call("c1", "list_my_trips", {})])
    model = script(again, again, again)

    turn = agent.ask(model, "List them.", None, run_nothing, max_rounds=2)

    assert turn.outcome == "round_cap"
    assert len(turn.log) == 2  # the third call did not run
    assert turn.reply is None
    assert "Stopped after 2 rounds" in turn.note


@pytest.mark.parametrize(
    ("text", "status"),
    [("I have deleted your trip to Ro", "incomplete"), ("", "refusal"), ("", "completed")],
)
def test_a_reply_cut_short_refused_or_empty_is_no_answer(script, text, status):
    model = script(Reply("r1", text=text, status=status))

    turn = agent.ask(model, "Delete my Rome trip.", None, run_nothing, max_rounds=8)

    assert turn.outcome == "no_answer"
    assert turn.reply is None  # a cut sentence can claim what never happened
