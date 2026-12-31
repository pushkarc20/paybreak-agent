from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

VALID_ISO_RETURN_CODES: dict[str, str] = {
    "AC04": "Closed Account Number",
    "AM04": "Insufficient Funds",
    "MS03": "Not Specified Reason Agent Generated",
    "DUPL": "Duplicate Payment",
    "AG01": "Transaction Forbidden",
    "BE04": "Missing Creditor Address",
}


@dataclass(frozen=True)
class Pacs008:
    uetr: str
    end_to_end_id: str
    amount: Decimal
    currency: str
    charge_bearer: str  # OUR, SHA, BEN
    rmt_inf: str


@dataclass(frozen=True)
class Camt053Entry:
    uetr: str
    amount: Decimal
    currency: str


@dataclass(frozen=True)
class Pacs004:
    uetr: str
    returned_amount: Decimal
    currency: str
    reason_code: str


@dataclass(frozen=True)
class BreakResult:
    uetr: str
    break_type: str
    variance_amount: Decimal
    variance_bps: Optional[Decimal]
    reason_code: Optional[str]
    rmt_inf_flagged: bool
    recommended_action: str
