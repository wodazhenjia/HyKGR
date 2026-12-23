"""图表绘制：统一风格、中文字体与输出路径。

所有图都会被 :mod:`experiments.suite` 保存到 ``results/figures/``，
并被 Word 报告与答辩 PPT 直接引用。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
FIG = ROOT / "results" / "figures"
TAB = ROOT / "results" / "tables"
FIG.mkdir(parents=True, exist_ok=True)
TAB.mkdir(parents=True, exist_ok=True)

#: 统一配色（与 PPT 主题一致）
PALETTE = ["#2E5C8A", "#C0504D", "#4F81BD", "#9BBB59", "#8064A2", "#F79646", "#4BACC6", "#7F7F7F"]

_CJK_FONTS = ["Microsoft YaHei", "Noto Sans SC", "SimHei", "DengXian", "SimSun"]


def setup_style() -> None:
    plt.rcParams.update(
        {
            "font.sans-serif": _CJK_FONTS,
            "font.family": "sans-serif",
            "axes.unicode_minus": False,
            "figure.dpi": 150,
            "savefig.dpi": 200,
            "savefig.bbox": "tight",
            "axes.grid": True,
            "grid.alpha": 0.25,
            "grid.linestyle": ":",
            "axes.edgecolor": "#444444",
            "axes.labelcolor": "#222222",
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
            "font.size": 10,
            "legend.frameon": False,
            "figure.facecolor": "white",
        }
    )


setup_style()


def _save(fig, name: str) -> Path:
    path = FIG / name
    fig.savefig(path)
    plt.close(fig)
    return path


# --------------------------------------------------------------------------------------
# 通用绘图
# --------------------------------------------------------------------------------------
def line(
    x: Sequence,
    series: Dict[str, Sequence],
    xlabel: str,
    ylabel: str,
    title: str,
    name: str,
    logy: bool = False,
    markers: Sequence[str] = ("o", "s", "^", "D", "v", "P", "*", "X"),
) -> Path:
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    for i, (label, ys) in enumerate(series.items()):
        ax.plot(x, ys, marker=markers[i % len(markers)], label=label,
                color=PALETTE[i % len(PALETTE)], linewidth=1.8, markersize=5)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    if logy:
        ax.set_yscale("log")
    ax.legend(fontsize=8, ncol=2)
    return _save(fig, name)


def bar(
    categories: Sequence[str],
    series: Dict[str, Sequence[float]],
    ylabel: str,
    title: str,
    name: str,
    horizontal: bool = False,
    annotate: bool = True,
) -> Path:
    n = len(categories)
    k = len(series)
    fig, ax = plt.subplots(figsize=(max(6.0, 1.1 * n + 2.0), 4.0))
    idx = np.arange(n)
    width = 0.8 / max(k, 1)
    for i, (label, vals) in enumerate(series.items()):
        pos = idx - 0.4 + width * (i + 0.5) if not horizontal else idx
        if horizontal:
            bars = ax.barh(pos, vals, height=width, label=label, color=PALETTE[i % len(PALETTE)])
        else:
            bars = ax.bar(pos, vals, width=width, label=label, color=PALETTE[i % len(PALETTE)])
        if annotate and not horizontal:
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, b.get_height(), f"{v:.3g}",
                        ha="center", va="bottom", fontsize=7)
    if horizontal:
        ax.set_yticks(idx)
        ax.set_yticklabels(categories, fontsize=8)
    else:
        ax.set_xticks(idx)
        ax.set_xticklabels(categories, fontsize=8, rotation=0)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    if k > 1:
        ax.legend(fontsize=8)
    return _save(fig, name)


def grouped_bar(
    groups: Sequence[str],
    series: Dict[str, Sequence[float]],
    ylabel: str,
    title: str,
    name: str,
    ylim: Optional[tuple] = None,
) -> Path:
    """多组 × 多系列的柱状图（如消融实验）。"""
    n = len(groups)
    k = len(series)
    fig, ax = plt.subplots(figsize=(max(7.0, 1.35 * n + 2.0), 4.2))
    idx = np.arange(n)
    width = 0.8 / k
    for i, (label, vals) in enumerate(series.items()):
        pos = idx - 0.4 + width * (i + 0.5)
        bars = ax.bar(pos, vals, width=width, label=label, color=PALETTE[i % len(PALETTE)])
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, b.get_height(), f"{v:.3f}",
                    ha="center", va="bottom", fontsize=6.5, rotation=90)
    ax.set_xticks(idx)
    ax.set_xticklabels(groups, fontsize=8)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    if ylim:
        ax.set_ylim(*ylim)
    ax.legend(fontsize=8, ncol=min(k, 4))
    return _save(fig, name)


def heatmap(matrix: np.ndarray, xticks: Sequence[str], yticks: Sequence[str],
            title: str, name: str, cbar_label: str = "") -> Path:
    fig, ax = plt.subplots(figsize=(6.2, 4.4))
    im = ax.imshow(matrix, cmap="YlOrRd", aspect="auto")
    ax.set_xticks(np.arange(len(xticks)))
    ax.set_yticks(np.arange(len(yticks)))
    ax.set_xticklabels(xticks, fontsize=8, rotation=30, ha="right")
    ax.set_yticklabels(yticks, fontsize=8)
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            ax.text(j, i, f"{matrix[i, j]:.2f}", ha="center", va="center", fontsize=7,
                    color="white" if matrix[i, j] > matrix.max() * 0.6 else "#222222")
    ax.set_title(title)
    fig.colorbar(im, ax=ax, label=cbar_label)
    ax.grid(False)
    return _save(fig, name)


def box(data: Sequence[Sequence[float]], labels: Sequence[str], ylabel: str,
        title: str, name: str) -> Path:
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    bp = ax.boxplot(list(data), labels=list(labels), patch_artist=True, widths=0.55)
    for i, patch in enumerate(bp["boxes"]):
        patch.set_facecolor(PALETTE[i % len(PALETTE)])
        patch.set_alpha(0.65)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    return _save(fig, name)


def proof_tree(records, proof_cids, title: str, name: str) -> Path:
    """绘制归结证明树（按祖先链分层布局）。

    注意：必须显式设定坐标范围并关闭 ``bbox_inches='tight'``。
    否则当某层节点很多、或箭头指向轴外时，tight 布局会把画布撑到数亿像素，
    导致后续再被 python-pptx / PIL 读取时触发图片炸弹保护。
    """
    ids = list(proof_cids)
    depth = {cid: 0 for cid in ids}
    for cid in ids:
        rec = records[cid]
        for p in (rec.parent1, rec.parent2):
            if p is not None and p in depth:
                depth[cid] = max(depth[cid], depth[p] + 1)
    layers: Dict[int, List[int]] = {}
    for cid in ids:
        layers.setdefault(depth[cid], []).append(cid)

    max_layer = max(layers) if layers else 1
    max_width = max(len(v) for v in layers.values()) if layers else 1
    fig_w = min(16.0, max(7.5, 0.95 * max_width + 2.5))
    fig_h = min(12.0, 1.05 * (max_layer + 1) + 1.3)
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))

    pos = {}
    for d, cids in layers.items():
        for i, cid in enumerate(cids):
            x = i - (len(cids) - 1) / 2
            pos[cid] = (x * 1.9, -d * 1.0)
    for cid in ids:
        rec = records[cid]
        for p in (rec.parent1, rec.parent2):
            if p is not None and p in pos:
                ax.annotate("", xy=pos[cid], xytext=pos[p],
                            arrowprops=dict(arrowstyle="->", color="#777777", lw=1.0))
    for cid in ids:
        rec = records[cid]
        label = str(rec.clause)
        if len(label) > 30:
            label = label[:27] + "..."
        face = "#DCE9F5" if rec.source == "kb" else ("#F8E5E4" if rec.source == "goal" else "#E8F0DF")
        ax.text(pos[cid][0], pos[cid][1], label, ha="center", va="center", fontsize=7,
                bbox=dict(boxstyle="round,pad=0.3", facecolor=face, edgecolor="#557799", lw=0.8))

    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    ax.set_xlim(min(xs) - 2.6, max(xs) + 2.6)
    ax.set_ylim(min(ys) - 0.9, max(ys) + 0.9)
    ax.set_axis_off()
    ax.set_title(title)
    path = FIG / name
    fig.savefig(path, bbox_inches=None)
    plt.close(fig)
    return path


# --------------------------------------------------------------------------------------
# 表格落盘
# --------------------------------------------------------------------------------------
def save_csv(rows: List[Dict[str, object]], name: str) -> Path:
    import csv

    path = TAB / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return path
    keys: List[str] = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    return path


def save_json(obj, name: str) -> Path:
    path = TAB / name
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    return path
