from __future__ import annotations

import asyncio
import httpx
import datetime as dt
import json
import re
from typing import Any

from app.llm.base import ChatMessage
from app.llm.factory import get_llm_provider
from app.rag.db import get_conn


def _safe_parse_date(value: str | None) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value).strip())
    except ValueError:
        return None

def _parse_json_loose(raw: str) -> dict[str, Any]:
    text = raw.strip()
    # Strip ```json ... ``` fences if the model wraps the output
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    return json.loads(text)

def log_homework(
    *,
    grade: str,
    section: str,
    subject: str,
    details: str,
    due_on: str | None = None,
) -> dict[str, Any]:
    # parsed_due = dt.date.fromisoformat(due_on) if due_on else None
    parsed_due = _safe_parse_date(due_on)
    sql = """
        INSERT INTO homework_logs (grade, section, subject, assigned_on, due_on, details)
        VALUES (%s, %s, %s, CURRENT_DATE, %s, %s)
        RETURNING id, grade, section, subject, assigned_on, due_on, details
    """
    with get_conn() as conn:
        row = conn.execute(sql, (grade, section, subject, parsed_due, details)).fetchone()
        conn.commit()
    return dict(row)


async def generate_recap_artifacts(recap_text: str) -> dict[str, Any]:
    """Turn a teacher's raw recap into structured homework + parent broadcast draft + worksheet outline."""
    provider = get_llm_provider()
    today_iso = dt.date.today().isoformat()
    system_prompt = (
        f"Today's date is {today_iso}. "
        "You are an assistant for a school teacher. Given a short daily class recap, "
        "extract structured JSON with keys: "
        '{"homework": [{"subject": str, "details": str, "due_on": "YYYY-MM-DD" or null}], '
        '"parent_broadcast": str, '
        '"worksheet_ideas": [str]}. '
        "Resolve relative dates like 'tomorrow' or 'Friday' to YYYY-MM-DD using today's date. "
        "Keep parent_broadcast warm, concise, and WhatsApp-ready."
    )

    last_exc: Exception | None = None
    for attempt in range(2):
        try:
            result = await provider.complete(
                [
                    ChatMessage(role="system", content=system_prompt),
                    ChatMessage(role="user", content=recap_text),
                ],
                temperature=0.2,
                json_mode=True,
                timeout_seconds=12.0,
            )
            # return json.loads(result.text)
            return _parse_json_loose(result.text)
        except (httpx.TimeoutException, httpx.HTTPStatusError) as exc:
            last_exc = exc
            if attempt == 0:
                await asyncio.sleep(1.5)
                continue
            raise
    raise RuntimeError(f"Recap generation failed: {last_exc}")

