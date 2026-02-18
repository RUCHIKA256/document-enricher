import json
import os
from kafka import KafkaConsumer, KafkaProducer
from kafka.errors import KafkaError
from logger import logger

KAFKA_BROKERS = os.getenv('KAFKA_BROKERS', 'localhost:9093').split(',')

# Kafka Producer (for progress and DLQ)
_producer = None

def get_producer():
    global _producer
    if _producer is None:
        _producer = KafkaProducer(
            bootstrap_servers=KAFKA_BROKERS,
            value_serializer=lambda v: json.dumps(v).encode('utf-8'),
            key_serializer=lambda k: k.encode('utf-8') if k else None,
            acks='all',
            retries=3
        )
        logger.info('Kafka producer initialized')
    return _producer

def publish_progress(job_id, event, data=None):
    """Publish progress event to document-progress topic"""
    producer = get_producer()
    message = {
        'job_id': job_id,
        'timestamp': logger.nowISO(),
        'event': event,
        'data': data or {}
    }
    
    try:
        producer.send('document-progress', key=job_id, value=message)
        producer.flush()
        logger.info(f'Published progress: {job_id} - {event}')
    except KafkaError as e:
        logger.error(f'Failed to publish progress: {e}')

def publish_to_dlq(job, reason, raw_llm_output=None):
    """Publish failed job to document-dlq topic"""
    producer = get_producer()
    dlq_message = {
        'job_id': job['job_id'],
        'original_message': job,
        'failure_reason': reason,
        'attempt_count': job.get('attempt_count', 0),
        'last_error': reason,
        'raw_llm_output': raw_llm_output,
        'failed_at': logger.nowISO()
    }
    
    try:
        producer.send('document-dlq', key=job['job_id'], value=dlq_message)
        producer.flush()
        logger.info(f'Published to DLQ: {job["job_id"]}')
    except KafkaError as e:
        logger.error(f'Failed to publish to DLQ: {e}')

def create_consumer():
    """Create Kafka consumer for document-jobs topic"""
    consumer = KafkaConsumer(
        'document-jobs',
        bootstrap_servers=KAFKA_BROKERS,
        group_id='document-workers',  # Consumer group for horizontal scaling
        value_deserializer=lambda m: json.loads(m.decode('utf-8')),
        auto_offset_reset='earliest',
        enable_auto_commit=False,  # Manual commit for reliability
        max_poll_records=1,  # Process one job at a time
        session_timeout_ms=30000,
        heartbeat_interval_ms=10000
    )
    
    logger.info('Kafka consumer initialized')
    return consumer

def close_producer():
    global _producer
    if _producer:
        _producer.close()
        logger.info('Kafka producer closed')
