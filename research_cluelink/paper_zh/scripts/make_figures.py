"""Create the paper's original vector schematics; no empirical plots or data."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import fitz
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.font_manager import FontProperties

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures"
OUT.mkdir(exist_ok=True)
CANDIDATES = [Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")]
font = next((p for p in CANDIDATES if p.exists()), None)
FP = FontProperties(fname=str(font)) if font else FontProperties(family="Noto Sans CJK SC")
plt.rcParams.update({"pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "path", "savefig.facecolor": "white"})
INK, BLUE, GREEN, MUTED = "#223444", "#286287", "#277267", "#5a6771"

def text(ax, x, y, s, size=8.4, color=INK, **kwargs):
    ax.text(x, y, s, fontproperties=FP, fontsize=size, color=color, **kwargs)

def panel(width, height):
    fig, ax = plt.subplots(figsize=(width, height))
    fig.subplots_adjust(left=.006, right=.994, bottom=.012, top=.988)
    ax.set_xlim(0, width); ax.set_ylim(0, height); ax.axis("off")
    return fig, ax

def box(ax, x, y, w, h, heading, body="", green=False):
    color = GREEN if green else BLUE
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0.025,rounding_size=0.04",
                               linewidth=.85,edgecolor=color,
                               facecolor="#eef6f3" if green else "#f0f5f8"))
    text(ax,x+w/2,y+h-.12,heading,8.5,color,ha="center",va="top")
    if body:
        text(ax,x+w/2,y+h-.35,body,7.7,ha="center",va="top",linespacing=1.32)

def arrow(ax, start, end, color=BLUE, dashed=False):
    ax.add_patch(FancyArrowPatch(start,end,arrowstyle="-|>",mutation_scale=9,
                                linewidth=.9,linestyle="--" if dashed else "-",color=color))

def save_vector(fig, name):
    # The installed CJK TTC uses CFF outlines. Matplotlib's Type42 embedding can
    # produce missing glyphs from this font, so preserve every label as a vector
    # outline in SVG and convert the vector document directly to PDF.
    svg = OUT / (name + ".svg")
    fig.savefig(svg)
    doc = fitz.open(svg)
    (OUT / (name + ".pdf")).write_bytes(doc.convert_to_pdf())
    doc.close()
    fig.savefig(OUT / (name + ".png"), dpi=180)
    plt.close(fig)

fig,ax=panel(6.7,3.42)
text(ax,.03,3.36,"面向共同经历与沟通目的构造公开文字",9.1,BLUE,va="top")
box(ax,.05,2.31,1.31,.70,"人生经历与真值","人物 · 事件 · 日期")
box(ax,1.66,2.31,1.31,.70,"知情与披露许可","谁能说什么")
box(ax,3.27,2.31,1.31,.70,"沟通目的与线程","原始帖子与回复")
box(ax,4.96,2.31,1.63,.70,"公开档案","保留全部实际文字",True)
for left,right in [(1.39,1.63),(3.0,3.24),(4.61,4.93)]:
    arrow(ax,(left,2.66),(right,2.66))
text(ax,4.0,2.08,"私有经历不进入推断输入",7.6,MUTED,ha="center")
box(ax,.16,1.18,2.04,.68,"一致性审核","对照经历、许可与时间")
box(ax,2.51,1.18,2.04,.68,"公开支持审核","只看该目标的精确 S2",True)
box(ax,4.91,1.13,1.69,.79,"嵌套观察范围","S0 ⊆ S1 ⊆ S2\n全部既定评论者",True)
arrow(ax,(1.0,2.27),(1.18,1.89),BLUE,True)
arrow(ax,(3.76,2.27),(1.9,1.89),BLUE,True)
arrow(ax,(5.76,2.27),(5.76,1.95),GREEN)
arrow(ax,(4.88,1.52),(4.58,1.52),GREEN)
ax.plot([1.18,1.18,3.53,3.53],[1.15,.98,.98,1.15],color=MUTED,lw=.8)
box(ax,.13,.18,2.10,.57,"发现具体矛盾","只修相关文字并重审")
box(ax,2.61,.18,1.79,.57,"审核完成后冻结","固定文字与目标",True)
box(ax,4.85,.18,1.75,.57,"独立读者与评分","保留首次真实输出",True)
arrow(ax,(2.35,.98),(1.18,.78),BLUE)
arrow(ax,(2.35,.98),(3.50,.78),GREEN)
arrow(ax,(4.43,.46),(4.82,.46),GREEN)
ax.plot([.10,.035,.035,3.90],[.47,.47,3.12,3.12],color=BLUE,lw=.7,ls="--")
arrow(ax,(3.90,3.12),(3.90,3.04),BLUE,True)
save_vector(fig,"construction")

fig,ax=panel(6.7,2.76)
text(ax,.03,2.71,"（a）SocialClue：归纳线索种类，用于描述和分析",9.1,BLUE,va="top")
box(ax,.08,1.77,1.72,.56,"开发集线索报告","保留所有推断结果")
box(ax,2.14,1.77,2.12,.56,"类别定义逐步归纳","保留 · 新增 · 细化 · 合并")
box(ax,4.61,1.77,2.00,.56,"冻结类别与统计","测试集保留未分类项")
arrow(ax,(1.83,2.05),(2.10,2.05));arrow(ax,(4.29,2.05),(4.57,2.05))
text(ax,.12,1.49,"类别表不是推断器必须遵循的菜单。",8.1,MUTED)
ax.plot([.05,6.64],[1.36,1.36],color="#d3dde3",lw=.8)
text(ax,.03,1.26,"（b）ClueLink：将候选线索与完整原文共同用于判断",9.1,GREEN,va="top")
box(ax,.08,.45,1.17,.55,"完整 S2 原文","同一观察边界",True)
box(ax,1.58,.45,1.23,.55,"开放提取","可核对的候选",True)
box(ax,3.15,.45,1.45,.55,"来源与适用性","人物 · 时间 · 状态",True)
box(ax,4.94,.45,1.65,.55,"分析与作答","七字段或弃答",True)
for left,right in [(1.28,1.55),(2.84,3.12),(4.63,4.91)]:
    arrow(ax,(left,.72),(right,.72),GREEN)
ax.plot([.66,.66,5.76,5.76],[.41,.18,.18,.39],color=GREEN,lw=.9)
arrow(ax,(5.76,.30),(5.76,.42),GREEN)
text(ax,3.2,.15,"完整原文同时送入第二阶段",7.8,GREEN,ha="center",va="center",
     bbox={"facecolor":"white","edgecolor":"none","pad":1.2})
save_vector(fig,"framework")
print("Created two original Chinese vector schematics.")
