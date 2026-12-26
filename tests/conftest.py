"""What the tests share. No test reaches the network: the model is scripted, the database is a
file in the test's own folder, and the traces stay in memory."""

import os

import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from destiny import config, store

config.STORE = "sqlite"  # the tests never reach Atlas, whatever .env says

# The process's one Langfuse client, made before any test, keeps every trace in MEMORY.
# tracing.setup(), which the app runs, asks for the same key, so it gets this client.
os.environ.pop("LANGFUSE_TRACING_ENABLED", None)  # whatever .env says: the tests read the traces
MEMORY = InMemorySpanExporter()
LANGFUSE = Langfuse(public_key="pk-lf-test", secret_key="sk-lf-test", span_exporter=MEMORY)
config.LANGFUSE_PUBLIC_KEY = "pk-lf-test"


class ScriptedModel:
    """Stands in for GeminiModel: answers with the prepared replies, in order, and keeps what
    each request sent (the user's text, or the tool results)."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.sent = []

    def send_text(self, text, previous_id, instruction):
        self.sent.append(text)
        return self.replies.pop(0)

    def send_results(self, results, previous_id, instruction):
        self.sent.append(results)
        return self.replies.pop(0)


@pytest.fixture
def script():
    """script(Reply(...), Reply(...)) is a model that answers with those replies."""
    return ScriptedModel


@pytest.fixture
def user(tmp_path, monkeypatch):
    """A fresh database in this test's folder, with one user, Ana, and two logged trips.
    Returns Ana's user id."""
    monkeypatch.setattr(config, "DB_FILE", tmp_path / "destiny.db")
    store.init_db()
    user_id, _ = store.create_user("ana", "secret123")
    assert user_id is not None
    store.add_trip(user_id, "barcelona", 5, "Best tapas of my life.", "2026-03-10", "2026-03-14", 420.0)
    store.add_trip(user_id, "rome", 3, "Crowded.", "2026-06-02", "2026-06-06", 610.0)
    return user_id


@pytest.fixture
def spans():
    """spans() returns the spans this test recorded, as the Langfuse SDK would send them."""
    LANGFUSE.flush()  # what earlier tests recorded goes out before it is cleared
    MEMORY.clear()

    def recorded():
        LANGFUSE.flush()  # the SDK sends in batches
        return MEMORY.get_finished_spans()

    return recorded
