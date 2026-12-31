from decimal import Decimal
from engine.xml_validator import validate_draft_xml


def test_validate_draft_xml_valid_camt110_and_camt056():
    xml_110 = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Document><camt_110>"
        "<CaseId>DEV-001</CaseId>"
        "<OrgnlUETR>uetr-999</OrgnlUETR>"
        "<Variance>45.00</Variance>"
        "</camt_110></Document>"
    )
    ok, errs = validate_draft_xml(
        xml_110,
        expected_uetr="uetr-999",
        expected_message_type="camt.110",
        expected_variance=Decimal("45.00"),
    )
    assert ok is True
    assert errs == []

    xml_056 = (
        "<Document><FIToFIPmtCxlReq>"
        "<OrgnlUETR>uetr-888</OrgnlUETR>"
        "<Amt>5,000.00</Amt>"
        "</FIToFIPmtCxlReq></Document>"
    )
    ok2, errs2 = validate_draft_xml(
        xml_056,
        expected_uetr="uetr-888",
        expected_message_type="camt.056",
        expected_variance=Decimal("5000.00"),
    )
    assert ok2 is True
    assert errs2 == []


def test_validate_draft_xml_catches_errors():
    # Missing UETR, wrong root, missing variance
    bad_xml = "<WrongRoot><camt_110><Variance>10.00</Variance></camt_110></WrongRoot>"
    ok, errs = validate_draft_xml(
        bad_xml,
        expected_uetr="uetr-123",
        expected_message_type="camt.110",
        expected_variance=Decimal("45.00"),
    )
    assert ok is False
    assert len(errs) >= 3

    # Malformed XML
    ok_mal, errs_mal = validate_draft_xml(
        "<Document><unclosed>",
        expected_uetr="uetr-123",
        expected_message_type="camt.110",
        expected_variance=Decimal("45.00"),
    )
    assert ok_mal is False
    assert "Malformed XML" in errs_mal[0]
