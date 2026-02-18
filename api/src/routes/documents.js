import { validateDocumentPayload } from "../utils/validator.js";
import { createJob, getJob } from "../services/jobService.js";
import { getDB } from "../db.js";
import { getKafka } from "../kafka/producer.js";

export default async function documentsRoutes(app) {
    app.post("/documents", async (req, reply) => {
        const err = validateDocumentPayload(req.body);
        if (err) return reply.code(400).send({ error: err });

        const { job_id, reused } = createJob(req.body);

        return reply.send({ job_id, reused });
    });

    app.get("/documents/:job_id", async (req, reply) => {
        const job_id = req.params.job_id;

        const job = getJob(job_id);

        if (!job) {
            return reply.code(404).send({ error: "job not found" });
        }

        return reply.send({
            job_id: job.job_id,
            status: job.status,
            attempt_count: job.attempt_count,
            last_error: job.last_error,
            progress_log: job.progress_log || [],
            result: job.result_json || null,
            created_at: job.created_at,
            updated_at: job.updated_at,
        });
    });

    // =============================
    // SSE Streaming Endpoint
    // =============================
    app.get("/documents/:job_id/stream", async (req, reply) => {
        const job_id = req.params.job_id;
        const db = getDB();

        reply.raw.setHeader("Content-Type", "text/event-stream");
        reply.raw.setHeader("Cache-Control", "no-cache");
        reply.raw.setHeader("Connection", "keep-alive");
        reply.raw.flushHeaders();

        reply.raw.write(
            `event: connected\ndata: ${JSON.stringify({ job_id })}\n\n`
        );

        let lastIndex = 0;

        const interval = setInterval(() => {
            try {
                const job = db
                    .prepare(
                        "SELECT status, progress_log, result_json, last_error FROM jobs WHERE job_id=?"
                    )
                    .get(job_id);

                if (!job) {
                    reply.raw.write(
                        `event: error\ndata: ${JSON.stringify({
                            error: "job not found",
                        })}\n\n`
                    );
                    clearInterval(interval);
                    reply.raw.end();
                    return;
                }

                const log = job.progress_log ? JSON.parse(job.progress_log) : [];

                while (lastIndex < log.length) {
                    reply.raw.write(
                        `event: progress\ndata: ${JSON.stringify(log[lastIndex])}\n\n`
                    );
                    lastIndex++;
                }

                if (job.status === "COMPLETED") {
                    const result = job.result_json ? JSON.parse(job.result_json) : null;

                    reply.raw.write(
                        `event: done\ndata: ${JSON.stringify(result)}\n\n`
                    );

                    clearInterval(interval);
                    reply.raw.end();
                    return;
                }

                if (job.status === "FAILED") {
                    reply.raw.write(
                        `event: failed\ndata: ${JSON.stringify({
                            error: job.last_error,
                        })}\n\n`
                    );

                    clearInterval(interval);
                    reply.raw.end();
                    return;
                }
            } catch (err) {
                reply.raw.write(
                    `event: error\ndata: ${JSON.stringify({ error: err.message })}\n\n`
                );
                clearInterval(interval);
                reply.raw.end();
            }
        }, 1000);

        req.raw.on("close", () => {
            clearInterval(interval);
        });
    });
}
