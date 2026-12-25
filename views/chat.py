"""Assistant page: a conversation with Destiny's agent.

The page shows and collects; it never builds a prompt or picks a tool. Three things differ from a
terminal: every message and click runs this file again (what lasts lives in the session), a page
cannot wait for a yes (a delete asks, and the click runs the tool again in code), and only one
message is answered at a time (the input is off meanwhile).
"""

import json
import uuid
from typing import Any

import streamlit as st

from destiny import agent, config, llm, tools, tracing

AI_NOTICE = (
    "Hi! I'm Destiny's assistant, an **AI system** (Google Gemini). I can find trips that fit "
    "your budget, read your journal, tell you about a city from our guides, and log or delete "
    "trips for you. I can be wrong, and my prices are **estimates** from Destiny's own rules, "
    "not live prices. Deleting a trip always asks you first."
)
EXAMPLES = [
    "Somewhere warm with good food, under €400, max 3 hours away",
    "Like the trips I rated highest, but cheaper. What should I eat there?",
    "I went to Porto from 1 to 4 March, 4 stars, €250. Log it for me",
]

user_id: int = st.session_state.user_id

# One dict per tab and user, made once: every message and click runs this file again.
CHAT_KEY = f"chat-{user_id}"
if CHAT_KEY not in st.session_state:
    st.session_state[CHAT_KEY] = {
        "model": llm.make_model(tools.DECLARATIONS),  # kept: one model adapter per tab
        "id": uuid.uuid4().hex,  # the conversation id: one session in the traces
        "previous_id": None,  # Gemini's id of the last reply, which continues the conversation
        "messages": [{"role": "assistant", "content": AI_NOTICE, "tools": [], "trips": []}],
        "questions": {},  # question -> (tool, arguments), for each delete waiting for a click
        "answers": [],  # the clicks' outcomes, sent in front of the next message
        "example": None,  # an example the user clicked, sent as their message
    }
chat: dict[str, Any] = st.session_state[CHAT_KEY]


def run_tool(name: str, arguments: dict[str, Any]) -> tools.Result:
    def confirm(question: str) -> None:  # a page cannot wait for a click: keep the question
        chat["questions"][question] = (name, arguments)

    return tools.run_tool(name, arguments, user_id, confirm)


def answer(question: str, yes: bool) -> None:
    """A click on Yes or No: the code runs the tool again with the answer. The model is not asked."""
    if (call := chat["questions"].pop(question, None)) is None:  # a second click finds nothing
        return
    name, arguments = call
    said = "Yes" if yes else "No"
    with tracing.agent_turn(said, chat["id"]) as root:  # a trace of its own, in the same session
        with tracing.tool_call(name, "click", arguments) as span:
            # The question is rebuilt from the stored trip: if the trip changed, it differs: no delete.
            result = tools.run_tool(name, arguments, user_id, lambda asked: yes and asked == question)
            tracing.tool_result(span, result)
        line = f"Answered {said} to: {question} Result: {json.dumps(result)}"
        tracing.end_turn(root, "answer", 0, line)
    done = "Deleted." if result.get("deleted") else "Kept, nothing was deleted."
    chat["messages"].append({"role": "assistant", "content": f"{said}: {done}", "tools": [line], "trips": []})
    chat["answers"].append(line)


def use_example(text: str) -> None:
    chat["example"] = text


def trips_found(turn: agent.Turn) -> list[dict[str, Any]]:
    """The last successful search of this turn, as rows for a small table: the real numbers."""
    for done in reversed(turn.results):
        if done.call.name == "search_trips" and done.result.get("found"):
            return [
                {
                    "City": trip["city_name"],
                    "Nights": f"{trip['nights']} (assumed)"
                    if trip["nights_assumed"]
                    else str(trip["nights"]),
                    "People": trip["people"],
                    "Travel (h)": trip["travel_hours"],
                    "Total per person (€)": round(trip["total_eur"]),
                    "Fits budget": {True: "yes", False: "no", None: "-"}[trip["fits_budget"]],
                }
                for trip in done.result["trips"][:6]
            ]
    return []


def show(message: dict[str, Any]) -> None:
    with st.chat_message(message["role"]):
        if message["tools"]:
            with st.expander(f"What I did: {len(message['tools'])} tool call(s)"):
                for line in message["tools"]:
                    st.text(line)
        st.markdown(message["content"])
        if message["trips"]:
            st.dataframe(message["trips"], hide_index=True)


# Outside the container, so Streamlit pins it to the bottom of the page. disable: the input is off
# while a message is answered, so no second run starts on top of the first.
typed = st.chat_input(
    "Ask about a trip, or tell me about one you took",
    max_chars=config.MAX_MESSAGE_CHARS,
    submit_mode="disable",
)

with st.container(key="d-chat"):
    st.html(
        '<div class="d-chat-head"><p class="d-chat-kicker">Assistant</p>'
        '<h1 class="d-chat-title">Where <em>next?</em></h1>'
        '<p class="d-chat-lede">Describe a trip in your own words, ask about a city, or tell me about one you took.</p></div>'
    )
    for message in chat["messages"]:
        show(message)

    prompt = typed or chat["example"]
    chat["example"] = None
    if len(chat["messages"]) == 1 and not prompt:  # nothing asked yet: offer a few ways to start
        for i, text in enumerate(EXAMPLES):
            st.button(text, key=f"example{i}", on_click=use_example, args=(text,))
    if prompt and len(prompt) > config.MAX_MESSAGE_CHARS:  # the browser's limit can be bypassed
        st.warning(f"That message is longer than {config.MAX_MESSAGE_CHARS} characters. Try a shorter one.")
        prompt = None
    if prompt:
        chat["questions"].clear()  # a new message drops the open questions: no old button acts
        chat["messages"].append({"role": "user", "content": prompt, "tools": [], "trips": []})
        show(chat["messages"][-1])
        turn = agent.Turn()
        with st.chat_message("assistant"):
            with st.status("Thinking...", expanded=False) as status:
                try:
                    agent.ask(
                        chat["model"],
                        "\n".join([*chat["answers"], prompt]),  # the clicks' outcomes go first
                        chat["previous_id"],
                        run_tool,
                        config.MAX_ROUNDS,
                        turn,
                        on_log=status.write,  # each tool line as it happens
                        conversation_id=chat["id"],
                    )
                    chat["previous_id"] = turn.last_id
                    chat["answers"].clear()  # only now: after a failed request, the retry sends them
                except Exception as error:  # noqa: BLE001 - explain() re-raises anything that is a bug
                    turn.note = llm.explain(error)
                    if getattr(error, "status_code", None) == 404 and chat["previous_id"]:
                        chat["previous_id"] = None  # the stored conversation expired: start a new one
                        chat["id"] = uuid.uuid4().hex
                        turn.note = "Our earlier conversation has expired, so I started a new one. Please send that again."
                if turn.reply:
                    status.update(label=f"Done: {len(turn.log)} tool call(s)", state="complete")
                else:
                    status.update(label="Stopped without an answer", state="error")
            reply = turn.reply or turn.note or ""
            trips = trips_found(turn)
            st.markdown(reply)
            if trips:
                st.dataframe(trips, hide_index=True)
        chat["messages"].append({"role": "assistant", "content": reply, "tools": turn.log, "trips": trips})

    # After the message: a question this turn left is drawn now; one a new message dropped is not.
    for i, question in enumerate(chat["questions"]):
        st.warning(question)
        yes, no = st.columns(2)
        yes.button("Yes, delete it", key=f"yes{i}", on_click=answer, args=(question, True))
        no.button("No, keep it", key=f"no{i}", on_click=answer, args=(question, False))

    st.caption(
        "You are talking to an AI system (Google Gemini), not a person. It can be wrong. "
        "Prices are estimates from Destiny's rules. The tool calls under each reply are what was actually done."
    )
