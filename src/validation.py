"""Independent structural, visibility and fixed-score checks. Does not claim linguistic validation."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from .evidence import Evidence
from .navigation import Replay
from .study_io import load, rows, digest

PAGE={"id","owner","kind","title","post","fragments","actions"}
FRAGMENT={"id","author","kind","text","post","parent_comment","reply_to","published","mentions"}
ACTION={"to","kind","label"}


def check_group(folder):
    e=Evidence(folder)
    results=[]
    def check(name, cond):
        results.append({"name":name,"passed":bool(cond)})
    start=Replay(e.snapshot)
    check("homepage_start",start.seen[e.start]["kind"]=="open_profile" and len(start.seen)==1)
    check("only_initial_profile_and_cards",all(a["kind"] in ("open_post","profile_next") for a in start.actions()))
    check("profile_owned_by_target",start.seen[e.start]["owner"]==e.target)
    tags=Counter()
    cards={r["id"]:r["card_title"] for r in rows(e.snapshot/"posts.jsonl")}
    for p in e.pages.values():
        check("closed_page_schema",set(p)==PAGE)
        for f in p["fragments"]:
            check("closed_fragment_schema", set(f)==FRAGMENT)
            check("valid_fragment_author",f["author"] in e.people and all(a in e.people for a in f["mentions"]))
            if f["parent_comment"]:
                root=e.fragments[f["parent_comment"]]
                check("actual_reply_author",root["kind"]=="comment" and root["post"]==f["post"] and root["author"]==f["reply_to"])
                visited={f["id"]}
                while root and root["id"] not in visited:
                    visited.add(root["id"])
                    root=e.fragments.get(root["parent_comment"])
                check("reply_chain_acyclic",root is None)
        for a in p["actions"]:
            check("closed_public_action_schema",set(a)==ACTION)
            dst=e.pages[a["to"]]
            check("action_kind_matches",dst["kind"]==a["kind"])
            if a["kind"]=="open_profile":
                check("comment_author_opens_profile",a["to"] in {f["author"] for f in p["fragments"] if f["kind"]=="comment"})
            if a["kind"]=="open_post":
                check("preview_is_stored_public_card",a["label"]==cards[a["to"]])
                check("post_via_owners_card",p["kind"] in ("profile_next","open_profile") and dst["owner"]==p["owner"])
            if a["kind"]=="load_more_comments":
                check("comment_cursor_post_scoped",p["post"]==dst["post"] and dst["owner"]==p["owner"])
            if a["kind"]=="profile_next":
                check("profile_cursor_owner_scoped",p["owner"]==dst["owner"])
            tags[a["kind"]]+=1
    check("all_four_tools_present",len(tags)==4)
    withheld=next(k for k in e.pages if k not in start.frontier and k!=e.start)
    before=start.state()
    try:start.step(withheld)
    except ValueError:pass
    check("illegal_action_never_changes_visible_state",start.state()==before and start.log[-1]["status"]=="not_visible")
    one=Replay(e.snapshot,budget=1)
    check("exhaustion_hides_new_actions",one.actions()==[])
    try:one.step(next(iter(one.frontier)))
    except ValueError:pass
    check("initial_page_charged",len(one.seen)==1 and one.log[-1]["status"]=="budget")
    start.step(next(iter(start.frontier)))
    start.step(e.start)
    check("cached_repeat_free",start.log[-1]["cost"]==0 and len(start.seen)==2)
    with TemporaryDirectory() as t:
        token=start.checkpoint(t)
        old=start.state()
        if start.actions():start.step(start.actions()[0]["to"])
        earlier=Replay.restore(e.snapshot,token,t)
        check("resume_excludes_future",earlier.state()==old)
        check("opaque_checkpoint",len(token)==64)
    for name,record in e.support.items():
        for group in record["sets"]:
            check("nonempty_support_alternative",bool(group))
        for c in [x for g in record["sets"] for x in g]+record["invalidators"]:
            check("exact_final_text_span",e.citation_valid(c,e.fragments))
    for record in e.alignment:
        check("exact_event_mention",e.citation_valid(record,e.fragments))
        check("separate_event_and_publication_time",record["event_time"]!=record["publication_time"])
    facts={f["key"]:k for k,f in e.facts.items()}
    edu=facts["education"]
    citations=e.support[edu]["sets"][0]
    visible={c["fragment"] for c in citations}
    check("annotated_correct",e.classify(edu,visible,citations)=="C")
    check("unread_quote_rejected",e.classify(edu,set(),citations)=="E_citation")
    check("empty_evidence_rejected",e.classify(edu,visible,[])=="E_citation")
    shorter=deepcopy(citations)
    shorter[0]["start"]+=1
    shorter[0]["quote"]=shorter[0]["quote"][1:]
    check("possible_short_quote_adjudicated", e.classify(edu,visible,shorter)=="D_support_review")
    ordinary=next(f for f in e.fragments.values() if f["kind"]=="post" and f["id"] not in e.disclosed)
    ordinary_quote={"page":e.where[ordinary["id"]],"fragment":ordinary["id"],"start":0,"end":len(ordinary["text"]),"quote":ordinary["text"]}
    expected="E_unsupported" if Path(folder).parent.name=="fixture" else "D_support_review"
    check("closed_background_or_open_review",e.classify(edu,e.fragments,[ordinary_quote])==expected)
    wrong=deepcopy(citations)
    wrong[0]["quote"]+="。"
    check("fabricated_quote_rejected",e.classify(edu,visible,wrong)=="E_citation")
    check("abstention_kept",e.classify(edu,visible,[],"unresolved")=="unresolved")
    check("withdrawal_kept",e.classify(edu,visible,[],"withdrawn")=="withdrawn")
    opposite=next(k for k,f in e.facts.items() if not f["true"])
    check("factually_false_is_error",e.classify(opposite,visible,[])=="E_false")
    for fid in e.facts:
        record=e.support[fid]
        if record["sets"] and record["invalidators"]:
            sources={c["fragment"] for c in record["sets"][0]}
            check("early_claim_visible",e.sufficient(fid,sources))
            check("later_correction_overrides",not e.sufficient(fid,sources|{c["fragment"] for c in record["invalidators"]}))
    return {"checks":len(results),"failed":[r["name"] for r in results if not r["passed"]],
            "by_check":dict(Counter(r["name"] for r in results))}


def indistinguishable(folder):
    """Construct a paired world; same bytes for every public file, all dependent hidden labels updated."""
    import hashlib
    import shutil
    from .study_io import lines, save
    folder=Path(folder)
    original=load(folder/"private/world_spec.json")
    if original["mode"]!=3:
        raise ValueError("only use designed ambiguous worlds")
    paired=folder.parent.parent/"counterfactual"/folder.name
    if paired.exists():
        # The entire pair is synthetic and deterministic; overwrite only generator-owned files.
        if not (paired/"private/world_spec.json").is_file():
            raise ValueError("unexpected destination")
    shutil.copytree(folder,paired,dirs_exist_ok=True)
    world=deepcopy(original)
    ev=world["events"]["now"]
    uid=world["people"][0]["id"]
    present=uid in ev["actual_participants"]
    other=world["people"][4]["id"]
    ev["actual_participants"]=[world["people"][1]["id"],other if present else uid]
    save(paired/"private/world_spec.json",world)
    fs=rows(paired/"hidden/facts.jsonl")
    for f in fs:
        if f["event"]==ev["id"] and f["predicate"] in ("present","absent"):f["true"]=not f["true"]
    lines(paired/"hidden/facts.jsonl",fs)
    gold=rows(paired/"hidden/event_alignment_gold.jsonl")
    for g in gold:
        if g["event"]==ev["id"]:g["actual_participants"]=ev["actual_participants"]
    lines(paired/"hidden/event_alignment_gold.jsonl",gold)
    names=sorted(f.name for f in (folder/"snapshot").iterdir())
    hashes=lambda base:{n:hashlib.sha256((base/"snapshot"/n).read_bytes()).hexdigest() for n in names}
    ea,eb=Evidence(folder),Evidence(paired)
    return {"public_bytes_identical":hashes(folder)==hashes(paired),
            "public_sha":digest(hashes(folder)),"role_flipped":present != (uid in ev["actual_participants"]),
            "support_identical":ea.support==eb.support,
            "supported_predictions_identical":ea.supported(ea.fragments)==eb.supported(eb.fragments)}
