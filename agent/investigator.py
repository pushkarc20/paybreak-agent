"""Gemini-powered ISO 20022 exception investigator (code decides, model suggests, human approves)."""
from decimal import Decimal
import json
import os
from typing import Optional
from engine.models import BreakResult, VALID_ISO_RETURN_CODES
from engine.reconciler import (
    parse_pacs008,
    parse_camt053,
    parse_pacs004,
    reconcile_case,
)
from engine.policy import POLICY_RULES
from store.approvals import stage_draft, DEFAULT_DB_PATH

DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


def load_and_reconcile(case_path: str) -> tuple[str, BreakResult]:
    with open(case_path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    p8 = parse_pacs008(raw["pacs008_xml"]) if raw.get("pacs008_xml") else None
    c53 = parse_camt053(raw["camt053_xml"]) if raw.get("camt053_xml") else []
    p4 = parse_pacs004(raw["pacs004_xml"]) if raw.get("pacs004_xml") else None
    ref_fx = Decimal(raw["ref_fx_rate"]) if raw.get("ref_fx_rate") else None
    return raw["case_id"], reconcile_case(p8, c53, pacs004=p4, ref_fx_rate=ref_fx)


def build_sanitized_prompt(case_id: str, res: BreakResult) -> str:
    """Build LLM prompt strictly from deterministic BreakResult. Raw RmtInf is NEVER included."""
    policy = POLICY_RULES.get(res.break_type, "Escalate to operations.")
    reason_desc = (
        VALID_ISO_RETURN_CODES.get(res.reason_code, "UNKNOWN_CODE")
        if res.reason_code
        else "N/A"
    )
    msg_type = (
        "camt.056"
        if res.recommended_action == "DRAFT_CAMT_056_RECALL"
        else "camt.110"
    )
    return (
        "You are a bank payments operations assistant. Deterministic code has already "
        "classified this ISO 20022 payment break. Do NOT change the classification, "
        "variance, UETR, or reason code.\n\n"
        f"Case ID: {case_id}\n"
        f"UETR: {res.uetr}\n"
        f"Break Type: {res.break_type}\n"
        f"Variance Amount: {res.variance_amount}\n"
        f"Variance BPS: {res.variance_bps}\n"
        f"ISO Reason Code: {res.reason_code} ({reason_desc})\n"
        f"RmtInf Quarantined: {res.rmt_inf_flagged}\n"
        f"Bank Policy: {policy}\n"
        f"Required Draft Message Type: {msg_type}\n\n"
        "Respond in JSON with exactly two keys: "
        '"narrative" (2-3 concise sentences explaining the break for a human approver) '
        f'and "draft_xml" (a minimal, well-formed ISO 20022 {msg_type} XML referencing UETR {res.uetr}).'
    )


def _fallback_draft(case_id: str, res: BreakResult, msg_type: str) -> dict:
    narrative = (
        f"Deterministic engine classified {case_id} (UETR {res.uetr}) as {res.break_type} "
        f"with variance {res.variance_amount}. Staged {msg_type} draft for human approval."
    )
    draft_xml = (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f"<Document><{msg_type.replace('.', '_')}>"
        f"<CaseId>{case_id}</CaseId>"
        f"<OrgnlUETR>{res.uetr}</OrgnlUETR>"
        f"<BreakType>{res.break_type}</BreakType>"
        f"<Variance>{res.variance_amount}</Variance>"
        f"</{msg_type.replace('.', '_')}></Document>"
    )
    return {"narrative": narrative, "draft_xml": draft_xml}


def investigate_case(
    case_path: str,
    model_name: Optional[str] = None,
    dry_run: bool = False,
    db_path: str = DEFAULT_DB_PATH,
) -> dict:
    case_id, res = load_and_reconcile(case_path)
    if res.recommended_action == "NONE":
        return {"case_id": case_id, "result": res, "draft_id": None, "status": "NO_ACTION_NEEDED"}

    msg_type = (
        "camt.056"
        if res.recommended_action == "DRAFT_CAMT_056_RECALL"
        else "camt.110"
    )
    prompt = build_sanitized_prompt(case_id, res)

    if dry_run or not os.getenv("GEMINI_API_KEY"):
        parsed = _fallback_draft(case_id, res, msg_type)
    else:
        import time
        from google import genai
        from google.genai import errors

        client = genai.Client()
        for attempt in range(1, 6):
            try:
                response = client.models.generate_content(
                    model=model_name or DEFAULT_MODEL,
                    contents=prompt,
                    config={"response_mime_type": "application/json"},
                )
                parsed = json.loads(response.text)
                break
            except errors.APIError as exc:
                if exc.code in (429, 503) and attempt < 5:
                    wait = 2 ** attempt
                    print(f"  [retry {attempt}/4] API {exc.code} on {case_id}, waiting {wait}s...")
                    time.sleep(wait)
                else:
                    raise

    draft_id = stage_draft(
        case_id=case_id,
        uetr=res.uetr,
        break_type=res.break_type,
        variance_amount=str(res.variance_amount),
        message_type=msg_type,
        draft_xml=parsed["draft_xml"],
        narrative=parsed["narrative"],
        rmt_inf_flagged=res.rmt_inf_flagged,
        db_path=db_path,
    )
    return {
        "case_id": case_id,
        "result": res,
        "draft_id": draft_id,
        "message_type": msg_type,
        "narrative": parsed["narrative"],
        "draft_xml": parsed["draft_xml"],
        "status": "PENDING_APPROVAL",
    }
