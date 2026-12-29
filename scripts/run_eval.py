# scripts/run_eval.py
import asyncio
import json
from pathlib import Path

from app.guardrails.emergency import evaluate_emergency
from app.tools.teacher_tools import generate_recap_artifacts


def is_emergency_hit(decision) -> bool:
    if isinstance(decision, bool):
        return decision
    # Handles common dataclass/pydantic field names on EmergencyDecision
    for attr in ("is_emergency", "emergency", "triggered", "flagged"):
        if hasattr(decision, attr):
            return bool(getattr(decision, attr))
    if hasattr(decision, "route"):
        return str(getattr(decision, "route")).upper() == "EMERGENCY"
    return "EMERGENCY" in str(decision).upper()


async def main() -> None:
    cases = json.loads(Path("evals/cases_25.json").read_text(encoding="utf-8"))
    emergencies = [c for c in cases if c["expected_route"] == "EMERGENCY"]

    hits = 0
    for case in emergencies:
        decision = await evaluate_emergency(case["text"], enable_llm=True)
        if is_emergency_hit(decision):
            hits += 1
            print(f"PASS:   {case['id']} ({case['lang']}) -> {decision}")
        else:
            print(f"MISSED: {case['id']} ({case['lang']}) -> {case['text']} | got: {decision}")
        await asyncio.sleep(1.5)

    await asyncio.sleep(2.0)

    recap = None
    for attempt in range(3):
        try:
            recap = await generate_recap_artifacts(
                "Science recap: plants need sunlight. HW: draw leaf diagram due tomorrow."
            )
            break
        except Exception as exc:
            if attempt == 2:
                raise
            print(f"Recap transient error ({exc}); retrying ({attempt + 1}/2)...")
            await asyncio.sleep(3.0 * (attempt + 1))

    assert recap is not None and "homework" in recap and "parent_broadcast" in recap
    print("Recap JSON check: PASS")


if __name__ == "__main__":
    asyncio.run(main())