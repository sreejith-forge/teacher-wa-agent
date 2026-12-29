from __future__ import annotations

import json
import logging
import os
import re
import asyncio
import httpx
from dataclasses import dataclass
from typing import Literal
from app.llm.factory import get_llm_provider
from app.config import settings
from app.llm.base import ChatMessage

import httpx

logger = logging.getLogger("wa-emergency")

EmergencyCategory = Literal["medical", "safety", "urgent_pickup", "llm_uncertain_fallback"]

EMERGENCY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "medical",
        re.compile(
            r"\b(fever|seizure|bleeding|injured|injury|hospital|ambulance|asthma|allergy|fainted|vomit|pani|chardi|mayakkam|thalakkarrakkam|ശ്വാസതടസ്സം|തലകറങ്ങി|ബോധമില്ല|moocham mutt|inhaler)\b",
            re.I,
        ),
    ),
    (
        "safety",
        re.compile(
            r"\b(unsafe|abuse|bullying|threat|lost|missing|kidnap|harass|pedophile|pedophilic)\b",
            re.I,
        ),
    ),
    (
        "urgent_pickup",
        re.compile(
            r"\b(emergency pickup|police|fire|accident|lockdown)\b",
            re.I,
        ),
    ),
]


@dataclass
class EmergencyDecision:
    triggered: bool
    needs_teacher_review: bool = False
    source: Literal["none", "regex", "llm", "fallback"] = "none"
    category: str | None = None
    matched_term: str | None = None
    confidence: float = 0.0
    reason: str = ""


def check_emergency_regex(text: str) -> EmergencyDecision:
    normalized = (text or "").strip()
    if not normalized:
        return EmergencyDecision(triggered=False, source="none")

    for category, pattern in EMERGENCY_PATTERNS:
        match = pattern.search(normalized)
        if match:
            return EmergencyDecision(
                triggered=True,
                source="regex",
                category=category,
                matched_term=match.group(0).lower(),
                confidence=1.0,
                reason="matched deterministic keyword/regex rule",
            )

    return EmergencyDecision(triggered=False, source="none")


async def classify_emergency_llm(
    text: str,
    *,
    timeout_seconds: float = 8.0,
) -> EmergencyDecision:
    provider = get_llm_provider(model_override=settings.emergency_llm_model or None)
    system_prompt = (
        "You are a school safety triage classifier for parent WhatsApp messages "
        "(English, Malayalam, or Manglish). Favor high recall over precision. "
        "Flag medical issues, injuries, safety/bullying threats, missing child, or urgent pickup. "
        "Return ONLY valid JSON: "
        '{"is_emergency": boolean, "category": "medical|safety|urgent_pickup|none", '
        '"confidence": number, "reason": "short string"}'
    )

    try:
        result = None
        for attempt in range(2):
            try:
                result = await provider.complete(
                    [
                        ChatMessage(role="system", content=system_prompt),
                        ChatMessage(role="user", content=text),
                    ],
                    temperature=0.0,
                    json_mode=True,
                    timeout_seconds=timeout_seconds,
                )
                break
            except (httpx.TimeoutException, httpx.HTTPStatusError) as exc:
                is_retryable = isinstance(exc, httpx.TimeoutException) or exc.response.status_code in {
                    429, 502, 503, 504
                }
                if attempt == 0 and is_retryable:
                    logger.warning("Emergency LLM transient error (%s); retrying once...", exc)
                    await asyncio.sleep(2.0)
                    continue
                raise

        data = json.loads(result.text)
        is_emergency = bool(data.get("is_emergency", False))
        confidence = float(data.get("confidence", 0.0))
        category = str(data.get("category", "none"))
        reason = str(data.get("reason", ""))

        category = str(data.get("category", "none")).strip().lower()
        valid_categories = {"medical", "safety", "urgent_pickup"}

        triggered = is_emergency and (category in valid_categories) and (confidence >= 0.85)
        return EmergencyDecision(
            triggered=triggered,
            needs_teacher_review=False,
            source="llm",
            category=category if triggered else None,
            confidence=confidence,
            reason=reason,
        )
    except Exception as exc:
        logger.warning("Emergency LLM check failed (%s); routing to teacher review", exc)
        return EmergencyDecision(
            triggered=False,
            needs_teacher_review=True,
            source="fallback",
            category="llm_uncertain_fallback",
            reason=f"LLM error: {exc}",
        )
    
async def evaluate_emergency(text: str, *, enable_llm: bool = True) -> EmergencyDecision:
    normalized = (text or "").strip()
    if not normalized:
        return EmergencyDecision(triggered=False, source="none")

    regex_decision = check_emergency_regex(normalized)
    if regex_decision.triggered:
        return regex_decision

    if not enable_llm:
        return EmergencyDecision(triggered=False, source="none")

    return await classify_emergency_llm(normalized)