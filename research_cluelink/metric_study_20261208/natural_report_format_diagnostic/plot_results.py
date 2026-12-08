"""Plot published aggregates only; no raw forecasts, truth or model calls."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np

HERE = Path(__file__).resolve().parent
d = json.loads((HERE / "DIAGNOSTIC_TEST.json").read_text())
a = d["all_planned"]
font = font_manager.FontProperties(fname="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
plt.rcParams.update({"font.family": font.get_name(), "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.unicode_minus": False, "svg.fonttype": "path"})
fig, axes = plt.subplots(1, 3, figsize=(13.8, 4.8))
labels = ["两个边际", "加同义／互补", "加交集"]
modes = ["M", "MD", "MJ"]
intervals = [a["paired_intervals"]["0.0"][mode] for mode in modes]
colors = {"point": "#237A8B", "finite": "#8DC1CB", "unbounded": "#CFD4DC",
          "positive": "#237A8B", "negative": "#BA5D49", "zero": "#CFD4DC"}
x = np.arange(3)
point = np.array([v["finite_interval_n"] if v["all_planned_mean_width_bits"] == 0 else 0 for v in intervals])
finite = np.array([v["finite_interval_n"] for v in intervals]) - point
unbounded = np.array([v["infinite_endpoint_n"] for v in intervals])
bottom = np.zeros(3)
for values, label, color in [(point, "点识别", colors["point"]),
                              (finite, "有限非零宽度", colors["finite"]),
                              (unbounded, "无穷端点", colors["unbounded"])]:
    axes[0].bar(x, values, bottom=bottom, width=.58, color=color, label=label)
    for i, value in enumerate(values):
        if value: axes[0].text(i, bottom[i]+value/2, str(value), ha="center", va="center")
    bottom += values
axes[0].set_title("A　事件报告能确定多少？", loc="left", fontweight="bold")
axes[0].set_ylabel("测试案例数（共32）")
axes[0].set_xticks(x, labels)
axes[0].legend(frameon=False, loc="upper left", bbox_to_anchor=(0, -.17), fontsize=9)

bottom = np.zeros(3)
for key, label, color in [("identified_positive_n", "严格正增益", colors["positive"]),
                           ("identified_negative_n", "严格负增益", colors["negative"]),
                           ("contains_zero_n", "分数集合包含0", colors["zero"])]:
    values = np.array([v[key] for v in intervals])
    axes[1].bar(x, values, bottom=bottom, width=.58, color=color, label=label)
    for i, value in enumerate(values):
        if value: axes[1].text(i, bottom[i]+value/2, str(value), ha="center", va="center")
    bottom += values
axes[1].set_title("B　增益符号是否可确定？", loc="left", fontweight="bold")
axes[1].set_xticks(x, labels)
axes[1].legend(frameon=False, loc="upper left", bbox_to_anchor=(0, -.17), fontsize=9)

matched = np.array([a["independent_report_comparison"][v]["J_satisfies_E"]["0.0"]["ALL"]["exact_contained_n"]
                    for v in ("self", "full")])
denom = np.array([a["independent_report_comparison"][v]["comparable"] for v in ("self", "full")])
xx = np.arange(2)
axes[2].bar(xx, matched, width=.5, color=colors["point"], label="独立J满足E约束")
axes[2].bar(xx, denom-matched, bottom=matched, width=.5, color=colors["negative"], label="不满足精确约束")
for i in range(2):
    axes[2].text(i, matched[i]/2, str(matched[i]), ha="center", va="center")
    if denom[i] > matched[i]:
        axes[2].text(i, (denom[i]+matched[i])/2, str(denom[i]-matched[i]), ha="center", va="center")
axes[2].set_title("C　独立报告是否相容？", loc="left", fontweight="bold")
axes[2].set_xticks(xx, ["本人材料", "完整材料"])
axes[2].legend(frameon=False, loc="upper left", bbox_to_anchor=(0, -.17), fontsize=9)
for ax in axes:
    ax.set_ylim(0, 34)
    ax.set_yticks([0, 8, 16, 24, 32])
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#E8EBEF", linewidth=.7)
fig.suptitle("自然事件概率报告：不完整识别与跨报告差异", x=.06, ha="left", fontsize=15, fontweight="bold")
fig.text(.06, .015, "事后回执格式兼容诊断；原概率不改、无新读者。E为逐事件报告，J为另一读者的联合向量。\n"
         "32个有限情境、两个最高层测试批次；不是人口置信区间或真实泄露的校准证明。", fontsize=9, color="#4C5563")
fig.subplots_adjust(left=.06, right=.985, top=.83, bottom=.30, wspace=.30)
out = HERE / "figures"
out.mkdir(exist_ok=True)
for ext in ("png", "pdf", "svg"):
    fig.savefig(out / f"natural_probability_reports.{ext}", dpi=180, facecolor="white")
plt.close(fig)
print("Saved aggregate-only PNG/PDF/SVG; no raw observations used")
