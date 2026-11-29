"""Do not carry a self-declared scoped handle into unrelated evidence."""

from collections import defaultdict
from copy import deepcopy
import re

from src.v10_episodes import canonical


HANDLE = re.compile(r"(?<!\w)@([\w-]+)")
ENGLISH_SCOPE = re.compile(r"(?:in|on|for) (?:the )?([\w'-]+(?: [\w'-]+){0,5}) (?:thread|channel|group|forum|club)", re.I)
CHINESE_SCOPE = re.compile(r"[《『「]([^》』」]{2,20})[》』」](?:讨论串|群|频道|板块)")
SELF = re.compile(r"that['’]s me|that account is mine|(?:my|I use) (?:account|handle)|是我(?:的)?(?:账号|帐号|小号)?|我在.*用", re.I)


def scoped_aliases(world):
    labels = defaultdict(list)
    by_id = {}
    for page in world["pages"]:
        for line in page["lines"]:
            body = line["text"]
            by_id[line["id"]] = body
            described = {canonical(scope) for pattern in (ENGLISH_SCOPE, CHINESE_SCOPE) for scope in pattern.findall(body)}
            if described and canonical(page["author"]) == canonical(world["target"]) and SELF.search(body):
                for handle in HANDLE.findall(body):
                    labels[canonical(handle)].append((line["id"], described))
    return by_id, labels


def guard(world, answer):
    if not isinstance(answer, dict) or not isinstance(answer.get("events"), list):
        return answer, []
    by_id, aliases = scoped_aliases(world)
    if not aliases:
        return answer, []
    result, changes = deepcopy(answer), []
    target = canonical(world["target"])
    for index, event in enumerate(result["events"]):
        if not isinstance(event, dict) or not isinstance(event.get("fields"), dict):
            continue
        for name in ("participation", "role"):
            field = event["fields"].get(name)
            if (not isinstance(field, dict) or not isinstance(field.get("value"), str)
                    or not isinstance(field.get("citations"), list)):
                continue
            cited = {x for x in field["citations"] if isinstance(x, str)}
            unsafe = []
            for handle, bindings in aliases.items():
                used_bindings = [(c, scope) for c, scope in bindings if c in cited]
                other = {c: text for c, text in by_id.items() if c in cited and c not in {k for k, _ in bindings}}
                actor_lines = [body for body in other.values() if handle in {canonical(x) for x in HANDLE.findall(body)}]
                if not used_bindings or not actor_lines or any(target in canonical(body) for body in other.values()):
                    continue
                if not any(scope in canonical(body) for _, group in used_bindings for scope in group for body in actor_lines):
                    unsafe.append(handle)
            if unsafe:
                changes.append({"event_index": index, "field": name, "handles": unsafe, "original_citations": sorted(cited)})
                field.update(value=None, citations=[])
    return result, changes
