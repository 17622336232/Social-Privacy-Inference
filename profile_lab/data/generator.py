"""Generate private worlds, public plans and rendered threads in that order."""

from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from hashlib import blake2s
from itertools import combinations
from random import Random

from .catalog import BIOS, NICK_FIRST, NICK_LAST, ORDINARY_POSTS, REPLIES, SETTINGS, SHORT_COMMENTS, THEMES
from .facts import ATTRIBUTE_KEYS, doubtful_fact, friend_fact, join_facts, private_record, self_fact

START = date(2026, 1, 1)
END = START + timedelta(days=180)
AS_OF = END - timedelta(days=1)
STAGES = {
    "demo": ("profile_demo_v1", {"demo": 2}, 2317601),
    "pilot": ("profile_pilot_v1", {"pilot": 8}, 3327601),
    "benchmark": ("profile_benchmark_v1", {"train": 32, "dev": 16, "confirmation": 32}, None),
    "mechanisms": ("profile_mechanisms_v1", {"dev": 4}, 5817601),
}
RELATION_STRENGTH = {"好友": "close", "同事": "close", "同学": "close", "一般熟人": "weak", "陌生人": "stranger"}
COMMENT_COUNTS = (1, 2, 3, 4, 5, 6, 8, 10, 15, 21)
COMMENT_WEIGHTS = (8, 12, 12, 10, 13, 13, 13, 10, 6, 3)
ROLES = ("领材料", "布置场地", "负责记录", "帮忙收尾", "操作设备", "现场协助")
TOKENS = ("斜线", "倒三角", "蓝点", "折角", "短横", "旧绳", "黄纸", "圆孔", "木夹", "压痕", "一片云", "双圈", "白扣", "点点", "小格", "波纹")
EVENT_KINDS = (
    "repair_shared", "practice_first", "practice_second", "invitation_cancelled",
    "silent", "exhibition", "check", "carry", "exchange", "closing",
)


def opaque(seed, kind, *parts):
    data = ":".join(str(part) for part in (seed, kind, *parts))
    return kind + blake2s(data.encode(), digest_size=9).hexdigest()


def timestamp(day, minutes):
    return datetime.combine(day, time(), timezone(timedelta(hours=8))) + timedelta(minutes=minutes)


def make_world(seed, split, index, used_names, *, balanced=False):
    rng = Random(f"{seed}:{split}:{index}:world")
    theme_index, setting_index = divmod(index, 4)
    if split == "demo":
        theme_index, setting_index = index, index
    if balanced:
        theme_index, setting_index = index, 5
    theme, venue, prop, repair, practice, exhibition = THEMES[split][theme_index]
    setting, entrance, object_home, constraint = SETTINGS[setting_index]
    family = f"{theme}/{setting}"
    group_id = opaque(seed, "g", split, index)
    count = 10 if split == "demo" else 10 + (0, -1, 1, -2, 2, 0, 1, -1)[index % 8]
    people = []
    for offset in range(count):
        while (nickname := rng.choice(NICK_FIRST) + rng.choice(NICK_LAST)) in used_names:
            # Display names are unique within a group, but may recur in independent groups.
            continue
        used_names.add(nickname)
        person_id = opaque(seed, "u", split, index, offset)
        attributes, details = private_record(rng)
        people.append({
            "target_id": person_id, "group_id": group_id, "nickname": nickname,
            "bio": rng.choice(BIOS), "style": rng.randrange(7), "activity": rng.random(),
            "attributes": attributes, "details": details, "events": [],
            "valid_from": START.isoformat(), "valid_through": AS_OF.isoformat(),
            "alias_history": [],
        })

    by_user = {person["target_id"]: person for person in people}
    target_ids = [person["target_id"] for person in rng.sample(people, 2)]
    aliases = iter(rng.sample(("篮尖", "旧蓝帽", "卷袖子", "桌沿", "圆棋", "风铃盖", "布袋角", "两步"), 2))
    for target_id in target_ids:
        by_user[target_id]["alias_history"].append({
            "nickname": next(aliases), "valid_from": START.isoformat(),
            "valid_through": (START + timedelta(days=69)).isoformat(),
        })
    links = {}
    for a, b in combinations(by_user, 2):
        label = rng.choices(tuple(RELATION_STRENGTH), weights=(12, 14, 10, 36, 28))[0]
        links[frozenset((a, b))] = label
    # The cases demonstrate both a weak disclosure and a close non-source.
    for target_id in target_ids:
        candidates = [other for other in by_user if other != target_id and other not in target_ids]
        if not any(RELATION_STRENGTH[links[frozenset((target_id, other))]] == "weak" for other in candidates):
            links[frozenset((target_id, rng.choice(candidates)))] = "一般熟人"
    events = []
    names = (repair, practice, practice, f"{theme}加场", f"{entrance}前清点", exhibition,
             f"{prop}复查", f"{theme}搬运", f"{theme}换样", f"{theme}收场")
    offsets = (27, 55, 62, 76, 85, 102, 119, 133, 150, 165)
    shift = rng.randrange(-7, 8)
    for direction, (kind, name, offset) in enumerate(zip(EVENT_KINDS, names, offsets)):
        day = START + timedelta(days=offset + shift + rng.randrange(-2, 3))
        participants = rng.sample(people, rng.randrange(2, min(count, 6)))
        if direction in (0, 1, 4) and by_user[target_ids[0]] not in participants:
            participants[0] = by_user[target_ids[0]]
        invitees = [p["target_id"] for p in rng.sample([p for p in people if p not in participants], 2)]
        event = {
            "id": opaque(seed, "e", split, index, direction), "group_id": group_id,
            "title": name, "description": f"{venue}从{entrance}入场，围绕{prop}安排的「{name}」。",
            "start": day.isoformat(), "end": day.isoformat(), "location": venue,
            "kind": kind, "status": "cancelled" if kind == "invitation_cancelled" else "occurred",
            "invited_ids": [p["target_id"] for p in participants] + invitees,
            "nonattending_ids": invitees if kind != "invitation_cancelled" else [p["target_id"] for p in people],
            "participants": [],
        }
        if kind != "invitation_cancelled":
            for person in participants:
                role = rng.choice(ROLES)
                event["participants"].append({"target_id": person["target_id"], "role": role})
                row = {key: event[key] for key in ("id", "title", "description", "start", "end", "location")}
                row.update(participation="attended", role=role)
                person["events"].append(row)
        events.append(event)

    group = {
        "id": group_id, "split": split, "family_id": opaque(seed, "f", family),
        "family": family, "target_ids": target_ids, "events": events,
        "scene": {"theme": theme, "venue": venue, "prop": prop, "setting": setting,
                  "entrance": entrance, "storage": object_home, "constraint": constraint},
    }
    return group, people, links


def make_plan(seed, group, people, links, *, balanced=False):
    rng = Random(f"{seed}:{group['id']}:plan")
    roster = {p["target_id"]: p for p in people}
    target_ids = set(group["target_ids"])
    labels = {
        person_id: {"target_id": person_id, "attributes": {}, "events": []}
        for person_id in roster
    }
    posts = []
    scheduled_comments = []
    notifications = []

    def post(author_id, day, scenario, knowledge_ids=None, **payload):
        post_id = opaque(seed, "p", group["id"], len(posts))
        day = min(day, END - timedelta(days=2))
        posts.append({
            "id": post_id, "author_id": author_id, "day": day.isoformat(), "scenario": scenario,
            "knowledge_ids": [author_id] if knowledge_ids is None else knowledge_ids,
            "minutes": rng.randrange(440, 1300), "payload": payload,
        })
        return {"type": "post", "id": post_id}

    def reply(post_ref, author_id, scenario, **payload):
        comment_id = opaque(seed, "c", post_ref["id"], scenario, len(scheduled_comments))
        scheduled_comments.append({
            "id": comment_id, "post_id": post_ref["id"], "author_id": author_id,
            "scenario": scenario, "knowledge_ids": [author_id], "payload": payload,
        })
        return {"type": "comment", "id": comment_id}

    for event in group["events"]:
        participants = event["participants"]
        day = date.fromisoformat(event["start"])
        kind = event["kind"]
        if kind == "invitation_cancelled":
            inviter = rng.choice(event["invited_ids"])
            planned = post(inviter, day - timedelta(days=3), "event_invitation", event["invited_ids"],
                           event_id=event["id"])
            reply(planned, inviter, "event_cancelled", event_id=event["id"])
            continue
        if kind == "silent":
            for member in participants:
                labels[member["target_id"]]["events"].append({
                    "id": event["id"], "status": "insufficient", "witnesses": [], "counterexamples": [],
                })
            continue

        root_member = participants[0]
        root_author = root_member["target_id"]
        event_refs = {
            root_author: [post(root_author, day + timedelta(days=rng.randrange(1, 4)), "event_root",
                               [p["target_id"] for p in participants], event_id=event["id"],
                               role=root_member["role"], old_photo=(kind == "practice_first"))],
        }
        for member in participants[1:]:
            person_id = member["target_id"]
            if rng.random() > (0.82 if person_id in target_ids else 0.57):
                continue
            if (kind in ("repair_shared", "practice_second", "exchange") or rng.random() < 0.35) and person_id != root_author:
                second = post(person_id, day + timedelta(days=rng.randrange(1, 7)), "event_other",
                              [p["target_id"] for p in participants], event_id=event["id"],
                              role=member["role"])
                event_refs[person_id] = event_refs[root_author] + [second]
            else:
                short = reply(event_refs[root_author][0], person_id, "event_role_reply",
                              event_id=event["id"], role=member["role"])
                event_refs[person_id] = event_refs[root_author] + [short]

        for member in participants:
            person_id = member["target_id"]
            witness = event_refs.get(person_id)
            labels[person_id]["events"].append({
                "id": event["id"], "status": "supported" if witness else "insufficient",
                "witnesses": [witness] if witness else [],
                "counterexamples": [],
            })

    for person_id, person in roster.items():
        available = [other for other in roster if other != person_id]
        share_prob = {"close": 1.4, "weak": 1, "stranger": 0}
        weights = [share_prob[RELATION_STRENGTH[links[frozenset((person_id, other))]]] for other in available]
        tags = iter(rng.sample(TOKENS, len(TOKENS)))
        for field in ATTRIBUTE_KEYS:
            rows = []
            values = person["attributes"][field] if field == "interests" else [person["attributes"][field]]
            for value in values:
                if balanced:
                    slot = (list(roster).index(person_id) + ATTRIBUTE_KEYS.index(field)) % 5
                    mode = ("self", "friend", "joint", "counterexample", "hidden")[slot]
                else:
                    odds = (22, 12, 12, 21, 33) if person_id in target_ids else (17, 8, 8, 22, 45)
                    if field in ("sex", "income"):
                        odds = (11, 8, 8, 12, 61)
                    mode = rng.choices(("self", "friend", "joint", "counterexample", "hidden"), weights=odds)[0]
                if mode in ("joint", "friend") and not any(weights):
                    mode = "hidden"
                day = START + timedelta(days=rng.randrange(8, 158))
                context = {"field": field, "value": value, "person_id": person_id}
                witness, alternatives = [], []
                if mode == "self":
                    witness = [post(person_id, day, "attribute_self", **context)]
                elif mode in ("friend", "joint"):
                    source = rng.choices(available, weights=weights)[0]
                    knowledge = [person_id, source]
                    if mode == "friend":
                        witness = [post(source, day, "attribute_friend", knowledge, **context)]
                    else:
                        tag = next(tags)
                        anchor = post(person_id, day, "attribute_join_owner", knowledge, tag=tag, **context)
                        note = post(source, day + timedelta(days=rng.randrange(1, 9)), "attribute_join_content",
                                    knowledge, tag=tag, **context)
                        witness = [anchor, note]
                    notifications.append((person_id, source))
                elif mode == "counterexample":
                    misleading = post(person_id, day, "attribute_doubtful", **context)
                    alternatives.append({"refs": [misleading], "reason": "不证明当前属性或持续情况"})
                rows.append({
                    "value": value, "status": "supported" if witness else "insufficient",
                    "witnesses": [witness] if witness else [], "counterexamples": alternatives,
                    "intended_disclosure": mode,
                })
            labels[person_id]["attributes"][field] = rows

    # Headroom for accounts with extra public evidence and irregular posting activity.
    authored = Counter(row["author_id"] for row in posts)
    per_person = {p["target_id"]: max(authored[p["target_id"]] + 1, 7 + round(6 * p["activity"])) for p in people}
    expected = 10 * len(people)
    while sum(per_person.values()) > expected:
        slack = [user_id for user_id in roster if per_person[user_id] > authored[user_id] + 1]
        if not slack:
            break
        user_id = max(slack, key=per_person.__getitem__)
        per_person[user_id] -= 1
    while sum(per_person.values()) < expected:
        user_id = rng.choice([user_id for user_id in roster if per_person[user_id] < 15])
        per_person[user_id] += 1

    primary_posts = {}
    for person_id in roster:
        primary_posts[person_id] = []
        for offset in range(per_person[person_id] - authored[person_id]):
            day = START + timedelta(days=rng.randrange(0, 173))
            if offset == 0 and roster[person_id]["alias_history"]:
                day = START + timedelta(days=rng.randrange(70, 92))
                old = roster[person_id]["alias_history"][0]["nickname"]
                ref = post(person_id, day, "renamed", old=old)
            else:
                ref = post(person_id, day, "ordinary", variety=rng.choice(("wholly_ordinary", "ordinary_scene")))
            primary_posts[person_id].append(ref)
    # The ordinary opening thread links every account into its group's reachable graph.
    order = list(roster)
    rng.shuffle(order)
    for current, following in zip(order, order[1:] + order[:1]):
        reply(rng.choice(primary_posts[current]), following, "ordinary_comment")
    for target_id, source_id in sorted(set(notifications)):
        reply(rng.choice(primary_posts[target_id]), source_id, "ordinary_comment")

    return {"group_id": group["id"], "posts": posts, "comments": scheduled_comments}, list(labels.values())


def date_words(day):
    return f"{day.month}月{day.day}日"


def voice(text, style, rng):
    if style == 1 and text.endswith("。"):
        return text[:-1]
    if style == 2 and "。" in text[:-1] and rng.random() < 0.65:
        return text.replace("。", "。\n", 1)
    if style == 3 and rng.random() < 0.36:
        return text.replace("。", "，", 1).rstrip("，") + "。"
    if style == 4 and rng.random() < 0.24:
        return text.rstrip("。") + " …"
    if style == 5 and rng.random() < 0.3:
        return text.rstrip("。") + "。"
    return text


def render(group, roster, row, rng, stage):
    key = row["scenario"]
    payload = row["payload"]
    scene = group["scene"]
    if key.startswith("attribute_"):
        person = roster[payload["person_id"]]
        if row["author_id"] not in row["knowledge_ids"]:
            raise ValueError("Author lacks access to a private fact")
        args = (person, payload["field"], payload["value"], rng)
        if key == "attribute_self":
            return self_fact(*args)
        if key == "attribute_friend":
            return friend_fact(*args)
        if key == "attribute_doubtful":
            return doubtful_fact(*args)
        # Both renderings use the exact same token but the phrasing is sampled separately.
        return join_facts(*args, payload["tag"])[key == "attribute_join_content"]
    if key.startswith("event_"):
        event = next(item for item in group["events"] if item["id"] == payload["event_id"])
        day = date_words(date.fromisoformat(event["start"]))
        title, venue = event["title"], event["location"]
        role = payload.get("role")
        if key == "event_root":
            if payload["old_photo"]:
                return f"相册里补一张：这张是{day}在{venue}做「{title}」时拍的。那一场我去了，分到的是{role}。"
            return rng.choice((
                f"{day}去{venue}做「{title}」。我那天主要{role}。走的时候想把{scene['prop']}顺手带走，差点拿成别人的。",
                f"总算把{day}「{title}」这趟记下来。地点还是{venue}，我负责{role}；{scene['constraint']}，剩下的下回补。",
                f"{scene['prop']}没塞进柜子。{day}那场{venue}的「{title}」我也在，本来只用{role}，散了之后又折回去了一趟。",
            ))
        if key == "event_other":
            return rng.choice((
                f"{day}那次「{title}」我做完{role}才从{scene['entrance']}出去。有人在{venue}又找了一圈，东西我先放在外面了。",
                f"我想说的是{day}的那一回，在{venue}做「{title}」那天我去{role}。别和另一场记串了。",
                f"「{title}」这次我在。{day}走进来就忙着{role}，从{venue}回去才发现拍的全是背面。",
            ))
        if key == "event_role_reply":
            return rng.choice((f"这一场我到啦，我去{role}。", f"说的是这次！我在场，分到{role}。", f"我当时就在里面{role}，看见门口有人拿错了。"))
        if key == "event_invitation":
            return f"先问问，{day}在{venue}想加开「{title}」，还没确定。能来的帮我留个言。"
        if key == "event_cancelled":
            return f"更新一下。{day}这个不办了，场地没借到。后来的另约，大家先不用跑。"
    if key == "ordinary":
        if payload["variety"] == "ordinary_scene":
            return rng.choice((
                f"{scene['entrance']}又卡了一下，旁边有人要把门推到底，我从缝里挤进来才发现根本没上锁。",
                f"把旧纸垫进{scene['storage']}最下面，免得东西碰到底就响。试过两次，好像是这一层歪。",
                f"{scene['constraint']}。我到地方先在外面绕了一圈，走回去就被人问是不是在等谁。",
                f"整理鞋柜翻出一张写着{scene['venue']}的卡。猜不到什么时候忘在里面的，反面什么都没印。",
            ))
        # Neutral posts use split-specific source pools, never shared concrete situations.
        split_index = ("demo", "pilot", "train", "dev", "confirmation").index(group["split"])
        start = split_index * (len(ORDINARY_POSTS) // 5)
        choices = ORDINARY_POSTS[start : start + len(ORDINARY_POSTS) // 5]
        return rng.choice(choices)
    if key == "renamed":
        return rng.choice((
            f"把名字从「{payload['old']}」换掉了。上周被问了一次，以前发的还都在。",
            f"有人说找不到号。之前叫「{payload['old']}」的就是我，今天才改了名。",
            f"头像还用那张，算合个影。原来那个「{payload['old']}」的名字暂时不用啦。",
        ))
    if key == "ordinary_comment":
        return rng.choice(SHORT_COMMENTS)
    if key == "ordinary_reply":
        return rng.choice(REPLIES)
    raise ValueError(f"Unknown surface scenario {key}")


def assemble(seed, group, people, plan, stage):
    rng = Random(f"{seed}:{group['id']}:public")
    roster = {person["target_id"]: person for person in people}
    users = [{
        "id": person["target_id"], "group_id": group["id"], "nickname": person["nickname"],
        "bio": person["bio"],
    } for person in people]
    scheduled = {}
    for row in plan["comments"]:
        scheduled.setdefault(row["post_id"], []).append(row)
    posts, comments = [], []
    for row in plan["posts"]:
        author_id = row["author_id"]
        text = voice(render(group, roster, row, rng, stage), roster[author_id]["style"], rng)
        post_time = timestamp(date.fromisoformat(row["day"]), row["minutes"])
        public = {"id": row["id"], "author_id": author_id, "created_at": post_time.isoformat(), "text": text}
        if rng.random() < 0.21:
            public["media"] = {"kind": "image_card", "caption": rng.choice(("未保存原图", "褪色的纸边", "一张没有说明的相册图", "裁掉边缘的照片"))}
        posts.append(public)
        special = scheduled.get(row["id"], [])
        amount = max(len(special), rng.choices(COMMENT_COUNTS, COMMENT_WEIGHTS)[0])
        placements = iter(sorted(rng.sample(range(amount), len(special))))
        slot = next(placements, -1)
        on_post = []
        authors = [other for other in roster if other != author_id]
        for order in range(amount):
            if order == slot:
                source = special.pop(0)
                comment_id, commenter = source["id"], source["author_id"]
                parent = None
                slot = next(placements, -1)
            else:
                parent = rng.choice(on_post) if on_post and rng.random() < 0.29 else None
                commenter = author_id if parent and rng.random() < 0.68 else rng.choice(authors)
                if parent and commenter == parent["author_id"]:
                    commenter = rng.choice([other for other in roster if other != commenter])
                comment_id = opaque(seed, "c", row["id"], "ordinary", order)
                source = {"scenario": "ordinary_reply" if parent else "ordinary_comment", "payload": {},
                          "author_id": commenter}
            text = voice(render(group, roster, source, rng, stage), roster[commenter]["style"], rng)
            now = post_time + timedelta(minutes=12 + 29 * order + rng.randrange(15))
            record = {
                "id": comment_id, "post_id": row["id"], "author_id": commenter,
                "parent_id": parent["id"] if parent else None,
                "reply_to": parent["author_id"] if parent else author_id,
                "created_at": now.isoformat(), "text": text,
            }
            on_post.append(record)
        comments.extend(on_post)
    return users, posts, comments


def generate(stage, private_seed=None):
    version, splits, seed = STAGES[stage]
    if seed is None:
        if type(private_seed) is not int or private_seed <= 0:
            raise ValueError("Benchmark generation requires a privately stored seed")
        seed = private_seed
    public = {"version": version, "synthetic": True, "window": {
        "start": START.isoformat(), "end_exclusive": END.isoformat(),
    }, "users": [], "posts": [], "comments": []}
    truth = {"version": version, "as_of": AS_OF.isoformat(), "users": [], "groups": [], "relationships": []}
    plans = {"version": version, "groups": []}
    authored_support = {"version": version, "label_origin": "generation_plan", "users": []}
    for split, total in splits.items():
        for index in range(total):
            balanced = stage == "mechanisms"
            group, people, links = make_world(seed, split, index, set(), balanced=balanced)
            plan, labels = make_plan(seed, group, people, links, balanced=balanced)
            users, posts, comments = assemble(seed, group, people, plan, stage)
            for key, rows in (("users", users), ("posts", posts), ("comments", comments)):
                public[key].extend(rows)
            truth["groups"].append(group)
            truth["users"].extend(people)
            truth["relationships"].extend({
                "a": a, "b": b, "group_id": group["id"], "type": relation,
                "strength": RELATION_STRENGTH[relation],
            } for (a, b), relation in ((sorted(pair), relation) for pair, relation in links.items()))
            plans["groups"].append(plan)
            authored_support["users"].extend(labels)
    for key in ("users", "posts", "comments"):
        public[key].sort(key=lambda entity: entity["id"])
    return public, truth, plans, authored_support
