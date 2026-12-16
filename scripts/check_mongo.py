"""
Check that we can reach our MongoDB Atlas cluster.

Run with:  uv run python scripts/check_mongo.py
Needs MONGODB_URI in .env (never in Git).
"""
import os

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()                                   # reads .env
uri = os.getenv("MONGODB_URI")
if not uri:
    raise SystemExit("No MONGODB_URI in .env. Add it first.")

client = MongoClient(uri, serverSelectionTimeoutMS=10000)   # wait at most 10 seconds
client.admin.command("ping")                    # a tiny "are you there?" message
print("Connected to MongoDB Atlas ✅")
print("Databases:", client.list_database_names())