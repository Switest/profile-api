from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
import sqlite3
import uuid
import time
from datetime import datetime, timezone
import os

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

DATABASE = os.environ.get('DATABASE_PATH', 'profiles.db')

# UUID v7 generation
def uuid7():
    """Generate a UUID v7 (time-ordered UUID)"""
    timestamp_ms = int(time.time() * 1000)
    timestamp_hex = format(timestamp_ms, '012x')
    random_bits = format(uuid.uuid4().int & ((1 << 62) - 1), '016x')
    uuid_hex = timestamp_hex[:8] + '-' + timestamp_hex[8:12] + '-7' + random_bits[:3] + '-' + format((int(random_bits[3], 16) & 0x3) | 0x8, 'x') + random_bits[4:7] + '-' + random_bits[7:19]
    return uuid_hex

def get_db():
    """Get database connection"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize the database"""
    conn = get_db()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS profiles (
            id TEXT PRIMARY KEY,
            name TEXT UNIQUE NOT NULL,
            gender TEXT NOT NULL,
            gender_probability REAL NOT NULL,
            sample_size INTEGER NOT NULL,
            age INTEGER NOT NULL,
            age_group TEXT NOT NULL,
            country_id TEXT NOT NULL,
            country_probability REAL NOT NULL,
            created_at TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()

def get_age_group(age):
    """Classify age into age groups"""
    if age <= 12:
        return "child"
    elif age <= 19:
        return "teenager"
    elif age <= 59:
        return "adult"
    else:
        return "senior"

def fetch_genderize(name):
    """Fetch gender data from Genderize API"""
    try:
        response = requests.get(f"https://api.genderize.io?name={name}", timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.RequestException:
        return None

def fetch_agify(name):
    """Fetch age data from Agify API"""
    try:
        response = requests.get(f"https://api.agify.io?name={name}", timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.RequestException:
        return None

def fetch_nationalize(name):
    """Fetch nationality data from Nationalize API"""
    try:
        response = requests.get(f"https://api.nationalize.io?name={name}", timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.RequestException:
        return None

def profile_to_dict(row, full=True):
    """Convert database row to dictionary"""
    if full:
        return {
            "id": row["id"],
            "name": row["name"],
            "gender": row["gender"],
            "gender_probability": row["gender_probability"],
            "sample_size": row["sample_size"],
            "age": row["age"],
            "age_group": row["age_group"],
            "country_id": row["country_id"],
            "country_probability": row["country_probability"],
            "created_at": row["created_at"]
        }
    else:
        return {
            "id": row["id"],
            "name": row["name"],
            "gender": row["gender"],
            "age": row["age"],
            "age_group": row["age_group"],
            "country_id": row["country_id"]
        }

@app.route('/api/profiles', methods=['POST'])
def create_profile():
    """Create a new profile"""
    data = request.get_json()

    if data is None:
        return jsonify({"status": "error", "message": "Invalid JSON body"}), 400

    if "name" not in data:
        return jsonify({"status": "error", "message": "Missing required field: name"}), 400

    name = data.get("name")

    if not isinstance(name, str):
        return jsonify({"status": "error", "message": "Invalid type for field: name"}), 422

    name = name.strip().lower()

    if not name:
        return jsonify({"status": "error", "message": "Name cannot be empty"}), 400

    # Check if profile already exists
    conn = get_db()
    cursor = conn.execute("SELECT * FROM profiles WHERE name = ?", (name,))
    existing = cursor.fetchone()

    if existing:
        conn.close()
        return jsonify({
            "status": "success",
            "message": "Profile already exists",
            "data": profile_to_dict(existing)
        }), 200

    # Fetch data from external APIs
    genderize_data = fetch_genderize(name)
    if genderize_data is None:
        conn.close()
        return jsonify({"status": "error", "message": "Genderize returned an invalid response"}), 502

    if genderize_data.get("gender") is None or genderize_data.get("count", 0) == 0:
        conn.close()
        return jsonify({"status": "error", "message": "Genderize returned an invalid response"}), 502

    agify_data = fetch_agify(name)
    if agify_data is None:
        conn.close()
        return jsonify({"status": "error", "message": "Agify returned an invalid response"}), 502

    if agify_data.get("age") is None:
        conn.close()
        return jsonify({"status": "error", "message": "Agify returned an invalid response"}), 502

    nationalize_data = fetch_nationalize(name)
    if nationalize_data is None:
        conn.close()
        return jsonify({"status": "error", "message": "Nationalize returned an invalid response"}), 502

    countries = nationalize_data.get("country", [])
    if not countries:
        conn.close()
        return jsonify({"status": "error", "message": "Nationalize returned an invalid response"}), 502

    # Get the country with highest probability
    top_country = max(countries, key=lambda x: x.get("probability", 0))

    # Create the profile
    profile_id = uuid7()
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    age = agify_data["age"]
    age_group = get_age_group(age)

    profile = {
        "id": profile_id,
        "name": name,
        "gender": genderize_data["gender"],
        "gender_probability": genderize_data["probability"],
        "sample_size": genderize_data["count"],
        "age": age,
        "age_group": age_group,
        "country_id": top_country["country_id"],
        "country_probability": top_country["probability"],
        "created_at": created_at
    }

    conn.execute('''
        INSERT INTO profiles (id, name, gender, gender_probability, sample_size, age, age_group, country_id, country_probability, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (profile["id"], profile["name"], profile["gender"], profile["gender_probability"],
          profile["sample_size"], profile["age"], profile["age_group"], profile["country_id"],
          profile["country_probability"], profile["created_at"]))
    conn.commit()
    conn.close()

    return jsonify({"status": "success", "data": profile}), 201

@app.route('/api/profiles/<profile_id>', methods=['GET'])
def get_profile(profile_id):
    """Get a single profile by ID"""
    conn = get_db()
    cursor = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,))
    profile = cursor.fetchone()
    conn.close()

    if not profile:
        return jsonify({"status": "error", "message": "Profile not found"}), 404

    return jsonify({"status": "success", "data": profile_to_dict(profile)}), 200

@app.route('/api/profiles', methods=['GET'])
def get_all_profiles():
    """Get all profiles with optional filters"""
    gender = request.args.get('gender')
    country_id = request.args.get('country_id')
    age_group = request.args.get('age_group')

    query = "SELECT * FROM profiles WHERE 1=1"
    params = []

    if gender:
        query += " AND LOWER(gender) = LOWER(?)"
        params.append(gender)

    if country_id:
        query += " AND LOWER(country_id) = LOWER(?)"
        params.append(country_id)

    if age_group:
        query += " AND LOWER(age_group) = LOWER(?)"
        params.append(age_group)

    conn = get_db()
    cursor = conn.execute(query, params)
    profiles = cursor.fetchall()
    conn.close()

    return jsonify({
        "status": "success",
        "count": len(profiles),
        "data": [profile_to_dict(p, full=False) for p in profiles]
    }), 200

@app.route('/api/profiles/<profile_id>', methods=['DELETE'])
def delete_profile(profile_id):
    """Delete a profile by ID"""
    conn = get_db()
    cursor = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,))
    profile = cursor.fetchone()

    if not profile:
        conn.close()
        return jsonify({"status": "error", "message": "Profile not found"}), 404

    conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
    conn.commit()
    conn.close()

    return '', 204

@app.errorhandler(500)
def internal_error(error):
    return jsonify({"status": "error", "message": "Internal server error"}), 500

# Initialize database on startup
with app.app_context():
    init_db()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
