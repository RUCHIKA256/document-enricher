import Fastify from "fastify";
import crypto from "crypto";
import dotenv from "dotenv";
import documentsRoutes from "./routes/documents.js";
import { createDB } from "./db.js";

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

app.register(documentsRoutes);

app.get("/health", async () => {
    return { status: "ok", db: "sqlite_connected" };
});

const PORT = process.env.PORT || 4000;

app.listen({ port: PORT, host: "0.0.0.0" }, (err, address) => {
    if (err) {
        app.log.error(err);
        process.exit(1);
    }
    console.log(` API running at: ${address}`);
});
