import Fastify from "fastify";
import crypto from "crypto";
import dotenv from "dotenv";
import documentsRoutes from "./routes/documents.js";
import { createDB } from "./db.js";
import { getProducer } from "./kafka/producer.js";

dotenv.config();

// Configure structured JSON logging
const app = Fastify({
    logger: {
        level: "info",
        serializers: {
            req(request) {
                return {
                    method: request.method,
                    url: request.url,
                    headers: request.headers,
                    remoteAddress: request.ip,
                };
            },
            res(reply) {
                return {
                    statusCode: reply.statusCode,
                };
            },
        },
    },
    genReqId: (req) => req.headers["x-request-id"] || crypto.randomUUID(),
});

//  Initialize SQLite DB (schema auto applied inside db.js)
createDB();

// Initialize Kafka producer
getProducer().catch(err => {
    console.error('Failed to initialize Kafka producer:', err);
    process.exit(1);
});

app.register(documentsRoutes);

app.get("/health", async () => {
    try {
        const producer = await getProducer();
        return {
            status: "ok",
            db: "sqlite_connected",
            kafka: "connected"
        };
    } catch (err) {
        return {
            status: "degraded",
            db: "sqlite_connected",
            kafka: "disconnected",
            error: err.message
        };
    }
});

const PORT = process.env.PORT || 4000;

app.listen({ port: PORT, host: "0.0.0.0" }, (err, address) => {
    if (err) {
        app.log.error(err);
        process.exit(1);
    }
    console.log(` API running at: ${address}`);
});
