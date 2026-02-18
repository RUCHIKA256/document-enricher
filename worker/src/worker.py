import time
import json
import requests
from bs4 import BeautifulSoup
from jsonschema import validate
from jsonschema.exceptions import ValidationError

from config import MAX_ATTEMPTS, MOCK_LLM
from logger import logger
from retry import exponential_backoff
from schema import ENRICH_SCHEMA
from rag import tfidf_search
from llm_client import call_llm, clean_llm_json

from db import (
    connect_db,
    mark_completed,
    mark_failed,
    store_raw_llm_output,
    update_job_content
)

from kafka_client import (
    create_consumer,
    publish_progress,
    publish_to_dlq,
    close_producer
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
- 0.7–0.9 = partially supported
- 0.5–0.7 = inferred
- <0.5 = low confidence

RETURN ONLY THE JSON OBJECT.
"""


# ============================
# Process Single Job (Kafka-based)
# ============================
def process_job(job):
    """Process a single job from Kafka"""
    job_id = job['job_id']
    conn = connect_db()
    
    try:
        logger.info(f"Processing job: {job_id}")
        publish_progress(job_id, 'started')

        # Get document text
        if job['source_type'] == 'url':
            publish_progress(job_id, 'fetching_url')
            doc_text = fetch_url_text(job['url'])
            update_job_content(conn, job_id, doc_text)
            publish_progress(job_id, 'url_fetched')
        else:
            doc_text = job['content']

        if not doc_text or len(doc_text) < 10:
            raise Exception("Document text too short or empty")

        # RAG: Get context
        publish_progress(job_id, 'rag_search')
        prev_docs = get_previous_completed_docs(conn, limit=20)
        
        if prev_docs:
            top_snippets = tfidf_search(doc_text, prev_docs, top_k=3)
            context_str = "\n".join([f"- {s}" for s in top_snippets])
        else:
            context_str = "(No previous documents available)"
        
        publish_progress(job_id, 'rag_complete', {'snippets_count': len(prev_docs)})

        # Build prompt
        prompt = build_prompt(doc_text, context_str)

        # Call LLM with retry logic
        attempt = job.get('attempt_count', 0)
        max_retries = MAX_ATTEMPTS
        
        while attempt < max_retries:
            try:
                publish_progress(job_id, 'llm_request_sent', {'attempt': attempt + 1})
                
                raw = call_llm(prompt, mock=MOCK_LLM)
                publish_progress(job_id, 'llm_response_received')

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

                # Success!
                result_json = json.dumps(parsed)
                mark_completed(conn, job_id, result_json)
                conn.commit()
                
                publish_progress(job_id, 'completed', {'result': parsed})
                logger.info(f"Job COMPLETED successfully: {job_id}")
                return True

            except (json.JSONDecodeError, ValidationError) as e:
                attempt += 1
                logger.warn(f"LLM output invalid (attempt {attempt}/{max_retries}): {e}")
                
                if attempt >= max_retries:
                    # Max retries reached - send to DLQ
                    reason = f"LLM validation failed after {max_retries} attempts: {str(e)}"
                    mark_failed(conn, job_id, reason)
                    conn.commit()
                    
                    publish_to_dlq(job, reason, raw)
                    publish_progress(job_id, 'failed', {'reason': reason})
                    logger.error(f"Job FAILED and sent to DLQ: {job_id}")
                    return False
                
                # Exponential backoff
                backoff_time = exponential_backoff(attempt)
                logger.info(f"Retrying in {backoff_time}s...")
                time.sleep(backoff_time)

    except Exception as e:
        # Handle unexpected errors
        reason = f"Processing error: {str(e)}"
        logger.error(f"Job processing error: {job_id} - {reason}")
        
        mark_failed(conn, job_id, reason)
        conn.commit()
        
        publish_to_dlq(job, reason)
        publish_progress(job_id, 'failed', {'reason': reason})
        return False
    
    finally:
        conn.close()


# ============================
# Main Kafka Consumer Loop
# ============================
def main():
    logger.info("Starting Kafka-based Document Enricher Worker...")
    
    consumer = create_consumer()
    
    try:
        for message in consumer:
            job = message.value
            job_id = job.get('job_id', 'unknown')
            
            logger.info(f"Received job from Kafka: {job_id}")
            
            # Process the job
            success = process_job(job)
            
            # Manual commit only on success
            if success:
                consumer.commit()
                logger.info(f"Committed offset for job: {job_id}")
            else:
                # On failure, job goes to DLQ but we still commit to avoid reprocessing
                consumer.commit()
                logger.info(f"Committed offset for failed job: {job_id}")
    
    except KeyboardInterrupt:
        logger.info("Worker shutting down...")
    finally:
        consumer.close()
        close_producer()
        logger.info("Worker stopped")


if __name__ == "__main__":
    main()
