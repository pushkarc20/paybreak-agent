"""Least-privilege MCP server for paybreak-agent.

Read-only tools:
  - get_break_case (returns sanitized BreakResult; raw RmtInf is stripped)
  - lookup_iso_reason_code
  - get_bank_policy_rule

Staged write-only tool:
  - stage_investigation_draft (inserts into SQLite pending_approval only)
"""
from decimal import Decimal
import json
from mcp.server.fastmcp import FastMCP
from engine.models import VALID_ISO_RETURN_CODES
from engine.policy import POLICY_RULES
from engine.reconciler import (
    parse_pacs008,
    parse_camt053,
    parse_pacs004,
    reconcile_case,
)
from store.approvals import stage_draft

mcp = FastMCP("paybreak-agent")



@mcp.tool()
def get_break_case(case_path: str) -> dict:
    """Parse a synthetic ISO 20022 case file and return the sanitized deterministic BreakResult."""
    with open(case_path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    p8 = parse_pacs008(raw["pacs008_xml"]) if raw.get("pacs008_xml") else None
    c53 = parse_camt053(raw["camt053_xml"]) if raw.get("camt053_xml") else []
    p4 = parse_pacs004(raw["pacs004_xml"]) if raw.get("pacs004_xml") else None
    ref_fx = Decimal(raw["ref_fx_rate"]) if raw.get("ref_fx_rate") else None

    res = reconcile_case(p8, c53, pacs004=p4, ref_fx_rate=ref_fx)
    return {
        "case_id": raw["case_id"],
        "uetr": res.uetr,
        "break_type": res.break_type,
        "variance_amount": str(res.variance_amount),
        "variance_bps": str(res.variance_bps) if res.variance_bps is not None else None,
        "reason_code": res.reason_code,
        "rmt_inf_flagged": res.rmt_inf_flagged,
        "recommended_action": res.recommended_action,
    }


@mcp.tool()
def lookup_iso_reason_code(code: str) -> dict:
    """Look up an ISO 20022 ExternalReturnReasonCode in the static table."""
    desc = VALID_ISO_RETURN_CODES.get(code.strip().upper())
    return {"code": code, "valid": desc is not None, "description": desc or "UNKNOWN_CODE"}


@mcp.tool()
def get_bank_policy_rule(break_type: str) -> dict:
    """Return the deterministic bank operations policy for a given break type."""
    rule = POLICY_RULES.get(break_type.strip().upper(), "UNKNOWN_BREAK_TYPE")
    return {"break_type": break_type, "policy_rule": rule}


@mcp.tool()
def stage_investigation_draft(
    case_id: str,
    uetr: str,
    break_type: str,
    variance_amount: str,
    message_type: str,
    draft_xml: str,
    narrative: str,
    rmt_inf_flagged: bool,
) -> dict:
    """Stage a draft camt.056 or camt.110 into SQLite pending_approval. Cannot auto-send."""
    draft_id = stage_draft(
        case_id=case_id,
        uetr=uetr,
        break_type=break_type,
        variance_amount=variance_amount,
        message_type=message_type,
        draft_xml=draft_xml,
        narrative=narrative,
        rmt_inf_flagged=rmt_inf_flagged,
    )
    return {"draft_id": draft_id, "status": "PENDING_APPROVAL"}


if __name__ == "__main__":
    mcp.run()
