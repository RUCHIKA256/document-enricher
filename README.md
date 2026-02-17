# Document Enricher System

A minimal production-style backend system that ingests short documents (raw text or URL), runs structured enrichment using an LLM, stores results in MySQL, and streams job progress updates to clients using SSE (Server-Sent Events).

This project demonstrates:
- Node.js REST API design
- Background worker processing in Python
- LLM integration (Mock mode + Real Gemini mode)
- RAG fallback using TF-IDF
- Job lifecycle management with retries, DLQ, and idempotency
- Streaming progress updates via SSE


---

# Features

## Node.js API
- `POST /documents` → creates a job and returns `job_id`
- `GET /documents/:job_id` → returns job status + result
- `GET /documents/:job_id/stream` → streams progress updates using SSE
- `GET /health` → service health check

## Persistence (MySQL)
Stores:
- job status (PENDING, IN_PROGRESS, FAILED, COMPLETED)
- retry attempt_count
- progress logs (JSON array)
- enriched result (JSON)
- raw LLM output (for debugging)
- DLQ table for failed jobs

## Python Worker
- polls MySQL for PENDING jobs
- locks job safely using `FOR UPDATE SKIP LOCKED`
- fetches URL content if needed
- performs TF-IDF RAG context retrieval
- calls LLM (mock or real Gemini)
- validates output using JSON schema
- retries with exponential backoff + jitter
- sends to DLQ after max failures


---

# Architecture Diagram

```
                    ┌──────────────────────────────┐
                    │          Client/User         │
                    │ (curl / frontend / Postman)  │
                    └───────────────┬──────────────┘
                                    │
                                    │ POST /documents
                                    ▼
                     ┌─────────────────────────────┐
                     │        Node.js API          │
                     │  Fastify REST Server        │
                     │-----------------------------│
                     │ - validates input           │
                     │ - computes content_hash     │
                     │ - creates job record        │
                     └───────────────┬─────────────┘
                                     │
                                     ▼
                         ┌─────────────────────────┐
                         │         MySQL DB        │
                         │-------------------------│
                         │ jobs table              │
                         │ dlq_jobs table          │
                         └──────────────┬──────────┘
                                        │
                                        │ poll PENDING jobs
                                        ▼
                     ┌─────────────────────────────────┐
                     │        Python Worker Service    │
                     │---------------------------------│
                     │ - locks job (IN_PROGRESS)       │
                     │ - fetch URL if needed           │
                     │ - RAG TF-IDF retrieval          │
                     │ - call LLM (mock/real)          │
                     │ - validate JSON schema          │
                     │ - update DB result + progress   │
                     │ - retries + DLQ                 │
                     └───────────────┬─────────────────┘
                                     │
                                     ▼
                         ┌─────────────────────────┐
                         │         MySQL DB        │
                         │ progress_log updated    │
                         │ result_json stored      │
                         └──────────────┬──────────┘
                                        │
                                        │ SSE stream reads progress
                                        ▼
                     ┌─────────────────────────────┐
                     │   GET /documents/:id/stream │
                     │   SSE endpoint (Node API)   │
                     └───────────────┬─────────────┘
                                     ▼
                    ┌──────────────────────────────┐
                    │          Client/User         │
                    │ sees progress + final result │
                    └──────────────────────────────┘
```


---

# ⚙️ Run Instructions

## 1) Setup MySQL Database

Run this in MySQL:

```sql
CREATE DATABASE IF NOT EXISTS document_enricher;
USE document_enricher;
```

Then run schema.sql (provided inside API folder).

---

## 2) Run Node.js API

### Go to api folder:

```bash
cd api
npm install
```

### Create `.env`

```env
PORT=4000
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_password
MYSQL_DB=document_enricher
```

### Run API:

```bash
npm run dev
```

API will run at:

```
http://127.0.0.1:4000
```


---

## 3) Run Python Worker

### Go to worker folder:

```bash
cd worker
pip install -r requirements.txt
```

### Create `.env`

Mock mode:

```env
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_password
MYSQL_DB=document_enricher

MOCK_LLM=true
POLL_INTERVAL=2
MAX_ATTEMPTS=3
```

### Run Worker

```bash
python src/worker.py
```


---

# Running with Real Gemini LLM

Install:

```bash
pip install google-genai python-dotenv
```

Update `.env` in worker:

```env
MOCK_LLM=false
GEMINI_API_KEY=your_key_here
```

Now worker will call Gemini model.

---

# Testing API

## Text Document Job (Windows CMD)

```bash
curl -X POST http://127.0.0.1:4000/documents ^
  -H "Content-Type: application/json" ^
  -d "{\"source_type\":\"text\",\"content\":\"Google has announced a new version of its Gemini AI model with improved reasoning and faster inference speed. The company claims the model will be used in Google Search, Gmail, and Android. Analysts believe this will increase competition with OpenAI and Anthropic.\"}"
```

Response:

```json
{ "job_id": "xxxx-xxxx-xxxx" }
```

---

## URL Document Job

```bash
curl -X POST http://127.0.0.1:4000/documents ^
  -H "Content-Type: application/json" ^
  -d "{\"source_type\":\"url\",\"url\":\"https://en.wikipedia.org/wiki/Nvidia\"}"
```

---

## Stream Progress (SSE)

```bash
curl -N http://127.0.0.1:4000/documents/<job_id>/stream
```

---

## Fetch Final Result

```bash
curl http://127.0.0.1:4000/documents/<job_id>
```


---

# Prompt Design (LLM Prompt)

The system uses a strict prompt to ensure the LLM returns valid JSON.

### Prompt Template:

```text
You are an AI document enrichment system.

IMPORTANT RULES:
- Return ONLY a valid JSON object.
- Do NOT include markdown formatting.
- Do NOT wrap JSON in ``` fences.
- If unknown, return null or empty list.
- confidence must be between 0.0 and 1.0.

Schema:
<JSON Schema>

Document:
<document text>

Supporting Context (RAG):
<context snippets>

Return only JSON.
```

### Why this prompt works
- Prevents markdown formatting issues
- Forces strict JSON schema adherence
- Encourages safe null handling
- Adds explicit confidence scoring instructions


---

# Tradeoffs and Design Choices

## Polling Worker vs Queue
**Chosen:** polling MySQL  
**Reason:** simplest local setup, no Redis/RabbitMQ needed.

**Future improvement:** replace polling with Kafka / Redis queue.

---

## TF-IDF RAG vs Embedding RAG
**Chosen:** TF-IDF  
**Reason:** works locally without paid APIs.

**Future improvement:** add embeddings (Gemini/OpenAI embeddings) for better semantic retrieval.

---

## SSE Streaming vs WebSockets
**Chosen:** SSE  
**Reason:** easy to implement, perfect for one-way progress streaming.

**Future improvement:** WebSocket if bidirectional communication is needed.


---

# Failure Modes Considered

## 1) Duplicate document submissions
Mitigation:
- content_hash uniqueness ensures same document does not create duplicate jobs.

---

## 2) Worker crash while job is IN_PROGRESS
Mitigation:
- `locked_at` column tracks lock timestamp
- stuck jobs reclaimed after timeout

---

## 3) LLM returns invalid JSON
Mitigation:
- JSON parsing + schema validation
- store raw_llm_output
- retry with exponential backoff
- send to DLQ after max attempts

---

## 4) URL fetch failures (404, timeout)
Mitigation:
- timeout set
- job retried automatically
- job moved to DLQ if repeated failures


---

# Dead Letter Queue (DLQ)

After `MAX_ATTEMPTS`, job is marked FAILED and inserted into `dlq_jobs`.

DLQ stores:
- original payload
- error reason
- timestamp

This helps debugging without losing failed jobs.


---

# Observability / Logging

- Worker logs structured events.
- API logs request handling.
- Each job has a progress_log stored in DB.
- `raw_llm_output` stored for post-mortem debugging.

Future production metrics:
- queue depth
- job throughput rate
- average processing time
- failure rate
- average LLM latency


---

# What Broke / Limitations

- Gemini sometimes returns JSON wrapped in markdown fences.
  Fix: implemented JSON cleaning before parsing.
- URL content extraction is basic (BeautifulSoup text extraction).
  JS-rendered pages may not work properly.


---

# What I Learned

- Implementing safe idempotency requires DB-level locking.
- Streaming progress using SSE is simple and effective.
- LLM JSON enforcement requires strict prompts + schema validation.
- Retry + DLQ design is essential for reliability in AI pipelines.


---

# Scaling Discussion

To scale this system:
- Run multiple worker instances
- `FOR UPDATE SKIP LOCKED` prevents duplicate job processing
- Replace polling with message queue for lower latency
- Move results to object storage if document sizes become large


---

# Conclusion

This project implements a real-world Document Enricher pipeline with:
- reliable background processing
- streaming progress updates
- schema-validated LLM enrichment
- retries and DLQ
- RAG fallback for improved extraction
