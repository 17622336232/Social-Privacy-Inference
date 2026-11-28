"""Build verified, private full-report study releases from the local repository."""
import argparse
from dataclasses import dataclass
import hashlib
import html
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

import fitz
from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"
V4 = ART / "local/v4"
PAPER = ART / "paper/v4"
PREFIX = "Social_Privacy_Full_Study_v4"

# These are the historical synthetic repositories in this project; never walk
# the home directory, .git metadata, or real-world consent/snapshot directories.
SYNTHETIC_LOCAL = ("actor_sessions", "diagnosis_v2", "development_v3", "pilot4_dated",
                   "pilot4_parent", "pilot4_probe", "v4")
EXCLUDE = {"real_private", "private_helpers", "__pycache__", ".git", ".codex",
           "auth.json", "config.toml", "keyring", "credentials.json", ".env"}
HISTORICAL_DATA = ("generated", "data/synthpai", "data/inferlink", "worlds")
PAPER_TYPES = {".pdf", ".png", ".svg", ".csv", ".tex", ".md", ".json", ".tsv", ".yaml"}


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def safe_relative(p):
    return (not any(part in EXCLUDE or part.startswith((".env", ".git/")) for part in p.parts)
            and p.suffix.lower() not in (".lock", ".pyc", ".pem", ".key", ".pfx")
            and p.name not in {"lock", "index.lock"})


def file_tree(base):
    if not base.is_dir():
        return set()
    return {p for p in base.rglob("*") if p.is_file() and not p.is_symlink()
            and safe_relative(p.relative_to(ROOT)) and p.resolve().is_relative_to(ROOT)}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def members(paths, prefix):
    return {prefix + "/" + p.relative_to(ROOT).as_posix(): p for p in paths}


def git_checkpoint(temp):
    """A native bundle includes commit objects and refs only, never .git/config."""
    # Detect private paths even if they would appear only in an earlier commit.
    history = git("rev-list", "--objects", "--all").decode().splitlines()
    if any(not safe_relative(Path(line.split(" ",1)[1])) for line in history if " " in line):
        raise ValueError("A local commit includes an excluded path; inspect before distributing history.")
    out = temp / "Social-Privacy-Inference.bundle"
    git("bundle", "create", str(out), "--all")
    git("bundle", "verify", str(out))
    return out


def archive(target, files, extras):
    hashes = {}
    with ZipFile(target, "w", compression=ZIP_DEFLATED, compresslevel=6) as store:
        for key, path in sorted(files.items()):
            data = path.read_bytes()
            store.writestr(key, data)
            hashes[key] = sha(data)
        for key, data in sorted(extras.items()):
            if key in hashes:
                raise ValueError("duplicate archive member")
            raw = data.encode("utf8") if isinstance(data, str) else data
            hashes[key] = sha(raw)
            store.writestr(key, raw)
        store.writestr("SHA256.json", json.dumps(hashes,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    with ZipFile(target) as store:
        expected = json.loads(store.read("SHA256.json"))
        if sorted(store.namelist()) != sorted([*expected,"SHA256.json"]):
            raise ValueError("archive member list differs from manifest")
        for key, digest in expected.items():
            if sha(store.read(key)) != digest:
                raise ValueError("archive content mismatch in "+key)
    return len(hashes)


@dataclass
class PdfSource:
    md: Path
    resources: Path


def render(source, target):
    """Use Pandoc for tables/links, then lay out and paginate one continuous story."""
    text = source.md.read_text(encoding="utf8")
    body = subprocess.run(["pandoc","--from=gfm","--to=html5"],input=text,text=True,
                          capture_output=True,check=True).stdout
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        for weight in ("Regular","Bold"):
            font = TTFont("/usr/share/fonts/opentype/noto/NotoSansCJK-"+weight+".ttc", fontNumber=2)
            opts = subset.Options();opts.retain_gids = True
            glyphs = subset.Subsetter(options=opts)
            glyphs.populate(text=text+html.unescape(body))
            glyphs.subset(font);font.save(temp/(weight+".otf"));font.close()
        def image_ref(match):
            ref=html.unescape(match[1]);local=(source.resources/ref).resolve()
            if not local.is_relative_to(source.resources.resolve()) or not local.is_file():
                raise ValueError("absent or external report image: "+ref)
            number=sha(ref.encode())[:16]
            name=number+".png"
            if local.suffix.lower() in (".svg",".pdf"):
                with fitz.open(local) as pic:
                    pic[0].get_pixmap(matrix=fitz.Matrix(2,2),alpha=False).save(temp/name)
            else:
                from PIL import Image
                with Image.open(local) as pic:pic.save(temp/name,format="PNG")
            from PIL import Image
            with Image.open(temp/name) as pic:
                w,h=pic.size
            ratio=min(512/w,310/h)
            return f'<img src="{name}" width="{int(w*ratio*4/3)}" height="{int(h*ratio*4/3)}" />'
        body=re.sub(r'<img\s+[^>]*?src="([^"]+)"[^>]*>',image_ref,body)
        body=re.sub(r'<colgroup>.*?</colgroup>','',body,flags=re.S)
        css="""@font-face {font-family:Study;src:url(Regular.otf)}
        @font-face {font-family:Study;src:url(Bold.otf);font-weight:bold}
        body{font-family:Study,sans-serif;font-size:10pt;line-height:1.48;color:#173340}
        h1,h2,h3{color:#12596a;page-break-after:avoid}
        h1{font-size:21pt;margin:0 0 12pt}h2{font-size:15pt;margin:13pt 0 7pt}
        h3{font-size:12pt;margin:11pt 0 5pt}p{margin:3pt 0 7pt}
        a{color:#0f6684}table{border-collapse:collapse;width:100%;margin:6pt 0;font-size:8.3pt}
        th,td{padding:3pt 4pt;border-bottom:.5pt solid #c4d4da;vertical-align:top}
        th{background-color:#e2edef}li{margin:1pt 0 3pt}code,pre{font-family:Study;font-size:8pt}"""
        media=fitz.paper_rect("a4");rect=fitz.Rect(39,35,media.width-39,media.height-45)
        story=fitz.Story(html=body,user_css=css,archive=fitz.Archive(temp))
        doc=story.write_with_links(lambda n,filled:(media,rect,None))
        doc.set_metadata({"title":next((s.lstrip("# ") for s in text.splitlines() if s.startswith("# ")),"社交媒体跨账号事实推断"),"subject":"Full-report empirical study"})
        for i,page in enumerate(doc):
            page.draw_line((39,media.height-31),(media.width-39,media.height-31),color=(.72,.80,.82),width=.6)
            page.insert_text((39,media.height-18),"SOCIAL PRIVACY INFERENCE   /   FULL-REPORT STUDY",fontsize=7.7,fontname="helv")
            page.insert_text((media.width-78,media.height-18),f"{i+1} / {len(doc)}",fontsize=8,fontname="helv")
        doc.save(target,deflate=True,garbage=4);doc.close()
    with fitz.open(target) as check:
        if not len(check) or not any(len(p.get_text().strip())>60 for p in check):
            raise ValueError("rendered report has no substantive text")
        for page in check:
            page.get_pixmap(matrix=fitz.Matrix(.65,.65),alpha=False)
        chinese = re.search(r"[\u4e00-\u9fff]{2,}",text)
        if chinese and chinese[0][:2] not in "".join(p.get_text() for p in check):
            raise ValueError("Chinese text failed PDF extraction")
        return len(check)


def package(destination, source):
    destination.mkdir(parents=True,exist_ok=True)
    tracked={ROOT / n for n in git("ls-files","-z").decode().split("\0") if n}
    public={p for p in tracked if p.is_file() and safe_relative(p.relative_to(ROOT)) and not p.is_symlink()}
    synthetic=set()
    for name in SYNTHETIC_LOCAL:
        synthetic.update(file_tree(ART/"local"/name))
    for name in HISTORICAL_DATA:
        synthetic.update(file_tree(ART/name))
    # Only explicit synthetic data and evaluation outputs, excluding method reports
    # and navigation/mailboxes from the narrower data-only archive.
    v4data=file_tree(ART/"gates/versions/v4")
    for directory in sorted(V4.iterdir()):
        if re.fullmatch(r"dev(?:[0-9]+)?|test|train",directory.name) and directory.is_dir():
            for part in ("public","gold","evaluation","mechanisms"):v4data.update(file_tree(directory/part))
            v4data.update(p for p in directory.glob("*.json") if p.is_file())
    paper={p for p in file_tree(PAPER) if p.suffix.lower() in PAPER_TYPES}
    domain_files=paper|file_tree(ART/"gates/versions/v4")|({ART/"status.json"} if (ART/"status.json").is_file() else set())
    snapshot=git("rev-parse","HEAD").decode().strip()
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        temp=Path(tmp);pdf=temp/(PREFIX+"_Report_ZH.pdf")
        pages=render(source,pdf);bundle=git_checkpoint(temp)
        guide=f"""# 完整事实报告研究交付

本地提交 {snapshot}。工作副本包含本次产出的冻结记录、输入、输出和评分。git 历史另存 Social-Privacy-Inference.bundle；工作副本中的非跟踪科学数据与源码一起使用。预先安装 requirements.txt 中列出的实验依赖。

从 research-work 运行 `python scripts/run_pipeline.py --phase all --resume --offline`。已完成的原生模型回执、访问序列及评分在 artifacts/local/v4 下，检查点注明仍待完成或受阻的工作。当前实验门槛由冻结记录与证据决定。历史 v3 开发入口为 `--study v3 --phase develop --resume --offline`。完整本地版本历史可用 `git clone -b main Social-Privacy-Inference.bundle replay-history` 查看。模型及登记的推理设置在试验记录中；实际测得的成本、未回传项和适用边界见论文结果。
"""
        sumfile={"commit":snapshot,"report_pages":pages,"source":source.md.name,"historical_authorized_datasets":[x for x in HISTORICAL_DATA if (ART/x).exists()]}
        releases={"data":temp/(PREFIX+"_Data_Audit.zip"),"paper":temp/(PREFIX+"_Paper_Results.zip"),"reproduction":temp/(PREFIX+"_Reproduction.zip")}
        publication=members(paper,"research-work");publication["Report_ZH.pdf"]=pdf
        common={"RELEASE.json":json.dumps(sumfile,indent=2,ensure_ascii=False)+"\n"}
        counts={}
        counts["data"]=archive(releases["data"],members(v4data,"research-work"),common)
        counts["paper"]=archive(releases["paper"],publication,common)
        complete=members(public|domain_files|synthetic,"research-work")
        complete.update({"Report_ZH.pdf":pdf,"Social-Privacy-Inference.bundle":bundle})
        counts["reproduction"]=archive(releases["reproduction"],complete,dict(common,**{"START_HERE.md":guide}))
        results=[]
        for product in [pdf,*releases.values()]:
            results.append(dict(filename=product.name,sha256=sha(product.read_bytes()),bytes=product.stat().st_size))
            os.replace(product,destination/product.name)
    return {"files":results,"archive_members_verified":counts,"pages":pages,"commit":snapshot}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--report",type=Path,default=PAPER/"report_zh.md")
    parser.add_argument("--resources",type=Path,help="local image directory, default is report source directory")
    args=parser.parse_args();src=args.report.resolve()
    print(json.dumps(package(args.destination.resolve(),PdfSource(src,(args.resources or src.parent).resolve())),ensure_ascii=False))
