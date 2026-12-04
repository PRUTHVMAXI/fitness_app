
import os
import sqlite3

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SQLITE_PATH = os.path.join(BASE_DIR, "database.db")

MONGO_URI = os.getenv("MONGO_URI")

if not MONGO_URI:
    raise ValueError("MONGO_URI is missing from your .env file")

# Connect to MongoDB
client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=10000)
client.admin.command("ping")

db = client["fitness_app"]
sessions_collection = db["sessions"]

# Safety check: never overwrite existing MongoDB records
existing_count = sessions_collection.count_documents({})

if existing_count > 0:
    print(f"Migration stopped: MongoDB already has {existing_count} sessions.")
    print("No existing MongoDB data was changed.")
    client.close()
    raise SystemExit

# Read existing SQLite records
conn = sqlite3.connect(SQLITE_PATH)
conn.row_factory = sqlite3.Row

rows = conn.execute("""
    SELECT
        day_name, start_time, end_time,
        title, focus, coach_tip, intensity, completed
    FROM sessions
""").fetchall()

conn.close()

if not rows:
    print("No sessions found in database.db. Nothing was migrated.")
    client.close()
    raise SystemExit

# Convert SQLite records into MongoDB documents
documents = []

for row in rows:
    documents.append({
        "day_name": row["day_name"],
        "start_time": row["start_time"],
        "end_time": row["end_time"],
        "title": row["title"],
        "focus": row["focus"],
        "coach_tip": row["coach_tip"],
        "intensity": row["intensity"],
        "completed": bool(row["completed"])
    })

result = sessions_collection.insert_many(documents)

print("Migration completed successfully!")
print(f"Sessions migrated: {len(result.inserted_ids)}")

client.close()
