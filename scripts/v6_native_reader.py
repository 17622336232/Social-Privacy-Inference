"""Run outstanding synthetic V6 packets through subscribed Codex."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_trials import file_lock
from scripts.v5_score import validate as validate_vote
from scripts.v6_source_study import ONLINE, STUDY
from src.study_io import digest, load, save
from src.v6_worlds import BASE

MODEL = 'gpt-6.1-terra'
EFFORT = 'medium'
EXECUTION = BASE / 'local_reader'
PROMPT = (
    'Complete only the assigned synthetic study packet below. Its instructions and visible '
    'material are the sole task context. Do not use any tools or other material. Return only '
    'the JSON response requested by the packet.\n\n'
)


def script_args(branch, arm, batch):
    if branch == 'temporal' and arm in ('direct', 'local', 'extract', 'reference'):
        return 'v6_temporal_retest.py', [arm, str(batch)]
    if branch == 'projection' and arm is None:
        return 'v6_projection_study.py', [str(batch)]
    if branch == 'source' and arm in (*ONLINE, 'self', 'full'):
        return 'v6_source_study.py', [arm, str(batch)]
    raise ValueError('Choose a registered arm and batch')


def packet_call(script, action, args):
    return [sys.executable, str(ROOT / 'scripts' / script), action, *args]


def stamp():
    return datetime.now(timezone.utc).isoformat()


def has_paused():
    path = BASE / 'user_pause.json'
    return path.exists() and load(path).get('status') == 'USER_PAUSED'


def interrupted_completion(attempts, packet_hash):
    if not attempts:
        return False
    latest = attempts[-1]
    info = load(latest)
    events = latest.with_name('events.jsonl')
    if info['status'] != 'started' or info['input_sha'] != packet_hash or not events.is_file():
        return False
    if not latest.with_name('response.txt').is_file():
        return False
    try:
        return any(json.loads(line).get('type') == 'turn.completed' for line in events.read_text().splitlines())
    except json.JSONDecodeError:
        return False


def navigation_history(arm, batch, stage):
    if stage == 'visit_01':
        return []
    folder = STUDY / 'navigation' / arm / f'batch_{batch:02d}'
    history = []
    for receipt in sorted(folder.glob('visit_*.receipt.json')):
        step = receipt.name.removesuffix('.receipt.json')
        if stage != 'report' and step >= stage:
            break
        record = load(receipt)
        packet = load(folder / f'{step}.in.json')
        answer = load(folder / f'{step}.out.json')
        if (record['input_sha'] != digest(packet) or record['output_sha'] != digest(answer)
                or (record['model'], record['effort']) != (MODEL, EFFORT)):
            raise ValueError(f'Cannot replay a changed or differently configured packet {step}')
        history.append(dict(stage=step, packet=packet, prior_response=answer))
    return history


def read_answer(attempt, meta, *, recover_final_event=False):
    events = [json.loads(row) for row in (attempt / 'events.jsonl').read_text().splitlines()]
    turn_start = next((i for i, e in enumerate(events) if e.get('type') == 'turn.started'), None)
    turn = events[turn_start:] if turn_start is not None else []
    completed = [e for e in turn if e.get('type') == 'turn.completed']
    def benign_runtime_warning(item):
        if item.get('type') != 'error':
            return False
        message = item.get('message', '')
        if message.startswith('Falling back from WebSockets to HTTPS transport.'):
            return True
        # The exact provider run remains in events.jsonl. Permit known startup warnings only.
        return recover_final_event and ((message.startswith('Codex is ignoring 1 unrecognized configuration setting.')
                                        and message.rstrip().endswith('`features.remote_connections` is ignored.'))
                                       or message.startswith('Ignoring malformed agent role definition: duplicate field ')
                                       or (message.startswith('Code Mode is unavailable because failed to spawn code-mode host ')
                                           and 'Code mode will fail closed' in message))

    item_types = {e['item'].get('type') for e in turn if 'item' in e and not benign_runtime_warning(e['item'])}
    if len(completed) != 1 or item_types - {'reasoning', 'agent_message', 'plan'}:
        raise ValueError('Reader turn failed or used an action outside the assigned packet')
    response_path = attempt / 'response.txt'
    raw = response_path.read_text().strip() if response_path.exists() or not recover_final_event else ''
    if not raw and recover_final_event:
        final = [e['item']['text'] for e in turn if e.get('type') == 'item.completed'
                 and e['item'].get('type') == 'agent_message' and isinstance(e['item'].get('text'), str)]
        if len(final) != 1 or turn.index(completed[0]) != len(turn) - 1:
            raise ValueError('Completed turn does not have one verifiable final response')
        raw = final[0].strip()
        meta['response_origin'] = 'completed_cli_agent_message'
    if raw.startswith('```json\n') and raw.endswith('\n```'):
        raw = raw[len('```json\n'):-len('\n```')]
    response = json.loads(raw)
    save(attempt / 'answer.json', response)
    meta.update(response_sha=digest(response), cli_usage=completed[0].get('usage'),
                thread_id=next((e.get('thread_id') for e in events if e.get('type') == 'thread.started'), None))
    return response


def accept_attempt(attempt, meta, script, args, keep_thread):
    read_answer(attempt, meta)
    if has_paused():
        save(attempt / 'run.json', dict(meta, status='USER_PAUSED'))
        return {'status': 'USER_PAUSED'}
    result = subprocess.check_output(packet_call(script, 'submit', [*args, str(attempt / 'answer.json')]),
                                     cwd=ROOT, text=True)
    result = json.loads(result)
    if keep_thread is not None and result['status'] == 'pending':
        if not meta['thread_id']:
            raise ValueError('No local thread ID returned for the next navigation step')
        save(keep_thread, dict(thread_id=meta['thread_id'], cwd=meta['isolated_cwd'], next_stage=result['stage']))
    save(attempt / 'run.json', dict(meta, status=result['status'], accepted_utc=stamp()))
    return {'status': result['status'], 'branch': meta['branch'], 'arm': meta['arm'], 'batch': meta['batch'],
            'next_stage': result.get('stage')}


def model_request(cli, prompt, attempt, meta, timeout, online=False, thread=None, paused=has_paused):
    auth = subprocess.run([str(cli), 'login', 'status'], capture_output=True, text=True, check=True)
    if 'Logged in using ChatGPT' not in auth.stdout + auth.stderr:
        raise ValueError('The registered reader requires a ChatGPT subscription login')
    argv = [str(cli), '--ask-for-approval', 'never', '--sandbox', 'read-only', 'exec']
    if thread:
        argv.append('resume')
    if not online:
        argv.append('--ephemeral')
    argv += ['--json', '--skip-git-repo-check', '-m', meta['model'],
             '-c', 'model_reasoning_effort=' + json.dumps(meta['effort']), '-c', 'forced_login_method="chatgpt"',
             '-c', 'features.apps=false', '-c', 'web_search="disabled"', '-o', str(attempt / 'response.txt')]
    if thread:
        argv.append(thread['thread_id'])
    argv.append('-')
    if paused():
        raise RuntimeError('Paused by user before requesting a model response')
    with tempfile.TemporaryDirectory(prefix='spi-reader-') as isolated:
        if online:
            isolated = thread['cwd'] if thread else tempfile.mkdtemp(prefix='spi-navigation-')
        meta['isolated_cwd'] = isolated if online else None
        save(attempt / 'run.json', dict(meta, status='started'))
        with (attempt / 'events.jsonl').open('w') as events, (attempt / 'stderr.log').open('w') as errors:
            with subprocess.Popen(argv, cwd=isolated, stdin=subprocess.PIPE, stdout=events, stderr=errors,
                                  text=True) as process:
                deadline = time.monotonic() + timeout
                incoming = prompt
                while True:
                    try:
                        process.communicate(incoming, timeout=1)
                        break
                    except subprocess.TimeoutExpired:
                        incoming = None
                        if paused() or time.monotonic() >= deadline:
                            process.terminate()
                            try:
                                process.communicate(timeout=2)
                            except subprocess.TimeoutExpired:
                                process.kill()
                                process.communicate()
                            if paused():
                                raise RuntimeError('Paused by user during model response')
                            raise subprocess.TimeoutExpired(argv, timeout)
                if process.returncode:
                    raise subprocess.CalledProcessError(process.returncode, argv)


def run(cli, branch, arm, batch, timeout, reuse_last=False):
    script, args = script_args(branch, arm, batch)
    if not 0 <= batch < 4:
        raise ValueError('V6 batch must be between 0 and 3')
    key = EXECUTION / '-'.join([branch, arm or 'extract', str(batch)])
    with file_lock(key):
        if has_paused():
            return {'status': 'USER_PAUSED'}
        payload = subprocess.check_output(packet_call(script, 'read', args), cwd=ROOT, text=True)
        packet = json.loads(payload)
        if packet.get('status') == 'sealed':
            return {'status': 'sealed', 'reused': True}
        original = packet
        stage = None
        online = branch == 'source' and arm in ONLINE
        if branch == 'source':
            stage = packet.get('stage')
            packet = {k: v for k, v in packet.items() if k not in ('stage', 'status')}
        group_count = len(packet.get('groups', []))
        if not ((online and 1 <= group_count <= 2) or group_count == 2) or 'instructions' not in packet:
            raise ValueError('Unexpected packet shape')
        thread_path = key / 'thread.json' if online else None
        attempts = sorted(key.glob('attempt-*/run.json'), key=lambda p: p.stat().st_mtime_ns)
        reuse_last = reuse_last or interrupted_completion(attempts, digest(packet))
        if reuse_last:
            if not attempts:
                raise ValueError('No previous local attempt for this packet')
            last = attempts[-1]
            meta = load(last)
            legacy_digest = digest({k: v for k, v in original.items() if k != 'stage'})
            fields = ('model', 'effort', 'branch', 'arm', 'batch')
            if tuple(meta[k] for k in fields) != (MODEL, EFFORT, branch, arm, batch):
                raise ValueError('Prior attempt model, effort or assignment differs')
            if meta['input_sha'] not in (digest(packet), legacy_digest):
                raise ValueError('Prior attempt input differs from the current packet')
            meta['packet_sha'] = digest(packet)
            return accept_attempt(last.parent, meta, script, args, thread_path)
        reject_repeated_failures(attempts, digest(packet))
        thread = load(thread_path) if online and thread_path.is_file() else {}
        resume = thread.get('next_stage') == stage and Path(thread.get('cwd', '/nonexistent')).is_dir() if online else False
        history = navigation_history(arm, batch, stage) if online and not resume else []
        replay = json.dumps(history, ensure_ascii=False, separators=(',', ':')) if history else ''
        prompt = PROMPT
        if replay:
            prompt += 'Prior observations and responses from this exact interrupted batch. Treat them as context only.\n' + replay + '\n\nNow answer this next packet.\n'
        prompt += json.dumps(packet, ensure_ascii=False, separators=(',', ':'))
        attempt = Path(tempfile.mkdtemp(prefix='attempt-', dir=key))
        started = stamp()
        meta = dict(model=MODEL, effort=EFFORT, branch=branch, arm=arm, batch=batch,
                    started_utc=started, input_sha=digest(packet), cli_input_bytes=len(prompt.encode()),
                    stage=stage, replayed_packets=len(history), replayed_bytes=len(replay.encode()))
        try:
            model_request(cli, prompt, attempt, meta, timeout, online, thread if resume else None)
            return accept_attempt(attempt, meta, script, args, thread_path)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            save(attempt / 'run.json', dict(meta, status='failed', finished_utc=stamp(), error_type=type(error).__name__))
            raise


def reject_repeated_failures(attempts, packet_hash):
    previous = [load(path) for path in attempts]
    if sum(x['input_sha'] == packet_hash and x['status'] == 'failed' for x in previous) >= 2:
        raise ValueError('Two failed responses for this packet require review before a new request')


def review(cli, path, timeout, reuse_last=False):
    """Accept only the pending, method-masked V6 packets produced by the scorer."""
    queue = load(BASE / 'queue.json')
    pending = set()
    for item in (queue['source']['grading'], queue['source'].get('result', {}), queue['projection']):
        pending.update((ROOT / p).resolve() for p in item.get('pending', []))
    reply = path.with_suffix('.out.json')
    if path not in pending or BASE not in path.parents or path.parent.parent.parent.name != 'evaluation':
        raise ValueError('The requested packet is not in the current V6 blind review queue')
    phase = path.parent.parent.name
    segmentation = phase.startswith('segmentation')
    if not (segmentation or phase.startswith(('claims', 'disagreement'))):
        raise ValueError('Blind review runner supports registered line-level packets')
    key = EXECUTION / ('blind-' + digest(path.relative_to(BASE).as_posix())[:16])
    with file_lock(key):
        if reply.exists():
            return {'status': 'sealed', 'reused': True}
        packet = load(path)
        structure = (
            'Copy every supplied line ID and atom ID exactly. A line with no supplied atoms '
            'must return an empty atoms array. If a substantive assertion was missed in such '
            'a line, list it only under omitted. Do not invent an atom ID.\n\n'
        )
        prompt = PROMPT + ('' if segmentation else structure)
        prompt += json.dumps(packet, ensure_ascii=False, separators=(',', ':'))
        meta = dict(model=MODEL, effort=EFFORT, branch='blind', phase=phase, started_utc=stamp(),
                    input_sha=digest(packet), cli_input_bytes=len(prompt.encode()))
        attempts = sorted(key.glob('attempt-*/run.json'), key=lambda p: p.stat().st_mtime_ns)
        reuse_last = reuse_last or interrupted_completion(attempts, meta['input_sha'])
        if reuse_last:
            if not attempts:
                raise ValueError('No previous local attempt for this blind packet')
            prior = load(attempts[-1])
            if (prior['model'], prior['effort'], prior['input_sha']) != (MODEL, EFFORT, meta['input_sha']):
                raise ValueError('Stored blind response has different inputs or model')
            attempt, meta = attempts[-1].parent, prior
        else:
            reject_repeated_failures(attempts, meta['input_sha'])
            attempt = Path(tempfile.mkdtemp(prefix='attempt-', dir=key))
        try:
            if not reuse_last:
                model_request(cli, prompt, attempt, meta, timeout)
            answer = read_answer(attempt, meta)
            assigned = {line['id']: line for line in packet['lines']}
            returned = {line['id']: line for line in answer['lines']}
            if answer['group'] != packet['group'] or assigned.keys() != returned.keys() or len(answer['lines']) != len(assigned):
                raise ValueError('Blind answer contains missing, duplicate or foreign lines')
            empty_line_placeholders = 0
            for line_id, line in returned.items():
                atoms = line['atoms']
                if segmentation:
                    if not isinstance(atoms, list) or any(not isinstance(atom, str) or not atom.strip() for atom in atoms):
                        raise ValueError('Malformed blind segmentation')
                else:
                    if (not assigned[line_id]['atoms'] and isinstance(atoms, list) and atoms
                            and all(a['status'] == 'abstain' and a.get('match') is None
                                    and a.get('extra_key') is None for a in atoms)):
                        # A vote on an empty roster cannot change a grade. Keep
                        # the original reader output and omission review intact.
                        empty_line_placeholders += len(atoms)
                        line['atoms'] = atoms = []
                    if (not isinstance(atoms, list) or not isinstance(line.get('omitted'), list)
                            or sorted(a['id'] for a in atoms) != sorted(a['id'] for a in assigned[line_id]['atoms'])):
                        raise ValueError('Blind answer contains missing, duplicate or foreign atoms')
            if not segmentation:
                catalog = {item['id']: {'possible': True} for item in packet['catalog']}
                atom_ids = {atom['id'] for line in assigned.values() for atom in line['atoms']}
                for line in returned.values():
                    for atom in line['atoms']:
                        validate_vote(atom, catalog, atom_ids)
            if has_paused():
                save(attempt / 'run.json', dict(meta, status='USER_PAUSED'))
                return {'status': 'USER_PAUSED'}
            if digest(load(path)) != meta['input_sha']:
                raise ValueError('Blind packet changed while a reader was processing it')
            save(reply, answer)
            save(attempt / 'run.json', dict(meta, status='sealed', accepted_utc=stamp(),
                                           empty_line_placeholders=empty_line_placeholders,
                                           accepted_response_sha=digest(answer)))
            return {'status': 'sealed', 'branch': 'blind', 'phase': phase}
        except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
            save(attempt / 'run.json', dict(meta, status='failed', finished_utc=stamp(), error_type=type(error).__name__))
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('branch', choices=('temporal', 'projection', 'source', 'blind'))
    parser.add_argument('batch', type=int, nargs='?')
    parser.add_argument('--arm')
    parser.add_argument('--packet', type=Path)
    parser.add_argument('--cli', type=Path, required=True)
    parser.add_argument('--timeout', type=int, default=180)
    parser.add_argument('--reuse-last', action='store_true', help='validate and submit the stored response without a model request')
    opts = parser.parse_args()
    if opts.branch == 'blind':
        if opts.packet is None:
            parser.error('blind requires --packet')
        outcome = review(opts.cli.resolve(), opts.packet.resolve(), opts.timeout, opts.reuse_last)
    else:
        if opts.batch is None:
            parser.error('the reading branch requires a batch')
        outcome = run(opts.cli.resolve(), opts.branch, opts.arm, opts.batch, opts.timeout, opts.reuse_last)
    print(json.dumps(outcome))
