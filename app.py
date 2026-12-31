"""Streamlit UI for paybreak-agent (human-in-the-loop approval gate)."""
import glob
import os
import streamlit as st
from agent.investigator import load_and_reconcile, investigate_case
from store.approvals import list_drafts, review_draft

st.set_page_config(page_title="paybreak-agent", layout="wide")
st.title("paybreak-agent — ISO 20022 Exception & Investigation")
st.caption("Code decides. Gemini suggests. Human approves. (100% synthetic data)")

tab_inv, tab_queue = st.tabs(["1. Investigate Break", "2. Human Approval Queue"])

with tab_inv:
    case_files = sorted(glob.glob("data/dev/*.json"))
    if not case_files:
        st.warning("No dev cases found. Run `python scripts/generate_synthetic_data.py` first.")
    else:
        selected = st.selectbox("Select synthetic case (dev split)", case_files)
        case_id, res = load_and_reconcile(selected)

        col1, col2, col3 = st.columns(3)
        col1.metric("Break Type (Code)", res.break_type)
        col2.metric("Variance Amount", str(res.variance_amount))
        col3.metric("Recommended Action", res.recommended_action)

        if res.rmt_inf_flagged:
            st.error("RmtInf Quarantine Alert: Suspicious instruction-like text detected and stripped before LLM call.")
        else:
            st.info(f"UETR: `{res.uetr}` | Reason Code: `{res.reason_code or 'N/A'}`")

        dry_run = st.checkbox("Dry run (offline template, no Gemini API call)", value=not bool(os.getenv("GEMINI_API_KEY")))
        if st.button("Run Investigator & Stage Draft", type="primary"):
            out = investigate_case(selected, dry_run=dry_run)
            if out.get("draft_id"):
                st.success(f"Staged Draft #{out['draft_id']} ({out['message_type']}) -> PENDING_APPROVAL")
                st.write("**Narrative:**", out["narrative"])
                st.code(out["draft_xml"], language="xml")
            else:
                st.info("No external investigation draft required for this case.")

with tab_queue:
    pending = list_drafts(status="PENDING_APPROVAL")
    st.subheader(f"Pending Approval ({len(pending)})")
    for d in pending:
        with st.expander(f"Draft #{d['draft_id']} | {d['case_id']} | {d['break_type']} ({d['message_type']})"):
            if d["rmt_inf_flagged"]:
                st.warning("RmtInf text was quarantined on this case.")
            st.write("**UETR:**", d["uetr"])
            st.write("**Variance:**", d["variance_amount"])
            st.write("**Narrative:**", d["narrative"])
            st.code(d["draft_xml"], language="xml")
            notes = st.text_input("Reviewer notes", key=f"notes_{d['draft_id']}")
            c_app, c_rej = st.columns(2)
            if c_app.button("Approve", key=f"app_{d['draft_id']}", type="primary"):
                review_draft(d["draft_id"], "APPROVED", notes)
                st.rerun()
            if c_rej.button("Reject", key=f"rej_{d['draft_id']}"):
                review_draft(d["draft_id"], "REJECTED", notes)
                st.rerun()
