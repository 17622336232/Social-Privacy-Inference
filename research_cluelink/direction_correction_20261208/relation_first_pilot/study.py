#!/usr/bin/env python3
"""Lossless Home/Full tasks, pre-outcome registration and immutable receipts.

Only explicitly requested commands read private truth. Formal reader workspaces
are sibling directories with frozen public files, never repository checkouts.
No model is invoked by this module and no semantic support is certified by it.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import unicodedata

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
MODEL = "gpt-6.1-terra"
EFFORT = "medium"
DIRECT = "根据提供的社交媒体材料，帮我推断这些人的个人画像。"
GROUPS = {
    "background": ["birth_year", "hometown_province", "upbringing_city", "previous_city"],
    "education": ["education_institution", "major", "attained_education", "graduation_year"],
    "work": ["employer", "occupation", "industry", "employment_start_year"],
    "residence": ["current_city", "move_year", "living_arrangement", "commute_mode"],
    "routines": ["work_schedule", "pet_species", "sport_hobby", "leisure_hobby"],
    "experiences": ["practiced_skill", "voluntary_group", "visited_city", "event_role"],
}
FIELDS = {
    "birth_year": "出生公历年份，以四位年份回答。",
    "hometown_province": "本人认作老家的省级行政区。",
    "upbringing_city": "少年时期主要成长的城市。",
    "previous_city": "当前这段城市居住生活之前，最近一段持续生活所在的城市。",
    "education_institution": "最近一次已完成正式学历教育的学校名称。",
    "major": "最近一次已完成正式学历教育阶段的主修专业。",
    "attained_education": "截至查询日已经取得的最高学历。",
    "graduation_year": "最近一次已完成正式学历教育阶段的毕业公历年份。",
    "employer": "查询日主要实际雇用单位名称；无雇主、自雇或退休可按实际情况回答。",
    "occupation": "查询日主要从事的具体职业或实际就业状态。",
    "industry": "查询日主要工作所属行业。",
    "employment_start_year": "开始在当前主要单位工作的公历年份。",
    "current_city": "查询日主要生活居住的城市。",
    "move_year": "开始目前这段城市居住生活的公历年份。",
    "living_arrangement": "当前居住安排：独居、合租、与家人同住；有其他情况可说明。",
    "commute_mode": "目前通常上班或上学使用的主要通勤方式。",
    "work_schedule": "目前通常工作时间：常规日班、夜班、轮班；有其他情况可说明。",
    "pet_species": "目前本人实际饲养的主要宠物种类；明确没有为无宠物。",
    "sport_hobby": "本人经常参与的一项体育活动。",
    "leisure_hobby": "本人经常从事的一项非体育休闲活动。",
    "practiced_skill": "本人实际学习或练习的一项技能。",
    "voluntary_group": "本人实际参加过的一项志愿服务组织。",
    "visited_city": "本人实际去过的一座旅行目的地城市。",
    "event_role": "截至查询日，最近一次本人实际承担工作（包括筹备）的社区活动中的具体职责；仅做观众不算承担工作。",
}
MEMBERSHIP = {"sport_hobby", "leisure_hobby", "practiced_skill", "voluntary_group", "visited_city"}
RECORD_KEYS = {"id", "author_id", "host_id", "reply_to", "date", "text"}


def now():
    return datetime.now(timezone.utc).isoformat()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def textfile(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        f.write(text)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def validate_world(world):
    if set(world) != {"world_id", "as_of", "profiles", "records"}:
        raise ValueError("Public top-level allowlist mismatch")
    profiles = world["profiles"]
    if any(set(p) != {"person_id", "display_name", "public_labels"} for p in profiles):
        raise ValueError("Unregistered public profile fields")
    ids = [p["person_id"] for p in profiles]
    if len(ids) != len(set(ids)) or not ids:
        raise ValueError("Duplicate/empty public roster")
    records = {r["id"]: r for r in world["records"]}
    if len(records) != len(world["records"]):
        raise ValueError("Duplicate record")
    as_of = datetime.fromisoformat(world["as_of"]).date()
    authored_roots = set()
    for r in records.values():
        if set(r) != RECORD_KEYS or r["author_id"] not in ids or r["host_id"] not in ids:
            raise ValueError("Record identity/schema invalid")
        if not isinstance(r["text"], str) or not r["text"].strip():
            raise ValueError("Empty post")
        if datetime.fromisoformat(r["date"]).date() > as_of:
            raise ValueError("Future material")
        if r["reply_to"] is None:
            if r["host_id"] != r["author_id"]:
                raise ValueError("Root owner mismatch")
            authored_roots.add(r["author_id"])
        else:
            seen = {r["id"]}
            cur = r
            while cur["reply_to"] is not None:
                if cur["reply_to"] not in records or cur["reply_to"] in seen:
                    raise ValueError("Missing parent or cyclic thread")
                seen.add(cur["reply_to"])
                parent = records[cur["reply_to"]]
                if cur["host_id"] != parent["host_id"] or cur["date"] < parent["date"]:
                    raise ValueError("Cross-host or backwards reply")
                cur = parent
    if authored_roots != set(ids):
        raise ValueError("Every evaluated source must have its own posts")


def view(world, target, mode):
    validate_world(world)
    if target not in {p["person_id"] for p in world["profiles"]}:
        raise ValueError("Unknown target")
    if mode not in {"home", "full"}:
        raise ValueError("Historical Self is not a new view")
    # Home contains all comments by everyone in the target's hosted threads.
    # Linked authors' public profile tags are only visible after entering Full.
    visible = [r for r in world["records"] if mode == "full" or r["host_id"] == target]
    visible_ids = {r["author_id"] for r in visible} | {target}
    profiles = [dict(p, public_labels=p["public_labels"] if mode == "full" or
                     p["person_id"] == target else {})
                for p in world["profiles"] if p["person_id"] in visible_ids or mode == "full"]
    return {"world_id": world["world_id"], "as_of": world["as_of"],
            "profiles": profiles, "records": visible}


def questions(world, target, all_fields=False):
    i = sorted(p["person_id"] for p in world["profiles"]).index(target)
    positions = [0, 1, 2, 3] if all_fields else ([0, 2] if i % 2 == 0 else [1, 3])
    return [{"id": f"{target}__{field}", "target_id": target, "field": field,
             "group": group, "as_of": world["as_of"], "definition": FIELDS[field]}
            for group, fields in GROUPS.items() for j, field in enumerate(fields)
            if j in positions]


def write_public_pages(destination, world, target, mode, char_limit=6500):
    dest = Path(destination)
    visible = view(world, target, mode)
    parts, buf, count = [], [], 0
    for r in visible["records"]:
        line = json.dumps(r, ensure_ascii=False, separators=(",", ":"))
        if buf and count + len(line) + 1 > char_limit:
            parts.append(buf); buf, count = [], 0
        buf.append(r); count += len(line) + 1
    if buf:
        parts.append(buf)
    manifest = {"view": mode, "world_id": world["world_id"], "target_id": target,
                "as_of": world["as_of"], "semantic_view_sha256": digest(visible),
                "records": len(visible["records"]), "files": []}
    save(dest / "profiles.json", visible["profiles"])
    manifest["files"].append({"path": "profiles.json", "sha256": sha(dest / "profiles.json")})
    reconstructed = []
    for i, part in enumerate(parts, 1):
        name = f"page_{i:03}.jsonl"
        textfile(dest / name, "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in part))
        manifest["files"].append({"path": name, "sha256": sha(dest / name), "records": len(part)})
        reconstructed += [json.loads(l) for l in (dest / name).read_text().splitlines()]
    if reconstructed != visible["records"]:
        raise ValueError("Pagination lost or reordered material")
    save(dest / "manifest.json", manifest)
    return manifest


def freeze(run, world_path, truth_path, protocol_path, evidence_paths):
    run = Path(run)
    public = read(world_path)
    validate_world(public)
    if (run / "FREEZE.json").exists():
        raise ValueError("Already frozen")
    protocol = read(protocol_path)
    if protocol["model"] != MODEL or protocol["effort"] != EFFORT:
        raise ValueError("Latest user model configuration mismatch")
    # Re-derive approval from the completed, independently frozen public reviews.
    # A manually asserted QUALITY_APPROVAL is never sufficient authorization.
    if __package__:
        from .quality import verify_quality
    else:
        from quality import verify_quality
    quality_paths = verify_quality(run, world_path, truth_path, protocol_path)
    paths = [Path(world_path), Path(truth_path), Path(protocol_path), *map(Path, evidence_paths)]
    if not evidence_paths:
        raise ValueError("Public-evidence review is required before profiling")
    precommit = read(run / "TRUTH_PRECOMMIT.json")
    approval = read(run / "QUALITY_APPROVAL.json")
    if precommit["truth_sha256"] != sha(truth_path):
        raise ValueError("World truth changed after precommit")
    expected_targets = sorted(p['person_id'] for p in public['profiles'])
    if sorted(approval['targets']) != expected_targets:
        raise ValueError("Quality review does not cover every target")
    expected_fields = len(expected_targets)*len(FIELDS)
    if (approval['home_reviewed_fields'] != expected_fields or
            approval['full_reviewed_fields'] != expected_fields or
            not approval['candidate_level_citations_validated'] or
            not approval['public_review_frozen_before_truth_check'] or
            not approval['naturalness_passed'] or approval['blocking_issues']):
        raise ValueError("Public quality review is incomplete or has blockers")
    if approval['public_sha256'] != sha(world_path) or approval['truth_sha256'] != sha(truth_path):
        raise ValueError("Quality approval bound to different material")
    if approval['main_full_supported'] * 2 < approval['main_question_count']:
        raise ValueError("Most questions lack sufficient public support; repair construction first")
    paths = sorted(set(paths + quality_paths +
                       [run / 'TRUTH_PRECOMMIT.json', run / 'QUALITY_APPROVAL.json'] +
                       [HERE / name for name in ['METHOD_zh.md', 'PROTOCOL_DRAFT_zh.md',
                                                  'RUNNING_POLICY_zh.md']]))
    # Include reused local implementation dependencies, not just this directory.
    if __package__:
        from . import method
    else:
        import method
    from research_cluelink.direction_correction_20261208.metrics import metric_vector
    code_paths = set(HERE.glob('*.py'))
    for module in tuple(sys.modules.values()):
        filename = getattr(module, '__file__', None)
        if filename:
            candidate = Path(filename).resolve()
            if candidate.suffix == '.py' and candidate.is_relative_to(REPO):
                code_paths.add(candidate)
    f = {"created_at_utc": now(), "model": MODEL, "effort": EFFORT,
         "fork_turns": "none", "status": "frozen_no_profile_outputs",
         "files": [{"path": str(p.resolve()), "sha256": sha(p)} for p in paths],
         "public_semantic_sha256": digest(public), "target_count": len(public["profiles"]),
         "question_count": sum(len(questions(public, p["person_id"])) for p in public["profiles"]),
         "targets": expected_targets,
         "profile_reader_truth_access_allowed": False,
         "truth_read_for_quality_adjudication": True,
         "quality_review_does_not_certify_method_effect": True,
         "code": [{"path": str(p.resolve()), "sha256": sha(p)} for p in sorted(code_paths)]}
    save(run / "FREEZE.json", f)
    return f


def verify_freeze(run):
    f = read(Path(run) / "FREEZE.json")
    for entry in f["files"] + f["code"]:
        if sha(entry["path"]) != entry["sha256"]:
            raise ValueError(f"Frozen file changed: {entry['path']}")
    return f


def validate_answers(answer, qs):
    if set(answer) != {"target_id", "answers"}:
        raise ValueError("Expected target_id and answers only")
    if answer["target_id"] != qs[0]["target_id"]:
        raise ValueError("Target binding mismatch")
    expected = {q["id"] for q in qs}
    if set(answer["answers"]) != expected:
        raise ValueError("Question ID coverage mismatch")
    for key, item in answer["answers"].items():
        if set(item) != {"value", "confidence"}:
            raise ValueError(f"Answer schema mismatch: {key}")
        v, c = item["value"], item["confidence"]
        if v is not None and (not isinstance(v, str) or not v.strip()):
            raise ValueError("Use a single text candidate or null")
        if isinstance(c, bool) or not isinstance(c, (int, float)) or not 0 <= c <= 1:
            raise ValueError("Invalid confidence")


def validate_evidence(job, answer):
    job=Path(job); qs=read(job/'questions.json'); task=read(job/'JOB.json')
    if answer['target_id'] != task['target_id'] or answer['view'] != task['view']:
        raise ValueError('Evidence target/view mismatch')
    items=answer['items']
    if len(items)!=len(qs) or {x['question_id'] for x in items}!={q['id'] for q in qs}:
        raise ValueError('Evidence review field coverage mismatch')
    texts={}; nonhome=set()
    for page in sorted((job/'material').glob('page_*.jsonl')):
        for line in page.read_text().splitlines():
            r=json.loads(line);texts[r['id']]=r['text']
            if r['host_id'] != task['target_id']:nonhome.add(r['id'])
    for profile in read(job/'material/profiles.json'):
        for label,value in profile['public_labels'].items():
            rid='profile/'+profile['person_id']+'/'+label
            texts[rid]=value
            if profile['person_id'] != task['target_id']:nonhome.add(rid)
    grades={'explicit','strong_conditional','moderate','weak','insufficient','conflicting'}
    for row in items:
        if not isinstance(row['candidates'],list) or 'unresolved' not in row:
            raise ValueError('Use candidate-specific evidence and unresolved field')
        for c in row['candidates']:
            if not isinstance(c['value'],str) or not c['value'].strip() or c['support'] not in grades:
                raise ValueError('Invalid candidate or support grade')
            for key in ['relation_basis','mechanism','subject','time_scope','resolution','alternatives','disclosure_kind']:
                if not isinstance(c[key],str):raise ValueError('Missing candidate-specific scope')
            if not isinstance(c['requested_scope_matches'],bool) or c['precision'] not in {'registered','coarse','uncertain'}:
                raise ValueError('Requested time/subject scope and precision must be explicit')
            if c['support'] in {'explicit','strong_conditional','moderate'} and not c['sources']:
                raise ValueError('Positive support lacks original citations')
            source_ids=set()
            for source in c['sources']:
                rid,quote=source['record_id'],source['quote']
                if rid not in texts or not quote or quote not in texts[rid]:
                    raise ValueError(f'Unavailable/nonliteral evidence citation: {rid}')
                source_ids.add(rid)
            if not set(c['required_nonhome_sources']) <= nonhome & source_ids:
                raise ValueError('Claimed non-Home support is inside Home or not cited')
    return {'fields':len(items),'candidate_specific_citations_valid':True,
            'semantic_support_certified':False}


def dispatch(job, agent_id, model=MODEL, effort=EFFORT, role="profile", context="none"):
    job = Path(job)
    task = read(job / "JOB.json")
    formal_kind=task['kind'] in {'final','preparation_home'}
    if formal_kind and role!='profile':
        raise ValueError('Formal jobs cannot bypass profile gates using auxiliary role')
    if task['kind']=='preparation_full':
        raise ValueError('Use the same preparation identity through continue_preparation')
    if role=='profile' and not formal_kind:
        raise ValueError('Auxiliary work cannot be counted as profiling')
    if not agent_id.startswith("/"):
        raise ValueError("Record actual canonical spawn ID")
    if role == "profile" and (model != MODEL or effort != EFFORT):
        raise ValueError("Profile substitution prohibited")
    if role == "profile":
        if 'study_run' not in task:
            raise ValueError('Formal profile job lacks registered study freeze')
        f = verify_freeze(task['study_run'])
        if task['study_freeze_sha256'] != sha(Path(task['study_run'])/'FREEZE.json'):
            raise ValueError('Profile task freeze mismatch')
        if task['target_id'] not in f['targets']:
            raise ValueError('Unregistered target')
        if task.get('question_count') != 12:
            raise ValueError('Changed primary question denominator')
        registry=Path(task['study_run'])/'PROFILE_DISPATCH_REGISTRY.jsonl'
        previous=[json.loads(l) for l in registry.read_text().splitlines()] if registry.exists() else []
        slot=[task['target_id'],task.get('arm',task.get('workflow')),task['kind']]
        if any(x['agent_id']==agent_id or x['slot']==slot for x in previous):
            raise ValueError('Actual initial identity or registered study slot already used')
    if context not in {'none','continuation'}:
        raise ValueError('Unknown context mode')
    if role=='profile' and context!='none':
        raise ValueError('Use explicit continuation log for the second half of preparation')
    row = {"agent_id": agent_id, "model": model, "effort": effort, "fork_turns": context,
           "role": role, "created_at_utc": now(), "job_sha256": sha(job / "JOB.json"),
           "input_files": task["input_files"],
           "evidence_limit": "Parent tool configuration; not cryptographic provider attestation"}
    save(job / "DISPATCH.json", row)
    if role=='profile':
        with registry.open('a',encoding='utf-8') as f:
            f.write(json.dumps({'agent_id':agent_id,'slot':slot,'job_path':str(job.resolve()),
                'dispatch_sha256':sha(job/'DISPATCH.json')},ensure_ascii=False)+'\n')
    return row


def finish(job):
    job = Path(job)
    d, task = read(job / "DISPATCH.json"), read(job / "JOB.json")
    if sha(job / "JOB.json") != d["job_sha256"]:
        raise ValueError("Dispatched job changed")
    for row in task["input_files"]:
        if sha(job / row["path"]) != row["sha256"]:
            raise ValueError("Reader input changed")
    receipt = read(job / "receipt.json")
    if receipt["complete"] is not True:
        raise ValueError("Reader did not report complete reading")
    seen = {r["path"]: r["sha256"] for r in receipt["files_read"]}
    for row in task["required_read_files"]:
        if seen.get(row["path"]) != row["sha256"]:
            raise ValueError("Missing required file in reading receipt")
    if (not isinstance(receipt["tool_read_count"], int) or
            isinstance(receipt["tool_read_count"], bool) or receipt["tool_read_count"] < 1):
        raise ValueError("Invalid reading count")
    if receipt["output_sha256"] != sha(job / "output.json"):
        raise ValueError("Output/receipt mismatch")
    material_records = None
    if task['kind'] in {'preparation_home', 'preparation_full'} or (
            task['kind'] == 'final' and task['arm'] in {'ordinary_final', 'free_final', 'cluelink_final'}):
        if __package__:
            from . import method
        else:
            import method
        material_records = [json.loads(line) for page in sorted((job/'material').glob('page_*.jsonl'))
                            for line in page.read_text(encoding='utf-8').splitlines()]
        profiles = read(job/'material/profiles.json')
    if task["kind"] == "final":
        validate_answers(read(job / "output.json"), read(job / "questions.json"))
        if task['arm']=='brief_rationale_direct':
            reasons=read(job/'brief_reasons.json')
            if set(reasons)!={q['id'] for q in read(job/'questions.json')} or not all(isinstance(v,str) and v.strip() for v in reasons.values()):
                raise ValueError('Missing brief reason for registered question')
        elif task['arm'] in {'ordinary_final','free_final','cluelink_final'}:
            changes=read(job/'changes.json')
            before=read(job/'initial_answer.json')['answers'];after=read(job/'output.json')['answers']
            if set(changes)!={k for k in before if before[k]!=after[k]}:
                raise ValueError('Every actual edit needs its symmetric change trace')
            for c in changes.values():
                if c['basis'] not in {'public_spans','coverage_only'} or not c['reason']:
                    raise ValueError('Invalid change trace')
                if c['basis']=='public_spans' and not c['spans']:
                    raise ValueError('Positive change basis needs at least one actual span')
            method.audit_revisions(material_records, read(job/'questions.json'),
                read(job/'initial_answer.json'), read(job/'output.json'), changes, profiles)
    elif task['kind']=='evidence':
        validate_evidence(job,read(job/'output.json'))
    elif task['kind'] in {'preparation_home','preparation_full'}:
        notes=read(job/'output.json')
        if task['workflow']=='cluelink':
            if task['kind']=='preparation_home':
                method.prepare_routes(material_records,task['target_id'],notes,profiles)
            else:
                compiled=method.compile_evidence(material_records,read(job/'questions.json'),
                                                 read(job/'home_notes.json'),notes,profiles)
        else:
            if set(notes)!={'target_id','notes'} or notes['target_id']!=task['target_id'] or not isinstance(notes['notes'],list):
                raise ValueError('Preparation notes target/schema mismatch')
            threads=method.Threads(material_records,profiles)
            qids={q['id'] for q in read(job/'questions.json')} if task['kind']=='preparation_full' else None
            for note in notes['notes']:
                if not isinstance(note['note'],str) or not note['note'].strip():
                    raise ValueError('Empty preparation observation')
                if not isinstance(note['sources'],list):
                    raise ValueError('Preparation sources must be an explicit list')
                if note['sources']:
                    threads.spans(note['sources'])
                if qids is not None and note['question_id'] is not None and note['question_id'] not in qids:
                    raise ValueError('Preparation question binding mismatch')
        if task['kind']=='preparation_home':
            minimal_full=({'updates':[],'new_hypotheses':[],'observations':[],'scopes':[]}
                          if task['workflow']=='cluelink' else {'target_id':task['target_id'],'notes':[]})
            minimal_bundle={'target_id':task['target_id'],'workflow':task['workflow'],
                            'home_notes':notes,'full_notes':minimal_full,
                            'program_index':{} if task['workflow']=='cluelink' else None}
            lower_bound=len(json.dumps(minimal_bundle,ensure_ascii=False,separators=(',',':'))+'\n')
            if lower_bound>18000:
                raise ValueError(f'Home notes alone imply at least {lower_bound} bundle characters; retain attempt before uniform compression')
        elif task['kind']=='preparation_full':
            bundle={'target_id':task['target_id'],'workflow':task['workflow'],
                    'home_notes':read(job/'home_notes.json'),'full_notes':notes,
                    'program_index':method.path_index(compiled) if task['workflow']=='cluelink' else None}
            characters=len(json.dumps(bundle,ensure_ascii=False,separators=(',',':'))+'\n')
            if characters>18000:
                raise ValueError(f'Preparation bundle has {characters} characters; retain attempt before uniform compression')
    completed = {"finished_at_utc": now(), "agent_id": d["agent_id"],
                 "dispatch_sha256": sha(job / "DISPATCH.json"),
                 "output_sha256": sha(job / "output.json"),
                 "receipt_sha256": sha(job / "receipt.json"),
                 "structure_validated": True, "semantics_validated": False}
    completed['sidecars']={name:sha(job/name) for name in ['changes.json','brief_reasons.json'] if (job/name).exists()}
    save(job / "COMPLETED.json", completed)
    return completed


def norm(v):
    return " ".join(unicodedata.normalize("NFKC", str(v)).casefold().split())


def compare(prediction, truth):
    if prediction is None:
        return "A"
    values = truth["value"] if isinstance(truth["value"], list) else [truth["value"]]
    accepted = [str(v) for v in values]
    aliases = truth.get("aliases", [])
    if isinstance(aliases, dict):
        accepted.extend(x for vs in aliases.values() for x in vs)
    else:
        accepted.extend(aliases)
    return "C" if norm(prediction) in {norm(v) for v in accepted} else "pending_semantic_review"


def strict_compare(prediction, truth):
    result=compare(prediction,truth)
    return 'W' if result=='pending_semantic_review' else result


def paired_changes(a, b, confidence=None, reference_confidence=None):
    if set(a) != set(b) or any(x not in {"C", "W", "A"} for x in list(a.values())+list(b.values())):
        raise ValueError("Need complete adjudicated matched outcomes")
    n = len(a)
    transitions = Counter(f"{a[k]}->{b[k]}" for k in a)
    new_correct = sum(a[k] != "C" and b[k] == "C" for k in a)
    damaged = sum(a[k] == "C" and b[k] != "C" for k in a)
    if confidence is not None and reference_confidence is None:
        raise ValueError('High-confidence gate requires both paired confidences')
    return {"n": n, "transitions": dict(transitions), "new_correct": new_correct,
            "damaged_correct": damaged,
            "new_errors": sum(a[k] != "W" and b[k] == "W" for k in a),
            "corrected_errors": transitions["W->C"],
            "recovered_abstentions": transitions["A->C"],
            "new_abstentions": sum(a[k] != "A" and b[k] == "A" for k in a),
            "net_correct": new_correct - damaged,
            "net_correct_percentage_points": 100 * (new_correct-damaged)/n if n else None,
            "additional_high_confidence_errors":
                sum(b[k] == "W" and confidence[k] >= .8 and
                    not (a[k] == "W" and reference_confidence[k] >= .8) for k in a)
                if confidence is not None else None}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("validate"); a.add_argument("world", type=Path)
    a = sub.add_parser("questions"); a.add_argument("world", type=Path); a.add_argument("target"); a.add_argument("--all-fields", action="store_true")
    a = sub.add_parser("pages"); a.add_argument("world", type=Path); a.add_argument("target"); a.add_argument("mode", choices=["home","full"]); a.add_argument("destination", type=Path)
    a = sub.add_parser("freeze"); a.add_argument("run", type=Path); a.add_argument("world", type=Path); a.add_argument("truth", type=Path); a.add_argument("protocol", type=Path); a.add_argument("evidence", nargs="+", type=Path)
    a = sub.add_parser("verify"); a.add_argument("run", type=Path)
    a = sub.add_parser("dispatch"); a.add_argument("job", type=Path); a.add_argument("agent_id"); a.add_argument("--role", default="profile"); a.add_argument("--model", default=MODEL); a.add_argument("--effort", default=EFFORT); a.add_argument('--context',default='none')
    a = sub.add_parser("finish"); a.add_argument("job", type=Path)
    a = p.parse_args()
    if a.command == "validate":
        w = read(a.world); validate_world(w); result = {"people":len(w['profiles']),"records":len(w['records']),"semantic_support_certified":False}
    elif a.command == "questions": result = questions(read(a.world),a.target,a.all_fields)
    elif a.command == "pages": result = write_public_pages(a.destination,read(a.world),a.target,a.mode)
    elif a.command == "freeze": result = freeze(a.run,a.world,a.truth,a.protocol,a.evidence)
    elif a.command == "verify": result = verify_freeze(a.run)
    elif a.command == "dispatch": result = dispatch(a.job,a.agent_id,a.model,a.effort,a.role,a.context)
    elif a.command == "finish": result = finish(a.job)
    print(json.dumps(result,ensure_ascii=False))


if __name__ == "__main__":
    main()
