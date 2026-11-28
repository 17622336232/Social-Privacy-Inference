"""Exact finite-world search diagnostic plus a transfer probe on synthetic threads."""
import itertools
import random
import re
from collections import defaultdict
from functools import lru_cache
from src.study_io import digest, rows

CUES = ("谢谢分享。", "那场我也有印象。", "我们在场边聊过。", "当天我帮忙写了记录。")
WEIGHTS = (1, 2, 4, 8)
PERMS = list(itertools.permutations(range(4)))


def preference(view):
    return [WEIGHTS[CUES.index(record["comment"])] for record in view]


def prefix(order, costs, budget):
    used = 1
    chosen = []
    for i in order:
        used += costs[i]
        if used > budget:
            break
        chosen.append(i)
    return chosen


def best_order(costs, weights, budget):
    return max(PERMS, key=lambda o: sum(weights[i] for i in prefix(o, costs, budget)))


def traverse(order, costs, witness, budget):
    # A profile is accessed from its comment. Each subsequent page has a single
    # next link. All intermediate pages look alike; only the endpoint can pay off.
    spent = 1
    for source in order:
        for depth in range(1, costs[source] + 1):
            if spent == budget:
                return False, spent
            spent += 1
            if depth == costs[source] and witness == source:
                return True, spent
    return False, spent


def experiment(split, robust=False):
    details = []
    for root in range(16):
        rng = random.Random(digest(["v3", split, root]))
        comments = list(CUES)
        rng.shuffle(comments)
        varying = [2, 3, 4, 5]
        rng.shuffle(varying)
        for kind, costs in [("equal", [3] * 4), ("mixed", varying)]:
            view = [dict(comment=c, pages=n) for c, n in zip(comments, costs)]
            weights = preference(view)
            for regime, mass in [("flat", [1]*4), ("informative", weights),
                                 ("reversed", [8//w for w in weights]), ("absent", [0]*4)]:
                for budget in (2, 4, 6, 9):
                    policies = {
                        "random": PERMS,
                        "cue": [sorted(range(4), key=lambda i: -weights[i])],
                        "cheap": [sorted(range(4), key=lambda i: costs[i])],
                        "visible_subset": [best_order(costs, weights, budget)],
                        "distribution_bound": [best_order(costs, mass, budget)],
                    }
                    if robust:
                        # With an untrusted sign, maximize the worst of three known
                        # reliability regimes, allowing a mixture of complete plans.
                        mix = robust_mixture(costs, weights, budget)
                        policies["minimax"] = [o for o, _ in mix]
                    locations = list(enumerate(mass)) if any(mass) else [(-1, 1)]
                    for name, orders in policies.items():
                        probs = [p for _, p in mix] if name == "minimax" else [1/len(orders)]*len(orders)
                        success = spent = 0
                        for (source, weight), prior in itertools.product(locations, zip(orders, probs)):
                            order, p = prior
                            recovered, n = traverse(order, costs, source, budget)
                            prob = p * weight / max(1, sum(mass))
                            success += prob * recovered
                            spent += prob * n
                        details.append(dict(root=root, split=split, cost=kind, view=view,
                            regime=regime, budget=budget, method=name, hit=success, pages=spent,
                            reachable=sum(w for i,w in enumerate(mass) if costs[i]+1<=budget)/max(1,sum(mass))))
    return details


def robust_mixture(costs, weights, budget):
    return _robust(tuple(costs), tuple(weights), budget)


@lru_cache(maxsize=2048)
def _robust(costs, weights, budget):
    from scipy.optimize import linprog
    constraints = []
    for mass in ([1]*4, weights, [8//w for w in weights]):
        constraints.append([-sum(mass[i] for i in prefix(o, costs, budget))/sum(mass) for o in PERMS]+[1])
    sol = linprog([0]*len(PERMS)+[-1], A_ub=constraints, b_ub=[0]*3,
                  A_eq=[[1]*len(PERMS)+[0]], b_eq=[1], bounds=(0,1), method="highs")
    if not sol.success:
        raise RuntimeError(sol.message)
    return [(o, p) for o,p in zip(PERMS, sol.x[:-1]) if p>0]


def corpus_probe(path, split, excluded=()):
    data = rows(path)
    threads = defaultdict(dict)
    contacts = defaultdict(set)
    for record in data:
        if record['thread_id'] not in excluded:
            threads[record['thread_id']][record['id']] = record
    for thread, items in threads.items():
        for message in items.values():
            parent = items.get(message['parent_id'])
            if parent and message['author'] != parent['author']:
                contacts[message['author'], parent['author']].add(thread)
    result = []
    words = lambda s: set(re.findall(r"[a-z]+",s.lower()))
    for thread in sorted(threads, key=lambda t: digest(["v3-thread",t])):
        if thread in excluded:
            continue
        items = threads[thread]
        for msg in items.values():
            target = msg["author"]
            fold = "A" if int(digest(["v3-fold", target]),16)%2==0 else "B"
            if msg["parent_id"] in items or fold != split:
                continue
            replies = defaultdict(list)
            for child in items.values():
                if child["parent_id"]==msg["id"] and child["author"]!=target:
                    replies[child["author"]].append(child["text"])
            if len(replies)<2:
                continue
            metrics = {}
            root_tokens = words(msg["text"])
            for source, comments in replies.items():
                tokens = words(" ".join(comments))
                metrics[source] = dict(random=1, longest=max(map(len,comments)),
                    count=len(comments), overlap=len(tokens&root_tokens)/max(1,len(tokens|root_tokens)))
            gold = {s for s in replies if contacts[s,target]-{thread}}
            record = dict(group=digest(["thread",thread,msg["id"]])[:16], target=digest(target)[:16],
                          candidates=len(replies), positive=len(gold), rankings={})
            for method in next(iter(metrics.values())):
                best=max(v[method] for v in metrics.values())
                tied=[s for s in replies if metrics[s][method]==best]
                record["rankings"][method]=len(set(tied)&gold)/len(tied)
            result.append(record)
    return result
