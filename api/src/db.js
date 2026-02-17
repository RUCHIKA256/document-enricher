import Database from "better-sqlite3";
import fs from "fs";
import path from "path";
import { config } from "./config.js";

let db;

export function createDB() {
    const dbPath = config.sqlite.path;

    db = new Database(dbPath);

    console.log(" SQLite connected");

    // Run schema.sql automatically
    const schemaPath = path.resolve("schema.sql");
    const schemaSQL = fs.readFileSync(schemaPath, "utf-8");

    db.exec(schemaSQL);

    console.log(" Schema applied successfully");

    return db;
}

export function getDB() {
    if (!db) {
        throw new Error("Database not initialized. Call createDB() first.");
    }
    return db;
}
