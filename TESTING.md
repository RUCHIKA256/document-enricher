# Testing the Kafka-Based Document Enricher

## Quick Start

### Option 1: Docker Compose (Recommended)
```bash
# Start all services (Kafka, Zookeeper, API, Worker)
docker compose up --build

# Wait 30 seconds for Kafka to initialize
# Then proceed to testing
```

### Option 2: Local Development (Without Docker)

Since you already have the API and Worker running, you need to:

1. **Install Kafka locally** (if not using Docker):
```bash
# macOS
brew install kafka
brew services start zookeeper
brew services start kafka

# Create topics
kafka-topics --create --topic document-jobs --bootstrap-server localhost:9092 --partitions 3 --replication-factor 1
kafka-topics --create --topic document-progress --bootstrap-server localhost:9092 --partitions 3 --replication-factor 1
kafka-topics --create --topic document-dlq --bootstrap-server localhost:9092 --partitions 1 --replication-factor 1
```

2. **Stop your current API/Worker** (they're still using SQLite polling)

3. **Restart with Kafka**:
```bash
# Terminal 1: API
cd api
npm install  # Install kafkajs
KAFKA_BROKERS=localhost:9092 npm run dev

# Terminal 2: Worker
cd worker
pip install kafka-python==2.0.2
KAFKA_BROKERS=localhost:9092 python3 src/worker.py
```

---

## Test Cases

### 1. Submit a Text Document
```bash
curl -X POST http://localhost:4000/documents \
  -H "Content-Type: application/json" \
  -d '{"source_type":"text","content":"Google announces new Gemini AI model with improved reasoning capabilities."}'
```

**Expected Response:**
```json
{"job_id":"abc-123-def","reused":false}
```

---

### 2. Stream Progress (SSE)
```bash
# Replace <job_id> with the ID from step 1
curl -N http://localhost:4000/documents/<job_id>/stream
```

**Expected Output:**
```
event: connected
data: {"job_id":"abc-123-def"}

event: progress
data: {"job_id":"abc-123-def","event":"started","timestamp":"2024-..."}

event: progress
data: {"job_id":"abc-123-def","event":"rag_complete","data":{"snippets_count":0}}

event: progress
data: {"job_id":"abc-123-def","event":"llm_request_sent","data":{"attempt":1}}

event: progress
data: {"job_id":"abc-123-def","event":"llm_response_received"}

event: progress
data: {"job_id":"abc-123-def","event":"completed","data":{"result":{...}}}

event: final
data: {"status":"COMPLETED","result":{...}}
```

---

### 3. Check Job Status
```bash
curl http://localhost:4000/documents/<job_id> | jq '.'
```

**Expected Response:**
```json
{
  "job_id": "abc-123-def",
  "status": "COMPLETED",
  "attempt_count": 0,
  "last_error": null,
  "progress_log": [...],
  "result": {
    "title": "Mock Enriched Document",
    "summary": "...",
    "keywords": ["mock", "document", "enrichment"],
    ...
  },
  "created_at": "2024-...",
  "updated_at": "2024-..."
}
```

---

### 4. Test Error Cases

#### Content Too Large
```bash
curl -X POST http://localhost:4000/documents \
  -H "Content-Type: application/json" \
  -d "{\"source_type\":\"text\",\"content\":\"$(python3 -c 'print("x" * 110000)')\"}"
```

**Expected:** `{"error":"content exceeds maximum size of 102400 bytes"}`

#### Invalid source_type
```bash
curl -X POST http://localhost:4000/documents \
  -H "Content-Type: application/json" \
  -d '{"source_type":"pdf","content":"test"}'
```

**Expected:** `{"error":"source_type must be 'text' or 'url'"}`

---

### 5. Test Idempotency (Duplicate Content)
```bash
# Submit same content twice
curl -X POST http://localhost:4000/documents \
  -H "Content-Type: application/json" \
  -d '{"source_type":"text","content":"Duplicate test content"}'

# Submit again
curl -X POST http://localhost:4000/documents \
  -H "Content-Type: application/json" \
  -d '{"source_type":"text","content":"Duplicate test content"}'
```

**Expected:** Same `job_id` returned both times with `"reused":true` on second call

---

### 6. Health Check
```bash
curl http://localhost:4000/health | jq '.'
```

**Expected:**
```json
{
  "status": "ok",
  "db": "sqlite_connected",
  "kafka": "connected"
}
```

---

## Kafka Monitoring

### View Kafka Topics
```bash
docker exec -it kafka kafka-topics \
  --list \
  --bootstrap-server localhost:9092
```

**Expected:**
```
document-jobs
document-progress
document-dlq
```

### View Consumer Group Status
```bash
docker exec -it kafka kafka-consumer-groups \
  --bootstrap-server localhost:9092 \
  --describe \
  --group document-workers
```

**Shows:** Consumer lag, current offset, partition assignment

### View Messages in Topics
```bash
# View jobs topic
docker exec -it kafka kafka-console-consumer \
  --bootstrap-server localhost:9092 \
  --topic document-jobs \
  --from-beginning \
  --max-messages 5

# View progress topic
docker exec -it kafka kafka-console-consumer \
  --bootstrap-server localhost:9092 \
  --topic document-progress \
  --from-beginning \
  --max-messages 10
```

---

## Test Horizontal Scaling

### Start Multiple Workers
```bash
# Terminal 1: Worker 1
KAFKA_BROKERS=localhost:9092 python3 src/worker.py

# Terminal 2: Worker 2
KAFKA_BROKERS=localhost:9092 python3 src/worker.py

# Terminal 3: Worker 3
KAFKA_BROKERS=localhost:9092 python3 src/worker.py
```

### Submit Multiple Jobs
```bash
for i in {1..10}; do
  curl -X POST http://localhost:4000/documents \
    -H "Content-Type: application/json" \
    -d "{\"source_type\":\"text\",\"content\":\"Test document number $i\"}"
  echo ""
done
```

**Expected:** Jobs distributed across all 3 workers (check worker logs)

---

## Test DLQ (Dead Letter Queue)

### Force a Failure
The mock LLM has a 20% chance of returning invalid JSON. Submit multiple jobs:

```bash
for i in {1..10}; do
  curl -X POST http://localhost:4000/documents \
    -H "Content-Type: application/json" \
    -d '{"source_type":"text","content":"Test for DLQ"}'
  sleep 1
done
```

### Check DLQ
```bash
docker exec -it kafka kafka-console-consumer \
  --bootstrap-server localhost:9092 \
  --topic document-dlq \
  --from-beginning
```

**Expected:** Failed jobs with failure reasons and raw LLM output

---

## Troubleshooting

### Kafka Not Running
```bash
docker ps | grep kafka
# If not running:
docker compose up kafka zookeeper -d
```

### Worker Not Consuming
```bash
# Check worker logs
docker logs enricher-worker

# Check if topics exist
docker exec -it kafka kafka-topics --list --bootstrap-server localhost:9092
```

### API Can't Connect to Kafka
```bash
# Check API logs
docker logs enricher-api

# Verify Kafka is accessible
telnet localhost 9092
```

---

## Cleanup

```bash
# Stop all services
docker compose down

# Remove volumes (reset data)
docker compose down -v
```
