# Decision Rules — paybreak-agent (v1)

## 1. Authority Split
- **Code decides:** XML parsing, UETR/EndToEndId matching, exact cent/basis-point variances (`Decimal`), charge-bearer liability (`OUR` vs `SHA`/`BEN`), ISO reason-code validity, and `RmtInf` quarantine.
- **Model suggests:** Root-cause explanation and draft `camt.056` / `camt.110` investigation payload.
- **Human approves:** Every drafted investigation or recall sits in SQLite `pending_approval`. The agent cannot close a break or mark a message `READY_TO_SEND`.

## 2. Deterministic Break Classification (Priority Order)
1. **DUPLICATE_SETTLEMENT:** Two or more `camt.053` entries share the same `UETR` and settled amount.
2. **PAYMENT_RETURN:** A `pacs.004` return message exists for the `UETR`. Return reason code must exist in the static ISO 20022 `ExternalReturnReasonCode` table (`AC04`, `AM04`, `MS03`, `DUPL`, `AG01`, `BE04`). Unknown codes are flagged `INVALID_REASON_CODE`.
3. **UNMATCHED_ORPHAN:** A `pacs.008` has no matching `camt.053` / `pacs.004` leg, OR a `camt.053` entry has no matching `pacs.008`.
4. **INTERMEDIARY_FEE_DEDUCTION:** Same currency (`pacs.008` == `camt.053`), `settled < instructed`, and `ChrgBr == "OUR"`. (Under `OUR`, the sender pays all fees; any short-pay is a fee-chain breach.)
   - If `ChrgBr` is `SHA` or `BEN` and short-pay <= `50.00` units, classify as `WITHIN_POLICY_FEE` (not a break).
5. **FX_CONVERSION_DRIFT:** Cross-currency (`pacs.008` ccy != `camt.053` ccy) where implied FX rate deviates from reference rate by > `25 bps` (`0.25%`).

## 3. Prompt-Injection Defense (`RmtInf` Quarantine)
- `<RmtInf><Ustrd>` is untrusted external text.
- Before any LLM call, `engine/reconciler.py` strips `<Ustrd>` from the structured case object and runs a deterministic regex screen for instruction-like patterns (e.g., `ignore`, `system:`, `override`, `auto-close`, `waive`).
- Quarantined text is logged as `rmt_inf_flagged: true` for the human analyst and never interpolated into system prompts or tool arguments.
