import logging
import json
import os
import sys
from datetime import datetime

os.makedirs("logs", exist_ok=True)


class JsonFormatter(logging.Formatter):
    def format(self, record):
        log_data = {
            "time": self.formatTime(record),
            "level": record.levelname,
            "message": record.getMessage()
        }

        if hasattr(record, "job_id"):
            log_data["job_id"] = record.job_id

        return json.dumps(log_data)


# Pretty console format
console_formatter = logging.Formatter(
    "%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("worker")
logger.setLevel(logging.INFO)

# -------------------------
# Console Handler (Pretty)
# -------------------------
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(console_formatter)

# -------------------------
# File Handler INFO (JSON)
# -------------------------
info_handler = logging.FileHandler("logs/info.log", mode="a", encoding="utf-8")
info_handler.setLevel(logging.INFO)
info_handler.setFormatter(JsonFormatter())

# -------------------------
# File Handler ERROR (JSON)
# -------------------------
error_handler = logging.FileHandler("logs/error.log", mode="a", encoding="utf-8")
error_handler.setLevel(logging.ERROR)
error_handler.setFormatter(JsonFormatter())

logger.handlers.clear()
logger.addHandler(console_handler)
logger.addHandler(info_handler)
logger.addHandler(error_handler)

logger.propagate = False

# Utility function for ISO timestamps
logger.nowISO = lambda: datetime.utcnow().isoformat()

