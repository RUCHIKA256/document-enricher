import os
from dotenv import load_dotenv

load_dotenv()

DB_PATH = os.getenv("SQLITE_DB", "../api/document_enricher.db")

POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", 2))
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", 3))

MOCK_LLM = os.getenv("MOCK_LLM", "true").lower() == "true"

