import httpx


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, default_model: str) -> None:
        self.api_key = api_key
        self.default_model = default_model

    async def complete(
        self,
        messages,
        *,
        model: str | None = None,
        temperature: float = 0.0,
        json_mode: bool = False,
        timeout_seconds: float = 30.0,
    ):
        target_model = model or self.default_model
        system_parts = [
            {"text": m.content} for m in messages if m.role == "system"
        ]
        contents = [
            {
                "role": "model" if m.role == "assistant" else "user",
                "parts": [{"text": m.content}],
            }
            for m in messages
            if m.role != "system"
        ]

        payload: dict = {
            "contents": contents,
            "generationConfig": {"temperature": temperature},
        }
        if system_parts:
            payload["systemInstruction"] = {"parts": system_parts}
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{target_model}:generateContent"
        timeout = httpx.Timeout(timeout_seconds, connect=10.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                url,
                headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
                json=payload,
            )
            resp.raise_for_status()
            parts = resp.json()["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts)

        from app.llm.base import ChatResult
        return ChatResult(text=text, model=target_model, provider=self.name)