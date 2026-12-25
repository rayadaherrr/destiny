"""The agent: one user message through the loop, one Turn out. No Streamlit, no print, no input,
so the chat page, a terminal script and the tests all use it unchanged."""

import datetime
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from destiny import prompts, tracing
from destiny.catalog import load_cities
from destiny.llm import Model, ToolResult

RunTool = Callable[[str, dict[str, Any]], dict[str, Any]]
OnLog = Callable[[str], object]  # what it returns is not used


@dataclass
class Turn:
    """What one message did. Passed in, it keeps the tool log even when ask() raises."""

    log: list[str] = field(default_factory=list)  # one line per tool call: what was done
    results: list[ToolResult] = field(default_factory=list)  # the calls and what they returned
    reply: str | None = None
    note: str | None = None  # the closing line our code writes when there is no answer
    last_id: str | None = None  # the id that continues the conversation
    outcome: str | None = None  # "answer", "no_answer" or "round_cap"
    rounds: int = 0
    trace_id: str | None = None


def ask(
    model: Model,
    message: str,
    previous_id: str | None,
    run_tool: RunTool,
    max_rounds: int,
    turn: Turn | None = None,
    on_log: OnLog | None = None,
    conversation_id: str | None = None,
) -> Turn:
    """One message through the loop, as one trace. on_log gets each tool line as it happens."""
    turn = turn if turn is not None else Turn()
    with tracing.agent_turn(message, conversation_id) as span:
        turn.trace_id = tracing.trace_id(span)
        try:
            _loop(model, message, previous_id, run_tool, max_rounds, turn, on_log)
        finally:
            tracing.end_turn(span, turn.outcome, turn.rounds, turn.reply)
    return turn


def _loop(
    model: Model,
    message: str,
    previous_id: str | None,
    run_tool: RunTool,
    max_rounds: int,
    turn: Turn,
    on_log: OnLog | None,
) -> None:
    # Built for every message and sent with every request: the stored conversation keeps the
    # turns, not the settings. Today's date goes in because the model cannot know it.
    instruction = prompts.agent_instruction(datetime.date.today(), [city.id for city in load_cities()])
    reply = model.send_text(prompts.USER_MESSAGE.format(text=message), previous_id, instruction)
    while True:
        turn.last_id = reply.id
        if not reply.calls:  # decided on the calls, never on the text
            if reply.status == "completed" and reply.text:
                turn.outcome = "answer"
                turn.reply = reply.text
            else:  # cut short, refused or empty: a cut sentence can claim what never happened
                turn.outcome = "no_answer"
                turn.note = f"No answer from the model ({reply.status}). The tool log shows what was done."
            return
        if turn.rounds == max_rounds:
            turn.outcome = "round_cap"
            turn.note = f"Stopped after {max_rounds} rounds of tool calls. The tool log shows what was done."
            return
        turn.rounds += 1
        results = []
        for call in reply.calls:  # one after another, in order: a read must see the writes before it
            with tracing.tool_call(call.name, call.id, call.arguments) as span:
                result = run_tool(call.name, call.arguments)
                tracing.tool_result(span, result)
            line = f"{call.name}({json.dumps(call.arguments, ensure_ascii=False)}) -> {_summary(result)}"
            turn.log.append(line)
            if on_log is not None:
                on_log(line)
            results.append(ToolResult(call, result))
        turn.results.extend(results)
        reply = model.send_results(results, reply.id, instruction)


def _summary(result: dict[str, Any]) -> str:
    """A short, readable line for the tool log the user sees."""
    if "error" in result:
        return f"error: {result['error']}"
    if "problems" in result:
        return "refused: " + "; ".join(result["problems"])
    if "trips" in result and isinstance(result["trips"], list):
        return f"{len(result['trips'])} trips"
    for key in ("saved", "deleted"):
        if key in result:
            value = result[key]
            return f"{key}" if value else f"not {key}: {result.get('reason', '')}".strip()
    if "sections" in result:
        return f"guide for {result['city']}: {', '.join(result['sections'])}"
    if result.get("found") is False:
        return result.get("what_to_do", "nothing found")
    return json.dumps(result, ensure_ascii=False)[:100]
