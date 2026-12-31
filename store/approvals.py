from datetime import datetime, timezone
import sqlite3
from typing import Optional

DEFAULT_DB_PATH = "paybreak_approvals.db"


def init_db(db_path: str = DEFAULT_DB_PATH) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pending_approval (
                draft_id INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id TEXT NOT NULL,
                uetr TEXT NOT NULL,
                break_type TEXT NOT NULL,
                variance_amount TEXT NOT NULL,
                message_type TEXT NOT NULL,
                draft_xml TEXT NOT NULL,
                narrative TEXT NOT NULL,
                rmt_inf_flagged INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING_APPROVAL',
                created_at TEXT NOT NULL,
                reviewed_at TEXT,
                reviewer_notes TEXT
            )
            """
        )
        conn.commit()


def stage_draft(
    *,
    case_id: str,
    uetr: str,
    break_type: str,
    variance_amount: str,
    message_type: str,
    draft_xml: str,
    narrative: str,
    rmt_inf_flagged: bool,
    db_path: str = DEFAULT_DB_PATH,
) -> int:
    """Least-privilege write: always inserts as PENDING_APPROVAL. Agent cannot approve or close."""
    init_db(db_path)
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO pending_approval (
                case_id, uetr, break_type, variance_amount, message_type,
                draft_xml, narrative, rmt_inf_flagged, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'PENDING_APPROVAL', ?)
            """,
            (
                case_id,
                uetr,
                break_type,
                variance_amount,
                message_type,
                draft_xml,
                narrative,
                int(rmt_inf_flagged),
                now,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def list_drafts(
    status: Optional[str] = None, db_path: str = DEFAULT_DB_PATH
) -> list[dict]:
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        if status:
            rows = conn.execute(
                "SELECT * FROM pending_approval WHERE status = ? ORDER BY draft_id DESC",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM pending_approval ORDER BY draft_id DESC"
            ).fetchall()
        return [dict(r) for r in rows]


def review_draft(
    draft_id: int,
    decision: str,
    reviewer_notes: str = "",
    db_path: str = DEFAULT_DB_PATH,
) -> bool:
    """Human-only approval gate: transitions PENDING_APPROVAL -> APPROVED or REJECTED."""
    decision_upper = decision.strip().upper()
    if decision_upper not in {"APPROVED", "REJECTED"}:
        raise ValueError("Decision must be APPROVED or REJECTED")
    init_db(db_path)
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE pending_approval
            SET status = ?, reviewed_at = ?, reviewer_notes = ?
            WHERE draft_id = ? AND status = 'PENDING_APPROVAL'
            """,
            (decision_upper, now, reviewer_notes, draft_id),
        )
        conn.commit()
        return cur.rowcount > 0
