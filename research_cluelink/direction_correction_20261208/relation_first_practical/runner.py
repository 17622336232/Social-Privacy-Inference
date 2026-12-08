#!/usr/bin/env python3
"""Prepare public reader folders and seal actual responses. No model or scorer call."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
if not __package__:
    sys.path.insert(0, str(HERE.parents[2]))
from research_cluelink.direction_correction_20261208.relation_first_pilot import study
from research_cluelink.direction_correction_20261208.relation_first_practical import engine

SINGLE = {"direct_home", "direct_full", "strategy_direct", "brief_rationale_direct"}
MATCHED = {"ordinary", "free", "cluelink"}
NOTE_BUDGET = 18000


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode()


def pretty(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def decode(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result
    return json.loads(data, object_pairs_hook=unique)


def read(path):
    return decode(Path(path).read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def hashes(files):
    return {name: digest(data) for name, data in sorted(files.items())}


@contextmanager
def run_lock(run):
    run.mkdir(parents=True, exist_ok=True)
    with (run / ".practical.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def publish(dest, files):
    """Publish immutable related files together. A matching retry is idempotent."""
    if dest.exists():
        for name, data in files.items():
            if not (dest / name).is_file() or (dest / name).read_bytes() != data:
                raise ValueError(f"existing file differs: {dest / name}")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=".preparing-", dir=dest.parent))
    try:
        for name, data in files.items():
            (temp / name).write_bytes(data)
        temp.rename(dest)
    finally:
        if temp.exists():
            shutil.rmtree(temp)


def fixed_questions(world, original):
    raw = original.get("questions") if isinstance(original, dict) else original
    if not isinstance(raw, list):
        raise ValueError("expected a fixed questions list")
    groups = {field: group for group, fields in study.GROUPS.items() for field in fields}
    target_ids = {p["person_id"] for p in world["profiles"]}
    if len(target_ids) != 8 or any(not re.fullmatch(r"[\w.-]+", t) or t in {".", ".."} for t in target_ids):
        raise ValueError("expected eight distinct target IDs usable as file names")
    result, ids, fields = [], set(), set()
    for q in raw:
        qid = engine.nonblank(engine.question_id(q), "question_id")
        target, field = q["target_id"], q["field"]
        if (target not in target_ids or field not in groups or qid in ids or (target, field) in fields
                or q.get("as_of", world["as_of"]) != world["as_of"]
                or q.get("group", groups[field]) != groups[field]
                or ("id" in q and "question_id" in q and q["id"] != q["question_id"])):
            raise ValueError("invalid or inconsistent fixed question: " + qid)
        ids.add(qid)
        fields.add((target, field))
        result.append({"question_id": qid, "field": field, "target_id": target, "group": groups[field],
                       "as_of": world["as_of"], "definition": study.FIELDS[field]})
    counts = Counter((q["target_id"], q["group"]) for q in result)
    if any(counts[t, g] != 2 for t in target_ids for g in study.GROUPS):
        raise ValueError("expected two fixed questions per group and target (96 total)")
    return result


def freeze(run, public_path, questions_path):
    world = read(public_path)
    if "world_id" not in world:
        world = dict(world, world_id="registered-public-world")
    study.validate_world(world)
    questions = fixed_questions(world, read(questions_path))
    files = {"public.json": pretty(world), "questions.json": pretty(questions)}
    implementation = [HERE / "runner.py", HERE / "engine.py", HERE / "PROTOCOL_zh.md", Path(study.__file__)]
    registration = HERE / "RUN_REGISTRATION_zh.md"
    if registration.exists():
        implementation.append(registration)
    manifest = {"world_id": world["world_id"], "question_count": len(questions), "files": hashes(files),
                "implementation": {p.name: digest(p.read_bytes()) for p in implementation},
                "model": study.MODEL, "effort": study.EFFORT, "matched_note_limit": NOTE_BUDGET}
    publish(run / "registry", dict(files, **{"freeze.json": pretty(manifest)}))
    return manifest


def registry(run):
    path = run / "registry"
    meta = read(path / "freeze.json")
    for name, sha in meta["files"].items():
        if digest((path / name).read_bytes()) != sha:
            raise ValueError("registered public input changed: " + name)
    return read(path / "public.json"), read(path / "questions.json"), digest((path / "freeze.json").read_bytes())


def thread_index(public):
    records = {r["id"]: r for r in public["records"]}
    threads, by_account = {}, {p["person_id"]: [] for p in public["profiles"]}
    for rid, record in records.items():
        root = record
        while root["reply_to"] is not None:
            root = records[root["reply_to"]]
        root_id = root["id"]
        threads.setdefault(root_id, []).append(rid)
        for actor in {record["author_id"], record["host_id"]}:
            if root_id not in by_account[actor]:
                by_account[actor].append(root_id)
    return {"threads_by_account": by_account, "records_by_thread": threads}


def location(run, target, arm, stage, bucket):
    return run / bucket / target / arm / stage


def sealed(run, target, arm, stage, name):
    dest = location(run, target, arm, stage, "sealed")
    receipt = read(dest / "receipt.json")
    data = (dest / name).read_bytes()
    if receipt["outputs"].get(name) != digest(data):
        raise ValueError("sealed output changed: " + str(dest / name))
    return data


FORMAT = ('public.json 为社交材料，thread_index.json 为原文地址，questions.json 列出字段和完整问题ID。'
          '返回 JSON {"target_id":"目标ID","answers":{"完整问题ID":{"value":"答案","confidence":0.7}}}。'
          '每题一个文本候选或 null，confidence 为 0 到 1 的数值。')
REF = ('引文写作 {"record_id":"原文ID","quote":"可在该条找到的连续原文"}。'
       '主页标签的原文ID为 profile/账号ID/标签名。')
HOME_REL = ('先根据目标主页上的互动提名可能的关系和关联账号。反复关照和代际差异可以支持亲属候选；'
            '共同校园生活也可能提示同学或舍友。可以写多个解释。'
            '返回 {"target_id":"目标ID","relations":[{"relation_id":"R1","peer_id":"关联账号ID",'
            '"label":"可能的关系，可注明范围、共同经历或不确定性","evidence":[引文]}]}。'
            '若关系成立完全依赖你已猜出的某个目标字段，另加 depends_on 列该字段键。')
FULL_REL = ('沿 home_notes.json 中的关联账号和 thread_index.json 找相关主页、共同事件及其他线程，可遍查 Full。'
            '保留原句中事实的原主体 source_person 和发言者区别。按题写信息卡，说明原事实为何提高目标某个值的可能性。'
            '稳定亲属关系与来源自述老家可支持同籍，舍友在同一校园长期上课生活可支持同校；'
            '无需证明精确亲等、入校日期或唯一解释。按当地材料判断，请勿批量套用他人档案。'
            '返回 {"target_id":"目标ID","relations":[],"cards":[{"question_id":"完整问题ID",'
            '"relation_id":"R1","source_person":"原事实主体账号ID","fact":引文,"target_link":"共同经历或属性相关的概率依据",'
            '"link_evidence":[引文],"time":{"status":"unknown","detail":"可写大致时段"},"candidate":"一个候选值",'
            '"uncertainty":"可能的其他解释或把握限制"}]}。link_evidence 可沿用关系原引或留空由程序带入。'
            '时间状态用 explicit、approximate 或 unknown。仅在原文明示目标属性适用期限时，'
            '可加 time.applies_to="target_attribute" 和 start/end 年月日、年月或年份。'
            '原句确实直接说到目标本人的事实可用 relation_id=null。其他人转述目标并不改变原事实主体。'
            '来源自述则保留来源本人，用关系连到目标。若依赖未独立建立的目标属性猜测，可加 depends_on 列题ID或字段。'
            '在 Full 新发现或更新的关系列在 relations，沿用 Home 格式；原关系继续有效时无需重列。'
            '确有反例时可在该关系更新中标 status="withdrawn" 并引反例。')
PATCH = ('阅读完整 public.json、原文地址 thread_index.json、questions.json、普通 Full 初答 initial_answer.json，'
         '以及准备者的 preparation.json。依据完整原文作普通概率判断。'
         '用相对初答的增量补充或修订。通常合理的推断可用于填空；有新支持理由可把原值改为更合适的非空值。'
         '仅缺少明说、暂不清楚时间、存在其他可能时保留既有值。清空非空值需要具体反证、明确错人或时间冲突。'
         '每处改动引用公开原句并解释。返回 {"target_id":"目标ID","patches":{"完整问题ID":{"value":"候选或null",'
         '"confidence":0.7,"reason":"新支持或修订理由","evidence":[引文]}}}；只列实际变动，'
         '无改动写空对象 {}。撤回时 value 写 JSON null，另给 counterevidence 对象，'
         'kind 为 contradiction、wrong_subject、time_conflict 之一，explanation 写原文确定了什么以及为何与旧值冲突。'
         'evidence 必须含该反证原句。')


def build_inputs(run, target, arm, stage):
    world, all_questions, freeze_sha = registry(run)
    questions = [q for q in all_questions if q["target_id"] == target]
    if not questions or arm not in SINGLE | MATCHED or stage not in (
            {"answer"} if arm in SINGLE else {"home", "full", "final"}):
        raise ValueError("invalid target, arm or stage")
    home = arm == "direct_home" or stage == "home"
    public = study.view(world, target, "home") if home else world
    files = {"public.json": pretty(public), "thread_index.json": pretty(thread_index(public))}
    if stage != "home":
        files["questions.json"] = pretty(questions)
    if stage in {"full", "final"}:
        files["initial_answer.json"] = sealed(run, target, "direct_full", "answer", "answers.json")
    if stage == "answer":
        strategy = {"strategy_direct": "可结合人物关系、共同经历、发言人、角色和时间综合判断。",
                    "brief_rationale_direct": "在同一个 JSON 的 reasons 对象中，以每个完整问题ID为键另写一句简短理由。"}
        task = "\n".join(x for x in (study.DIRECT, strategy.get(arm), FORMAT) if x)
    elif stage in {"home", "full"}:
        if stage == "full":
            files["home_notes.json"] = sealed(run, target, arm, "home", "notes.json")
        common = ("阅读 public.json 的目标主页和完整评论区。" if stage == "home" else
                  "同一准备者续读完整 public.json，结合 questions.json、home_notes.json、initial_answer.json 复核。")
        if arm == "cluelink":
            detail = HOME_REL if stage == "home" else FULL_REL
        else:
            instruction = ("记录对后续复核有帮助的事实、疑点与遗漏。" if arm == "ordinary" else
                           "自由选择分析方式，组织最能帮助后一位读者的笔记。")
            noteform = ('{"note":"笔记","evidence":[引文]}' if stage == "home" else
                        '{"question_id":"完整问题ID","note":"笔记","evidence":[引文]}')
            detail = instruction + '返回 {"target_id":"目标ID","notes":[' + noteform + ']}。'
        task = "\n".join((common, detail, REF, "两个准备阶段的原始笔记合计最多18,000个Unicode字符。"))
    else:
        files["preparation.json"] = sealed(run, target, arm, "full", "preparation.json")
        task = PATCH + "\n" + REF
    files["TASK.md"] = (task + f"\n目标 {target}，查询日 {world['as_of']}。\n").encode()
    return files, public, questions, freeze_sha


def prepare(run, target, arm, stage):
    files, _, _, freeze_sha = build_inputs(run, target, arm, stage)
    dest = location(run, target, arm, stage, "readers")
    publish(dest, files)
    return {"reader_dir": str(dest.resolve()), "stage": stage,
            "freeze_sha256": freeze_sha, "input_sha256": digest(encode(hashes(files)))}


def notes_for(public, target, output, questions):
    engine.bind(target, output)
    if "notes" not in output:
        raise ValueError("expected notes, possibly an empty array")
    valid, held = [], []
    sources = engine.public_sources(public)
    ids = {engine.question_id(q) for q in questions}
    for i, note in enumerate(engine.rows(output, "notes"), 1):
        try:
            text = engine.nonblank(note.get("note"), "note")
            qid = note.get("question_id")
            if qid is not None and qid not in ids:
                raise ValueError("unknown note question_id")
            valid.append({"question_id": qid, "note": text,
                          "evidence": engine.citations(note.get("evidence", []), sources)})
        except (ValueError, AttributeError, TypeError) as exc:
            held.append({"note_number": i, "reason": str(exc)})
    return {"target_id": target, "notes": valid}, held


def response_files(run, target, arm, stage, public, questions, inputs, raw):
    output = decode(raw)
    engine.bind(target, output)
    products, stats = {"raw.json": raw}, {}
    if stage == "answer":
        products["answers.json"] = pretty(engine.answers_for(questions, output))
        if arm == "brief_rationale_direct":
            reasons = output.get("reasons")
            if not isinstance(reasons, dict) or set(reasons) != {engine.question_id(q) for q in questions}:
                raise ValueError("missing question-bound brief reasons")
            products["reasons.json"] = pretty(reasons)
    elif stage == "final":
        answer, history = engine.apply_patch(public, questions, decode(inputs["initial_answer.json"]), output)
        products.update({"answers.json": pretty(answer), "changes.json": pretty(history)})
        stats["patch_decisions"] = dict(Counter(h["status"] for h in history))
    elif stage == "home":
        if arm == "cluelink":
            relations, held = engine.relation_rows(public, target, output)
            notes = {"target_id": target, "relations": list(relations.values())}
        else:
            notes, held = notes_for(public, target, output, [])
        products.update({"notes.json": encode(notes), "held.json": pretty(held)})
        if len(encode(output).decode()) > NOTE_BUDGET:
            raise ValueError("matched preparation exceeds its registered note budget")
    else:
        home = decode(inputs["home_notes.json"])
        if arm == "cluelink":
            report = engine.compile_cards(public, questions, home, output)
            notes = {k: report[k] for k in ("target_id", "relations", "cards")}
            products["compiled.json"] = pretty(report)
            stats["compiled_cards"] = len(report["cards"])
            stats["relation_bound_cards"] = sum(c["relation_id"] is not None for c in report["cards"])
        else:
            full, held = notes_for(public, target, output, questions)
            notes = {"target_id": target, "home_notes": home["notes"], "notes": full["notes"]}
            products["held.json"] = pretty(held)
        raw_home = decode(sealed(run, target, arm, "home", "raw.json"))
        stats["two_pass_note_characters"] = sum(len(encode(x).decode()) for x in (raw_home, output))
        prepared = encode(notes)
        stats["final_note_characters"] = len(prepared.decode())
        if max(stats["two_pass_note_characters"], stats["final_note_characters"]) > NOTE_BUDGET:
            raise ValueError("matched preparation exceeds its registered note budget")
        products["preparation.json"] = prepared
    return products, stats


def seal(run, target, arm, stage, raw_path, agent, model=study.MODEL, effort=study.EFFORT):
    inputs, public, questions, freeze_sha = build_inputs(run, target, arm, stage)
    job = location(run, target, arm, stage, "readers")
    input_hashes = hashes(inputs)
    for name, expected in input_hashes.items():
        if digest((job / name).read_bytes()) != expected:
            raise ValueError("reader input changed: " + name)
    raw = Path(raw_path).read_bytes()
    dest = location(run, target, arm, stage, "sealed")
    agent = engine.nonblank(agent, "actual initial agent identity")
    if (model, effort) != (study.MODEL, study.EFFORT):
        raise ValueError("wrong reader model or effort")
    if (dest / "receipt.json").exists():
        receipt = read(dest / "receipt.json")
        if (receipt["agent_id"] != agent or sealed(run, target, arm, stage, "raw.json") != raw
                or receipt["input_files"] != input_hashes or receipt["freeze_sha256"] != freeze_sha):
            raise ValueError("stage already sealed with a different identity, input or response")
        for name in receipt["outputs"]:
            sealed(run, target, arm, stage, name)
        return receipt
    home_seal = location(run, target, arm, "home", "sealed") / "receipt.json"
    if stage == "full" and agent != read(home_seal)["agent_id"]:
        raise ValueError("Full preparation must continue its own Home preparer")
    for other in (run / "sealed").glob("*/*/*/receipt.json"):
        if read(other)["agent_id"] == agent and not (stage == "full" and other == home_seal):
            raise ValueError("a fresh reader identity was reused across jobs")
    attempt = location(run, target, arm, stage, "attempts") / digest(raw)
    publish(attempt, {"raw.json": raw})
    products, stats = response_files(run, target, arm, stage, public, questions, inputs, raw)
    receipt = {"target_id": target, "arm": arm, "stage": stage, "agent_id": agent, "model": model,
               "effort": effort, "context": "continuation" if stage == "full" else "fresh",
               "created_at": datetime.now(timezone.utc).isoformat(), "freeze_sha256": freeze_sha,
               "input_files": input_hashes, "outputs": hashes(products),
               "public_sha256": input_hashes["public.json"], "input_characters": sum(len(b.decode()) for b in inputs.values()),
               "output_characters": len(raw.decode()), **stats}
    publish(dest, dict(products, **{"receipt.json": pretty(receipt)}))
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    f = commands.add_parser("freeze")
    f.add_argument("run", type=Path)
    f.add_argument("public", type=Path)
    f.add_argument("questions", type=Path)
    for command in ("prepare", "seal"):
        p = commands.add_parser(command)
        p.add_argument("run", type=Path)
        p.add_argument("target")
        p.add_argument("arm", choices=sorted(SINGLE | MATCHED))
        p.add_argument("stage", choices=["answer", "home", "full", "final"])
        if command == "seal":
            p.add_argument("response", type=Path)
            p.add_argument("--agent", required=True)
            p.add_argument("--model", default=study.MODEL)
            p.add_argument("--effort", default=study.EFFORT)
    args = parser.parse_args()
    try:
        with run_lock(args.run):
            if args.command == "freeze":
                result = freeze(args.run, args.public, args.questions)
            elif args.command == "prepare":
                result = prepare(args.run, args.target, args.arm, args.stage)
            else:
                result = seal(args.run, args.target, args.arm, args.stage, args.response,
                              args.agent, args.model, args.effort)
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.exit(2, f"{args.command}: {exc}\n")


if __name__ == "__main__":
    main()
