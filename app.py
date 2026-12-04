
import os
import sqlite3
from collections import defaultdict
from datetime import datetime

from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

DATABASE_URL = os.environ.get("DATABASE_URL")

DAYS = [
    "Monday", "Tuesday", "Wednesday", "Thursday",
    "Friday", "Saturday", "Sunday"
]

INTENSITIES = ["Low", "Medium", "High"]

DEFAULT_SESSIONS = [
    ("Monday", "06:00", "07:00", "Strength Foundation", "Upper Body", "Push movements, light progressive overload.", "High"),
    ("Tuesday", "06:30", "07:15", "Cardio Builder", "HIIT Run", "Keep sprint intervals sharp and recover fully.", "Medium"),
    ("Wednesday", "07:00", "07:45", "Mobility Reset", "Yoga Flow", "Prioritize hips, thoracic spine, and breathing.", "Low"),
    ("Thursday", "06:00", "07:00", "Power Session", "Lower Body", "Drive through the heels and control the descent.", "High"),
    ("Friday", "06:30", "07:20", "Core and Conditioning", "Circuit", "Move continuously and keep rest tight.", "Medium"),
    ("Saturday", "08:00", "09:00", "Endurance Day", "Cycling", "Stay in a sustainable zone for the first half.", "Medium"),
    ("Sunday", "08:30", "09:00", "Recovery Walk", "Active Recovery", "Keep it easy and use the session to reset.", "Low"),
]


# --------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------

def is_postgres():
    return bool(DATABASE_URL)


def get_connection():
    if is_postgres():
        import psycopg
        from psycopg.rows import dict_row

        database_url = DATABASE_URL

        if database_url.startswith("postgres://"):
            database_url = database_url.replace(
                "postgres://",
                "postgresql://",
                1
            )

        return psycopg.connect(
            database_url,
            row_factory=dict_row
        )

    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn


def execute_query(conn, query, params=()):
    if is_postgres():
        query = query.replace("?", "%s")

    return conn.execute(query, params)


# --------------------------------------------------
# INITIALIZE DATABASE
# --------------------------------------------------

def init_db():
    conn = get_connection()

    if is_postgres():
        create_table = """
            CREATE TABLE IF NOT EXISTS sessions (
                id BIGSERIAL PRIMARY KEY,
                day_name TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                title TEXT NOT NULL,
                focus TEXT NOT NULL,
                coach_tip TEXT NOT NULL,
                intensity TEXT NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0
            )
        """
    else:
        create_table = """
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                day_name TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                title TEXT NOT NULL,
                focus TEXT NOT NULL,
                coach_tip TEXT NOT NULL,
                intensity TEXT NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0
            )
        """

    conn.execute(create_table)

    count = execute_query(
        conn,
        "SELECT COUNT(*) AS count FROM sessions"
    ).fetchone()["count"]

    if count == 0:
        for session in DEFAULT_SESSIONS:
            execute_query(
                conn,
                """
                INSERT INTO sessions (
                    day_name, start_time, end_time,
                    title, focus, coach_tip, intensity
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                session
            )

    conn.commit()
    conn.close()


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
    conn = get_connection()

    rows = execute_query(
        conn,
        """
        SELECT
            id, day_name, start_time, end_time,
            title, focus, coach_tip, intensity, completed
        FROM sessions
        ORDER BY
            CASE day_name
                WHEN 'Monday' THEN 1
                WHEN 'Tuesday' THEN 2
                WHEN 'Wednesday' THEN 3
                WHEN 'Thursday' THEN 4
                WHEN 'Friday' THEN 5
                WHEN 'Saturday' THEN 6
                WHEN 'Sunday' THEN 7
                ELSE 8
            END,
            start_time
        """
    ).fetchall()

    conn.close()

    grouped = defaultdict(list)

    for day in DAYS:
        grouped[day] = []

    for row in rows:
        grouped[row["day_name"]].append({
            "id": row["id"],
            "day": row["day_name"],
            "start_time": row["start_time"],
            "end_time": row["end_time"],
            "title": row["title"],
            "focus": row["focus"],
            "coach_tip": row["coach_tip"],
            "intensity": row["intensity"],
            "completed": bool(row["completed"])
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

    conn = get_connection()

    execute_query(
        conn,
        """
        INSERT INTO sessions (
            day_name, start_time, end_time,
            title, focus, coach_tip, intensity
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            day, start_time, end_time,
            title, focus, coach_tip, intensity
        )
    )

    conn.commit()
    conn.close()

    return jsonify({
        "message": "Session added successfully.",
        "schedule": fetch_schedule()
    }), 201


# --------------------------------------------------
# TOGGLE SESSION COMPLETION
# --------------------------------------------------

@app.route("/sessions/<int:session_id>/toggle", methods=["POST"])
def toggle_session(session_id):
    conn = get_connection()

    session = execute_query(
        conn,
        "SELECT completed FROM sessions WHERE id = ?",
        (session_id,)
    ).fetchone()

    if session is None:
        conn.close()
        return jsonify({"error": "Session not found."}), 404

    updated_status = 0 if session["completed"] else 1

    execute_query(
        conn,
        "UPDATE sessions SET completed = ? WHERE id = ?",
        (updated_status, session_id)
    )

    conn.commit()
    conn.close()

    return jsonify({
        "message": "Session updated successfully.",
        "completed": bool(updated_status),
        "schedule": fetch_schedule()
    })


# --------------------------------------------------
# START APPLICATION
# --------------------------------------------------

init_db()

if __name__ == "__main__":
    app.run(debug=True)
