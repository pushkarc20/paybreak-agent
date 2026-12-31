POLICY_RULES: dict[str, str] = {
    "DUPLICATE_SETTLEMENT": "Draft camt.056 recall for duplicate settled amount; require human approval.",
    "PAYMENT_RETURN": "Verify ISO 20022 ExternalReturnReasonCode and draft camt.110 investigation.",
    "INVALID_REASON_CODE": "Escalate unknown return reason code via camt.110 investigation.",
    "UNMATCHED_ORPHAN": "Draft camt.110 trace request for missing settlement or payment leg.",
    "INTERMEDIARY_FEE_DEDUCTION": "Under OUR charge bearer (or SHA/BEN > 50.00), draft camt.110 fee-reclaim investigation.",
    "FX_CONVERSION_DRIFT": "Implied FX rate deviates > 25 bps from reference rate; draft camt.110 FX inquiry.",
    "WITHIN_POLICY_FEE": "Within SHA/BEN 50.00 tolerance. No external message required.",
    "MATCHED": "Settled within policy. No action required.",
}
