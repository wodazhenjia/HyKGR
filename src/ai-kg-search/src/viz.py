# -*- coding: utf-8 -*-
"""P6：可视化。生成报告/PPT 所需全部图表（300dpi PNG + SVG）。

用法：python src/viz.py
"""
from __future__ import annotations

import collections
import heapq
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import rcParams

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config as C
import search as S
from core import Context, Graph, SimulatedLLM, load_or_train_transe

rcParams["font.family"] = ["Microsoft YaHei", "SimHei"]
rcParams["axes.unicode_minus"] = False
rcParams["figure.dpi"] = 120

COL = ["#2b6cb0", "#e07b39", "#2f855a", "#805ad5", "#c53030", "#4a5568", "#319795",
       "#b7791f", "#6b46c1", "#2c7a7b", "#9b2c2c", "#553c9a", "#285e61"]

NAME_CN = {
    "bfs": "BFS", "dfs_random": "随机 DFS", "astar_uniform": "A*（均匀权重）",
    "astar_hand": "A*（手工 h）", "astar_ga": "A* + GA-h", "astar_ga_llm": "A* + GA-h + LLM",
    "astar_full": "A* + GA-h + LLM + 分类器 + 规则（本文）", "mcts": "MCTS",
    "mcts_llm": "MCTS + LLM 先验", "mcts_full": "MCTS + 完整混合",
    "astar_ga_noanchor": "A* + GA-h（无锚点特征）",
    "astar_full_noanchor": "混合方法（无锚点特征）",
    "astar_llm_only": "A* 仅靠 LLM 引导（压力测试）",
}


def save(fig, name: str) -> None:
    for ext in ("png", "svg"):
        fig.savefig(os.path.join(C.FIGURES, f"{name}.{ext}"), bbox_inches="tight",
                    dpi=300 if ext == "png" else None)
    plt.close(fig)
    print(f"  -> figures/{name}.png")


def load(name):
    return C.load_json(os.path.join(C.RES, "tables", name + ".json"))


# --------------------------------------------------------------------------- #
def fig_kg(meta):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    nt = meta["node_types"]
    keys = sorted(nt, key=lambda k: -nt[k])
    axes[0].bar([f"{k}" for k in keys], [nt[k] for k in keys], color=COL[:len(keys)])
    axes[0].set_title(f"实体类型分布（共 {meta['n_nodes']} 个节点）", fontsize=12)
    axes[0].set_ylabel("节点数")
    for i, k in enumerate(keys):
        axes[0].text(i, nt[k] + 8, str(nt[k]), ha="center", fontsize=9)
    rel = meta["relations"]
    rk = sorted(rel, key=lambda k: rel[k])
    axes[1].barh(rk, [rel[k] for k in rk], color="#2b6cb0")
    axes[1].set_title(f"关系类型分布（共 {meta['n_edges']} 条三元组）", fontsize=12)
    axes[1].set_xlabel("三元组数")
    for i, k in enumerate(rk):
        axes[1].text(rel[k] + 20, i, str(rel[k]), va="center", fontsize=9)
    fig.tight_layout()
    save(fig, "fig1_kg_stats")


def fig_main(table):
    t = sorted(table, key=lambda r: -r["acc"])
    names = [NAME_CN.get(r["method"], r["method"]) for r in t]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2))
    acc = [r["acc"] * 100 for r in t]
    y = np.arange(len(t))
    axes[0].barh(y, acc, color=[COL[i % len(COL)] for i in range(len(t))])
    axes[0].set_yticks(y)
    axes[0].set_yticklabels(names, fontsize=8.5)
    axes[0].invert_yaxis()
    axes[0].set_xlim(0, 108)
    axes[0].set_xlabel("答案准确率 (%)")
    axes[0].set_title("准确率对比（test 集，178 题，统一 120 扩展预算）", fontsize=11)
    for i, r in enumerate(t):
        axes[0].text(acc[i] + 0.8, i, f"{acc[i]:.1f}", va="center", fontsize=8)
    ext = [r["expansions"] for r in t]
    axes[1].barh(y, ext, color=[COL[i % len(COL)] for i in range(len(t))])
    axes[1].set_yticks(y)
    axes[1].set_yticklabels(names, fontsize=8.5)
    axes[1].invert_yaxis()
    axes[1].set_xscale("log")
    axes[1].set_xlabel("平均扩展节点数（对数刻度）")
    axes[1].set_title("搜索代价对比", fontsize=11)
    for i, v in enumerate(ext):
        axes[1].text(v * 1.08, i, f"{v:.1f}", va="center", fontsize=8)
    fig.tight_layout()
    save(fig, "fig2_main_metrics")


def fig_budget(sweep):
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.3))
    for meth, color in (("bfs", COL[0]), ("astar_hand", COL[1]), ("astar_full", COL[2])):
        rows = [r for r in sweep if r["method"] == meth]
        xs = [r["budget"] for r in rows]
        axes[0].plot(xs, [r["acc"] * 100 for r in rows], "o-", color=color,
                     label=NAME_CN[meth])
        axes[1].plot(xs, [r["expansions"] for r in rows], "o-", color=color,
                     label=NAME_CN[meth])
    axes[0].set_xscale("log")
    axes[0].set_xlabel("搜索预算（扩展节点数上限）")
    axes[0].set_ylabel("准确率 (%)")
    axes[0].set_title("精度—预算曲线：低预算区间启发式的价值", fontsize=11)
    axes[0].grid(alpha=0.3)
    axes[0].legend(fontsize=9)
    axes[1].set_xscale("log")
    axes[1].set_yscale("log")
    axes[1].set_xlabel("搜索预算")
    axes[1].set_ylabel("实际扩展节点数")
    axes[1].set_title("预算放开后各方法的实际代价", fontsize=11)
    axes[1].grid(alpha=0.3)
    axes[1].legend(fontsize=9)
    fig.tight_layout()
    save(fig, "fig3_budget_sweep")


def fig_ga(hist):
    h = hist["history"]
    h2 = hist.get("history_llm", [])
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.2))
    xs = [r["gen"] for r in h]
    axes[0].plot(xs, [r["best"] for r in h], "-o", ms=3, color=COL[0], label="最优个体")
    axes[0].plot(xs, [r["mean"] for r in h], "--", color=COL[1], label="种群均值")
    if h2:
        axes[0].plot([r["gen"] for r in h2], [r["best"] for r in h2], "-s", ms=3,
                     color=COL[2], label="最优个体（含 LLM 特征）")
    axes[0].set_xlabel("代数")
    axes[0].set_ylabel("适应度")
    axes[0].set_title("GA 适应度演化", fontsize=11)
    axes[0].grid(alpha=0.3)
    axes[0].legend(fontsize=9)
    wn = ["偏置", "f1 类型", "f2 锚点", "f3 度", "f4 语义", "f5 分类器", "f6 LLM",
          "f7 深度", "f8 距离"]
    wh = hist["w_hand"]
    wg = hist["w_ga"]
    wl = hist.get("w_ga_llm", wg)
    x = np.arange(len(wn))
    axes[1].bar(x - 0.27, wh, 0.27, label="手工 h", color=COL[5])
    axes[1].bar(x, wg, 0.27, label="GA 优化", color=COL[0])
    axes[1].bar(x + 0.27, wl, 0.27, label="GA + LLM", color=COL[2])
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(wn, rotation=35, ha="right", fontsize=8.5)
    axes[1].axhline(0, color="#333", lw=0.8)
    axes[1].set_title("启发函数权重：手工 vs GA 优化", fontsize=11)
    axes[1].legend(fontsize=9)
    fig.tight_layout()
    save(fig, "fig4_ga_evolution")


def fig_halluc(abl):
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.2))
    for meth, color in (("astar_ga_llm", COL[0]), ("astar_llm_only", COL[1]),
                        ("mcts_llm", COL[2])):
        rows = sorted([r for r in abl if r["method"] == meth], key=lambda r: r["halluc"])
        if not rows:
            continue
        xs = [r["halluc"] * 100 for r in rows]
        axes[0].plot(xs, [r["acc"] * 100 for r in rows], "o-", color=color,
                     label=NAME_CN.get(meth, meth))
        axes[1].plot(xs, [r["expansions"] for r in rows], "o-", color=color,
                     label=NAME_CN.get(meth, meth))
    axes[0].set_xlabel("LLM 幻觉率 (%)")
    axes[0].set_ylabel("准确率 (%)")
    axes[0].set_title("幻觉对准确率的影响", fontsize=11)
    axes[0].grid(alpha=0.3)
    axes[0].legend(fontsize=9)
    axes[1].set_xlabel("LLM 幻觉率 (%)")
    axes[1].set_ylabel("平均扩展节点数")
    axes[1].set_yscale("log")
    axes[1].set_title("幻觉对搜索代价的影响", fontsize=11)
    axes[1].grid(alpha=0.3)
    axes[1].legend(fontsize=9)
    fig.tight_layout()
    save(fig, "fig5_hallucination")


def fig_hops(hop_table):
    methods = ["bfs", "astar_hand", "astar_ga", "astar_full", "mcts", "mcts_full"]
    hops = ["2", "3", "4"]
    fig, ax = plt.subplots(figsize=(9.5, 4.2))
    w = 0.13
    for i, m in enumerate(methods):
        vals = []
        for hp in hops:
            d = hop_table.get(m, {})
            vals.append(d.get(hp, {}).get("acc", 0) * 100)
        ax.bar(np.arange(3) + (i - 2.5) * w, vals, w, label=NAME_CN[m], color=COL[i])
    ax.set_xticks(np.arange(3))
    ax.set_xticklabels([f"{h} 跳" for h in hops])
    ax.set_ylabel("准确率 (%)")
    ax.set_ylim(0, 108)
    ax.set_title("按推理跳数分层的准确率", fontsize=11)
    ax.legend(fontsize=8, ncol=3)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    save(fig, "fig6_by_hops")


# --------------------------------------------------------------------------- #
# 搜索树可视化
# --------------------------------------------------------------------------- #
def record_bfs(ctx, budget=120):
    g = ctx.g
    nodes, edges = [(ctx.start, 0)], []
    m0 = ctx.bit.get(ctx.start, 0)
    frontier = [(ctx.start, 0, m0)]
    visited = {(ctx.start, m0, 0)}
    idx = {ctx.start: 0}
    nid = 1
    while frontier and nid < 140:
        nxt = []
        for node, depth, mask in frontier:
            for _r, u in g.adj[node]:
                if u in () or depth + 1 > ctx.L:
                    continue
                nm = mask | ctx.bit.get(u, 0)
                key = (u, nm, depth + 1)
                if key in visited:
                    continue
                visited.add(key)
                if u not in idx:
                    idx[u] = nid
                    nodes.append((u, depth + 1))
                    nid += 1
                edges.append((idx[node], idx[u]))
                nxt.append((u, depth + 1, nm))
                if S.is_goal(ctx, u, nm, depth + 1):
                    return nodes, edges, idx
        frontier = nxt
    return nodes, edges, idx


def record_astar(ctx, w, budget=120):
    g = ctx.g
    m0 = ctx.bit.get(ctx.start, 0)
    nodes, edges = [(ctx.start, 0)], []
    idx = {ctx.start: 0}
    nid = 1
    heap = [(0.0, 0, ctx.start, 0, m0)]
    best = {(ctx.start, m0, 0): 0}
    cnt = 0
    while heap and nid < 140:
        _f, _c, node, depth, mask = heapq.heappop(heap)
        if depth > best.get((node, mask, depth), 1 << 30):
            continue
        for _r, u in g.adj[node]:
            nm = mask | ctx.bit.get(u, 0)
            ng = depth + 1
            if ng >= best.get((u, nm, ng), 1 << 30):
                continue
            best[(u, nm, ng)] = ng
            if u not in idx:
                idx[u] = nid
                nodes.append((u, ng))
                nid += 1
            edges.append((idx[node], idx[u]))
            hv = S.h_value(ctx, u, ng, nm, w)
            heapq.heappush(heap, (ng + hv, cnt, u, ng, nm))
            cnt += 1
            if S.is_goal(ctx, u, nm, ng):
                return nodes, edges, idx
    return nodes, edges, idx


def draw_tree(ax, g, ctx, nodes, edges, idx, gold_path, title):
    by_depth = collections.defaultdict(list)
    for nid, (node, depth) in enumerate(nodes):
        by_depth[depth].append(nid)
    pos = {}
    for d, ids in by_depth.items():
        for k, nid in enumerate(ids):
            x = (k + 0.5) / max(1, len(ids))
            pos[nid] = (x, -d)
    gold_ids = {idx[n] for n in gold_path if n in idx}
    depth_of = {nid: depth for nid, (node, depth) in enumerate(nodes)}
    for a, b in edges:
        if a in pos and b in pos:
            x1, y1 = pos[a]
            x2, y2 = pos[b]
            on = (a in gold_ids and b in gold_ids and depth_of[b] == depth_of[a] + 1)
            ax.plot([x1, x2], [y1, y2], "-" if on else ":",
                    color="#e07b39" if on else "#cfcfcf",
                    lw=2.2 if on else 0.5, zorder=1)
    for nid, (node, depth) in enumerate(nodes):
        if nid not in pos:
            continue
        x, y = pos[nid]
        on = nid in gold_ids
        is_goal = node in ctx.answer_set and depth == ctx.L
        if on:
            color = "#e07b39"
        elif is_goal:
            color = "#2f855a"
        else:
            color = "#9fb6cf"
        ax.scatter([x], [y], s=150 if on else 26, color=color, zorder=3,
                   edgecolors="white", linewidths=0.6)
        if on:
            ax.annotate(g.names[node][:16], (x, y), xytext=(0, 10),
                        textcoords="offset points", fontsize=7.2, ha="center",
                        color="#7b341e",
                        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="#e07b39",
                                  lw=0.5, alpha=0.9))
    for d in range(ctx.L + 1):
        ax.text(-0.02, -d, f"第{d}跳", fontsize=7.5, ha="right", va="center", color="#666")
    ax.set_title(title, fontsize=10)
    ax.set_xlim(-0.12, 1.02)
    ax.set_ylim(-ctx.L - 0.6, 0.6)
    ax.axis("off")


def fig_tree(g, emb, parts, w_ga):
    qs = [q for q in parts["test"] if q["hops"] == 4]
    if not qs:
        qs = parts["test"]
    q = qs[0]
    ctx = Context(g, q, emb, None)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.4))
    n1, e1, i1 = record_bfs(ctx)
    draw_tree(axes[0], g, ctx, n1, e1, i1, q["gold_path"],
              f"BFS：展开 {len(n1)} 个节点")
    n2, e2, i2 = record_astar(ctx, w_ga)
    draw_tree(axes[1], g, ctx, n2, e2, i2, q["gold_path"],
              f"A*（GA-h）：展开 {len(n2)} 个节点")
    fig.suptitle(f"搜索树对照样例（4 跳）：{q['question'][:46]}", fontsize=11, y=1.0)
    chain = " → ".join(n[:18] for n in q["gold_path_names"])
    fig.text(0.5, -0.02, "标准推理路径：" + chain, ha="center", fontsize=8.5, color="#7b341e")
    fig.tight_layout()
    save(fig, "fig7_search_tree")


def fig_components(comp):
    methods = ["bfs", "astar_ga", "astar_ga_llm", "astar_full", "mcts"]
    fig, ax = plt.subplots(figsize=(9.5, 4.0))
    w = 0.35
    x = np.arange(len(methods))
    ax.bar(x - w / 2, [comp[m]["acc"] * 100 for m in methods], w, color=COL[0],
           label="准确率 (%)")
    ax.bar(x + w / 2, [comp[m]["expansions"] for m in methods], w, color=COL[1],
           label="扩展节点数")
    ax.set_xticks(x)
    ax.set_xticklabels([NAME_CN[m] for m in methods], rotation=18, ha="right", fontsize=8.5)
    ax.set_ylabel("数值")
    ax.set_title("组件消融（val 集）", fontsize=11)
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    save(fig, "fig8_components")


def main() -> None:
    summary = C.load_json(os.path.join(C.RES, "summary.json"))
    hist = C.load_json(os.path.join(C.RES, "logs", "ga_history.json"))
    g = Graph(C.read_jsonl(os.path.join(C.DATA, "kg", "ai_kg.jsonl")))
    emb = load_or_train_transe(g)
    parts = {k: C.read_jsonl(os.path.join(C.DATA, "qa", f"{k}.jsonl"))
             for k in ("train", "val", "test")}
    print("[viz] 生成图表 ...")
    fig_kg(summary["kg"])
    fig_main(summary["main"])
    fig_budget(load("budget_sweep"))
    fig_ga(hist)
    fig_halluc(load("hallucination"))
    fig_hops(load("by_hops"))
    fig_components(load("components"))
    fig_tree(g, emb, parts, np.array(summary["ga"]["w_ga"]))
    print("完成 -> results/figures")


if __name__ == "__main__":
    main()
