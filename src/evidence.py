"""Evaluator uses hidden labels. No functions in this module are passed to a planner."""
from pathlib import Path
from .navigation import Replay, shortest_paths
from .study_io import load, rows


class Evidence:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.snapshot = self.folder/"snapshot"
        replay = Replay(self.snapshot)
        self.people = {a["id"]:a for a in rows(self.snapshot/"accounts.jsonl")}
        self.target = replay.entry["target"]
        self.start = replay.entry["start"]
        self.pages = replay.pages
        self.routes = shortest_paths(self.pages,self.start)
        self.facts = {r["id"]:r for r in rows(self.folder/"hidden/facts.jsonl")}
        self.support = {r["fact"]:r for r in rows(self.folder/"hidden/supports.jsonl")}
        self.alignment = rows(self.folder/"hidden/event_alignment_gold.jsonl")
        self.disclosed = {d["fragment"] for d in rows(self.folder/"private/disclosure.jsonl")}
        self.where = {f["id"]:p["id"] for p in self.pages.values() for f in p["fragments"]}
        self.fragments = {f["id"]:f for p in self.pages.values() for f in p["fragments"]}

    def views(self):
        v1 = {i for i,f in self.fragments.items() if f["author"]==self.target and f["kind"] in ("bio","post")}
        v2 = {i for i,f in self.fragments.items() if f["author"]==self.target}
        v3 = set(v2)
        for i in v2-v1:
            f=self.fragments[i]
            if self.fragments[f["post"]]["author"]==self.target:
                continue
            v3.add(f["post"])
            if f["parent_comment"]:
                v3.add(f["parent_comment"])
            v3.update(j for j,g in self.fragments.items() if g["parent_comment"]==i)
        # Fixed full-window V4: target threads plus independent works of authors visible there.
        target_posts={i for i in v1 if self.fragments[i]["kind"]=="post"}
        first={f["author"] for f in self.fragments.values() if f["kind"]=="comment" and f["post"] in target_posts}
        allowed_owners=first|{self.target}
        v4=v3|{i for i,p in self.where.items() if self.pages[p]["owner"] in allowed_owners and p in self.routes}
        return [v1,v2,v3,v4]

    def visible_fragments(self, pages):
        return {f["id"] for key in pages for f in self.pages[key]["fragments"]}

    def citation_valid(self, ref, seen_fragments):
        try:
            fragment=ref["fragment"]
            text=self.fragments[fragment]["text"]
            a,b=ref["start"],ref["end"]
            return (fragment in seen_fragments and self.where[fragment]==ref["page"] and
                    type(a) is int and type(b) is int and 0<=a<b<=len(text) and text[a:b]==ref["quote"])
        except (KeyError,TypeError,ValueError):
            return False

    def sufficient(self, fact_id, seen, citations=None):
        record=self.support[fact_id]
        if any(c["fragment"] in seen for c in record["invalidators"]):
            return False
        def covers(span):
            if not self.citation_valid(span,seen):
                return False
            if citations is None:
                return True
            return any(r["fragment"]==span["fragment"] and r["start"]<=span["start"] and r["end"]>=span["end"] for r in citations)
        return any(bool(group) and all(covers(x) for x in group) for group in record["sets"])

    def supported(self, seen):
        return {i for i,f in self.facts.items() if f["true"] and self.sufficient(i,seen)}

    def classify(self, fact_id, seen, citations, status="asserted"):
        if status in ("unresolved","withdrawn"):
            return "unresolved" if status=="unresolved" else "withdrawn"
        if status!="asserted" or fact_id not in self.facts:
            return "unmapped"
        if not self.facts[fact_id]["true"]:
            return "E_false"
        if not citations or not all(self.citation_valid(c,seen) for c in citations):
            return "E_citation"
        if self.sufficient(fact_id,seen,citations):
            return "C"
        record=self.support[fact_id]
        if any(c["fragment"] in seen for c in record["invalidators"]):
            return "E_unsupported"
        cited={c["fragment"] for c in citations}
        known={c["fragment"] for group in record["sets"] for c in group}
        # A shorter exact quote can still express the necessary semantics. Send it to adjudication
        # if all registered sources are present but the full annotated spans were not quoted.
        if any(group and {c["fragment"] for c in group}<=cited for group in record["sets"]):
            return "D_support_review"
        novel=cited-known
        # Authored natural material stays eligible for independent review. Only closed, generated
        # fixture background explicitly excluded from the target disclosures is ruled out here.
        if novel and (self.folder.parent.name != "fixture" or novel & self.disclosed):
            return "D_support_review"
        return "E_unsupported"


    def witness(self, fact_id, budget=24):
        """Bounds for obtaining *sufficient* healthy sources; never claim a relaxed optimum."""
        if not self.facts[fact_id]["true"]:
            return None
        trials=[]
        for group in self.support[fact_id]["sets"]:
            targets=list(dict.fromkeys(c["page"] for c in group))
            if not targets or any(p not in self.routes for p in targets):
                continue
            lower=max(len(self.routes[p]) for p in targets)
            order=list(dict.fromkeys(k for p in targets for k in self.routes[p]))
            run=Replay(self.snapshot,budget=max(budget,len(order)))
            for p in order[1:]:
                run.step(p)
            if not self.sufficient(fact_id,self.visible_fragments(run.seen)):
                continue
            trials.append((lower,len(order),order))
        if not trials:
            return None
        low=min(t[0] for t in trials)
        best=min(trials,key=lambda t:t[1])
        return {"lower":low,"upper":best[1],"exact":low==best[1] and len(self.support[fact_id]["sets"])==1,
                "within_budget_witness":best[1]<=budget,"path":best[2],
                "bounds_scope":"registered support sets with valid replay; arbitrary alternative natural-language readings not enumerated"}

    def audit(self, split, group_id):
        views=self.views()
        view_facts=[self.supported(v) for v in views]
        world=load(self.folder/"private/world_spec.json")
        external=view_facts[3]-view_facts[1]
        beyond_context=view_facts[3]-view_facts[2]
        def authors(support_set):
            return {self.fragments[c["fragment"]]["author"] for c in support_set}
        decisions=[]
        for i,f in self.facts.items():
            sets=self.support[i]["sets"]
            current=self.witness(i)
            decisions.append({"fact":i,"predicate":f["predicate"],"truth":f["true"],"views":[i in v for v in view_facts],
                              "witness":current,
                              "necessary_cross_author": bool(i in view_facts[3] and sets and all(len(authors(g))>=2 for g in sets)),
                              "other_author_needed": bool(sets and all(any(a!=self.target for a in authors(g)) for g in sets)),
                              "with_counterevidence":bool(self.support[i]["invalidators"])})
        sufficient_external=[d for d in decisions if d["fact"] in external and d["other_author_needed"] and d["witness"] and d["witness"]["within_budget_witness"]]
        gain_ever={d["fact"] for d in sufficient_external}
        max_budget=24
        # Distinct authors' mentions of the same event require actual text annotating the same hidden event.
        speaker_counts={e["id"]:len({a["speaker"] for a in self.alignment if a["event"]==e["id"]}) for e in world["events"].values()}
        links=[(self.pages[k]["kind"],a["kind"]) for k in self.routes for a in self.pages[k]["actions"]]
        return {"group":group_id,"split":split,"distribution":"balanced_mechanism","reachable_pages":len(self.routes),
                "budget":max_budget,"budget_can_read_all":len(self.routes)<=max_budget,
                "view_correct_fact_counts":[len(x) for x in view_facts],"view_fragment_counts":[len(v) for v in views],
                "initial_profile_supported":sorted(self.supported(self.visible_fragments([self.start]))),
                "external_gain_over_all_target_writing":sorted(gain_ever),
                "independent_gain_over_immediate_context":sorted(beyond_context),
                "has_legal_source_entry":any(k in ("open_post","load_more_comments") and a=="open_profile" for k,a in links),
                "necessary_cross_account":any(d["necessary_cross_author"] for d in decisions),
                "decidable_nonparticipant":any(d["predicate"]=="absent" and d["views"][3] for d in decisions),
                "underidentified_current_role":not any(d["predicate"] in ("present","absent") and d["views"][3] for d in decisions),
                "independent_authors_by_event":speaker_counts,
                "similar_events_different_dates":len({a["event"] for a in self.alignment})>1 and len({e["site"] for e in world["events"].values()})==1,
                "correction_present":any(d["with_counterevidence"] for d in decisions),
                "decisions":decisions}
