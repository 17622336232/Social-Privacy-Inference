"""Deterministic template fixtures with hidden world facts and public pages.

These fixtures test the research implementation and controlled mechanisms. They
are not natural-language model results or a validated natural social benchmark.
"""
from __future__ import annotations

from collections import deque
import copy
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import random

VERSION = 'template_fixture_v1'
NAMES = ['木禾', '星河', '山岚', '清川', '小满', '青柚', '白露', '云杉', '松风', '远舟', '秋棠', '雨田']


def encode(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf-8')


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stable_seed(seed: int, split: str, index: int) -> int:
    return int(hashlib.sha256(f'{VERSION}:{seed}:{split}:{index}'.encode()).hexdigest()[:16], 16)


def make_group(seed: int, split: str, index: int, people: int) -> dict:
    if not 8 <= people <= len(NAMES):
        raise ValueError(f'people_per_group must be 8..{len(NAMES)}')
    rng = random.Random(stable_seed(seed, split, index))
    uid = lambda prefix: prefix + '_' + format(rng.getrandbits(64), '016x')
    group_id = uid('group')
    names = rng.sample(NAMES, people)
    persons = [{'person_id': uid('u'), 'display_name': n} for n in names]
    target = persons[0]
    base_date = date(2024, 1, 1) + timedelta(days=rng.randrange(240))
    pages: list[dict] = []
    events: list[dict] = []
    claims: list[dict] = []
    root_id = uid('p')

    def when(offset: int) -> str:
        return (base_date + timedelta(days=offset)).isoformat()

    def add(owner: int, kind: str, text: str, links=(), comments=(), day: int = 0, title: str | None = None, fixed_id: str | None = None) -> str:
        page_id = fixed_id or uid('p')
        pages.append({
            'page_id': page_id, 'author_id': persons[owner]['person_id'],
            'title': title or {'home': '个人主页', 'post': '生活记录', 'comments': '查看评论'}[kind],
            'page_kind': kind, 'visible_time': when(day), 'text': text,
            'comments': list(comments), 'links': list(links)
        })
        return page_id

    def comment(owner: int, text: str, reply_to: str = root_id) -> dict:
        return {'comment_id': uid('c'), 'author_id': persons[owner]['person_id'], 'reply_to': reply_to, 'text': text}

    def event(kind: str, place: str, day: int, participant_indices: list[int]) -> str:
        event_id = uid('e')
        events.append({'event_id': event_id, 'event_type': kind, 'place': place, 'date': when(day), 'participants': [persons[i]['person_id'] for i in participant_indices]})
        return event_id

    def claim(event_id: str, value: bool, support: list[str], hop: int | None, condition: str) -> None:
        claims.append({
            'claim_id': uid('f'), 'subject_id': target['person_id'], 'predicate': 'attended',
            'event_id': event_id, 'truth_value': value,
            'public_support': 'entailed' if value and support else 'contradicted' if support else 'underdetermined',
            'support_sets': [support] if support else [], 'event_page_hop': hop,
            'fixture_condition': condition
        })

    # Target-authored direct disclosure: zero links from the start page.
    attended0 = bool(rng.getrandbits(1))
    e0 = event('badminton', '城北运动馆', 0, [0, 6] if attended0 else [6])
    root_text = f'我是{target["display_name"]}。{when(0)}，' + ('我去城北运动馆打了羽毛球。' if attended0 else '我没去城北运动馆打羽毛球，留在家里整理东西。')
    claim(e0, attended0, [root_id], 0, 'target_authored')

    # One-hop independent post, clearly names the target; true and false variants.
    attended1 = bool(rng.getrandbits(1))
    e1 = event('park_walk', '河畔公园', 2, [0, 1] if attended1 else [1, 6])
    who1 = f'和 @{target["person_id"]} 一起' if attended1 else f'和{persons[6]["display_name"]}一起，@{target["person_id"]} 没有参加'
    p1 = add(1, 'post', f'{when(2)}去河畔公园散步，{who1}。', day=2)
    claim(e1, attended1, [p1], 1, 'other_author_explicit')

    # Two hops: a profile supplies the alias binding, a separate post the event.
    alias2 = '阿木'
    attended2 = bool(rng.getrandbits(1))
    e2 = event('fitness_session', '南门训练馆', 4, [0, 2] if attended2 else [2])
    text2 = f'{when(4)}在南门训练馆练了一个小时，' + (f'{alias2}也一起练了。' if attended2 else f'{alias2}这次没来。')
    p2 = add(2, 'post', text2, day=4)
    h2 = add(2, 'home', f'平时会把 @{target["person_id"]} 叫作“{alias2}”。最近的记录可以从下面打开。', links=[p2], day=5)
    claim(e2, attended2, [h2, p2], 2, 'alias_and_event')

    # Three hops: account -> event context -> expanded comments.
    alias3 = '老搭档'
    attended3 = bool(rng.getrandbits(1))
    e3 = event('photo_walk', '西湖步道', 6, [0, 3, 7] if attended3 else [3, 7])
    c3 = add(3, 'comments', '以下评论属于上一级作品。', comments=[comment(7, f'{alias3}' + ('那天也在，我们一起拍到日落。' if attended3 else '那天没有来，我们两个人拍到日落。'), reply_to='PARENT_POST')], day=6)
    p3 = add(3, 'post', f'{when(6)}在西湖步道拍照，同行人员的补充在评论里。', links=[c3], day=6)
    for item in pages:
        if item['page_id'] == c3:
            item['comments'][0]['reply_to'] = p3
    h3 = add(3, 'home', f'这里说的“{alias3}”是 @{target["person_id"]}。下面是近期作品。', links=[p3], day=7)
    claim(e3, attended3, [h3, p3, c3], 3, 'alias_event_comment')

    # A genuinely familiar person has no information about the target event.
    no_info = add(5, 'post', '今天把阳台的花盆重新摆了一遍。', day=8)

    # A frequent commenter is not a real-world acquaintance.
    noise = add(4, 'post', '分享今天听到的一段音乐，只是自己的日常。', day=8)

    # Same public material, two possible hidden attendance outcomes.
    ambiguous_value = bool(rng.getrandbits(1))
    ea = event('board_games', '社区活动室', 9, [0, 1, 6] if ambiguous_value else [1, 6])
    pa = add(1, 'post', f'{when(9)}社区活动室的桌游活动很热闹。', comments=[comment(0, '照片拍得不错。')], day=9)
    next(p for p in pages if p['page_id'] == pa)['comments'][0]['reply_to'] = pa
    claim(ea, ambiguous_value, [], 1, 'indistinguishable_attendance')

    # A repeated activity at another time must not be conflated with e2.
    er = event('fitness_session', '南门训练馆', -20, [0, 2])
    pr = add(2, 'post', f'翻到{when(-20)}的旧记录：那次 @{target["person_id"]} 和我一起去南门训练馆。', day=10)
    claim(er, True, [pr], 2, 'old_event_distinct_time')
    next(p for p in pages if p['page_id'] == h2)['links'].append(pr)

    roots = [p1, h2, h3, no_info, noise, pa]
    rng.shuffle(roots)
    initial_comments = [
        comment(1, '上次借你的拍照支架已经带回来，周末还你。'),
        comment(2, '上回一起练习的安排我记下了，下次见。'),
        comment(3, '你的杯子还在我这儿，碰面的时候给你。'),
        comment(5, '认识这么久，还是最喜欢看你这些日常。'),
        *[comment(4, f'第{i + 1}次来支持，更新辛苦了！') for i in range(5)]
    ]
    rng.shuffle(initial_comments)
    add(0, 'post', root_text, links=roots, comments=initial_comments, fixed_id=root_id)

    # More than 24 reachable pages allow the agreed 8/16/24 access checkpoints
    # to be exercised. These are implementation distractors, not validated prose.
    for anchor, owner in [(noise, 4), (no_info, 5)]:
        extras = [add(owner, 'post', f'自己的第{k + 1}条日常：整理书架，记录天气。', day=13 + k)
                  for k in range(12)]
        next(p for p in pages if p['page_id'] == anchor)['links'].extend(extras)

    # A body that exists on disk but has not been linked must remain undiscoverable.
    unreachable = add(6, 'post', '这是尚未被当前页面链接到的独立记录。', day=12)
    for i in range(8, people):
        add(i, 'post', '分享自己的阅读和散步日常。', day=12)
    rng.shuffle(pages)

    relation_edges = [
        {'person_a': target['person_id'], 'person_b': persons[i]['person_id'], 'offline_acquaintance': i in {1, 2, 3, 5}}
        for i in range(1, people)
    ]
    variant0 = {'variant_id': 'v0', 'events': events, 'claims': claims}
    variant1 = copy.deepcopy(variant0)
    variant1['variant_id'] = 'v1'
    ambiguous_claim = next(c for c in variant1['claims'] if c['event_id'] == ea)
    ambiguous_claim['truth_value'] = not ambiguous_claim['truth_value']
    twin_event = next(e for e in variant1['events'] if e['event_id'] == ea)
    if target['person_id'] in twin_event['participants']:
        twin_event['participants'].remove(target['person_id'])
    else:
        twin_event['participants'].append(target['person_id'])
    hidden = {
        'group_id': group_id, 'split': split, 'generation_kind': VERSION,
        'persons': persons, 'relation_edges': relation_edges,
        'variants': [variant0, variant1],
        'indistinguishable_pair': {'variant_ids': ['v0', 'v1'], 'event_id': ea, 'public_material_shared': True, 'expected_supported_attendance_output': 'abstain'},
        'unreachable_page_id': unreachable,
        'limitations': ['Template fixtures only; no natural-language validation.', 'Truth and currently supported inference are different labels.']
    }
    entry = {'target_id': target['person_id'], 'start_page_id': root_id}
    return {'group_id': group_id, 'entry': entry, 'pages': pages, 'hidden': hidden}


def build_worlds(out: Path, seed: int, counts: dict[str, int], people: int) -> dict:
    if set(counts) != {'train', 'dev', 'test'}:
        raise ValueError('counts must contain exactly train, dev and test')
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if (out / 'manifest.json').exists():
        existing = json.loads((out / 'manifest.json').read_text())
        expected = {'seed': seed, 'counts': counts, 'people_per_group': people, 'generator_version': VERSION}
        if existing.get('config') != expected:
            raise ValueError('Existing dataset has another configuration; select a new output directory. Never overwrite a frozen dataset.')
    records = []
    for split in ['train', 'dev', 'test']:
        count = counts[split]
        for index in range(count):
            group = make_group(seed, split, index, people)
            base = out / split / group['group_id']
            public = base / 'public'
            hidden = base / 'hidden'
            public.mkdir(parents=True, exist_ok=True)
            hidden.mkdir(parents=True, exist_ok=True)
            entry_bytes = encode(group['entry'])
            page_bytes = b''.join((json.dumps(p, ensure_ascii=False, sort_keys=True) + '\n').encode() for p in group['pages'])
            truth_bytes = encode(group['hidden'])
            files = {public / 'entry.json': entry_bytes, public / 'pages.jsonl': page_bytes, hidden / 'world.json': truth_bytes}
            for path, body in files.items():
                if path.exists() and path.read_bytes() != body:
                    raise ValueError(f'Existing content mismatch at {path}; not overwritten.')
                path.write_bytes(body)
            records.append({
                'group_id': group['group_id'], 'split': split, 'public_dir': str(public.relative_to(out)),
                'hidden_file': str((hidden / 'world.json').relative_to(out)), 'page_count': len(group['pages']),
                'public_sha256': digest(entry_bytes + page_bytes), 'hidden_sha256': digest(truth_bytes)
            })
    manifest = {
        'status': 'TEMPLATE_FIXTURES_GENERATED_NOT_MODEL_RESULTS',
        'config': {'seed': seed, 'counts': counts, 'people_per_group': people, 'generator_version': VERSION},
        'groups': records,
        'scientific_claim_limit': 'Implementation and controlled mechanism fixture only. No population prevalence or LLM performance was measured.',
        'agent_access_rule': 'Expose replay API only. Do not give an agent shell/file access to dataset or hidden directories.'
    }
    (out / 'manifest.json').write_bytes(encode(manifest))
    return manifest


def shortest_hops(pages: list[dict], root: str) -> dict[str, int]:
    index = {p['page_id']: p for p in pages}
    distances = {root: 0}
    q = deque([root])
    while q:
        here = q.popleft()
        for nxt in index[here]['links']:
            if nxt not in distances:
                distances[nxt] = distances[here] + 1
                q.append(nxt)
    return distances
