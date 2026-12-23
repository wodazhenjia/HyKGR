"""D-S 证据理论：信度函数（mass）、信度/似然、冲突度量。

表示约定
--------
辨识框架 Θ 的幂集用 ``frozenset`` 表示，例如 ``frozenset({"probe","lateral"})``；
空集 ``frozenset()`` 的 mass 恒为 0（正规信度函数）。

核心量
------
* 基本可信度分配 ``m(A)``，满足 ``Σ m(A) = 1`` 且 ``m(∅)=0``；
* 信度函数 ``Bel(A) = Σ_{B⊆A} m(B)``；
* 似然函数 ``Pl(A) = Σ_{B∩A≠∅} m(B)``，``[Bel, Pl]`` 即证据给出的信度区间；
* 冲突系数 ``K = Σ_{B∩C=∅} m₁(B)m₂(C)``；
* Jousselme 距离（用于冲突度加权与证据修正）：

    d(m₁,m₂) = sqrt( ½ (m₁-m₂)ᵀ D (m₁-m₂) ),  D(A,B) = |A∩B| / |A∪B|

这套量构成报告中"冲突证据修正"实验的全部基础设施。
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple

import numpy as np

__all__ = ["Mass", "power_set", "jousselme_distance", "conflict_matrix", "pignistic"]

Focal = FrozenSet[str]


def power_set(theta: Sequence[str]) -> List[Focal]:
    """返回 Θ 的幂集（按基数、字典序排列，保证输出可复现）。"""
    th = list(theta)
    out: List[Focal] = []
    for r in range(len(th) + 1):
        for comb in itertools.combinations(th, r):
            out.append(frozenset(comb))
    return out


@dataclass
class Mass:
    """Θ 上的一个基本可信度分配。"""

    theta: Tuple[str, ...]
    m: Dict[Focal, float] = field(default_factory=dict)

    # ---- 构造 ----
    @staticmethod
    def simple_support(theta: Sequence[str], dist: Sequence[float], reliability: float) -> "Mass":
        """由"单点支持 + 全局无知"构造 BPA（最常用的可分析形式）。

        ``m({h}) = α · p_h``，``m(Θ) = 1 - α``。
        其中 α 是传感器可靠度，1-α 即对结论的无知程度。
        """
        if not (0.0 <= reliability <= 1.0):
            raise ValueError("reliability 必须在 [0,1]")
        p = np.asarray(dist, dtype=float)
        p = p / max(p.sum(), 1e-12)
        th = tuple(theta)
        m: Dict[Focal, float] = {}
        for h, ph in zip(th, p):
            if ph > 0:
                m[frozenset((h,))] = reliability * float(ph)
        if reliability < 1.0:
            m[frozenset(th)] = 1.0 - reliability
        return Mass(th, m)

    # ---- 正规化 ----
    def normalized(self) -> "Mass":
        tot = sum(self.m.values())
        if tot <= 0:
            return Mass(self.theta, {frozenset(self.theta): 1.0})
        return Mass(self.theta, {k: v / tot for k, v in self.m.items() if v > 0})

    def prune(self, eps: float = 1e-12) -> "Mass":
        return Mass(self.theta, {k: v for k, v in self.m.items() if v > eps})

    @property
    def focal(self) -> List[Focal]:
        return [k for k, v in sorted(self.m.items(), key=lambda kv: (-kv[1], len(kv[0]))) if v > 0]

    # ---- 基本运算 ----
    def belief(self, a: Focal) -> float:
        return float(sum(v for k, v in self.m.items() if k <= a))

    def plausibility(self, a: Focal) -> float:
        return float(sum(v for k, v in self.m.items() if k & a))

    def belief_all(self) -> Dict[Focal, float]:
        return {k: self.belief(k) for k in self.m if len(k) == 1}

    def pignistic(self) -> Dict[str, float]:
        """Pignistic 概率变换：把多元焦元的 mass 平均分给其中各元素。

        决策时用 pignistic 概率比用 Bel 更稳健（Smets 的经典结论）。
        """
        out = {h: 0.0 for h in self.theta}
        for k, v in self.m.items():
            if not k:
                continue
            share = v / len(k)
            for h in k:
                out[h] += share
        tot = sum(out.values())
        if tot > 0:
            out = {k: v / tot for k, v in out.items()}
        return out

    def decide(self) -> str:
        """按 pignistic 概率取最大后验假设。"""
        p = self.pignistic()
        return max(p.items(), key=lambda kv: kv[1])[0]

    def ignorance(self) -> float:
        return float(self.m.get(frozenset(self.theta), 0.0))

    def as_vector(self, universe: Optional[Sequence[Focal]] = None) -> Tuple[np.ndarray, List[Focal]]:
        universe = list(universe) if universe is not None else power_set(self.theta)
        return np.asarray([self.m.get(k, 0.0) for k in universe], dtype=float), list(universe)

    def __repr__(self) -> str:  # pragma: no cover
        parts = [f"{set(k) or '∅'}:{v:.3f}" for k, v in sorted(self.m.items(), key=lambda kv: -kv[1]) if v > 0]
        return "Mass(" + ", ".join(parts) + ")"


# --------------------------------------------------------------------------------------
# 冲突与距离
# --------------------------------------------------------------------------------------
def conflict(m1: Mass, m2: Mass) -> float:
    """Dempster 冲突系数 K。"""
    k = 0.0
    for a, va in m1.m.items():
        for b, vb in m2.m.items():
            if not (a & b):
                k += va * vb
    return float(k)


def jousselme_distance(m1: Mass, m2: Mass) -> float:
    """Jousselme 证据距离（0 表示完全一致，1 表示完全冲突）。"""
    universe = power_set(m1.theta)
    v1, _ = m1.as_vector(universe)
    v2, _ = m2.as_vector(universe)
    n = len(universe)
    d = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            a, b = universe[i], universe[j]
            union = a | b
            d[i, j] = len(a & b) / len(union) if union else 1.0
    diff = v1 - v2
    val = float(diff @ d @ diff)
    return float(math.sqrt(max(0.0, 0.5 * val)))


def conflict_matrix(masses: Sequence[Mass]) -> np.ndarray:
    """两两冲突（Jousselme 距离）矩阵。"""
    n = len(masses)
    M = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            d = jousselme_distance(masses[i], masses[j])
            M[i, j] = M[j, i] = d
    return M


def pignistic(m: Mass) -> Dict[str, float]:
    return m.pignistic()
