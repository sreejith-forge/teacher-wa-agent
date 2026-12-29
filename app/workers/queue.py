import json
import time
from typing import Any

import redis

DEDUP_TTL_SECONDS = 60 * 60 * 24  # 24 hours
MAX_RETRIES = 3
BASE_DELAY_SECONDS = 2

MAIN_QUEUE_KEY = "wa:queue:inbound"
RETRY_ZSET_KEY = "wa:queue:retry"
DLQ_KEY = "wa:queue:dlq"

class InboundQueue:
    def __init__(self, redis_url: str) -> None:
        self.client = redis.Redis.from_url(redis_url, decode_responses=True)

    def is_duplicate(self, message_id: str) -> bool:
        key = f"wa:dedup:{message_id}"
        # SET NX returns True only the first time the key is seen
        was_set = self.client.set(key, "1", ex=DEDUP_TTL_SECONDS, nx=True)
        return not bool(was_set)

    def enqueue(self, payload: dict[str, Any]) -> None:
        job = {
            "attempt": 0,
            "payload": payload,
        }
        self.client.rpush(MAIN_QUEUE_KEY, json.dumps(job))

    def schedule_retry(self, job: dict[str, Any], error: str) -> None:
        attempt = int(job.get("attempt", 0)) + 1
        job["attempt"] = attempt
        job["last_error"] = error

        if attempt > MAX_RETRIES:
            self.client.rpush(DLQ_KEY, json.dumps(job))
            return

        delay = BASE_DELAY_SECONDS * (2 ** (attempt - 1))
        run_at = time.time() + delay
        self.client.zadd(RETRY_ZSET_KEY, {json.dumps(job): run_at})

    def promote_due_retries(self, batch_size: int = 50) -> int:
        now = time.time()
        due_jobs = self.client.zrangebyscore(RETRY_ZSET_KEY, "-inf", now, start=0, num=batch_size)
        moved = 0
        for raw in due_jobs:
            removed = self.client.zrem(RETRY_ZSET_KEY, raw)
            if removed:
                self.client.rpush(MAIN_QUEUE_KEY, raw)
                moved += 1
        return moved