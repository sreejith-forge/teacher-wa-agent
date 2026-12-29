from dataclasses import dataclass
from typing import Any

@dataclass
class ParsedMessage:
    message_id: str
    sender_wa: str
    msg_type: str  # "text" | "audio" | "image" | "unsupported"
    text: str = ""
    media_id: str | None = None
    mime_type: str | None = None
    reply_to_message_id: str | None = None

def parse_whatsapp_message(message: dict[str, Any]) -> ParsedMessage:
    msg_id = message.get("id", "")
    sender_wa = message.get("from", "")
    msg_type = message.get("type", "unsupported")

    context = message.get("context") or {}
    reply_to_id = context.get("id")

    if msg_type == "text":
        body = (message.get("text") or {}).get("body", "").strip()
        return ParsedMessage(
            message_id=msg_id,
            sender_wa=sender_wa,
            msg_type="text",
            text=body,
            reply_to_message_id=reply_to_id,
        )

    if msg_type == "audio":
        audio = message.get("audio") or {}
        return ParsedMessage(
            message_id=msg_id,
            sender_wa=sender_wa,
            msg_type="audio",
            media_id=audio.get("id"),
            mime_type=audio.get("mime_type"),
            reply_to_message_id=reply_to_id,
        )

    if msg_type == "image":
        image = message.get("image") or {}
        caption = (image.get("caption") or "").strip()
        return ParsedMessage(
            message_id=msg_id,
            sender_wa=sender_wa,
            msg_type="image",
            text=caption,
            media_id=image.get("id"),
            mime_type=image.get("mime_type"),
            reply_to_message_id=reply_to_id,
        )

    return ParsedMessage(
        message_id=msg_id,
        sender_wa=sender_wa,
        msg_type="unsupported",
        reply_to_message_id=reply_to_id,
    )
