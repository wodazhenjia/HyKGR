"""Campus-Net 风险传播贝叶斯网络（结构 + 专家 CPT）。

网络语义：从可观测的攻击迹象（观测层）推断攻击推进阶段与业务后果（结果层）。

    观测层        ids_alert   scan   traffic_anomaly   anomaly_login   vuln_scan_hit   cvss_high
                     │         │            │                │              │            │
    推进层                       probe ──→ foothold ──→ lateral ──→ privesc ──→ domain_admin
                                              │                        │            │
    结果层                              service_down ←─────────────── data_leak ←──────┘
                                                                        │
                                                                    compliance

CPT 参数化方式
--------------
除 ``ids_alert``（3 状态）外全部为二值节点。条件概率由**逻辑斯蒂模型**给出：

    P(node = 1 | pa) = σ(b + Σ_i w_i · pa_i)

这是一种"软 Noisy-OR"，好处有三：
1. 参数少且可解释，便于做敏感性分析（扰动 w 即扰动 CPT）；
2. 单调性天然成立（父节点取 1 只会提高子节点概率），符合安全语义；
3. 可以从数据反推 w（见 :mod:`src.prob.learn`），天然支持"专家参数 vs 学习参数"对比。

所有数值为先验设定，取值参考 CVSS v3.1 的利用难度分级与行业经验报告，
在报告 3.5 节给出逐条依据。
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np

from ..prob.bayesnet import BayesNet

__all__ = ["NODES", "build_risknet", "EXPERT_WEIGHTS", "OBS_NODES", "STAGE_NODES", "OUTCOME_NODES"]


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


#: 逻辑斯蒂权重：b 为偏置，w 为各父节点的贡献。分模块给出便于逐项标定与扰动。
EXPERT_WEIGHTS: Dict[str, Dict[str, object]] = {
    # ---- 观测层（根节点，无条件概率） ----
    "scan": dict(b=-1.6),              # P(扫描)=0.17：日常扫描流量基础率
    "traffic_anomaly": dict(b=-1.2),   # P(流量异常)=0.23
    "anomaly_login": dict(b=-2.0),     # P(异常登录)=0.12
    "vuln_scan_hit": dict(b=-1.0),     # P(漏洞扫描命中)=0.27
    "cvss_high": dict(b=-0.85),        # P(存在 CVSS≥9.0 漏洞)=0.30，由 NVD 分布标定
    # ---- 推进层 ----
    "probe": dict(b=-2.6, w={"scan": 2.2, "vuln_scan_hit": 1.4, "traffic_anomaly": 1.2}),
    "foothold": dict(b=-3.2, w={"probe": 2.4, "cvss_high": 1.6, "vuln_scan_hit": 1.1}),
    "lateral": dict(b=-3.0, w={"foothold": 2.2, "anomaly_login": 1.8}),
    "privesc": dict(b=-2.8, w={"lateral": 2.0, "cvss_high": 1.5, "vuln_scan_hit": 0.9}),
    "domain_admin": dict(b=-3.4, w={"privesc": 2.6, "lateral": 1.2}),
    # ---- 结果层 ----
    "data_leak": dict(b=-3.6, w={"domain_admin": 3.0, "privesc": 1.8}),
    "service_down": dict(b=-2.9, w={"foothold": 1.4, "lateral": 1.6, "traffic_anomaly": 1.5}),
    "compliance": dict(b=-2.4, w={"data_leak": 2.6, "service_down": 1.4}),
}

#: 结构：节点 → 父节点列表
STRUCT: Dict[str, List[str]] = {
    "scan": [],
    "traffic_anomaly": [],
    "anomaly_login": [],
    "vuln_scan_hit": [],
    "cvss_high": [],
    "ids_alert": ["scan", "traffic_anomaly", "anomaly_login", "vuln_scan_hit"],
    "probe": ["scan", "vuln_scan_hit", "traffic_anomaly"],
    "foothold": ["probe", "cvss_high", "vuln_scan_hit"],
    "lateral": ["foothold", "anomaly_login"],
    "privesc": ["lateral", "cvss_high", "vuln_scan_hit"],
    "domain_admin": ["privesc", "lateral"],
    "data_leak": ["domain_admin", "privesc"],
    "service_down": ["foothold", "lateral", "traffic_anomaly"],
    "compliance": ["data_leak", "service_down"],
}

#: 节点顺序（构造时按此顺序，保证拓扑合法）
NODES: List[str] = list(STRUCT.keys())

OBS_NODES: List[str] = ["scan", "traffic_anomaly", "anomaly_login", "vuln_scan_hit", "cvss_high"]
STAGE_NODES: List[str] = ["probe", "foothold", "lateral", "privesc", "domain_admin"]
OUTCOME_NODES: List[str] = ["data_leak", "service_down", "compliance"]

IDS_STATES: List[str] = ["none", "medium", "high"]


def _binary_cpt(node: str, parents: List[str], weights: Dict[str, object]) -> np.ndarray:
    """按逻辑斯蒂模型生成二值节点 CPT。"""
    b = float(weights.get("b", 0.0))
    w = weights.get("w", {}) or {}
    shape = tuple(2 for _ in parents) + (2,)
    table = np.zeros(shape, dtype=float)
    for idx in np.ndindex(shape[:-1]):
        logit = b
        for p, val in zip(parents, idx):
            logit += float(w.get(p, 0.0)) * int(val)
        p1 = _sigmoid(logit)
        table[idx + (1,)] = p1
        table[idx + (0,)] = 1.0 - p1
    return table


def _ids_alert_cpt(parents: List[str]) -> np.ndarray:
    """IDS 告警强度：3 状态，告警等级随触发的检测规则数上升。

    设定：每命中一个可疑信号，告警分布"右移"一格。
    这是对真实 IDS"多规则命中 → 告警升级"机制的最小可行建模。
    """
    shape = tuple(2 for _ in parents) + (3,)
    table = np.zeros(shape, dtype=float)
    for idx in np.ndindex(shape[:-1]):
        hits = sum(int(v) for v in idx)
        # 基础分布（无命中）
        probs = np.array([0.86, 0.11, 0.03])
        for _ in range(hits):
            # 每多命中一个信号：none 的比例乘 0.42 转移到 medium/high
            moved = probs[0] * 0.42
            probs[0] -= moved
            probs[1] += moved * 0.68
            probs[2] += moved * 0.32
        table[idx] = probs
    return table


def build_risknet(weights: Dict[str, Dict[str, object]] | None = None) -> BayesNet:
    """构造风险传播贝叶斯网络。``weights`` 可覆盖默认权重（用于敏感性实验）。"""
    w = EXPERT_WEIGHTS if weights is None else weights
    bn = BayesNet()
    for node in NODES:
        parents = STRUCT[node]
        if node == "ids_alert":
            bn.add_node(node, IDS_STATES, parents)
        else:
            bn.add_node(node, ["0", "1"], parents)

    for node in NODES:
        parents = STRUCT[node]
        if node == "ids_alert":
            bn.set_cpt(node, _ids_alert_cpt(parents))
        else:
            bn.set_cpt(node, _binary_cpt(node, parents, w[node]))

    if not bn.check_acyclic():
        raise ValueError("风险网络结构存在环")
    return bn


def perturb_weights(scale: float, seed: int = 0) -> Dict[str, Dict[str, object]]:
    """按比例随机扰动全部权重（用于参数敏感性实验）。"""
    rng = np.random.default_rng(seed)
    out: Dict[str, Dict[str, object]] = {}
    for node, cfg in EXPERT_WEIGHTS.items():
        new: Dict[str, object] = {"b": float(cfg.get("b", 0.0))}
        if scale:
            new["b"] = new["b"] * (1.0 + rng.uniform(-scale, scale))
        w = cfg.get("w")
        if w:
            new["w"] = {
                k: float(v) * (1.0 + rng.uniform(-scale, scale)) if scale else float(v)
                for k, v in dict(w).items()
            }
        out[node] = new
    return out
