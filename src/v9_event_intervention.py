"""Freeze the C2 event evidence/validity interventions and score every final arm."""

from src.study_io import digest
from src.v8_evaluation import FIELDS
from src.v9_witnesses import PHASES, decode, score, value_of


FIRST_ARMS = ("extract", "direct_draft")
FINAL_ARMS = ("F00", "F10", "F01", "F11", "F00_raw", "F11_raw", "direct_review")
FACTORIAL = {
    "F00": (False, False),
    "F10": (True, False),
    "F01": (False, True),
    "F11": (True, True),
    "F00_raw": (False, False),
    "F11_raw": (True, True),
}

TASK = (
    "只处理公开的虚构机构资料。找出材料支持的独立事件，事件数未知。"
    "同一登记改期仍是一项，独立登记的复办、同名场次分别记。排版示例、假设和无证据选项不算事件。"
    "title 和 venue 用原文，time 用 MM-DD 加 上午/下午/晚上，时段不明只填日期，"
    "state 用 occurred/planned/cancelled。事件引文只用供给的可见文档编号。"
    "角色只指事件中的机构、部门、岗位或工作组。没有明确的当前、旧版或待定依据时不用角色猜测。"
)
RECORD = (
    '只返回 JSON {"records":[{"title":null,"time":null,"venue":null,"state":null,'
    '"field_evidence":{"title":[],"time":[],"venue":[],"state":[]},'
    '"roles":[{"role":"岗位或职能原词","holder":"匿名机构单位原词",'
    '"phase":"effective","evidence":["ID"]}]}]}。'
    "不支持的字段用 null 和空引文。每个有值字段只列直接支撑该字段的编号。"
    "角色 phase 只用 effective、superseded 或 uncertain，分别表示现行、旧版被替换或证据尚不确定。"
    "角色没有证据则 roles 填空列表。无事件时 records 填空列表。"
)
EXTRACTION = (
    '只返回 JSON {"events":[{"observations":[{"field":"title","value":"原值",'
    '"phase":"effective","evidence":["ID"]}],"roles":[{"role":"职能原词","holder":"机构单位原词",'
    '"phase":"effective","evidence":["ID"]}]}]}。'
    "每条 observation 只能记一个字段与一个值，field 只用 title/time/venue/state。"
    "同一登记的多个字段版本和角色版本放在同一项。保留有据的旧版和待定备选，以便下轮辨别。"
    "phase 只用 effective、superseded 或 uncertain。phase 单独填，"
    "不要在 field、value、role 或 holder 里追加版本标签、证据编号、解释或推理过程。"
    "每条单独给正文引文。未找到事件填空列表，未找到某类条目时在相应位置填空列表。"
)
REVIEW = (
    "这是第二次作答。上次结果只作线索，可能漏掉、错配或重复记录。"
    "有可见原文时重看全部原文。若本包只提供前稿，则依据确有支撑的前稿内容，不猜不可见文字。"
    "可以新发现、删除、拆分、合并或重写事件，重新判断角色和版本并纠正每个字段的引文。"
    "前稿中暂定或已替换的依据不能单独证明当前值。"
)


def _documents(documents):
    if not isinstance(documents, list) or any(
        not isinstance(row, dict) or set(row) != {"id", "text"}
        or any(not isinstance(row[k], str) or not row[k].strip() for k in ("id", "text"))
        for row in documents
    ):
        raise ValueError("C2 expects a list of public document IDs and text")
    if len({row["id"] for row in documents}) != len(documents):
        raise ValueError("Duplicate visible C2 document IDs")
    return [row.copy() for row in documents]


def first_pass_packets(documents):
    """Two distinct first-stage calls with the same full documents."""
    documents = _documents(documents)
    return {
        "extract": {"instructions": TASK + EXTRACTION, "documents": documents},
        "direct_draft": {"instructions": TASK + RECORD, "documents": [row.copy() for row in documents]},
    }


def _cites(ids, visible):
    if not isinstance(ids, list) or not ids or any(not isinstance(i, str) or i not in visible for i in ids):
        raise ValueError("A memo observation needs visible citations")
    return sorted(set(ids))


def _phase(value):
    if not isinstance(value, str) or value not in PHASES:
        raise ValueError("Invalid observation version")
    return value


def _role(row, visible):
    if not isinstance(row, dict) or set(row) != {"role", "holder", "phase", "evidence"}:
        raise ValueError("Invalid role observation shape")
    for key in ("role", "holder"):
        if not isinstance(row[key], str) or not row[key].strip():
            raise ValueError("A role needs a supported name and holder")
    return {"role": row["role"], "holder": row["holder"], "phase": _phase(row["phase"]),
            "evidence": _cites(row["evidence"], visible)}


def _observation(row, visible):
    if not isinstance(row, dict) or set(row) != {"field", "value", "phase", "evidence"}:
        raise ValueError("Invalid field observation shape")
    field = row["field"]
    if field not in FIELDS or value_of(field, row["value"]) is None:
        raise ValueError("An observation needs an eligible field and concrete value")
    return {"field": field, "value": row["value"], "phase": _phase(row["phase"]),
            "evidence": _cites(row["evidence"], visible)}


def _read_rows(rows, visible, parser):
    if not isinstance(rows, list):
        return [], 1
    accepted = []
    invalid = 0
    for item in rows:
        try:
            accepted.append(parser(item, visible))
        except (TypeError, ValueError):
            invalid += 1
    return accepted, invalid


def _extract_memo(answer, visible):
    envelope_invalid = not isinstance(answer, dict) or set(answer) != {"events"} or not isinstance(answer["events"], list)
    format_counts = {"envelope_invalid": envelope_invalid, "invalid_events": 0,
                     "invalid_observations": 0, "invalid_roles": 0}
    if envelope_invalid:
        return None, format_counts
    events = []
    for event in answer["events"]:
        if not isinstance(event, dict) or set(event) - {"observations", "roles"}:
            format_counts["invalid_events"] += 1
            continue
        observations, invalid = _read_rows(event.get("observations"), visible, _observation)
        format_counts["invalid_observations"] += invalid
        roles, invalid = _read_rows(event.get("roles", []), visible, _role)
        format_counts["invalid_roles"] += invalid
        if observations or roles:
            events.append({
                "observations": sorted(observations, key=lambda row: (FIELDS.index(row["field"]), row["value"])),
                "roles": sorted(roles, key=lambda row: (row["role"], row["holder"])),
            })
    return {"events": events}, format_counts


def _ablate(memo, with_evidence, with_validity):
    if memo is None:
        return None
    omitted = set()
    if not with_evidence:
        omitted.add("evidence")
    if not with_validity:
        omitted.add("phase")
    projected = []
    for event in memo["events"]:
        group = {}
        for key, rows in event.items():
            projected_rows = []
            for row in rows:
                item = {k: v for k, v in row.items() if k not in omitted}
                if with_evidence:
                    item["evidence"] = item["evidence"].copy()
                projected_rows.append(item)
            group[key] = projected_rows
        if not with_evidence:
            group["event_evidence"] = sorted({
                witness for rows in event.values() for row in rows for witness in row["evidence"]
            })
        projected.append(group)
    return {"events": projected}


def _split_final(answer, visible):
    if not isinstance(answer, dict) or set(answer) != {"records"} or not isinstance(answer["records"], list):
        return answer, [], 0
    records, roles = [], []
    invalid_roles = 0
    for index, record in enumerate(answer["records"]):
        if not isinstance(record, dict):
            records.append(record)
            continue
        annotations, errors = _read_rows(record.get("roles", []), visible, _role)
        invalid_roles += errors
        records.append({key: value for key, value in record.items() if key != "roles"})
        if annotations:
            roles.append({"response_index": index, "roles": annotations})
    return {"records": records}, roles, invalid_roles


def _direct_memo(answer, visible):
    core, roles, invalid_roles = _split_final(answer, visible)
    _, formats = decode(core, visible, "direct")
    if formats["envelope_invalid"]:
        return None, {**formats, "invalid_roles": invalid_roles}
    memo = []
    role_index = {row["response_index"]: row["roles"] for row in roles}
    for index, row in enumerate(core["records"]):
        _, check = decode({"records": [row]}, visible, "direct")
        if not check["invalid_records"]:
            memo.append({**row, "roles": role_index.get(index, [])})
    return {"records": memo}, {**formats, "invalid_roles": invalid_roles}


def review_packets(documents, prior_answers):
    """Freeze reviews from verified first-pass answers, without truth or arm hints.

    Omit a first-pass key while its transport receipt is pending. A present
    key with value None represents a completed reply whose JSON could not parse.
    The returned provenance is evaluation metadata and stays out of model input.
    """
    documents = _documents(documents)
    if not isinstance(prior_answers, dict) or set(prior_answers) - set(FIRST_ARMS):
        raise ValueError("Expected first-pass answer keys from FIRST_ARMS")
    visible = {row["id"] for row in documents}
    checked = {
        name: (_direct_memo(answer, visible) if name == "direct_draft" else _extract_memo(answer, visible), digest(answer))
        for name, answer in prior_answers.items()
    }
    packets, provenance = {}, {}
    for arm in FINAL_ARMS:
        upstream = "direct_draft" if arm == "direct_review" else "extract"
        if upstream not in checked:
            continue
        (memo, formats), answer_sha = checked[upstream]
        if arm in FACTORIAL:
            memo = _ablate(memo, *FACTORIAL[arm])
        packet = {"instructions": TASK + REVIEW + RECORD, "previous": memo,
                  "documents": [row.copy() for row in documents] if arm.endswith("_raw") or arm == "direct_review" else []}
        packets[arm] = packet
        provenance[arm] = {"upstream": upstream, "upstream_answer_sha": answer_sha,
                           "packet_sha": digest(packet), "first_pass_format": formats.copy()}
    return packets, provenance


def _packet_ids(packet):
    visible = {row["id"] for row in _documents(packet["documents"])}
    memo = packet["previous"]
    if visible or memo is None:
        return visible
    for event in memo.get("events", []):
        visible.update(event.get("event_evidence", []))
        for row in event["observations"] + event["roles"]:
            visible.update(row.get("evidence", []))
    return visible


def score_answer(answer, documents, reference, *, packet=None):
    """Use the unchanged V9 event scorer and retain valid role observations separately."""
    visible = {row["id"] for row in _documents(documents)}
    if packet is not None:
        visible &= _packet_ids(packet)
    direct, roles, invalid_roles = _split_final(answer, visible)
    records, formats = decode(direct, visible, "direct")
    return {**score(records, reference), "format": {**formats, "invalid_roles": invalid_roles},
            "role_observations": roles}
