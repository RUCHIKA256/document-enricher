# Document Enricher (Node.js + Python Worker + SQLite + SSE)

A minimal but production-style **Document Enricher** system that ingests documents (raw text or URL), runs an LLM-powered structured extraction step, stores results in SQLite, and streams progress updates to clients via **SSE (Server-Sent Events)**.

This project is designed as a realistic microservice pipeline:
- Node.js API accepts jobs and exposes status endpoints
- Python worker polls the DB, enriches content using Mock/Real LLM
- TF-IDF based RAG provides supporting context
- Results + progress logs are persisted
- Robustness features: idempotency, retries/backoff, stuck-job reclaim, DLQ

---

## ✅ Features Implemented

### API (Node.js Fastify)
- `POST /documents` (create job)
- `GET /documents/:job_id` (job status + result)
- `GET /documents/:job_id/stream` (SSE progress streaming)
- `GET /health` (health check)
- SQLite persistence
- Idempotency using `content_hash` (duplicate POST returns same job_id)

### Worker (Python)
- Polls DB for `PENDING` jobs
- Locks jobs safely (`IN_PROGRESS + locked_at`)
- Reclaims stuck jobs (crash recovery)
- URL fetching + HTML normalization
- TF-IDF RAG fallback using previous completed docs
- Mock LLM mode (runs without API key)
- Real Gemini LLM support
- JSON schema validation
- Retry with exponential backoff
- Dead Letter Queue (DLQ) on permanent failure
- Stores raw LLM output on schema/JSON failures

---

## 📂 Project Structure

```
document-enricher/
│
├── api/
│   ├── src/
│   │   ├── routes/
│   │   │   └── documents.js
│   │   ├── services/
│   │   │   └── jobService.js
│   │   ├── utils/
│   │   │   └── validator.js
│   │   ├── config.js
│   │   ├── db.js
│   │   └── index.js
│   ├── schema.sql
│   ├── package.json
│   └── .env
│
└── worker/
    ├── src/
    │   ├── worker.py
    │   ├── db.py
    │   ├── rag.py
    │   ├── schema.py
    │   ├── retry.py
    │   ├── llm_client.py
    │   ├── logger.py
    │   └── config.py
    ├── requirements.txt
    └── .env
```

---

## 🧠 Architecture Diagram (ASCII)

```
          +--------------------+
          |     Client         |
          | (curl / frontend)  |
          +---------+----------+
                    |
                    | POST /documents
                    v
          +--------------------+
          |  Node.js API       |
          |  (Fastify + SSE)   |
          +---------+----------+
                    |
                    | Insert Job into SQLite
                    v
          +----------------------------+
          | SQLite Database            |
          | jobs, dlq_jobs             |
          | status + progress_log      |
          +-------------+--------------+
                        |
                        | Poll for PENDING jobs
                        v
          +----------------------------+
          | Python Worker              |
          | - locks job                |
          | - fetch url/text           |
          | - TF-IDF RAG               |
          | - LLM enrichment           |
          | - schema validation        |
          | - retry/backoff + DLQ      |
          +-------------+--------------+
                        |
                        | updates progress_log + result_json
                        v
          +----------------------------+
          | SQLite Database            |
          +----------------------------+

Client can watch progress using:
GET /documents/:job_id/stream (SSE)
```

---

## 🗄️ Database Schema (SQLite)

SQLite schema is stored in `api/schema.sql` and automatically applied on API startup.

### jobs table
Fields include:
- `job_id` (uuid)
- `status` (PENDING/IN_PROGRESS/COMPLETED/FAILED)
- `attempt_count`
- `progress_log` (JSON string)
- `result_json` (JSON string)
- `raw_llm_output` (stored only on LLM failure)
- `content_hash` (unique for idempotency)
- `locked_at` (for stuck job recovery)

### dlq_jobs table
Stores permanently failed jobs after max retries.

---

## 🚀 How to Run (Mock Mode)

### 1) Start API

```bash
cd api
npm install
npm run dev
```

API will run at:
```
http://127.0.0.1:4000
```

It will automatically create:
- `document_enricher.db`
- required tables + indexes

---

### 2) Start Worker

```bash
cd worker
pip install -r requirements.txt
python src/worker.py
```

---

## 🔑 Environment Variables

### api/.env
```env
PORT=4000
SQLITE_DB=./document_enricher.db
```

### worker/.env
```env
SQLITE_DB=../api/document_enricher.db
POLL_INTERVAL=2
MAX_ATTEMPTS=3

MOCK_LLM=true
GEMINI_API_KEY=your_key_here
```

---

## 🧪 Testing API (curl)

### Text Document Job (Windows CMD)

```bash
curl -X POST http://127.0.0.1:4000/documents ^
  -H "Content-Type: application/json" ^
  -d "{\"source_type\":\"text\",\"content\":\"Tesla is expanding electric vehicle production in India by partnering with local suppliers. Analysts believe this will increase EV adoption and reduce manufacturing costs.\"}"
```

Response:
```json
{"job_id":"...","reused":false}
```

---

### URL Document Job
```bash
curl -X POST http://127.0.0.1:4000/documents ^
  -H "Content-Type: application/json" ^
  -d "{\"source_type\":\"url\",\"url\":\"https://en.wikipedia.org/wiki/Nvidia\"}"
```

---

### Get Job Status
```bash
curl http://127.0.0.1:4000/documents/<job_id>
```

---

### Stream Progress (SSE)
```bash
curl -N http://127.0.0.1:4000/documents/<job_id>/stream
```

You will see output like:

```
event: progress
data: {"ts":"...","message":"picked_job"}

event: progress
data: {"ts":"...","message":"fetching_url"}

event: progress
data: {"ts":"...","message":"llm_request_sent"}

event: done
data: {...final_json...}
```

---

## 🌐 What SSE Streaming Does

SSE (Server-Sent Events) keeps a connection open and continuously sends updates to the client.

Instead of waiting for final output, the client sees progress logs in real-time.

---

## 🤖 LLM Modes

### Mock Mode (default)
No API key required.
Worker returns deterministic valid JSON.

### Real Gemini Mode
Set in `worker/.env`:
```env
MOCK_LLM=false
GEMINI_API_KEY=your_key_here
```

Install dependency:
```bash
pip install google-genai
```

---

## 🧩 Prompt Design

The prompt is designed to enforce strict JSON output:
- explicitly forbids markdown
- provides schema
- includes confidence guidelines
- includes RAG context snippets

This reduces hallucination and formatting issues.

---

## 🔁 Retry + Backoff

Worker retries failures using exponential backoff:

```
sleep = (2^attempt) + random_jitter
```

If attempts exceed MAX_ATTEMPTS:
- job marked FAILED
- inserted into DLQ table

---

## 📦 Dead Letter Queue (DLQ)

If job fails permanently:
- stored in `dlq_jobs`
- includes payload + error reason
- used for debugging and replay later

---

## 🔒 Idempotency

API prevents duplicate jobs using `content_hash`:
- hash = SHA256(source_type + content/url)
- stored in DB as UNIQUE
- repeated POST returns same job_id

---

## ♻️ Crash Recovery (Stuck Job Reclaim)

If worker crashes mid-job:
- job stays `IN_PROGRESS`
- after timeout, worker reclaims it:
  - sets back to `PENDING`
  - sets `last_error = reclaimed_stuck_job`

---

## 🧾 raw_llm_output Field

Stored ONLY when:
- JSON parsing fails
- schema validation fails

Used for debugging hallucinations and invalid output.

---

## 🧠 Tradeoffs

### TF-IDF vs Embeddings
- TF-IDF is fast, local, and free
- embeddings are better semantic search but cost money

### Polling vs Queue
- polling is simple and local-friendly
- production would use Kafka/RabbitMQ/SQS

### SQLite vs Postgres/MySQL
- SQLite is best for evaluation/local
- production should use Postgres/MySQL

---

## 📈 Scaling Notes

To scale:
- run multiple workers
- use a real queue
- use distributed locks
- add metrics (queue depth, job latency, failure rate)

---

## ❗ Known Limitations
- SQLite does not support SKIP LOCKED like MySQL
- URL fetch does not handle JS-rendered pages

---

## 📚 What I Learned / Implemented
- SSE streaming API in Fastify
- background job pipeline with crash recovery
- JSON schema validation for LLM output
- retry/backoff + DLQ patterns
- TF-IDF RAG fallback for local retrieval

---

## 👨‍💻 Author
Built by Ruchika.
