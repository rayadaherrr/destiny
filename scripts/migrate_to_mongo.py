"""Copy the users and trips from the SQLite file (destiny.db) into MongoDB Atlas, once.

Run with:  uv run python scripts/migrate_to_mongo.py
Needs MONGODB_URI in .env. The ids are kept, so every trip stays with its user, and the counters
start after the highest id, so a new user or trip never gets an old id. If Atlas already has
users, nothing is copied: run it only once.
"""

import sqlite3

from destiny import config, store

if not config.MONGODB_URI:
    raise SystemExit("No MONGODB_URI in .env. Add it first.")

# 1. Read everything from the SQLite file.
conn = sqlite3.connect(config.DB_FILE)
conn.row_factory = sqlite3.Row
users = [dict(row) for row in conn.execute("SELECT * FROM users")]
trips = [dict(row) for row in conn.execute("SELECT * FROM trips")]
conn.close()

# 2. Switch the store to Atlas for the rest of this script, and make the indexes.
config.STORE = "mongo"
store.init_db()
if store.mongo("users").count_documents({}) > 0:
    raise SystemExit("Atlas already has users: nothing copied. This script runs only once.")

# 3. In MongoDB the id field is called "_id".
for user in users:
    user["_id"] = user.pop("id")
for trip in trips:
    trip["_id"] = trip.pop("id")
if users:
    store.mongo("users").insert_many(users)
if trips:
    store.mongo("trips").insert_many(trips)

# 4. The counters continue after the highest id copied.
for name, rows in (("users", users), ("trips", trips)):
    highest = max((row["_id"] for row in rows), default=0)
    store.mongo("counters").update_one({"_id": name}, {"$max": {"value": highest}}, upsert=True)

print(f"Copied {len(users)} users and {len(trips)} trips to MongoDB Atlas ✅")