
import os
from collections import defaultdict
from datetime import datetime

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from pymongo import MongoClient
from bson import ObjectId
from bson.errors import InvalidId

load_dotenv()

app = Flask(__name__)

# --------------------------------------------------
# MONGODB CONFIGURATION
# --------------------------------------------------

MONGO_URI = os.getenv("MONGO_URI")

if not MONGO_URI:
    raise ValueError("MONGO_URI is missing from your .env file")

client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=10000)

db = client["fitness_app"]
sessions_collection = db["sessions"]

DAYS = [
    "Monday", "Tuesday", "Wednesday", "Thursday",
    "Friday", "Saturday", "Sunday"
]

INTENSITIES = ["Low", "Medium", "High"]


# --------------------------------------------------
# VALIDATE TIME
# --------------------------------------------------

def is_valid_time(value):
    try:
        datetime.strptime(value, "%H:%M")
        return True
    except (ValueError, TypeError):
        return False


# --------------------------------------------------
# FETCH WEEKLY SCHEDULE
# --------------------------------------------------

def fetch_schedule():
    grouped = defaultdict(list)

    for day in DAYS:
        grouped[day] = []

    rows = list(sessions_collection.find({}))

    day_order = {day: index for index, day in enumerate(DAYS)}

    rows.sort(
        key=lambda row: (
            day_order.get(row.get("day_name"), 99),
            row.get("start_time", "")
        )
    )

    for row in rows:
        day_name = row.get("day_name")

        if day_name not in DAYS:
            continue

        grouped[day_name].append({
            "id": str(row["_id"]),
            "day": day_name,
            "start_time": row["start_time"],
            "end_time": row["end_time"],
            "title": row["title"],
            "focus": row["focus"],
            "coach_tip": row["coach_tip"],
            "intensity": row["intensity"],
            "completed": bool(row.get("completed", False))
        })

    return dict(grouped)


# --------------------------------------------------
# HOME PAGE
# --------------------------------------------------

@app.route("/")
def home():
    return render_template(
        "index.html",
        days=DAYS,
        schedule=fetch_schedule()
    )


# --------------------------------------------------
# GET SESSIONS API
# --------------------------------------------------

@app.route("/sessions", methods=["GET"])
def get_sessions():
    return jsonify({
        "days": DAYS,
        "schedule": fetch_schedule()
    })


# --------------------------------------------------
# ADD SESSION API
# --------------------------------------------------

@app.route("/sessions", methods=["POST"])
def add_session():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request data."}), 400

    day = str(data.get("day", "")).strip()
    start_time = str(data.get("start_time", "")).strip()
    end_time = str(data.get("end_time", "")).strip()
    title = str(data.get("title", "")).strip()
    focus = str(data.get("focus", "")).strip()
    coach_tip = str(data.get("coach_tip", "")).strip()
    intensity = str(data.get("intensity", "")).strip()

    if not all([
        day, start_time, end_time,
        title, focus, coach_tip, intensity
    ]):
        return jsonify({"error": "All fields are required."}), 400

    if day not in DAYS:
        return jsonify({"error": "Invalid day selected."}), 400

    if intensity not in INTENSITIES:
        return jsonify({"error": "Invalid intensity selected."}), 400

    if not is_valid_time(start_time) or not is_valid_time(end_time):
        return jsonify({"error": "Invalid time format."}), 400

    if start_time >= end_time:
        return jsonify({
            "error": "End time must be later than start time."
        }), 400

    sessions_collection.insert_one({
        "day_name": day,
        "start_time": start_time,
        "end_time": end_time,
        "title": title,
        "focus": focus,
        "coach_tip": coach_tip,
        "intensity": intensity,
        "completed": False
    })

    return jsonify({
        "message": "Session added successfully.",
        "schedule": fetch_schedule()
    }), 201


# --------------------------------------------------
# TOGGLE SESSION COMPLETION
# --------------------------------------------------

@app.route("/sessions/<session_id>/toggle", methods=["POST"])
def toggle_session(session_id):

    try:
        mongo_id = ObjectId(session_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Invalid session ID."}), 400

    session = sessions_collection.find_one({"_id": mongo_id})

    if session is None:
        return jsonify({"error": "Session not found."}), 404

    updated_status = not bool(session.get("completed", False))

    sessions_collection.update_one(
        {"_id": mongo_id},
        {"$set": {"completed": updated_status}}
    )

    return jsonify({
        "message": "Session updated successfully.",
        "completed": updated_status,
        "schedule": fetch_schedule()
    })


# --------------------------------------------------
# START APPLICATION
# --------------------------------------------------

if __name__ == "__main__":
    app.run(debug=False)
