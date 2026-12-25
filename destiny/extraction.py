"""The trip finder's one model call: a sentence in, a TripRequest out (structured output)."""

import datetime

from destiny import config, llm, prompts, tracing
from destiny.catalog import load_cities
from destiny.schemas import TripRequest, fix_year


def extract_request(message: str, conversation_id: str | None = None) -> TripRequest:
    """One traced request. The rules that a schema cannot hold (dates in the future) run in code."""
    if len(message) > config.MAX_MESSAGE_CHARS:  # the browser limits it too, but can be bypassed
        raise ValueError(f"The message is longer than {config.MAX_MESSAGE_CHARS} characters.")
    instruction = prompts.extraction_instruction(datetime.date.today(), [city.id for city in load_cities()])
    with tracing.agent_turn(message, conversation_id, name="trip_finder") as turn:
        outcome = None
        try:
            request = llm.extract(prompts.USER_MESSAGE.format(text=message), instruction, TripRequest)
            outcome = "answer"
        finally:
            tracing.end_turn(turn, outcome, 0, None)
    return fix_year(request)
