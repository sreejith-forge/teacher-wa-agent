import secrets
from typing import Any

from app.rag.db import get_conn


def _new_approval_id() -> str:
    return f"apr_{secrets.token_hex(3)}"


def get_approval(approval_id: str) -> dict[str, Any] | None:
    sql = """
        SELECT *
        FROM pending_approvals
        WHERE id = %s
    """
    with get_conn() as conn:
        row = conn.execute(sql, (approval_id,)).fetchone()
    return dict(row) if row else None


def create_approval(
    *,
    inbound_msg_id: str,
    parent_wa: str,
    intent: str,
    parent_text: str,
    draft_reply: str,
) -> str:
    approval_id = _new_approval_id()
    sql = """
        INSERT INTO pending_approvals (
            id, inbound_msg_id, parent_wa, intent, parent_text, draft_reply, status
        )
        VALUES (%s, %s, %s, %s, %s, %s, 'pending')
        RETURNING id
    """
    with get_conn() as conn:
        row = conn.execute(
            sql,
            (approval_id, inbound_msg_id, parent_wa, intent, parent_text, draft_reply),
        ).fetchone()
        conn.commit()
    return row["id"]


def resolve_approval(
    approval_id: str,
    *,
    status: str,
    final_reply: str | None = None,
) -> dict[str, Any] | None:
    sql = """
        UPDATE pending_approvals
        SET status = %s,
            final_reply = %s,
            decided_at = now()
        WHERE id = %s AND status = 'pending'
        RETURNING *
    """
    with get_conn() as conn:
        row = conn.execute(sql, (status, final_reply, approval_id)).fetchone()
        conn.commit()
    return dict(row) if row else None