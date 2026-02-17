CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,
    content TEXT,
    url TEXT,
    status TEXT DEFAULT 'PENDING',
    attempt_count INTEGER DEFAULT 0,
    last_error TEXT,
    result_json TEXT,
    progress_log TEXT DEFAULT '[]',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    content_hash TEXT UNIQUE,
    raw_llm_output TEXT,
    locked_at TEXT
);

CREATE TABLE IF NOT EXISTS dlq_jobs (
    job_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    error TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_jobs_status_created
ON jobs(status, created_at);

CREATE INDEX IF NOT EXISTS idx_jobs_locked_at
ON jobs(locked_at);
