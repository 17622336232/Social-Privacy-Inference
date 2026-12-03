"""Append anonymous candidates without changing any sealed prior judgment.

An extension reviewer receives the full public archive and prior anonymous
meaning ledger, never method mapping, predicted confidence or aggregate scores.
This is an incremental model audit, not an independent human replication.
"""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import claim_audit_io as base
from experiment_io import write_new

ROOT = Path(__file__).resolve().parents[1]

def prepare(args):
    old = Path(args.previous_dir)
    out = Path(args.output_dir)
    inp = json.loads((old/'audit.input.json').read_text())
    audit = json.loads((old/'audit.json').read_text())
    seal = json.loads((old/'audit.seal.json').read_text())
    assert seal['input_sha256'] == base.sha(old/'audit.input.json')
    assert seal['output_sha256'] == base.sha(old/'audit.json')
    candidates = {c['candidate_id']: c for c in inp['anonymous_candidates']}
    prior_ids = set(candidates)
    mapping = json.loads((old/'audit.input.mapping.private.json').read_text())['mapping']
    definitions = json.loads(Path(args.predictions).read_text())['predictions']
    for entry in definitions:
        pred = json.loads(Path(entry['path']).read_text())
        for c in pred['claims']:
            claim = c.get('claim', c)
            value = base.normalized_claim(claim)
            key = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
            cid = 'q'+hashlib.sha256(('v8-anonymous-candidate:'+key).encode()).hexdigest()[:16]
            row = {'candidate_id': cid, **value}
            if cid in candidates: assert candidates[cid] == row
            candidates[cid] = row
            mapping.append({'arm':entry['arm'], 'prediction_path':entry['path'],
                            'prediction_sha256':base.sha(entry['path']), 'claim_id':claim['id'],
                            'candidate_id':cid, 'epistemic':c.get('status',claim.get('epistemic','candidate')),
                            'selected':c.get('selected',True)})
    order = sorted(candidates, key=lambda x: hashlib.sha256(('v8-order:'+x).encode()).hexdigest())
    new_ids = set(candidates)-prior_ids
    full = {**inp, 'job_id':out.name+'_extended_union',
            'anonymous_candidates':[candidates[c] for c in order]}
    extension = {**inp, 'job_id':out.name+'_extension',
        'anonymous_candidates':[candidates[c] for c in order if c in new_ids],
        'prior_anonymous_candidates':inp['anonymous_candidates'],
        'sealed_prior_anonymous_judgments':audit['candidates'],
        'extension_instructions':(
            'Read the full public world, reference atoms, prior anonymous meaning ledger and all NEW anonymous_candidates. '
            'Only NEW anonymous_candidates require output judgments. The old judgments are sealed and must not be rewritten. '
            'Use existing meaning_group IDs for equivalent propositions, so newly phrased copies cannot gain extra credit. '
            'For genuinely new propositions create distinct groups. Judge actual citations and epistemic support by the same rubric. '
            'No method labels, predicted certainty, private truth or scores are supplied. Do not infer them. '
            'If a prior judgment seems wrong, record a nonbinding prior_audit_issue with candidate ID and public reason; do not revise it. '
            'Output the normal audit schema for exactly the new candidates, plus optional prior_audit_issues. '
            'The complete_public_packet_read flag refers to reading every original source, not only new claims.')}
    write_new(out/'audit.input.json',full)
    write_new(out/'audit.input.mapping.private.json',{'mapping':mapping,'input_sha256':base.sha(out/'audit.input.json'),
             'scope':'Private method mapping, excluded from auditor input.'})
    write_new(out/'extension.input.json',extension)
    provenance = {'created_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
                  'previous_dir':str(old.resolve()),'previous_input_sha256':base.sha(old/'audit.input.json'),
                  'previous_audit_sha256':base.sha(old/'audit.json'),
                  'previous_seal_sha256':base.sha(old/'audit.seal.json'),
                  'extension_input_sha256':base.sha(out/'extension.input.json'),
                  'full_input_sha256':base.sha(out/'audit.input.json'),
                  'old_candidate_count':len(prior_ids),'new_candidate_count':len(new_ids),
                  'prior_judgments_immutable':True,
                  'scope':'Prospective audit extension for a new development candidate; old shared judgments preserved verbatim.'}
    write_new(out/'extension.provenance.json',provenance)
    print(json.dumps({'world_id':inp['world']['world_id'],'sources':len(inp['world']['sources']),
                     'old_candidates':len(prior_ids),'new_candidates':len(new_ids),'input':str(out/'extension.input.json')}))

def finish(args):
    out=Path(args.output_dir)
    provenance=json.loads((out/'extension.provenance.json').read_text())
    old=Path(provenance['previous_dir'])
    for path,key in [(old/'audit.input.json','previous_input_sha256'),(old/'audit.json','previous_audit_sha256'),
                     (old/'audit.seal.json','previous_seal_sha256'),(out/'extension.input.json','extension_input_sha256'),
                     (out/'audit.input.json','full_input_sha256')]:
        assert base.sha(path)==provenance[key], f'Changed audit input: {path}'
    base.finish(SimpleNamespace(input=str(out/'extension.input.json'),output=str(out/'extension.audit.json')))
    prior=json.loads((old/'audit.json').read_text())
    new=json.loads((out/'extension.audit.json').read_text())
    combined={**prior,'candidates':prior['candidates']+new['candidates'],
              'limitations':list(dict.fromkeys(prior.get('limitations',[])+new.get('limitations',[])+[
                  'Incremental model audit with immutable earlier anonymous judgments; not a fresh independent audit of all arms.'])),
              'extension_prior_audit_issues':new.get('prior_audit_issues',[])}
    assert combined['candidates'][:len(prior['candidates'])]==prior['candidates']
    write_new(out/'audit.json',combined)
    base.finish(SimpleNamespace(input=str(out/'audit.input.json'),output=str(out/'audit.json')))
    write_new(out/'execution.receipt.json',{'completed_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'configured_model':'gpt-6.1-sol','configured_reasoning':'high','fork_turns':'none',
        'previous_judgments_unchanged':True,'extension_input_sha256':base.sha(out/'extension.input.json'),
        'extension_audit_sha256':base.sha(out/'extension.audit.json'),
        'combined_audit_sha256':base.sha(out/'audit.json'),
        'scope':'Parent-configured model audit and immutable-file receipt, not provider attestation or human validation.'})

def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='action',required=True)
    a=sub.add_parser('prepare');a.add_argument('--previous-dir',required=True);a.add_argument('--predictions',required=True);a.add_argument('--output-dir',required=True)
    a=sub.add_parser('finish');a.add_argument('--output-dir',required=True)
    args=p.parse_args(); {'prepare':prepare,'finish':finish}[args.action](args)

if __name__=='__main__':main()
