import time
import random

def exponential_backoff(attempt: int):
    base = 2 ** attempt
    jitter = random.uniform(0, 1)
    time.sleep(base + jitter)
