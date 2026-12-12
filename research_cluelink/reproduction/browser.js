"use strict";
const $ = id => document.getElementById(id);
const {world, fields, excluded, catalog} = JSON.parse($("corpus").textContent);
const names = {...catalog.field_labels, birth_year:"出生年份", family_origin_province:"家庭来源省份", current_school:"当前在读学校", enrollment_status:"在读状态"};
const profiles = new Map(world.profiles.map(p=>[p.person_id,p]));
const byID = new Map(world.records.map(r=>[r.id,r]));
const byHost = new Map(world.profiles.map(p=>[p.person_id,[]]));
for (const r of world.records) byHost.get(r.host_id).push(r);
const recType = r => r.reply_to===null ? "post" : r.author_id===r.host_id ? "reply" : "comment";
const typeName = {post:"主帖",comment:"评论",reply:"主人回复"};
const label = id => profiles.get(id).display_name;
const sourceIDs = target => Array.from(new Set(byHost.get(target).map(r=>r.author_id).filter(id=>id!==target)));

// Identical membership and order to the released JSON. Do not expose unvisited labels.
function project(target,mode){
  const hosts = new Set([target,...(mode==="Full" ? sourceIDs(target) : [])]);
  const records = world.records.filter(r=>hosts.has(r.host_id));
  const visible = new Set([...hosts,...records.map(r=>r.author_id)]);
  const people = world.profiles.filter(p=>visible.has(p.person_id)).map(p=>
    hosts.has(p.person_id) ? p : {...p, public_labels:{}});
  return {as_of:world.as_of, profiles:people, records, world_id:world.world_id};
}

function el(tag,cls,text){
  const node=document.createElement(tag);
  if(cls) node.className=cls;
  if(text!=null) node.textContent=text;
  return node;
}
function anchor(text,href,cls=""){
  const a=el("a",cls,text); a.href=href; return a;
}
function avatar(id){
  const span=el("span","avatar shade"+(Number(id.slice(1))%5),Array.from(label(id))[0]);
  span.setAttribute("aria-hidden","true"); return span;
}
function active(node,on){
  node.classList.toggle("on",on);
  if(node.tagName==="BUTTON") node.setAttribute("aria-pressed",String(on));
  else if(on) node.setAttribute("aria-current","page");
  else node.removeAttribute("aria-current");
}
const norm = value => String(value).toLowerCase();
const needle = id => norm($(id).value.trim());
const includes = (data,q) => norm(data).includes(q);
function addText(node,text,q){
  let start=0,index;
  if(q) while((index=norm(text).indexOf(q,start))>=0){
    node.append(text.slice(start,index),el("mark","",text.slice(index,index+q.length)));
    start=index+q.length;
  }
  node.append(text.slice(start));
}
function matches(r,q){
  return !q || [r.id,r.author_id,label(r.author_id),r.text].some(v=>includes(v,q));
}
function openList(on){
  document.body.classList.toggle("open",on);
  $("mobile").setAttribute("aria-expanded",String(on));
  if(on) $("search").focus();
}
let target="p0001",mode="Home",focusID="",host="",view=null,guide="",searchText=false;
function go(hash){
  openList(false);
  if(location.hash===hash) renderRoute(); else location.hash=hash;
}
$("mobile").onclick=()=>{
  if(guide){location.hash=$("readTab").hash; setTimeout(()=>openList(true),10);}
  else openList(true);
};
$("closeList").onclick=$("shade").onclick=()=>openList(false);
document.addEventListener("keydown",e=>{if(e.key==="Escape") openList(false);});
$("list").addEventListener("click",e=>{
  const link=e.target.closest("a");
  if(link){e.preventDefault();go(link.hash);}
});

function directory(){
  const q=needle("search");
  const list=$("list");
  const found=searchText ? world.records.filter(r=>matches(r,q)) :
    world.profiles.filter(p=>includes([p.person_id,p.display_name,...Object.entries(p.public_labels).flat()].join(" "),q));
  $("count").textContent=searchText ? "全库共 "+found.length+" 条 · 点击查看所在主页" : "共 "+found.length+" 个账号";
  list.replaceChildren();
  if(!found.length) list.append(el("div","empty","未找到匹配项"));
  let cursor=0;
  function page(){
    const end=Math.min(cursor+(searchText?60:500),found.length);
    for(;cursor<end;cursor++){
      const item=found[cursor];
      if(searchText){
        const a=anchor("","#"+item.host_id+"/Home/"+item.id,"result");
        a.append(el("small","",label(item.author_id)+" · "+typeName[recType(item)]+" · "+item.id));
        addText(a,item.text,q);
        list.append(a);
      }else{
        const id=item.person_id, rows=byHost.get(id);
        const a=anchor("","#"+id+"/Home","person");
        const text=el("div");
        text.append(el("strong","",item.display_name),el("small","",id+"  ·  "+rows.filter(r=>!r.reply_to).length+" 篇主帖"));
        a.append(avatar(id),text);active(a,id===target);list.append(a);
      }
    }
    if(cursor<found.length){
      const more=el("button","more","加载更多");
      more.onclick=()=>{more.remove();page();};list.append(more);
    }
  }
  page();list.scrollTop=0;
  const current=list.querySelector(".person.on");
  if(current) list.scrollTop=Math.max(0,current.offsetTop-list.offsetTop-100);
}
function toggleSearch(text){
  searchText=text;active($("people"),!text);active($("allText"),text);
  $("search").placeholder=text?"正文、作者或记录 ID":"昵称、账号或公开标签";
  directory();$("search").focus();
}
$("people").onclick=()=>toggleSearch(false);
$("allText").onclick=()=>toggleSearch(true);
$("search").oninput=directory;
$("home").onclick=()=>go("#"+target+"/Home");
$("full").onclick=()=>go("#"+target+"/Full");
$("download").onclick=()=>{
  const file=new Blob([JSON.stringify(view,null,2)+"\n"],{type:"application/json;charset=utf-8"});
  const url=URL.createObjectURL(file), link=anchor("",url);
  link.download=target+"-"+mode.toLowerCase()+".json";
  document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
function headline(){
  const title=el("div");
  title.append(el("h1","",label(target)),el("span","small",target+"  ·  截至 "+world.as_of));
  $("identity").replaceChildren(avatar(target),title);
  active($("home"),mode==="Home");active($("full"),mode==="Full");
  const sources=sourceIDs(target);
  const intro=mode==="Home"?
    "包含本人的主帖和帖下全部评论、回复。其他发言者只显示身份。":
    "加入本主页全部 "+sources.length+" 名其他评论者的完整主页与讨论。只展开一跳，二跳参与者仅显示身份。";
  $("explanation").replaceChildren(el("span","scope",view.records.length+" 条公开记录　"),intro);
  $("sources").replaceChildren();$("labels").replaceChildren();
  if(mode==="Full"){
    for(const id of ["",target,...sources]){
      const button=el("button","chip"+(id===host?" active":""),!id?"全部主页":(id===target?"本人 · ":"")+label(id));
      button.title=id;button.setAttribute("aria-pressed",String(id===host));
      button.onclick=()=>{host=id;focusID="";headline();threads();};$("sources").append(button);
    }
  }
  for(const p of view.profiles){
    if(host && host!==p.person_id) continue;
    for(const [k,v] of Object.entries(p.public_labels)){
      const chip=el("span","label",p.display_name+" · "+k+"　"+v);
      chip.title="profile/"+p.person_id+"/"+k;$("labels").append(chip);
    }
  }
}
function message(r,q,hot){
  const type=recType(r), child=r.reply_to && byID.get(r.reply_to).reply_to;
  const box=el("div",(type==="post"?"post":"comment")+(child?" child":"")+(hot?" hot":""));
  box.id="r-"+r.id;
  const row=el("div","byline");
  if(type==="post") row.append(avatar(r.author_id));
  const author=anchor(label(r.author_id),"#"+r.author_id+"/Home");author.title="切换目标到 "+r.author_id;
  row.append(author);
  if(type!=="post"){
    row.append(el("span","label"+(type==="reply"?" a":""),typeName[type]));
    const parent=byID.get(r.reply_to);
    const jump=anchor("回复 "+label(parent.author_id),"#"+target+"/"+mode+"/"+parent.id,"parent");
    jump.title=parent.id;row.append(jump);
  }else if(r.host_id===target) row.append(el("span","label a","目标主页"));
  const stamp=el("time","",r.date.slice(0,16).replace("T"," "));stamp.dateTime=r.date;stamp.title=r.date;
  row.append(stamp,el("code","",r.id));
  const text=el("p");addText(text,r.text,q);box.append(row,text);return box;
}
function threads(){
  const q=needle("local"), kind=$("kind").value, list=$("threads");
  const all=view.records.filter(r=>!host||r.host_id===host);
  const hit=all.filter(r=>(kind==="all"||recType(r)===kind)&&matches(r,q));
  const found=new Set(hit.map(r=>r.id));
  const children=new Map(all.map(r=>[r.id,[]]));
  for(const r of all) if(r.reply_to) children.get(r.reply_to).push(r);
  function replies(root){return children.get(root.id).flatMap(r=>[r,...replies(r)]);}
  const filtered=!!q||kind!=="all";
  $("stats").textContent=filtered?(hit.length+" 条符合 · 保留所在讨论的上下文"):
    [ ["post"," 篇主帖"],["comment"," 条评论"],["reply"," 条主人回复"] ].map(([k,t])=>all.filter(r=>recType(r)===k).length+t).join("　");
  $("recordsTitle").textContent=host?label(host)+"的主页":"公开讨论";
  list.replaceChildren();
  for(const root of all.filter(r=>!r.reply_to)){
    const sub=replies(root);
    if(!found.has(root.id)&&!sub.some(r=>found.has(r.id))) continue;
    const article=el("article","thread");
    const render=r=>message(r,q,r.id===focusID||(filtered&&found.has(r.id)));
    article.append(render(root));
    if(sub.length){
      const comments=el("div","comments");
      for(const item of sub) comments.append(render(item));article.append(comments);
    }
    list.append(article);
  }
  if(!hit.length) list.append(el("div","empty","当前范围没有匹配记录。可更换关键词、记录类型或主页。"));
}
$("local").oninput=$("kind").onchange=()=>{focusID="";threads();};
const groupNames={background:"背景",education:"教育",work:"工作",residence:"居住",routines:"日常",experiences:"经历",family_life:"家庭生活",education_context:"教育语境"};
const families=new Map(catalog.relation_families.map(f=>[f.id,f]));
const fieldStatus=k=>!fields[k].primary_eligible?"context":excluded.includes(k)?"old":"main";
function paragraph(node,title,text,cls=""){
  const p=el("p",cls);p.append(el("strong","",title),text);node.append(p);
}
function drawGuide(){
  const isField=guide==="fields";
  $("guideTitle").textContent=isField?"34 个字段的定义":"关系如何引出线索";
  $("guideText").textContent=isField?
   "其中 32 个字段用于初答。主评保留 30 个字段，另 2 个只作在读教育语境。点击关联类型可查看推断条件。这里没有人物答案。":
   "10 个关系家族用于查阅。23 张推断卡共关联 24 个字段，涉及 37 条映射。点击卡片展开依据与适用边界。示例均为另写的教学例，不能据此判定账号之间的真实关系。";
  const options=isField?[["","全部字段"],["main","主评 30 项"],["old","仅旧评测 2 项"],["context","教育语境 2 项"]]:
    [["","全部关系家族"],...catalog.relation_families.map(f=>[f.id,f.name])];
  $("group").replaceChildren(...options.map(([key,text])=>new Option(text,key)));
}
function entries(){
  const isField=guide==="fields", q=needle("filterGuide"), group=$("group").value, dest=$("entries");
  dest.replaceChildren();let n=0;
  if(isField) for(const [k,info] of Object.entries(fields)){
    const status=fieldStatus(k);
    const ids=catalog.field_to_type_ids[k]||[];
    if(group&&group!==status||!includes([k,names[k],groupNames[info.group],info.definition,...(info.categories||[]),...ids].join(" "),q)) continue;
    const card=el("article","entry");n++;
    const line=el("div","byline");
    const tag={main:"主评",old:"仅旧评测",context:"语境"}[status];
    line.append(el("h3","",names[k]),el("span","label "+(status==="main"?"a":"c"),tag),el("span","small",groupNames[info.group]),el("code","",k));
    card.append(line,el("p","",info.definition));
    if(info.categories?.length) paragraph(card,"类别",info.categories.join(" / "));
    if(info.scoring) paragraph(card,"判定说明",info.scoring,"small");
    const chips=el("div","chips");
    for(const id of ids) chips.append(anchor(id,"#clues/"+id,"chip"));
    if(status==="main"&&!ids.length) chips.append(el("span","small","暂无对应卡片，仍可按题义独立判断。"));
    card.append(chips);dest.append(card);
  }
  else for(const t of catalog.types){
    const relatives=t.relation_family_ids.map(id=>families.get(id).name);
    if(group&&!t.relation_family_ids.includes(group)||!includes([JSON.stringify(t),...relatives,...t.target_fields.map(k=>names[k])].join(" "),q)) continue;
    const card=el("details","entry");n++;
    const line=el("summary");
    line.append(el("code","",t.id),t.name);
    const chips=el("div","chips");
    for(const k of t.target_fields) chips.append(anchor(names[k],"#fields/"+k,"chip"));
    card.append(line,el("p","small",relatives.join(" / ")),chips);
    paragraph(card,"关系条件",t.relation_condition);
    paragraph(card,"来源线索",t.source_feature_pattern);
    paragraph(card,"推断依据",t.interpretation);
    paragraph(card,"适用边界",t.boundaries.join(" "));
    if(t.distinguishes_from.length) paragraph(card,"相近类型",t.distinguishes_from.join(" "));
    paragraph(card,"教学例",t.example,"example");
    for(const item of t.field_checks){
      const sub=el("div","checks");paragraph(sub,names[item.field],item.application);
      paragraph(sub,"反例",item.counterexample,"small");card.append(sub);
    }
    if(q||group) card.open=true;
    dest.append(card);
  }
  $("guideCount").textContent=n+(isField?" 个字段":" 个线索类型")+(group&&!isField?"　"+families.get(group).description:"");
  if(!n) dest.append(el("div","empty","没有匹配项。请更换关键词或筛选条件。"));
}
$("filterGuide").oninput=$("group").onchange=entries;
function renderRoute(){
  const [first,second,third]=location.hash.slice(1).split("/");
  guide=["fields","clues"].includes(first)?first:"";
  active($("readTab"),!guide);active($("fieldTab"),guide==="fields");active($("cueTab"),guide==="clues");
  $("reader").hidden=!!guide;$("guide").hidden=!guide;
  window.scrollTo(0,0);
  if(guide){
    drawGuide();$("filterGuide").value=second||"";entries();return;
  }
  target=profiles.has(first)?first:"p0001";mode=second==="Full"?"Full":"Home";
  focusID=third||"";host="";view=project(target,mode);
  $("readTab").href="#"+target+"/"+mode;
  $("kind").value="all";$("local").value="";
  directory();headline();threads();
  if(focusID) $("r-"+focusID)?.scrollIntoView({block:"center"});
}
window.addEventListener("hashchange",renderRoute);
renderRoute();
