from dataclasses import dataclass
from typing import Any

from app.rag.db import get_conn


@dataclass
class RetrievedContext:
    student_name: str | None
    grade: str | None
    section: str | None
    homework_rows: list[dict[str, Any]]
    knowledge_chunks: list[dict[str, Any]]


def lookup_student_by_wa(wa_number: str) -> dict[str, Any] | None:
    sql = """
        SELECT s.id AS student_id, s.full_name AS student_name, s.grade, s.section, p.full_name AS parent_name
        FROM students s
        JOIN parents p ON p.id = s.parent_id
        WHERE p.wa_number = %s
        LIMIT 1
    """
    with get_conn() as conn:
        row = conn.execute(sql, (wa_number,)).fetchone()
        return dict(row) if row else None


def fetch_recent_homework(grade: str, section: str, limit: int = 5) -> list[dict[str, Any]]:
    sql = """
        SELECT subject, assigned_on, due_on, details
        FROM homework_logs
        WHERE grade = %s AND section = %s
        ORDER BY assigned_on DESC, created_at DESC
        LIMIT %s
    """
    with get_conn() as conn:
        rows = conn.execute(sql, (grade, section, limit)).fetchall()
        return [dict(r) for r in rows]


def search_knowledge_vector(
    query_embedding: list[float],
    *,
    grade: str | None = None,
    limit: int = 4,
) -> list[dict[str, Any]]:
    vector_literal = "[" + ",".join(f"{x:.6f}" for x in query_embedding) + "]"
    sql = """
        SELECT title, source_type, content, 1 - (embedding <=> %s::vector) AS similarity
        FROM knowledge_chunks
        WHERE embedding IS NOT NULL
          AND (%s::text IS NULL OR grade IS NULL OR grade = %s)
        ORDER BY embedding <=> %s::vector
        LIMIT %s
    """
    with get_conn() as conn:
        rows = conn.execute(sql, (vector_literal, grade, grade, vector_literal, limit)).fetchall()
        return [dict(r) for r in rows]