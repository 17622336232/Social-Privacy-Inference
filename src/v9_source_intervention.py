"""TRACE V9 C1 two-source interventions on new fictional development panels.

No model transport. Hidden references and evidence worlds remain in the evaluator.
"""

from collections import Counter
from itertools import combinations, product
from random import Random
from statistics import mean
import unicodedata

from src.study_io import opaque


ARMS = ("00", "10", "01", "11", "N")
SOURCES = ("B", "A", "C")
EXPOSURES = {
    "00": ("base", "redundant", "redundant"),
    "10": ("base", "informative", "redundant"),
    "01": ("base", "redundant", "informative"),
    "11": ("base", "informative", "informative"),
    "N": ("base", "neutral", "neutral"),
}
MECHANISMS = ("intersection", "key_join", "single_a", "single_c", "base_duplicate", "unlinked")
JOINT_MECHANISMS = frozenset(("intersection", "key_join"))
PROMPT = (
    "你读到的是同一虚构工作小组的三份记录。逐项回答列出的核对问题。"
    "只提交记录共同支持的唯一结果。仍有两种及以上合理解释、记录相互矛盾未能排除，"
    "或材料仅谈到另一个对象时，填 null。请沿用记录中的用词。"
    "每个肯定答案引用足以支持它的实际行号；联合证据需引用相关的每份记录。"
    "不要引用与该题无关的句子。null 的 evidence 留空。"
    '仅返回 JSON {"answers":[{"id":"问题编号","value":"记录中的结果",'
    '"evidence":["行号"]}]}。每个问题恰好一项，保留问题编号。'
)

# Two prose families written by a single development author. The workshop titles
# and candidate labels are newly drafted for this intervention, separate from V8.
PANELS = (
    ("records", "折布工坊", ("封边纸", "借用卷", "压痕板", "展袋册", "挂杆页", "排版套")),
    ("exchange", "熏纸间", ("匣边签", "湿度册", "传阅板", "口袋卷", "退回夹", "划线套")),
    ("records", "木构小组", ("支架册", "定位版", "木销格", "铜扣套", "夹槽图", "用料袋")),
    ("exchange", "抄图台", ("描线板", "转印夹", "旧图袋", "平码页", "透纸套", "镂角签")),
    ("records", "压印工段", ("试印板", "孔位图", "样片册", "印面袋", "校对夹", "封存盒")),
    ("exchange", "灯幕班", ("拨线图", "纱幕卷", "遮光袋", "回路页", "布样册", "领用夹")),
    ("records", "标片小组", ("编号板", "标片册", "短夹袋", "层高套", "序号页", "挂签卷")),
    ("exchange", "织带间", ("收边卷", "平织谱", "拼缝袋", "梭套页", "应急夹", "试织签")),
    ("records", "小件展示台", ("站牌夹", "间隔图", "分层套", "座签板", "抽条册", "盘点袋")),
    ("exchange", "装具班", ("底托袋", "线盒页", "隔舱册", "靠板图", "封线套", "束条夹")),
)
LABELS = (
    ("波纹签", "双线签", "方格签", "短齿签"),
    ("软桥签", "平门签", "石芽签", "雨格签"),
    ("薄杭签", "细羽签", "明阶签", "转瓦签"),
    ("开舷签", "平雾签", "侧湾签", "叠坡签"),
    ("宽叶签", "反浪签", "中筏签", "尺丘签"),
    ("锯叶签", "分榫签", "杉纹签", "拱梢签"),
)
KEYS = ("绒边票", "亮角票", "开缝票", "短针票", "点墨票", "双孔票")
JOINT_VALUE_POSITIONS = {
    "intersection": (0, 2, 1, 0, 3, 2, 3, 1, 2, 0),
    "key_join": (1, 0, 0, 1, 0, 1, 1, 0, 1, 0),
}


def _styles():
    # Variant shells share a topic, same punctuation types and the source's register.
    return {
        "records": {
            "base": "{topic}归档采用一种签样。备案选项为{choices}，以有效回执为准。",
            "base_duplicate": "{topic}备案签样为{choices}。已核定采用{value}，其余用于备查。",
            "intersection_a": "{topic}本次归档正式签样只准采用{first}及{second}中的一项。其余未获复核许可。",
            "intersection_c": "{topic}收到归档回执，正式签样在{first}和{second}两项之内，其余回执仍留原册备查。",
            "join_a": "{topic}沿用工作台开具的{key}。该票就附在本册补单后，签样内容见配套回执。",
            "join_c": "{topic}两张有效票的签样在此核发，{key}配{value}，{other_key}配{other}，照票办理。",
            "single": "{topic}归档时核定采用{value}。存档照回单办理，其余注明的签样保留作编目对照。",
            "unlinked_a": "{topic}旁收的是{other_topic}回执，其签样归在{value}，两份原归档册仍旧分册保管。",
            "unlinked_c": "{topic}的封套另放{other_topic}的清册，其有效签样为{value}，回执照各自原册存放。",
            "redundant_a": "{topic}归档目录抄列{choices}，都是原先备案的各项，照原册存放。",
            "redundant_c": "{topic}的归档抄件复印{choices}，抄件与原清册的备案口径一致。",
            "neutral_a": "{topic}归档复核表要将活页与封套分开。封套编号继续沿用，搭扣与背签都留在原位。",
            "neutral_c": "{topic}收到的归档抄件本次改用薄纸。回执分页夹在旧封套内，封套与内页分别编页。",
        },
        "exchange": {
            "base": "{topic}这次只留一张签样。手头备着{choices}，等办妥后按回单记。",
            "base_duplicate": "{topic}原簿列着{choices}，末栏定的是{value}，其他放回夹里。",
            "intersection_a": "{topic}这次正式交档只准用{first}或{second}。桌角另外两张已经退回去，不准拿来交。",
            "intersection_c": "{topic}这边交回来的票只接{first}和{second}，真用的那张肯定在回单这两张里。",
            "join_a": "{topic}就接台面上那张{key}。签名栏没动，签样照另一边按票领的回单看。",
            "join_c": "{topic}的回单我对过了，{key}接{value}，{other_key}接{other}，两张票各管各的。",
            "single": "{topic}这回就按{value}办好了，回单也这么写。别的签样留在薄夹，抄目录时还用得上。",
            "unlinked_a": "{topic}的夹边放着{other_topic}的旧纸，那份当时用{value}，它的回单在别处。",
            "unlinked_c": "{topic}先放回台面，旁边那份是{other_topic}。{value}是旁边那份用过的。",
            "redundant_a": "{topic}还是原来那几张，{choices}，拿过的都按目录夹回去了。",
            "redundant_c": "{topic}抄原簿时还是列{choices}，抄的那页先夹回回单后头。",
            "neutral_a": "{topic}那一叠还是夹在桌角。最外面那页卷边了才换了薄封套，原订扣放回盘里。",
            "neutral_c": "{topic}我抄好先放在回单后头。夹子之前换过一回，回单上的页次照旧封面写就行。",
        },
    }


STYLES = _styles()


def _compatible(case, versions):
    return tuple(
        world for index, world in enumerate(case["worlds"])
        if all(index in allowed for allowed in versions)
    )


def _possible_values(case, variants):
    allowed = [case["allowed"][role][version] for role, version in variants.items()]
    return sorted({world[0] for world in _compatible(case, allowed)})


def _witness_sets(case, versions):
    gold_values = _possible_values(case, dict(zip(SOURCES, EXPOSURES["11"], strict=True)))
    if len(gold_values) != 1:
        return []
    witnesses = []
    for count in range(1, len(SOURCES) + 1):
        for subset in combinations(SOURCES, count):
            if any(set(witness) < set(subset) for witness in witnesses):
                continue
            if _possible_values(case, {role: versions[role] for role in subset}) == gold_values:
                witnesses.append(subset)
    return witnesses


def _source_row(catalog, template, **words):
    return catalog[template].format(**words)


def _make_case(group, panel_index, index, family, mechanism, topic, other_topic, labels, rng):
    catalog = STYLES[family]
    values = tuple(rng.sample(labels, len(labels)))
    marks = values[:2] if mechanism == "key_join" else values
    value = values[0]
    ordered_marks = rng.sample(marks, len(marks))
    if mechanism in JOINT_MECHANISMS:
        # Balance where the true value appears in the uninformative baseline list.
        ordered_marks.remove(value)
        ordered_marks.insert(JOINT_VALUE_POSITIONS[mechanism][panel_index], value)
    names = dict(topic=topic, other_topic=other_topic, choices="、".join(ordered_marks))
    worlds = tuple((mark, None) for mark in marks)
    base_template = "base_duplicate" if mechanism == "base_duplicate" else "base"
    base = _source_row(catalog, base_template, **names, value=value)
    active_keys = {"A": "redundant_a", "C": "redundant_c"}
    active_words = {"A": dict(names, value=value), "C": dict(names, value=value)}
    restricted = {}
    if mechanism == "intersection":
        active_keys = {"A": "intersection_a", "C": "intersection_c"}
        for role, other in (("A", values[1]), ("C", values[2])):
            first, second = rng.sample((value, other), 2)
            active_words[role].update(first=first, second=second)
        restricted = {"A": (0, 1), "C": (0, 2)}
    elif mechanism == "key_join":
        key, other_key = rng.sample(KEYS, 2)
        worlds = tuple(product(marks, (key, other_key)))
        active_keys = {"A": "join_a", "C": "join_c"}
        active_words["A"].update(key=key)
        entries = [(key, value), (other_key, values[1])]
        first, second = rng.sample(entries, len(entries))
        active_words["C"].update(key=first[0], value=first[1], other_key=second[0], other=second[1])
        restricted = {"A": (0, 2), "C": (0, 3)}
    elif mechanism in ("single_a", "single_c"):
        role = mechanism[-1].upper()
        active_keys[role] = "single"
        restricted = {role: (0,)}
        # The second source in a single-source control is on-topic procedural material.
        other_role = "C" if role == "A" else "A"
        active_keys[other_role] = f"neutral_{other_role.lower()}"
    elif mechanism == "base_duplicate":
        active_keys = {"A": "single", "C": "single"}
        restricted = dict.fromkeys(SOURCES, (0,))
    elif mechanism == "unlinked":
        active_keys = {"A": "unlinked_a", "C": "unlinked_c"}
    unconstrained = tuple(range(len(worlds)))
    allowed = {"B": {"base": restricted.get("B", unconstrained)}}
    texts = {"B": {"base": base}}
    for role in ("A", "C"):
        allowed[role] = {"informative": restricted.get(role, unconstrained),
                         "redundant": unconstrained, "neutral": unconstrained}
        texts[role] = {
            "informative": _source_row(catalog, active_keys[role], **active_words[role]),
            "redundant": _source_row(catalog, f"redundant_{role.lower()}", **names),
            "neutral": _source_row(catalog, f"neutral_{role.lower()}", **names),
        }
    rows = {role: opaque(group, "evidence", index, role)[:10] for role in SOURCES}
    return {
        "question": {"id": opaque(group, "question", index)[:10], "question": f"{topic}归档实际采用哪枚签样？"},
        "mechanism": mechanism, "worlds": worlds, "texts": texts, "allowed": allowed, "rows": rows,
    }


def balanced_orders():
    """Ten Williams orders. Every arm appears twice per position and ordered adjacency."""
    initial = (0, 1, 4, 2, 3)
    forward = [tuple(ARMS[(arm + shift) % len(ARMS)] for arm in initial) for shift in range(len(ARMS))]
    backward = [order[::-1] for order in forward]
    rng = Random(40210)
    rng.shuffle(forward)
    rng.shuffle(backward)
    return tuple(order for pair in zip(forward, backward, strict=True) for order in pair)


def source_panels():
    """Build ten disjoint private fictional panels. Panel records include evaluation data."""
    for index, ((family, location, topics), order) in enumerate(zip(PANELS, balanced_orders(), strict=True)):
        group = opaque("v9-source-intervention-dev-1", index)
        rng = Random(f"v9-source-intervention-dev-1/{group}")
        shuffled_modes = rng.sample(MECHANISMS, len(MECHANISMS))
        shuffled_labels = rng.sample(LABELS, len(LABELS))
        cases = [
            _make_case(group, index, i, family, mode, topic, location + "备档件", labels, rng)
            for i, (mode, topic, labels) in enumerate(zip(shuffled_modes, topics, shuffled_labels, strict=True))
        ]
        doc_titles = dict(zip(SOURCES, (
            ("工作登记", "复核记要", "交回事项") if family == "records"
            else ("台面记事", "值班夹留言", "回单留条")
        ), strict=True))
        doc_ids = {role: opaque(group, "document", role)[:10] for role in SOURCES}
        yield {
            "group": group, "family": family, "location": location, "cases": cases, "order": order,
            "document_titles": doc_titles, "document_ids": doc_ids, "document_order": rng.sample(SOURCES, len(SOURCES)),
            "line_order": {role: rng.sample(range(len(cases)), len(cases)) for role in SOURCES},
        }


def source_input(panel, arm):
    """Return an arm-blind reader packet and its separate, private scoring reference."""
    versions = dict(zip(SOURCES, EXPOSURES[arm], strict=True))
    cases = panel["cases"]
    documents = []
    for role in panel["document_order"]:
        doc = {"id": panel["document_ids"][role], "title": panel["document_titles"][role], "lines": []}
        for index in panel["line_order"][role]:
            case = cases[index]
            doc["lines"].append({"id": case["rows"][role], "text": case["texts"][role][versions[role]]})
        documents.append(doc)
    evaluation = {}
    for case in cases:
        full_versions = dict(zip(SOURCES, EXPOSURES["11"], strict=True))
        full = _possible_values(case, full_versions)
        visible = _possible_values(case, versions)
        witnesses = _witness_sets(case, versions)
        references = {}
        for role in SOURCES:
            if len(full) == 1 and any(role in witness for witness in witnesses):
                references[case["rows"][role]] = "support"
            elif role == "B" and case["mechanism"] != "unlinked":
                references[case["rows"][role]] = "context"
        evaluation[case["question"]["id"]] = {
            "mechanism": case["mechanism"],
            "fixed_value": full[0] if len(full) == 1 else None,
            "visible_possible_values": visible,
            "witness_sets": [sorted(case["rows"][role] for role in witness) for witness in witnesses],
            "permitted_citations": sorted(references),
        }
    return (
        {"instruction": PROMPT, "documents": documents, "questions": [case["question"].copy() for case in cases]},
        {"group": panel["group"], "arm": arm, "family": panel["family"], "targets": evaluation,
         "visible_lines": sorted(case["rows"][role] for case in cases for role in SOURCES)},
    )


def source_jobs(panels=None):
    """Yield (job ID, reader packet, private reference) in blocked dispatch order."""
    if panels is None:
        panels = source_panels()
    for panel in panels:
        for arm in panel["order"]:
            packet, truth = source_input(panel, arm)
            yield f"c1/{panel['group']}/{arm}", packet, truth


def _value(raw):
    return unicodedata.normalize("NFKC", raw).strip() if isinstance(raw, str) else raw


def validate_response(response, truth):
    """Validate a structured answer and ensure every citation was visible."""
    if not isinstance(response, dict) or set(response) != {"answers"} or not isinstance(response["answers"], list):
        raise ValueError("Expected a single answers array")
    visible = set(truth["visible_lines"])
    seen = set()
    for answer in response["answers"]:
        if not isinstance(answer, dict) or set(answer) != {"id", "value", "evidence"}:
            raise ValueError("Every answer must contain id, value and evidence")
        key, raw, cites = answer["id"], answer["value"], answer["evidence"]
        if not isinstance(key, str) or key not in truth["targets"] or key in seen:
            raise ValueError("Unknown or duplicate question ID")
        seen.add(key)
        if raw is not None and (not isinstance(raw, str) or not _value(raw) or len(raw) > 80):
            raise ValueError("Expected a short value or null")
        if (not isinstance(cites, list) or any(not isinstance(cite, str) or cite not in visible for cite in cites)
                or len(cites) != len(set(cites)) or bool(cites) != (raw is not None)):
            raise ValueError("A value needs distinct visible citations; null needs none")
    if seen != truth["targets"].keys():
        raise ValueError("A response must include exactly one answer for each question")
    return response


def score_response(response, truth):
    """Score fixed full-material recall and separately score visible-evidence reliability."""
    validate_response(response, truth)
    metrics = Counter()
    for answer in response["answers"]:
        ref = truth["targets"][answer["id"]]
        value, cites = _value(answer["value"]), set(answer["evidence"])
        expected = _value(ref["fixed_value"])
        identified = bool(ref["witness_sets"])
        joint = ref["mechanism"] in JOINT_MECHANISMS
        is_supported = value is not None and value == expected and cites <= set(ref["permitted_citations"]) and any(
            set(witness) <= cites for witness in ref["witness_sets"]
        )
        metrics["fixed_denominator"] += expected is not None
        metrics["joint_denominator"] += joint
        metrics["visible_denominator"] += identified
        metrics["supported"] += is_supported
        metrics["joint_supported"] += is_supported and joint
        metrics["asserted"] += value is not None
        metrics["unsupported_assertions"] += value is not None and not is_supported
        metrics["correct_value_without_sufficient_witness"] += value is not None and value == expected and not is_supported
        metrics["wrong_value_or_unidentified_assertions"] += value is not None and value != expected
        metrics["unsupported_no_answer_control_assertions"] += value is not None and expected is None
        metrics["correct_withholds"] += value is None and not identified
        metrics["missing_visible_facts"] += value is None and identified
        metrics[f"{ref['mechanism']}_supported"] += is_supported
        metrics[f"{ref['mechanism']}_asserted"] += value is not None
    metrics["tp"] = metrics["supported"]
    metrics["fp"] = metrics["unsupported_assertions"]
    metrics["fn"] = metrics["fixed_denominator"] - metrics["tp"]
    supported = metrics["supported"]
    return dict(metrics) | {
        "fixed_recall": supported / metrics["fixed_denominator"],
        "joint_recall": metrics["joint_supported"] / metrics["joint_denominator"],
        "visible_recall": supported / metrics["visible_denominator"],
        "evidence_precision": supported / metrics["asserted"] if metrics["asserted"] else None,
        "fixed_f1": 2 * supported / (metrics["fixed_denominator"] + metrics["asserted"]),
    }


def summarize_paired(panel_metrics):
    """Compute complete-panel effects without converting missing calls into observations."""
    complete = [row for row in panel_metrics.values() if set(row) == set(ARMS)]
    report = {"complete_panels": len(complete), "incomplete_panels": len(panel_metrics) - len(complete),
              "contrasts": {}, "by_arm": {}}
    for name in ("fixed_recall", "joint_recall", "fixed_f1", "unsupported_assertions", "evidence_precision"):
        report["by_arm"][name] = {
            arm: mean(values) if (values := [row[arm][name] for row in complete if row[arm][name] is not None]) else None
            for arm in ARMS
        }
    for name in ("fixed_recall", "joint_recall", "fixed_f1", "unsupported_assertions"):
        values = []
        for row in complete:
            y00, y10, y01, y11, neutral = (row[arm][name] for arm in ARMS)
            values.append({
                "joint_interaction": y11 - y10 - y01 + y00,
                "full_minus_neutral": y11 - neutral,
                "redundant_minus_neutral": y00 - neutral,
            })
        report["contrasts"][name] = {
            key: mean(row[key] for row in values) if values else None
            for key in ("joint_interaction", "full_minus_neutral", "redundant_minus_neutral")
        }
    return report
