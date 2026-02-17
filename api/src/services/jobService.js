import { v4 as uuidv4 } from "uuid";
import crypto from "crypto";
import { getDB } from "../db.js";

function nowISO() {
    return new Date().toISOString();
}

function sha256(text) {
    return crypto.createHash("sha256").update(text).digest("hex");
}

export function createJob(payload) {
    const db = getDB();

    const { source_type, content, url } = payload;

    const base = source_type === "text" ? content : url;
    const content_hash = sha256(`${source_type}:${base}`);

    // ✅ Idempotency: reuse existing job_id if same hash exists
    const existing = db
        .prepare("SELECT job_id FROM jobs WHERE content_hash = ? LIMIT 1")
        .get(content_hash);

    if (existing) {
        return { job_id: existing.job_id, reused: true };
    }

    const job_id = uuidv4();

    const progressLog = [{ ts: nowISO(), message: "job_created" }];

    db.prepare(`
    INSERT INTO jobs (
      job_id, source_type, content, url,
      status, attempt_count, progress_log, content_hash
    )
    VALUES (?, ?, ?, ?, 'PENDING', 0, ?, ?)
  `).run(
        job_id,
        source_type,
        content || null,
        url || null,
        JSON.stringify(progressLog),
        content_hash
    );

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
