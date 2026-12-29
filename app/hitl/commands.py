import re
from dataclasses import dataclass
from typing import Literal

ActionType = Literal["approve", "edit", "reject"]

_CMD_RE = re.compile(
    r"^\s*(APPROVE|EDIT|REJECT)\s+(apr_[0-9a-fA-F]+)(?:\s+([\s\S]+))?\s*$",
    re.IGNORECASE,
)


@dataclass
class ApprovalCommand:
    action: ActionType
    approval_id: str
    edited_text: str | None = None


def parse_approval_command(text: str | None) -> ApprovalCommand | None:
    if not text:
        return None
    match = _CMD_RE.match(text)
    if not match:
        return None

    action = match.group(1).lower()
    approval_id = match.group(2).lower()
    edited_text = (match.group(3) or "").strip() or None

    if action == "edit" and not edited_text:
        return None

    return ApprovalCommand(
        action=action,  # type: ignore[arg-type]
        approval_id=approval_id,
        edited_text=edited_text,
    )