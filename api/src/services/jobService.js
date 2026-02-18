import { v4 as uuidv4 } from "uuid";
import crypto from "crypto";
import { getDB } from "../db.js";
import { publishJob } from "../kafka/producer.js";

function computeContentHash(payload) {
    const { source_type, content, url } = payload;
    const key = source_type === "text" ? `text:${content}` : `url:${url}`;
    return crypto.createHash("sha256").update(key).digest("hex");
}

export function createJob(payload) {
    const db = getDB();
    const content_hash = computeContentHash(payload);

    // Check for existing job (idempotency)
    const existing = db
        .prepare("SELECT job_id FROM jobs WHERE content_hash = ?")
        .get(content_hash);

    if (existing) {
        return { job_id: existing.job_id, reused: true };
    }

    const job_id = uuidv4();
    const now = new Date().toISOString();

    // Store minimal metadata in SQLite (for GET /documents/:id)
    db.prepare(`
        INSERT INTO jobs (job_id, source_type, content, url, status, content_hash, created_at, updated_at)
        VALUES (?, ?, ?, ?, 'PENDING', ?, ?, ?)
    `).run(
        job_id,
        payload.source_type,
        payload.content || null,
        payload.url || null,
        content_hash,
        now,
        now
    );

    // Publish to Kafka (async, non-blocking)
    const kafkaJob = {
        job_id,
        source_type: payload.source_type,
        content: payload.content || null,
        url: payload.url || null,
        content_hash,
        created_at: now,
        attempt_count: 0
    };

    publishJob(kafkaJob).catch(err => {
        console.error(`Failed to publish job ${job_id} to Kafka:`, err);
        // Mark job as FAILED in SQLite if Kafka publish fails
        db.prepare("UPDATE jobs SET status = 'FAILED', last_error = ? WHERE job_id = ?")
            .run(`Kafka publish failed: ${err.message}`, job_id);
    });

    return { job_id, reused: false };
}

export function getJob(job_id) {
    const db = getDB();

    const job = db.prepare("SELECT * FROM jobs WHERE job_id = ?").get(job_id);

    if (!job) return null;

    // Parse JSON fields
    return {
        ...job,
        result_json: job.result_json ? JSON.parse(job.result_json) : null,
        progress_log: job.progress_log ? JSON.parse(job.progress_log) : [],
    };
}
