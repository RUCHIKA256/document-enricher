import sqlite3
import json
from datetime import datetime
from config import DB_PATH

def nowISO():
    return datetime.utcnow().isoformat()

def connect_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def fetch_pending_job(conn):
    cur = conn.cursor()
    cur.execute("""
        SELECT job_id, source_type, content, url, attempt_count
        FROM jobs
        WHERE status='PENDING'
        ORDER BY created_at ASC
        LIMIT 1
    """)
    row = cur.fetchone()
    return dict(row) if row else None

def mark_in_progress(conn, job_id):
    cur = conn.cursor()
    cur.execute("""
        UPDATE jobs
        SET status='IN_PROGRESS', locked_at=CURRENT_TIMESTAMP
        WHERE job_id=? AND status='PENDING'
    """, (job_id,))
    return cur.rowcount == 1

def reclaim_stuck_jobs(conn, timeout_minutes=10):
    cur = conn.cursor()
    cur.execute(f"""
        UPDATE jobs
        SET status='PENDING',
            last_error='reclaimed_stuck_job',
            locked_at=NULL
        WHERE status='IN_PROGRESS'
          AND locked_at IS NOT NULL
          AND datetime(locked_at) < datetime('now', '-{timeout_minutes} minutes')
    """)
    return cur.rowcount

def increment_attempt(conn, job_id):
    cur = conn.cursor()
    cur.execute("""
        UPDATE jobs
        SET attempt_count = attempt_count + 1
        WHERE job_id=?
    """, (job_id,))

def append_progress(conn, job_id, message):
    cur = conn.cursor()
    cur.execute("SELECT progress_log FROM jobs WHERE job_id=?", (job_id,))
    row = cur.fetchone()

    log = json.loads(row[0]) if row and row[0] else []
    log.append({"ts": nowISO(), "message": message})

    cur.execute("""
        UPDATE jobs
        SET progress_log=?
        WHERE job_id=?
    """, (json.dumps(log), job_id))

def store_raw_llm_output(conn, job_id, raw_text):
    cur = conn.cursor()
    cur.execute("""
        UPDATE jobs
        SET raw_llm_output=?
        WHERE job_id=?
    """, (raw_text, job_id))

def mark_completed(conn, job_id, result):
    cur = conn.cursor()
    cur.execute("""
        UPDATE jobs
        SET status='COMPLETED',
            result_json=?,
            locked_at=NULL
        WHERE job_id=?
    """, (json.dumps(result), job_id))

def mark_failed(conn, job_id, error):
    cur = conn.cursor()
    cur.execute("""
        UPDATE jobs
        SET status='FAILED',
            last_error=?,
            locked_at=NULL
        WHERE job_id=?
    """, (error, job_id))

def mark_pending(conn, job_id, error):
    cur = conn.cursor()
    cur.execute("""
        UPDATE jobs
        SET status='PENDING',
            last_error=?,
            locked_at=NULL
        WHERE job_id=?
    """, (error, job_id))

def push_dlq(conn, job_id, payload, error):
    cur = conn.cursor()
    cur.execute("""
        INSERT OR REPLACE INTO dlq_jobs(job_id, payload, error, created_at)
        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
    """, (job_id, json.dumps(payload), error))

def update_job_content(conn, job_id, content):
    cur = conn.cursor()
    cur.execute("""
        UPDATE jobs
        SET content=?
        WHERE job_id=?
    """, (content, job_id))
