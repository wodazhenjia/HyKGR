# -*- coding: utf-8 -*-
"""P2/P3/P4/P5：三套搜索内核（BFS / A* / MCTS）+ 遗传算法优化 h(n)。

统一抽象
--------
状态 s = (当前节点 v, 深度 d, 锚点覆盖掩码 mask, 路径 path)
动作 a = 沿边 (v, r, u) 前进一步，合法条件：u 不在路径上、d < L、未被规则剪枝
终止 = 节点类型 == 答案类型 且 锚点掩码已满
"""
from __future__ import annotations

import heapq
import math
import random
import time

import numpy as np

import config as C
from core import Context, RuleEngine, h_value

BUDGET = C.BUDGET_ASTAR
FEAT_DIM = 8


# --------------------------------------------------------------------------- #
# 目标判定
# --------------------------------------------------------------------------- #
def is_goal(ctx: Context, node: int, mask: int, depth: int) -> bool:
    """必须恰好走到第 L 跳：多跳问答的答案与跳数绑定，短路径不算命中。"""
    return (depth == ctx.L and mask == ctx.mask_full
            and int(ctx.g.type_of[node]) == ctx.ans_tid)


def make_extra(ctx: Context, searcher, node: int, depth: int, mask: int) -> dict:
    return searcher.extra(ctx, node, depth, mask)


# --------------------------------------------------------------------------- #
# 搜索器（承载 h 权重、LLM、分类器、规则）
# --------------------------------------------------------------------------- #
class Searcher:
    def __init__(self, g, w: np.ndarray, llm=None, cls=None, rules: RuleEngine | None = None,
                 use_llm: bool = False, use_cls: bool = False, use_rules: bool = False):
        self.g = g
        self.w = w
        self.llm = llm
        self.cls = cls
        self.rules = rules if rules is not None else RuleEngine(enabled=False)
        self.use_llm = use_llm
        self.use_cls = use_cls
        self.use_rules = use_rules
        self._extra_cache: dict[tuple, dict] = {}

    def extra(self, ctx: Context, node: int, depth: int, mask: int) -> dict:
        """f5（分类器）与 f6（LLM）的取值；关闭时恒为 0，保证消融公平。"""
        if not (self.use_cls or self.use_llm):
            return {}
        key = (ctx.qid, node, depth, mask)
        got = self._extra_cache.get(key)
        if got is not None:
            return got
        c = 0.5
        if self.use_cls and self.cls is not None:
            c = ctx.cls_score(node, depth, mask) if hasattr(ctx, "cls_score") else 0.0
        l = 0.0
        if self.use_llm and self.llm is not None:
            l = self.llm.score(ctx, node, depth, mask, c)
        val = {"cls": c, "llm": l}
        self._extra_cache[key] = val
        return val

    def h(self, ctx: Context, node: int, depth: int, mask: int) -> float:
        return h_value(ctx, node, depth, mask, self.w, self.extra(ctx, node, depth, mask))


def _result(answer, path, expansions, pruned, rule_hits, elapsed, budget_hit=False):
    return {
        "answer": answer,
        "path": path,
        "expansions": expansions,
        "steps": max(0, len(path) - 1) if path else 0,
        "pruned": pruned,
        "rule_hits": dict(rule_hits),
        "time": elapsed,
        "budget_hit": budget_hit,
    }


# --------------------------------------------------------------------------- #
# 1) BFS
# --------------------------------------------------------------------------- #
def run_bfs(ctx: Context, searcher: Searcher, budget: int = BUDGET):
    t0 = time.perf_counter()
    g = ctx.g
    start_path = (ctx.start,)
    mask0 = ctx.bit.get(ctx.start, 0)
    frontier = [(ctx.start, 0, mask0, start_path)]
    visited = {(ctx.start, mask0, 0)}
    expansions = 0
    pruned = 0
    if is_goal(ctx, ctx.start, mask0, 0):
        return _result(ctx.start, list(start_path), 0, 0, {}, time.perf_counter() - t0)
    while frontier:
        nxt_frontier = []
        for node, depth, mask, path in frontier:
            expansions += 1
            if expansions > budget:
                return _result(None, [], expansions - 1, pruned, {}, time.perf_counter() - t0,
                               budget_hit=True)
            if depth >= ctx.L:
                continue
            for _r, u in g.adj[node]:
                if u in path:
                    pruned += 1
                    continue
                nmask = mask | ctx.bit.get(u, 0)
                key = (u, nmask, depth + 1)
                if key in visited:
                    continue
                visited.add(key)
                npath = path + (u,)
                if is_goal(ctx, u, nmask, depth + 1):
                    return _result(u, list(npath), expansions, pruned, {},
                                   time.perf_counter() - t0)
                nxt_frontier.append((u, depth + 1, nmask, npath))
        frontier = nxt_frontier
    return _result(None, [], expansions, pruned, {}, time.perf_counter() - t0)


# --------------------------------------------------------------------------- #
# 2) 随机 DFS（基线，用于说明"方向"本身的价值）
# --------------------------------------------------------------------------- #
def run_dfs(ctx: Context, searcher: Searcher, budget: int = BUDGET, seed: int = 0):
    t0 = time.perf_counter()
    g = ctx.g
    rng = random.Random(seed + ctx.qid * 131 + 7)
    mask0 = ctx.bit.get(ctx.start, 0)
    stack = [(ctx.start, 0, mask0, (ctx.start,))]
    visited = set()
    expansions = 0
    pruned = 0
    while stack:
        node, depth, mask, path = stack.pop()
        if (node, mask, depth) in visited:
            continue
        visited.add((node, mask, depth))
        expansions += 1
        if expansions > budget:
            return _result(None, [], expansions - 1, pruned, {}, time.perf_counter() - t0,
                           budget_hit=True)
        if is_goal(ctx, node, mask, depth):
            return _result(node, list(path), expansions, pruned, {}, time.perf_counter() - t0)
        if depth >= ctx.L:
            continue
        acts = []
        for _r, u in g.adj[node]:
            if u in path:
                pruned += 1
                continue
            acts.append(u)
        rng.shuffle(acts)
        for u in acts:
            nmask = mask | ctx.bit.get(u, 0)
            if (u, nmask, depth + 1) in visited:
                continue
            stack.append((u, depth + 1, nmask, path + (u,)))
    return _result(None, [], expansions, pruned, {}, time.perf_counter() - t0)


# --------------------------------------------------------------------------- #
# 3) A*（加权）
# --------------------------------------------------------------------------- #
def run_astar(ctx: Context, searcher: Searcher, budget: int = BUDGET):
    t0 = time.perf_counter()
    g = ctx.g
    mask0 = ctx.bit.get(ctx.start, 0)
    counter = 0
    h0 = searcher.h(ctx, ctx.start, 0, mask0)
    heap = [(h0, 0.0, counter, ctx.start, 0, mask0, (ctx.start,))]
    best_g = {(ctx.start, mask0, 0): 0}
    expansions = 0
    pruned = 0
    hits = {k: 0 for k, *_ in RuleEngine.RULES}
    while heap:
        f, neg_s, _, node, depth, mask, path = heapq.heappop(heap)
        if depth > best_g.get((node, mask, depth), 1 << 30):
            continue
        expansions += 1
        if expansions > budget:
            return _result(None, [], expansions - 1, pruned, hits, time.perf_counter() - t0,
                           budget_hit=True)
        if is_goal(ctx, node, mask, depth):
            return _result(node, list(path), expansions, pruned, hits,
                           time.perf_counter() - t0)
        if depth >= ctx.L:
            continue
        for _r, u in g.adj[node]:
            if u in path:
                pruned += 1
                hits["R2"] = hits.get("R2", 0) + 1
                continue
            nmask = mask | ctx.bit.get(u, 0)
            ng = depth + 1
            if ng >= best_g.get((u, nmask, ng), 1 << 30):
                continue
            extra = searcher.extra(ctx, u, ng, nmask)
            if searcher.use_rules:
                why = searcher.rules.check(ctx, u, ng, nmask, extra, set(path))
                if why is not None:
                    pruned += 1
                    hits[why] = hits.get(why, 0) + 1
                    continue
            best_g[(u, nmask, ng)] = ng
            hv = h_value(ctx, u, ng, nmask, searcher.w, extra)
            fv = ng + hv
            counter += 1
            if is_goal(ctx, u, nmask, depth + 1):
                return _result(u, list(path + (u,)), expansions, pruned, hits,
                               time.perf_counter() - t0)
            heapq.heappush(heap, (fv, -hv, counter, u, ng, nmask, path + (u,)))
    return _result(None, [], expansions, pruned, hits, time.perf_counter() - t0)


# --------------------------------------------------------------------------- #
# 4) MCTS（UCT + 启发式 rollout）
# --------------------------------------------------------------------------- #
class _MNode:
    __slots__ = ("node", "depth", "mask", "path", "N", "W", "prior", "children", "untried",
                 "goal", "parent")

    def __init__(self, node, depth, mask, path, prior, parent=None):
        self.node = node
        self.depth = depth
        self.mask = mask
        self.path = path
        self.N = 0
        self.W = 0.0
        self.prior = prior
        self.children = []
        self.untried = None
        self.goal = False
        self.parent = parent


def run_mcts(ctx: Context, searcher: Searcher, sims: int = C.MCTS_SIMS, seed: int = 0,
             c_puct: float = 1.4):
    t0 = time.perf_counter()
    g = ctx.g
    rng = random.Random(seed + ctx.qid * 977 + 13)
    mask0 = ctx.bit.get(ctx.start, 0)
    root = _MNode(ctx.start, 0, mask0, (ctx.start,), 1.0)
    root.goal = is_goal(ctx, ctx.start, mask0, 0)
    if root.goal:
        return _result(ctx.start, [ctx.start], 0, 0, {}, time.perf_counter() - t0)

    evals = 0
    hits = {}
    goal_visits: dict[int, list] = {}

    def expand(m: _MNode):
        if m.untried is None:
            acts = []
            for _r, u in g.adj[m.node]:
                if u in m.path:
                    hits["R2"] = hits.get("R2", 0) + 1
                    continue
                nmask = m.mask | ctx.bit.get(u, 0)
                acts.append((u, nmask))
            m.untried = acts
        if not m.untried:
            return None
        idx = rng.randrange(len(m.untried))
        u, nmask = m.untried.pop(idx)
        extra = searcher.extra(ctx, u, m.depth + 1, nmask)
        if searcher.use_rules:
            why = searcher.rules.check(ctx, u, m.depth + 1, nmask, extra, set(m.path))
            if why is not None:
                hits[why] = hits.get(why, 0) + 1
                return None
        prior = 0.5
        if searcher.use_llm and "llm" in extra:
            prior = 0.5 + 0.5 * extra["llm"]
        elif searcher.use_cls and "cls" in extra:
            prior = 0.5 + 0.5 * extra["cls"]
        child = _MNode(u, m.depth + 1, nmask, m.path + (u,), prior, m)
        child.goal = is_goal(ctx, u, nmask, m.depth + 1)
        m.children.append(child)
        return child

    def select(m: _MNode):
        while m.children and not m.untried:
            best, bestv = None, -1e18
            for ch in m.children:
                q = ch.W / ch.N if ch.N else 0.0
                ucb = q + c_puct * ch.prior * math.sqrt(m.N + 1) / (1 + ch.N)
                if ucb > bestv:
                    bestv, best = ucb, ch
            m = best
            if m.goal:
                break
        return m

    def rollout(m: _MNode) -> float:
        nonlocal evals
        node, depth, mask, path = m.node, m.depth, m.mask, m.path
        while depth < ctx.L:
            best, bestv = None, -1e18
            for _r, u in g.adj[node]:
                if u in path:
                    continue
                nmask = mask | ctx.bit.get(u, 0)
                hv = searcher.h(ctx, u, depth + 1, nmask)
                evals += 1
                if hv > bestv:
                    bestv, best = hv, (u, nmask)
            if best is None:
                break
            node, mask = best
            depth += 1
            path = path + (node,)
            if is_goal(ctx, node, mask, depth):
                goal_visits.setdefault(node, [0, path])[0] += 1
                return 1.0
        frac = mask.bit_count() / max(1, len(ctx.anchors))
        return 0.3 * frac

    for _ in range(sims):
        m = select(root)
        if m.goal:
            goal_visits.setdefault(m.node, [0, m.path])[0] += 1
            r = 1.0
        else:
            created = expand(m)
            if created is None:
                r = rollout(m)
            elif created.goal:
                goal_visits.setdefault(created.node, [0, created.path])[0] += 1
                r = 1.0
                m = created
            else:
                r = rollout(created)
                m = created
        # 回传（带折扣）
        cur, disc = m, 1.0
        while cur is not None:
            cur.N += 1
            cur.W += disc * r
            disc *= 0.9
            cur = cur.parent

    if goal_visits:
        node = max(goal_visits.items(), key=lambda kv: kv[1][0])[0]
        return _result(node, list(goal_visits[node][1]), evals + root.N, 0, hits,
                       time.perf_counter() - t0)
    return _result(None, [], evals + root.N, 0, hits, time.perf_counter() - t0)


# --------------------------------------------------------------------------- #
# 遗传算法优化 h(n)
# --------------------------------------------------------------------------- #
class GA:
    """实数编码 GA：染色体 = [偏置 w0, f1..f8 权重]，可附带搜索阈值。

    适应度 = 准确率 + 扩展数压缩率 + 步数压缩率 - 冗余惩罚 - 正则
    """

    def __init__(self, ctxs_val, ctxs_probe, searcher_factory, pop: int = 24, gens: int = 25,
                 seed: int = 3, subsample: int = 40, budget: int = 900):
        self.val = ctxs_val
        self.probe = ctxs_probe
        self.factory = searcher_factory
        self.pop_size = pop
        self.gens = gens
        self.rng = random.Random(seed)
        self.subsample = subsample
        self.budget = budget
        self.cache: dict[tuple, float] = {}
        self.history = []
        self.baseline_ext = None
        self.baseline_steps = None
        # 固定一个「跨模板随机子集」用于前期快速评估，避免题序偏差
        k = min(subsample, len(ctxs_probe))
        self.sub_probe = random.Random(seed + 100).sample(list(ctxs_probe), k)

    # -- 评价 ---------------------------------------------------------------
    def _evaluate(self, w: np.ndarray, qs) -> tuple[float, float, float, float]:
        searcher = self.factory(w)
        acc, ext, steps, red = 0, 0.0, 0.0, 0.0
        for ctx in qs:
            r = run_astar(ctx, searcher, budget=self.budget)
            ext += r["expansions"]
            ok = r["answer"] is not None and r["answer"] in ctx.answer_set
            acc += 1 if ok else 0
            steps += r["steps"]
            red += (1.0 - (r["steps"] / max(1, r["expansions"]))) if ok else 1.0
        n = max(1, len(qs))
        return acc / n, ext / n, steps / n, red / n

    def fitness(self, w: np.ndarray, subset: int | None = None) -> float:
        key = (tuple(np.round(w, 4)), subset or 0)
        if key in self.cache:
            return self.cache[key]
        qs = self.sub_probe if subset is not None else self.probe
        acc, ext, steps, red = self._evaluate(w, qs)
        if self.baseline_ext is None:
            self.baseline_ext, self.baseline_steps = ext, steps
        ext_r = 1.0 - ext / max(1e-6, self.baseline_ext)
        step_r = 1.0 - steps / max(1e-6, self.baseline_steps)
        fit = 1.0 * acc + 0.35 * ext_r + 0.15 * step_r - 0.2 * red - 0.01 * float(np.dot(w, w))
        self.cache[key] = fit
        return fit

    # -- 算子 ---------------------------------------------------------------
    def _tournament(self, pop, fits, k=3):
        best = None
        for _ in range(k):
            i = self.rng.randrange(len(pop))
            if best is None or fits[i] > best[0]:
                best = (fits[i], i)
        return pop[best[1]]

    def _crossover(self, a, b):
        child = a.copy()
        for i in range(len(a)):
            if self.rng.random() < 0.5:
                beta = self.rng.uniform(-0.25, 1.25)
                child[i] = beta * a[i] + (1 - beta) * b[i]
        return child

    def _mutate(self, w):
        for i in range(len(w)):
            if self.rng.random() < 0.25:
                w[i] += self.rng.gauss(0, 0.15)
            w[i] = max(-2.0, min(2.0, w[i]))
        return w

    def run(self, init_w: np.ndarray):
        pop = [init_w.copy()]
        for _ in range(self.pop_size - 1):
            w = init_w.copy() + np.array([self.rng.gauss(0, 0.25) for _ in range(len(init_w))])
            pop.append(np.clip(w, -2, 2))
        best_w, best_f = init_w.copy(), -1e9
        for gen in range(self.gens):
            subset = min(len(self.probe), self.subsample) if gen < 8 else None
            fits = [self.fitness(w, subset) for w in pop]
            order = np.argsort(fits)[::-1]
            gen_best = pop[order[0]]
            if fits[order[0]] > best_f:
                best_f, best_w = fits[order[0]], pop[order[0]].copy()
            self.history.append({"gen": gen, "best": float(fits[order[0]]),
                                 "mean": float(np.mean(fits)), "worst": float(np.min(fits)),
                                 "best_w": best_w.tolist()})
            elite = [pop[i] for i in order[:2]]
            new_pop = [e.copy() for e in elite]
            while len(new_pop) < self.pop_size:
                p1 = self._tournament(pop, fits)
                p2 = self._tournament(pop, fits)
                child = self._mutate(self._crossover(p1, p2))
                new_pop.append(child)
            pop = new_pop
        return best_w, best_f, self.history
