import httpx


class OpenAICompatProvider:
    name = "openai_compat"

    def __init__(self, base_url: str, api_key: str, default_model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.default_model = default_model

    async def complete(
        self,
        messages,
        *,
        model: str | None = None,
        temperature: float = 0.0,
        json_mode: bool = False,
        timeout_seconds: float = 10.0,
    ):
        target_model = model or self.default_model
        payload: dict = {
            "model": target_model,
            "temperature": temperature,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            resp = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            text = resp.json()["choices"][0]["message"]["content"]

        from app.llm.base import ChatResult
        return ChatResult(text=text, model=target_model, provider=self.name)