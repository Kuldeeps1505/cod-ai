import os
import json
import sqlite3
from datetime import datetime
from typing import Dict, Any

# Simple MVP Logging (SQLite)

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "feedback.db")

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            session_id TEXT,
            event_type TEXT,
            data_json TEXT
        )
    ''')
    conn.commit()
    conn.close()

def log_event(session_id: str, event_type: str, data: Dict[str, Any]):
    """
    Logs an event to the local SQLite database.
    event_type: 'generation_completed', 'accepted', 'rejected', 'platform_pack_created', etc.
    """
    if not os.path.exists(DB_PATH):
        init_db()
        
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO events (timestamp, session_id, event_type, data_json) VALUES (?, ?, ?, ?)",
        (datetime.utcnow().isoformat(), session_id, event_type, json.dumps(data))
    )
    conn.commit()
    conn.close()
