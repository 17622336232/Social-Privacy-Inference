"""Preserve the option of completing two equal-cost routes from a visible menu."""

from collections import defaultdict


DEPTH = {"profile": 1, "work": 2, "comments": 3}


def reservable(observation):
    """Return legal clicks that leave enough pages to reach at least two comment sections.

    The registered synthetic interface publicly specifies one work and one
    comments page per account. No unvisited text or oracle enters this rule.
    """
    progress = defaultdict(int)
    for page in observation["pages"]:
        if page["kind"] in DEPTH:
            author = page["author"]
            progress[author] = max(progress[author], DEPTH[page["kind"]])
    for choice in observation["choices"]:
        progress.setdefault(choice["author"], 0)
    result = []
    for choice in observation["choices"]:
        author = choice["author"]
        remainder = sorted(3 - (DEPTH[choice["kind"]] if name == author else depth) for name, depth in progress.items())
        if len(remainder) < 2 or sum(remainder[:2]) <= observation["remaining_visits"] - 1:
            result.append(choice)
    return result


def relation_counts(observation):
    """Measure only the replies and recurrence in the initial target posts."""
    target = observation["target"]
    authors = {choice["author"] for choice in observation["choices"] if choice["kind"] == "profile"}
    features = {name: {"posts": 0, "comments": 0, "contact_to_target": 0, "target_to_contact": 0,
                       "reciprocal_posts": 0} for name in authors}
    for page in observation["pages"]:
        if page["kind"] != "target":
            continue
        speakers = {line["id"]: line.get("speaker", target) for line in page["lines"]}
        this_post = defaultdict(set)
        for line in page["lines"]:
            speaker = line.get("speaker", target)
            parent = speakers.get(line.get("reply_to"))
            if speaker in features:
                features[speaker]["comments"] += 1
                this_post[speaker].add("comment")
                if parent == target:
                    features[speaker]["contact_to_target"] += 1
                    this_post[speaker].add("incoming")
            elif speaker == target and parent in features:
                features[parent]["target_to_contact"] += 1
                this_post[parent].add("outgoing")
        for author, facts in this_post.items():
            features[author]["posts"] += int("comment" in facts)
            features[author]["reciprocal_posts"] += int({"incoming", "outgoing"} <= facts)
    return features
