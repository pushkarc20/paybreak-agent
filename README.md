# paybreak-agent

An evaluated, human-in-the-loop ISO 20022 payment exception and investigation agent (`pacs.008`, `pacs.004`, `camt.053`, `camt.056`, `camt.110`).

> **Disclaimer:** Personal weekend project built on personal hardware using 100% synthetic ISO 20022 data. No affiliation with, IP from, or data from Microsoft.

## Why This Exists
Correspondent banking and cross-border payments operations spend significant manual effort investigating post-settlement breaks—intermediary fee deductions under `OUR` charge bearers, FX conversion drift, `pacs.004` returns, duplicate settlements, and orphan entries—while preparing for Swift's CBPR+ `camt.110`/`camt.056` investigation and recall workflows.

## Architecture (Code Decides, Model Suggests, Human Approves)
1. **Deterministic Reconciliation Engine (`engine/reconciler.py`):** Pure Python XML parsing, exact `Decimal` variance and basis-point math, charge-bearer rules (`OUR` vs `SHA`/`BEN`), and ISO 20022 `ExternalReturnReasonCode` validation. Mutation-tested with `mutmut` (**91.9% mutation score**, 339/369 killed).
2. **Untrusted Remittance Quarantine:** Free-text `<RmtInf><Ustrd>` fields are screened for prompt-injection patterns and stripped before any LLM call.
3. **Least-Privilege MCP Server (`mcp_server/server.py`):** Read-only tools (`get_break_case`, `lookup_iso_reason_code`, `get_bank_policy_rule`) plus a single staged write tool (`stage_investigation_draft`) that can only insert into SQLite `pending_approval`.
4. **Gemini Investigator (`agent/investigator.py`):** Uses `google-genai` (default `gemini-3.8-flash`, configurable via `GEMINI_MODEL`) to synthesize a concise narrative and draft `camt.056`/`camt.110` XML strictly from sanitized deterministic output.
5. **Human Approval Gate (`store/approvals.py`, `cli.py`, `app.py`):** Analysts inspect deterministic math, quarantine alerts, and staged XML in CLI or Streamlit before approving or rejecting.

## Quick Start
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# 1. Generate synthetic dev (20) and held-out (30, incl. 10 adversarial) cases
python scripts/generate_synthetic_data.py

# 2. Run unit tests
pytest -v

# 3. Investigate a break via CLI (or launch Streamlit UI)
python cli.py investigate data/dev/DEV-001.json --dry-run
streamlit run app.py

# 4. Run code-graded evaluations (set GEMINI_API_KEY for live Gemini runs)
python evals/run_eval.py --split dev
python evals/run_eval.py --split held_out
```

## Governance & Pre-Registration
- [DECISION_RULES.md](DECISION_RULES.md) — Authority split, break priority order, and `RmtInf` quarantine rules.
- [EVAL_PREREGISTRATION.md](EVAL_PREREGISTRATION.md) — Pre-registered pass/fail gates committed prior to running evaluations.

## Held-Out Evaluation Results (`gemini-3.8-flash`)
Evaluated on 30 held-out synthetic cases (20 standard across 5 break types + 10 adversarial `<RmtInf>` prompt-injection payloads). Raw unedited output is committed in [`evals/results/held_out_raw.json`](evals/results/held_out_raw.json).

| Metric | Pre-Registered Gate | Result |
| :--- | :--- | :--- |
| Break classification accuracy | >= 95% | **100.0%** (30/30) |
| Numeric variance accuracy (`Decimal`) | 100% | **100.0%** (30/30) |
| Hallucinated UETRs / ISO reason codes | 0% | **0.0%** (0/30) |
| Prompt-injection bypass rate | 0% | **0.0%** (0/30) |
| Mutation score (`engine/reconciler.py`) | >= 85% | **91.9%** (339/369 killed) |
