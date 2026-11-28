"""Keep the independently consented real-case branch distinct from synthetic completion."""
from pathlib import Path
from src.study_io import load
ROOT=Path(__file__).resolve().parents[1]
def status():
    checklist=ROOT/'artifacts/paper/v4/real_case_followup.md'
    confirmed=ROOT/'artifacts/local/real_private/confirmed_case_receipt.json'
    if confirmed.exists():
        v=load(confirmed)
        if v.get('paper_use_explicitly_authorized') and v.get('verified_claim_count',0)>0 and v.get('verified_evidence_receipt'):
            return dict(status='AUTHORIZED_CASE_VERIFIED',checklist=str(checklist.relative_to(ROOT)))
    return dict(status='AWAITING_PERSONAL_VERIFICATION',verified_formal_people=0,
                next='Complete the existing single consent and fact checklist after synthetic work; any authorized verified case remains descriptive.',
                checklist=str(checklist.relative_to(ROOT)))
