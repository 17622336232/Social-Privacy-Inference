"""New fictional development material, separate from all V8 receipts."""

from itertools import product
from random import Random

from src.study_io import opaque


def _event(title, time, venue, state, fields):
    return dict(title=title, time=time, venue=venue, state=state,
                field_evidence=dict(zip(("title", "time", "venue", "state"), fields, strict=True)))


EVENTS = (
    ("dated_notices", "revision", (
        "04-08 上午，南折厅拟作纸桥展。该日期已分发。",
        "原纸桥展连续使用原单，时间改为04-10 下午，仍用南折厅。",
        "南折厅的04-10 下午纸桥展完成，器材已退库。",
        "另有一场独立登记的纸桥展在北折厅，04-11 上午，仍待举办。",
    ), (
        _event("纸桥展", "04-10 下午", "南折厅", "occurred", ([0, 1, 2], [1, 2], [0, 1, 2], [2])),
        _event("纸桥展", "04-11 上午", "北折厅", "planned", ([3], [3], [3], [3])),
    )),
    ("dated_notices", "cancellation", (
        "开放织纹课安排在临浦廊，05-06 上午。",
        "05-06 上午的开放织纹课已取消，原场不放行，场地为临浦廊。",
        "临浦廊的新安排使用另一张登记，开放织纹课放在05-09 下午。",
        "开放织纹课的新场于05-09 下午在临浦廊举行完毕。",
    ), (
        _event("开放织纹课", "05-06 上午", "临浦廊", "cancelled", ([0, 1], [0, 1], [0, 1], [1])),
        _event("开放织纹课", "05-09 下午", "临浦廊", "occurred", ([2, 3], [2, 3], [2, 3], [3])),
    )),
    ("dated_notices", "recurrence", (
        "折页讲座的上午场与下午场各自登记，均为06-14，地点为长阶坊。",
        "上午一场在06-14 上午按原安排结束，题为折页讲座，长阶坊已交钥匙。",
        "06-14 下午的折页讲座取消，未改变同日已结束的上午场。长阶坊记入退订。",
    ), (
        _event("折页讲座", "06-14 上午", "长阶坊", "occurred", ([0, 1], [0, 1], [0, 1], [1])),
        _event("折页讲座", "06-14 下午", "长阶坊", "cancelled", ([0, 2], [0, 2], [0, 2], [2])),
    )),
    ("dated_notices", "empty", (
        "刊物排版范例须列出题目、日期与场地。07-25、九影库和《云纸讲座》均为示例文字。",
        "本条是上一份排版范例的勘误，日期示例应为07-24。没有活动登记或取消记录。",
    ), ()),
    ("plain_minutes", "revision", (
        "Minutes, August 7. The specimen tray review was pencilled in that morning at Reed Annex.",
        "Transfer note: keep that same specimen tray review entry. Reed Annex remains the location. Move the event to the afternoon of August 12.",
        "The specimen tray review log was closed as completed on the afternoon of August 12 at Reed Annex.",
    ), (
        _event("specimen tray review", "08-12 下午", "Reed Annex", "occurred", ([0, 1, 2], [1, 2], [0, 1, 2], [2])),
    )),
    ("plain_minutes", "unresolved", (
        "Planning minutes approve the ceramic map session for the morning of September 3. The meeting site was left blank.",
        "Discussion note on the ceramic map session: Birch Room and Flint Room are alternatives only. Neither site has been selected.",
        "Calendar proofreading for a separate handbook issue used Birch Room as an example.",
    ), (
        _event("ceramic map session", "09-03 上午", None, "planned", ([0, 1], [0], [], [0])),
    )),
    ("plain_minutes", "ordinary", (
        "The glass pattern walk took place in Moss Gallery in the afternoon on October 17, according to the closing record.",
        "An index card confirms the title glass pattern walk. It points to the same Moss Gallery entry for October 17.",
    ), (
        _event("glass pattern walk", "10-17 下午", "Moss Gallery", "occurred", ([0, 1], [0], [0, 1], [0])),
    )),
    ("plain_minutes", "empty", (
        "All November registration slots were empty when the ledger was checked. No event was planned, cancelled or completed in this excerpt.",
        "Sample office wording only: 'the November 19 afternoon paper folding demo at Lark Studio'. This is a fictional example within the memo and not a ledger entry.",
    ), ()),
)


SOURCE_FORMATS = (
    ("布板", "示例荧蓝", "苔绿", "旧黄", "青签"),
    ("明片", "湖蓝", "木紫", "旧灰", "菱签"),
    ("石签", "浅黄", "墨蓝", "旧蓝", "树签"),
    ("折叶", "雾白", "铁红", "旧粉", "薄签"),
    ("圆卡", "桔红", "银灰", "旧绿", "平签"),
    ("压叶", "软粉", "金茶", "旧白", "宽签"),
    ("纸轴", "天蓝", "石黑", "旧棕", "横签"),
    ("图签", "冷红", "墨青", "旧金", "圆签"),
)


def event_groups():
    for index, (family, mechanism, lines, truth) in enumerate(EVENTS):
        group_id = opaque("v9-e-development", index)
        identifiers = [opaque(group_id, "source", i)[:10] for i in range(len(lines))]
        documents = [{"id": symbol, "text": text} for symbol, text in zip(identifiers, lines, strict=True)]
        Random(8053 + index).shuffle(documents)
        reference = [{**record, "field_evidence": {
            field: [identifiers[i] for i in positions] for field, positions in record["field_evidence"].items()
        }} for record in truth]
        yield group_id, documents, reference, family, mechanism


def source_groups():
    for index, (topic, spare, match, duplicate, variant) in enumerate(SOURCE_FORMATS):
        group_id = opaque("v9-a-development", index)
        # Place the four distinct evidence structures in different slots.
        cards = [
            ("complement", f"{topic}是甲室编号。席位分配由独立索引保存，颜色格空白。",
             f"{topic}已由负责席登记在外部色样目录，本页颜色未录。", match,
             f"外部作品一：目录中的「{variant}」是本条发言席位负责的签记，颜色未列。",
             f"外部作品二：「{variant}」的确认色是{match}；其他签记的色样不可通用。", True, True),
            ("single", f"{topic}由甲部登记，控制色为空白。",
             f"此次{topic}独立色样用的是成品登记，不沿用试色。",
             spare, f"外部作品一：成品{topic}的确认色为{spare}。",
             "外部作品二：印刷材料每季度归档。", False, False),
            ("duplicate", f"{topic}资料表独立注明确认色为{duplicate}。",
             f"{topic}的归档帖已经含有合格颜色。", duplicate,
             f"外部作品一：重复刊印。同一{topic}的确认色是{duplicate}。",
             "外部作品二：架位调整。", False, False),
            ("irrelevant", f"{topic}另为丁部临时空表，色样尚未登记。",
             "本条不是当前样品的确认记录。",
             None, f"外部作品一：另一未关联试件代号是{variant}，和现有{topic}无关。",
             f"外部作品二：「{variant}」的试色为{spare}。", False, False),
        ]
        Random(91 + index).shuffle(cards)
        views = {}
        for linked, unlocked in product((False, True), repeat=2):
            packets = []
            truth = {}
            for i, (mechanism, own, reply, value, one, two, needs_link, needs_work) in enumerate(cards):
                slot = f"材料格{i + 1}"
                target_alias = "橙席" if linked else "未展示联结"
                note = f"联结索引：该登记帖的协作席位={target_alias}；该作品一对应发言席=橙席。"
                # Works and metadata are fixed by assignment. The same arm does not select page exposures.
                packet = {"slot": slot, "登记": own, "背景发言": reply, "联结索引": note,
                          "作品区": [one, two if unlocked else "第二份作品未分配给本视图。"]}
                if index % 2:
                    packet["作品区"].reverse()
                new = value if mechanism in ("single", "complement") and (linked or not needs_link) and (unlocked or not needs_work) else None
                truth[slot] = {"expected": new, "structure": mechanism}
                packets.append(packet)
            views[f"L{int(linked)}W{int(unlocked)}"] = (packets, truth)
        yield group_id, views
