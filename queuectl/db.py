
import sqlite3
import threading
import os
from contextlib import contextmanager

DB_PATH = os.getenv("QUEUECTL_DB", os.path.join(os.getcwd(), "queuectl.db"))
_LOCK = threading.Lock()

def get_connection():
    # sqlite3 connections are not thread-safe by default; set check_same_thread False
    conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def migrate():
    with _LOCK:
        conn = get_connection()
        cur = conn.cursor()
        # jobs table
        cur.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            command TEXT NOT NULL,
            state TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            max_retries INTEGER NOT NULL DEFAULT 3,
            run_after INTEGER DEFAULT 0,  -- epoch seconds; for backoff scheduling
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """)
        # dlq table (optional: mirror fields)
        cur.execute("""
        CREATE TABLE IF NOT EXISTS dlq (
            id TEXT PRIMARY KEY,
            command TEXT NOT NULL,
            attempts INTEGER NOT NULL,
            max_retries INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            failed_at TEXT NOT NULL,
            reason TEXT
        )
        """)
        # simple meta/config table
        cur.execute("""
        CREATE TABLE IF NOT EXISTS config (
            key TEXT PRIMARY KEY,
            value TEXT
        )
        """)
        conn.commit()
        conn.close()

@contextmanager
def conn_cursor():
    conn = get_connection()
    try:
        yield conn, conn.cursor()
        conn.commit()
    finally:
        conn.close()
