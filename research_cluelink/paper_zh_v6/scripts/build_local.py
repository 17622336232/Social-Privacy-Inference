#!/usr/bin/env python3
"""Compile the native Chinese ACL manuscript with XeLaTeX and BibTeX.

Uses installed TeX/fonts. Minimal TeX installations get a local format and font
map; no global files are modified and no network access is needed for rebuilding.
"""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "build_runtime"
CACHE.mkdir(exist_ok=True)
env = os.environ.copy()

def query(*args):
    return subprocess.run(["kpsewhich", *args], env=env, capture_output=True,
                          text=True, check=False).stdout.strip()

def run(args, log):
    proc = subprocess.run(args, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True)
    (CACHE / log).write_text(proc.stdout, encoding="utf-8")
    if proc.returncode:
        print(proc.stdout[-10000:])
        raise SystemExit(proc.returncode)
    return proc.stdout

dist = Path(query("-var-value=TEXMFDIST"))
trees = [dist]
if Path("/usr/share/texmf").exists():
    trees.append(Path("/usr/share/texmf"))
# Bypass a missing ls-R database without changing the system TeX installation.
env["TEXMF"] = "{" + ",".join(str(p) for p in trees) + "}"
env["TEXFORMATS"] = str(CACHE) + ":"
env["TEXFONTMAPS"] = str(CACHE) + ":" + ":".join(
    str(p / "fonts/map") + "//" for p in trees) + ":"

if not query("-format=fmt", "xelatex.fmt"):
    run(["xetex", "-ini", "-etex", "-interaction=nonstopmode", "-halt-on-error",
         "-jobname=xelatex", "-progname=xelatex", "-output-directory=" + str(CACHE),
         "xelatex.ini"], "format-build.log")

lines, seen = [], set()
for tree in trees:
    for name in ["cm.map", "cmextra.map", "latxfont.map", "utm.map", "uhv.map",
                 "ucr.map", "msam.map", "msbm.map"]:
        for source in (tree / "fonts/map").rglob(name):
            for line in source.read_text(errors="replace").splitlines():
                if not line.strip() or line.lstrip().startswith("%"):
                    continue
                key = line.split()[0]
                if key not in seen:
                    lines.append(line)
                    seen.add(key)
aliases = ["p" + line[1:] for line in lines
           if line.split()[0].startswith(("utm", "uhv", "ucr"))]
(CACHE / "pdftex.map").write_text("\n".join(lines + aliases) + "\n")

command = ["xelatex", "-no-pdf", "-interaction=nonstopmode", "-halt-on-error", "main.tex"]
run(command, "xelatex-1.log")
if "\\citation" in (ROOT / "main.aux").read_text():
    run(["bibtex", "main"], "bibtex.log")
for pass_number in range(2, 7):
    run(command, f"xelatex-{pass_number}.log")
    current_log = (ROOT / "main.log").read_text(errors="replace")
    needs_rerun = any(message in current_log for message in (
        "Label(s) may have changed", "Rerun to get cross-references right",
        "rerunfilecheck Warning"))
    if pass_number >= 3 and not needs_rerun:
        break
else:
    raise SystemExit("Cross-references did not stabilize after six passes.")
run(["xdvipdfmx", "-f", str(CACHE / "pdftex.map"), "-o", "main.pdf", "main.xdv"],
    "pdf-driver.log")
pdf = ROOT / "main.pdf"
if not pdf.exists() or pdf.stat().st_size == 0:
    raise SystemExit("No PDF produced.")
manifest = {
    "engine": "XeLaTeX + BibTeX + xdvipdfmx",
    "main_tex_sha256": hashlib.sha256((ROOT / "main.tex").read_bytes()).hexdigest(),
    "pdf_sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
    "style_hashes": {n: hashlib.sha256((ROOT / n).read_bytes()).hexdigest()
                     for n in ["acl.sty", "acl_natbib.bst"]},
    "network_used": False, "global_system_changes": False,
    "build_command": "python scripts/build_local.py",
    "xelatex_passes": pass_number,
}
(CACHE / "build_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print("Built", pdf, "(", pdf.stat().st_size, "bytes )")
