import time
import json
import requests
from bs4 import BeautifulSoup
from jsonschema import validate
from jsonschema.exceptions import ValidationError

from config import POLL_INTERVAL, MAX_ATTEMPTS, MOCK_LLM
from logger import logger
from retry import exponential_backoff
from schema import ENRICH_SCHEMA
from rag import tfidf_search
from llm_client import call_llm, clean_llm_json

from db import (
    connect_db,
    fetch_pending_job,
    mark_in_progress,
    increment_attempt,
    append_progress,
    mark_completed,
    mark_failed,
    mark_pending,
    push_dlq,
    reclaim_stuck_jobs,
    store_raw_llm_output,
    update_job_content
)


# ============================
# URL Fetch + Normalize
# ============================
def fetch_url_text(url: str) -> str:
    headers = {
        "User-Agent": "DocumentEnricherBot/1.0 (local project; contact: your-email@gmail.com)"
    }

    r = requests.get(url, headers=headers, timeout=15)

    if r.status_code != 200:
        raise Exception(f"Failed to fetch URL. Status code: {r.status_code}")

    soup = BeautifulSoup(r.text, "html.parser")

    # Remove script/style noise
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    text = soup.get_text(" ", strip=True)
    return text


# ============================
# Fetch previous completed docs
# ============================
def get_previous_completed_docs(conn, limit=20):
    cur = conn.cursor()

    cur.execute("""
        SELECT content
        FROM jobs
        WHERE status='COMPLETED'
          AND content IS NOT NULL
        ORDER BY updated_at DESC
        LIMIT ?
    """, (limit,))

    rows = cur.fetchall()
    return [row["content"] for row in rows if row["content"]]


# ============================
# Prompt Builder
# ============================
def build_prompt(doc_text, context_snippets):
    return f"""
You are an AI document enrichment system.

TASK:
Extract structured metadata from the provided document.

STRICT RULES:
- Output MUST be a single valid JSON object.
- Do NOT include markdown.
- Do NOT include explanations outside JSON.
- If a field is missing, return null or [].
- confidence MUST be between 0.0 and 1.0.

OUTPUT JSON SCHEMA:
{json.dumps(ENRICH_SCHEMA, indent=2)}

DOCUMENT:
\"\"\"{doc_text[:4000]}\"\"\"

SUPPORTING CONTEXT (RAG):
{context_snippets}

CONFIDENCE RULE:
- 0.9–1.0 = clearly supported by document
- 0.6–0.8 = partially supported
- 0.3–0.5 = weak inference
- 0.0–0.2 = mostly guessing

Return ONLY JSON.
"""


# ============================
# Main Worker Loop
# ============================
def run_worker():
    logger.info("Worker started and polling for jobs...")

    while True:
        conn = None

        try:
            conn = connect_db()

            # Reclaim stuck jobs (crash recovery)
            reclaimed = reclaim_stuck_jobs(conn, timeout_minutes=10)
            if reclaimed > 0:
                logger.warning(f"Reclaimed {reclaimed} stuck jobs")

            job = fetch_pending_job(conn)

            if not job:
                conn.close()
                time.sleep(POLL_INTERVAL)
                continue

            job_id = job["job_id"]
            source_type = job["source_type"]
            content = job["content"]
            url = job["url"]
            attempt_count = job["attempt_count"]

            locked = mark_in_progress(conn, job_id)

            if not locked:
                conn.commit()
                conn.close()
                continue

            logger.info(f"Picked job: {job_id}")
            append_progress(conn, job_id, "picked_job")
            increment_attempt(conn, job_id)
            conn.commit()

            # ============================
            # Job Processing
            # ============================
            try:
                if source_type == "url":
                    append_progress(conn, job_id, "fetching_url")
                    conn.commit()

                    content = fetch_url_text(url)

                    update_job_content(conn, job_id, content)
                    append_progress(conn, job_id, "url_fetched")
                    conn.commit()

                    logger.info(f"URL fetched successfully for job {job_id}")

                if not content or len(content.strip()) < 50:
                    raise Exception("document too short after normalization")

                previous_docs = get_previous_completed_docs(conn)
                context = tfidf_search(content, previous_docs, k=3)

                append_progress(conn, job_id, f"rag_context_found:{len(context)}")
                conn.commit()

                prompt = build_prompt(content, context)

                append_progress(conn, job_id, "llm_request_sent")
                conn.commit()

                raw = call_llm(prompt, mock=MOCK_LLM)

                append_progress(conn, job_id, "llm_response_received")
                conn.commit()

                # Parse + validate
                try:
                    # Clean the response (removes markdown fences if present)
                    cleaned = clean_llm_json(raw)
                    parsed = json.loads(cleaned)
                    validate(instance=parsed, schema=ENRICH_SCHEMA)
                except Exception as e:
                    store_raw_llm_output(conn, job_id, raw)
                    conn.commit()
                    raise e

                append_progress(conn, job_id, "schema_validated")
                mark_completed(conn, job_id, parsed)
                append_progress(conn, job_id, "job_completed")

                conn.commit()
                conn.close()

                logger.info(f"Job COMPLETED successfully: {job_id}")

            except (json.JSONDecodeError, ValidationError) as e:
                err = f"Invalid JSON/schema: {str(e)}"
                logger.error(f"Job {job_id} failed: {err}")

                if attempt_count + 1 >= MAX_ATTEMPTS:
                    mark_failed(conn, job_id, err)

                    payload = {
                        "job_id": job_id,
                        "source_type": source_type,
                        "content": content,
                        "url": url
                    }

                    push_dlq(conn, job_id, payload, err)
                    append_progress(conn, job_id, "moved_to_dlq")
                    conn.commit()

                    logger.error(f"Job permanently FAILED and moved to DLQ: {job_id}")

                else:
                    mark_pending(conn, job_id, err)
                    append_progress(conn, job_id, "retry_scheduled")
                    conn.commit()

                    logger.warning(f"Retrying job {job_id} after backoff...")
                    exponential_backoff(attempt_count)

                conn.close()

            except Exception as e:
                err = str(e)
                logger.error(f"Job {job_id} error: {err}")

                if attempt_count + 1 >= MAX_ATTEMPTS:
                    mark_failed(conn, job_id, err)

                    payload = {
                        "job_id": job_id,
                        "source_type": source_type,
                        "content": content,
                        "url": url
                    }

                    push_dlq(conn, job_id, payload, err)
                    append_progress(conn, job_id, "moved_to_dlq")
                    conn.commit()

                    logger.error(f"Job permanently FAILED and moved to DLQ: {job_id}")

                else:
                    mark_pending(conn, job_id, err)
                    append_progress(conn, job_id, "retry_scheduled")
                    conn.commit()

                    logger.warning(f"Retrying job {job_id} after backoff...")
                    exponential_backoff(attempt_count)

                conn.close()

        except Exception as outer_err:
            logger.error(f"Worker loop error: {outer_err}")

            if conn:
                try:
                    conn.rollback()
                    conn.close()
                except:
                    pass

            time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    run_worker()
