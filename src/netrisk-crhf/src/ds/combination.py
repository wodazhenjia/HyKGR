"""D-S 证据组合规则：Dempster、Yager、Murphy、Jousselme 加权、PCR5 与本文的 AWCR。

为什么需要这么多规则？
----------------------
Dempster 组合规则在**高冲突**证据下会给出反直觉结论（著名的 Zadeh 悖论）：
两条几乎完全否定的证据融合后，反而把全部信任压到第三个假设上。
这是 D-S 理论最著名的缺陷，也是本作业"进阶优化层"的着力点。

各规则的思想
------------
* **Dempster**：冲突质量按比例归一化给非空交集——冲突信息被"抹平"，
  正是悖论的来源；
* **Yager**：把冲突质量整体划给 Θ（完全无知）——安全但过于保守；
* **Murphy**：先对 n 条证据做算术平均，再做 n-1 次 Dempster——用平均消除冲突；
* **Jousselme 加权**：用证据距离衡量"离群程度"，给离群证据低权重；
* **PCR5**：把局部冲突按来源 mass 比例**部分**重分配回产生冲突的焦元，
  保留冲突中各方的局部可信度，这在工程上表现最稳；
* **AWCR**（本文提出）：自适应冲突度加权 + PCR5 重分配。

    w_i = softmax_i( -γ · s_i ),  s_i = Σ_j d(i,j)
    m̄  = Σ_i w_i m_i
    m_out = PCR5( ... PCR5( PCR5(m̄, m_1), m_2) ... )

与 Jousselme 加权相比，AWCR 的差异在于：
(1) 用 softmax 而非倒数归一化，权重随冲突呈指数衰减，对极端离群证据抑制更强；
(2) 加权平均后**再做 PCR5 重分配**，避免平均操作把局部冲突"稀释"为全局无知。
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

import numpy as np

from .mass import Focal, Mass, conflict, conflict_matrix, jousselme_distance, power_set

__all__ = [
    "dempster",
    "yager",
    "murphy",
    "jousselme_weighted",
    "pcr5",
    "pcr5_n",
    "awcr",
    "combine",
    "RULES",
]


# --------------------------------------------------------------------------------------
# 二元组合
# --------------------------------------------------------------------------------------
def dempster(m1: Mass, m2: Mass) -> Mass:
    """Dempster 组合规则（带冲突归一化）。"""
    out: Dict[Focal, float] = {}
    for a, va in m1.m.items():
        for b, vb in m2.m.items():
            c = a & b
            if not c:
                continue
            out[c] = out.get(c, 0.0) + va * vb
    tot = sum(out.values())
    if tot <= 0:
        # 完全冲突：退化为全局无知（避免除零，且语义上"无信息"）
        return Mass(m1.theta, {frozenset(m1.theta): 1.0})
    return Mass(m1.theta, {k: v / tot for k, v in out.items()})


def yager(m1: Mass, m2: Mass) -> Mass:
    """Yager 规则：冲突质量全部划给 Θ。"""
    out: Dict[Focal, float] = {}
    theta = frozenset(m1.theta)
    k = 0.0
    for a, va in m1.m.items():
        for b, vb in m2.m.items():
            c = a & b
            if not c:
                k += va * vb
                continue
            out[c] = out.get(c, 0.0) + va * vb
    if k > 0:
        out[theta] = out.get(theta, 0.0) + k
    return Mass(m1.theta, out).normalized()


def _average(masses: Sequence[Mass]) -> Mass:
    """证据平均（Murphy 与加权规则的基础操作）。"""
    acc: Dict[Focal, float] = {}
    for m in masses:
        for k, v in m.m.items():
            acc[k] = acc.get(k, 0.0) + v
    n = len(masses)
    return Mass(masses[0].theta, {k: v / n for k, v in acc.items()}).normalized()


def murphy(masses: Sequence[Mass]) -> Mass:
    """Murphy 平均法：先平均，再自组合 n-1 次。"""
    m = _average(masses)
    out = m
    for _ in range(len(masses) - 1):
        out = dempster(out, m)
    return out


def _weights_from_distances(M: np.ndarray) -> np.ndarray:
    """倒数归一化权重（Jousselme / 经典冲突加权做法）。"""
    s = M.sum(axis=1)
    s = np.where(s <= 1e-12, 1e-12, s)
    w = 1.0 / s
    return w / w.sum()


def _weighted_average(masses: Sequence[Mass], w: np.ndarray) -> Mass:
    acc: Dict[Focal, float] = {}
    for wi, m in zip(w, masses):
        for k, v in m.m.items():
            acc[k] = acc.get(k, 0.0) + wi * v
    return Mass(masses[0].theta, acc).normalized()


def jousselme_weighted(masses: Sequence[Mass]) -> Mass:
    """Jousselme 距离加权融合：越离群权重越低，然后 Dempster 组合。"""
    M = conflict_matrix(masses)
    w = _weights_from_distances(M)
    ma = _weighted_average(masses, w)
    out = ma
    for _ in range(len(masses) - 1):
        out = dempster(out, ma)
    return out


# --------------------------------------------------------------------------------------
# PCR5
# --------------------------------------------------------------------------------------
def pcr5(m1: Mass, m2: Mass) -> Mass:
    """PCR5：比例冲突重分配（Proportional Conflict Redistribution rule 5）。"""
    out: Dict[Focal, float] = {}
    # 1) 合取（无冲突归一化）
    for a, va in m1.m.items():
        for b, vb in m2.m.items():
            c = a & b
            if not c:
                continue
            out[c] = out.get(c, 0.0) + va * vb

    # 2) 冲突按比例重分配回参与冲突的焦元
    for a, va in m1.m.items():
        for b, vb in m2.m.items():
            if a & b:
                continue
            denom = va + vb
            if denom <= 0:
                continue
            share = (va * vb) / denom
            if a:
                out[a] = out.get(a, 0.0) + share
            if b:
                out[b] = out.get(b, 0.0) + share

    return Mass(m1.theta, out).normalized()


def pcr5_n(masses: Sequence[Mass]) -> Mass:
    """多源 PCR5：两两递推。"""
    out = masses[0]
    for m in masses[1:]:
        out = pcr5(out, m)
    return out


# --------------------------------------------------------------------------------------
# 本文提出：AWCR
# --------------------------------------------------------------------------------------
def awcr(masses: Sequence[Mass], gamma: float = 3.0) -> Mass:
    """Adaptive Weighted Conflict Redistribution (AWCR)。

    步骤
    ----
    1. 计算两两 Jousselme 距离矩阵 D；
    2. 每个证据的"离群度" s_i = Σ_j D_ij，权重 w_i ∝ exp(-γ·s_i/ŝ)（softmax 形式）；
    3. 加权平均得 m̄；
    4. 用 PCR5 把 m̄ 与各原始证据逐条融合，把残余局部冲突按比例重分配。

    ``γ`` 控制对离群证据的抑制强度：γ=0 退化为 Murphy 平均 + PCR5，
    γ 越大越倾向丢弃离群证据。报告 5.5 节给出 γ 的敏感性曲线。
    """
    M = conflict_matrix(masses)
    s = M.sum(axis=1)
    scale = float(s.mean()) if s.mean() > 1e-12 else 1.0
    z = -gamma * (s / scale)
    z = z - z.max()
    w = np.exp(z)
    w = w / w.sum()
    ma = _weighted_average(masses, w)

    out = ma
    for m in masses:
        out = pcr5(out, m)
    return out


# --------------------------------------------------------------------------------------
# 统一入口
# --------------------------------------------------------------------------------------
RULES = {
    "Dempster": lambda ms: _fold(ms, dempster),
    "Yager": lambda ms: _fold(ms, yager),
    "Murphy": murphy,
    "Jousselme": jousselme_weighted,
    "PCR5": pcr5_n,
    "AWCR": awcr,
}


def _fold(masses: Sequence[Mass], rule) -> Mass:
    out = masses[0]
    for m in masses[1:]:
        out = rule(out, m)
    return out


def combine(masses: Sequence[Mass], rule: str = "Dempster") -> Mass:
    """按名称调用组合规则。"""
    if rule not in RULES:
        raise ValueError(f"未知组合规则 {rule}，可选: {list(RULES)}")
    return RULES[rule](list(masses))
