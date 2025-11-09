# queuectl/models.py
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
import os

# DB path (keep consistent)
DB_PATH = os.getenv("QUEUECTL_DB", os.path.join(os.getcwd(), "queuectl.db"))

def ISO():
    return datetime.now(timezone.utc).isoformat()

@contextmanager
def conn_cursor():
    conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    try:
        yield conn, cur
    finally:
        conn.close()

def migrate():
    with conn_cursor() as (conn, cur):
        # jobs table
        cur.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            command TEXT NOT NULL,
            state TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            max_retries INTEGER NOT NULL DEFAULT 3,
            run_after REAL NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """)
        # dead letter queue table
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
        # config table
        cur.execute("""
        CREATE TABLE IF NOT EXISTS config (
            key TEXT PRIMARY KEY,
            value TEXT
        )
        """)
        conn.commit()

# Initialize DB on import
migrate()


# ---------------------------
# Job operations
# ---------------------------

def insert_job(job):
    created_at = job.get("created_at") or ISO()
    updated_at = job.get("updated_at") or ISO()
    with conn_cursor() as (conn, cur):
        cur.execute("""
        INSERT INTO jobs (id, command, state, attempts, max_retries, run_after, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            job["id"],
            job["command"],
            job.get("state", "pending"),
            job.get("attempts", 0),
            job.get("max_retries", 3),
            job.get("run_after", 0),
            created_at,
            updated_at,
        ))
        conn.commit()

def list_jobs(state=None):
    with conn_cursor() as (conn, cur):
        if state:
            cur.execute("SELECT * FROM jobs WHERE state=? ORDER BY created_at ASC", (state,))
        else:
            cur.execute("SELECT * FROM jobs ORDER BY created_at ASC")
        rows = cur.fetchall()
        return [dict(r) for r in rows]

def job_stats():
    with conn_cursor() as (conn, cur):
        cur.execute("SELECT state, COUNT(*) AS count FROM jobs GROUP BY state")
        stats = {r["state"]: r["count"] for r in cur.fetchall()}
        for s in ["pending","processing","completed","failed","dead"]:
            stats.setdefault(s, 0)
        return stats

# ---------------------------
# Atomic fetch and locking
# ---------------------------

def fetch_pending_job_atomic(now_ts=None):
    """
    Atomically pick one pending job whose run_after <= now,
    mark it 'processing' and return the job as a dict.
    """
    now = now_ts if now_ts is not None else time.time()
    with conn_cursor() as (conn, cur):
        # Use immediate transaction to obtain a write lock for this connection
        cur.execute("BEGIN IMMEDIATE;")
        cur.execute("""
            SELECT * FROM jobs
            WHERE state='pending' AND run_after <= ?
            ORDER BY created_at ASC
            LIMIT 1
        """, (now,))
        row = cur.fetchone()
        if not row:
            conn.commit()
            return None
        job = dict(row)
        cur.execute("UPDATE jobs SET state='processing', updated_at=? WHERE id=?",
                    (ISO(), job["id"]))
        conn.commit()
        # return fresh dict (attempts field still old; caller should re-read if needed)
        return job

def update_job_after_success(job_id):
    with conn_cursor() as (conn, cur):
        cur.execute("UPDATE jobs SET state='completed', updated_at=? WHERE id=?",
                    (ISO(), job_id))
        conn.commit()

def schedule_retry(job_id, attempts, backoff_seconds):
    """
    Set job back to pending with updated attempts and run_after time.
    backoff_seconds is added to current time.
    """
    run_after = time.time() + backoff_seconds
    with conn_cursor() as (conn, cur):
        cur.execute("""
            UPDATE jobs
            SET state='pending', attempts=?, run_after=?, updated_at=?
            WHERE id=?
        """, (attempts, run_after, ISO(), job_id))
        conn.commit()

def move_job_to_dlq(job_id, reason=""):
    """
    Move a job to the dlq table and remove from jobs table.
    """
    with conn_cursor() as (conn, cur):
        cur.execute("SELECT * FROM jobs WHERE id=?", (job_id,))
        r = cur.fetchone()
        if not r:
            return False
        cur.execute("""
            INSERT OR REPLACE INTO dlq (id, command, attempts, max_retries, created_at, updated_at, failed_at, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (r["id"], r["command"], r["attempts"], r["max_retries"], r["created_at"], r["updated_at"], ISO(), reason))
        cur.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        conn.commit()
        return True

def list_dlq():
    with conn_cursor() as (conn, cur):
        cur.execute("SELECT * FROM dlq ORDER BY failed_at DESC")
        return [dict(r) for r in cur.fetchall()]

def retry_dlq_job(job_id):
    """
    Move a job from dlq back into jobs as pending with attempts reset to 0.
    """
    with conn_cursor() as (conn, cur):
        cur.execute("SELECT * FROM dlq WHERE id=?", (job_id,))
        r = cur.fetchone()
        if not r:
            return False
        now = ISO()
        cur.execute("""
            INSERT OR REPLACE INTO jobs (id, command, state, attempts, max_retries, run_after, created_at, updated_at)
            VALUES (?, ?, 'pending', 0, ?, 0, ?, ?)
        """, (r["id"], r["command"], r["max_retries"], r["created_at"], now))
        cur.execute("DELETE FROM dlq WHERE id=?", (job_id,))
        conn.commit()
        return True

# ---------------------------
# Config helpers (simple)
# ---------------------------

def set_config(key, value):
    with conn_cursor() as (conn, cur):
        cur.execute("INSERT OR REPLACE INTO config (key,value) VALUES (?,?)", (key, str(value)))
        conn.commit()

def get_config(key, default=None):
    with conn_cursor() as (conn, cur):
        cur.execute("SELECT value FROM config WHERE key=?", (key,))
        r = cur.fetchone()
        if not r:
            return default
        return r["value"]
