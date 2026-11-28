"""Measured CPU/wall time for one deterministic replay of each issued V5 program step."""
import json
import platform
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_methods import reconcile
from scripts.v5_trials import (BASE, STRUCTURED, batch_groups, compute_navigation, expected_arms,
                               input_pages, job_dir, trial_config, uses_lookahead)
from src.study_io import digest, load, save


def observe(path, inputs, run, check):
    fingerprint = digest(inputs)
    if path.exists():
        old = load(path)
        if old['input_key'] != fingerprint:
            raise ValueError('profile inputs changed since the observed replay: '+str(path))
        return old
    begin_wall = time.perf_counter_ns()
    begin_cpu = time.process_time_ns()
    result = run()
    cpu = time.process_time_ns()-begin_cpu
    wall = time.perf_counter_ns()-begin_wall
    if not check(result):
        raise ValueError('timed program did not reproduce the sealed prediction or route: '+str(path))
    row = dict(input_key=fingerprint,process_cpu_ns=cpu,wall_ns=wall,architecture=platform.machine(),
               python=platform.python_version(),semantics='one local warm deterministic replay; file IO and native model excluded')
    save(path,row)
    return row


def profile(split):
    b = BASE/split
    out = b/'compute_profile'
    measurements = []
    for batch, groups in enumerate(batch_groups(split)):
        for arm in expected_arms(split):
            for g in groups:
                report_path = b/'reports'/arm/(g+'.json')
                if not report_path.exists():
                    continue
                world = load(b/'public'/(g+'.json'))
                report = load(report_path)
                trace = b/'trajectories'/arm/(g+'.json')
                route = load(trace)['page_ids'] if trace.exists() else list(world['pages'])
                if uses_lookahead(split,arm):
                    continue
                if arm in ('relation','fovea','method'):
                    row = observe(out/arm/(g+'.navigation.json'), [world,route],
                                  lambda:compute_navigation(split,arm,world), lambda result:result[0]==route)
                    measurements.append(dict(group=g,arm=arm,operation='navigation',**row))
                if arm not in STRUCTURED and arm!='no_binding':
                    continue
                config = trial_config(split)
                variant = 'no_bind' if arm=='no_binding' else 'bind'
                if arm!='no_binding' and config and config.exists():
                    variant = load(config).get('binding_variant','bind')
                extraction_arm = 'method' if arm=='no_binding' else arm
                raw = load(job_dir(split,extraction_arm,batch)/'extract.out.json')['extractions']
                proposals = next(r for r in raw if r['group']==g)
                pages = input_pages(world,route,arm)
                row = observe(out/arm/(g+'.binding.json'), [world['target'],pages,proposals,variant,report],
                              lambda:reconcile(world['target'],pages,proposals,variant=variant),
                              lambda result:all(result.get(k,[])==report[k] for k in ('claims','unknown')))
                measurements.append(dict(group=g,arm=arm,operation='binding',**row))
    if measurements:
        from scripts.v5_trial_costs import write_csv
        write_csv(ROOT/'artifacts/paper/v5'/split/'program_compute.csv', measurements)
    return measurements


if __name__=='__main__':
    for split in sys.argv[1:]:
        print(json.dumps({'split':split,'observed_and_reproduced_steps':len(profile(split))}))
