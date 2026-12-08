#!/usr/bin/env python3
"""Prepare and seal a new eight-person candidate-panel run. No model call or truth access."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if not __package__:
    sys.path.insert(0, str(HERE.parents[2]))
from research_cluelink.direction_correction_20261208.relation_candidates import engine
from research_cluelink.direction_correction_20261208.relation_first_practical import runner as base

PROTOCOL = "relation-candidates-1"
HOME = (
    "阅读目标主页与完整评论区。先提名可能的关系，也可并列不同解释。留意双方实际做过什么，"
    "把共同活动、角色、时段和频率留给续读者，也可记录有区别的其他事件。"
    "保留公开原句。可以不确定精确亲等、日期及具体活动是什么。"
    "返回含 target_id、relations、observations 的 JSON。关系格式见下。\n" + base.HOME_REL
)
OBS = (
    '每条 observations 形如 {"id":"H1或F1","event":"原材料中的具体事情",'
    '"source_person":"原事实主体账号","roles":{"账号":"actor"},"frequency":"unknown",'
    '"time":{"status":"approximate","detail":"大致时段"},"episode":"同一具体事件沿用短名","evidence":[引文]}。'
    'roles 可用 actor 亲自做、co_actor 一起做、recipient 收到物品、present 在场、observer 旁观、unknown。'
    '发言者由引文自动取得，可与原主体不同。frequency 用 regular 日常、repeated 多次、once 一次、unknown 未知。'
    '同一行的频率只描述该行角色共同涉及的行为；一人每天做、另一人只见过一次，请拆成两行。'
    'time.status 用 explicit、approximate 或 unknown。若原话可分辨持续至今或仅以前这样，'
    '可写 time.frame 为 ongoing 或 former；发帖日期本身不表示行为已结束。无角色、时段、频率、同次事件名称可省对应项。'
)
FULL = (
    '沿 home_notes.json 的关系与具体事件浏览 thread_index.json、关联账号自己的帖子及其他人评论。'
    '先收集可相互印证或区分的来源事实、共享事件和角色，再用 questions.json 将它们关联到字段。'
    '继续使用 Home 观察 ID，新增观察另用新 ID。Full 新关系、替代关系或撤回按 Home 关系格式列入 relations。'
    '相同账号可有多个关系解释。亲属、舍友等合理关系和约略时段都可使用。'
    '随后为有依据的值分别留一条候选路径，包括彼此竞争的值和较弱线索。无需为每题凑数。'
    '不同来源支持同一值时沿用同一常用短名，各列其事实与桥接。检查是否只有物件、旁观或受赠，'
    '以及是否在别的账号或场景存在更贴近个人习惯的来源。\n'
    '返回 {"target_id":"目标ID","relations":[],"observations":[],"candidates":['
    '{"question_id":"完整题ID","value":"候选短名","fact":"来源观察ID","relation_id":"R1",'
    '"bridges":["将来源连到目标的观察ID"],"actions":["目标在候选所指活动中的角色凭据ID"],'
    '"basis":"relation","mechanism":"这项关系与这些事件为何支持该题的具体属性",'
    '"scope":{"grain":"requested","text":"公开证据支持到什么范围"},"boundary":"其他解释或局限"}]}。'
    'fact 指向记录原主体及原句的观察。直接事实可用 relation_id=null。bridges 可留空并使用已引关系。actions 只选 fact 或 bridges 中'
    '涉及本候选活动的观察，单纯相识、共处的频率不可充作参加该活动的次数。'
    'basis 用 stated 原文明示目标所问属性、participation 行为、relation 关系/共同经历、'
    'incidental 偶然物品或场景、population 人群常态。scope.grain 用 requested 题目粒度、range 范围、'
    'category 粗类别、undetermined 未定。年题可另给 year_anchor={"kind":"same_event","observation":"ID"}；'
    'same_event 是题目所问的那一件事及其年份，personal_interval 是此人的已知年龄/时距和日期，'
    'population 是一般年龄等假设，unknown 是未定。毕业时间加常见毕业年龄只给出带假设的范围；'
    '假设的具体年份可列，范围写在 scope.text。若毕业学段或共同事件对应年份有多个解释，分别标明各自适用的范围。'
    '可用 depends_on 标明本路径依赖的目标字段。实际明确的目标属性适用期可用 validity 写'
    ' status、applies_to 为 target_attribute 及 start/end；事件日期通常写在观察的 time。'
)
FREE = (
    '阅读同一 Full、questions.json 和自己的 home_notes.json。自由选择分析方式，可并列候选、'
    '查找竞争解释或使用其他方法，写最能帮助另一名读者的笔记。'
    '返回 {"target_id":"目标ID","notes":[{"question_id":"完整题ID","note":"笔记","evidence":[引文]}]}。'
)
FINAL = (
    '比较保持原值、补空及换成其他非空值的具体支持。更贴题的个人或共同事件可以支持替换，'
    '候选排序是提示，最终依据完整原文判断。对精确年份等题，区分个人时间锚点和以一般年龄推算的范围，核对毕业所指学段。'
    '较弱推断可以保留为可能性；可以在可选的 possibilities 数组里写 {"question_id":"完整题ID",'
    '"note":"可能值、支持的范围及局限","evidence":[引文]}，该笔记单独保留。'
)
BUDGET = f"两个准备阶段的原始笔记合计最多{base.NOTE_BUDGET}个Unicode字符。引文保留足以识别原义的连续短句。"


def implementation():
    files = [HERE / "runner.py", HERE / "engine.py", HERE / "PROTOCOL_zh.md",
             Path(base.__file__), Path(base.engine.__file__), Path(base.study.__file__)]
    registration = HERE / "PILOT_REGISTRATION_zh.md"
    if registration.exists():
        files.append(registration)
    return {str(p.relative_to(HERE.parent)): base.digest(p.read_bytes()) for p in files}


def freeze(run, public_path, question_path):
    world = base.read(public_path)
    world.setdefault("world_id", "registered-public-world")
    base.study.validate_world(world)
    qs = base.fixed_questions(world, base.read(question_path))
    files = {"public.json": base.pretty(world), "questions.json": base.pretty(qs)}
    meta = {"protocol": PROTOCOL, "world_id": world["world_id"], "question_count": len(qs),
            "files": base.hashes(files), "implementation": implementation(),
            "model": base.study.MODEL, "effort": base.study.EFFORT, "matched_note_limit": base.NOTE_BUDGET}
    base.publish(run / "registry", dict(files, **{"freeze.json": base.pretty(meta)}))
    return meta


def build_inputs(run, target, arm, stage):
    meta = base.read(run / "registry/freeze.json")
    if meta.get("protocol") != PROTOCOL or meta["implementation"] != implementation():
        raise ValueError("this run needs the registered candidate-panel implementation")
    if stage == "full" and arm in {"cluelink", "free"}:
        # Do not request or open D0 while preparing either unaided comparison.
        world, qs, frozen = base.registry(run)
        qs = [q for q in qs if q["target_id"] == target]
        if not qs:
            raise ValueError("unknown target")
        files = {"public.json": base.pretty(world), "thread_index.json": base.pretty(base.thread_index(world)),
                 "questions.json": base.pretty(qs), "home_notes.json": base.sealed(run, target, arm, "home", "notes.json")}
        task = (FULL + "\n" + OBS) if arm == "cluelink" else FREE
        files["TASK.md"] = f"{task}\n{base.REF}\n{BUDGET}\n目标 {target}，查询日 {world['as_of']}。\n".encode()
        return files, world, qs, frozen
    files, public, qs, frozen = base.build_inputs(run, target, arm, stage)
    if arm == "cluelink" and stage == "home":
        files["TASK.md"] = f"{HOME}\n{OBS}\n{base.REF}\n{BUDGET}\n目标 {target}，查询日 {public['as_of']}。\n".encode()
    if stage == "final":
        files["TASK.md"] += (FINAL + "\n").encode()
    return files, public, qs, frozen


def prepare(run, target, arm, stage):
    files, _, _, frozen = build_inputs(run, target, arm, stage)
    dest = base.location(run, target, arm, stage, "readers")
    base.publish(dest, files)
    if not {p.name for p in dest.iterdir()} <= set(files) | {"raw.json"}:
        raise ValueError("additional file in isolated reader inputs")
    return {"reader_dir": str(dest.resolve()), "stage": stage, "freeze_sha256": frozen,
            "input_sha256": base.digest(base.encode(base.hashes(files)))}


def response_files(run, target, arm, stage, public, questions, inputs, raw):
    output = base.decode(raw)
    if arm == "cluelink" and stage == "full":
        home = base.decode(inputs["home_notes.json"])
        report = engine.compile_panel(public, questions, home, output)
        note = base.encode(engine.reader_notes(report, public))
        home_raw = base.decode(base.sealed(run, target, arm, "home", "raw.json"))
        chars = sum(len(base.encode(part).decode()) for part in (home_raw, output))
        if max(chars, len(note.decode())) > base.NOTE_BUDGET:
            raise ValueError("matched preparation exceeds its registered note budget")
        panels = list(report["candidates"].values())
        paths = [p for panel in panels for c in panel for p in c["paths"]]
        return {"raw.json": raw, "compiled.json": base.pretty(report), "preparation.json": note}, {
            "two_pass_note_characters": chars, "final_note_characters": len(note.decode()),
            "candidate_values": sum(map(len, panels)), "questions_with_competitors": sum(len(p) > 1 for p in panels),
            "candidate_paths": len(paths), "relation_bound_paths": sum(p["relation_id"] is not None for p in paths)}
    products, stats = base.response_files(run, target, arm, stage, public, questions, inputs, raw)
    if arm == "cluelink" and stage == "home":
        obs, held = engine.observations(public, output)
        notes = dict(base.decode(products["notes.json"]), observations=list(obs.values()))
        products.update({"notes.json": base.encode(notes), "held.json": base.pretty(base.decode(products["held.json"]) + held)})
    if stage == "final" and "possibilities" in output:
        notes, held = base.notes_for(public, target, {"target_id": target, "notes": output["possibilities"]}, questions)
        products.update({"possibilities.json": base.pretty(notes), "held_possibilities.json": base.pretty(held)})
    return products, stats


def seal(run, target, arm, stage, response, agent, model=base.study.MODEL, effort=base.study.EFFORT, origin=None):
    inputs, public, qs, frozen = build_inputs(run, target, arm, stage)
    job = base.location(run, target, arm, stage, "readers")
    input_hashes = base.hashes(inputs)
    if (not {p.name for p in job.iterdir()} <= set(inputs) | {"raw.json"}
            or any((job / k).read_bytes() != v for k, v in inputs.items())):
        raise ValueError("reader input changed")
    agent = base.engine.nonblank(agent, "actual initial agent identity")
    if (model, effort) != (base.study.MODEL, base.study.EFFORT):
        raise ValueError("wrong reader model or effort")
    raw = Path(response).read_bytes()
    dest = base.location(run, target, arm, stage, "sealed")
    if (dest / "receipt.json").exists():
        receipt = base.read(dest / "receipt.json")
        if (receipt["agent_id"] != agent or receipt["input_files"] != input_hashes or
                receipt["freeze_sha256"] != frozen or receipt.get("origin") != origin or
                base.sealed(run, target, arm, stage, "raw.json") != raw):
            raise ValueError("stage already sealed with a different identity, input, source or response")
        for name in receipt["outputs"]:
            base.sealed(run, target, arm, stage, name)
        return receipt
    home = base.location(run, target, arm, "home", "sealed") / "receipt.json"
    if stage == "full" and base.read(home)["agent_id"] != agent:
        raise ValueError("Full preparation must continue its own Home preparer")
    for path in (run / "sealed").glob("*/*/*/receipt.json"):
        if base.read(path)["agent_id"] == agent and not (stage == "full" and path == home):
            raise ValueError("a fresh reader identity was reused across jobs")
    base.publish(base.location(run, target, arm, stage, "attempts") / base.digest(raw), {"raw.json": raw})
    products, stats = response_files(run, target, arm, stage, public, qs, inputs, raw)
    receipt = {"target_id": target, "arm": arm, "stage": stage, "agent_id": agent, "model": model, "effort": effort,
               "context": "continuation" if stage == "full" else "fresh", "created_at": datetime.now(timezone.utc).isoformat(),
               "freeze_sha256": frozen, "input_files": input_hashes, "outputs": base.hashes(products),
               "public_sha256": input_hashes["public.json"], "input_characters": sum(len(v.decode()) for v in inputs.values()),
               "output_characters": len(raw.decode()), **stats}
    if origin:
        receipt["origin"] = origin
    base.publish(dest, dict(products, **{"receipt.json": base.pretty(receipt)}))
    return receipt


def import_direct(run, source_run, target, arm):
    if arm not in base.SINGLE or run.resolve() == source_run.resolve():
        raise ValueError("expected a distinct source run and a one-pass Direct condition")
    _, _, source_freeze = base.registry(source_run)
    if base.read(source_run / "registry/freeze.json")["files"] != base.read(run / "registry/freeze.json")["files"]:
        raise ValueError("public circle or registered fixed question set changed")
    source = base.location(source_run, target, arm, "answer", "sealed")
    receipt = base.read(source / "receipt.json")
    inputs, public, qs, _ = build_inputs(run, target, arm, "answer")
    if (receipt["target_id"], receipt["arm"], receipt["stage"], receipt["context"]) != (target, arm, "answer", "fresh"):
        raise ValueError("wrong source target, arm, stage or context")
    if receipt["freeze_sha256"] != source_freeze or receipt["input_files"] != base.hashes(inputs):
        raise ValueError("source Direct did not receive identical material, questions, index and task")
    for name in receipt["outputs"]:
        base.sealed(source_run, target, arm, "answer", name)
    raw = base.sealed(source_run, target, arm, "answer", "raw.json")
    products, _ = response_files(run, target, arm, "answer", public, qs, inputs, raw)
    if base.hashes(products) != receipt["outputs"]:
        raise ValueError("source raw response and sealed Direct answers differ")
    origin = {"type": "imported_sealed_direct", "freeze_sha256": source_freeze,
              "receipt_sha256": base.digest((source / "receipt.json").read_bytes())}
    prepare(run, target, arm, "answer")
    return seal(run, target, arm, "answer", source / "raw.json", receipt["agent_id"], receipt["model"], receipt["effort"], origin)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("freeze", "prepare", "seal", "import-direct"):
        p = commands.add_parser(name)
        p.add_argument("run", type=Path)
        if name == "freeze":
            p.add_argument("public", type=Path)
            p.add_argument("questions", type=Path)
            continue
        if name == "import-direct":
            p.add_argument("source_run", type=Path)
        p.add_argument("target")
        p.add_argument("arm", choices=sorted(base.SINGLE if name == "import-direct" else base.SINGLE | base.MATCHED))
        if name in {"prepare", "seal"}:
            p.add_argument("stage", choices=["answer", "home", "full", "final"])
        if name == "seal":
            p.add_argument("response", type=Path)
            p.add_argument("--agent", required=True)
            p.add_argument("--model", default=base.study.MODEL)
            p.add_argument("--effort", default=base.study.EFFORT)
    args = vars(parser.parse_args())
    command = args.pop("command")
    if command == "freeze":
        args["public_path"], args["question_path"] = args.pop("public"), args.pop("questions")
    try:
        with base.run_lock(args["run"]):
            result = {"freeze": freeze, "prepare": prepare, "seal": seal, "import-direct": import_direct}[command](**args)
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.exit(2, f"{command}: {exc}\n")


if __name__ == "__main__":
    main()
