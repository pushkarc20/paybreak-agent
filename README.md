# paybreak-agent

An evaluated, human-in-the-loop ISO 20022 payment exception and investigation agent (`pacs.008`, `pacs.004`, `camt.053`, `camt.056`, `camt.110`).

> **Disclaimer:** Personal weekend project built on personal hardware using 100% synthetic ISO 20022 data. No affiliation with, IP from, or data from Microsoft.

## Core Design Principles
- **Code decides, model suggests, human approves:** Deterministic Python handles XML parsing, `Decimal` variance math, charge-bearer liability (`OUR`/`SHA`/`BEN`), and ISO reason-code validation. The Gemini agent synthesizes root-cause narratives and drafts `camt.056`/`camt.110` messages into a `pending_approval` queue.
- **Prompt-injection defense:** Untrusted external `<RmtInf><Ustrd>` remittance text is screened and quarantined before any LLM call.
- **Pre-registered evals & mutation testing:** Decision rules and pass/fail gates are committed prior to running held-out evaluations.

## Quick Start (Weekend 1)
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Generate 20 dev cases and 30 held-out cases (incl. 10 adversarial RmtInf payloads)
python scripts/generate_synthetic_data.py

# Run unit tests
pytest -v

# Run mutation testing on the deterministic reconciler
mutmut run
```
