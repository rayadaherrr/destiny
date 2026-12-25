"""AI access: the only module that imports the model's SDK (google-genai, Interactions API).

The agent loop talks to a Model, anything with send_text() and send_results(), never to Gemini
directly. That is what lets the tests replace the model with a script.
"""

import functools
import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from google import genai
from google.genai import errors
from google.genai import interactions as gi
from pydantic import BaseModel

from destiny import config, tracing

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Call:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Reply:
    id: str
    calls: list[Call] = field(default_factory=list)
    text: str = ""
    status: str = "completed"  # "requires_action" for calls, or why it stopped: incomplete, ...


@dataclass(frozen=True)
class ToolResult:
    call: Call
    result: dict[str, Any]


class Model(Protocol):
    def send_text(self, text: str, previous_id: str | None, instruction: str) -> Reply: ...
    def send_results(self, results: Sequence[ToolResult], previous_id: str, instruction: str) -> Reply: ...


class MissingKey(RuntimeError):
    """No GOOGLE_API_KEY: raised when a call is made, never at import, so the app still starts."""


@functools.cache
def _client() -> genai.Client:
    """One client per process, made on the first call. Kept here: a client nobody refers to closes."""
    if not config.API_KEY:
        raise MissingKey("No GOOGLE_API_KEY: add it to .env, or to the host's secrets when deployed.")
    return genai.Client(api_key=config.API_KEY)


class GeminiModel:
    """The Interactions API. The conversation is kept on Google's server, by interaction id."""

    def __init__(self, model: str, declarations: list[dict[str, Any]]):
        self.model = model
        self.declarations = declarations

    def send_text(self, text: str, previous_id: str | None, instruction: str) -> Reply:
        return self._create(text, previous_id, instruction)

    def send_results(self, results: Sequence[ToolResult], previous_id: str, instruction: str) -> Reply:
        items = [
            {"type": "function_result", "call_id": r.call.id, "name": r.call.name, "result": r.result}
            for r in results
        ]
        return self._create(items, previous_id, instruction)

    def _create(self, input: Any, previous_id: str | None, instruction: str) -> Reply:
        with tracing.model_call("interactions.create", self.model, input) as generation:
            interaction = _client().interactions.create(  # every setting goes with every request
                model=self.model,
                system_instruction=instruction,
                tools=self.declarations,
                input=input,
                previous_interaction_id=previous_id,
            )
            if not isinstance(interaction, gi.Interaction) or interaction.id is None:
                raise TypeError(f"Expected a stored interaction, got {type(interaction).__name__}")
            # The calls come from the steps, never from the text; steps is None on a cut reply.
            calls = [
                Call(id=step.id, name=step.name, arguments=dict(step.arguments))
                for step in interaction.steps or []
                if isinstance(step, gi.FunctionCallStep)
            ]
            text = (interaction.output_text or "").strip()
            reply = Reply(id=interaction.id, calls=calls, text=text, status=interaction.status)
            usage = interaction.usage or gi.Usage()
            output = (usage.total_output_tokens or 0) + (usage.total_thought_tokens or 0)
            tracing.model_result(
                generation, interaction.model, text, calls, usage.total_input_tokens or 0, output
            )
        logger.debug(
            "reply %s status=%s calls=%s",
            reply.id[-8:],
            reply.status,
            [f"{c.name} {json.dumps(c.arguments)}" for c in calls],
        )
        return reply


def make_model(declarations: list[dict[str, Any]]) -> Model:
    """The model the agent talks to. Tests replace this function with one that returns a script."""
    return GeminiModel(config.MODEL, declarations)


def extract[S: BaseModel](message: str, instruction: str, schema: type[S]) -> S:
    """One call with structured output: the API makes the reply follow the schema while the
    model writes, and Pydantic validates it. The business rules are checked after, in code."""
    with tracing.model_call("interactions.create", config.MODEL, message) as generation:
        interaction = _client().interactions.create(
            model=config.MODEL,
            system_instruction=instruction,
            input=message,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": schema.model_json_schema(),
            },
        )
        if not isinstance(interaction, gi.Interaction):
            raise TypeError(f"Expected an interaction, got {type(interaction).__name__}")
        usage = interaction.usage or gi.Usage()
        output = (usage.total_output_tokens or 0) + (usage.total_thought_tokens or 0)
        text = interaction.output_text or ""
        tracing.model_result(generation, interaction.model, text, [], usage.total_input_tokens or 0, output)
    if interaction.status != "completed":  # a reply cut at the output limit is not valid JSON
        raise ValueError(f"The model's reply did not complete ({interaction.status}).")
    return schema.model_validate_json(text)


def explain(error: Exception) -> str:
    """A sentence for the user about a failed request. Re-raises what is a bug, not an API error."""
    if isinstance(error, MissingKey):
        return str(error)
    if isinstance(error, errors.ContinuationInterruptedError):
        return "The model's reply was cut by a failed request: send the message again."
    if not hasattr(error, "status_code"):  # not from the API: a bug in our code
        raise error
    status = error.status_code
    if status is None:
        return "Could not reach Gemini: no connection, or the request timed out."
    if status == 429:
        return "Gemini's rate limit was reached. Wait a minute and send the message again."
    if status >= 500:
        return f"Gemini is having problems ({status}). Try again shortly."
    return f"Gemini rejected the request ({status}). This is a configuration problem on our side."
