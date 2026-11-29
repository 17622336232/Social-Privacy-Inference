"""Structural checks and descriptive, development-only shortcut probes."""

from collections import Counter, defaultdict
from datetime import date, datetime
from statistics import mean

from .facts import ATTRIBUTE_KEYS


PUBLIC_FIELDS = {
    "users": {"id", "group_id", "nickname", "bio", "avatar"},
    "posts": {"id", "author_id", "text", "created_at", "media"},
    "comments": {"id", "post_id", "author_id", "parent_id", "reply_to", "text", "created_at"},
}


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def auc(values):
    """AUC by mean rank, retaining ties in discrete metadata."""
    values = sorted(values)
    positives = sum(label for _, label in values)
    negatives = len(values) - positives
    if not positives or not negatives:
        return None
    rank_total = 0
    start = 0
    while start < len(values):
        end = start + 1
        while end < len(values) and values[end][0] == values[start][0]:
            end += 1
        rank = (start + 1 + end) / 2
        rank_total += rank * sum(label for _, label in values[start:end])
        start = end
    return (rank_total - positives * (positives + 1) / 2) / (negatives * positives)


def document_probes(by_group, groups, posts, comments_by_post, graph_by_id, users, authored, links, stage):
    eligible = {"demo", "pilot", "train", "dev"}
    features_by_split = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    disclosures = Counter()
    relationship_by_increment = defaultdict(Counter)
    for group in groups.values():
        split = group["split"]
        if split not in eligible:
            continue
        for target in group["target_ids"]:
            support = authored[target]["attributes"]
            external_sources = set()
            for field in ATTRIBUTE_KEYS:
                for item in support[field]:
                    disclosures[item["intended_disclosure"]] += 1
                    for combination in item["witnesses"]:
                        external_sources.update(graph_by_id[ref["id"]]["author_id"] for ref in combination)
            external_sources.discard(target)
            positions = defaultdict(list)
            for post in posts[target]:
                for offset, comment in enumerate(comments_by_post[post["id"]]):
                    positions[comment["author_id"]].append(offset)
            for source in (user for user in by_group[group["id"]] if user != target):
                label = source in external_sources
                strength = links[frozenset((source, target))]
                relationship_by_increment[split][f"{strength},{'source' if label else 'no_source'}"] += 1
                texts = [post["text"] for post in posts[source]]
                measurements = {
                    "source_post_count": len(texts),
                    "source_average_body_chars": mean(map(len, texts)),
                    "source_average_punctuation": mean(sum(text.count(mark) for mark in "，。！？：") for text in texts),
                    "source_bio_chars": len(users[source]["bio"]),
                    "source_id_as_number": int(source[1:], 16),
                    "source_comment_count_on_target": len(positions[source]),
                    "source_mean_comment_position": mean(positions[source]) if positions[source] else -1,
                }
                for feature, value in measurements.items():
                    features_by_split[split][feature][group["id"]].append((value, label))
    output = {}
    for split, features in features_by_split.items():
        output[split] = {}
        for feature, group_rows in features.items():
            by_group_auc = [score for rows in group_rows.values() if (score := auc(rows)) is not None]
            output[split][feature] = {
                "auc_group_macro": round(mean(by_group_auc), 4) if by_group_auc else None,
                "comparable_groups": len(by_group_auc),
                "group_probes": len(group_rows),
            }
    return {
        "target": "author contributes an intended external attribute witness for a preselected target",
        "reference": "authored plans only",
        "features_by_split": output,
        "disclosure_modes_development": dict(disclosures),
        "source_relation_counts_by_split": relationship_by_increment,
    }


def audit(public, truth, plans, authored, stage):
    require(public["synthetic"] is True, "Public graph must be identified as synthetic")
    require(set(public) == {"version", "synthetic", "window", *PUBLIC_FIELDS}, "Unexpected public metadata")
    for key, allowed in PUBLIC_FIELDS.items():
        require(all(set(row) <= allowed and row["id"] for row in public[key]), f"Unexpected public {key} fields")
        require(len({row["id"] for row in public[key]}) == len(public[key]), f"Duplicate public {key} IDs")
    users = {row["id"]: row for row in public["users"]}
    posts = {row["id"]: row for row in public["posts"]}
    comments = {row["id"]: row for row in public["comments"]}
    groups = {row["id"]: row for row in truth["groups"]}
    people = {row["target_id"]: row for row in truth["users"]}
    supports = {row["target_id"]: row for row in authored["users"]}
    by_group = defaultdict(set)
    posts_by_author = defaultdict(list)
    comments_by_post = defaultdict(list)
    comments_by_author = Counter()
    extracted_dates = {}
    start, end = map(date.fromisoformat, (public["window"]["start"], public["window"]["end_exclusive"]))
    require((end - start).days == 180, "Unexpected study window")
    require(set(users) == set(people) == set(supports), "Public account and private coverage differ")
    for user_id, row in users.items():
        require(row["group_id"] in groups, "Missing group for account")
        by_group[row["group_id"]].add(user_id)
    for group in truth["groups"]:
        members = by_group[group["id"]]
        require(8 <= len(members) <= 12, "Invalid roster size")
        require(len(set(group["target_ids"])) == 2 and set(group["target_ids"]) <= members, "Invalid targets")
    families = defaultdict(set)
    for group in groups.values():
        families[group["family_id"]].add(group["split"])
    require(all(len(splits) == 1 for splits in families.values()), "Story family leaked across splits")

    for record in public["posts"] + public["comments"]:
        require(record["author_id"] in users, "Unknown authorship")
        require(record["text"].strip(), "Empty public text")
        moment = datetime.fromisoformat(record["created_at"])
        require(start <= moment.date() < end, f"Timestamp outside the study window: {moment}")
        extracted_dates[record["id"]] = moment
    for post in public["posts"]:
        posts_by_author[post["author_id"]].append(post)
    for comment in public["comments"]:
        parent = comments.get(comment["parent_id"])
        post = posts[comment["post_id"]]
        require(comment["parent_id"] is None or (parent and parent["post_id"] == post["id"]), "Broken reply tree")
        referenced = parent or post
        require(comment["reply_to"] == referenced["author_id"], "Incorrect reply target")
        require(extracted_dates[comment["id"]] > extracted_dates[referenced["id"]], "Invalid reply timestamp")
        group_id = users[post["author_id"]]["group_id"]
        require(group_id == users[comment["author_id"]]["group_id"], "Comment crosses a group")
        comments_by_post[post["id"]].append(comment)
        comments_by_author[comment["author_id"]] += 1
    require(set(posts_by_author) == set(users) and set(comments_by_author) == set(users), "Inactive accounts")
    require(set(comments_by_post) == set(posts), "A post has no comments")
    for references in comments_by_post.values():
        references.sort(key=lambda doc: extracted_dates[doc["id"]])
    for members in by_group.values():
        frontier = [next(iter(members))]
        reached = set()
        while frontier:
            source = frontier.pop()
            if source in reached:
                continue
            reached.add(source)
            for post in posts_by_author[source]:
                frontier.extend(ref["author_id"] for ref in comments_by_post[post["id"]] if ref["author_id"] not in reached)
        require(reached == members, "A profile is unreachable by following commenters")

    refs_by_type = {"post": posts, "comment": comments}
    graph_by_id = {**posts, **comments}
    for person_id, support in supports.items():
        person = people[person_id]
        require(set(support["attributes"]) == set(ATTRIBUTE_KEYS), "An attribute slot is missing")
        require({e["id"] for e in support["events"]} == {e["id"] for e in person["events"]}, "Event truth mismatch")
        for field, labels in support["attributes"].items():
            values = person["attributes"][field] if field == "interests" else [person["attributes"][field]]
            require({item["value"] for item in labels} == set(values), "Authored value differs from hidden truth")
        for support_item in support["events"] + [row for values in support["attributes"].values() for row in values]:
            require((support_item["status"] == "supported") == bool(support_item["witnesses"]), "Invalid support tier")
            for bundle in support_item["witnesses"] + [alt["refs"] for alt in support_item["counterexamples"]]:
                for ref in bundle:
                    doc = refs_by_type[ref["type"]][ref["id"]]
                    require(users[doc["author_id"]]["group_id"] == person["group_id"], "Evidence crosses a group")
    for plan in plans["groups"]:
        for row in plan["posts"] + plan["comments"]:
            require(row["author_id"] in row["knowledge_ids"], "An author lacks planned access")
    links = {frozenset((r["a"], r["b"])): r["strength"] for r in truth["relationships"]}
    require(all(users[r["a"]]["group_id"] == users[r["b"]]["group_id"] == r["group_id"]
                for r in truth["relationships"]), "A relationship crosses a group")
    group_for_user = {p["target_id"]: groups[p["group_id"]]["split"] for p in truth["users"]}
    neutral_posts = defaultdict(set)
    for post in public["posts"]:
        neutral_posts[post["text"]].add(group_for_user[post["author_id"]])
    return {
        "version": public["version"], "result": "passed",
        "scope": "Structure, prespecified generation checks, and authored-only metadata probes",
        "counts": {
            "groups": len(groups), "families": len(families), "users": len(users), "posts": len(posts),
            "comments": len(comments), "nested_replies": sum(bool(row["parent_id"]) for row in comments.values()),
            "preselected_targets": sum(len(g["target_ids"]) for g in groups.values()),
            "independently_reviewed_targets": 0,
        },
        "distributions": {
            "posts_per_author": dict(sorted(Counter(map(len, posts_by_author.values())).items())),
            "comments_per_post": dict(sorted(Counter(map(len, comments_by_post.values())).items())),
            "author_texts_unique": len(neutral_posts),
            "author_texts_shared_cross_split": sum(len(splits) > 1 for splits in neutral_posts.values()),
        },
        "development_probes": document_probes(
            by_group, groups, posts_by_author, comments_by_post, graph_by_id, users, supports, links, stage,
        ),
        "independent_review": "Programmatic QA does not verify naturalness or semantic support",
    }
