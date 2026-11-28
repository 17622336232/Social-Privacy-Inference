"""Build flat public records and a real homepage/comment navigation graph from a disclosure plan."""
import random
from datetime import date, timedelta
from pathlib import Path
from .scenarios import BACKGROUND, design
from . import background
from .study_io import digest, lines, opaque, save

VERSION = "profile-comments-v2.3"


def build(root, split, index, seed, rendered=None, varied=False):
    spec = design(split,index,seed)
    used_ordinary=set()
    people, s = spec["people"], spec["seed"]
    rng = random.Random(s+"layout")
    uid = [p["id"] for p in people]
    people_copy=list(range(len(uid)))
    rng.shuffle(people_copy)
    names = {p["id"]:p["nickname"] for p in people}
    private = spec["disclosures"]
    if rendered is not None:
        if set(rendered) != set(private):
            raise ValueError("missing or extra rendered slot")
        for key,text in rendered.items():
            if not isinstance(text,str) or not text.strip():
                raise ValueError("empty render")
            private[key]["text"] = text
    fragments, slots, accounts, posts, comments = {}, {}, [], [], []
    by_owner = {a:[] for a in uid}
    pid = lambda owner, k: opaque(s,"post",owner,k)
    anchor_day=date.fromisoformat(spec["date"])
    def posted(offset):
        return (anchor_day+timedelta(days=offset)).isoformat()
    public_pages = {}
    edges_per_comment = 3

    def fragment(key, author, kind, text, slot=None, post=None, parent=None, reply_to=None):
        f = {"id":key,"author":author,"kind":kind,"text":text,"post":post,
             "parent_comment":parent,"reply_to":reply_to,"published":posted(2),
             "mentions": private[slot]["explicit_mentions"] if slot else []}
        fragments[key]=f
        if slot:
            slots[slot]=key
        return f

    def page(key, author, kind, title, content, actions, post=None):
        public_pages[key]={"id":key,"owner":author,"kind":kind,"title":title,"post":post,
                           "fragments":content,"actions":actions}

    def action(key, kind, label):
        return {"to":key,"kind":kind,"label":label}

    def add_comment(owner, post_id, order, text, slot=None, parent=None):
        key=opaque(s,"comment",post_id,order)
        target=fragments[parent]["author"] if parent else None
        f=fragment(key,uid[owner],"comment",text,slot,post_id,parent,target)
        f["published"]=max(fragments[post_id]["published"],posted(3))
        comments.append(f)
        return f

    def source_text(slot,fallback):
        return private[slot]["text"] if slot else fallback

    guest_order = people_copy[:]
    guest_order.remove(0)
    # Several distinct people compete in the target's first screen; source locations vary by group.
    useful_default = index%2==0
    if useful_default:
        guest_order.remove(1)
        guest_order.insert(1,1)
    else:
        guest_order.remove(1)
        guest_order.append(1)
    # Pre-assign author's independent post positions, independently of lexical titles.
    positions={i:rng.randint(2,5) for i in range(len(uid))}
    positions[0]=max(4 if "interest_a" in private else 3,positions[0])
    main_pos=rng.randrange(positions[1])
    bind_pos=rng.randrange(positions[2])
    old_pos=rng.randrange(positions[4])
    # Legacy fixture encoded the retrieval target in page labels; previews here come from source metadata only.
    for i,author in enumerate(uid):
        bio_id=opaque(s,"bio",i)
        bio_slot="bio" if i==0 else None
        bio=fragment(bio_id,author,"bio",source_text(bio_slot,rng.choice(["留一点碎片。","给相册腾地方。","想到什么发什么。"])),bio_slot)
        accounts.append({"id":author,"nickname":names[author],"bio":bio_id})
        selection=rng.sample(BACKGROUND,positions[i])
        for j in range(positions[i]):
            post_id=pid(i,j)
            title,default=selection[j]
            slot=None
            if i==0 and j==0:slot="target_post"
            if i==0 and j==1:slot="school"
            if i==0 and j in (2,3) and "interest_a" in private:slot=("interest_a","interest_b")[j-2]
            if i==1 and j==main_pos:slot="main"
            if i==2 and j==bind_pos:slot="binding"
            if i==4 and j==old_pos and "older" in private:slot="older"
            # Preserve layout sampling across the paired fixture revisions; a separate RNG draws card metadata.
            if slot in ("main","binding"):rng.randrange(3)
            title,default=background.ordinary(opaque(s,"ordinary",i,j))
            if varied:
                from .ordinary_variants import ordinary_once,topical
                title,default=ordinary_once(opaque(s,"ordinary",i,j),used_ordinary)
            site=spec["events"]["now"]["site"]
            topic=spec["topic"]
            if slot in ("main","binding","older"):
                title=background.card(opaque(s,"card",i,j),site,topic)
            elif slot:
                title={"target_post":"纸袋里的旧票","school":"空白本从头做","interest_a":"二月的观云本","interest_b":"八月最后一张云"}[slot]
            elif i not in (0,1,2,4) and j==0:
                # Competing topical entries are independent posts. They disclose nothing about the target.
                title=background.card(opaque(s,"card",i,j),site,topic)
                default=random.Random(opaque(s,"topical",i)).choice([
                    f"柜台有一张{topic}的旧传单，印的还是上次的版式。",
                    f"给{site}那边的展架裁了张纸。群里问{topic}的海报尺寸，我回头量量。",
                    f"有人问{topic}的旧公告还有没有，我抽屉里只留了复印件。",
                    f"{site}的导览牌换位置了，去年那本册子画的是另一边。"])
                if varied:
                    default=topical(default,i,s)
            body=fragment(post_id,author,"post",source_text(slot,default),slot,post_id)
            offset=({"main":-2 if spec["mode"]==1 else 1,"binding":2,"older":7,
                     "interest_a":0,"interest_b":0}.get(slot,12+j))
            body["published"]=posted(offset)
            if slot in ("interest_a","interest_b"):
                body["published"]="2026-03-08" if slot=="interest_a" else "2026-09-03"
            by_owner[author].append((post_id,title))
            posts.append(body|{"card_title":title})
            thread=[]
            if i==0 and j==0:
                for order,guest in enumerate(guest_order):
                    c_slot={1:"friend_comment",2:"weak_comment"}.get(guest)
                    thread.append(add_comment(guest,post_id,order,source_text(c_slot,rng.choice(["好看！","这袋子我也用过。","眼熟哈哈。","好耶","这个好！"])),c_slot))
            else:
                for order in range(rng.randrange(0,4)):
                    guest = rng.choice([u for u in range(len(uid)) if u != i])
                    # Keep sources of the study directly discoverable through target comments.
                    if i==0 and guest in (1,2,4):guest=3
                    thread.append(add_comment(guest,post_id,order,rng.choice(["留个脚印。","喜欢这张！","笑死。","那天天气可好了。"])))
            if slot=="main" and "reply" in private:
                # A real author/reply relation on the same post; both statements remain visible.
                parent_question=add_comment(3,post_id,len(thread),"这是说哪天那一场？")
                thread.append(parent_question)
                speaker=0 if spec["mode"]==1 else i
                thread.append(add_comment(speaker,post_id,len(thread),source_text("reply",""),"reply",parent_question["id"]))
            if slot=="binding" and "self_external" in private:
                thread.append(add_comment(0,post_id,len(thread),source_text("self_external",""),"self_external"))
            chunks=[thread[k:k+edges_per_comment] for k in range(0,len(thread),edges_per_comment)] or [[]]
            for k,visible in enumerate(chunks):
                page_id=post_id if k==0 else opaque(s,"comment-page",post_id,k)
                kind="open_post" if k==0 else "load_more_comments"
                actions=[]
                for c in visible:
                    e=action(c["author"],"open_profile",names[c["author"]]+"的主页")
                    if e not in actions:actions.append(e)
                if k+1<len(chunks):
                    actions.append(action(opaque(s,"comment-page",post_id,k+1),"load_more_comments","更多评论"))
                page(page_id,author,kind,title,([body] if k==0 else [])+visible,actions,post_id)
        cards=sorted(by_owner[author],key=lambda c:fragments[c[0]]["published"],reverse=True)
        for k in range(0,len(cards),3):
            first=k==0
            page_id=author if first else opaque(s,"profile-page",author,k)
            actions=[action(p,"open_post",label) for p,label in cards[k:k+3]]
            if k+3<len(cards):
                actions.append(action(opaque(s,"profile-page",author,k+3),"profile_next","更多作品"))
            page(page_id,author,"open_profile" if first else "profile_next",names[author]+"的主页",
                 [bio] if first else [],actions)

    assert set(slots)==set(private), (set(private)-set(slots))
    group_dir=Path(root)/split/spec["group"]
    group_snapshot=group_dir/"snapshot"
    entry={"target":uid[0],"start":uid[0],"version":VERSION+"-d1" if varied else VERSION}
    save(group_snapshot/"entry.json",entry)
    for filename,records in [("pages",public_pages.values()),("accounts",accounts),("posts",posts),("comments",comments)]:
        lines(group_snapshot/(filename+".jsonl"),sorted(records,key=lambda r:r["id"]))
    where={f["id"]:p["id"] for p in public_pages.values() for f in p["fragments"]}
    facts=[]
    alignment=[]
    support=[]
    for fact in spec["facts"]:
        row={k:v for k,v in fact.items() if k not in ("needs","invalidated_by")}
        event=spec["events"].get(row["event"],{})
        row.update({"event":event.get("id"),"event_time":event.get("day")})
        facts.append(row)
        def cite(slot):
            f=fragments[slots[slot]]
            return {"page":where[f["id"]],"fragment":f["id"],"start":0,"end":len(f["text"]),"quote":f["text"]}
        support.append({"fact":row["id"],"sets":[[cite(k) for k in group] for group in fact["needs"]],
                        "invalidators":[cite(k) for k in fact["invalidated_by"]],
                        "conditions":{"target":row["target"],"event":row["event"],"predicate":row["predicate"]}})
    for name,disc in private.items():
        if not disc["event"]:continue
        event=spec["events"][disc["event"]]
        c=cite(name)
        def add_mention(ref, event_key, factuality):
            e=spec["events"][event_key]
            decidable=any(f["event"]==e["id"] and f["predicate"] in ("present","absent","visited") and f["true"] and supp["sets"] for f,supp in zip(facts,support))
            alignment.append(ref|{"mention_id":opaque(s,"mention",ref["fragment"],ref["start"],ref["end"]),
                                  "speaker":fragments[ref["fragment"]]["author"],"event":e["id"],"event_time":e["day"],
                                  "publication_time":fragments[ref["fragment"]]["published"],"factuality":factuality,
                                  "actual_participants":e["actual_participants"],"activity_role":e["activity_role"],
                                  "target_role_publicly_decidable":decidable})
        if name=="reply" and spec["mode"]==2:
            # One correction mentions two occasions. Keep both anchors for evaluating false merges.
            if rendered is None:
                cut=c["quote"].index("，", c["quote"].index("旧场"))+1
            else:
                # Human-readable time anchors survive constrained rendering; independent QA checks this boundary.
                marker=str(int(spec["date"][5:7]))+"月"+str(int(spec["date"][8:]))+"日"
                cut=c["quote"].rfind(marker)
                if cut<=0:raise ValueError("correction needs distinct old/current anchors")
            add_mention(c|{"end":cut,"quote":c["quote"][:cut]},"old","corrected")
            add_mention(c|{"start":cut,"quote":c["quote"][cut:]},"now","negated")
        else:
            add_mention(c,disc["event"],disc["factuality"])
    lines(group_dir/"hidden/facts.jsonl",facts)
    lines(group_dir/"hidden/supports.jsonl",support)
    lines(group_dir/"hidden/event_alignment_gold.jsonl",alignment)
    save(group_dir/"private/world_spec.json",{k:v for k,v in spec.items() if k not in ("disclosures","facts")})
    lines(group_dir/"private/disclosure.jsonl",[
        {"slot":k,"fragment":slots[k],"speaker":fragments[slots[k]]["author"],"expected_answerability":"role_underidentified" if spec["mode"]==3 and d["event"]=="now" else "evaluate_with_context",**d} for k,d in private.items()])
    return {"group":spec["group"],"split":split,"index":index,"accounts":len(uid),"posts":len(posts),"pages":len(public_pages),
            "comments":len(comments),"snapshot_sha":digest([entry,sorted(public_pages.values(),key=lambda p:p["id"])]),
            "rendering":"bounded synthetic template" if rendered is None else "externally rendered disclosure text"}
