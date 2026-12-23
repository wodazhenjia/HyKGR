"""贝叶斯网络：表示、精确推理（变量消元）、近似推理（似然加权）、参数学习。

为什么从零实现？
----------------
作业要求"理论复现"，而 pgmpy 之类的库会把变量消元、因子传播的细节全部隐藏。
本模块用 numpy 手工实现因子代数，使报告的"算法设计"一章能够逐行对应到代码。

核心抽象
--------
* :class:`BayesNet` —— 节点、父节点、状态空间、条件概率表（CPT）；
* :class:`Factor` —— 定义在一组变量上的多维数组，支持乘、边缘化、条件化；
* :func:`variable_elimination` —— 精确推理，复杂度 O(n · 2^w)，w 为树宽；
* :func:`likelihood_weighting` —— 近似推理，复杂度 O(N · n)，与树宽无关。

这套实现支撑报告中的 E3 实验："精确 vs 近似"在精度与耗时上的权衡曲线。
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from functools import reduce
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

__all__ = [
    "BayesNet",
    "Factor",
    "variable_elimination",
    "posterior",
    "likelihood_weighting",
    "topological_order",
    "greedy_ordering",
    "kl_divergence",
]


# --------------------------------------------------------------------------------------
# 因子
# --------------------------------------------------------------------------------------
@dataclass
class Factor:
    """定义在 ``vars`` 上的离散因子。``table`` 的轴顺序与 ``vars`` 一致。"""

    vars: Tuple[str, ...]
    table: np.ndarray
    card: Dict[str, int]

    def __post_init__(self) -> None:
        if len(self.vars) != self.table.ndim:
            raise ValueError(f"变量数 {len(self.vars)} 与张量维数 {self.table.ndim} 不一致")

    def copy(self) -> "Factor":
        return Factor(self.vars, self.table.copy(), self.card)


def _align(f: Factor, target: Tuple[str, ...], card: Dict[str, int]) -> np.ndarray:
    """把因子张量重排为 ``target`` 的轴顺序，缺失变量补长度为 1 的轴。"""
    perm = [f.vars.index(v) for v in target if v in f.vars]
    t = f.table.transpose(perm) if perm else f.table
    shape: List[int] = []
    for v in target:
        shape.append(card[v] if v in f.vars else 1)
    return t.reshape(shape)


def multiply(f1: Factor, f2: Factor) -> Factor:
    """因子乘积（按变量名对齐后广播相乘）。"""
    card = {**f1.card, **f2.card}
    target = f1.vars + tuple(v for v in f2.vars if v not in f1.vars)
    return Factor(target, _align(f1, target, card) * _align(f2, target, card), card)


def sum_out(f: Factor, var: str) -> Factor:
    """对某变量求和（边缘化）。"""
    if var not in f.vars:
        return f
    axis = f.vars.index(var)
    return Factor(tuple(v for v in f.vars if v != var), f.table.sum(axis=axis), f.card)


def restrict(f: Factor, evidence: Dict[str, int]) -> Factor:
    """把证据变量固定到指定状态并从因子中消去该轴。"""
    ev = {k: v for k, v in evidence.items() if k in f.vars}
    if not ev:
        return f
    index: List[object] = []
    keep: List[str] = []
    for ax, v in enumerate(f.vars):
        if v in ev:
            index.append(ev[v])
        else:
            index.append(slice(None))
            keep.append(v)
    return Factor(tuple(keep), np.asarray(f.table[tuple(index)]), f.card)


# --------------------------------------------------------------------------------------
# 网络
# --------------------------------------------------------------------------------------
@dataclass
class BayesNet:
    """离散贝叶斯网络。

    ``cpt[node]`` 是形状为 ``(card[p1], ..., card[pk], card[node])`` 的数组，
    轴顺序严格等于 ``parents[node] + [node]``。
    """

    nodes: List[str] = field(default_factory=list)
    states: Dict[str, List[str]] = field(default_factory=dict)
    parents: Dict[str, List[str]] = field(default_factory=dict)
    cpt: Dict[str, np.ndarray] = field(default_factory=dict)

    # ---- 基本属性 ----
    def card(self, node: str) -> int:
        return len(self.states[node])

    @property
    def cards(self) -> Dict[str, int]:
        return {n: self.card(n) for n in self.nodes}

    def add_node(self, node: str, state_names: Sequence[str], parents: Sequence[str] = ()) -> None:
        self.nodes.append(node)
        self.states[node] = list(state_names)
        self.parents[node] = list(parents)

    def set_cpt(self, node: str, table) -> None:
        arr = np.asarray(table, dtype=float)
        expect = tuple(self.card(p) for p in self.parents[node]) + (self.card(node),)
        if arr.shape != expect:
            raise ValueError(f"{node} 的 CPT 形状应为 {expect}，实际 {arr.shape}")
        if np.any(arr < 0):
            raise ValueError(f"{node} 的 CPT 含负概率")
        s = arr.sum(axis=-1, keepdims=True)
        if np.any(s <= 0):
            raise ValueError(f"{node} 的 CPT 存在全零父配置")
        self.cpt[node] = arr / s  # 行归一化，保证和为 1

    def factor(self, node: str) -> Factor:
        return Factor(tuple(self.parents[node]) + (node,), self.cpt[node], self.cards)

    # ---- 结构 ----
    def topological_order(self) -> List[str]:
        return topological_order(self)

    def ancestors(self, node: str) -> set:
        out: set = set()
        stack = list(self.parents[node])
        while stack:
            cur = stack.pop()
            if cur in out:
                continue
            out.add(cur)
            stack.extend(self.parents[cur])
        return out

    def check_acyclic(self) -> bool:
        try:
            topological_order(self)
            return True
        except ValueError:
            return False

    # ---- 采样 ----
    def sample(self, n: int, rng: Optional[np.random.Generator] = None, evidence: Optional[Dict[str, int]] = None):
        """按拓扑序祖先采样；给出的证据节点被强制为观测值。"""
        rng = rng or np.random.default_rng(0)
        evidence = evidence or {}
        order = self.topological_order()
        samples: Dict[str, np.ndarray] = {}
        for node in order:
            if node in evidence:
                samples[node] = np.full(n, evidence[node], dtype=int)
                continue
            par = self.parents[node]
            if par:
                idx = tuple(samples[p] for p in par)
                probs = self.cpt[node][idx]  # (n, card(node))
            else:
                probs = np.broadcast_to(self.cpt[node], (n, self.card(node)))
            cum = np.cumsum(probs, axis=1)
            u = rng.random((n, 1)) * cum[:, -1:]
            samples[node] = (u > cum).sum(axis=1).clip(0, self.card(node) - 1)
        return samples

    def log_likelihood_params(self) -> float:
        """参数先验项（用于结构选择时惩罚过大表格）：表格参数总数。"""
        return float(sum(int(np.prod(self.cpt[n].shape)) for n in self.nodes))


def topological_order(bn: BayesNet) -> List[str]:
    """Kahn 拓扑排序；存在环时抛异常。"""
    indeg = {n: 0 for n in bn.nodes}
    children: Dict[str, List[str]] = {n: [] for n in bn.nodes}
    for n in bn.nodes:
        for p in bn.parents[n]:
            indeg[n] += 1
            children[p].append(n)
    queue = [n for n in bn.nodes if indeg[n] == 0]
    out: List[str] = []
    while queue:
        cur = queue.pop(0)
        out.append(cur)
        for ch in children[cur]:
            indeg[ch] -= 1
            if indeg[ch] == 0:
                queue.append(ch)
    if len(out) != len(bn.nodes):
        raise ValueError("贝叶斯网络存在有向环，无法拓扑排序")
    return out


# --------------------------------------------------------------------------------------
# 精确推理：变量消元
# --------------------------------------------------------------------------------------
def _interaction_graph(bn: BayesNet, query: Sequence[str], evidence: Dict[str, int]) -> Dict[str, set]:
    g: Dict[str, set] = {n: set() for n in bn.nodes if n not in evidence}
    for n in bn.nodes:
        scope = [v for v in bn.parents[n] + [n] if v not in evidence]
        for i in range(len(scope)):
            for j in range(i + 1, len(scope)):
                g[scope[i]].add(scope[j])
                g[scope[j]].add(scope[i])
    return g


def greedy_ordering(bn: BayesNet, query: Sequence[str], evidence: Dict[str, int]) -> List[str]:
    """贪心最小填充（min-fill）消元序，用于压低变量消元的中间因子规模。"""
    g = _interaction_graph(bn, query, evidence)
    protect = set(query)
    order: List[str] = []
    remaining = set(g.keys()) - protect
    while remaining:
        best, best_cost = None, None
        for v in remaining:
            nb = g[v]
            # 填充代价：邻居对之间需要新增的边数
            cost = 0
            nbl = list(nb)
            for i in range(len(nbl)):
                for j in range(i + 1, len(nbl)):
                    if nbl[j] not in g[nbl[i]]:
                        cost += 1
            cost += len(nb)  # 略微偏好小团
            if best_cost is None or cost < best_cost or (cost == best_cost and v < best):
                best, best_cost = v, cost
        v = best
        nb = g[v]
        for a in nb:
            g[a].discard(v)
            for b in nb:
                if b != a:
                    g[a].add(b)
        del g[v]
        order.append(v)
        remaining.discard(v)
    return order


def variable_elimination(
    bn: BayesNet,
    query: Sequence[str],
    evidence: Optional[Dict[str, int]] = None,
    order: Optional[Sequence[str]] = None,
) -> Factor:
    """精确后验计算（变量消元）。返回归一化因子（轴顺序为 ``query``）。"""
    evidence = evidence or {}
    q = tuple(query)
    factors = [restrict(bn.factor(n), evidence) for n in bn.nodes]
    factors = [f for f in factors if f.vars]

    elim_vars = [v for v in (order or greedy_ordering(bn, q, evidence)) if v not in q and v not in evidence]
    for v in elim_vars:
        involved = [f for f in factors if v in f.vars]
        if not involved:
            continue
        factors = [f for f in factors if v not in f.vars]
        prod = reduce(multiply, involved)
        factors.append(sum_out(prod, v))

    if not factors:
        raise ValueError("消元后无因子剩余")
    prod = reduce(multiply, factors)
    if set(q) != set(prod.vars):
        # 补全缺失的查询轴
        missing = [v for v in q if v not in prod.vars]
        for v in missing:
            prod = Factor(prod.vars + (v,), np.repeat(prod.table[..., None], bn.card(v), axis=-1), bn.cards)
    prod = Factor(q, _align(prod, q, bn.cards), bn.cards)
    total = prod.table.sum()
    if total <= 0:
        raise ValueError("证据的似然为零")
    return Factor(q, prod.table / total, bn.cards)


def posterior(bn: BayesNet, var: str, evidence: Optional[Dict[str, int]] = None) -> np.ndarray:
    """单变量后验分布（一维数组）。"""
    return variable_elimination(bn, [var], evidence).table


# --------------------------------------------------------------------------------------
# 近似推理：似然加权
# --------------------------------------------------------------------------------------
def likelihood_weighting(
    bn: BayesNet,
    query: str,
    evidence: Optional[Dict[str, int]] = None,
    n_samples: int = 2000,
    seed: int = 0,
) -> Tuple[np.ndarray, float]:
    """似然加权采样。返回 ``(后验分布, 有效样本率 ESS/N)``。

    与精确推理的对比是 E3 实验的核心：精度随样本数以 O(1/√N) 收敛，
    但单次采样代价与树宽无关，因此在树宽大的网络上更有优势。
    """
    evidence = evidence or {}
    rng = np.random.default_rng(seed)
    order = bn.topological_order()
    k = bn.card(query)
    counts = np.zeros(k)
    total_w = 0.0
    sq_w = 0.0

    for _ in range(n_samples):
        w = 1.0
        assign: Dict[str, int] = {}
        for node in order:
            if node in evidence:
                v = evidence[node]
                assign[node] = v
                par = bn.parents[node]
                p = float(bn.cpt[node][tuple(assign[q2] for q2 in par) + (v,)])
                w *= p
            else:
                par = bn.parents[node]
                probs = bn.cpt[node][tuple(assign[q2] for q2 in par)] if par else bn.cpt[node]
                assign[node] = int(rng.choice(len(probs), p=probs))
        if w <= 0:
            continue
        counts[assign[query]] += w
        total_w += w
        sq_w += w * w

    if total_w <= 0:
        return np.ones(k) / k, 0.0
    ess = (total_w * total_w) / max(sq_w, 1e-12) / n_samples
    return counts / total_w, ess


# --------------------------------------------------------------------------------------
# 度量
# --------------------------------------------------------------------------------------
def kl_divergence(p: np.ndarray, q: np.ndarray, eps: float = 1e-12) -> float:
    """离散 KL 散度 D(p‖q)。"""
    p = np.asarray(p, dtype=float).ravel()
    q = np.asarray(q, dtype=float).ravel()
    p = p / max(p.sum(), eps)
    q = q / max(q.sum(), eps)
    return float(np.sum(p * np.log((p + eps) / (q + eps))))
