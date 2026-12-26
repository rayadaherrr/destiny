"""The records: users and the trips they logged. The only code that reads or writes them.

Two places to keep them, chosen by config.STORE:
- "sqlite" (the default): one file, config.DB_FILE. The tests always use it.
- "mongo": MongoDB Atlas, at config.MONGODB_URI. The deployed app uses it, because Streamlit
  Community Cloud does not keep the app's files when it restarts.
Every function below works the same with both and returns plain dicts, so the tools and the
pages never know which one is in use.
"""

import hashlib
import hmac
import json
import os
import sqlite3
from typing import Any

from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.collection import Collection
from pymongo.errors import AutoReconnect, DuplicateKeyError

from destiny import config

Row = dict[str, Any]  # a user or a trip: row["username"], row["city_id"]
# Worth one more try for a read: SQLite's "database is locked", or a dropped connection to Atlas.
TRANSIENT = (sqlite3.OperationalError, AutoReconnect)
TRIP_FIELDS = ("user_id", "city_id", "start_date", "end_date", "rating", "review", "budget_eur")

_client: MongoClient[dict[str, Any]] | None = None  # made once, on the first Atlas call


def using_mongo() -> bool:
    return config.STORE == "mongo"


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_FILE)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["username"]
    return conn


def mongo(name: str) -> Collection[dict[str, Any]]:
    """One collection of the Atlas database: "users", "trips" or "counters"."""
    global _client
    if _client is None:
        _client = MongoClient(config.MONGODB_URI, serverSelectionTimeoutMS=10_000)
    return _client[config.MONGODB_DB][name]


def next_id(name: str) -> int:
    """A new id for a user or a trip, from a counter in Atlas. Like SQLite's AUTOINCREMENT, an id
    is never reused, so a stale delete cannot hit a newer trip."""
    counter = mongo("counters").find_one_and_update(
        {"_id": name}, {"$inc": {"value": 1}}, upsert=True, return_document=ReturnDocument.AFTER
    )
    assert counter is not None  # upsert=True: the counter exists after this call
    return int(counter["value"])


def init_db() -> None:
    """Create the tables (SQLite) or the indexes (Atlas) if they do not exist yet. Safe to run every time."""
    if using_mongo():
        mongo("users").create_index("username", unique=True)  # two users can't share a name
        mongo("trips").create_index("user_id")  # finding one user's trips stays fast
        mongo("plans").create_index("user_id")
        return
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                username      TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                bio           TEXT NOT NULL DEFAULT '',
                home_city     TEXT NOT NULL DEFAULT 'lisbon'
            )""")
        # AUTOINCREMENT: an id is never reused, so a stale delete cannot hit a newer trip.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS trips (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    INTEGER NOT NULL REFERENCES users(id),
                city_id    TEXT NOT NULL,
                start_date TEXT,
                end_date   TEXT,
                rating     INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
                review     TEXT NOT NULL DEFAULT '',
                budget_eur REAL
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS plans (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    INTEGER NOT NULL REFERENCES users(id),
                city_id    TEXT NOT NULL,
                start_date TEXT,
                end_date   TEXT,
                checked    TEXT NOT NULL DEFAULT '[]'
            )""")


# ------------------------------------------------------------ passwords
def hash_password(password: str, salt: bytes | None = None) -> str:
    """Never store a password as text. Store a salted hash instead."""
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return salt.hex() + ":" + digest.hex()


def check_password(password: str, stored: str) -> bool:
    salt_hex, _ = stored.split(":")
    candidate = hash_password(password, bytes.fromhex(salt_hex))
    return hmac.compare_digest(candidate, stored)


# ------------------------------------------------------------ users
def create_user(username: str, password: str) -> tuple[int | None, str | None]:
    """Returns (user_id, None) on success, or (None, 'error message')."""
    username = username.strip().lower()
    if len(username) < 3:
        return None, "Username must have at least 3 characters."
    if len(password) < 6:
        return None, "Password must have at least 6 characters."
    if using_mongo():
        try:
            user_id = next_id("users")
            mongo("users").insert_one(
                {
                    "_id": user_id,
                    "username": username,
                    "password_hash": hash_password(password),
                    "bio": "",
                    "home_city": "lisbon",
                }
            )
            return user_id, None
        except DuplicateKeyError:  # the unique index on username
            return None, "That username is already taken."
    try:
        with connect() as conn:
            cur = conn.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username, hash_password(password)),
            )
            return cur.lastrowid, None
    except sqlite3.IntegrityError:
        return None, "That username is already taken."


def login(username: str, password: str) -> int | None:
    """Returns the user's id, or None if the username or password is wrong."""
    username = username.strip().lower()
    if using_mongo():
        doc = mongo("users").find_one({"username": username})
        row = {"id": doc["_id"], "password_hash": doc["password_hash"]} if doc else None
    else:
        with connect() as conn:
            found = conn.execute(
                "SELECT id, password_hash FROM users WHERE username = ?", (username,)
            ).fetchone()
        row = dict(found) if found else None
    if row and check_password(password, row["password_hash"]):
        return int(row["id"])
    return None


def get_user(user_id: int) -> Row | None:
    if using_mongo():
        doc = mongo("users").find_one({"_id": user_id})
        if doc is None:
            return None
        return {
            "id": doc["_id"],
            "username": doc["username"],
            "bio": doc["bio"],
            "home_city": doc["home_city"],
        }
    with connect() as conn:
        row = conn.execute(
            "SELECT id, username, bio, home_city FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    return dict(row) if row else None


def list_users() -> list[Row]:
    if using_mongo():
        docs = mongo("users").find({}, {"username": 1}).sort("username", ASCENDING)
        return [{"id": doc["_id"], "username": doc["username"]} for doc in docs]
    with connect() as conn:
        return [dict(row) for row in conn.execute("SELECT id, username FROM users ORDER BY username")]


def update_bio(user_id: int, bio: str) -> None:
    if using_mongo():
        mongo("users").update_one({"_id": user_id}, {"$set": {"bio": bio}})
        return
    with connect() as conn:
        conn.execute("UPDATE users SET bio = ? WHERE id = ?", (bio, user_id))


def delete_user(user_id: int) -> None:
    """Delete a user and every trip and plan they made. It can't be undone: the page asks first."""
    if using_mongo():
        mongo("trips").delete_many({"user_id": user_id})
        mongo("plans").delete_many({"user_id": user_id})
        mongo("users").delete_one({"_id": user_id})
        return
    with connect() as conn:
        conn.execute("DELETE FROM trips WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM plans WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))


# ------------------------------------------------------------ trips
def trip_row(doc: dict[str, Any]) -> Row:
    """An Atlas trip in the same shape as a SQLite row: the id is called "id", not "_id"."""
    return {"id": doc["_id"], **{field: doc.get(field) for field in TRIP_FIELDS}}


def add_trip(
    user_id: int,
    city_id: str,
    rating: int,
    review: str = "",
    start_date: str | None = None,
    end_date: str | None = None,
    budget_eur: float | None = None,
) -> int:
    """Saves one trip and returns its new id."""
    if using_mongo():
        trip_id = next_id("trips")
        mongo("trips").insert_one(
            {
                "_id": trip_id,
                "user_id": user_id,
                "city_id": city_id,
                "start_date": start_date,
                "end_date": end_date,
                "rating": rating,
                "review": review,
                "budget_eur": budget_eur,
            }
        )
        return trip_id
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO trips (user_id, city_id, start_date, end_date, rating, review, budget_eur) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, city_id, start_date, end_date, rating, review, budget_eur),
        )
        assert cur.lastrowid is not None
        return cur.lastrowid


def user_trips(user_id: int) -> list[Row]:
    """Newest first; trips without dates come last (in both stores)."""
    if using_mongo():
        docs = (
            mongo("trips").find({"user_id": user_id}).sort([("start_date", DESCENDING), ("_id", DESCENDING)])
        )
        return [trip_row(doc) for doc in docs]
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM trips WHERE user_id = ? ORDER BY COALESCE(start_date, '') DESC, id DESC",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_trip(user_id: int, trip_id: int) -> Row | None:
    """One of this user's trips, or None. Another user's trip is never returned."""
    if using_mongo():
        doc = mongo("trips").find_one({"_id": trip_id, "user_id": user_id})
        return trip_row(doc) if doc else None
    with connect() as conn:
        row = conn.execute("SELECT * FROM trips WHERE id = ? AND user_id = ?", (trip_id, user_id)).fetchone()
    return dict(row) if row else None


def delete_trip(user_id: int, trip_id: int) -> bool:
    """The user_id in the filter means you can only delete your own trips. True if one was deleted."""
    if using_mongo():
        return mongo("trips").delete_one({"_id": trip_id, "user_id": user_id}).deleted_count > 0
    with connect() as conn:
        cur = conn.execute("DELETE FROM trips WHERE id = ? AND user_id = ?", (trip_id, user_id))
        return cur.rowcount > 0


def user_stats(user_id: int) -> dict[str, Any]:
    trips = user_trips(user_id)
    ratings = [trip["rating"] for trip in trips]
    return {
        "trips": len(trips),
        "cities": len({trip["city_id"] for trip in trips}),
        "avg_rating": sum(ratings) / len(ratings) if ratings else None,
    }


# ------------------------------------------------------------ plans (trips the user is planning)
PLAN_FIELDS = ("user_id", "city_id", "start_date", "end_date", "checked")


def plan_row(plan: dict[str, Any]) -> Row:
    """A plan in the same shape from both stores: "id", and "checked" as a list of item names."""
    if "_id" in plan:  # from Atlas
        return {"id": plan["_id"], **{field: plan.get(field) for field in PLAN_FIELDS}}
    return {**plan, "checked": json.loads(plan["checked"])}  # SQLite keeps the list as JSON text


def add_plan(user_id: int, city_id: str, start_date: str | None = None, end_date: str | None = None) -> int:
    """Saves one planned trip, with nothing ticked yet, and returns its new id."""
    if using_mongo():
        plan_id = next_id("plans")
        mongo("plans").insert_one(
            {
                "_id": plan_id,
                "user_id": user_id,
                "city_id": city_id,
                "start_date": start_date,
                "end_date": end_date,
                "checked": [],
            }
        )
        return plan_id
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO plans (user_id, city_id, start_date, end_date) VALUES (?, ?, ?, ?)",
            (user_id, city_id, start_date, end_date),
        )
        assert cur.lastrowid is not None
        return cur.lastrowid


def user_plans(user_id: int) -> list[Row]:
    """The user's plans, newest first."""
    if using_mongo():
        return [plan_row(doc) for doc in mongo("plans").find({"user_id": user_id}).sort("_id", DESCENDING)]
    with connect() as conn:
        rows = conn.execute("SELECT * FROM plans WHERE user_id = ? ORDER BY id DESC", (user_id,)).fetchall()
    return [plan_row(dict(row)) for row in rows]


def get_plan(user_id: int, plan_id: int) -> Row | None:
    """One of this user's plans, or None. Another user's plan is never returned."""
    if using_mongo():
        doc = mongo("plans").find_one({"_id": plan_id, "user_id": user_id})
        return plan_row(doc) if doc else None
    with connect() as conn:
        row = conn.execute("SELECT * FROM plans WHERE id = ? AND user_id = ?", (plan_id, user_id)).fetchone()
    return plan_row(dict(row)) if row else None


def set_plan_checked(user_id: int, plan_id: int, checked: list[str]) -> None:
    """Replace the plan's ticked checklist items. Only the owner's plan changes."""
    if using_mongo():
        mongo("plans").update_one({"_id": plan_id, "user_id": user_id}, {"$set": {"checked": checked}})
        return
    with connect() as conn:
        conn.execute(
            "UPDATE plans SET checked = ? WHERE id = ? AND user_id = ?",
            (json.dumps(checked), plan_id, user_id),
        )


def delete_plan(user_id: int, plan_id: int) -> bool:
    """Only the owner's plan is deleted. True if one was."""
    if using_mongo():
        return mongo("plans").delete_one({"_id": plan_id, "user_id": user_id}).deleted_count > 0
    with connect() as conn:
        cur = conn.execute("DELETE FROM plans WHERE id = ? AND user_id = ?", (plan_id, user_id))
        return cur.rowcount > 0
