"""
EduGrant – Flask Application
Database: SQLite via Python sqlite3
"""

import sqlite3, hashlib, os, json
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), 'data', 'edugrant.db')

# ─────────────────────────────────────────────
# DB Connection
# ─────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


# ─────────────────────────────────────────────
# Schema Init
# ─────────────────────────────────────────────
def init_db():
    conn = get_db()
    c = conn.cursor()

    c.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT DEFAULT 'STUDENT',
        email_verified INTEGER DEFAULT 0,
        created_at TEXT DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS profiles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE NOT NULL,
        dob TEXT,
        gender TEXT,
        category TEXT,
        state TEXT,
        family_income INTEGER DEFAULT 0,
        disability TEXT DEFAULT 'None',
        sports_quota INTEGER DEFAULT 0,
        education_level TEXT,
        course TEXT,
        institution TEXT,
        university TEXT,
        year_of_study TEXT,
        cgpa REAL DEFAULT 0,
        field_of_study TEXT,
        entrance_exams TEXT,
        achievements TEXT,
        FOREIGN KEY (user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        scholarship_id INTEGER NOT NULL,
        applied_on TEXT DEFAULT (datetime('now')),
        status TEXT DEFAULT 'Submitted',
        UNIQUE(user_id, scholarship_id),
        FOREIGN KEY (user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS saved_scholarships (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        scholarship_id INTEGER NOT NULL,
        saved_on TEXT DEFAULT (datetime('now')),
        UNIQUE(user_id, scholarship_id),
        FOREIGN KEY (user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        icon TEXT DEFAULT '🔔',
        title TEXT NOT NULL,
        message TEXT,
        is_read INTEGER DEFAULT 0,
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS match_cache (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE NOT NULL,
        results_json TEXT,
        updated_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS news_cache (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cache_key TEXT UNIQUE NOT NULL,
        news_json TEXT NOT NULL,
        fetched_at TEXT DEFAULT (datetime('now')),
        source TEXT DEFAULT 'ai'
    );
    """)

    conn.commit()
    conn.close()
    print("Database initialized.")


# ─────────────────────────────────────────────
# User helpers
# ─────────────────────────────────────────────
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()


def create_user(name, email, password):
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (name, email, password_hash, email_verified) VALUES (?,?,?,1)",
            (name, email, hash_password(password))
        )
        conn.commit()
        user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        # Create empty profile
        conn.execute("INSERT OR IGNORE INTO profiles (user_id) VALUES (?)", (user['id'],))
        # Welcome notification
        conn.execute(
            "INSERT INTO notifications (user_id, icon, title, message) VALUES (?,?,?,?)",
            (user['id'], '🎓', 'Welcome to EduGrant!',
             'Your account is created. Complete your profile to get AI-powered scholarship matches.')
        )
        conn.commit()
        return dict(user)
    except sqlite3.IntegrityError:
        return None
    finally:
        conn.close()


def get_user_by_email(email):
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    conn.close()
    return dict(user) if user else None


def get_user_by_id(user_id):
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    conn.close()
    return dict(user) if user else None


def verify_password(email, password):
    user = get_user_by_email(email)
    if user and user['password_hash'] == hash_password(password):
        return user
    return None


# ─────────────────────────────────────────────
# Profile helpers
# ─────────────────────────────────────────────
def get_profile(user_id):
    conn = get_db()
    p = conn.execute("SELECT * FROM profiles WHERE user_id=?", (user_id,)).fetchone()
    conn.close()
    return dict(p) if p else {}


def save_profile(user_id, data):
    conn = get_db()
    fields = ['dob','gender','category','state','family_income','disability',
              'sports_quota','education_level','course','institution',
              'university','year_of_study','cgpa','field_of_study',
              'entrance_exams','achievements']
    sets = ', '.join(f"{f}=?" for f in fields)
    vals = [data.get(f, '') for f in fields] + [user_id]
    conn.execute(f"INSERT OR IGNORE INTO profiles (user_id) VALUES (?)", (user_id,))
    conn.execute(f"UPDATE profiles SET {sets} WHERE user_id=?", vals)
    conn.commit()
    conn.close()


def profile_completion(profile):
    required = ['gender','category','state','family_income','education_level',
                'course','institution','year_of_study','cgpa','field_of_study']
    bonus = ['dob','disability','entrance_exams','achievements']
    req_score = sum(1 for f in required if profile.get(f) and str(profile.get(f)).strip()) / len(required)
    bon_score = sum(1 for f in bonus if profile.get(f) and str(profile.get(f)).strip()) / len(bonus)
    return int(req_score * 70 + bon_score * 30)


# ─────────────────────────────────────────────
# Applications
# ─────────────────────────────────────────────
def get_applications(user_id):
    conn = get_db()
    apps = conn.execute(
        "SELECT * FROM applications WHERE user_id=? ORDER BY applied_on DESC", (user_id,)
    ).fetchall()
    conn.close()
    return [dict(a) for a in apps]


def add_application(user_id, scholarship_id):
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO applications (user_id, scholarship_id) VALUES (?,?)",
            (user_id, scholarship_id)
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def remove_application(user_id, scholarship_id):
    conn = get_db()
    conn.execute(
        "DELETE FROM applications WHERE user_id=? AND scholarship_id=?",
        (user_id, scholarship_id)
    )
    conn.commit()
    conn.close()


def update_application_status(user_id, scholarship_id, status):
    conn = get_db()
    conn.execute(
        "UPDATE applications SET status=? WHERE user_id=? AND scholarship_id=?",
        (status, user_id, scholarship_id)
    )
    conn.commit()
    conn.close()


# ─────────────────────────────────────────────
# Saved Scholarships
# ─────────────────────────────────────────────
def get_saved(user_id):
    conn = get_db()
    saved = conn.execute(
        "SELECT scholarship_id FROM saved_scholarships WHERE user_id=?", (user_id,)
    ).fetchall()
    conn.close()
    return [s['scholarship_id'] for s in saved]


def toggle_saved(user_id, scholarship_id):
    conn = get_db()
    existing = conn.execute(
        "SELECT id FROM saved_scholarships WHERE user_id=? AND scholarship_id=?",
        (user_id, scholarship_id)
    ).fetchone()
    if existing:
        conn.execute(
            "DELETE FROM saved_scholarships WHERE user_id=? AND scholarship_id=?",
            (user_id, scholarship_id)
        )
        action = 'removed'
    else:
        conn.execute(
            "INSERT INTO saved_scholarships (user_id, scholarship_id) VALUES (?,?)",
            (user_id, scholarship_id)
        )
        action = 'saved'
    conn.commit()
    conn.close()
    return action


# ─────────────────────────────────────────────
# Notifications
# ─────────────────────────────────────────────
def get_notifications(user_id):
    conn = get_db()
    notifs = conn.execute(
        "SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 20",
        (user_id,)
    ).fetchall()
    conn.close()
    return [dict(n) for n in notifs]


def add_notification(user_id, icon, title, message):
    conn = get_db()
    conn.execute(
        "INSERT INTO notifications (user_id, icon, title, message) VALUES (?,?,?,?)",
        (user_id, icon, title, message)
    )
    conn.commit()
    conn.close()


def mark_notifications_read(user_id):
    conn = get_db()
    conn.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()


# ─────────────────────────────────────────────
# Match Cache
# ─────────────────────────────────────────────
def get_match_cache(user_id):
    conn = get_db()
    row = conn.execute("SELECT results_json FROM match_cache WHERE user_id=?", (user_id,)).fetchone()
    conn.close()
    if row and row['results_json']:
        return json.loads(row['results_json'])
    return None


def save_match_cache(user_id, results):
    conn = get_db()
    conn.execute(
        "INSERT OR REPLACE INTO match_cache (user_id, results_json, updated_at) VALUES (?,?,datetime('now'))",
        (user_id, json.dumps(results))
    )
    conn.commit()
    conn.close()

# ─────────────────────────────────────────────
# News Cache helpers
# ─────────────────────────────────────────────
def get_news_cache(cache_key):
    conn = get_db()
    row = conn.execute(
        "SELECT news_json, fetched_at FROM news_cache WHERE cache_key=?",
        (cache_key,)
    ).fetchone()
    conn.close()
    if row:
        return json.loads(row["news_json"]), row["fetched_at"]
    return None, None

def save_news_cache(cache_key, news_list, source="ai"):
    conn = get_db()
    conn.execute(
        "INSERT OR REPLACE INTO news_cache (cache_key, news_json, fetched_at, source) VALUES (?,?,datetime('now'),?)",
        (cache_key, json.dumps(news_list), source)
    )
    conn.commit()
    conn.close()

def get_all_news_keys():
    conn = get_db()
    rows = conn.execute("SELECT cache_key, fetched_at FROM news_cache").fetchall()
    conn.close()
    return [(r["cache_key"], r["fetched_at"]) for r in rows]