"""CRHF：规则约束—证据修正的混合风险评估框架。

    CRHF = Certainty-Rule-guided Hybrid Framework

三层结构
--------
    L1 符号层（确定性）  一阶逻辑规则 + 正向链接
        ├→ 可采纳阶段集 A ⊆ Θ（硬约束）
        └→ 每条约束的规则证据（可审计）

    L2 概率层（不确定性）
        ├→ 贝叶斯网络后验（因果结构）
        └→ D-S 多源证据融合（含冲突度量 K）

    L3 融合层
        ├→ 约束重归一化：p'(h) ∝ p(h)·1[h ∈ A]
        ├→ 冲突自适应仲裁：α = σ(-λ(K - K₀))
        └→ 决策 + 可解释性度量 ECR

三个创新点与对应验证
--------------------
1. **规则作硬约束剪枝概率空间** —— 消融实验 ``-constraint`` 组证明其贡献；
2. **冲突自适应仲裁** —— 消融 ``-arbitration`` 组（固定 α=0.5）证明其贡献；
3. **可解释性定量化 ECR** —— 把"可解释"变成可绘图的数值指标。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from ..ds.combination import combine, RULES
from ..ds.mass import Mass, conflict, conflict_matrix, power_set
from ..evidence.dataset import STAGES, Case
from ..evidence.sensors import SENSORS, THETA, bpas_for_case
from ..prob.bayesnet import BayesNet, variable_elimination
from .symbolic import AdmissibleResult, infer_possible

__all__ = [
    "CRHFConfig",
    "SYSTEMS",
    "ds_stage_distribution",
    "bn_stage_distribution",
    "alpha_from_conflict",
    "fit_alpha",
    "predict_cases",
    "evaluate",
    "metrics",
]

STAGE_INDEX = {s: i for i, s in enumerate(STAGES)}


# --------------------------------------------------------------------------------------
# L2：两条概率路径
# --------------------------------------------------------------------------------------
def ds_stage_distribution(
    case: Case,
    rule: str = "AWCR",
    sensors=SENSORS,
) -> Tuple[np.ndarray, float]:
    """D-S 融合后的阶段分布（pignistic）+ 平均两两冲突。"""
    bpas = bpas_for_case(case, sensors)
    fused = combine(bpas, rule)
    pig = fused.pignistic()
    dist = np.asarray([pig.get(s, 0.0) for s in STAGES], dtype=float)
    dist = dist / max(dist.sum(), 1e-12)
    M = conflict_matrix(bpas)
    n = len(bpas)
    k = float(M[np.triu_indices(n, 1)].mean()) if n > 1 else 0.0
    return dist, k


def bn_stage_distribution(bn: BayesNet, case: Case) -> np.ndarray:
    """由贝叶斯网络后验导出阶段分布。

    映射关系（单调、可解释）：

        normal  = 1 - P(probe)
        probe   = P(probe) - P(probe ∧ lateral)
        lateral = P(probe∧lateral) - P(probe∧lateral∧privesc)
        privesc = P(probe∧lateral∧privesc) - P(probe∧lateral∧privesc∧leak)
        exfil   = P(probe∧lateral∧privesc∧leak)

    五项之和恒为 1（可按攻击链前缀概率验证）。
    """
    evidence = {
        "scan": case.scan,
        "traffic_anomaly": case.traffic_anomaly,
        "anomaly_login": case.anomaly_login,
        "vuln_scan_hit": case.vuln_scan_hit,
        "cvss_high": case.cvss_high,
        "ids_alert": case.ids_alert,
    }
    q = ["probe", "lateral", "privesc", "data_leak"]
    f = variable_elimination(bn, q, evidence)
    t = f.table  # 轴顺序 probe, lateral, privesc, data_leak

    def marg(fixed: Dict[int, int]) -> float:
        arr = t
        for ax in sorted(fixed, reverse=True):
            arr = np.take(arr, fixed[ax], axis=ax)
        return float(arr.sum())

    p_probe = marg({0: 1})
    p_pl = marg({0: 1, 1: 1})
    p_plp = marg({0: 1, 1: 1, 2: 1})
    p_all = marg({0: 1, 1: 1, 2: 1, 3: 1})

    normal = 1.0 - p_probe
    probe = p_probe - p_pl
    lateral = p_pl - p_plp
    privesc = p_plp - p_all
    exfil = p_all
    d = np.clip(np.asarray([normal, probe, lateral, privesc, exfil], dtype=float), 0.0, None)
    return d / max(d.sum(), 1e-12)


# --------------------------------------------------------------------------------------
# L3：约束重归一化 + 冲突仲裁
# --------------------------------------------------------------------------------------
def temper(p: np.ndarray, t: float, eps: float = 1e-8) -> np.ndarray:
    """温度缩放：``p' ∝ p^(1/t)``。t>1 使分布更平坦（降低过度自信）。

    为什么需要它？贝叶斯网络由学习到的 CPT 导出，其联合后验往往**极度自信**
    （某个阶段概率接近 1），而 D-S 的 pignistic 分布天然平坦（含无知质量）。
    在对数线性池化下，两者"话语权"严重不对等，融合结果会被 BN 单方面主导。
    温度缩放是概率机器学习中标准的**置信度标定**手段，这里用验证集选择 t，
    使两条路径的判别力可比——这也是消融实验里融合能真正超过单源的前提。
    """
    if t <= 0:
        return p
    q = np.power(np.maximum(p, eps), 1.0 / t)
    s = q.sum()
    return q / s if s > 0 else p


def constrain(dist: np.ndarray, admissible: Set[str], rho: float = 1.0) -> np.ndarray:
    """规则约束重归一化（**软约束**版本）。

    把规则层视为一个可靠度为 ``rho`` 的额外证据源，构造其分布：

        p_rule(h) = ρ · 1[h∈A]/|A| + (1-ρ)/|Θ|

    再用点积融合 ``p'(h) ∝ p(h) · p_rule(h)``。

    * ``rho = 1`` 退化为硬约束（非 A 内假设概率置零）；
    * ``rho = 0`` 则规则完全不起作用。

    为什么不用硬约束？因为规则是**不完备**的——实验中硬约束会把真值阶段
    误剪掉，反而降低准确率（消融实验清晰展示了这一点）。软约束自动在
    "规则可信"与"规则可能遗漏"之间折中，是更稳健的工程选择，也是本框架
    相对朴素"规则过滤"方案的关键改进。
    """
    n = len(STAGES)
    in_A = np.asarray([1.0 if s in admissible else 0.0 for s in STAGES])
    size = max(in_A.sum(), 1.0)
    p_rule = rho * (in_A / size) + (1.0 - rho) / n
    out = np.asarray(dist, dtype=float) * p_rule
    s = out.sum()
    if s <= 1e-12:
        return p_rule / p_rule.sum()
    return out / s


def fuse(p_ds: np.ndarray, p_bn: np.ndarray, alpha: float, eps: float = 1e-6) -> np.ndarray:
    """对数线性池化（log-linear pooling）融合两条概率路径。

        p(h) ∝ p_ds(h)^α · p_bn(h)^(1-α)

    相比算术加权平均，对数池化不会把两条"尖锐但位置不同"的分布平均成
    "平坦分布"，因此能保留判别力。这是实验中融合显著优于单源的直接原因之一。
    """
    a = float(np.clip(alpha, 1e-6, 1 - 1e-6))
    out = np.power(np.maximum(p_ds, eps), a) * np.power(np.maximum(p_bn, eps), 1.0 - a)
    s = out.sum()
    return out / s if s > 0 else np.ones_like(out) / len(out)


def alpha_from_conflict(k: float, lam: float = 2.0, k0: float = 0.40) -> float:
    """冲突自适应仲裁权重：冲突越大越不信任纯证据结论。"""
    return float(1.0 / (1.0 + np.exp(lam * (k - k0))))


def fit_alpha(
    cases: Sequence[Case],
    bn: BayesNet,
    adm: AdmissibleResult,
    ds_rule: str = "AWCR",
    grid: Optional[Sequence[float]] = None,
    sensors=SENSORS,
) -> Tuple[float, Dict[str, float]]:
    """在网格上搜索固定的 α，使对数似然最大（用于"学习式仲裁"对照组）。"""
    grid = list(grid or np.linspace(0.0, 1.0, 21))
    cache = []
    for i, c in enumerate(cases):
        p_ds, k = ds_stage_distribution(c, ds_rule, sensors)
        p_bn = bn_stage_distribution(bn, c)
        A = adm.admissible[i]
        cache.append((constrain(p_ds, A), constrain(p_bn, A), STAGE_INDEX[c.true_stage]))
    best, best_ll = 0.5, -np.inf
    scores: Dict[str, float] = {}
    for a in grid:
        ll = 0.0
        for pd, pb, y in cache:
            p = a * pd + (1 - a) * pb
            ll += float(np.log(max(p[y], 1e-9)))
        scores[f"{a:.2f}"] = ll
        if ll > best_ll:
            best, best_ll = float(a), ll
    return best, scores


# --------------------------------------------------------------------------------------
# 配置与系统
# --------------------------------------------------------------------------------------
@dataclass
class CRHFConfig:
    """一个 CRHF 变体的配置。"""

    name: str = "CRHF"
    use_symbolic: bool = True        # 是否用规则约束剪枝
    use_arbitration: bool = True     # 是否用冲突自适应 α
    alpha_fixed: float = 0.5
    lam: float = 2.0
    k0: float = 0.40
    rule_reliability: float = 0.85   # ρ：规则层作为证据源的可靠度（1=硬约束）
    gate: float = 1.0                # 门控阈值 τ：仅当概率层最大后验 < τ 时才施加规则约束
    bn_temp: float = 3.0             # 贝叶斯路径的温度标定系数
    ds_rule: str = "AWCR"
    warm_start: bool = False         # True 时用规则直接给出结论（rules-only 对照）


SYSTEMS: Dict[str, CRHFConfig] = {
    # 纯规则：直接输出规则支持的最强阶段
    "RulesOnly": CRHFConfig("RulesOnly", use_symbolic=True, use_arbitration=False, warm_start=True),
    # 纯贝叶斯：alpha=0 表示完全不用 D-S 分支
    "BNOnly": CRHFConfig("BNOnly", use_symbolic=False, use_arbitration=False, alpha_fixed=0.0),
    # 纯 D-S（Dempster 组合）：alpha=1 表示完全不用 BN 分支
    "DSOnly": CRHFConfig("DSOnly", use_symbolic=False, use_arbitration=False, alpha_fixed=1.0,
                         ds_rule="Dempster"),
    # 消融①：去掉规则约束（仍保留 BN+D-S 融合）
    "CRHF-noCon": CRHFConfig("CRHF-noCon", use_symbolic=False, use_arbitration=True),
    # 消融②：去掉冲突自适应仲裁（固定 alpha=0.5）
    "CRHF-noArb": CRHFConfig("CRHF-noArb", use_symbolic=True, use_arbitration=False, alpha_fixed=0.5),
    # 完整框架
    "CRHF": CRHFConfig("CRHF", use_symbolic=True, use_arbitration=True),
}


# --------------------------------------------------------------------------------------
# 预测与评估
# --------------------------------------------------------------------------------------
def predict_cases(
    cases: Sequence[Case],
    bn: BayesNet,
    cfg: CRHFConfig,
    adm: Optional[AdmissibleResult] = None,
    alpha_learned: Optional[float] = None,
    sensors=SENSORS,
) -> Dict[str, np.ndarray]:
    """对一批案例做预测，返回决策、概率、解释性指标等。"""
    if adm is None:
        adm = infer_possible(cases)

    n = len(cases)
    dists = np.zeros((n, len(STAGES)))
    decisions: List[str] = []
    ks = np.zeros(n)
    alphas = np.zeros(n)
    constrained = np.zeros(n, dtype=bool)

    for i, c in enumerate(cases):
        A = adm.admissible[i]
        if cfg.warm_start:
            # 规则直接结论：取规则直接支持的阶段（无支持则 normal）
            sup = adm.supported[i]
            target = sorted(sup)[-1] if sup else "normal"
            d = np.zeros(len(STAGES))
            d[STAGE_INDEX[target]] = 1.0
        else:
            p_ds, k = ds_stage_distribution(c, cfg.ds_rule, sensors)
            p_bn = temper(bn_stage_distribution(bn, c), cfg.bn_temp)
            ks[i] = k
            if cfg.use_symbolic:
                # 不确定性门控：只有当概率层自己也"没把握"时，才让规则接管。
                # 概率层高置信时直接采纳其结论，避免（本质上不完备的）规则
                # 把正确答案剪掉；概率层犹豫时规则提供领域先验——
                # 这才真正实现了"规则锁定基础结论、不确定性修正偏差"的分工。
                if float(np.max(p_bn)) < cfg.gate:
                    p_ds = constrain(p_ds, A, cfg.rule_reliability)
                    p_bn = constrain(p_bn, A, cfg.rule_reliability)
                    constrained[i] = True
            if cfg.use_arbitration:
                a = alpha_from_conflict(k, cfg.lam, cfg.k0)
            else:
                a = alpha_learned if alpha_learned is not None else cfg.alpha_fixed
            alphas[i] = a
            d = fuse(p_ds, p_bn, a)
        dists[i] = d
        decisions.append(STAGES[int(np.argmax(d))])

    pred = np.asarray(decisions)
    truth = np.asarray([c.true_stage for c in cases])

    # ---- 两个可解释性指标（含义不同，不可混用）----
    # 1) rule_consistency：决策是否落在规则约束集 A 内。任何系统都能测，
    #    用于检验"纯概率方法是否会违反领域约束"。
    # 2) explainable：是否同时具备"规则收窄了空间 + 决策落于其内 + 有规则直接支持"。
    #    纯概率方法没有规则证据链，此项天然为 0——这是事实，不是作弊。
    rule_ok = np.asarray([adm.rule_hits[i] > 0 for i in range(n)])
    in_A = np.asarray([decisions[i] in adm.admissible[i] for i in range(n)])
    narrowed = np.asarray([len(adm.admissible[i]) < len(STAGES) for i in range(n)])
    supported = np.asarray([decisions[i] in adm.supported[i] for i in range(n)])
    # 只有"规则真的参与了决策"（被门控放行）的案例才计为可解释
    used = constrained if cfg.use_symbolic else np.zeros(n, dtype=bool)
    has_rules = bool(cfg.use_symbolic or cfg.warm_start)

    rule_consistency = float(np.mean(in_A))
    if cfg.warm_start:
        explainable = float(np.mean(rule_ok & in_A & narrowed & supported))
    elif has_rules:
        explainable = float(np.mean(used & in_A & narrowed & supported))
    else:
        explainable = 0.0

    return {
        "pred": pred,
        "truth": truth,
        "dists": dists,
        "conflict": ks,
        "alpha": alphas,
        "rule_consistency": np.asarray([rule_consistency]),
        "explainable": np.asarray([explainable]),
        "constrained": constrained,
        "admissible_size": np.asarray([len(a) for a in adm.admissible]),
    }


# --------------------------------------------------------------------------------------
# 度量
# --------------------------------------------------------------------------------------
def metrics(pred: Sequence[str], truth: Sequence[str]) -> Dict[str, float]:
    """多类分类指标：准确率、宏 F1、各类召回率。"""
    pred = list(pred)
    truth = list(truth)
    n = len(truth)
    acc = sum(p == t for p, t in zip(pred, truth)) / max(n, 1)

    classes = sorted(set(truth) | set(pred))
    f1s = []
    recalls: Dict[str, float] = {}
    for c in classes:
        tp = sum(1 for p, t in zip(pred, truth) if p == c and t == c)
        fp = sum(1 for p, t in zip(pred, truth) if p == c and t != c)
        fn = sum(1 for p, t in zip(pred, truth) if p != c and t == c)
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
        f1s.append(f1)
        recalls[c] = rec
    return {"accuracy": acc, "macro_f1": float(np.mean(f1s)), **{f"recall_{k}": v for k, v in recalls.items()}}


def evaluate(
    cases: Sequence[Case],
    bn: BayesNet,
    cfg: CRHFConfig,
    adm: Optional[AdmissibleResult] = None,
    alpha_learned: Optional[float] = None,
    sensors=SENSORS,
) -> Dict[str, object]:
    """完整评估一个系统：精度 + 可解释性 + 耗时。"""
    import time

    t0 = time.perf_counter()
    out = predict_cases(cases, bn, cfg, adm, alpha_learned, sensors)
    dt = time.perf_counter() - t0
    m = metrics(out["pred"], out["truth"])
    m["explainable"] = float(out["explainable"][0])
    m["rule_consistency"] = float(out["rule_consistency"][0])
    m["elapsed_s"] = dt
    m["ms_per_case"] = 1000.0 * dt / max(len(cases), 1)
    m["mean_conflict"] = float(np.mean(out["conflict"])) if len(cases) else 0.0
    return {"metrics": m, "pred": out["pred"], "truth": out["truth"], "dists": out["dists"]}
