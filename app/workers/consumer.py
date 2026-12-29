import asyncio
import json
import logging
import signal
from typing import Any

from app.config import settings
from app.whatsapp.parser import parse_whatsapp_message
from app.whatsapp.client import WhatsAppClient
from app.workers.queue import InboundQueue, MAIN_QUEUE_KEY
from app.guardrails.emergency import evaluate_emergency
from app.hitl.commands import parse_approval_command
from app.hitl.store import create_approval, get_approval, resolve_approval
from app.agent.graph import agent_graph

wa_client = WhatsAppClient()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger("wa-consumer")

async def handle_job(job: dict[str, Any]) -> None:
    payload = job.get("payload", {})
    raw_message = payload.get("message", {})
    parsed = parse_whatsapp_message(raw_message)

    if settings.teacher_wa_number and parsed.sender_wa == settings.teacher_wa_number:
        if await _handle_teacher_command(parsed.sender_wa, parsed.text):
            return

    # For audio, run transcription first and pass the transcript here.
    decision = await evaluate_emergency(parsed.text, enable_llm=True)

    if decision.triggered:
        logger.warning(
            "EMERGENCY_BYPASS source=%s category=%s conf=%.2f id=%s from=%s",
            decision.source,
            decision.category,
            decision.confidence,
            parsed.message_id,
            parsed.sender_wa,
        )
        if settings.wa_dry_run:
            logger.info("DRY_RUN: would alert teacher and ack parent for %s", parsed.message_id)
            return

        if settings.teacher_wa_number:
            await wa_client.send_text(
                to_wa=settings.teacher_wa_number,
                body=f"URGENT ({decision.category or 'safety'}) from {parsed.sender_wa}: {parsed.text}",
            )
        if parsed.sender_wa:
            await wa_client.send_text(
                to_wa=parsed.sender_wa,
                body="We have flagged this as urgent and alerted the teacher immediately.",
                reply_to_message_id=parsed.message_id,
            )
        return

    if decision.needs_teacher_review:
        logger.warning(
            "EMERGENCY_FALLBACK_REVIEW id=%s from=%s reason=%s",
            parsed.message_id,
            parsed.sender_wa,
            decision.reason,
        )
        if not settings.wa_dry_run and settings.teacher_wa_number:
            await wa_client.send_text(
                to_wa=settings.teacher_wa_number,
                body=f"REVIEW NEEDED (safety check unavailable) from {parsed.sender_wa}: {parsed.text}",
            )
        return

    state = await agent_graph.ainvoke(
        {
            "sender_wa": parsed.sender_wa,
            "message_text": parsed.text,
            "query_embedding": None,  # Hook your embedding provider here when ready
            "student": None,
            "intent": "unknown",
            "context_items": [],
            "draft_reply": "",
            "requires_hitl": True,
        }
    )
    logger.info(
        "GRAPH_DONE id=%s intent=%s hitl=%s reply=%r",
        parsed.message_id,
        state["intent"],
        state["requires_hitl"],
        state["draft_reply"],
    )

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

    approval_id = create_approval(
        inbound_msg_id=parsed.message_id,
        parent_wa=parsed.sender_wa,
        intent=state["intent"],
        parent_text=parsed.text or "",
        draft_reply=state["draft_reply"],
    )

    teacher_prompt = (
        f"Draft [{approval_id}] ({state['intent']}) from {parsed.sender_wa}:\n"
        f"Q: {parsed.text}\n"
        f"Draft: {state['draft_reply']}\n\n"
        f"Reply with:\n"
        f"APPROVE {approval_id}\n"
        f"EDIT {approval_id} <revised text>\n"
        f"REJECT {approval_id}"
    )

    if settings.wa_dry_run:
        logger.info("DRY_RUN: queued HITL %s for teacher %s", approval_id, settings.teacher_wa_number)
        return

    if settings.teacher_wa_number:
        await wa_client.send_text(to_wa=settings.teacher_wa_number, body=teacher_prompt)

async def _handle_teacher_command(parsed_sender: str, text: str | None) -> bool:
    cmd = parse_approval_command(text)
    if not cmd:
        return False

    record = get_approval(cmd.approval_id)
    if not record:
        logger.warning("Unknown approval ID %s from teacher %s", cmd.approval_id, parsed_sender)
        return True

    if record["status"] != "pending":
        logger.info("Approval %s already resolved (%s)", cmd.approval_id, record["status"])
        return True

    if cmd.action == "reject":
        resolve_approval(cmd.approval_id, status="rejected", final_reply=None)
        logger.info("HITL REJECTED %s", cmd.approval_id)
        return True

    reply_text = cmd.edited_text if cmd.action == "edit" else record["draft_reply"]
    resolved_status = "edited" if cmd.action == "edit" else "approved"
    resolve_approval(cmd.approval_id, status=resolved_status, final_reply=reply_text)

    if settings.wa_dry_run:
        logger.info(
            "DRY_RUN: would send %s reply for %s to parent %s: %r",
            resolved_status,
            cmd.approval_id,
            record["parent_wa"],
            reply_text,
        )
        return True

    await wa_client.send_text(
        to_wa=record["parent_wa"],
        body=reply_text,
        reply_to_message_id=record["inbound_msg_id"],
    )
    logger.info("HITL %s & sent %s to %s", resolved_status.upper(), cmd.approval_id, record["parent_wa"])
    return True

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