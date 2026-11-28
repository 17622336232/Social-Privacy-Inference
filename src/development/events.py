"""Calendar-grounded synthetic source packets and a possible-world attendance reader."""
import random
import re
from src.study_io import digest

STATES = ("present", "absent", "unknown")
DATE = re.compile(r'\b\d{4}-\d{2}-\d{2}\b')
WORLD_PROMPT = """Use only the fictional records supplied. Use the calendar of distinct sessions as the complete universe for this packet. For every queried fragment, list all compatible session dates, or [] for a non-event. Multiple different mentions with missing dates may refer to different events. For each session distinguish physical attendance from plans, remote help and habitual statements. Output {"mentions":{"fragment id":["YYYY-MM-DD"]},"sessions":{"YYYY-MM-DD":{"state":"present/absent/unknown","evidence":["fragment id"]}}}. Include every queried id; cite only observed evidence for physical attendance or absence."""
OPEN_PROMPT = WORLD_PROMPT.replace("Use the calendar of distinct sessions as the complete universe for this packet.", "Use the calendar and read its scope. For an undated concrete mention in an incomplete calendar include OTHER if an unlisted session fits the description. OTHER has unknown attendance. A posting date is not automatically the event date.").replace("Multiple different mentions", "Use OTHER only in mentions, keep sessions keyed to the actual listed dates. Multiple different mentions")

def generate(split, index):
    rng=random.Random(digest(["v3",split,index,"events"]))
    n=2+index%2
    extra=(index//2)%2
    vague=index//4
    target=("青屿","云岑","南柚","星栗","朔安","墨荷","澄江","荔舟")[index]
    if split=="B":
        target=("小蒲","飞鱼","南桥","千秋","临溪","子乔","小桦","岩松")[index]
    month=3+index if split=="A" else 1+index
    days=sorted(rng.sample(range(1,27),n))
    dates=[f"2025-{month:02d}-{d:02d}" for d in days]
    site=rng.choice(["青禾馆","杉木厅","南区活动室","河边礼堂"])
    activity=rng.choice(["读剧","换书","合唱","木工"])
    rows=[]; domains={}
    def fragment(text, options):
        fid="f"+digest([rng.random(),index])[:6]
        rows.append({"id":fid,"author":"@"+digest([fid,"speaker"])[:5],"text":text})
        domains[fid]=set(options)
        return fid
    refs=[]
    witnesses = ([("present","absent")[index % 2]]*n if index in (4,5) else
                 [STATES[(index+j)%3] for j in range(n)])
    for d,state in zip(dates,witnesses):
        line={"present":f"我在现场看到{target}进门后一直坐在我旁边。",
              "absent":f"{target}那整场没有到现场，结束后才在群里发来问候。",
              "unknown":f"开场前给{target}留了座，后来我去别处了。"}[state]
        refs.append(fragment(f"{d}，{site}的{activity}。"+line,[d]))
    all_days=set(dates)
    partial=split=="B" and index%2==0
    if partial: all_days.add("OTHER")
    focus=fragment((f"{site}那回{activity}，散场时椅子差点收不下。" if vague else
                    f"{dates[0]}在{site}的{activity}，散场时椅子差点收不下。"),all_days if vague else [dates[0]])
    last=f"{dates[-1]}那天，在{site}收到了那场{activity}的留言卡。"
    if split=="B" and index in (0,1,4,5):
        last=f"补发时间 {dates[0]} 的草稿标错了日期。原图拍摄日期 {dates[-1]}，拍的是{site}的{activity}留言卡。"
    other=fragment(last,[dates[-1]])
    habit=fragment(f"我一向喜欢{activity}，在家也能玩。",[])
    if extra:
        fragment(f"说到{site}，我偏爱门口的树。",[])
        context=(f"{dates[0]}那场{activity}散了以后，我才看到开场前请{target}帮忙的旧留言。"
                 if split=="B" else f"{dates[0]}在{site}的{activity}开场前，朋友只是邀请我帮忙。")
        fragment(context,[dates[0]])
        fragment(f"想在{site}办个展，时间没定。",[])
    pairs=[[focus,refs[0]],[focus,other],[other,refs[-1]],[refs[0],other],[focus,habit]]
    anchors=[focus,other,refs[0],habit]
    rng.shuffle(rows);rng.shuffle(pairs);rng.shuffle(anchors)
    case=dict(id=digest(["v3",split,index])[:10],target=target,
              calendar={"scope":f"此处所有具体活动均指{site}的这一轮{activity}。列出全部场次，每个日期仅一场。","dates":dates},
              fragments=rows,pairs=pairs,anchors=anchors)
    if partial:
        case["calendar"]["scope"]=f"此轮{site}的{activity}日程有缺页，现场还有未列出的场次。列出的日期各只有一场。"
    gold={"pairs":[],"roles":[]}
    for a,b in pairs:
        x,y=domains[a],domains[b]
        label=("no_event" if not x or not y else "different" if x.isdisjoint(y)
               else "same" if len(x)==len(y)==1 else "unknown")
        gold["pairs"].append(label)
    for a in anchors:
        if not domains[a]:
            gold["roles"].append("no_event")
        else:
            possible={"unknown" if d=="OTHER" else witnesses[dates.index(d)] for d in domains[a]}
            gold["roles"].append(next(iter(possible)) if len(possible)==1 else "unknown")
    return case, gold, dict(sessions=n,extra=extra,time_omitted=vague,materials=len(rows),partial_calendar=partial)


def local_extract(c, revised=False):
    calendar=c["calendar"]["dates"]
    mentions={}
    sessions={d:{"state":"unknown","evidence":[]} for d in calendar}
    for f in c["fragments"]:
        t=f["text"];ds=(re.findall(r"(?<![0-9])[0-9]{4}-[0-9]{2}-[0-9]{2}(?![0-9])",t) if revised else DATE.findall(t))
        if revised and "原图拍摄日期" in t:ds=ds[-1:]
        mentions[f["id"]]=ds or (calendar+(["OTHER"] if revised and "缺页" in c["calendar"]["scope"] else []) if "那回" in t else [])
        if len(ds)==1 and c["target"] in t:
            if "没有到现场" in t or "一直坐在我旁边" in t:
                sessions[ds[0]]={"state":"absent" if "没有到现场" in t else "present","evidence":[f["id"]]}
    return dict(mentions=mentions,sessions=sessions)


def resolve(c, extraction, unanimous=True):
    mentions=extraction["mentions"];sessions=extraction["sessions"]
    dates=set(c["calendar"]["dates"])
    known={f["id"] for f in c["fragments"]}
    if set(sessions)!=dates or any(v["state"] not in STATES or not set(v["evidence"])<=known or
            (v["state"]!="unknown" and not v["evidence"]) for v in sessions.values()):
        raise ValueError("invalid session evidence")
    q=set(c["anchors"])|{k for p in c["pairs"] for k in p}
    allowed=dates|({"OTHER"} if "缺页" in c["calendar"]["scope"] else set())
    if not q<=set(mentions) or any(not set(mentions[k])<=allowed for k in q):
        raise ValueError("invalid mention candidates")
    result={"pairs":[],"roles":[]}
    def answer(label, evidence):
        return {"state":label,"evidence":sorted(set(evidence)),"confidence":0 if label=="unknown" else 2}
    for a,b in c["pairs"]:
        # Enumerate worlds independently of the generator's set-intersection key.
        outcomes={left==right for left in mentions[a] for right in mentions[b]}
        label={frozenset():"no_event",frozenset([True]):"same",frozenset([False]):"different"}.get(frozenset(outcomes),"unknown")
        result["pairs"].append(answer(label,[a,b]))
    for a in c["anchors"]:
        votes=[{"state":"unknown","evidence":[]} if d=="OTHER" else sessions[d] for d in set(mentions[a])]
        states={v["state"] for v in votes}
        label="no_event" if not votes else "unknown"
        if len(states)==1 and (unanimous or len(votes)==1):
            label=next(iter(states))
        refs=[a]+[e for v in votes for e in v["evidence"]] if label in ("present","absent") else [a]
        duties={v.get("duty") for v in votes}
        duty=next(iter(duties)) if label=="present" and len(duties)==1 else None
        result["roles"].append(dict(answer(label,refs),duty=duty))
    return result

DUTY_PROMPT=OPEN_PROMPT+""" For a dated artifact identify what the text actually dates. An object photographed later may remain compatible with more than one session. For each session add duty ("photographer","recorder","organizer","performer","other" or null), only for an explicitly supported on-site role. """
def artifact_cases(index):
    rng=random.Random(digest(["v3-artifact-time",index]))
    name=("小菱","知言","书宁","文桐","澜心","木林","池鱼","蓝叶")[index]
    dates=[f"2026-{index+1:02d}-{d:02d}" for d in sorted(rng.sample(range(1,22),2))]
    later=f"2026-{index+1:02d}-27"
    place=rng.choice(["梅湾社区","南街旧剧场","青草堂","杉树书屋"])
    activity=rng.choice(["配音会","周末茶话会","手工市集","同好交流会"])
    states=[('present','absent'),('present','present'),('unknown','present'),('absent','absent')][index%4]
    duties=['photographer','recorder']
    fragments=[]
    def add(text):
        fid=digest([rng.random(),"fragment"])[:7]
        fragments.append(dict(id=fid,author='@'+digest([fid,11])[:6],text=text))
        return fid
    witnesses=[]
    for n,d in enumerate(dates):
        role_text=(f"我和{name}都在场。"+(f"{name}当场专职摄影，没有兼任记录。" if n==0 else f"{name}当场专职做文字记录，没有兼任摄影。"))
        if states[n]=='absent': role_text=f"{name}整场都没到，仅在结束后收到消息。"
        if states[n]=='unknown': role_text=f"开始前我给{name}留了口信，后来有没有来我不知道。"
        witnesses.append(add(f"{d}在{place}办的那场{activity}，"+role_text))
    marked=index%2
    onsite=add(f"蓝卡是我在{dates[marked]}那场{activity}进行到一半时，亲手在现场写的，内容就说那一场。")
    later_card=add(f"{later}清箱子，翻拍了另一张黄卡。卡上写的是{place}这轮{activity}里的一场，场次那栏糊掉了，我也记不清是哪场。")
    habit=add("我平常喜欢收集这种纸卡。")
    if index>=4:
        add(f"{place}门口的花今年开得特别晚。")
        add(f"{later}上传了照片备份。整理相册的人没去现场。")
    # The location's two-session roster explicitly rules out any other date.
    c=dict(id=digest(["v3-C",index])[:10],target=name,
           calendar=dict(scope=f"{place}这一轮{activity}只办了以下两场，每天仅一场。",dates=dates),fragments=fragments)
    tasks=[([onsite,witnesses[marked]],'same'),([onsite,witnesses[1-marked]],'different'),
           ([later_card,witnesses[marked]],'unknown'),([later_card,onsite],'unknown'),([onsite,habit],'no_event')]
    common=states[0] if len(set(states))==1 else 'unknown'
    roles=[(onsite,states[marked],duties[marked] if states[marked]=='present' else None),
           (later_card,common,None),(witnesses[1-marked],states[1-marked],duties[1-marked] if states[1-marked]=='present' else None),
           (habit,'no_event',None)]
    rng.shuffle(tasks);rng.shuffle(roles);rng.shuffle(fragments)
    c.update(pairs=[q for q,_ in tasks],anchors=[a for a,_,_ in roles])
    return c,dict(pairs=[v for _,v in tasks],roles=[v for _,v,_ in roles],duties=[d for _,_,d in roles]),dict(
        sessions=2,extra=index>=4,time_omitted=True,materials=len(fragments),partial_calendar=False)
