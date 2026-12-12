"""Deterministic fixture adapter. Deliberately rejects every Sol500 target."""
import json
import sys


def respond(request):
    if request["target_id"] != "demo" or "independent_demo_only" not in request["prompt"]:
        raise ValueError("this demonstration cannot run on Sol500")
    out = {"target_id": "demo"}
    relation = request["arm"] == "ClueLink"
    house = {"record_id": "d4", "quote": "纸飞机和我合租的这套房在青栎市"}
    shared = {"record_id": "d2", "quote": "合租这两年，咱俩轮流收拾"}
    if request["stage"] == "answer":
        keys = request["output_schema"]["properties"]["answers"]["required"]
        out["answers"] = {k: {"value": None, "confidence": 0} for k in keys}
        out["answers"]["demo__commute_mode"] = {"value": "自行车", "confidence": 0.9}
    elif request["stage"] == "prep":
        gap = json.JSONDecoder().raw_decode(request["prompt"].split("## 初答字段索引", 1)[1]
                                            .split("```json\n", 1)[1])[0]["gap"]
        ledger = {k: "no_related_fact" for k in gap}
        ledger["current_city"] = {"candidate_ids": ["K1"]}
        ledger["move_year"] = {"fact_ids": ["F2"], "reason": "合租起点未必等于迁入城市的年份。"}
        k = {"id": "K1", "field": "current_city", "value": "青栎市", "confidence": 0.85,
             "rationale": "对方点名二人当前合租的房子在青栎市。"}
        k["clue_ids" if relation else "fact_ids"] = ["C1" if relation else "F1"]
        out.update(source_facts=[
            {"id": "F1", "subject_id": "room", "feature": "自述与纸飞机在青栎市合租",
             "time_scope": "2026年11月", "evidence": [house]},
            {"id": "F2", "subject_id": "room", "feature": "约两年合租",
             "time_scope": "至2026年11月", "evidence": [shared]}], candidates=[k], gap_review=ledger)
        if relation:
            out.update(relations=[{"id": "R1", "source_id": "room", "relation": "目标与来源为合租室友",
                                   "source_focus": "查近月共同住所的城市与合租时长",
                                   "target_fields": ["current_city", "move_year"],
                                   "time_scope": "2026年11月", "evidence": [shared]}],
                       clues=[{"id": "C1", "relation_ids": ["R1"], "fact_ids": ["F1"],
                               "type_ids": ["T0001"], "interpretation": "同住者所指的是双方共同的住所。"}],
                       type_applications=[{"type_id": "T0001", "status": "applied",
                                           "relation_ids": ["R1"], "fact_ids": ["F1"],
                                           "clue_ids": ["C1"], "candidate_ids": ["K1"],
                                           "reason": "以共同住所为依据。"}])
    else:
        patch = {"change": "add", "value": "青栎市", "confidence": 0.85,
                 "reason": "来源说明二人合租房所在城市。", "evidence": [house],
                 "used_candidate_ids": ["K1"]}
        out.update(patches={"demo__current_city": patch}, used_candidate_ids=["K1"],
                   rejected_candidates=[])
        if request["method"] == "v4":
            out["fact_review"] = {"move_year": {"fact_ids": ["F2"],
                                                 "reason": "合租前也可能住在本市，迁入年份仍不确定。"}}
    return out


if __name__ == "__main__":
    sys.stdout.buffer.write(json.dumps(respond(json.load(sys.stdin.buffer)), ensure_ascii=False).encode())
