"""The records: users and the trips they logged. The only code that reads or writes them.

SQLite for now, one file (config.DB_FILE). The tools and the pages only call the functions
below, so moving the records to MongoDB Atlas later changes this module and nothing else.
"""

import hashlib
import hmac
import os
import sqlite3
from typing import Any

from destiny import config

Row = sqlite3.Row
TRANSIENT = (sqlite3.OperationalError,)  # e.g. "database is locked": worth one more try for a read


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_FILE)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["username"]
    return conn


def init_db() -> None:
    """Create the tables if they do not exist yet. Safe to run every time."""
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
    with connect() as conn:
        row = conn.execute(
            "SELECT id, password_hash FROM users WHERE username = ?",
            (username.strip().lower(),),
        ).fetchone()
    if row and check_password(password, row["password_hash"]):
        return row["id"]
    return None


def get_user(user_id: int) -> Row | None:
    with connect() as conn:
        return conn.execute(
            "SELECT id, username, bio, home_city FROM users WHERE id = ?", (user_id,)
        ).fetchone()


def list_users() -> list[Row]:
    with connect() as conn:
        return conn.execute("SELECT id, username FROM users ORDER BY username").fetchall()


def update_bio(user_id: int, bio: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE users SET bio = ? WHERE id = ?", (bio, user_id))


# ------------------------------------------------------------ trips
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
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO trips (user_id, city_id, start_date, end_date, rating, review, budget_eur) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, city_id, start_date, end_date, rating, review, budget_eur),
        )
        assert cur.lastrowid is not None
        return cur.lastrowid


def user_trips(user_id: int) -> list[Row]:
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM trips WHERE user_id = ? ORDER BY COALESCE(start_date, '') DESC, id DESC",
            (user_id,),
        ).fetchall()


def get_trip(user_id: int, trip_id: int) -> dict[str, Any] | None:
    """One of this user's trips, or None. Another user's trip is never returned."""
    with connect() as conn:
        row = conn.execute("SELECT * FROM trips WHERE id = ? AND user_id = ?", (trip_id, user_id)).fetchone()
    return dict(row) if row else None


def delete_trip(user_id: int, trip_id: int) -> bool:
    """The user_id in the WHERE means you can only delete your own trips. True if one was deleted."""
    with connect() as conn:
        cur = conn.execute("DELETE FROM trips WHERE id = ? AND user_id = ?", (trip_id, user_id))
        return cur.rowcount > 0


def user_stats(user_id: int) -> dict[str, Any]:
    with connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n, COUNT(DISTINCT city_id) AS cities, AVG(rating) AS avg_rating "
            "FROM trips WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    return {"trips": row["n"], "cities": row["cities"], "avg_rating": row["avg_rating"]}
