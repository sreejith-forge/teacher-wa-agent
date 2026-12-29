import httpx

from app.config import settings

GRAPH_API_BASE = "https://graph.facebook.com/v21.0"

class WhatsAppClient:
    def __init__(self, access_token: str | None = None, phone_number_id: str | None = None) -> None:
        self.access_token = access_token or settings.wa_access_token
        self.phone_number_id = phone_number_id or settings.wa_phone_number_id

    def _headers(self) -> dict[str, str]:
        token = (self.access_token or "").strip()
        if not token:
            raise RuntimeError("WhatsApp access token is missing (check wa_access_token / .env)")
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    async def send_text(self, to_wa: str, body: str, reply_to_message_id: str | None = None) -> dict:
        payload: dict = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_wa,
            "type": "text",
            "text": {"preview_url": False, "body": body},
        }
        if reply_to_message_id:
            payload["context"] = {"message_id": reply_to_message_id}

        url = f"{GRAPH_API_BASE}/{self.phone_number_id}/messages"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, headers=self._headers(), json=payload)
            resp.raise_for_status()
            return resp.json()

    async def download_media(self, media_id: str) -> bytes:
        meta_url = f"{GRAPH_API_BASE}/{media_id}"
        auth_headers = {"Authorization": f"Bearer {self.access_token}"}

        async with httpx.AsyncClient(timeout=30.0) as client:
            meta_resp = await client.get(meta_url, headers=auth_headers)
            meta_resp.raise_for_status()
            media_url = meta_resp.json()["url"]

            media_resp = await client.get(media_url, headers=auth_headers)
            media_resp.raise_for_status()
            return media_resp.content