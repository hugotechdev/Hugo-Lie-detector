import os
import sqlite3
from pathlib import Path

DB_PATH = os.environ.get("TIA_DB_PATH", str(Path(__file__).resolve().parent.parent / "truth_ai.sqlite3"))


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with connect() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS cases (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS claims (
            id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
            text TEXT NOT NULL, source TEXT NOT NULL, review_status TEXT NOT NULL DEFAULT 'unverified',
            reviewed_reason TEXT, created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS claims_case_idx ON claims(case_id);
        """)
