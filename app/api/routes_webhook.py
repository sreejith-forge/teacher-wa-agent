from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from app.config import settings
from app.workers.queue import InboundQueue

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

    entries = body.get("entry", [])
    queued_count = 0

    for entry in entries:
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for message in value.get("messages", []):
                msg_id = message.get("id")
                if not msg_id:
                    continue
                if queue.is_duplicate(msg_id):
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

    return {"status": "accepted", "queued": str(queued_count)}
