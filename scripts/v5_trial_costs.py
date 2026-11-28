"""Summarize observed session costs and the receipts required to replay each arm."""
import argparse
import csv
from datetime import datetime
from io import StringIO
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_trials import BASE, expected_arms
from src.study_io import load, put


def write_csv(path, records):
    if records:
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
        put(path, output.getvalue())


def session_stages(folder):
    """One verified interval from the actor's first read to each sealed reply."""
    clock = folder/'session.json'
    if not clock.exists():
        return None, []
    session = load(clock)
    previous = datetime.fromisoformat(session['first_read_utc'])
    receipts = sorted(
        ((p.name.removesuffix('.receipt.json'), load(p)) for p in folder.glob('*.receipt.json')),
        key=lambda record: record[1]['accepted_utc'],
    )
    stages = []
    for stage, receipt in receipts:
        accepted = datetime.fromisoformat(receipt['accepted_utc'])
        stages.append(dict(
            split=session['split'], arm=session['arm'], batch=session['batch'], stage=stage,
            input_bytes=receipt['input_bytes'], output_bytes=receipt['output_bytes'],
            elapsed_wall_s=(accepted-previous).total_seconds(),
            accepted_utc=receipt['accepted_utc'], input_sha256=receipt['input_sha256'],
            output_sha256=receipt['output_sha256'],
        ))
        previous = accepted
    return session, stages


def standalone_cost(arm, jobs, owned_stages, source_stages):
    if arm=='no_binding':
        return source_stages.get('method', [])
    if arm=='no_search':
        # Only the legal navigation calls contribute. Exclude generic's final report.
        navigation = [s for s in source_stages.get('generic', [])
                      if s['stage'].startswith('visit_') and s['batch'] in jobs]
        return navigation + owned_stages
    return owned_stages


def measure(split):
    folder = BASE/split
    output = ROOT/'artifacts/paper/v5'/split
    arms = expected_arms(split)
    all_batches = []
    all_stages = []
    stages_by_arm = {}
    for arm in arms:
        stages_by_arm[arm] = []
        for job in sorted((folder/'trials'/arm).glob('batch_*')):
            session, stages = session_stages(job)
            if session is None:
                continue
            stages_by_arm[arm].extend(stages)
            all_stages.extend(stages)
            finish = session.get('last_submit_utc')
            first = session['first_read_utc']
            elapsed = ((datetime.fromisoformat(finish)-datetime.fromisoformat(first)).total_seconds()
                       if finish else None)
            all_batches.append(dict(
                split=split, arm=arm, batch=session['batch'], groups=' '.join(session['groups']),
                model=session['model'], effort=session['effort'], sealed_answer_turns=len(stages),
                input_bytes=sum(s['input_bytes'] for s in stages),
                output_bytes=sum(s['output_bytes'] for s in stages), first_read_utc=first,
                last_submit_utc=finish, elapsed_wall_s=elapsed,
                rejected_serializations=len(list((job/'rejected').glob('*.json'))),
            ))
    stats = []
    for arm in arms:
        group_reports = list((folder/'reports'/arm).glob('*.json'))
        traces = [load(p) for p in (folder/'trajectories'/arm).glob('*.json')]
        batches = [r for r in all_batches if r['arm']==arm]
        stages = stages_by_arm[arm]
        required = standalone_cost(arm,{b['batch'] for b in batches},stages,stages_by_arm)
        visits = sum(r['visits'] for r in traces)
        source = {'no_binding':'same model extraction and navigation as method',
                  'no_search':'generic navigation through last decision plus separate extraction'
                  }.get(arm, 'own transactions')
        stats.append(dict(
            split=split, arm=arm, reports=len(group_reports), policy_visits=visits if traces else None,
            group_mean_visits=visits/len(traces) if traces else None,
            additional_opens=0 if arm in ('no_binding','no_search') else (visits if traces else None),
            additional_native_sessions=len(batches), sealed_answer_turns=len(stages),
            input_bytes=sum(s['input_bytes'] for s in stages),
            output_bytes=sum(s['output_bytes'] for s in stages),
            summed_wall_s=sum(b['elapsed_wall_s'] or 0 for b in batches),
            standalone_answer_turns=len(required), standalone_input_bytes=sum(s['input_bytes'] for s in required),
            standalone_output_bytes=sum(s['output_bytes'] for s in required),
            standalone_stage_wall_s=sum(s['elapsed_wall_s'] for s in required),
            semantics=source, backend_tokens=None, backend_only_latency=None, incremental_usd=0,
        ))
    from scripts.v5_compute_profile import profile
    profile(split)
    write_csv(output/'native_batches.csv',all_batches)
    write_csv(output/'native_stages.csv',all_stages)
    write_csv(output/'resource_costs.csv',stats)
    return stats


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('splits',nargs='+')
    for name in parser.parse_args().splits:
        measure(name)
