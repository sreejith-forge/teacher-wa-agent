import logging
import httpx

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.tools.teacher_tools import generate_recap_artifacts, log_homework

logger = logging.getLogger("teacher-api")
router = APIRouter(prefix="/teacher", tags=["teacher"])


class HomeworkIn(BaseModel):
    grade: str
    section: str
    subject: str
    details: str
    due_on: str | None = None


class RecapIn(BaseModel):
    grade: str
    section: str
    recap_text: str
    save_homework: bool = False


@router.post("/homework")
def create_homework(body: HomeworkIn) -> dict:
    row = log_homework(
        grade=body.grade,
        section=body.section,
        subject=body.subject,
        details=body.details,
        due_on=body.due_on,
    )
    return {"status": "saved", "homework": row}


@router.post("/recap")
async def process_recap(body: RecapIn) -> dict:
    try:
        artifacts = await generate_recap_artifacts(body.recap_text)
        saved = []
        if body.save_homework:
            for item in artifacts.get("homework", []):
                saved.append(
                    log_homework(
                        grade=body.grade,
                        section=body.section,
                        subject=item["subject"],
                        details=item["details"],
                        due_on=item.get("due_on"),
                    )
                )
        return {
            "artifacts": artifacts,
            "saved_homework": saved,
        }
    except httpx.TimeoutException as exc:
        logger.warning("RECAP_LLM_TIMEOUT: %s", exc)
        raise HTTPException(
            status_code=504,
            detail="LLM request timed out while generating recap. Please retry.",
        )
    except Exception as exc:
        logger.exception("RECAP_FAILED")
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}")