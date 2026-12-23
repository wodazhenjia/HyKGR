"""贝叶斯网络参数学习：专家参数 vs 数据驱动标定。

三条技术路线（对应报告"进阶优化层"的不确定性推理优化）
------------------------------------------------------
1. **专家 CPT**：由 :mod:`src.scenario.risknet` 的逻辑斯蒂权重给出；
2. **MLE + Dirichlet 平滑**：直接从案例统计共现次数，避免零概率；
3. **结构选择 + 再标定**：用 BIC 在若干候选父集上择优，缓解"专家结构可能错误"
   的问题。

为什么不用完整 EM？
-------------------
完整 EM 需要在内层反复做精确推理（每轮 O(N·2^w)），在 1500 条案例 × 十余轮迭代下
代价过高，而收益在本任务上有限（数据完整、无缺失）。因此这里采用
**数据完整时的闭式 MLE（等价于 EM 的第一轮）**，并在报告"不足与展望"中
把缺失数据下的 EM 列为后续工作——这是诚实且有依据的取舍。
"""

from __future__ import annotations

import itertools
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..prob.bayesnet import BayesNet

__all__ = ["fit_cpt_mle", "fit_network", "bic_score", "select_parents", "cases_to_samples"]

DEF_DIRICHLET = 1.0


#: 攻击阶段 → 各潜变量节点的取值（用于把阶段标签"投影"到网络节点上做参数标定）
_STAGE_TO_NODES = {
    "probe": dict(probe=1, foothold=0, lateral=0, privesc=0, domain_admin=0, data_leak=0),
    "lateral": dict(probe=1, foothold=1, lateral=1, privesc=0, domain_admin=0, data_leak=0),
    "privesc": dict(probe=1, foothold=1, lateral=1, privesc=1, domain_admin=0, data_leak=0),
    "exfil": dict(probe=1, foothold=1, lateral=1, privesc=1, domain_admin=1, data_leak=1),
    "normal": dict(probe=0, foothold=0, lateral=0, privesc=0, domain_admin=0, data_leak=0),
}


def cases_to_samples(cases) -> Dict[str, np.ndarray]:
    """把案例集转换为贝叶斯网络各节点的取值表（用于 CPT 标定）。

    观测节点直接取自案例；潜变量节点由**真值阶段**按攻击链前缀关系投影得到。
    这等价于"有标注数据下的有监督参数估计"，是 BN 参数学习最常见的设定。
    """
    from ..evidence.dataset import STAGES  # 局部导入避免循环

    n = len(cases)
    out: Dict[str, np.ndarray] = {
        "scan": np.asarray([c.scan for c in cases], dtype=int),
        "traffic_anomaly": np.asarray([c.traffic_anomaly for c in cases], dtype=int),
        "anomaly_login": np.asarray([c.anomaly_login for c in cases], dtype=int),
        "vuln_scan_hit": np.asarray([c.vuln_scan_hit for c in cases], dtype=int),
        "cvss_high": np.asarray([c.cvss_high for c in cases], dtype=int),
        "ids_alert": np.asarray([c.ids_alert for c in cases], dtype=int),
        "probe": np.zeros(n, dtype=int),
        "foothold": np.zeros(n, dtype=int),
        "lateral": np.zeros(n, dtype=int),
        "privesc": np.zeros(n, dtype=int),
        "domain_admin": np.zeros(n, dtype=int),
        "data_leak": np.zeros(n, dtype=int),
        "service_down": np.zeros(n, dtype=int),
        "compliance": np.zeros(n, dtype=int),
    }
    for i, c in enumerate(cases):
        m = _STAGE_TO_NODES.get(c.true_stage, _STAGE_TO_NODES["normal"])
        for k, v in m.items():
            out[k][i] = v
        out["service_down"][i] = 1 if c.traffic_anomaly else 0
        out["compliance"][i] = 1 if (out["data_leak"][i] or out["service_down"][i]) else 0
    return out


def fit_cpt_mle(
    bn: BayesNet,
    samples: Dict[str, np.ndarray],
    node: str,
    alpha: float = DEF_DIRICHLET,
) -> np.ndarray:
    """用计数 + Dirichlet 先验估计某一个节点的 CPT。"""
    parents = bn.parents[node]
    shape = tuple(bn.card(p) for p in parents) + (bn.card(node),)
    counts = np.full(shape, alpha, dtype=float)  # α=1 即 Laplace 平滑

    vals = samples[node]
    if parents:
        idx = tuple(samples[p] for p in parents) + (vals,)
    else:
        idx = (vals,)
    np.add.at(counts, idx, 1.0)

    row = counts.sum(axis=-1, keepdims=True)
    return counts / np.maximum(row, 1e-12)


def fit_network(
    bn: BayesNet,
    samples: Dict[str, np.ndarray],
    alpha: float = DEF_DIRICHLET,
) -> BayesNet:
    """返回 CPT 被数据重新标定后的网络副本。"""
    import copy

    out = copy.deepcopy(bn)
    for node in out.nodes:
        out.set_cpt(node, fit_cpt_mle(bn, samples, node, alpha))
    return out


def _log_likelihood(bn: BayesNet, samples: Dict[str, np.ndarray]) -> float:
    n = len(next(iter(samples.values())))
    ll = 0.0
    for node in bn.nodes:
        parents = bn.parents[node]
        vals = samples[node]
        if parents:
            idx = tuple(samples[p] for p in parents) + (vals,)
        else:
            idx = (vals,)
        p = bn.cpt[node][idx]
        ll += float(np.sum(np.log(np.maximum(p, 1e-12))))
    return ll


def bic_score(bn: BayesNet, samples: Dict[str, np.ndarray]) -> float:
    """BIC = logL - (k/2)·ln(N)。衡量结构与参数的性价比。"""
    n = len(next(iter(samples.values())))
    k = bn.log_likelihood_params()
    return _log_likelihood(bn, samples) - 0.5 * k * np.log(max(n, 2))


def select_parents(
    bn: BayesNet,
    node: str,
    samples: Dict[str, np.ndarray],
    candidates: Sequence[str],
    max_parents: int = 2,
    alpha: float = DEF_DIRICHLET,
) -> Tuple[List[str], float]:
    """在候选父节点集合上做 BIC 贪心搜索，返回最优父集与得分。"""
    import copy

    best_parents: List[str] = []
    best_score = -np.inf
    for r in range(0, max_parents + 1):
        for combo in itertools.combinations(candidates, r):
            trial = copy.deepcopy(bn)
            trial.parents[node] = list(combo)
            try:
                trial.set_cpt(node, fit_cpt_mle(bn, samples, node, alpha))
            except ValueError:
                continue
            # 按新父集重算 CPT
            tmp = copy.deepcopy(bn)
            tmp.parents[node] = list(combo)
            shape = tuple(bn.card(p) for p in combo) + (bn.card(node),)
            counts = np.full(shape, alpha, dtype=float)
            parents = list(combo)
            if parents:
                idx = tuple(samples[p] for p in parents) + (samples[node],)
            else:
                idx = (samples[node],)
            np.add.at(counts, idx, 1.0)
            counts = counts / np.maximum(counts.sum(axis=-1, keepdims=True), 1e-12)
            try:
                trial.set_cpt(node, counts)
            except ValueError:
                continue
            s = bic_score(trial, samples)
            if s > best_score:
                best_score, best_parents = s, list(combo)
    return best_parents, float(best_score)
