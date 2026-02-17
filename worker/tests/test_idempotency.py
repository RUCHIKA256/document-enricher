import sqlite3
import hashlib
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from db import connect_db, push_dlq

def test_idempotency():
    """Test that duplicate content creates only one job"""
    print("Running idempotency tests...\n")
    
    # Create test DB
    test_db_path = "test_idempotency.db"
    
    # Clean up if exists
    if os.path.exists(test_db_path):
        os.remove(test_db_path)
    
    # Create schema
    conn = sqlite3.connect(test_db_path)
    conn.execute("""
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
        )
    """)
    
    # Test 1: Insert first job
    content = "This is a test document"
    content_hash = hashlib.sha256(f"text:{content}".encode()).hexdigest()
    
    conn.execute("""
        INSERT INTO jobs (job_id, source_type, content, content_hash)
        VALUES (?, ?, ?, ?)
    """, ("job-1", "text", content, content_hash))
    conn.commit()
    
    # Test 2: Try to insert duplicate (should fail due to UNIQUE constraint)
    try:
        conn.execute("""
            INSERT INTO jobs (job_id, source_type, content, content_hash)
            VALUES (?, ?, ?, ?)
        """, ("job-2", "text", content, content_hash))
        conn.commit()
        print("❌ Test failed: Duplicate was inserted")
        sys.exit(1)
    except sqlite3.IntegrityError:
        print("✓ Test 1 passed: Duplicate content rejected by DB constraint")
    
    # Test 3: Verify only one job exists
    cursor = conn.execute("SELECT COUNT(*) FROM jobs WHERE content_hash = ?", (content_hash,))
    count = cursor.fetchone()[0]
    assert count == 1, "Expected exactly 1 job"
    print("✓ Test 2 passed: Only one job exists for duplicate content")
    
    # Test 4: Different content should create new job
    different_content = "This is a different document"
    different_hash = hashlib.sha256(f"text:{different_content}".encode()).hexdigest()
    
    conn.execute("""
        INSERT INTO jobs (job_id, source_type, content, content_hash)
        VALUES (?, ?, ?, ?)
    """, ("job-3", "text", different_content, different_hash))
    conn.commit()
    
    cursor = conn.execute("SELECT COUNT(*) FROM jobs")
    total = cursor.fetchone()[0]
    assert total == 2, "Expected 2 jobs total"
    print("✓ Test 3 passed: Different content creates new job")
    
    conn.close()
    os.remove(test_db_path)
    
    print("\n✅ All idempotency tests passed!")

if __name__ == "__main__":
    test_idempotency()
