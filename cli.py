"""CLI for paybreak-agent."""
import argparse
import json
from agent.investigator import investigate_case
from store.approvals import list_drafts, review_draft


def main() -> None:
    parser = argparse.ArgumentParser(description="paybreak-agent CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    inv = sub.add_parser("investigate", help="Reconcile a case and stage a draft")
    inv.add_argument("case_path", help="Path to synthetic case JSON")
    inv.add_argument("--dry-run", action="store_true", help="Skip Gemini API call")

    q = sub.add_parser("queue", help="List staged drafts")
    q.add_argument("--status", default=None, help="Filter by status (e.g., PENDING_APPROVAL)")

    rev = sub.add_parser("review", help="Approve or reject a pending draft")
    rev.add_argument("draft_id", type=int)
    rev.add_argument("decision", choices=["approve", "reject"])
    rev.add_argument("--notes", default="")

    args = parser.parse_args()

    if args.cmd == "investigate":
        out = investigate_case(args.case_path, dry_run=args.dry_run)
        print(f"Case: {out['case_id']} | Break: {out['result'].break_type} | Status: {out['status']}")
        if out.get("draft_id"):
            print(f"Staged Draft ID: {out['draft_id']} ({out['message_type']})")
            print(f"RmtInf Quarantined: {out['result'].rmt_inf_flagged}")
            print(f"Narrative: {out['narrative']}")
    elif args.cmd == "queue":
        drafts = list_drafts(status=args.status)
        print(json.dumps(drafts, indent=2))
    elif args.cmd == "review":
        decision = "APPROVED" if args.decision == "approve" else "REJECTED"
        ok = review_draft(args.draft_id, decision, args.notes)
        print(f"Draft {args.draft_id} -> {decision}" if ok else "Draft not found or already reviewed.")


if __name__ == "__main__":
    main()
