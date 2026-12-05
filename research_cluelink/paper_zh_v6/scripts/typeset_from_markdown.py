"""Set the reviewed Chinese Markdown into the unchanged official ACL layout."""
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "manuscript.md"
raw = SOURCE.read_text(encoding="utf-8")

def tex(text):
    return subprocess.run(["pandoc", "-f", "markdown+raw_tex+tex_math_single_backslash",
                           "-t", "latex", "--wrap=none"], input=text, text=True,
                          capture_output=True, check=True).stdout.strip()

title = re.search(r"^# (.+)$", raw, re.M).group(1)
abstract_part, body = re.split(r"\n## 1\s+引言\s*\n", raw, maxsplit=1)
abstract_part = abstract_part.split("## 摘要", 1)[1].strip()
abstract = tex(abstract_part)
body = "## 1 引言\n" + body
lines = body.splitlines()
result = []
i = 0
figs = {1: "construction.pdf", 2: "framework.pdf"}
while i < len(lines):
    line = lines[i]
    if line.startswith(chr(96) * 3 + "mermaid"):
        i += 1
        while i < len(lines) and not lines[i].startswith(chr(96) * 3):
            i += 1
        i += 1
        while i < len(lines) and not lines[i].strip():
            i += 1
        caption = lines[i].strip()
        match = re.match(r"\*\*图\s*(\d+)：(.+?)\*\*(.*)", caption)
        if not match:
            raise ValueError("Figure needs its reviewed Chinese caption")
        n = int(match.group(1))
        caption_tex = tex(match.group(2) + match.group(3))
        result.append("\n\\begin{figure*}[t]\n\\centering\n"
                      "\\includegraphics[width=\\textwidth]{figures/" + figs[n] + "}\n"
                      "\\caption{" + caption_tex + "}\n\\label{fig:" + str(n) + "}\n"
                      "\\end{figure*}\n")
        i += 1
        continue
    if line.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].startswith("|"):
            cells = [x.strip() for x in lines[i].strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-+:?", c.replace(" ", "")) for c in cells):
                rows.append(cells)
            i += 1
        while i < len(lines) and not lines[i].strip():
            i += 1
        caption = lines[i].strip()
        match = re.match(r"\*\*表\s*(\d+)：(.+?)\*\*(.*)", caption)
        if not match:
            raise ValueError("Table needs its reviewed Chinese caption")
        n = int(match.group(1)); columns = len(rows[0])
        if any(len(row) != columns for row in rows):
            raise ValueError("Table has unequal column counts")
        spec = ("@{}p{0.20\\textwidth}p{0.34\\textwidth}X@{}" if columns == 3 else
                "@{}p{0.25\\textwidth}X@{}" if columns == 2 else
                "@{}" + ("X" * columns) + "@{}")
        # The concept definitions carry most of the content; short type/count
        # columns should not take half the table width. No cells are changed.
        if n == 8 and columns == 4:
            spec = (r"@{}>{\raggedright\arraybackslash}p{0.24\textwidth}"
                    r">{\raggedright\arraybackslash}X"
                    r">{\raggedright\arraybackslash}p{0.08\textwidth}"
                    r">{\raggedright\arraybackslash}p{0.14\textwidth}@{}")
        table = ["", "\\begin{table*}[t]", "\\small", "\\centering",
                 "\\begin{tabularx}{\\textwidth}{" + spec + "}", "\\toprule"]
        for j, row in enumerate(rows):
            cells = [tex(c) for c in row]
            if j == 0:
                cells = ["\\textbf{" + c + "}" for c in cells]
            table.append(" & ".join(cells) + " \\\\")
            if j == 0:
                table.append("\\midrule")
        table += ["\\bottomrule", "\\end{tabularx}",
                  "\\caption{" + tex(match.group(2) + match.group(3)) + "}",
                  "\\label{tab:" + str(n) + "}", "\\end{table*}", ""]
        result.append("\n".join(table)); i += 1
        continue
    line = re.sub(r"^##\s+\d+\s+", "# ", line)
    line = re.sub(r"^###\s+\d+\.\d+\s+", "## ", line)
    result.append(line); i += 1

body_tex = tex("\n".join(result))
# Keep the Chinese part of these long section titles together, avoiding a
# single final character on its own line while preserving the heading text.
for prefix, phrase in [
    ("CrossAccountBench ", "的支持条件化构建"),
    ("SocialClue：", "从实际报告归纳关系与条件"),
    ("ClueLink：", "将条件化候选接回完整原文"),
]:
    old = r"\section{" + prefix + phrase + "}"
    new = r"\section{" + prefix + r"\mbox{" + phrase + "}}"
    body_tex = body_tex.replace(old, new)
# A layout-only wrap for the long S2 set expression: all symbols are preserved.
pattern = re.compile(r"\\\[\s*S_2\(t\)=\\mathcal\{C\}\\Bigl\(S_1\(t\)\\cup\s*"
                     r"\\\{r\\in D:\\operatorname\{author\}\(r\)\\in A\(t\)\\\}\\Bigr\)\.\s*\\\]", re.S)
wrapped = r"""\[
\begin{aligned}
S_2(t)=\mathcal{C}\Bigl(&S_1(t)\cup\\
 &\{r\in D:\operatorname{author}(r)\in A(t)\}\Bigr).
\end{aligned}
\]"""
body_tex = pattern.sub(lambda _: wrapped, body_tex)
# Split adjacent definitions across lines in the two-column setting. This is a
# layout-only transformation: the equations, punctuation and order are retained.
def wrap_adjacent_definitions(match):
    content = match.group(1)
    if r"\qquad" not in content or r"\begin{" in content:
        return match.group(0)
    return "\\[\n\\begin{gathered}\n" + "\\\\\n".join(
        part.strip() for part in content.split(r"\qquad")
    ) + "\n\\end{gathered}\n\\]"
body_tex = re.sub(r"\\\[(.*?)\\\]", wrap_adjacent_definitions, body_tex, flags=re.S)
# Preserve the two emoji in the actual quoted records with a monochrome font
# containing those glyphs; the prose and source quotations are unchanged.
for glyph in ["😂", "😅"]:
    body_tex = body_tex.replace(glyph, "{\\emojifont " + glyph + "}")
preamble = r"""\documentclass[11pt]{article}
\usepackage[review]{acl}
\usepackage{fontspec}
\usepackage{xeCJK}
\IfFileExists{/usr/share/fonts/opentype/urw-base35/NimbusRoman-Regular.otf}
{\setmainfont{NimbusRoman}[Path=/usr/share/fonts/opentype/urw-base35/,Extension=.otf,UprightFont=*-Regular,BoldFont=*-Bold,ItalicFont=*-Italic,BoldItalicFont=*-BoldItalic]}
{\setmainfont{TeX Gyre Termes}}
\setCJKmainfont{Noto Serif CJK SC}
\setCJKsansfont{Noto Sans CJK SC}
\setCJKmonofont{Noto Sans Mono CJK SC}
\newfontfamily\emojifont{DejaVu Sans}
\usepackage{amsmath,amssymb,graphicx,booktabs,tabularx,array}
\providecommand{\tightlist}{\setlength{\itemsep}{0pt}\setlength{\parskip}{0pt}}
\renewcommand{\abstractname}{摘要}
\renewcommand{\figurename}{图}
\renewcommand{\tablename}{表}
\makeatletter
\patchcmd{\thebibliography}{References}{参考文献}{}{}
\makeatother
\title{"""
document = (preamble + tex(title) + "}\n\\author{匿名作者}\n\\begin{document}\n\\maketitle\n"
            "\\begin{abstract}\n" + abstract + "\n\\end{abstract}\n\n" + body_tex +
            "\n\n\\bibliography{references}\n\\end{document}\n")
(ROOT / "main.tex").write_text(document, encoding="utf-8")
if SOURCE != ROOT / "manuscript.md":
    (ROOT / "manuscript.md").write_bytes(SOURCE.read_bytes())
print("Typeset source:", SOURCE)
print("Native TeX:", ROOT / "main.tex")
