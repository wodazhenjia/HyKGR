# -*- coding: utf-8 -*-
"""P6：实验驱动 —— 分类器训练、GA 优化、9 种方法对比、消融实验、可视化数据落盘。

用法：
  python src/run.py            # 全流程
  python src/run.py --quick    # 冒烟测试（每题 12 个）
"""
from __future__ import annotations

import collections
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config as C
import search as S
from core import (GBDT, Context, LogisticRegression, RealLLM, RuleEngine, SimulatedLLM,
                  auc_score, load_or_train_transe, Graph)

# 人工启发函数（题目要求的"固定手工启发函数"）
W_HAND = np.array([0.0, 1.20, 0.80, 0.40, 0.60, 0.0, 0.0, -0.30, 0.80])
# 均匀启发（无信息）：用于说明"有 h 但乱给权重"也不行
W_UNIFORM = np.array([0.0, 0.125, 0.125, 0.125, 0.125, 0.125, 0.125, 0.125, 0.125])

CLS_COLS = [0, 1, 2, 3, 6, 7]


def load_all():
    g = Graph(C.read_jsonl(os.path.join(C.DATA, "kg", "ai_kg.jsonl")))
    emb = load_or_train_transe(g)
    parts = {k: C.read_jsonl(os.path.join(C.DATA, "qa", f"{k}.jsonl"))
             for k in ("train", "val", "test")}
    return g, emb, parts


def contexts(g, emb, qs, lr):
    return [Context(g, q, emb, lr) for q in qs]


# --------------------------------------------------------------------------- #
# 阶段 1：路径价值分类器
# --------------------------------------------------------------------------- #
def collect_traces(g, emb, qs, lr, max_q=260, budget=500):
    """从 A*（手工 h）与随机 DFS 的成功/失败轨迹中采样状态，标注是否落在成功路径上。"""
    X, y = [], []
    stats = {"pos": 0, "neg": 0, "runs": 0, "succ": 0}
    for q in qs[:max_q]:
        ctx = Context(g, q, emb, lr)
        searcher = S.Searcher(g, W_HAND)
        r = S.run_astar(ctx, searcher, budget=budget)
        stats["runs"] += 1
        ok = r["answer"] is not None and r["answer"] in ctx.answer_set
        stats["succ"] += 1 if ok else 0
        path_nodes = set(r["path"]) if ok else set()
        # 复用 A* 的扩展轨迹：重跑一次记录状态（轻量，仅 trace 用）
        for node, depth, mask in _astar_trace(ctx, searcher, budget=budget):
            f = ctx.features(node, depth, mask)
            X.append(f[CLS_COLS])
            lab = 1.0 if node in path_nodes else 0.0
            y.append(lab)
            stats["pos" if lab else "neg"] += 1
        if not ok:  # 失败样本：随机 DFS 的探索分支全部为负例
            for node, depth, mask in _dfs_trace(ctx, budget=220):
                f = ctx.features(node, depth, mask)
                X.append(f[CLS_COLS])
                y.append(0.0)
                stats["neg"] += 1
    return np.array(X), np.array(y), stats


def _astar_trace(ctx, searcher, budget=500):
    g = ctx.g
    import heapq
    mask0 = ctx.bit.get(ctx.start, 0)
    heap = [(0.0, 0, ctx.start, 0, mask0)]
    best = {(ctx.start, mask0): 0}
    seen = 0
    out = [(ctx.start, 0, mask0)]
    while heap and seen < budget:
        _f, _c, node, depth, mask = heapq.heappop(heap)
        if depth > best.get((node, mask), 1 << 30):
            continue
        seen += 1
        for _r, u in g.adj[node]:
            nmask = mask | ctx.bit.get(u, 0)
            ng = depth + 1
            if ng >= best.get((u, nmask), 1 << 30):
                continue
            best[(u, nmask)] = ng
            hv = searcher.h(ctx, u, ng, nmask)
            heapq.heappush(heap, (ng + hv, seen, u, ng, nmask))
            out.append((u, ng, nmask))
            if S.is_goal(ctx, u, nmask, ng):
                return out
    return out


def _dfs_trace(ctx, budget=220, seed=17):
    g = ctx.g
    import random as _r
    rng = _r.Random(seed + ctx.qid)
    mask0 = ctx.bit.get(ctx.start, 0)
    stack = [(ctx.start, 0, mask0)]
    visited = set()
    out = []
    while stack and len(out) < budget:
        node, depth, mask = stack.pop()
        if (node, mask) in visited:
            continue
        visited.add((node, mask))
        out.append((node, depth, mask))
        if depth >= ctx.L:
            continue
        for _rel, u in g.adj[node]:
            stack.append((u, depth + 1, mask | ctx.bit.get(u, 0)))
    return out


def train_classifiers(g, emb, parts):
    print("[1/4] 训练路径价值分类器 ...")
    X, y, st = collect_traces(g, emb, parts["train"], None)
    print(f"    轨迹样本 {len(y)}（正 {int(y.sum())} / 负 {int(len(y) - y.sum())}）；"
          f"A* 成功率 {st['succ']}/{st['runs']}")
    # 负例下采样，避免类别极不平衡
    rng = np.random.default_rng(0)
    pos = np.where(y > 0.5)[0]
    neg = np.where(y <= 0.5)[0]
    n_neg = min(len(neg), max(len(pos) * 3, 2000))
    keep = np.concatenate([pos, rng.choice(neg, n_neg, replace=False)])
    Xk, yk = X[keep], y[keep]

    # 验证集轨迹（同分布，用于报告 AUC/F1）
    Xv, yv, _ = collect_traces(g, emb, parts["val"], None, max_q=120, budget=400)

    lr_model = LogisticRegression(lr=0.5, epochs=400, l2=2e-3).fit(Xk, yk)
    gb = GBDT(n_trees=25, depth=3, lr=0.12, min_samples=30, n_bins=16).fit(Xk, yk)
    res = {
        "n_train": int(len(yk)), "n_pos": int(yk.sum()),
        "lr_auc": float(auc_score(yv, lr_model.predict_proba(Xv))),
        "gbdt_auc": float(auc_score(yv, gb.predict_proba(Xv))),
        "lr_coef": [round(float(v), 4) for v in lr_model.w], "lr_bias": round(lr_model.b, 4),
    }
    print(f"    LR AUC={res['lr_auc']:.4f}  GBDT AUC={res['gbdt_auc']:.4f}")
    return lr_model, gb, res


# --------------------------------------------------------------------------- #
# 阶段 2/3：方法矩阵
# --------------------------------------------------------------------------- #
def evaluate(method, ctxs, g, w, lr, llm_p=0.0, seed=0, budget=None):
    if method == "bfs":
        searcher = S.Searcher(g, w)
        run = S.run_bfs
        kw = {"budget": budget or S.BUDGET}
    elif method == "dfs_random":
        searcher = S.Searcher(g, w)
        run = S.run_dfs
        kw = {"budget": S.BUDGET, "seed": seed}
    elif method.startswith("astar"):
        use_llm = method in ("astar_ga_llm", "astar_full", "astar_full_noanchor",
                             "astar_llm_only")
        use_cls = method in ("astar_full", "astar_full_noanchor")
        use_rules = method in ("astar_full", "astar_full_noanchor")
        llm = SimulatedLLM(p_halluc=llm_p, seed=101) if use_llm else None
        rules = RuleEngine(enabled=use_rules) if use_rules else RuleEngine(enabled=False)
        searcher = S.Searcher(g, w, llm=llm, cls=lr, rules=rules,
                              use_llm=use_llm, use_cls=use_cls, use_rules=use_rules)
        run = S.run_astar
        kw = {"budget": budget or S.BUDGET}
    elif method in ("mcts", "mcts_llm", "mcts_full"):
        use_llm = method in ("mcts_llm", "mcts_full")
        use_cls = method == "mcts_full"
        use_rules = method == "mcts_full"
        llm = SimulatedLLM(p_halluc=llm_p, seed=101) if use_llm else None
        rules = RuleEngine(enabled=use_rules) if use_rules else RuleEngine(enabled=False)
        searcher = S.Searcher(g, w, llm=llm, cls=lr, rules=rules,
                              use_llm=use_llm, use_cls=use_cls, use_rules=use_rules)
        run = S.run_mcts
        kw = {"sims": C.MCTS_SIMS, "seed": seed}
    else:
        raise ValueError(method)

    rows = []
    t0 = time.perf_counter()
    for ctx in ctxs:
        r = run(ctx, searcher, **kw)
        ok = r["answer"] is not None and r["answer"] in ctx.answer_set
        red = (1.0 - r["steps"] / max(1, r["expansions"])) if ok else 1.0
        rows.append({
            "qid": ctx.qid, "template": ctx.q["template"], "hops": ctx.L,
            "correct": bool(ok), "answer": r["answer"], "gold": ctx.q["answer"],
            "expansions": r["expansions"], "steps": r["steps"], "redundancy": red,
            "budget_hit": bool(r.get("budget_hit")), "time": r["time"],
            "llm_calls": searcher.llm.guard.calls if searcher.llm else 0,
            "llm_violations": searcher.llm.guard.violations if searcher.llm else 0,
            "rule_hits": r.get("rule_hits", {}),
            "path": r["path"], "start": ctx.start,
        })
    wall = time.perf_counter() - t0
    m = agg(rows)
    m["method"] = method
    m["wall"] = round(wall, 3)
    if searcher.llm:
        m["llm_calls"] = searcher.llm.guard.calls
        m["llm_violations"] = searcher.llm.guard.violations
        m["llm_cache_hits"] = searcher.llm.guard.cache_hits
    return m, rows


def agg(rows):
    n = len(rows)
    corr = sum(r["correct"] for r in rows)
    ext = sum(r["expansions"] for r in rows) / n
    steps = sum(r["steps"] for r in rows if r["correct"]) / max(1, corr)
    red = sum(r["redundancy"] for r in rows) / n
    hit = sum(r["budget_hit"] for r in rows) / n
    t = sum(r["time"] for r in rows) / n
    succ_hops = [r["steps"] for r in rows if r["correct"]]
    bstar = float(np.exp(np.mean([np.log(max(1.0, r["expansions"])) / max(1, r["hops"])
                                  for r in rows if r["correct"]]))) if corr else 0.0
    return {
        "n": n, "acc": round(corr / n, 4), "expansions": round(ext, 2),
        "steps": round(steps, 2), "redundancy": round(red, 4),
        "budget_hit": round(hit, 4), "time_ms": round(t * 1000, 2),
        "eff_branching": round(bstar, 3),
        "avg_steps_all": round(float(np.mean(succ_hops)) if succ_hops else 0.0, 2),
    }


def by_hops(rows):
    out = collections.defaultdict(list)
    for r in rows:
        out[r["hops"]].append(r)
    return {k: agg(v) for k, v in sorted(out.items())}


def main() -> None:
    quick = "--quick" in sys.argv
    C.seed_everything()
    g, emb, parts = load_all()
    if quick:
        parts = {k: v[:12] for k, v in parts.items()}
    print(f"[0/4] 图 {g.n_nodes} 节点 / {len(g.edges)} 三元组；"
          f"train/val/test = {len(parts['train'])}/{len(parts['val'])}/{len(parts['test'])}")

    lr_model, gb, cls_res = train_classifiers(g, emb, parts)

    val_ctx = contexts(g, emb, parts["val"], lr_model)
    test_ctx = contexts(g, emb, parts["test"], lr_model)

    print("[2/4] 遗传算法优化 h(n) ...")
    t0 = time.perf_counter()
    # 基线：手工 h 在完整 val 上的扩展数/步数（用于计算压缩率）
    base_searcher = S.Searcher(g, W_HAND)
    base_rows = [S.run_astar(ctx, base_searcher, budget=S.BUDGET) for ctx in val_ctx]
    ext0 = float(np.mean([r["expansions"] for r in base_rows]))
    steps0 = float(np.mean([r["steps"] for r in base_rows])) or 3.0
    probe = val_ctx

    def run_ga(factory, seed, init):
        ga = S.GA(val_ctx, probe, factory, pop=24, gens=30, seed=seed, subsample=40,
                  budget=S.BUDGET)
        ga.baseline_ext, ga.baseline_steps = ext0, steps0
        return ga.run(init)

    best = None
    hist = []
    for sd in (5, 15, 25):  # 多种子取优（GA 随机性强，单次结果不可靠）
        w, f, h = run_ga(lambda w_: S.Searcher(g, w_), sd, W_HAND)
        hist = h
        if best is None or f > best[1]:
            best = (w, f)
    w_ga, fit_best = best
    print(f"    GA-A* 用时 {time.perf_counter() - t0:.1f}s；最优适应度 {fit_best:.4f}")
    print(f"    权重: {[round(float(v), 3) for v in w_ga]}")

    # 第二轮：在 LLM 特征开启的条件下再优化一次，让 f6 的权重有意义
    def llm_factory(w_):
        return S.Searcher(g, w_, llm=SimulatedLLM(p_halluc=0.0, seed=77, budget=10 ** 6),
                          use_llm=True)

    best_l = None
    hist_llm = []
    for sd in (9, 19):
        w, f, h = run_ga(llm_factory, sd, w_ga)
        hist_llm = h
        if best_l is None or f > best_l[1]:
            best_l = (w, f)
    w_ga_llm, fit_llm = best_l
    print(f"    GA-A*+LLM 适应度 {fit_llm:.4f}；权重 {[round(float(v), 3) for v in w_ga_llm]}")
    C.save_json(os.path.join(C.RES, "logs", "ga_history.json"),
                {"history": hist, "history_llm": hist_llm,
                 "w_hand": W_HAND.tolist(), "w_ga": w_ga.tolist(),
                 "w_ga_llm": w_ga_llm.tolist(),
                 "fitness": fit_best, "fitness_llm": fit_llm,
                 "baseline_ext": float(ext0)})

    # 网格搜索对照（回答"GA 是否只是运气好"）
    print("    网格搜索对照 ...")
    ga_grid = S.GA(val_ctx, probe, lambda w_: S.Searcher(g, w_), pop=2, gens=1, seed=1,
                   subsample=40, budget=S.BUDGET)
    ga_grid.baseline_ext, ga_grid.baseline_steps = ext0, steps0
    grid_best, grid_fit = None, -1e9
    for a in (0.6, 1.2, 1.8):
        for b in (0.3, 0.8, 1.3):
            for d in (0.2, 0.6, 1.0):
                w = W_HAND.copy()
                w[1], w[2], w[8] = a, b, d
                f = ga_grid.fitness(w, 20)
                if f > grid_fit:
                    grid_fit, grid_best = f, w
    print(f"    网格搜索最优 {grid_fit:.4f} vs GA {fit_best:.4f}")

    print("[3/4] 9 种方法对比（test 集）...")
    # 锚点可见性消融：把 f2（锚点覆盖）的权重置零，模拟"桥实体未正确链接"的现实场景
    w_noanchor = w_ga.copy()
    w_noanchor[2] = 0.0
    w_noanchor_llm = w_ga_llm.copy()
    w_noanchor_llm[2] = 0.0

    # "只能依赖 LLM"的压力测试权重：结构先验几乎全部关闭，仅保留 LLM 分与类型/距离弱先验
    w_llm_only = np.array([0.0, 0.15, 0.0, 0.05, 0.0, 0.0, 1.60, -0.10, 0.15])

    methods = [("bfs", W_HAND), ("dfs_random", W_HAND), ("astar_uniform", W_UNIFORM),
               ("astar_hand", W_HAND), ("astar_ga", w_ga), ("astar_ga_llm", w_ga_llm),
               ("astar_full", w_ga_llm), ("mcts", W_HAND), ("mcts_llm", w_ga_llm),
               ("mcts_full", w_ga_llm), ("astar_ga_noanchor", w_noanchor),
               ("astar_full_noanchor", w_noanchor_llm), ("astar_llm_only", w_llm_only)]
    table, raw = [], {}
    for meth, w in methods:
        m, rows = evaluate(meth, test_ctx, g, w, lr_model)
        table.append(m)
        raw[meth] = rows
        print(f"    {meth:14s} acc={m['acc']:.3f} ext={m['expansions']:8.1f} "
              f"steps={m['steps']:.2f} red={m['redundancy']:.3f} t={m['time_ms']:.1f}ms")
    C.save_json(os.path.join(C.RES, "tables", "main.json"), table)
    C.write_jsonl(os.path.join(C.RES, "logs", "raw_test.jsonl"),
                  [{"method": k, **r} for k, rows in raw.items() for r in rows])

    print("[4/4] 消融与幻觉实验 ...")
    ablation = []
    for p in (0.0, 0.1, 0.2, 0.4):
        for meth, w in (("astar_ga_llm", w_ga_llm), ("astar_llm_only", w_llm_only),
                        ("mcts_llm", w_ga_llm)):
            m, _ = evaluate(meth, test_ctx, g, w, lr_model, llm_p=p)
            m["halluc"] = p
            ablation.append(m)
            print(f"    幻觉率 {p:.0%} {meth:22s} acc={m['acc']:.3f} "
                  f"ext={m['expansions']:.1f} viol={m.get('llm_violations', 0)}")
    C.save_json(os.path.join(C.RES, "tables", "hallucination.json"), ablation)

    # 预算扫描（精度-代价曲线）
    sweep = []
    for bud in (40, 80, 120, 250, 600):
        for meth, w in (("bfs", W_HAND), ("astar_hand", W_HAND), ("astar_full", w_ga_llm)):
            m, _ = evaluate(meth, test_ctx, g, w, lr_model, budget=bud)
            m["budget"] = bud
            sweep.append(m)
            print(f"    budget={bud:4d} {meth:12s} acc={m['acc']:.3f} "
                  f"ext={m['expansions']:.1f} timeout={m['budget_hit']:.2f}")
    C.save_json(os.path.join(C.RES, "tables", "budget_sweep.json"), sweep)

    # 组件消融（在 val 上，避免 test 过拟合）
    comp = {}
    for meth in ("astar_ga", "astar_ga_llm", "astar_full", "bfs", "mcts"):
        m, _ = evaluate(meth, val_ctx, g, w_ga, lr_model)
        comp[meth] = m
    C.save_json(os.path.join(C.RES, "tables", "components.json"), comp)

    # 跳数分层
    hop_table = {meth: by_hops(rows) for meth, rows in raw.items()}
    C.save_json(os.path.join(C.RES, "tables", "by_hops.json"), hop_table)

    summary = {
        "created_at": C.now(),
        "kg": C.load_json(os.path.join(C.DATA, "kg", "snapshot_meta.json")),
        "qa": C.load_json(os.path.join(C.DATA, "qa", "qa_meta.json")),
        "classifier": cls_res,
        "ga": {"w_hand": W_HAND.tolist(), "w_ga": w_ga.tolist(), "fitness": fit_best,
               "grid_best_fitness": grid_fit,
               "grid_best_w": grid_best.tolist() if grid_best is not None else None},
        "main": table,
    }
    C.save_json(os.path.join(C.RES, "summary.json"), summary)
    print("完成 -> results/summary.json")


if __name__ == "__main__":
    main()
