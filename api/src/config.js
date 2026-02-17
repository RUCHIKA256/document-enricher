import dotenv from "dotenv";
dotenv.config();

export const config = {
    port: process.env.PORT || 4000,

    sqlite: {
        path: process.env.SQLITE_DB || "./document_enricher.db"
    }
};
