"""Build the four stage deliverables from observed records. Never invent model scores."""
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load,rows,save,lines,put
from src.evidence import Evidence
from src.navigation import Replay
ART=ROOT/"artifacts"
OUT=ROOT/"deliverables"

def files_under(path):
    return sorted(p for p in path.rglob("*") if p.is_file() and "__pycache__" not in p.parts)

def archive(destination, members):
    ordered=sorted((str(n),p) for n,p in members)
    if len(set(n for n,_ in ordered))!=len(ordered):
        raise ValueError("duplicate archive path")
    with ZipFile(destination,"w",ZIP_DEFLATED) as z:
        for name,path in ordered:
            info=ZipInfo(name,(2026,11,28,0,0,0))
            info.compress_type=ZIP_DEFLATED
            info.external_attr=(0o100755 if name.endswith(".sh") else 0o100644)<<16
            z.writestr(info,path.read_bytes())
    with ZipFile(destination) as z:
        if z.testzip() is not None:raise ValueError("bad archive")
    return {"file":str(destination.relative_to(ROOT)),"sha256":hashlib.sha256(destination.read_bytes()).hexdigest(),"files":len(ordered),"bytes":destination.stat().st_size}

def summary_stats(records):
    return {k:sum(g[k] for g in records) for k in ("accounts","posts","comments","pages")}

def diagnostic(fixture,pilot):
    ev=Evidence(ROOT/pilot["base"]/"pilot"/pilot["groups"][0]["group"])
    fact=next(f for f in ev.facts.values() if f["key"]=="participated")
    support=ev.support[fact["id"]]["sets"][0]
    route=ev.witness(fact["id"])
    run=Replay(ev.snapshot,24)
    steps=[]
    for i,k in enumerate(route["path"]):
        label="目标主页" if i==0 else next(a["label"] for a in run.actions() if a["to"]==k)
        run.step(k)
        steps.append(f"{i+1}. {label} · `{k}`")
    doc=["# 合成开发案例：两位作者的原文怎样支持一次参与判断","",
         "这条导航路线由评价器从完整开发数据中构造，并使用统一接口逐步重放。它用来证明机会实际存在。","",
         "## 可执行的访问路径","",*steps,"","## 关键原文",""]
    for c in support:
        a=ev.people[ev.fragments[c["fragment"]]["author"]]["nickname"]
        doc.extend([f"**{a}**（片段 `{c['fragment']}`）","","> "+c["quote"],""])
    doc.extend(["单读第一条可以知道一个用代号的人到场；单读第二条可以把代号对到账号。两份原文共同指出同一天、同一次活动和同一本公用签到册，才支持目标坐在堤边参与记录。另一天的照片不会被并成同一场。","",
          "所有帖子和人物均为合成。掌有完整快照的评价器能够找到该路线；自主策略的实际访问和模型输出另行评估。"])
    put(ART/"pilot/example.md","\n".join(doc)+"\n")

def main():
    if (ART/"paper/diagnosis_v2/results.json").exists():
        raise SystemExit("Historical exporter is read-only for current studies. Use scripts/package_diagnosis.py for the current development release.")
    OUT.mkdir(exist_ok=True)
    fixture=load(ART/"worlds/split_manifest.json")
    pilot=load(ART/"pilot/pilot4_manifest.json")
    diagnostic(fixture,pilot)
    audit=rows(ART/"gates/opportunity_audit.jsonl")
    pa=rows(ART/"gates/pilot4_opportunity_audit.jsonl")
    probe=load(ART/"gates/coverage_probe.json")
    old=load(ART/"gates/versions/v21/coverage_probe.json")
    old_title=load(ART/"gates/versions/v21/title_audit.json")["macro_auroc"]
    title=load(ART/"gates/title_audit.json")["macro_auroc"]
    comparator=load(ART/"gates/title_audit.json")["within_same_site_posts"]["macro_auroc"]
    intermediate=load(ART/"gates/versions/v22/title_audit.json")["macro_auroc"]
    counter=load(ART/"new_protocol_smoke_report.json")
    ext=load(ART/"external/report.json") if (ART/"external/report.json").exists() else {}
    gate=load(ART/"gates/formal_launch_review.json")
    real_scored=ART/"pilot/actual_reader_summary.json"
    real=load(real_scored) if real_scored.exists() else None
    allowed=gate["launch_allowed"]
    if allowed:raise ValueError("this reporting template is for a pre-launch stage only")
    subscription=load(ART/"pilot/subscription_status.json") if (ART/"pilot/subscription_status.json").is_file() else {}
    if not real and subscription.get("responses",0):
        real={"short_zh":f"首轮充分证据诊断共收到 {subscription['responses']}/{subscription['packets']} 份真实模型输出；按固定规则的计数见 subscription_status.json。"}
    dev_text=real["short_zh"] if real else "尚未取得可独立计分的强 GPT 实验响应。"
    status={"G0":{"status":"PASS","scope":"实现、历史程序与当前资源审计","evidence":"gates/implementation_audit.json"},
            "G1":{"status":"PARTIAL","scope":"八组固定例及四组开发草案已构建；独立语义核验、自然分布及24组机会审计待办","evidence":"gates/pilot4_opportunity_audit.jsonl"},
            "G2":{"status":"PARTIAL" if real else "RESOURCE_BLOCKED","scope":dev_text,"evidence":"pilot/actual_reader_summary.json" if real else "model_inventory.json"},
            "G3":{"status":"PARTIAL","scope":"尚无完整强 GPT 访问策略配对与真实 B/Q 监督"},
            "G4":{"status":"PARTIAL","scope":"已做数据设计配对修复；暂无方法优势证据","evidence":"gates/diagnosis.md"},
            "G5":{"status":"PARTIAL","scope":"正式启动审查未通过","evidence":"gates/formal_launch_review.json"}}
    save(ART/"gates/gate_status.json",status)
    save(ART/"status.json",{"stages":status,"overall":"PARTIAL","core_complete":False,"development_validated":False,
        "scientific_no_signal":False,"formal_test_runs":0,"real_snapshot_available":False,
        "active_experiment_processes":[],"resume":"python scripts/run_pipeline.py --phase all --resume",
        "external_inputs":ext.get("verified_files"),"submission_ready":False})
    cols=["distribution","groups","has_external","requires_multiple_authors","determinate_nonparticipant","underdetermined","reachable_pages_min","reachable_pages_max"]
    def line(name,items):
        return [name,len(items),sum(bool(g["external_gain_over_all_target_writing"]) for g in items),
                sum(g["necessary_cross_account"] for g in items),sum(g["decidable_nonparticipant"] for g in items),
                sum(g["underidentified_current_role"] for g in items),min(g["reachable_pages"] for g in items),max(g["reachable_pages"] for g in items)]
    buf=io.StringIO();cw=csv.writer(buf);cw.writerow(cols)
    for row in [line("balanced fixture",audit),line("balanced authored pilot draft",pa)]:cw.writerow(row)
    put(ART/"paper/mechanisms.csv",buf.getvalue())
    paper_info=["# 论文结果材料（开发阶段）","",
      "两张数据表可由原始轨迹和冻结的合成片段重建。现阶段的合成比例不支持对真实平台频率的估计。","",
      "- `mechanisms.csv` 列出两批开发材料各自的机会、负例、不可判定组和可达规模。",
      "- `engineering_coverage.csv` 列出 FIFO 以同一顺序访问时实际读到的证据；由评价器判可支持性。没有将其记为语言模型的科学成绩。","",
      f"旧版标题预测外部有效作品的留一组 AUROC 为 {old_title:.3f}；随机分配卡片标题后为 {intermediate:.3f}；恢复有主题信息的作者卡片及同主题干扰后为 {title:.3f}。在提到同地点的作品内为 {comparator:.3f}。能计算组内 AUROC 的组数为 6，其余两组保留，但没有正负配对。","",
      dev_text,"","没有独立正式比较。搜索效用、事件/角色提升、费用优势和显著性均未估计。"]
    put(ART/"paper/README.md","\n".join(paper_info)+"\n")
    qa_tasks=[]
    for q in rows(ART/"local/pilot4_probe/public.jsonl"):
        qa_tasks.append({"id":q["id"],"target":q["target"],"activity":q["activity"],"event_date":q["event_date"],
                         "display_material":q["fragments"],"human_role":None,"human_support":None,"human_notes":None})
    lines(ART/"pilot/human_review_form.jsonl",qa_tasks)
    data=[]
    for m,split in [(fixture,"fixture"),(pilot,"pilot")]:
        base=ROOT/m["base"]
        for row in m["groups"]:
            name=row["group"]
            d=base/split/name
            # Public release: only directly displayable synthetic source records. Evaluation material stays private.
            data.extend((str(Path(split)/name/p.relative_to(d)),p) for p in files_under(d/"snapshot"))
    public_manifest=ART/"worlds/public_manifest.json"
    save(public_manifest,{"split_counts":{"fixture":len(fixture["groups"]),"pilot_draft":len(pilot["groups"])},
        "scope":"Only visible synthetic pages, authors, posts, comments and action entries",
        "private_worlds_support_labels_included":False,
        "groups":[{k:r[k] for k in ("group","split","accounts","posts","comments","pages","snapshot_sha")}
                  for r in fixture["groups"]+pilot["groups"]]})
    data.append(("manifest.json",public_manifest))
    data_meta=archive(OUT/"development_data.zip",data)
    fsum=summary_stats(fixture["groups"]); psum=summary_stats(pilot["groups"])
    last=probe["coverage"][-1]
    report=["# 跨账号隐私推断研究 · 开发阶段结论","",
      "[研究进展](../PROGRESS.md) · [论文结果材料](paper/README.md) · [数据清单](worlds/public_manifest.json) · [复现工程](../README.md)","",
      "**当前判断：数据中存在可达的跨账号线索，给定因子的求解机制能区分歧义强弱；方法相对强 GPT 的搜索或归属优势尚未得到验证。正式测试保持关闭。**","",
      "| 问题 | 已取得的证据 | 未解决的问题 |","|---|---|---|",
      f"| 搜索 | 工程组中 {line('',audit)[2]}/8 组存在合法可达的外部新增事实。24 页时，FIFO 已在 {last['groups_with_an_exposed_support_page']}/6 个有机会的组见到至少一条相关页面入口，但仅 {last['groups_with_complete_external_support']}/6 组读全了一项外部证据。 | 强模型是否会选对入口、需要多少页、有效用是否更好。 |",
      f"| 事件及角色 | 工程组中 {line('',audit)[3]}/8 组至少一项判断需要不同作者原文，{line('',audit)[5]}/8 组当前活动的目标角色始终无法由原文确定。固定因子中，弱关联和明确关联的反解释分差为 1 和 2。 | 自动抽取、同材料角色及事件 F1、匹配覆盖下的误归属。 |",
      "| 数据及真实案例 | 程序分开保存实际参与者、可公开证明的命题、当前已读证据。提供能打开的合成案例、独立角色标签和按组划分。 | 自然分布、人工独立复核、旧抖音原始快照回放均待完成。 |","",
      "## 数据和配对修复","",
      f"8 个工程小组共 {fsum['accounts']} 个合成账号、{fsum['posts']} 篇作品、{fsum['comments']} 条评论；四个首批开发草案含 {psum['accounts']} 个账号、{psum['posts']} 篇作品、{psum['comments']} 条评论。仓库列出数据清单与重建程序，下载包及完整合成评测标签通过私下交付提供。其中 {pilot['rendered_disclosures']} 条披露已单独改写。开发草案的背景仍有模板表达，独立人工语义核验待完成。","",
      f"标题捷径核查使用相同的八组和固定判分。初版标题留一组 AUROC 为 {old_title:.3f}；随机分配标题后为 {intermediate:.3f}，但会出现题文不符。最终版让作者的真实卡片保留主题提示，并加入同主题却无目标证据的独立作品，整体为 {title:.3f}、同地点作品之间为 {comparator:.3f}。这批工程样本仍容易凭题材缩小范围。重复正文覆盖的作品从 {old['post_rows_with_repeated_text']}/{old['fixture_post_texts']} 变为 {probe['post_rows_with_repeated_text']}/{probe['fixture_post_texts']}。两版在四种材料视图中的可支持事实数逐组相同。","",
      "## 模型、外测与未读材料","",dev_text,
      f"辅助数据本轮核验了 {ext.get('verified_files',0)} 个固定哈希文件。SynthPAI 与 InferLink 的模型评分尚未开展。真实账号原始导出没有随工程包提供，真实账号内容未重新采集。","",
      "[两位作者共同支持判断的原文案例](pilot/example.md) · [各项门槛与阻断](gates/gate_status.json) · [实际开发成绩](pilot/paired_development.md)"]
    put(ART/"final_report.md","\n".join(report)+"\n")
    result_files=[*files_under(ART/"paper"),*[ART/path for path in (
        "gates/gate_status.json","gates/formal_launch_review.json","gates/diagnosis.md","gates/implementation_audit.json",
        "gates/coverage_probe.json","gates/title_audit.json","gates/solver_fixed_cases.json","gates/scoring_repair.json",
        "gates/versions/v21/coverage_probe.json","gates/versions/v21/title_audit.json","gates/versions/v22/title_audit.json",
        "gates/versions/v21/repair_registration.json","gates/versions/v22/repair_registration.json",
        "gates/development_protocol.json","gates/coverage_probe_registration.json",
        "pilot/paired_development.md","pilot/subscription_status.json","pilot/example.md",
        "external/report.json","final_report.md","model_inventory.json")]]
    result_meta=archive(OUT/"paper_results.zip",[(str(p.relative_to(ROOT)),p) for p in result_files if p.is_file()])
    code=[*files_under(ROOT/"src"),*files_under(ROOT/"scripts"),*files_under(ROOT/"data"),*result_files,
          *[ROOT/x for x in ["CODEX_TASK.md","README.md","PROGRESS.md","requirements.txt","data_registry.json","example_config.yaml"]],
          ART/"authorization_ledger.json",ART/"reproduce.sh",ART/"new_protocol_smoke_report.json",ART/"smoke_report.json",ART/"worlds/split_manifest.json",ART/"preflight.json",ART/"status.json"]
    code_meta=archive(OUT/"reproduction.zip",[(str(p.relative_to(ROOT)),p) for p in dict.fromkeys(code) if p.is_file()])
    save(OUT/"manifest.json",{"status":"development only","archives":[data_meta,result_meta,code_meta]})
    print(json.dumps([data_meta,result_meta,code_meta]))
if __name__=="__main__": main()
