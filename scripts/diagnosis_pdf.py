"""Typeset the generated Chinese report and keep its source links accessible."""
import re,subprocess,tempfile
from pathlib import Path
import fitz
from fontTools import subset
from fontTools.ttLib import TTFont
ROOT=Path(__file__).resolve().parents[1]

def render(target):
    source=(ROOT/'artifacts/final_report.md').read_text()
    source=re.sub(r'\]\((paper/[^)]+)\)',r'](https://github.com/17622336232/Social-Privacy-Inference/blob/main/artifacts/\1)',source)
    parts=re.split(r'\n(?=## [23]\.)',source)
    with tempfile.TemporaryDirectory() as td:
        temp=Path(td)
        for w in ('Regular','Bold'):
            path=Path('/usr/share/fonts/opentype/noto')/('NotoSansCJK-'+w+'.ttc')
            font=TTFont(str(path),fontNumber=2)
            opt=subset.Options();opt.retain_gids=True
            sub=subset.Subsetter(options=opt);sub.populate(text=source+'研究报告开发实验年月日0123456789 / .');sub.subset(font);font.save(temp/(w+'.otf'))
        css="""@font-face{font-family:Study;src:url(Regular.otf)}@font-face{font-family:Study;src:url(Bold.otf);font-weight:bold}
body{font-family:Study,sans-serif;font-size:10pt;line-height:1.52;color:#182b35}h1{font-size:21pt;color:#164e62;margin:0 0 12pt}h2{font-size:16pt;color:#164e62;margin:8pt 0 9pt}
p{margin:5pt 0 8pt}li{margin:3pt 0 6pt}table{border-collapse:collapse;width:100%;font-size:8.1pt;margin:7pt 0}thead{background:#deedf0}th,td{padding:4pt;border-bottom:0.5pt solid #cad7db;vertical-align:top}a{color:#1b5974}"""
        paper=fitz.paper_rect('a4');body=fitz.Rect(40,35,paper.width-39,paper.height-39)
        result=fitz.open()
        for part in parts:
            h=subprocess.run(['pandoc','-f','gfm','-t','html5'],input=part,text=True,capture_output=True,check=True).stdout
            # Tables use CSS width from cell contents rather than Pandoc's percentage colgroup.
            h=re.sub(r'<colgroup>.*?</colgroup>','',h,flags=re.S)
            st=fitz.Story(html=h,user_css=css,archive=fitz.Archive(str(temp)))
            doc=st.write_with_links(lambda n,filled:(paper,body,None))
            result.insert_pdf(doc,links=True)
        for j,p in enumerate(result):
            p.draw_line((40,p.rect.height-30),(p.rect.width-40,p.rect.height-30),color=(.78,.82,.84),width=.5)
            p.insert_text((p.rect.width-68,p.rect.height-16),str(j+1)+' / '+str(len(result)),fontname='helv',fontsize=8,color=(.35,.39,.42))
        result.set_metadata({'title':'跨账号证据搜索与经历归属 · 开发实验结论','subject':'配对开发实验与研究决策'})
        result.save(target,garbage=4,deflate=True)
