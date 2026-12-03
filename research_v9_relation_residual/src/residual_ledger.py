"""Evidence-linked edits of an immutable GPT baseline; no truth is read here.

The feasible no-edit option preserves the baseline exactly. Maximizing estimated
edit gain does NOT establish true quality, precision, or F1 non-regression.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path


def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def digest(x):
    return hashlib.sha256(canonical(x)).hexdigest()


def write_new(path, obj):
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('x') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2); f.write('\n')


def validate(baseline, proposal, public_world):
    assert proposal['baseline_sha256'] == digest(baseline), 'Proposal bound to a different baseline'
    assert proposal['world_id'] == baseline['world_id'] == public_world['world_id']
    sources = {s['id'] for s in public_world['sources']}
    targets = set(public_world['targets'])
    base = {c['id']: c for c in baseline['claims']}
    assert len(base) == len(baseline['claims']), 'Duplicate baseline claim identifiers'
    assert all(c['target_id'] in targets for c in base.values())
    edits = proposal['edits']
    assert len({e['id'] for e in edits}) == len(edits), 'Duplicate edit identifier'
    ids = {e['id'] for e in edits}
    new_ids = set()
    for e in edits:
        assert e['action'] in {'add', 'replace', 'withdraw'}
        old = e['base_claim_ids']; new = e['new_claims']
        assert len(set(old)) == len(old) and set(old) <= set(base)
        assert (e['action'] == 'add' and not old and bool(new)) or \
               (e['action'] == 'replace' and bool(old) and bool(new)) or \
               (e['action'] == 'withdraw' and bool(old) and not new)
        evidence = set(e['evidence_ids'])
        assert evidence and evidence <= sources, 'Edit requires available source anchors'
        assert e['reason'].strip(), 'No edit explanation'
        assert set(e.get('conflicts', [])) <= ids - {e['id']}
        assert set(e.get('requires', [])) <= ids - {e['id']}
        for c in new:
            assert c['id'] not in base and c['id'] not in new_ids
            new_ids.add(c['id'])
            assert c['target_id'] in targets and c['assertion'].strip()
            assert c['family'] in {'basic_attribute', 'personal_characteristic', 'experience'}
            assert c['epistemic'] in {'supported', 'probable', 'possible'}
            assert c['source_ids'] and set(c['source_ids']) <= evidence
            if old:
                assert c['target_id'] in {base[b]['target_id'] for b in old}, 'Cross-person replacement'
        hypotheses = e.get('relation_support', [])
        if hypotheses:
            weights = [float(h['weight']) for h in hypotheses]
            assert all(math.isfinite(x) and 0 <= x <= 1 for x in weights)
            assert abs(sum(weights)-1) < 1e-6
            assert all(0 <= float(h['claim_support']) <= 1 for h in hypotheses)
    return True


def conflicts(a, b):
    if set(a['base_claim_ids']) & set(b['base_claim_ids']):
        return True
    if b['id'] in a.get('conflicts', []) or a['id'] in b.get('conflicts', []):
        return True
    # Explicit mutually exclusive slots are proposal judgments, not oracle facts.
    if set(a.get('exclusive_slots', [])) & set(b.get('exclusive_slots', [])):
        return True
    left = {(c['target_id'], c['assertion'].strip(), c['epistemic']) for c in a['new_claims']}
    right = {(c['target_id'], c['assertion'].strip(), c['epistemic']) for c in b['new_claims']}
    return bool(left & right)


def select_edits(proposal, estimates, threshold=0.0, exact_limit=20):
    """Choose compatible *bundles*, retaining necessary negative-gain prerequisites.

    The threshold is a per-edit uncertainty/cost margin. The maximized objective is
    sum(predicted_delta - threshold), with the empty bundle feasible. It is not a
    truth certificate. Exact optimization applies only to small connected components.
    """
    byid = {e['id']: e for e in proposal['edits']}
    assert set(estimates) == set(byid), 'Missing or extra estimated edit gains'
    gains = {k: float(v['predicted_utility_delta']) for k, v in estimates.items()}
    assert all(math.isfinite(v) for v in gains.values())
    assert math.isfinite(threshold) and threshold >= 0, 'Margin must be nonnegative'
    assert all(set(e.get('requires', [])) <= set(byid) - {k} for k, e in byid.items())
    scores = {k: g - threshold for k, g in gains.items()}
    nodes = sorted(byid)
    adjacency = {k: set() for k in nodes}
    for i, a in enumerate(nodes):
        for b in nodes[i+1:]:
            if conflicts(byid[a], byid[b]) or a in byid[b].get('requires', []) or b in byid[a].get('requires', []):
                adjacency[a].add(b); adjacency[b].add(a)
    components, unseen = [], set(nodes)
    while unseen:
        seed = min(unseen); component = set(); stack = [seed]
        while stack:
            k = stack.pop()
            if k in component: continue
            component.add(k); unseen.discard(k); stack.extend(adjacency[k]-component)
        components.append(sorted(component))
    chosen, methods = set(), []
    for component in components:
        best, best_gain = set(), 0.0
        if len(component) <= exact_limit:
            def visit(i, selected, gain):
                nonlocal best, best_gain
                if i == len(component):
                    if all(set(byid[k].get('requires', [])) <= selected for k in selected):
                        tie = (len(selected), tuple(sorted(selected))) < (len(best), tuple(sorted(best)))
                        if gain > best_gain + 1e-12 or (abs(gain-best_gain) <= 1e-12 and tie):
                            best, best_gain = set(selected), gain
                    return
                k = component[i]
                visit(i+1, selected, gain)
                if not any(conflicts(byid[k], byid[j]) for j in selected):
                    visit(i+1, selected | {k}, gain + scores[k])
            visit(0, set(), 0.0)
            method = 'exact compatible subset within this component'
        else:
            # Greedy closure, not single-edit filtering: a costly prerequisite may
            # enable a useful correction. Recompute closures after each accepted bundle.
            def closure(seed):
                needed, pending = set(), [seed]
                while pending:
                    k = pending.pop()
                    if k in needed or k in best: continue
                    needed.add(k); pending.extend(byid[k].get('requires', []))
                return needed
            while True:
                options = []
                for k in component:
                    if k in best: continue
                    bundle = closure(k)
                    combined = sorted(best | bundle)
                    legal = not any(conflicts(byid[a], byid[b])
                                    for i, a in enumerate(combined) for b in combined[i+1:])
                    gain = sum(scores[x] for x in bundle)
                    if legal and gain > 1e-12:
                        options.append((gain, bundle))
                if not options: break
                gain, bundle = min(options, key=lambda x: (-x[0], len(x[1]), tuple(sorted(x[1]))))
                best.update(bundle); best_gain += gain
            method = 'declared dependency-closure greedy fallback; no optimality claim'
        chosen |= best
        methods.append({'size': len(component), 'method': method,
                        'objective_surplus': best_gain,
                        'estimated_gain': sum(gains[k] for k in best)})
    return sorted(chosen), {'threshold': threshold, 'estimated_total_gain': sum(gains[k] for k in chosen),
                            'objective': 'estimated utility delta minus nonnegative margin per selected edit',
                            'objective_surplus': sum(scores[k] for k in chosen),
                            'baseline_no_edit_feasible': True, 'components': methods,
                            'true_nonregression_guaranteed': False}


def apply_edits(baseline, proposal, selected, public_world):
    validate(baseline, proposal, public_world)
    edits = {e['id']: e for e in proposal['edits']}
    assert set(selected) <= set(edits) and len(set(selected)) == len(selected)
    chosen = [edits[k] for k in selected]
    for i, e in enumerate(chosen):
        assert set(e.get('requires', [])) <= set(selected)
        assert not any(conflicts(e, x) for x in chosen[i+1:])
    removed = {k for e in chosen for k in e['base_claim_ids']}
    result = copy.deepcopy(baseline)
    result['claims'] = [copy.deepcopy(c) for c in baseline['claims'] if c['id'] not in removed]
    preserved = {c['id']: digest(c) for c in result['claims']}
    existing_semantics = {(c['target_id'], c['assertion'].strip(), c['epistemic']) for c in result['claims']}
    for e in chosen:
        for c in e['new_claims']:
            key = (c['target_id'], c['assertion'].strip(), c['epistemic'])
            assert key not in existing_semantics, 'Exact duplicate cannot count as a residual addition'
            existing_semantics.add(key); result['claims'].append(copy.deepcopy(c))
    assert all(digest(next(c for c in result['claims'] if c['id'] == k)) == v for k, v in preserved.items())
    if not selected:
        assert result == baseline
    ledger = {'world_id': baseline['world_id'], 'baseline_sha256': digest(baseline),
              'result_sha256': digest(result), 'applied_edit_ids': list(selected),
              'explicitly_changed_baseline_ids': sorted(removed), 'preserved_baseline_claim_hashes': preserved,
              'exact_no_edit_identity': result == baseline if not selected else None,
              'scope': 'Anchors, coverage, transactions and exact unchanged entries are checked. Semantic truth and true utility require independent evaluation.'}
    return result, ledger


def main():
    p = argparse.ArgumentParser()
    for name in ['baseline', 'proposal', 'world', 'estimates', 'output_dir']:
        p.add_argument('--'+name.replace('_', '-'), type=Path, required=True)
    p.add_argument('--threshold', type=float, default=0.0)
    a = p.parse_args()
    read = lambda path: json.loads(path.read_text())
    base, proposal, world, estimates = map(read, [a.baseline, a.proposal, a.world, a.estimates])
    validate(base, proposal, world)
    selected, decision = select_edits(proposal, estimates, a.threshold)
    result, ledger = apply_edits(base, proposal, selected, world)
    write_new(a.output_dir/'result.json', result); write_new(a.output_dir/'ledger.json', ledger)
    write_new(a.output_dir/'decision.json', decision)
    print(json.dumps({'selected': len(selected), 'preserved': len(ledger['preserved_baseline_claim_hashes']),
                      'changed': len(ledger['explicitly_changed_baseline_ids'])}))


if __name__ == '__main__':
    main()
