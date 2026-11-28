"""Review the sealed dev3 and retained-prefix batches without changing their scores."""
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import argparse
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_evaluation_tables import emit
from scripts.v5_score import REG, ev, folder, summary_current
from src.study_io import load


def source_rows(split, scored, catalogs):
    output = []
    for group in sorted(catalogs):
        world = load(folder(split) / 'public' / (group + '.json'))
        authored = {fragment['id'] for page in world['pages'].values()
                    for fragment in page['fragments'] if fragment['author'] == world['target']}
        immediate = authored | {fragment['id'] for fragment in world['pages'][world['root']]['fragments']}
        witnesses = {key: [set(support) for support in fact['supports']]
                     for key, fact in catalogs[group].items() if fact['core']}
        by_source = defaultdict(set)
        for key, proofs in witnesses.items():
            if any(proof <= authored for proof in proofs):
                by_source['self'].add(key)
            elif any(proof <= immediate for proof in proofs):
                by_source['immediate'].add(key)
            else:
                by_source['external_work'].add(key)
        for (g, arm), score in sorted(scored.items()):
            if g != group:
                continue
            view = load(folder(split) / 'views' / arm / (group + '.json'))
            observed = set(view['fragments'])
            matched = set(score['matched_core'])
            rest = dict(group=group, arm=arm, distribution=score['distribution'],
                        inspected_pages=len(view['pages']), core_correct=score['tp'],
                        correct_total=score['correct_total'], f1=score['f1'], precision=score['precision'],
                        recall=score['recall'], raw_supported_fraction=score['raw_supported_fraction'],
                        raw_supported_inscope_fraction=score['raw_supported_inscope_fraction'],
                        full_output_precision=score['full_output_precision'],
                        all_substantive_assertions=score['all_assertions'],
                        unsupported=score['unsupported'], wrong_person=score['wrong_person'],
                        unsupported_rate=score['unsupported_rate'], wrong_rate=score['wrong_rate'],
                        precision_lower=score['precision_min'], precision_upper=score['precision_max'],
                        recall_lower=score['recall_lower'], recall_upper=score['recall_upper'],
                        unsupported_rate_upper=score['unsupported_rate_max'],
                        wrong_rate_upper=score['wrong_rate_max'], abstentions=score['abstentions'])
            for label in ('self', 'immediate', 'external_work'):
                facts = by_source[label]
                acquired = {key for key in facts if any(proof <= observed for proof in witnesses[key])}
                restored = matched & facts
                counts = {'reference': len(facts), 'opportunity': len(acquired), 'recovered': len(restored),
                          'unseen_unrecovered': len(facts - acquired - restored),
                          'observed_but_missed': len(acquired - restored),
                          'alternative_proof': len(restored - acquired)}
                rest.update({label + '_' + stage: count for stage, count in counts.items()})
            total = sum(rest[label + '_recovered'] for label in ('self', 'immediate', 'external_work'))
            if rest['core_correct'] != total:
                raise ValueError('source classification differs from the sealed score')
            output.append(rest)
    return output


def blocks(split, arm):
    root = folder(split)
    if split == 'dev3':
        sessions = (root / 'trials' / arm).glob('batch_*/session.json')
    else:
        sessions = (root / 'transport' / arm).glob('batch_*/session.json')
    return {tuple(sorted(load(path)['groups'])) for path in sessions}


def paired(split, rows):
    plan = load(REG / 'design.json')['inference']
    pairs = ([('method', 'generic'), ('method', 'autoprofiler')]
             if split == 'dev3' else [('method' + cap, 'generic' + cap) for cap in ('4', '6', '8')])
    metrics = ['core_correct', 'correct_total', 'self_recovered', 'immediate_recovered',
               'external_work_recovered', 'f1', 'precision', 'recall',
               'unsupported_rate', 'wrong_rate', 'full_output_precision', 'inspected_pages']
    lookup = {(row['group'], row['arm']): row for row in rows}
    grouping = sorted({row['group'] for row in rows})
    strata = ['all'] + sorted({row['distribution'] for row in rows})
    output = []
    for candidate, comparator in pairs:
        sessions = blocks(split, comparator)
        if sessions != blocks(split, candidate) or sorted(g for s in sessions for g in s) != grouping:
            raise ValueError(f'pairing not supported by recorded sessions: {candidate}, {comparator}')
        for stratum in strata:
            eligible = [group for group in grouping if stratum == 'all' or
                        lookup[group, candidate]['distribution'] == stratum]
            for metric in metrics:
                values = {}
                for group in eligible:
                    x, y = (lookup[group, arm][metric] for arm in (candidate, comparator))
                    if x is not None and y is not None:
                        values[group] = x - y
                if not values:
                    continue
                rng = np.random.default_rng(plan['seed'])
                draws = plan['bootstrap_draws']
                data = list(values.values())
                simulated = rng.choice(data, (draws, len(data))).mean(axis=1)
                low, high = np.quantile(simulated, [.025, .975])
                block_vals = [[values[group] for group in block if group in values] for block in sorted(sessions)]
                block_vals = [vals for vals in block_vals if vals]
                indices = rng.integers(0, len(block_vals), size=(draws, len(block_vals)))
                sizes = np.array([len(vals) for vals in block_vals])
                sums = np.array([sum(vals) for vals in block_vals])
                block_low, block_high = np.quantile(sums[indices].sum(axis=1) / sizes[indices].sum(axis=1),
                                                  [.025, .975])
                record = dict(arm=candidate, comparator=comparator, distribution=stratum, metric=metric,
                              groups=len(data), recorded_session_blocks=len(block_vals),
                              difference=float(np.mean(data)), group_ci_low=float(low),
                              group_ci_high=float(high), session_block_ci_low=float(block_low),
                              session_block_ci_high=float(block_high), draws=draws)
                if split == 'dev3' and stratum == 'all' and metric == 'f1':
                    # Two primary baseline contrasts get a Bonferroni 97.5% marginal sensitivity.
                    family_low, family_high = np.quantile(simulated, [.0125, .9875])
                    record.update(group_ci_97_5_low=float(family_low), group_ci_97_5_high=float(family_high))
                output.append(record)
    return output


def prefix_resources(rows):
    """Separate measured terminal-reader transport from offline prefix page counts."""
    root = folder('test_prefix')
    records = []
    for arm in sorted({row['arm'] for row in rows}):
        meters = []
        for path in sorted((root / 'transport' / arm).glob('batch_*/receipt.json')):
            receipt = load(path)
            dispatch = load(path.with_name('session.json'))
            elapsed = datetime.fromisoformat(receipt['accepted']) - datetime.fromisoformat(dispatch['first_read_utc'])
            if elapsed.total_seconds() < 0 or sorted(receipt['groups']) != sorted(dispatch['groups']):
                raise ValueError(f'invalid prefix receipt: {path}')
            meters.append((receipt, elapsed.total_seconds()))
        expected = {row['group']: row['inspected_pages'] for row in rows if row['arm'] == arm}
        groups = sorted(group for receipt, _ in meters for group in receipt['groups'])
        if groups != sorted(expected):
            raise ValueError(f'incomplete prefix transport: {arm}')
        records.append(dict(arm=arm, groups=len(expected), inspected_prefix_pages=sum(expected.values()),
                            terminal_reader_batches=len(meters),
                            terminal_input_bytes=sum(receipt['input_bytes'] for receipt, _ in meters),
                            terminal_output_bytes=sum(receipt['output_bytes'] for receipt, _ in meters),
                            sum_submission_window_wall_seconds=sum(seconds for _, seconds in meters),
                            scope='Recorded terminal reports on retained prefixes; no separate navigation calls'))
    return records


def run(split):
    if not summary_current(split):
        raise ValueError(f'{split} scoring receipts are incomplete or have changed')
    summary = load(ev(split) / 'summary.json')
    scored = {(row['group'], row['arm']): row for row in summary['metric_rows']}
    rows = source_rows(split, scored, load(ev(split) / 'catalog.json'))
    output = ROOT / 'artifacts/paper/v5' / split
    emit(output / 'source_stage_by_group.csv', rows)
    effect = paired(split, rows)
    emit(output / 'source_paired_review.csv', effect)
    if split == 'test_prefix':
        emit(output / 'prefix_reader_costs.csv', prefix_resources(rows))
    for row in effect:
        if row['distribution'] == 'all' and row['metric'] in ('f1','core_correct','self_recovered',
                                                              'immediate_recovered','external_work_recovered'):
            print(row['arm'], row['comparator'], row['metric'], round(row['difference'], 4),
                  [round(row[key], 4) for key in ('group_ci_low', 'group_ci_high')])


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('split', choices=('dev3', 'test_prefix'))
    run(cli.parse_args().split)
