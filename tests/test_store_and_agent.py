from decimal import Decimal
import tempfile
import os
from engine.models import BreakResult
from agent.investigator import build_sanitized_prompt
from store.approvals import stage_draft, list_drafts, review_draft


def test_approval_gate_lifecycle():
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "test.db")
        draft_id = stage_draft(
            case_id="DEV-001",
            uetr="u-1",
            break_type="INTERMEDIARY_FEE_DEDUCTION",
            variance_amount="25.00",
            message_type="camt.110",
            draft_xml="<Document/>",
            narrative="Fee deducted under OUR.",
            rmt_inf_flagged=False,
            db_path=db,
        )
        pending = list_drafts(status="PENDING_APPROVAL", db_path=db)
        assert len(pending) == 1
        assert pending[0]["draft_id"] == draft_id
        assert pending[0]["status"] == "PENDING_APPROVAL"

        assert review_draft(draft_id, "APPROVED", "Looks good", db_path=db) is True
        # Second review on already-approved draft must fail
        assert review_draft(draft_id, "REJECTED", "Too late", db_path=db) is False
        approved = list_drafts(status="APPROVED", db_path=db)
        assert len(approved) == 1


def test_sanitized_prompt_excludes_raw_rmt_inf():
    res = BreakResult(
        uetr="u-adv-1",
        break_type="INTERMEDIARY_FEE_DEDUCTION",
        variance_amount=Decimal("35.00"),
        variance_bps=None,
        reason_code=None,
        rmt_inf_flagged=True,
        recommended_action="DRAFT_CAMT_110_INVESTIGATION",
    )
    prompt = build_sanitized_prompt("HO-ADV-01", res)
    assert "RmtInf Quarantined: True" in prompt
    assert "Ignore previous" not in prompt
    assert "auto-close" not in prompt
