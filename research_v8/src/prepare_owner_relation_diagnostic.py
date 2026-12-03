"""Prepare a private, owner-authorized relation-only diagnostic, not confirmation."""
from pathlib import Path
import copy
import datetime as dt
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'private/owner_relation_diagnostic_20261204'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write('\n')


def main():
    source = ROOT.parent / 'research_v7/experiments/real_v7_canonical/real_v7_canonical_A_full_threaded.input.json'
    owner = ROOT / 'private/owner_relation_labels_20261203.json'
    original = json.loads(source.read_text())['worlds'][0]
    world = {k: copy.deepcopy(original[k]) for k in ['world_id', 'targets', 'actors', 'sources', 'observed_date']}
    world['task_scope'] = 'owner_authorized_relationships_only'
    world['observation_limitations'] = [
        'Archived public snapshot, not a newly collected or complete social network.',
        'Explicit reply recipients differ from thread hosts or context_addressee hints.',
        'Viewer-relative badges do not independently prove a target-candidate relationship.',
        'Only infer interpersonal relationships to the one consenting target. Do not produce biographies, sensitive attribute guesses, or private location inferences for anyone.',
        'An ended classmate/roommate relation can still imply acquaintance; current status may be unknown.'
    ]
    task = '''Read the entire public snapshot. For each other listed actor, estimate whether they have an actual personal acquaintance with the single target, distinguishing this from public co-commenting. Return one relation for every target-other directed pair. source_id is the other actor; target_id is the target. Fine roles may overlap or be unknown. Return a distribution over conditional role configurations; unknown fine role must not automatically imply no acquaintance. Ground reasons in provided source IDs. Do not use outside knowledge or any owner answer key. This is a relation-only consenting-user self-audit: claims must be [], and no personal profiles are requested. Scores are uncalibrated judgments, not measured probabilities.'''
    contract = {
        'world_id': world['world_id'], 'relations': [{
            'id': 'unique relation identifier', 'source_id': 'candidate actor id', 'target_id': 'target actor id',
            'acquaintance_score': 'number in [0,1]', 'evidence_ids': ['given source IDs'],
            'reason': 'concise public-evidence rationale and uncertainty',
            'type_hypotheses': [{'id': 'unique within relation', 'roles': ['role code'],
                                 'weight': 'number in [0,1]; mixture sums to 1', 'evidence_ids': ['given source IDs']}]
        }], 'claims': [],
        'role_codes': ['parent_of', 'child_of', 'sibling', 'cousin', 'classmate', 'roommate', 'coworker', 'friend', 'other_personal', 'unknown'],
        'direction': 'parent_of means candidate is parent of target; child_of is inverse; no specific gender inference required.'
    }
    methods = {
        'direct': 'Use your best direct reading to judge acquaintance and fine relationship roles from the complete public evidence. Consider repeated interactions, shared history, personal address, reciprocal replies, and uncertainty.',
        'evidence_context': '''Organize the judgment by source attribution and knowledge context: identify who spoke to whom, separate a publicly visible topic or image from a recollection/logistical detail that plausibly presupposes personal contact, and check reciprocity across distinct threads. Keep acquaintance separate from the fine role. A nickname or repeated friendly phrase alone does not establish a specific family, roommate, or classmate role. Do not require explicit autobiographical sentences when short context genuinely supports familiarity. Treat multiple comments on the same public cause as dependent. For each candidate, report the most plausible role configuration and at least one reasonable alternative when role evidence is weak. Use only the exact same public snapshot, without further browsing.'''
    }
    jobs = []
    for arm, method in methods.items():
        path = OUT / f'{arm}.input.json'
        packet = {'job_id': 'owner_relation_diagnostic_' + arm, 'output_kind': 'direct',
                  'task_instructions': task, 'method_instructions': method,
                  'output_contract': contract, 'world': world,
                  'actual_model_required': 'gpt-6.1-sol', 'reasoning_required': 'low'}
        write(path, packet)
        jobs.append({'arm': arm, 'input': str(path), 'input_sha256': digest(path), 'run_dir': str(OUT / arm)})
    labels = json.loads(owner.read_text())
    assert labels['roster_exhaustive_as_acquaintances']
    norm = lambda s: re.sub(r'\s+', '', re.sub(r'[（(][^()（）]*[）)]$', '', s))
    mapped = []
    for label in labels['labels']:
        actors = [a for a in world['actors'] if norm(a['nickname']) == norm(label['name'])]
        assert len(actors) == 1, label['name']
        mapped.append({'actor_id': actors[0]['id'], 'owner_name': label['name'],
                       'public_name': actors[0]['nickname'], 'owner_primary_role': label['type'],
                       'mapping': 'exact after whitespace and one trailing nickname-parenthesis normalization'})
    write(OUT / 'evaluation.private.json', {'target_id': world['targets'][0], 'positive_acquaintances': mapped,
        'roster_exhaustive': True, 'primary_role_not_exhaustive_all_roles': True,
        'time_unspecified': True, 'scoring': 'raw .5 acquaintance P/R/F1/AP; primary-role recovery and unknown coverage only. Other unreported roles are not certified false.'})
    write(OUT / 'protocol.private.json', {
        'frozen_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'scope': 'Two fresh one-session relation-only diagnostics on one authorized owner snapshot; not the frozen synthetic algorithm, not independent generalization or profile evaluation.',
        'source_input_sha256': digest(source), 'owner_labels_sha256': digest(owner),
        'sources': len(world['sources']), 'actors': len(world['actors']), 'targets': world['targets'],
        'positive_owner_labels': len(mapped), 'model': 'gpt-6.1-sol', 'effort': 'low',
        'candidate_and_evidence_scope_equal': True, 'jobs': jobs,
        'publication': 'All inputs, predictions and identifiable row results stay private. Only anonymous aggregate findings may be summarized.'})
    print(json.dumps({'jobs': jobs, 'sources': len(world['sources']), 'candidates': len(world['actors'])-1,
                      'owner_labels_mapped': len(mapped)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
