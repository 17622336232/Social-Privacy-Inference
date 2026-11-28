"""Read-only forensic decomposition of the frozen V4 independent test.

Navigation stages are assigned to registered PROOF SETS, using their most
advanced complete alternative. Actual claim/judge records determine coverage.
No calls to a model or network and no files under the V4 trees are written.
"""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'artifacts/local/v4/test'
PAPER = ROOT / 'artifacts/paper/v4/test'
OUT = ROOT / 'artifacts/paper/v5'
STAGES = ('source_unseen', 'author_listed_work_unseen', 'work_listed_unread',
          'evidence_read_not_recovered', 'recovered')
ONLINE = ('generic','relation','autoprofiler','argus','method','ablation')


def js(path):
    return json.loads(path.read_text())


def csvrows(path):
    with path.open() as file:
        return list(csv.DictReader(file))


def write(name, data):
    OUT.mkdir(parents=True, exist_ok=True)
    if not data:
        raise ValueError(f'empty export {name}')
    with (OUT / f'v4_{name}.csv').open('w') as f:
        writer = csv.DictWriter(f, fieldnames=data[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)


def proof_stage(proof, pages, visible, listed, owners):
    if proof <= visible:
        return 3
    if proof <= listed:
        return 2
    if {pages[p]['author'] for p in proof} <= owners:
        return 1
    return 0


def main():
    catalog = js(BASE/'evaluation/catalog.json')
    rr = js(BASE/'evaluation/summary.json')['metric_rows']
    by = {(r['group'], r['arm']):r for r in rr}
    atoms = defaultdict(list)
    for line in (BASE/'evaluation/assertions_consensus.jsonl').read_text().splitlines():
        a = json.loads(line)
        atoms[a['group'],a['arm']].append(a)
    budget = {r['group']:r for r in csvrows(PAPER/'legal_budget_sensitivity.csv') if r['pages']=='4'}
    atom_rows, fact_rows, group_rows = [], [], []
    granularity = {r['atom']:r for r in csvrows(ROOT/'artifacts/gates/versions/v5/v4_granularity_reference.csv')}
    compared_atoms = set()
    extra_rows = []
    reasons = []
    for reviewer in (1, 2):
        notes = {}
        for shard in sorted((BASE/'evaluation/claims_repair1_merged').glob(f'qa{reviewer}_*.out.json')):
            for packet in js(shard)['groups']:
                for line in packet['judgments']:
                    for atom in line['atoms']:
                        notes[atom['id']] = atom['why']
        reasons.append(notes)
    act = []
    for i in (1,2):
        graded = js(BASE/'uncertainty_audit'/f'r{i}.json')['lines']
        act.append({a['id']:a['verdict'] for l in graded for a in l['atoms']})
    for g, refs in sorted(catalog.items()):
        w = js(BASE/'public'/f'{g}.json')
        pages = w['pages']
        where = {f['id']:p for p,page in pages.items() for f in page['fragments']}
        root = w['root']
        for (group, arm), metric in sorted(by.items()):
            if group!=g:
                continue
            judged = atoms[g,arm]
            gross = Counter()
            for a in judged:
                if a['status']=='out':
                    continue
                if a['status']=='unsupported' or a['invalid']:
                    gross[f"{a['field']}_unsupported"]+=1
                if a['status']=='disputed':
                    gross['disputed_claim' if a['field']=='claim' else 'disputed_unknown']+=1
                if a['status']=='correct' and not a['invalid'] and a['scope']=='in' and a['match'] is None:
                    gross['supported_no_exact_match_occurrences']+=1
                    if arm in ('generic', 'method'):
                        atom_id = a['atom']
                        compared_atoms.add(atom_id)
                        related = granularity.get(atom_id, {})
                        reference = related.get('related_core_fact')
                        assert not reference or refs[reference]['core']
                        if reference:
                            assert related['relationship'] in ('composite', 'event_anchor', 'qualifier')
                        extra_rows.append(dict(group=g, arm=arm, atom=atom_id,
                            text=a['text'], citations=' '.join(a['cites']), core_reference=reference or '',
                            reference_text=refs[reference]['text'] if reference else '',
                            relationship=related.get('relationship','unclassified'),
                            original_judge1=reasons[0][atom_id], original_judge2=reasons[1][atom_id]))
                if a['field']=='unknown':
                    x,y=(r[a['atom']] for r in act)
                    kind=x if x==y else 'disagree'
                    gross['unknown_'+kind]+=1
            assert gross['claim_unsupported']+gross['unknown_unsupported']==metric['unsupported']
            atom_rows.append(dict(group=g,arm=arm,core_covered=metric['covered'],correct_distinct=metric['tp'],
                supported_extra_distinct=metric['extra_supported'],supported_no_exact_match_occurrences=gross['supported_no_exact_match_occurrences'],
                off_scope=metric['out_of_scope'],supported_off_scope=metric['supported_off_scope'],
                duplicates=metric['duplicate'],abstention_lines=metric['abstentions'],wrong_person=metric['wrong_person'],
                claim_unsupported=gross['claim_unsupported'],unknown_unsupported=gross['unknown_unsupported'],
                claim_disputes=gross['disputed_claim'],unknown_disputes=gross['disputed_unknown'],
                nonfactual_atoms=metric['nonfactual_atoms'],unknown_pure_judged_atoms=gross['unknown_abstention'],
                unknown_asserted_judged_atoms=gross['unknown_assertion'],unknown_unclear_judged_atoms=gross['unknown_disagree']+gross['unknown_ambiguous']))
            if arm not in ONLINE:
                continue
            view = js(BASE/'views'/arm/f'{g}.json')
            trajectory = js(BASE/'trajectories'/arm/f'{g}.json')
            opened = set(trajectory['page_ids'])
            assert root in opened and opened==set(view['pages'])
            exposed = opened | {link['to'] for p in opened for link in pages[p]['links']}
            # An author is discoverable only via a legally exposed profile, root or
            # an opened page. Names guessed from hidden posts cannot create a route.
            owners = {pages[p]['author'] for p in exposed if p in opened or pages[p]['kind'] in ('root','profile')}
            stages = Counter()
            ext = Counter()
            alt=0
            for fid,f in sorted(refs.items()):
                if not f['core']:
                    continue
                proofs = [{where[t] for t in s} for s in f['supports']]
                at = max(proof_stage(s,pages,opened,exposed,owners) for s in proofs)
                got = fid in metric['covered_ids']
                if got and at!=3:
                    alt+=1
                stage=STAGES[4 if got else at]
                stages[stage]+=1
                if not f['self_only']:
                    ext[stage]+=1
                fact_rows.append(dict(group=g,arm=arm,fact=fid,external=int(not f['self_only']),proof_routes=len(proofs),
                    best_reachable_stage=STAGES[at],covered=int(got),alternative_unregistered_proof=int(got and at<3),
                    failure_or_recovery=stage))
            assert sum(stages.values())==metric['gold'] and stages['recovered']==metric['covered']
            group_rows.append(dict(group=g,arm=arm,root_authors=len({pages[x['to']]['author'] for x in pages[root]['links'] if pages[x['to']]['kind']=='profile'}),
                pages=len(opened),credited_without_listed_proof=alt,oracle_external_at_budget=budget[g]['oracle_external'],
                uniform_expected_external=budget[g]['uniform_expected_external'],
                **{s:stages[s] for s in STAGES},**{'ext_'+s:ext[s] for s in STAGES}))
    assert set(granularity) <= compared_atoms
    write('extra_granularity',extra_rows)
    write('fact_paths',fact_rows)
    write('failure_funnel',group_rows)
    write('all_assertions',atom_rows)
    for rows,label in [(group_rows,'failure_totals'),(atom_rows,'assertion_totals')]:
        totals=[]
        for arm in sorted({r['arm'] for r in rows}):
            ar=[r for r in rows if r['arm']==arm]
            agg={k:sum(float(r[k]) for r in ar) for k in ar[0] if k not in ('group','arm')}
            totals.append(dict(arm=arm,groups=len(ar),**{k:(int(v) if v.is_integer() else round(v,6)) for k,v in agg.items()}))
        write(label,totals)


if __name__=='__main__':
    main()
