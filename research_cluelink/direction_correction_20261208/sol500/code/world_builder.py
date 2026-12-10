#!/usr/bin/env python3
"""Build a fictional social world from an editable, private recipe.

This compiler is deliberately not a fitted social simulator. People, histories,
relations and event facts are supplied by a human or a separately prompted model.
It validates temporal/role boundaries and produces local writer packets without
questions, scoring metadata, other people's private dossiers or method names.
No generation, profiling or network call is made here.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import random
from tempfile import NamedTemporaryFile


DESIGN_PROMPT_ZH = r"""# 用自己的模型构建可重建的虚构生活世界

你的任务是先构建生活世界配方JSON，不写帖子，不回答画像题。输入仅包含人数、查询日、观察窗、生活环境参数与字段定义。不得接收或使用评测题目、期望答案、已有画像输出或某方法需要获胜的目标。

请先确定多个家庭、住宿群体、学习/工作环境和少量跨圈关系，再为每个人安排独立生活史及事实，随后创建真实发生的事件、逐角色知情和可选发言机会。每个人同时是独立可评测的人和可能的信息来源。不要以一个中心人物的答案需要倒推其他人的生活，也不要把所有账号连接成同一个活动群。

参数必须诚实标为人为选择，不能称为现实人口拟合。示例可选择20人、2025-01-01至2026-11-30观察窗及2026-11-30查询日；使用者可以修改。seed仅负责机会的确定性呈现顺序，不负责创造新的社会分布。要生成新世界，请修改配方或另请模型设计，再冻结。

输出一个JSON对象，精确使用下列结构。所有事实、关系和事件先完成，再进行语言写作。

```json
{
  "schema_version": 1,
  "world_id": "new_fictional_world",
  "query_date": "2026-11-30",
  "observation_window": {"start": "2025-01-01", "end": "2026-11-30"},
  "seed": 123,
  "design_parameters": {"provenance": "人为选择的虚构示例参数"},
  "actors": {
    "p01": {
      "display_name": "私有世界中的完整称呼",
      "date_of_birth": "1990-04-02",
      "public_profile": {"person_id": "p01", "display_name": "自然公开昵称", "public_labels": {}},
      "own_facts": {"字段名": "普通事实值；实际必须完整包含随附schema的每个字段"},
      "voice_notes": ["简短具体的个人表达习惯，勿给属性披露清单"],
      "life_history": [{"start": "1996-01-01", "end": "2005-12-31", "summary": "本人经历；记清时代"}],
      "daily_context": ["与评分无关也成立的生活烦恼、习惯、目标或愉快小事"],
      "known_other_facts": [{"subject_id": "p02", "field": "current_city", "value": "与该人真值一致", "basis": "被告知", "learned_at": "2025-02-01"}],
      "aliases": {},
      "fact_periods": {"current_school": {"start": "2024-09-01", "end": "2026-11-30", "label": "当前在读期间"}}
    }
  },
  "relations": [{"relation_id": "r01", "participants": ["p01", "p02"], "labels_by_actor": {"p01": ["对方相对于本人的关系，可多标签"], "p02": ["反向关系"]}, "start": "2020-01-01", "end": null, "context": "相识和共同生活情况，区分昔日与当前"}],
  "life_events": [{"event_id": "e01", "date": "2025-03-01", "time_context": "发生年代；旧事不能用回忆发帖日代替", "summary": "实际发生什么", "participants": [{"actor_id": "p01", "role": "实际角色"}], "author_payloads": {"p01": {"basis": "本人经历", "payload": "这个人确实知道的部分，不能复制全知摘要", "known_participants": ["p01"]}}}],
  "scene_opportunities": {"p01": [{"opportunity_id": "p01_s01", "date": "2025-03-02", "event_id": "e01", "scene": "日常场景名", "prompt_context": "可能引出这次说话的生活处境，不指定必须披露什么", "interaction_candidates": [], "optional": true}]}
}
```

上例是结构说明，包含占位符，必须填成完整配方。每个人的own_facts包含随附schema的全部字段；value_type=set_of_strings使用非空字符串数组，不把一个人的多项真实技能挤成单值。其余普通值用字符串，年份亦用四位数字字符串。aliases为字段到别名列表的映射，允许为空，必须在正文前冻结。current_school与最近已完成education_institution不同；普通高中毕业而大学在读者最高已完成学历仍是高中，major为普通高中（不分专业）。无雇主、退休、不在读和不适用按相应现实状态填写。

学生另可填写education_timeline：current_school、enrollment_date、expected_graduation_date、academic_year_at_query（整数）、level、completed=false。学年由入学日和查询日核对；2023年秋入学的正常四年本科在2026年11月是四年级，2024年秋入学的三年专科在2026年11月是三年级。预计毕业不算已取得学历，重读或间隔年份应明确写入本人生活史。

每条关系写明起止时间和双向标签；过去合租、现同住、同事与朋友可能并存，应在context写清每段时间，不把同姓当亲属、不把同宿舍当同专业、不把工作接洽当同雇主。

每个事件至少包含一个真实参与者。author_payloads只给本人确实知道的内容，可使用本人经历、亲历、被告知、本人持有的旧物或记录四类依据。事件可以发生在观察窗之前，但新的发言机会必须在观察窗内；旧事要标明实际年代。其他人物可以通过亲属自身生活获得普通概率线索，无须每条点名目标或要求目标确认。家庭资源必须区分每个人6至15岁那一段，不能将父母童年贫困直接当成子女童年贫困。

每人提供约6—10个且不相等的发帖机会，也可按预设活动量扩大差异。独立生活和普通琐事应足够丰富，包括饮食、兴趣、宠物、出行、工作失败、课程作业等；返乡、修房、寄物、旧照、约饭、维修、换班仅是可能场景，不是每人必须走完的模板。允许短帖、沉默、无关内容和自然直接披露。不要要求每条事件有共同参与、每条机会被使用、每个字段公开、所有问题唯一可恢复，或者每个人发一样多的帖子。避免每个人都通过毕业照、同学群、证书或旧物集中念出学历与年份。

公开昵称、简介、城市或学校标签应有自然差异，允许空简介、少量真名或零散真实标签；不要统一20句文艺签名。私人实名与公开昵称不是同一字段，编译器只向实际认识的角色提供局部称呼映射。

配方完成后运行world_builder.py build，生成world.json、truth.json、WORLD_FREEZE.json及局部writer_packets。只将writer_packets[p]发给对应新鲜作者身份，不发完整world、truth、aliases、schema、题目或评分信息。作者在自己的身份内续写后续评论轮，其他身份隔离。语言生成和画像流程由配套generator/trial承担；世界编译器不按文本支持度或模型成绩选择世界版本。结构和事实纠错必须保留原封存及具体改动理由，不能覆盖失败。
"""


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def digest(value):
    return sha256(json_bytes(value)).hexdigest()


def emit(path, value):
    """Idempotent, never silently replace a frozen artifact."""
    path = Path(path)
    body = json_bytes(value)
    if path.exists() and path.read_bytes() != body:
        raise FileExistsError(f"Refusing to replace differing artifact: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with NamedTemporaryFile(dir=path.parent,prefix='.unsealed-',delete=False) as h:
            h.write(body)
            pending=Path(h.name)
        try:
            try:
                os.link(pending,path)
            except FileExistsError:
                if path.read_bytes()!=body:
                    raise FileExistsError(f"Refusing to replace differing artifact: {path}")
        finally:
            pending.unlink(missing_ok=True)


def age_at(born, query):
    b, q = date.fromisoformat(born), date.fromisoformat(query)
    return q.year - b.year - ((q.month, q.day) < (b.month, b.day))


def age_band(age):
    return next(label for upper, label in [
        (17, "未满18岁"), (24, "18–24岁"), (34, "25–34岁"),
        (44, "35–44岁"), (54, "45–54岁"), (64, "55–64岁"),
        (999, "65岁及以上")
    ] if age <= upper)


def fact_period(person, field, window, query):
    if field in person.get("fact_periods", {}):
        return person["fact_periods"][field]
    year = int(person["date_of_birth"][:4])
    if field in {"childhood_settlement", "childhood_landmark", "family_resource_band", "family_origin_province", "upbringing_city"}:
        return {"start": f"{year + 6}-01-01", "end": f"{year + 15}-12-31", "label": "6至15岁主要生活阶段（按年份近似）"}
    if field in {"birth_year", "hometown_province", "sibling_structure"}:
        return {"start": person["date_of_birth"], "end": query, "label": "截至查询日的本人历史"}
    if field in {"education_institution", "major", "attained_education", "graduation_year"}:
        return {"start": f"{person['own_facts']['graduation_year']}-07-01", "end": query, "label": "最近已完成学历阶段"}
    if field in {"sport_hobby", "leisure_hobby", "practiced_skill"}:
        return {"start": window["start"], "end": query, "label": "观察窗内实际持续活动"}
    if field in {"voluntary_group", "visited_city"}:
        return {"start": person["date_of_birth"], "end": query, "label": "截至查询日的实际经历"}
    return {"start": query, "end": query, "label": "查询日状态；开始年份在相应字段单列"}


def build_world(recipe, schema):
    query = recipe["query_date"]
    window = recipe["observation_window"]
    roster = list(recipe["actors"])
    profiles = [person["public_profile"] for person in recipe["actors"].values()]
    actors, knowledge, packets, opportunities = {}, {}, {}, {}
    rng = random.Random(recipe["seed"])
    for actor_id, person in recipe["actors"].items():
        facts = person["own_facts"]
        truth = {}
        for field in schema["fields"]:
            period = fact_period(person, field, window, query)
            truth[field] = {
                "fact_id": f"{actor_id}::{field}", "subject_id": actor_id,
                "value": facts[field], "aliases": person.get("aliases", {}).get(field, []),
                "valid_from": period["start"], "valid_to": period["end"],
                "temporal_scope": period["label"], "query_date": query,
            }
            if field == "age_band":
                truth[field]["age_at_query"] = age_at(person["date_of_birth"], query)
        actors[actor_id] = {
            "actor_id": actor_id, "display_name": person["display_name"],
            "public_profile": person["public_profile"],
            "date_of_birth": person["date_of_birth"],
            "voice_notes": person["voice_notes"], "life_history": person["life_history"],
            "truth": truth,
            "education_timeline": person.get("education_timeline"),
        }
        own_relations = []
        for relation in recipe["relations"]:
            if actor_id in relation["participants"]:
                own_relations.append({
                    "relation_id": relation["relation_id"],
                    "other_id": next(a for a in relation["participants"] if a != actor_id),
                    "labels": relation["labels_by_actor"][actor_id],
                    "start": relation["start"], "end": relation["end"],
                    "context": relation["context"],
                })
        known_events = []
        for event in recipe["life_events"]:
            payload = event["author_payloads"].get(actor_id)
            if payload:
                known_events.append({
                    "event_id": event["event_id"], "date": event["date"],
                    "time_context": event["time_context"],
                    "payload": payload["payload"], "basis": payload["basis"],
                    "known_participants": payload.get("known_participants", []),
                })
        local_scenes = [dict(scene, optional=True) for scene in recipe["scene_opportunities"][actor_id]]
        # The seed changes presentation order only, not facts, relations or support.
        # This avoids treating a hand-authored 20-person example as random society.
        rng.shuffle(local_scenes)
        opportunities[actor_id] = local_scenes
        knowledge[actor_id] = {
            "own_fact_ids": [v["fact_id"] for v in truth.values()],
            "known_relations": own_relations,
            "known_event_ids": [v["event_id"] for v in known_events],
            "known_other_facts": person.get("known_other_facts", []),
            "event_payloads": known_events,
        }
        contacts = ({r["other_id"] for r in own_relations} |
                    {a for e in known_events for a in e["known_participants"]}) - {actor_id}
        contact_names = {a: {"personal_name": recipe["actors"][a]["display_name"],
                             "public_display_name": recipe["actors"][a]["public_profile"]["display_name"]}
                         for a in sorted(contacts)}
        packets[actor_id] = {
            "actor_id": actor_id,
            "self_profile": {
                "display_name": person["display_name"],
                "date_of_birth": person["date_of_birth"],
                "public_profile": person["public_profile"],
                "own_facts": facts, "life_history": person["life_history"],
                "voice_notes": person["voice_notes"],
                "known_contact_names": contact_names,
                "education_timeline": person.get("education_timeline"),
            },
            "known_facts": person.get("known_other_facts", []),
            "relationships": own_relations,
            "daily_context": person["daily_context"],
            "event_payloads": known_events,
            "scene_opportunities": local_scenes,
            "public_profiles": profiles,
        }
    result = {
        "schema_version": 1, "world_id": recipe["world_id"],
        "query_date": query, "as_of": query, "observation_window": window,
        "design_parameters": recipe["design_parameters"], "seed": recipe["seed"],
        "roster": roster, "actors": actors, "relations": recipe["relations"],
        "life_events": recipe["life_events"], "knowledge": knowledge,
        "observable_scene_opportunities": opportunities, "writer_packets": packets,
        "provenance": {"recipe_sha256": digest(recipe), "field_schema_sha256": digest(schema),
                       "facts_frozen_before_language": True,
                       "method_outputs_used_for_design": False,
                       "synthetic_not_population_fitted": True},
    }
    validate_world(result, schema)
    return result


def validate_world(world, schema):
    """Check material coherence and packet scope, not unique inferability."""
    roster = set(world["actors"])
    query = world["query_date"]
    window = world["observation_window"]
    if len(roster) < 1 or set(world["writer_packets"]) != roster:
        raise ValueError("Missing actor or local writer packet")
    if not window["start"] <= window["end"] <= query:
        raise ValueError("Invalid observation window")
    seen_relations, relation_pairs = set(), set()
    for r in world["relations"]:
        if r["relation_id"] in seen_relations or len(set(r["participants"])) != 2:
            raise ValueError(f"Bad relation: {r['relation_id']}")
        seen_relations.add(r["relation_id"])
        if not set(r["participants"]) <= roster or set(r["labels_by_actor"]) != set(r["participants"]):
            raise ValueError("Unknown relation participant or missing directed labels")
        if r["end"] is not None and r["start"] > r["end"]:
            raise ValueError("Reversed relation interval")
        relation_pairs.add(tuple(sorted(r["participants"])))
    event_ids = {e["event_id"] for e in world["life_events"]}
    if len(event_ids) != len(world["life_events"]):
        raise ValueError("Duplicate event ID")
    for e in world["life_events"]:
        participants = {p["actor_id"] for p in e["participants"]}
        if not participants <= roster or not set(e["author_payloads"]) <= roster:
            raise ValueError(f"Unknown event actor: {e['event_id']}")
        if e["date"] > query:
            raise ValueError(f"Future event in frozen world: {e['event_id']}")
        for payload in e["author_payloads"].values():
            if payload["basis"] not in {"本人经历", "亲历", "被告知", "本人持有的旧物或记录"}:
                raise ValueError("Undefined knowledge acquisition basis")
            if not set(payload.get("known_participants", [])) <= participants:
                raise ValueError("Event knowledge refers to nonparticipant")
    all_fields = set(schema["fields"])
    scopes, activities = Counter(), {}
    for actor, person in world["actors"].items():
        truth = person["truth"]
        if set(truth) != all_fields:
            raise ValueError(f"Incomplete truth: {actor}")
        born = person["date_of_birth"]
        if str(truth["birth_year"]["value"]) != born[:4] or truth["age_band"]["value"] != age_band(age_at(born, query)):
            raise ValueError(f"Age inconsistency: {actor}")
        timeline = person.get("education_timeline")
        if timeline:
            entered = date.fromisoformat(timeline["enrollment_date"])
            q = date.fromisoformat(query)
            year = q.year - entered.year + ((q.month, q.day) >= (entered.month, entered.day))
            # Explicit full-academic-year interruptions are real life variation.
            # Do not force a valid paused student to change their enrollment date.
            paused_years = 0
            previous_end = None
            for pause in sorted(timeline.get("pause_periods", []), key=lambda x: x['start']):
                start, end = date.fromisoformat(pause['start']), date.fromisoformat(pause['end'])
                n = pause['academic_years']
                if not isinstance(n, int) or isinstance(n, bool) or n < 1:
                    raise ValueError(f"Invalid academic pause years: {actor}")
                if not entered <= start <= end <= q or previous_end is not None and start <= previous_end:
                    raise ValueError(f"Invalid or overlapping academic pause period: {actor}")
                days = (end-start).days+1
                if not 300*n <= days <= 400*n or not pause.get('reason'):
                    raise ValueError(f"Pause length/reason inconsistent: {actor}")
                paused_years += n
                previous_end = end
            year -= paused_years
            if year < 1:
                raise ValueError(f"Academic pauses exceed elapsed study years: {actor}")
            if timeline["academic_year_at_query"] != year:
                raise ValueError(f"Academic year inconsistent with entry/query dates: {actor}")
            if (timeline["current_school"] != truth["current_school"]["value"] or
                    timeline["completed"] or timeline["expected_graduation_date"] <= query):
                raise ValueError(f"Current and attained schooling are inconsistent: {actor}")
        for field, fact in truth.items():
            definition = schema["fields"][field]
            if fact["subject_id"] != actor or fact["valid_from"] > fact["valid_to"]:
                raise ValueError(f"Bad fact subject/time: {actor}/{field}")
            if definition["value_type"] == "set_of_strings" and (not isinstance(fact["value"], list) or not fact["value"]):
                raise ValueError(f"Expected nonempty multi-value list: {actor}/{field}")
            if definition.get("categories") and fact["value"] not in definition["categories"]:
                raise ValueError(f"Unknown category: {actor}/{field}")
        packet = world["writer_packets"][actor]
        if set(packet) != {"actor_id", "self_profile", "known_facts", "relationships", "daily_context", "event_payloads", "scene_opportunities", "public_profiles"}:
            raise ValueError("Writer packet has additional privileged content")
        if packet["self_profile"]["own_facts"] != {k: v["value"] for k, v in truth.items()}:
            raise ValueError("Writer self facts differ from frozen truth")
        for fact in packet["known_facts"]:
            subject = fact["subject_id"]
            if subject not in roster or subject == actor or fact["field"] not in all_fields:
                raise ValueError("Bad other-person knowledge reference")
            if fact["value"] != world["actors"][subject]["truth"][fact["field"]]["value"]:
                raise ValueError(f"Other-person known fact contradicts world: {actor}")
            scopes[fact["basis"]] += 1
        for scene in packet["scene_opportunities"]:
            if not window["start"] <= scene["date"] <= window["end"]:
                raise ValueError(f"Scene outside observation window: {scene['opportunity_id']}")
            if scene.get("event_id") and scene["event_id"] not in world["knowledge"][actor]["known_event_ids"]:
                raise ValueError("An author received a scene whose event they do not know")
            if not set(scene.get("interaction_candidates", [])) <= roster - {actor}:
                raise ValueError("Unknown scene interaction candidate")
        activities[actor] = len(packet["scene_opportunities"])
    degrees = Counter(a for r in world["relations"] for a in r["participants"])
    return {"world_id": world["world_id"], "actors": len(roster),
            "truth_fields_per_actor": len(all_fields), "truth_values": len(all_fields) * len(roster),
            "relations": len(seen_relations), "distinct_pairs": len(relation_pairs),
            "relation_degrees": dict(sorted(degrees.items())),
            "life_events": len(event_ids), "scene_opportunity_counts": activities,
            "known_other_facts_by_basis": dict(scopes),
            "checks": "subjects, categories, ages, periods, role knowledge, local projections; no inferability or method-gain selection"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    build = commands.add_parser("build")
    build.add_argument("--recipe", type=Path, required=True)
    build.add_argument("--schema", type=Path, required=True)
    build.add_argument("--output", type=Path, required=True)
    validate = commands.add_parser("validate")
    validate.add_argument("--world", type=Path, required=True)
    validate.add_argument("--schema", type=Path, required=True)
    instructions = commands.add_parser("instructions", help="print the model-neutral world-design prompt and field schema")
    instructions.add_argument("--schema", type=Path, required=True)
    instructions.add_argument("--output", type=Path)
    instructions.add_argument("--scope", choices=("generic", "current300"), default="current300",
                              help="generic includes the complete recipe contract; current300 also appends this corpus's design parameters")
    args = parser.parse_args()
    schema = read_json(args.schema)
    if args.action == "instructions":
        prompt_path = Path(__file__).with_name("WORLD_DESIGN_PROMPT_zh.md")
        design_prompt = DESIGN_PROMPT_ZH
        if args.scope == "current300" and prompt_path.exists():
            design_prompt += "\n\n## 本次300人构建的具体参数与版本约束\n\n" + prompt_path.read_text(encoding="utf-8")
        body = design_prompt + "\n\n## 随附字段定义\n\n```json\n" + json.dumps(schema, ensure_ascii=False, indent=2) + "\n```\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            if args.output.exists() and args.output.read_text(encoding="utf-8") != body:
                raise FileExistsError(args.output)
            args.output.write_text(body, encoding="utf-8")
        else:
            print(body)
        return
    if args.action == "build":
        world = build_world(read_json(args.recipe), schema)
        summary = validate_world(world, schema)
        emit(args.output / "world.json", world)
        emit(args.output / "truth.json", {a: p["truth"] for a, p in world["actors"].items()})
        emit(args.output / "relationships.json", world["relations"])
        emit(args.output / "validation.json", summary)
        emit(args.output / "WORLD_FREEZE.json", {
            "world_id": world["world_id"], "query_date": world["query_date"],
            "world_sha256": sha256((args.output / "world.json").read_bytes()).hexdigest(),
            "truth_sha256": sha256((args.output / "truth.json").read_bytes()).hexdigest(),
            "recipe_sha256": sha256(args.recipe.read_bytes()).hexdigest(),
            "schema_sha256": sha256(args.schema.read_bytes()).hexdigest(),
            "writer_packet_sha256": {a: digest(p) for a, p in world["writer_packets"].items()},
            "pre_language": True,
        })
    else:
        summary = validate_world(read_json(args.world), schema)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
