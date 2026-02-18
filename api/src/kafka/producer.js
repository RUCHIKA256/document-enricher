import { Kafka } from 'kafkajs';
import { logger } from '../utils/logger.js';

const KAFKA_BROKERS = (process.env.KAFKA_BROKERS || 'localhost:9093').split(',');

// Singleton Kafka instance
let kafka = null;
let producer = null;

export function getKafka() {
    if (!kafka) {
        kafka = new Kafka({
            clientId: 'document-enricher-api',
            brokers: KAFKA_BROKERS,
            retry: {
                initialRetryTime: 100,
                retries: 8
            }
        });
    }
    return kafka;
}

export async function getProducer() {
    if (!producer) {
        producer = getKafka().producer();
        await producer.connect();
        logger.info('Kafka producer connected');
    }
    return producer;
}

export async function publishJob(job) {
    const prod = await getProducer();

    await prod.send({
        topic: 'document-jobs',
        messages: [{
            key: job.job_id,
            value: JSON.stringify(job),
            headers: {
                'content-hash': job.content_hash
            }
        }]
    });

    logger.info({ job_id: job.job_id }, 'Published job to Kafka');
}

export async function disconnectProducer() {
    if (producer) {
        await producer.disconnect();
        logger.info('Kafka producer disconnected');
    }
}

// Graceful shutdown
process.on('SIGINT', async () => {
    await disconnectProducer();
    process.exit(0);
});

process.on('SIGTERM', async () => {
    await disconnectProducer();
    process.exit(0);
});
