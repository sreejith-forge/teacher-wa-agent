import logging
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from app.config import settings
from app.workers.queue import InboundQueue

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/webhook", tags=["whatsapp"])
queue = InboundQueue(settings.redis_url)


@router.get("/whatsapp")
async def verify_webhook(
    hub_mode: str = Query(alias="hub.mode"),
    hub_verify_token: str = Query(alias="hub.verify_token"),
    hub_challenge: str = Query(alias="hub.challenge"),
):
    if hub_mode == "subscribe" and hub_verify_token == settings.wa_verify_token:
        return PlainTextResponse(hub_challenge)
    raise HTTPException(status_code=403, detail="Webhook verification failed")


@router.post("/whatsapp")
async def receive_webhook(request: Request) -> dict[str, str]:
    body = await request.json()
    print("WA_WEBHOOK_BODY:", body, flush=True)

    entries = body.get("entry", [])
    queued_count = 0
    skipped_dupes = 0
    status_events = 0

    for entry in entries:
        for change in entry.get("changes", []):
            value = change.get("value", {})
            if value.get("statuses"):
                status_events += len(value["statuses"])

            for message in value.get("messages", []):
                msg_id = message.get("id")
                if not msg_id:
                    continue
                if queue.is_duplicate(msg_id):
                    skipped_dupes += 1
                    continue

                queue.enqueue(
                    {
                        "message_id": msg_id,
                        "sender_wa": message.get("from", ""),
                        "type": message.get("type", "text"),
                        "message": message,
                    }
                )
                queued_count += 1

    print(
        f"WA_WEBHOOK_SUMMARY queued={queued_count} dupes={skipped_dupes} statuses={status_events}",
        flush=True,
    )
    return {"status": "accepted", "queued": str(queued_count)}