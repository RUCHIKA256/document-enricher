#!/bin/bash

echo "🚀 Starting Kafka-based Document Enricher System..."
echo ""

# Start Docker Compose
echo "📦 Starting Kafka, Zookeeper, API, and Worker..."
docker-compose up --build -d

echo ""
echo "⏳ Waiting for services to be ready (30 seconds)..."
sleep 30

echo ""
echo "✅ System ready!"
echo ""
echo "📊 Service Status:"
docker-compose ps

echo ""
echo "🧪 Running Test Cases..."
echo ""

# Test 1: Submit a text job
echo "Test 1: Submit text document"
RESPONSE=$(curl -s -X POST http://localhost:4000/documents \
  -H "Content-Type: application/json" \
  -d '{"source_type":"text","content":"Google announces new Gemini AI model with improved reasoning capabilities and multimodal understanding."}')

JOB_ID=$(echo $RESPONSE | grep -o '"job_id":"[^"]*' | cut -d'"' -f4)
echo "✓ Job created: $JOB_ID"
echo ""

# Test 2: Check job status
echo "Test 2: Check job status"
sleep 3
curl -s http://localhost:4000/documents/$JOB_ID | jq '.'
echo ""

# Test 3: Stream progress (background)
echo "Test 3: Stream progress (SSE)"
echo "Starting SSE stream in background..."
curl -N http://localhost:4000/documents/$JOB_ID/stream &
SSE_PID=$!
sleep 5
kill $SSE_PID 2>/dev/null
echo ""

# Test 4: Submit URL job
echo "Test 4: Submit URL document"
URL_RESPONSE=$(curl -s -X POST http://localhost:4000/documents \
  -H "Content-Type: application/json" \
  -d '{"source_type":"url","url":"https://example.com"}')
echo $URL_RESPONSE | jq '.'
echo ""

# Test 5: Error case - content too large
echo "Test 5: Error case - content too large"
curl -s -X POST http://localhost:4000/documents \
  -H "Content-Type: application/json" \
  -d "{\"source_type\":\"text\",\"content\":\"$(python3 -c 'print("x" * 110000)')\"}" | jq '.'
echo ""

# Test 6: Error case - invalid source_type
echo "Test 6: Error case - invalid source_type"
curl -s -X POST http://localhost:4000/documents \
  -H "Content-Type: application/json" \
  -d '{"source_type":"pdf","content":"test"}' | jq '.'
echo ""

# Test 7: Health check
echo "Test 7: Health check"
curl -s http://localhost:4000/health | jq '.'
echo ""

echo "✅ All tests complete!"
echo ""
echo "📋 View Kafka Topics:"
echo "  docker exec -it kafka kafka-topics --list --bootstrap-server localhost:9092"
echo ""
echo "📊 View Consumer Group:"
echo "  docker exec -it kafka kafka-consumer-groups --bootstrap-server localhost:9092 --describe --group document-workers"
echo ""
echo "🔍 View Logs:"
echo "  docker logs enricher-api"
echo "  docker logs enricher-worker"
echo ""
echo "🛑 Stop System:"
echo "  docker-compose down"
