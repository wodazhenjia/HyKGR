# -*- coding: utf-8 -*-
"""4.3 节补充实验：路径价值分类器的概率校准与标注量学习曲线。

运行（在仓库根目录）：
    python src/calibration/path_score_calibration.py

依赖：numpy, matplotlib；直接复用 src/ai-kg-search 的图、问答、特征与分类器。
输出：
    src/calibration/results/path_score_calibration.json
    src/calibration/results/path_score_calibration.png
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
AI_SRC = os.path.join(REPO, "src", "ai-kg-search", "src")
sys.path.insert(0, AI_SRC)

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

import run as R
from core import LogisticRegression, auc_score


def ece(y: np.ndarray, p: np.ndarray, bins: int = 10) -> float:
    edges = np.linspace(0.0, 1.0, bins + 1)
    out = 0.0
    for i in range(bins):
        m = (p >= edges[i]) & (p < edges[i + 1] if i < bins - 1 else p <= 1.0)
        if m.sum() == 0:
            continue
        out += m.mean() * abs(float(p[m].mean()) - float(y[m].mean()))
    return float(out)


def brier(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean((p - y) ** 2))


def fit_platt(p: np.ndarray, y: np.ndarray):
    """在少量带标签样本上拟合 p' = sigmoid(a * logit(p) + b)。"""
    p = np.clip(p, 1e-6, 1 - 1e-6)
    z = np.log(p / (1 - p))
    a, b = 1.0, 0.0
    for _ in range(60):
        q = 1.0 / (1.0 + np.exp(-(a * z + b)))
        w = q * (1 - q) + 1e-9
        g1 = float(np.sum((q - y) * z))
        g2 = float(np.sum(q - y))
        h11 = float(np.sum(w * z * z))
        h12 = float(np.sum(w * z))
        h22 = float(np.sum(w))
        det = h11 * h22 - h12 * h12 + 1e-12
        da = (g1 * h22 - g2 * h12) / det
        db = (g2 * h11 - g1 * h12) / det
        a -= da
        b -= db
        if abs(da) + abs(db) < 1e-8:
            break
    return float(a), float(b)


def apply_platt(p: np.ndarray, a: float, b: float) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    z = np.log(p / (1 - p))
    return 1.0 / (1.0 + np.exp(-(a * z + b)))


def main() -> None:
    g, emb, parts = R.load_all()
    X, y, _ = R.collect_traces(g, emb, parts["train"], None, max_q=260, budget=500)
    Xv, yv, _ = R.collect_traces(g, emb, parts["val"], None, max_q=120, budget=400)

    # 与报告三一致的训练方式：负例按 3 倍下采样
    rng = np.random.default_rng(0)
    pos = np.where(y > 0.5)[0]
    neg = np.where(y <= 0.5)[0]
    n_neg = min(len(neg), max(len(pos) * 3, 2000))
    keep = np.concatenate([pos, rng.choice(neg, n_neg, replace=False)])
    model = LogisticRegression(lr=0.5, epochs=400, l2=2e-3).fit(X[keep], y[keep])
    p = model.predict_proba(Xv)

    result = {
        "config": {
            "train_traces": int(len(y)),
            "train_pos": int(y.sum()),
            "val_traces": int(len(yv)),
            "val_pos": int(yv.sum()),
            "auc": float(auc_score(yv, p)),
            "raw_ece": ece(yv, p),
            "raw_brier": brier(yv, p),
        },
        "platt": {},
        "small_sample_auc": {},
    }

    # Platt 校准：不同校准样本量，20 次随机划分
    n = len(yv)
    for ncal in (50, 100, 200, 500):
        eces, briers = [], []
        for seed in range(20):
            r = np.random.default_rng(seed + 1000)
            idx = r.choice(n, ncal, replace=False)
            mask = np.ones(n, dtype=bool)
            mask[idx] = False
            a, b = fit_platt(p[idx], yv[idx])
            pc = apply_platt(p, a, b)
            eces.append(ece(yv[mask], pc[mask]))
            briers.append(brier(yv[mask], pc[mask]))
        result["platt"][str(ncal)] = {
            "ece_mean": float(np.mean(eces)),
            "ece_std": float(np.std(eces)),
            "brier_mean": float(np.mean(briers)),
        }

    # 小样本学习曲线：按正例状态数取子集，10 个种子
    for npos in (20, 50, 100, 200, 400, 800, 1100):
        aucs = []
        for seed in range(10):
            r = np.random.default_rng(seed)
            n_use = min(npos, len(pos))
            ps = r.choice(pos, n_use, replace=False)
            ns = r.choice(neg, min(len(neg), max(n_use * 3, 200)), replace=False)
            idx = np.concatenate([ps, ns])
            m = LogisticRegression(lr=0.5, epochs=250, l2=2e-3).fit(X[idx], y[idx])
            aucs.append(float(auc_score(yv, m.predict_proba(Xv))))
        result["small_sample_auc"][str(npos)] = {
            "auc_mean": float(np.mean(aucs)),
            "auc_std": float(np.std(aucs)),
        }

    out_dir = os.path.join(HERE, "results")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "path_score_calibration.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    # 图：一次 200 样本划分的可靠性曲线 + 不同校准样本量的 ECE
    ncal = 200
    r = np.random.default_rng(2000)
    idx = r.choice(n, ncal, replace=False)
    mask = np.ones(n, dtype=bool)
    mask[idx] = False
    a, b = fit_platt(p[idx], yv[idx])
    pc = apply_platt(p, a, b)

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.3), dpi=300)
    ax = axes[0]
    for pp, label, color in ((p[mask], "未校准", "#b8862e"), (pc[mask], "Platt 校准（200 样本）", "#4a78a8")):
        edges = np.linspace(0, 1, 9)
        xs, ys = [], []
        for i in range(8):
            m = (pp >= edges[i]) & (pp < edges[i + 1] if i < 7 else pp <= 1.0)
            if m.sum() > 0:
                xs.append(float(pp[m].mean()))
                ys.append(float(yv[mask][m].mean()))
        ax.plot(xs, ys, marker="o", linewidth=1.6,
                label=f"{label}  ECE={ece(yv[mask], pp):.3f}", color=color)
    ax.plot([0, 1], [0, 1], "--", color="#999999", linewidth=1)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("预测置信度")
    ax.set_ylabel("实际准确率")
    ax.set_title("(a) 可靠性曲线（8 个等宽分箱）", fontsize=11)
    ax.legend(fontsize=7.5, loc="upper left")
    ax.grid(alpha=0.25)

    ax = axes[1]
    ns = [50, 100, 200, 500]
    eces = [result["platt"][str(x)]["ece_mean"] for x in ns]
    ax.axhline(result["config"]["raw_ece"], color="#b8862e", linestyle="--", linewidth=1.2, label="未校准 ECE")
    ax.plot(range(len(ns)), eces, marker="o", color="#4a78a8", linewidth=1.6, label="Platt 校准（20 次随机划分均值）")
    ax.set_xticks(range(len(ns)))
    ax.set_xticklabels([str(x) for x in ns])
    ax.set_xlabel("校准样本数")
    ax.set_ylabel("ECE")
    ax.set_ylim(0, 0.20)
    ax.set_title("(b) 小样本校准的 ECE", fontsize=11)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25, axis="y")
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "path_score_calibration.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)

    print(json.dumps(result["config"], ensure_ascii=False, indent=2))
    print("platt:", json.dumps(result["platt"], ensure_ascii=False, indent=2))
    print("saved", os.path.join(out_dir, "path_score_calibration.json"))


if __name__ == "__main__":
    main()
