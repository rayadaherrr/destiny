"""Settings: the only module that reads the environment. A variable already set wins over .env,
which is how a host (Streamlit Community Cloud) passes its secrets.

Setting                       Values; default                    What it does
GOOGLE_API_KEY                a key; none                        needed for every model call
MODEL                         a model id; gemini-3.5-flash-lite  the model the agent and the finder use
DESTINY_DB                    a path; destiny.db                 the SQLite file with users and trips
DESTINY_STORE                 sqlite, mongo; sqlite              mongo: users and trips live in MongoDB Atlas
MONGODB_URI                   a connection string; none          the Atlas cluster, needed with DESTINY_STORE=mongo
LANGFUSE_PUBLIC_KEY           a key; none                        with the secret key: tracing on
LANGFUSE_SECRET_KEY           a key; none                        with the public key: tracing on
LANGFUSE_TRACING_ENABLED      true, false; true                  false: no tracing, even with keys
LANGFUSE_BASE_URL             a URL; https://cloud.langfuse.com  the Langfuse region (EU by default)
LANGFUSE_TRACING_ENVIRONMENT  a name; default                    a tag on every trace (production when deployed)
TRACE_CONTENT                 true, false; false                 true: traces hold messages, replies and tool data

Set in code, below: MAX_ROUNDS, MAX_MESSAGE_CHARS, GUIDE_SECTION_CHARS.
"""

import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent  # the project folder, next to app.py
DATA_DIR = ROOT / "data"  # files the app only reads: cities.json and the city guides
load_dotenv(ROOT / ".env")  # an explicit path: otherwise it also searches parent folders

# Model replies can contain any character. Without this, an emoji crashes a Windows console.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

API_KEY = os.getenv("GOOGLE_API_KEY", "")

# A fixed model id, never a "-latest" alias: the prompts and the evaluation sets were measured
# on this model. Moving to the stronger gemini-3.8-flash is this one line, then a re-run of evals/.
MODEL = os.getenv("MODEL", "gemini-3.5-flash-lite")

DB_FILE = ROOT / os.getenv("DESTINY_DB", "destiny.db")  # relative to ROOT
STORE = os.getenv("DESTINY_STORE", "sqlite").lower()  # where users and trips are kept: sqlite or mongo
MONGODB_URI = os.getenv("MONGODB_URI", "")  # never in Git: in .env, or in the host's secrets
MONGODB_DB = os.getenv("MONGODB_DB", "destiny")  # the database's name inside the Atlas cluster

MAX_ROUNDS = 8  # tool rounds for one message, before the agent stops and says so
MAX_MESSAGE_CHARS = 1000  # longest chat or finder message, checked on the server too
GUIDE_SECTION_CHARS = 1500  # how much of one guide section city_guide returns

LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY", "")
LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY", "")
LANGFUSE_BASE_URL = os.getenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")
LANGFUSE_ENVIRONMENT = os.getenv("LANGFUSE_TRACING_ENVIRONMENT", "default")
TRACING = bool(LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY) and (
    os.getenv("LANGFUSE_TRACING_ENABLED", "true").lower() != "false"
)
TRACE_CONTENT = os.getenv("TRACE_CONTENT", "false").lower() == "true"

# The SDK warns about automatic function calling on every request. That is noise.
logging.getLogger("google_genai.models").setLevel(logging.ERROR)
