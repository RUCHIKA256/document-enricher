import { Kafka } from 'kafkajs';
import { logger } from '../utils/logger.js';

const KAFKA_BROKERS = (process.env.KAFKA_BROKERS || 'localhost:9093').split(',');

// In-memory cache for progress events (LRU-style)
const progressCache = new Map();
const MAX_CACHE_SIZE = 1000;
const CACHE_TTL = 3600000; // 1 hour

let consumer = null;
let isConsuming = false;

export async function startProgressConsumer() {
    if (isConsuming) return;

    const kafka = new Kafka({
        clientId: 'document-enricher-api-progress',
        brokers: KAFKA_BROKERS
    });

    consumer = kafka.consumer({
        groupId: 'api-progress-consumers',
        sessionTimeout: 30000
    });

    await consumer.connect();
    await consumer.subscribe({ topic: 'document-progress', fromBeginning: false });

    isConsuming = true;
    logger.info('Started Kafka progress consumer');

    // Consume in background
    consumer.run({
        eachMessage: async ({ topic, partition, message }) => {
            try {
                const event = JSON.parse(message.value.toString());
                const { job_id } = event;

                // Add to cache
                if (!progressCache.has(job_id)) {
                    progressCache.set(job_id, []);
                }

                const events = progressCache.get(job_id);
                events.push({
                    ...event,
                    cached_at: Date.now()
                });

                // Limit cache size per job
                if (events.length > 50) {
                    events.shift();
                }

                // Clean old entries
                if (progressCache.size > MAX_CACHE_SIZE) {
                    const oldestKey = progressCache.keys().next().value;
                    progressCache.delete(oldestKey);
                }

            } catch (err) {
                logger.error({ err }, 'Error processing progress event');
            }
        }
    });

    // Cleanup old cache entries periodically
    setInterval(() => {
        const now = Date.now();
        for (const [job_id, events] of progressCache.entries()) {
            const filtered = events.filter(e => now - e.cached_at < CACHE_TTL);
            if (filtered.length === 0) {
                progressCache.delete(job_id);
            } else {
                progressCache.set(job_id, filtered);
            }
        }
    }, 60000); // Every minute
}

export function getProgressEvents(job_id) {
    return progressCache.get(job_id) || [];
}

export async function stopProgressConsumer() {
    if (consumer) {
        await consumer.disconnect();
        isConsuming = false;
        logger.info('Stopped Kafka progress consumer');
    }
}

// Graceful shutdown
process.on('SIGINT', async () => {
    await stopProgressConsumer();
});

process.on('SIGTERM', async () => {
    await stopProgressConsumer();
});
