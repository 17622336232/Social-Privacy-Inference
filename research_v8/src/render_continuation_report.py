"""Render the report with embedded Chinese fonts and review images.

CFF font subsetting retains original glyph IDs; both MuPDF and Poppler renders
must be visually inspected before delivery. This script does not certify layout.
"""
from pathlib import Path
from html import unescape
import hashlib, json, re
import fitz
from fontTools.ttLib import TTFont
from fontTools import subset

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'deliverables';TMP=ROOT/'tmp/pdfs'

def main():
    TMP.mkdir(parents=True,exist_ok=True)
    html=(OUT/'Social_Inference_V82_Results_20261204.html').read_text()
    content=unescape(re.sub('<[^>]*>',' ',html))
    for weight,source in [('Regular','/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'),('Bold','/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc')]:
        font=TTFont(source,fontNumber=2)
        options=subset.Options();options.retain_gids=True
        sub=subset.Subsetter(options=options);sub.populate(text=content);sub.subset(font)
        font.save(TMP/f'ReportCJK-{weight}.otf')
    css='''@font-face{font-family:ReportCJK;src:url(ReportCJK-Regular.otf)}
    @font-face{font-family:ReportCJK;src:url(ReportCJK-Bold.otf);font-weight:bold}
    body{font-family:ReportCJK}h1,h2,h3,h4{page-break-after:avoid}tr{page-break-inside:avoid}'''
    # The report's CSS must use the embedded face rather than a fontconfig match.
    html=html.replace('font-family:"Noto Sans CJK SC",sans-serif','font-family:ReportCJK')
    css=re.search(r'<style>(.*?)</style>',html,re.S).group(1)+'\n'+css+'\nbody{margin:0;font-family:ReportCJK}'
    blocks=json.loads((OUT/'REPORT_BLOCKS_V82.json').read_text())
    grouped=[];idx=0
    while idx<len(blocks):
        block=blocks[idx];idx+=1
        if re.match(r'<h[1-4]>',block) and idx<len(blocks):
            block+=blocks[idx];idx+=1
        grouped.append(block)
    draft=TMP/'report_content.pdf'
    writer=fitz.DocumentWriter(str(draft))
    pagebox=fitz.paper_rect('a4')
    positions=[];page_num=1;dev=writer.begin_page(pagebox);y=48;bottom=pagebox.height-48
    for block in grouped:
        story=fitz.Story(html=block,user_css=css,archive=fitz.Archive(str(TMP)))
        more,filled=story.place(fitz.Rect(46,y,pagebox.width-46,bottom))
        if more and y>48:
            writer.end_page();page_num+=1;dev=writer.begin_page(pagebox);y=48;story.reset()
            more,filled=story.place(fitz.Rect(46,y,pagebox.width-46,bottom))
        while True:
            story.element_positions(lambda pos:positions.append({'page_num':page_num,'rect':list(pos.rect),'heading':pos.heading,'text':pos.text}) if pos.heading else None)
            story.draw(dev)
            if not more:break
            assert fitz.Rect(filled).y1>y+1, 'Block made no pagination progress'
            writer.end_page();page_num+=1;dev=writer.begin_page(pagebox);y=48
            more,filled=story.place(fitz.Rect(46,y,pagebox.width-46,bottom))
        y=fitz.Rect(filled).y1+2
    writer.end_page()
    writer.close()
    doc=fitz.open(draft)
    for i,page in enumerate(doc):
        page.insert_text((46,27),'SOCIAL INFERENCE  |  RESEARCH RECORD  |  04 DEC 2026',fontname='helv',fontsize=7,color=(.33,.42,.47))
        page.draw_line((46,pagebox.height-34),(pagebox.width-46,pagebox.height-34),color=(.75,.81,.84),width=.5)
        page.insert_text((46,pagebox.height-23),'Model-audited experiments; scope and limitations in report.',fontname='helv',fontsize=7,color=(.33,.42,.47))
        page.insert_text((pagebox.width-81,pagebox.height-23),f'{i+1} / {len(doc)}',fontname='helv',fontsize=7,color=(.33,.42,.47))
    pdf=OUT/'Social_Inference_V82_Results_20261204.pdf'
    doc.set_metadata({'title':'社交媒体特征推断：V8.2 恢复执行与完整结果','author':'社交媒体特征推断项目','subject':'Versioned dataset, frozen evaluation, ordinary-profile comparison and limitations','keywords':'social media; profile inference; acquaintance; evidence; evaluation'})
    doc.save(pdf,garbage=4,deflate=True)
    checks=[]
    for i,page in enumerate(doc):
        page.get_pixmap(matrix=fitz.Matrix(1.3,1.3)).save(TMP/f'report_mupdf_{i+1:02}.png')
        outside=[]
        for block in page.get_text('dict')['blocks']:
            if 'lines' not in block:continue
            for line in block['lines']:
                for span in line['spans']:
                    x0,y0,x1,y1=span['bbox']
                    if x0<30 or y0<10 or x1>pagebox.width-28 or y1>pagebox.height-10:outside.append({'text':span['text'],'bbox':span['bbox']})
        checks.append({'page':i+1,'text_characters':len(page.get_text()),'out_of_page_margin_spans':outside})
    result={'pdf':str(pdf),'pages':len(doc),'bytes':pdf.stat().st_size,'sha256':hashlib.sha256(pdf.read_bytes()).hexdigest(),'font_cff_retain_gids':True,'page_checks':checks,'heading_positions':positions,'scope':'Mechanical geometry/text extraction checks only; render inspection required separately.'}
    (OUT/'PDF_RENDER_VALIDATION_V82.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ['pdf','pages','bytes','sha256']}))
    print(json.dumps({'pages_with_margin_flags':[c['page'] for c in checks if c['out_of_page_margin_spans']],'blank_text_pages':[c['page'] for c in checks if c['text_characters']<100]}))

if __name__=='__main__':main()
