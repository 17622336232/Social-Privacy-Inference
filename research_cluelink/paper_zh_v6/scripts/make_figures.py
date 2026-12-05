"""Original scientific schematics; shapes depict protocol, not measured effects."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.font_manager import FontProperties
import fitz
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'figures';OUT.mkdir(exist_ok=True)
FP=FontProperties(fname='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
plt.rcParams.update({'pdf.fonttype':42,'svg.fonttype':'path','savefig.facecolor':'white'})
INK='#263746';BLUE='#275f80';GREEN='#286b5e';GRAY='#65727a'
def txt(ax,x,y,s,size=8,color=INK,**kw):ax.text(x,y,s,fontproperties=FP,fontsize=size,color=color,**kw)
def canvas(w,h):
 f,a=plt.subplots(figsize=(w,h));f.subplots_adjust(left=.01,right=.99,bottom=.015,top=.985);a.set_xlim(0,w);a.set_ylim(0,h);a.axis('off');return f,a
def box(a,x,y,w,h,title,body='',green=False):
 col=GREEN if green else BLUE;a.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=.025,rounding_size=.04',edgecolor=col,facecolor='#eef6f2' if green else '#f0f5f8',linewidth=.85))
 txt(a,x+w/2,y+h-.11,title,8.6,col,ha='center',va='top')
 if body:txt(a,x+w/2,y+h-.34,body,7.8,ha='center',va='top',linespacing=1.38)
def arrow(a,start,end,color=BLUE,dashed=False):a.add_patch(FancyArrowPatch(start,end,arrowstyle='-|>',mutation_scale=9,lw=.9,color=color,linestyle='--' if dashed else '-'))
def save(f,name):
 svg=OUT/(name+'.svg');f.savefig(svg);doc=fitz.open(svg);(OUT/(name+'.pdf')).write_bytes(doc.convert_to_pdf());doc.close();f.savefig(OUT/(name+'.png'),dpi=180);plt.close(f)
f,a=canvas(6.7,3.3)
box(a,.08,2.45,1.87,.65,'私有世界与属性定义','人物经历 · 有效时间 · 真值')
box(a,2.39,2.45,1.87,.65,'逐条披露与沟通安排','知情者 · 许可事实 · 交流目的')
box(a,4.69,2.45,1.87,.65,'独立文字作者','只写许可内容，保留日常交流',True)
arrow(a,(1.98,2.78),(2.35,2.78));arrow(a,(4.29,2.78),(4.65,2.78))
box(a,.08,1.31,1.87,.68,'私有一致性审核','公开表达是否违背生活史\n是否越过披露许可')
box(a,2.39,1.31,1.87,.68,'精确可见范围 S0/S1/S2','按固定范围纳入全部评论者\n人物关系不用于前置筛选',True)
box(a,4.69,1.31,1.87,.68,'独立公开支持审核','最细可答值 · 必要来源\n历史 / 歧义 / 信息不足',True)
arrow(a,(5.62,2.41),(3.65,2.05),GREEN);arrow(a,(4.3,1.66),(4.65,1.66),GREEN)
arrow(a,(2.35,1.66),(1.99,1.66),BLUE);arrow(a,(1.0,2.4),(1.0,2.05),BLUE,True)
box(a,.32,.19,2.75,.67,'缺陷修复与首稿保留','预测前修复可核查矛盾；重新审核')
box(a,3.57,.19,2.75,.67,'冻结后方法实验','固定全体问题与强对照；检验实际难度',True)
arrow(a,(1.0,1.27),(1.0,.9));arrow(a,(5.61,1.27),(5.61,.9),GREEN)
arrow(a,(3.1,.52),(3.53,.52),GREEN)
txt(a,3.33,1.07,'真值、公开支持与模型表现分别记录',8,GRAY,ha='center')
save(f,'construction')
f,a=canvas(6.7,3.25)
txt(a,.08,3.18,'SocialClue：从实际报告归纳关系与适用边界',9.1,BLUE,va='top')
box(a,.08,2.2,1.85,.65,'真实输出与引文','成功 / 错误 / 部分 / 未决')
box(a,2.41,2.2,1.85,.65,'开放概念与动态记忆','新增 · 修订 · 版本保留')
box(a,4.73,2.2,1.85,.65,'独立资格复核与冻结','关系 / 适用条件 / 暂定项',True)
arrow(a,(1.96,2.53),(2.37,2.53));arrow(a,(4.29,2.53),(4.69,2.53))
a.plot([.06,6.62],[1.96,1.96],color='#d3dde3',lw=.8)
txt(a,.08,1.82,'ClueLink-v2：同一完整原文上的两阶段条件核对',9.1,GREEN,va='top')
box(a,.12,.7,1.65,.75,'完整公开材料','固定目标、时点和字段\n所有方法保持相同',True)
box(a,2.32,.7,1.75,.75,'阶段一：候选与条件','来源 / 对象 / 连接前提\n事实粒度与时间范围分开',True)
box(a,4.65,.7,1.88,.75,'阶段二：核查与作答','原文优先，可纠正候选\n保留词表外充分证据',True)
arrow(a,(1.81,1.08),(2.28,1.08),GREEN);arrow(a,(4.11,1.08),(4.61,1.08),GREEN)
arrow(a,(5.65,2.16),(5.65,1.5),GREEN,True)
a.plot([5.4,5.4,3.2],[2.16,1.64,1.64],color=GREEN,lw=.8,ls='--');arrow(a,(3.2,1.64),(3.2,1.49),GREEN,True)
a.plot([.95,.95,5.6,5.6],[.66,.32,.32,.63],color=GREEN,lw=.9);arrow(a,(5.6,.52),(5.6,.67),GREEN)
txt(a,3.35,.29,'完整原文同时进入第二阶段；候选与类别标签不是真值',7.7,GREEN,ha='center',va='center',bbox={'facecolor':'white','edgecolor':'none','pad':1})
save(f,'framework')
print('created two original vector protocol figures')
