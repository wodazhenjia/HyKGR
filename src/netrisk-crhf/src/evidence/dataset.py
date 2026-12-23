"""把真实数据装配成"可评估的风险案例数据集"。

设计原则（这是本作业在方法论上最关键的一环）
--------------------------------------------
若用**贝叶斯网络自己的 CPT** 去生成标签，再拿标签去评估该网络，准确率必然虚高。
因此本模块严格分离三个角色：

    真实数据 ──→ 观测层        （NSL-KDD 的攻击类别 + NVD 的 CVSS 分数）
    独立过程 ──→ 真值标签      （一个与 BN/D-S 参数无关的评分公式 + 噪声）
    待评算法 ──→ 预测

真值公式刻意与风险网络的结构**不同构**（线性评分 vs 逻辑斯蒂因果链），
以保证评估是"跨模型"的而非自我印证。这一点会在报告 5.4 节明确说明。

同时保留完整可复现性：所有随机性来自固定 seed，生成的案例表会被缓存为 CSV。
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .nslkdd import NSLKDD, load_nslkdd
from .nvd import NVDCorpus, load_nvd

__all__ = ["Case", "CaseDataset", "build_cases", "STAGES", "stage_from_category"]

ROOT = Path(__file__).resolve().parents[2]

#: 攻击阶段（D-S 的辨识框架 Θ）
STAGES: List[str] = ["normal", "probe", "lateral", "privesc", "exfil"]

_STAGE_OF_CATEGORY: Dict[str, str] = {
    "Normal": "normal",
    "Probe": "probe",
    "DoS": "probe",          # DoS 在攻击链语义上属于"暴露与探测/压制"阶段
    "R2L": "lateral",        # 远程到本地 = 已获得初始访问后的横向
    "U2R": "privesc",        # 用户到 root = 提权
    "Unknown": "normal",
}

#: **类别均衡抽样**的目标比例。
#:
#: NSL-KDD 的原始分布极度不平衡（U2R 仅占约 0.04%），直接在原始分布上抽样会使
#: "提权/外泄"阶段几乎不出现，五分类任务失去意义。因此这里对 4 大攻击类别做
#: 分层均衡——这是 IDS 研究的标准做法（如 SMOTE 类方法的前置步骤），
#: 并在报告 3.3 节如实声明。注意：**均衡的是类别，不是阶段**，
#: 阶段的分布仍由 STAGE_CONFUSION 决定，因此阶段不平衡是"自然"的。
CATEGORY_TARGET: Dict[str, float] = {
    "Normal": 0.34,
    "Probe": 0.22,
    "DoS": 0.16,
    "R2L": 0.18,
    "U2R": 0.10,
}

#: **类别 → 攻击链阶段** 的混淆分布。
#:
#: 这是整个作业在方法论上最需要显式声明的一处建模假设：
#: NSL-KDD 给出的是**流量级攻击类别**，而本作业推理的是**攻击链阶段**，
#: 二者并非一一对应（例如一次 DoS 可能只是探测阶段的压制动作，
#: 也可能真的造成业务中断）。若把二者当成确定性映射，
#: 规则层就会直接"读出"标签，实验将失去意义。
#:
#: 因此这里显式地把这层语义张力建模为一个混淆矩阵，
#: 真值阶段从该分布中抽样。这样任何方法都不可能超过其贝叶斯最优上界，
#: 而报告 5.4 节会把这个上界算出来作为参照。
STAGE_CONFUSION: Dict[str, Dict[str, float]] = {
    "Normal": {"normal": 0.95, "probe": 0.05},
    "Probe": {"probe": 0.80, "lateral": 0.12, "normal": 0.08},
    "DoS": {"probe": 0.58, "normal": 0.14, "lateral": 0.28},
    "R2L": {"lateral": 0.55, "privesc": 0.30, "exfil": 0.15},
    "U2R": {"privesc": 0.50, "exfil": 0.35, "lateral": 0.15},
    "Unknown": {"normal": 1.0},
}


def stage_from_category(cat: str) -> str:
    return _STAGE_OF_CATEGORY.get(cat, "normal")


@dataclass
class Case:
    """一个风险案例。"""

    cid: int
    # ---- 观测量（算法可见） ----
    ids_alert: int             # 0 none / 1 medium / 2 high
    scan: int
    traffic_anomaly: int
    anomaly_login: int
    vuln_scan_hit: int
    cvss_high: int
    cvss_base: float
    asset_value: float         # 0-1，来自拓扑中的资产价值
    # ---- 真值（算法不可见） ----
    true_stage: str
    true_leak: int
    # ---- 溯源信息 ----
    src_category: str
    src_cve: str
    noise_level: float = 0.0

    def obs_dict(self) -> Dict[str, int]:
        return {
            "scan": self.scan,
            "traffic_anomaly": self.traffic_anomaly,
            "anomaly_login": self.anomaly_login,
            "vuln_scan_hit": self.vuln_scan_hit,
            "cvss_high": self.cvss_high,
        }


@dataclass
class CaseDataset:
    cases: List[Case]
    meta: Dict[str, object] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.cases)

    def stage_counts(self) -> Dict[str, int]:
        out = {s: 0 for s in STAGES}
        for c in self.cases:
            out[c.true_stage] += 1
        return out

    def leak_rate(self) -> float:
        return float(np.mean([c.true_leak for c in self.cases])) if self.cases else 0.0

    def to_rows(self) -> List[Dict[str, object]]:
        return [c.__dict__.copy() for c in self.cases]

    def save_csv(self, path: Path) -> None:
        if not self.cases:
            return
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(self.to_rows()[0].keys()))
            w.writeheader()
            w.writerows(self.to_rows())


# --------------------------------------------------------------------------------------
# 真值生成（与被评算法解耦）
# --------------------------------------------------------------------------------------
def _sample_stage(cat: str, rng: np.random.Generator) -> str:
    """按类别→阶段的混淆分布抽样真值阶段。"""
    dist = STAGE_CONFUSION.get(cat) or STAGE_CONFUSION["Unknown"]
    keys = list(dist.keys())
    probs = np.asarray([dist[k] for k in keys], dtype=float)
    probs = probs / probs.sum()
    return keys[int(rng.choice(len(keys), p=probs))]


def _true_score(stage: str, cvss_base: float, asset_value: float, rng: np.random.Generator) -> float:
    """独立于 BN/D-S 的真值评分函数。

    设计要点：
    * 权重与风险网络的逻辑斯蒂权重**不同构**（刻意不共享参数）；
    * 含高斯噪声，模拟现实中"同类观测、不同结局"的不可约不确定性；
    * 量纲与阈值在 ``build_cases`` 中固定，保证跨实验可比。
    """
    stage_w = {"normal": 0.0, "probe": 1.0, "lateral": 1.8, "privesc": 2.3, "exfil": 2.8}
    score = stage_w.get(stage, 0.0)
    score += 1.6 * (1.0 if cvss_base >= 9.0 else 0.0)
    score += 0.9 * (cvss_base / 10.0)
    score += 0.6 * asset_value
    score += float(rng.normal(0.0, 0.7))
    return score


def _noisy_copy(flag: int, flip_prob: float, rng: np.random.Generator) -> int:
    """以给定概率翻转观测位，用于构造不同噪声水平的实验组。"""
    if flag and rng.random() < flip_prob:
        return 0
    if (not flag) and rng.random() < flip_prob * 0.5:
        return 1
    return flag


def build_cases(
    n: int = 1500,
    seed: int = 2024,
    noise: float = 0.0,
    nsl: Optional[NSLKDD] = None,
    nvd: Optional[NVDCorpus] = None,
) -> CaseDataset:
    """生成风险案例集。

    参数
    ----
    n       : 案例数
    seed    : 随机种子（固定 → 完全可复现）
    noise   : 观测翻转概率（0 表示干净数据；0.15 / 0.3 用于抗干扰实验）
    """
    rng = np.random.default_rng(seed)
    nsl = nsl or load_nslkdd(max_per_file=max(4000, n * 2), seed=seed)
    nvd = nvd or load_nvd()

    if len(nsl) == 0:
        raise ValueError("NSL-KDD 子集为空")

    # 按类别建立索引，用于均衡抽样
    by_cat: Dict[str, List[int]] = {}
    for i, lab in enumerate(nsl.labels):
        by_cat.setdefault(lab, []).append(i)
    usable_cats = [c for c in CATEGORY_TARGET if c in by_cat]
    if not usable_cats:
        raise ValueError("NSL-KDD 子集中没有可用的攻击类别")
    w = np.asarray([CATEGORY_TARGET[c] for c in usable_cats], dtype=float)
    w = w / w.sum()

    cases: List[Case] = []
    for i in range(n):
        # 1) 真实观测来源 A：按均衡比例选类别，再从该类别中随机取一条真实记录
        cat = usable_cats[int(rng.choice(len(usable_cats), p=w))]
        j = int(by_cat[cat][int(rng.integers(0, len(by_cat[cat])))])
        # 2) 真实观测来源 B：从 NVD 抽一条 CVE（CVSS 分布即真实分布）
        cve = nvd.sample(1, rng)[0]

        # 真值阶段：按"流量类别 → 攻击链阶段"的混淆分布抽样（见 STAGE_CONFUSION 说明）
        true_stage = _sample_stage(cat, rng)
        cvss_base = cve.base

        scan = 1 if cat == "Probe" else 0
        traffic = 1 if cat == "DoS" else 0
        login = 1 if cat == "R2L" else 0
        vuln_hit = 1 if cat in ("R2L", "U2R") else 0
        cvss_high = 1 if cvss_base >= 9.0 else 0

        # IDS 告警等级由命中的信号数决定（与风险网络的 ids_alert CPT 不同构：
        # 这里用"计数 + 阈值"，网络里用"逐信号右移分布"）
        hits = scan + traffic + login + vuln_hit
        r = rng.random()
        if hits >= 3:
            ids_alert = 2
        elif hits == 2:
            ids_alert = 2 if r < 0.55 else 1
        elif hits == 1:
            ids_alert = 1 if r < 0.62 else 0
        else:
            ids_alert = 1 if r < 0.08 else 0

        asset = float(np.clip(rng.beta(2.2, 2.6), 0.05, 1.0))

        # 施加观测噪声（对抗干扰实验）
        if noise > 0:
            scan = _noisy_copy(scan, noise, rng)
            traffic = _noisy_copy(traffic, noise, rng)
            login = _noisy_copy(login, noise, rng)
            vuln_hit = _noisy_copy(vuln_hit, noise, rng)
            cvss_high = _noisy_copy(cvss_high, noise, rng)

        score = _true_score(true_stage, cvss_base, asset, rng)
        leak = 1 if score > 3.2 else 0

        cases.append(
            Case(
                cid=i,
                ids_alert=ids_alert,
                scan=scan,
                traffic_anomaly=traffic,
                anomaly_login=login,
                vuln_scan_hit=vuln_hit,
                cvss_high=cvss_high,
                cvss_base=cvss_base,
                asset_value=asset,
                true_stage=true_stage,
                true_leak=leak,
                src_category=cat,
                src_cve=cve.cve_id,
                noise_level=noise,
            )
        )

    ds = CaseDataset(cases)
    ds.meta = {
        "n": n,
        "seed": seed,
        "noise": noise,
        "nsl_source": nsl.source,
        "nvd_count": len(nvd),
        "stage_counts": ds.stage_counts(),
        "leak_rate": round(ds.leak_rate(), 4),
        "cvss_mean": round(float(np.mean([c.cvss_base for c in cases])), 3),
    }
    return ds
