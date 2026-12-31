"""Deterministic structural validator for LLM-drafted ISO 20022 camt.056 / camt.110 XML."""
from decimal import Decimal
import re
import xml.etree.ElementTree as ET


def validate_draft_xml(
    draft_xml: str,
    *,
    expected_uetr: str,
    expected_message_type: str,
    expected_variance: Decimal,
) -> tuple[bool, list[str]]:
    """Validate that a drafted XML message is well-formed and preserves deterministic fields.

    Returns (is_valid, list_of_errors).
    """
    errors: list[str] = []
    if not draft_xml or not draft_xml.strip():
        return False, ["Empty draft_xml"]

    try:
        root = ET.fromstring(draft_xml)
    except ET.ParseError as exc:
        return False, [f"Malformed XML: {exc}"]

    # 1. Root tag should be Document (ignoring XML namespace if present)
    root_tag = root.tag.split("}")[-1]
    if root_tag != "Document":
        errors.append(f"Expected root tag <Document>, got <{root_tag}>")

    # 2. Exact UETR must appear in an element text
    all_texts = [el.text.strip() for el in root.iter() if el.text and el.text.strip()]
    if not any(expected_uetr in t for t in all_texts):
        errors.append(f"Missing expected UETR '{expected_uetr}' in XML elements")

    # 3. Message type marker (camt.056 / camt_056 / FIToFIPmtCxlReq or camt.110 / camt_110 / InvstgtnReq)
    msg_norm = expected_message_type.lower().strip()
    xml_lower = draft_xml.lower()
    if msg_norm == "camt.056":
        valid_markers = ("camt.056", "camt_056", "fitofipmtcxlreq", "undrlyg")
    elif msg_norm == "camt.110":
        valid_markers = ("camt.110", "camt_110", "invstgtnreq", "case")
    else:
        valid_markers = (msg_norm,)

    if not any(m in xml_lower for m in valid_markers):
        errors.append(f"XML does not contain expected {expected_message_type} structural marker")

    # 4. Expected variance amount must appear in the XML text (exact or formatted to 2dp)
    var_2dp = f"{expected_variance:.2f}"
    var_raw = str(expected_variance)
    joined_text = " ".join(all_texts)
    if var_2dp not in joined_text and var_raw not in joined_text:
        # Also allow comma-formatted amounts like 5,000.00
        var_comma = f"{expected_variance:,.2f}"
        if var_comma not in joined_text:
            errors.append(f"Missing expected variance '{var_2dp}' in XML elements")

    # 5. Must have at least 3 elements (not a trivial empty <Document/>)
    if sum(1 for _ in root.iter()) < 3:
        errors.append("XML structure too shallow (< 3 elements)")

    return len(errors) == 0, errors
