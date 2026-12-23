# -*- coding: utf-8 -*-
"""演示脚本：给 演示.bat 调用，负责真正“能看到过程”的几段演示。

子命令：
  stats                 图谱与问答集规模概览
  trace   [--qid N]     同一道题上 BFS / A* / MCTS 的搜索过程对照
  ga                    小规模遗传算法现场优化（打印每代适应度并出图）
  halluc                幻觉率四档消融
  list                  随机抽几道题看看问的是什么
"""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np

import config as C
import search as S
from core import (Context, Graph, RuleEngine, SimulatedLLM, load_or_train_transe)

W_HAND = np.array([0.0, 1.20, 0.80, 0.40, 0.60, 0.0, 0.0, -0.30, 0.80])


def rule(msg: str = "") -> None:
    print("-" * 78)
    if msg:
        print(msg)


def need(path: str, hint: str) -> None:
    if not os.path.exists(path):
        print(f"[缺少文件] {path}")
        print(f"  请先运行：{hint}")
        sys.exit(2)


def load_graph() -> Graph:
    kg = os.path.join(C.DATA, "kg", "ai_kg.jsonl")
    need(kg, "python src\\kgbuild.py   （构建图谱）")
    return Graph(C.read_jsonl(kg))


def load_qa(split: str = "test"):
    need(os.path.join(C.DATA, "qa", f"{split}.jsonl"), "python src\\qa.py   （生成问答集）")
    return C.read_jsonl(os.path.join(C.DATA, "qa", f"{split}.jsonl"))


def best_weights() -> np.ndarray:
    p = os.path.join(C.RES, "logs", "ga_history.json")
    if os.path.exists(p):
        return np.array(C.load_json(p).get("w_ga", W_HAND.tolist()))
    return W_HAND


def rel_name(g: Graph, a: int, b: int) -> str:
    for r, u in g.adj[a]:
        if u == b:
            return g.rel_names[r]
    return "?"


def show_path(g: Graph, path: list[int]) -> None:
    if not path:
        print("    （没有返回路径）")
        return
    print(f"    起点：{g.names[path[0]][:48]}")
    for a, b in zip(path, path[1:]):
        print(f"      --{rel_name(g, a, b)}--> {g.names[b][:48]}")


# --------------------------------------------------------------------------- #
def cmd_stats() -> None:
    meta = C.load_json(os.path.join(C.DATA, "kg", "snapshot_meta.json"))
    qa = C.load_json(os.path.join(C.DATA, "qa", "qa_meta.json"))
    rule("① 知识图谱")
    print(f"  实体 {meta['n_nodes']} · 三元组 {meta['n_edges']} · "
          f"平均出度 {meta['avg_out_degree']} · 最大出度 {meta['max_out_degree']}")
    print("  实体类型：", "  ".join(f"{k} {v}" for k, v in
                                sorted(meta["node_types"].items(), key=lambda x: -x[1])))
    print("  关系类型：", "  ".join(f"{k} {v}" for k, v in
                                sorted(meta["relations"].items(), key=lambda x: -x[1])))
    rule("② 多跳问答集")
    print(f"  共 {qa['n']} 题，平均候选答案 {qa['avg_answer_set']}")
    print(f"  跳数分布：{qa['hops']}")
    print(f"  数据划分：{qa['splits']}")
    rule()
    print("提示：想看待检索过程的演示，选「2 单题搜索过程」。")


def cmd_list() -> None:
    qs = load_qa("test")
    g = load_graph()
    print(f"测试集 {len(qs)} 题，随机抽 5 题：\n")
    import random
    for q in random.Random().sample(qs, 5):
        print(f"[{q['qid']:3d}] {q['hops']} 跳 / {q['template']}")
        print(f"      {q['question']}")
        print(f"      答案：{q['answer_name']}（候选 {len(q['answer_set'])} 个）\n")


def cmd_trace(qid: int | None) -> None:
    g = load_graph()
    qs = load_qa("test")
    if qid is None:
        pool = [q for q in qs if q["hops"] == 4]
        q = pool[0] if pool else qs[0]
    else:
        q = next((x for x in qs if x["qid"] == qid), qs[0])
    emb = load_or_train_transe(g)
    ctx = Context(g, q, emb, None)

    rule(f"题目 #{q['qid']}　{q['hops']} 跳　{q['template']}")
    print(f"  {q['question']}\n")
    print(f"  答案类型：{q['ans_type']}　锚点：{', '.join(q['anchor_names'])[:60]}")
    print("  标准推理路径：")
    show_path(g, q["gold_path"])
    print()
    w = best_weights()
    print("  当前启发权重（GA 优化结果）：",
          " ".join(f"{v:+.2f}" for v in w))
    print()

    # ---- BFS ----
    rule("BFS：一层一层铺开，直到撞到目标")
    searcher = S.Searcher(g, w)
    t0 = time.perf_counter()
    r = S.run_bfs(ctx, searcher, budget=S.BUDGET)
    _report(g, ctx, r, time.perf_counter() - t0, S.BUDGET)

    # ---- A* ----
    rule("A*：按 f = g + h 取最像答案的节点（h 由 8 个特征给出）")
    t0 = time.perf_counter()
    r = S.run_astar(ctx, searcher, budget=S.BUDGET)
    _report(g, ctx, r, time.perf_counter() - t0, S.BUDGET)

    # ---- A* + LLM ----
    rule("A* + LLM：LLM 只给节点打「像不像通往答案」的分，不给答案")
    llm = SimulatedLLM(p_halluc=0.0, seed=101)
    s3 = S.Searcher(g, w, llm=llm, use_llm=True)
    t0 = time.perf_counter()
    r = S.run_astar(ctx, s3, budget=S.BUDGET)
    print(f"    LLM 调用 {llm.guard.calls} 次，违规 {llm.guard.violations} 次"
          f"（违规 = 输出里夹带答案）")
    _report(g, ctx, r, time.perf_counter() - t0, S.BUDGET)

    # ---- MCTS ----
    rule("MCTS：不看 h，用 400 次模拟 + UCT 选择")
    t0 = time.perf_counter()
    r = S.run_mcts(ctx, searcher, sims=C.MCTS_SIMS, seed=0)
    _report(g, ctx, r, time.perf_counter() - t0, C.MCTS_SIMS, unit="次模拟")

    rule("小结")
    print("  同一道题、同一份状态定义，区别只在「从边界取谁」。")
    print("  扩展数越少，说明启发式把搜索树压得越窄。")


def _report(g: Graph, ctx: Context, r: dict, elapsed: float, budget: int,
            unit: str = "次扩展") -> None:
    ok = r["answer"] is not None and r["answer"] in ctx.answer_set
    print(f"    展开 {r['expansions']:5d} 个节点（预算 {budget} {unit}）　"
          f"路径 {r['steps']} 步　耗时 {elapsed * 1000:.1f} ms")
    if ok:
        print(f"    [正确] 答对：{g.names[r['answer']]}")
        show_path(g, r["path"])
    elif r["answer"] is not None:
        print(f"    [错误] 答错：{g.names[r['answer']]}（标准答案 {ctx.q['answer_name']}）")
    else:
        print("    [错误] 未在预算内到达解")
    print()


def cmd_ga() -> None:
    g = load_graph()
    emb = load_or_train_transe(g)
    # 只挑 3 跳以上的题：2 跳题手工 h 已经最优，看不出 GA 的作用
    val = [q for q in load_qa("val") if q["hops"] >= 3][:40]
    ctxs = [Context(g, q, emb, None) for q in val]
    print(f"在 {len(ctxs)} 道验证题（3~4 跳）上现场跑一次小规模 GA"
          f"（不是最终结果，只演示机制）\n")
    base = S.Searcher(g, W_HAND)
    ext0 = np.mean([S.run_astar(c, base, budget=S.BUDGET)["expansions"] for c in ctxs])
    print(f"  手工 h 的平均扩展数：{ext0:.1f}\n")

    ga = S.GA(ctxs, ctxs, lambda w: S.Searcher(g, w), pop=12, gens=8, seed=5,
              subsample=20, budget=S.BUDGET)
    ga.baseline_ext, ga.baseline_steps = float(ext0), 3.0
    t0 = time.perf_counter()
    import io
    import contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        w, fit, hist = ga.run(W_HAND)
    for h in hist:
        bar = "#" * int(max(0.0, h["best"]) * 20)
        print(f"  第 {h['gen'] + 1:2d} 代　最优 {h['best']:.4f}　均值 {h['mean']:.4f}　{bar}")
    print(f"\n  用时 {time.perf_counter() - t0:.1f}s；最优权重：")
    names = ["偏置", "f1 类型", "f2 锚点", "f3 度", "f4 语义", "f5 分类器",
             "f6 LLM", "f7 深度", "f8 距离"]
    for n, v in zip(names, w):
        print(f"    {n:10s} {v:+.3f}")
    ext1 = np.mean([S.run_astar(c, S.Searcher(g, w), budget=S.BUDGET)["expansions"]
                    for c in ctxs])
    print(f"\n  优化后平均扩展数：{ext1:.1f}（压缩 {1 - ext1 / ext0:.0%}）")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib import rcParams
        rcParams["font.family"] = ["Microsoft YaHei", "SimHei"]
        rcParams["axes.unicode_minus"] = False
        fig, ax = plt.subplots(figsize=(7, 3.6), dpi=160)
        ax.plot([h["gen"] + 1 for h in hist], [h["best"] for h in hist], "-o", ms=4,
                color="#2b6cb0", label="最优个体")
        ax.plot([h["gen"] + 1 for h in hist], [h["mean"] for h in hist], "--",
                color="#e07b39", label="种群均值")
        ax.set_xlabel("代数")
        ax.set_ylabel("适应度")
        ax.set_title("演示：GA 现场优化 h(n)")
        ax.grid(alpha=0.3)
        ax.legend()
        out = os.path.join(C.FIGURES, "demo_ga.png")
        fig.tight_layout()
        fig.savefig(out)
        print(f"\n  曲线已保存：{out}")
    except Exception as e:  # 绘图失败不影响演示
        print(f"\n  （绘图跳过：{e}）")


def cmd_halluc() -> None:
    g = load_graph()
    emb = load_or_train_transe(g)
    test = [q for q in load_qa("test") if q["hops"] >= 3][:50]
    ctxs = [Context(g, q, emb, None) for q in test]
    w = best_weights()
    # 压力测试权重：结构先验几乎全关，只剩 LLM 打分在指路
    w_llm_only = np.array([0.0, 0.15, 0.0, 0.05, 0.0, 0.0, 1.60, -0.10, 0.15])
    print(f"在 {len(ctxs)} 道 3~4 跳题上，往 LLM 打分里注入「自信地指错方向」的噪声\n")

    for title, weights in (("A. 有结构兜底（GA 权重）", w),
                           ("B. 压力测试：只靠 LLM 指路", w_llm_only)):
        print(f"  {title}")
        print("    幻觉率 |  准确率  | 平均扩展 | 违规次数")
        for p in (0.0, 0.1, 0.2, 0.4):
            llm = SimulatedLLM(p_halluc=p, seed=101, budget=10 ** 6)
            s = S.Searcher(g, weights, llm=llm, use_llm=True)
            acc, ext = 0, 0.0
            for ctx in ctxs:
                r = S.run_astar(ctx, s, budget=S.BUDGET)
                if r["answer"] is not None and r["answer"] in ctx.answer_set:
                    acc += 1
                ext += r["expansions"]
            n = len(ctxs)
            print(f"    {p:5.0%}  | {acc / n:7.1%}  | {ext / n:7.1f}  | {llm.guard.violations:6d}")
        print()
    print("  结论：有兜底时幻觉几乎改不动结果；把决策权交给 LLM，幻觉就开始吃代价。")


def main() -> None:
    ap = argparse.ArgumentParser(description="多跳问答搜索演示")
    ap.add_argument("cmd", choices=["stats", "trace", "ga", "halluc", "list"])
    ap.add_argument("--qid", type=int, default=None)
    a = ap.parse_args()
    {"stats": lambda: cmd_stats(),
     "list": lambda: cmd_list(),
     "trace": lambda: cmd_trace(a.qid),
     "ga": lambda: cmd_ga(),
     "halluc": lambda: cmd_halluc()}[a.cmd]()


if __name__ == "__main__":
    main()
