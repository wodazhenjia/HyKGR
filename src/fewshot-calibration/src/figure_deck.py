"""Re-render the deck-facing figures at projection font sizes (same data as the report)."""
from __future__ import annotations

import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLES = os.path.join(ROOT, "results", "tables")
LOGS = os.path.join(ROOT, "results", "logs")
OUT = os.path.join(ROOT, "results", "figures_deck")
os.makedirs(OUT, exist_ok=True)

plt.rcParams.update({
    "font.family": "Microsoft YaHei",
    "axes.unicode_minus": False,
    "font.size": 20,
    "axes.titlesize": 24,
    "axes.labelsize": 20,
    "xtick.labelsize": 20,
    "ytick.labelsize": 18,
    "axes.edgecolor": "#14181C",
    "axes.labelcolor": "#23282D",
    "text.color": "#23282D",
    "xtick.color": "#23282D",
    "ytick.color": "#23282D",
})

C = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#56B4E9"]
TEAL, BRICK, INK = "#0E6E6E", "#B4341F", "#14181C"


def rd(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def fig1():
    s = rd(os.path.join(TABLES, "summary.json"))
    t1 = {r[0]: r for r in s["T1"]}

    def get(pref):
        for k, v in t1.items():
            if k.startswith(pref):
                return v
        raise KeyError(pref)

    names = ["B0\n普通ResNet", "B0'\n+ridge", "B1\nProtoNet", "MAML", "FCPN\n(本方案)"]
    rows = [get("B0 "), get("B0'"), get("B1"), get("MAML"), get("FCPN")]
    vals = [float(r[2]) for r in rows]
    los = [float(r[3].strip("[]").split(",")[0]) for r in rows]
    his = [float(r[3].strip("[]").split(",")[1]) for r in rows]
    err = [[v - l for v, l in zip(vals, los)], [h - v for v, h in zip(vals, his)]]

    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    ax.bar(np.arange(5), vals, yerr=err, capsize=6, color=C, width=0.62)
    for i, v in enumerate(vals):
        ax.text(i, v + 1.4, f"{v:.1f}", ha="center", fontsize=22, fontweight="bold", color=INK)
    ax.set_xticks(np.arange(5), names, fontsize=18)
    ax.set_ylabel("5-shot 准确率 (%)")
    ax.set_ylim(0, 60)
    ax.grid(axis="y", alpha=0.25)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "F1_main.png"), dpi=200)
    plt.close(fig)


def fig2():
    e5 = rd(os.path.join(TABLES, "e5_calibration.json"))["rows"]
    chain = ["B1_protonet", "R2_support_bn", "R3_diag_whiten", "R4_fmc_full",
             "R5_fmc_learned", "R6_proto_pau", "R8_fcpn_full"]
    labels = ["ProtoNet", "+BN", "+对角\n白化", "+合并\n协方差", "+学习\n仿射", "+PAU", "FCPN"]
    vals = [e5[k]["5shot"]["acc"] for k in chain]

    fig, ax = plt.subplots(figsize=(9.0, 4.3))
    ax.plot(range(len(vals)), vals, "-o", color=INK, markersize=9, linewidth=2.4)
    for i, v in enumerate(vals):
        ax.annotate(f"{v:.1f}", (i, v), textcoords="offset points", xytext=(0, 14),
                    ha="center", fontsize=19, color=INK)
    ax.axhline(vals[0], color="#5A6067", linestyle=(0, (4, 4)), linewidth=1.4)
    ax.set_xticks(range(len(labels)), labels, fontsize=17)
    ax.set_ylabel("5-shot 准确率 (%)")
    ax.set_ylim(min(vals) - 1.2, max(vals) + 1.6)
    ax.grid(axis="y", alpha=0.25)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "F2_ablation.png"), dpi=200)
    plt.close(fig)


def fig5():
    cu = rd(os.path.join(LOGS, "curve_seed0.json"))["curve"]
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.4))
    axes[0].plot(cu["episode"], cu["loss"], color=TEAL, linewidth=2)
    axes[0].set_xlabel("episode")
    axes[0].set_ylabel("训练损失")
    axes[0].grid(alpha=0.25)
    pr = cu["probe"]
    axes[1].plot([p["episode"] for p in pr], [p["val_acc"] * 100 for p in pr], "-o",
                 color=BRICK, markersize=8, linewidth=2)
    axes[1].set_xlabel("episode")
    axes[1].set_ylabel("验证集 5-shot (%)")
    axes[1].grid(alpha=0.25)
    for ax in axes:
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "F5_curves.png"), dpi=200)
    plt.close(fig)


def fig6():
    e7 = rd(os.path.join(TABLES, "e7_edge.json"))
    pts = [("FP32", e7["latency_ms_1thread"]["fp32"]["p50"], e7["accuracy"]["fp32"]["acc"], e7["size_mb"]["fp32"]),
           ("INT8 静态", e7["latency_ms_1thread"]["int8_static"]["p50"], e7["accuracy"]["int8_static"]["acc"],
            e7["size_mb"]["int8_static"]),
           ("INT8 动态", e7["latency_ms_1thread"]["int8_dynamic"]["p50"], e7["accuracy"]["int8_static"]["acc"],
            e7["size_mb"]["int8_dynamic"])]
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    for i, (name, lat, acc, size) in enumerate(pts):
        ax.scatter(lat, acc, s=420, color=[C[0], TEAL, BRICK][i], zorder=3)
        ax.annotate(f"{name}\n{lat:.1f} ms · {acc:.1f}% · {size:.1f} MB", (lat, acc),
                    textcoords="offset points", xytext=(16, -10), fontsize=15, color=INK)
    ax.set_xscale("log")
    ax.set_xlim(2, 500)
    ax.set_ylim(40, 48)
    ax.set_xlabel("单张延迟 p50 (ms，单线程，log)")
    ax.set_ylabel("5-shot 准确率 (%)")
    ax.grid(alpha=0.25)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "F6_edge.png"), dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    fig1()
    fig2()
    fig5()
    fig6()
    print("deck figures written to", OUT)
