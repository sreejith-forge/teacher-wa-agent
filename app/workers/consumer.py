import asyncio
import json
import logging
import signal
from typing import Any

from app.config import settings
from app.whatsapp.parser import parse_whatsapp_message
from app.workers.queue import InboundQueue, MAIN_QUEUE_KEY

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger("wa-consumer")

async def handle_job(job: dict[str, Any]) -> None:
    payload = job.get("payload", {})
    raw_message = payload.get("message", {})
    parsed = parse_whatsapp_message(raw_message)

    logger.info(
        "attempt=%s dry_run=%s id=%s from=%s type=%s reply_to=%s text=%r media_id=%s",
        job.get("attempt", 0),
        settings.wa_dry_run,
        parsed.message_id,
        parsed.sender_wa,
        parsed.msg_type,
        parsed.reply_to_message_id,
        parsed.text,
        parsed.media_id,
    )

    if settings.wa_dry_run:
        logger.info("DRY_RUN: skipping outbound WhatsApp send for %s", parsed.message_id)
        return

    # Future step: run LangGraph + WhatsAppClient.send_text(...)

async def run_consumer(poll_timeout_seconds: int = 2) -> None:
    queue = InboundQueue(settings.redis_url)
    stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop_event.set)

    logger.info("Consumer started (queue=%s, dry_run=%s)", MAIN_QUEUE_KEY, settings.wa_dry_run)

    while not stop_event.is_set():
        promoted = queue.promote_due_retries()
        if promoted:
            logger.info("Promoted %d due retry job(s)", promoted)

        item = queue.client.blpop(MAIN_QUEUE_KEY, timeout=poll_timeout_seconds)
        if not item:
            continue

        _, raw_job = item
        job = json.loads(raw_job)

        try:
            await handle_job(job)
        except Exception as exc:
            logger.exception("Job failed, scheduling retry: %s", exc)
            queue.schedule_retry(job, str(exc))

    logger.info("Consumer stopped cleanly")


if __name__ == "__main__":
    asyncio.run(run_consumer())