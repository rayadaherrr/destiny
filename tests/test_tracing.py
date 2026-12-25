"""The traces, offline: the spans the Langfuse SDK would send, read from memory."""

import os
import subprocess
import sys

import pytest
from opentelemetry.trace import StatusCode

from destiny import agent, config, store, tools
from destiny.llm import Call, Reply


def run_nothing(name, arguments):
    return {}


def test_a_message_is_one_trace_with_its_tool_calls_inside(script, spans):
    model = script(Reply("r1", calls=[Call("c1", "list_my_trips", {})]), Reply("r2", text="Done."))

    turn = agent.ask(model, "What trips did I log?", None, run_nothing, max_rounds=8)

    tool, root = spans()  # in the order they ended
    assert root.parent is None  # the message starts a trace of its own
    assert tool.parent == root.context  # the tool call is a step inside it
    assert turn.trace_id == format(root.context.trace_id, "032x")


def test_every_observation_carries_the_conversation_id(script, spans):
    model = script(Reply("r1", calls=[Call("c1", "list_my_trips", {})]), Reply("r2", text="Done."))

    agent.ask(model, "Hi", None, run_nothing, max_rounds=8, conversation_id="conv-42")

    assert all(span.attributes.get("session.id") == "conv-42" for span in spans())


@pytest.mark.parametrize("content", [False, True])
def test_what_was_written_is_traced_only_when_turned_on(monkeypatch, script, user, spans, content):
    monkeypatch.setattr(config, "TRACE_CONTENT", content)
    trip_id = store.user_trips(user)[0]["id"]
    model = script(Reply("r1", calls=[Call("c1", "delete_trip", {"id": trip_id})]), Reply("r2", text="Kept."))

    def run_tool(name, arguments):  # the user answers no
        return tools.run_tool(name, arguments, user, lambda question: False)

    agent.ask(model, "Delete my Rome trip.", None, run_tool, max_rounds=8)

    exported = "".join(span.to_json() for span in spans())  # all that would leave the machine
    assert ("Rome" in exported) is content  # in the message and in the tool's question


def test_a_message_without_an_answer_is_marked_as_an_error(script, spans):
    model = script(Reply("r1", text="I have deleted your trip to Ro", status="incomplete"))

    agent.ask(model, "Delete my Rome trip.", None, run_nothing, max_rounds=8)

    (root,) = spans()
    assert root.status.status_code is StatusCode.ERROR  # Langfuse shows level ERROR
    assert root.status.description == "no_answer"


def test_without_langfuse_keys_nothing_is_sent_or_said():
    code = "from destiny import tracing\ntracing.setup()\nwith tracing.agent_turn('Hi', None): pass"
    # The two key lines of .env.example, empty. A fresh Python: this one has the test client.
    env = {**os.environ, "LANGFUSE_PUBLIC_KEY": "", "LANGFUSE_SECRET_KEY": ""}

    ran = subprocess.run([sys.executable, "-c", code], check=False, env=env, capture_output=True)

    assert ran.stderr == b""  # no warning, no failed upload, no traceback
