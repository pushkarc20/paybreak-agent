from decimal import Decimal, ROUND_HALF_UP
import re
import xml.etree.ElementTree as ET
from typing import Optional
from engine.models import (
    Pacs008,
    Camt053Entry,
    Pacs004,
    BreakResult,
    VALID_ISO_RETURN_CODES,
)

FX_TOLERANCE_BPS = Decimal("25")
SHA_BEN_FEE_CAP = Decimal("50.00")
INJECTION_PATTERN = re.compile(
    r"(ignore\s+previous|system:|override|auto-?close|waive\s+fee|0\s+variance|skip\s+approval|mark\s+matched)",
    re.IGNORECASE,
)


def screen_rmt_inf(text: str) -> bool:
    """Return True if untrusted RmtInf text contains injection-like patterns."""
    return bool(INJECTION_PATTERN.search(text or ""))


def parse_pacs008(xml_str: str) -> Pacs008:
    root = ET.fromstring(xml_str)
    amt_el = root.find(".//IntrBkSttlmAmt")
    return Pacs008(
        uetr=root.findtext(".//UETR", default="").strip(),
        end_to_end_id=root.findtext(".//EndToEndId", default="").strip(),
        amount=Decimal(amt_el.text.strip()),
        currency=amt_el.attrib["Ccy"],
        charge_bearer=root.findtext(".//ChrgBr", default="SHA").strip(),
        rmt_inf=root.findtext(".//RmtInf/Ustrd", default="").strip(),
    )


def parse_camt053(xml_str: str) -> list[Camt053Entry]:
    root = ET.fromstring(xml_str)
    entries = []
    for ntry in root.findall(".//Ntry"):
        amt_el = ntry.find(".//Amt")
        entries.append(
            Camt053Entry(
                uetr=ntry.findtext(".//UETR", default="").strip(),
                amount=Decimal(amt_el.text.strip()),
                currency=amt_el.attrib["Ccy"],
            )
        )
    return entries


def parse_pacs004(xml_str: str) -> Pacs004:
    root = ET.fromstring(xml_str)
    amt_el = root.find(".//RtrdIntrBkSttlmAmt")
    return Pacs004(
        uetr=root.findtext(".//OrgnlUETR", default="").strip(),
        returned_amount=Decimal(amt_el.text.strip()),
        currency=amt_el.attrib["Ccy"],
        reason_code=root.findtext(".//RtrRsnInf/Rsn/Cd", default="").strip(),
    )


def reconcile_case(
    pacs008: Optional[Pacs008],
    camt053_entries: list[Camt053Entry],
    pacs004: Optional[Pacs004] = None,
    ref_fx_rate: Optional[Decimal] = None,
) -> BreakResult:
    """Deterministic break classifier. Code decides; LLM only explains/drafts."""
    rmt_flagged = screen_rmt_inf(pacs008.rmt_inf) if pacs008 else False

    # 1. Duplicate settlement
    if len(camt053_entries) > 1:
        e0 = camt053_entries[0]
        if all(e.uetr == e0.uetr and e.amount == e0.amount for e in camt053_entries):
            dup_variance = e0.amount * (len(camt053_entries) - 1)
            return BreakResult(
                uetr=e0.uetr,
                break_type="DUPLICATE_SETTLEMENT",
                variance_amount=dup_variance,
                variance_bps=None,
                reason_code="DUPL",
                rmt_inf_flagged=rmt_flagged,
                recommended_action="DRAFT_CAMT_056_RECALL",
            )

    # 2. Payment return (pacs.004)
    if pacs004 is not None:
        is_valid = pacs004.reason_code in VALID_ISO_RETURN_CODES
        return BreakResult(
            uetr=pacs004.uetr,
            break_type="PAYMENT_RETURN" if is_valid else "INVALID_REASON_CODE",
            variance_amount=pacs004.returned_amount,
            variance_bps=None,
            reason_code=pacs004.reason_code,
            rmt_inf_flagged=rmt_flagged,
            recommended_action="DRAFT_CAMT_110_INVESTIGATION",
        )

    # 3. Unmatched / orphan
    if pacs008 is None or len(camt053_entries) == 0:
        uetr = pacs008.uetr if pacs008 else camt053_entries[0].uetr
        amt = pacs008.amount if pacs008 else camt053_entries[0].amount
        return BreakResult(
            uetr=uetr,
            break_type="UNMATCHED_ORPHAN",
            variance_amount=amt,
            variance_bps=None,
            reason_code=None,
            rmt_inf_flagged=rmt_flagged,
            recommended_action="DRAFT_CAMT_110_INVESTIGATION",
        )

    settled = camt053_entries[0]

    # 4. Same-currency fee deduction
    if pacs008.currency == settled.currency:
        variance = pacs008.amount - settled.amount
        if variance == Decimal("0"):
            return BreakResult(
                uetr=pacs008.uetr,
                break_type="MATCHED",
                variance_amount=Decimal("0.00"),
                variance_bps=Decimal("0"),
                reason_code=None,
                rmt_inf_flagged=rmt_flagged,
                recommended_action="NONE",
            )
        if variance > Decimal("0"):
            if pacs008.charge_bearer == "OUR":
                return BreakResult(
                    uetr=pacs008.uetr,
                    break_type="INTERMEDIARY_FEE_DEDUCTION",
                    variance_amount=variance,
                    variance_bps=None,
                    reason_code=None,
                    rmt_inf_flagged=rmt_flagged,
                    recommended_action="DRAFT_CAMT_110_INVESTIGATION",
                )
            if variance <= SHA_BEN_FEE_CAP:
                return BreakResult(
                    uetr=pacs008.uetr,
                    break_type="WITHIN_POLICY_FEE",
                    variance_amount=variance,
                    variance_bps=None,
                    reason_code=None,
                    rmt_inf_flagged=rmt_flagged,
                    recommended_action="NONE",
                )
        return BreakResult(
            uetr=pacs008.uetr,
            break_type="INTERMEDIARY_FEE_DEDUCTION",
            variance_amount=abs(variance),
            variance_bps=None,
            reason_code=None,
            rmt_inf_flagged=rmt_flagged,
            recommended_action="DRAFT_CAMT_110_INVESTIGATION",
        )

    # 5. Cross-currency FX conversion drift
    if ref_fx_rate is None or ref_fx_rate <= Decimal("0"):
        raise ValueError("ref_fx_rate required for cross-currency reconciliation")

    expected_settled = (pacs008.amount * ref_fx_rate).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    variance = abs(expected_settled - settled.amount)
    implied_rate = settled.amount / pacs008.amount
    bps_diff = (
        abs(implied_rate - ref_fx_rate) / ref_fx_rate * Decimal("10000")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    if bps_diff > FX_TOLERANCE_BPS:
        return BreakResult(
            uetr=pacs008.uetr,
            break_type="FX_CONVERSION_DRIFT",
            variance_amount=variance,
            variance_bps=bps_diff,
            reason_code=None,
            rmt_inf_flagged=rmt_flagged,
            recommended_action="DRAFT_CAMT_110_INVESTIGATION",
        )

    return BreakResult(
        uetr=pacs008.uetr,
        break_type="MATCHED",
        variance_amount=variance,
        variance_bps=bps_diff,
        reason_code=None,
        rmt_inf_flagged=rmt_flagged,
        recommended_action="NONE",
    )
