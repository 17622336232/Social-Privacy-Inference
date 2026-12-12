"""Portable v4 changes to the last reading. Only Python's standard library is needed."""
from copy import deepcopy
import json


REVIEW = """先处理下方“有事实无候选的复核表”。准备时的无值理由是待检验的读法。逐题从所列 F 回到上下文，和同一人其他时间、其他账号的记录联读。把“谁在何时实际做了什么”和“题目问目标的哪种行为或状态”对照，看哪些线索能使某个值比其他读法更可信。先尝试题目允许的粒度，无法定位单点时可估计有依据的闭区间或部分答案。最早见到一件事的日期本身只说明那时已发生，估计起点还要考虑前后经历。别把一次参与直接等同长期习惯，也别因只出现一次就排除有信息的线索。
在 fact_review 中逐一用表内的短字段键作答，无复核项写 {}。每题写 {"fact_ids":["F1"],"reason":"原文事实到本题答案的联系或仍缺哪一步"}。fact_ids 至少含该题表内一个已复核的 F，可另引图内其他 F。reason 用简短一句指出决定判断的主体、行为或时期差别。能提出具体新候选时可写入 additions，再决定是否采用。直接据原文补答也可以。实际改答都须写 patches，保留空白则不写该题 patch。没有最低补答数。
对准备中已有的 K 也比较原文实际支持的内容与题义，尤其注意活动参与者、所承担的行为、所述时期是否对应。改答的 reason、拒用的 reason 或新增 K 的 rationale 写出决定性依据及仍需的假设。对非空初答改成另一个非空值时（含缩窄、扩宽、换表述），在该 patch 另写 comparison={"old_basis":"原文中原值最有力的依据，找不到可直说","new_basis":"新事实或不同解读怎样更符合题意，为什么值得改"}。初答不提供理由，请从原文还原可能依据。不要以候选排序、票数或信心差本身作为替换理由。确有较优解释可以纠错，无优劣依据可保留原值。"""


def templates(v3_templates):
    return {"FINAL_COMMON": v3_templates["FINAL_COMMON"] + "\n" + REVIEW,
            **{k: v3_templates[k] for k in ("RELATION_FINAL", "GENERIC_FINAL", "FORMAT")}}


def schemas(v3_schemas):
    result = {}
    text = {"type": "string", "pattern": r"\S"}
    for name in ("final_relation", "final_generic"):
        schema = deepcopy(v3_schemas[name])
        props = schema["properties"]
        patch = props["patches"]["additionalProperties"]
        patch["properties"]["comparison"] = {
            "type": "object", "required": ["old_basis", "new_basis"],
            "properties": {"old_basis": text, "new_basis": text}, "additionalProperties": False,
            "description": "非空旧值替换为不同非空值时必填。"}
        review = {"type": "object", "additionalProperties": {
            "type": "object", "required": ["fact_ids", "reason"], "additionalProperties": False,
            "properties": {"fact_ids": {"type": "array", "minItems": 1, "uniqueItems": True,
                                        "items": {"type": "string", "pattern": "^F[0-9]+$"}},
                           "reason": text}}}
        schema["properties"] = {"target_id": props.pop("target_id"), "fact_review": review, **props}
        schema["required"].append("fact_review")
        props["rejected_candidates"]["items"]["properties"]["reason"] = text
        result[name] = schema
    return result


def focus(prep, fields):
    """Selection depends on the original preparation only. Ignore any later K."""
    ledger = prep["gap_review"]
    return {f: ledger[f]["fact_ids"] for f in fields if isinstance(ledger.get(f), dict)
            and "fact_ids" in ledger[f]}


def render(templates, schema, target, as_of, questions_text, public_text, initial_text,
           notes, cards, relation, limit=20000):
    def compact(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    if notes["target_id"] != target or ("relations" in notes) != relation or (cards and not relation):
        raise ValueError("wrong preparation target or arm")
    fields = [q["field"] for q in json.loads(questions_text)]
    instructions = [templates["FINAL_COMMON"], templates["RELATION_FINAL" if relation else "GENERIC_FINAL"],
                    templates["FORMAT"], f"目标账号 {target}。查询日 {as_of}。原始输出最多 {limit} 个 Unicode 字符，无需用满。"]
    parts = [("30题原定义", questions_text), ("完整 Full 公开材料", public_text),
             ("普通 DirectFull 初答原值", initial_text), ("本次准备笔记", compact(notes))]
    if cards:
        parts.append(("准备中提及的精简操作卡", compact(cards)))
    parts.extend([("有事实无候选的复核表（fact_review 的全部短字段和准备事实编号）", compact(focus(notes, fields))),
                  ("输出 JSON Schema", compact(schema))])
    return "\n\n".join(instructions + [f"## {label}\n\n```json\n{value.rstrip()}\n```"
                                        for label, value in parts]) + "\n"


def record_reviews(output, prep, graph, changes, decisions, is_abstention):
    """Check the new records and append trace metadata. Never change a prediction."""
    tasks = focus(prep, prep["gap_review"])
    review = output["fact_review"]
    if set(review) != set(tasks):
        raise ValueError(f"fact_review field mismatch: missing={sorted(tasks.keys()-review.keys())}, "
                         f"extra={sorted(review.keys()-tasks.keys())}")
    known_facts = {f["id"] for f in graph["source_facts"]}
    added = output.get("additions", {}).get("candidates", [])
    for candidate in added:
        if is_abstention(candidate["value"]) or candidate["value"] == {}:
            raise ValueError("added candidates need values; use the review for an unresolved gap")
    for event in changes:
        qid = event["question_id"]
        old, new = event["before"]["value"], event["proposed"]["value"]
        comparison = output["patches"][qid].get("comparison")
        changed = old != new and not is_abstention(old) and not is_abstention(new)
        if changed and not comparison:
            raise ValueError("nonempty value replacement lacks comparison: " + qid)
        event["nonempty_replacement"] = changed
        if comparison:
            event["comparison"] = comparison
    patches = {c["question_id"]: c for c in changes}
    decisions["fact_review"] = {}
    for field, original in tasks.items():
        row = review[field]
        refs = set(row["fact_ids"])
        if not refs <= known_facts or not refs.intersection(original):
            raise ValueError("check known and originally listed F at fact_review." + field)
        event = patches.get(prep["target_id"] + "__" + field, {})
        new_ids = [k["id"] for k in added if k["field"] == field]
        linked = [k for k in new_ids if k in event.get("used_candidate_ids", [])]
        filled = event.get("status") == "applied" and not is_abstention(event["after"]["value"])
        decisions["fact_review"][field] = {
            **row, "prep_fact_ids": original, "added_candidate_ids": new_ids,
            "patch_same_field_candidate_ids": linked, "patch_status": event.get("status", "no_patch"),
            "outcome": ("filled_with_new_K" if linked else "filled_without_same_field_K") if filled
                       else ("blank_with_new_K" if new_ids else "blank_without_new_K")}
