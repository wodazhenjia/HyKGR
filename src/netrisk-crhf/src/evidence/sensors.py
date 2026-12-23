"""多源证据传感器：把观测信号转换为 D-S 的 BPA，并支持**数据驱动标定**。

核心建模思想（决定了整个 D-S 实验是否有意义）
-------------------------------------------
真实 SOC 里的检测器各有所长、各有所盲：

    签名 IDS    只看得到"已知攻击特征"（扫描、爆破），看不见漏洞面与数据外泄；
    流量异常    只看得到"流量形态"，分不清探测与横向；
    攻击面评估  只看得到"漏洞与暴露面"，不知道攻击是否真发生。

因此本模块把每个传感器建模为**只能看到特征子集**的弱分类器：

    m_s({h}) = α_s · softmax(W_s · x[cols_s] / T_s),   m_s(Θ) = 1 - α_s

单看任何一个传感器都判不准，但三者的证据可以互补——这正是 D-S 理论要解决的问题，
也是本实验"融合显著优于单源"这一结论的**真实来源**，而不是人为调参。

标定方式
--------
``fit_sensors`` 用带标注的训练集对每个传感器的 W_s 做多项逻辑斯蒂回归
（梯度下降 + L2 正则）。这对应现实中"用标注流量调优检测器"的做法，
同时构成报告中"不确定性推理优化：参数自适应标定"的核心内容。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..ds.mass import Mass
from ..evidence.dataset import STAGES, Case

__all__ = [
    "Sensor",
    "SENSORS",
    "UNRELIABLE_SENSOR",
    "FEATURES",
    "THETA",
    "bpas_for_case",
    "sensor_distributions",
    "add_unreliable_source",
    "fit_sensors",
    "sensor_accuracy",
]

#: 全特征顺序（第 0 列恒为 1，作偏置）
FEATURES = ["bias", "scan", "traffic_anomaly", "anomaly_login", "vuln_scan_hit", "cvss_high"]
THETA: Tuple[str, ...] = tuple(STAGES)
STAGE_INDEX = {s: i for i, s in enumerate(STAGES)}


@dataclass(frozen=True)
class Sensor:
    """一个检测传感器。

    ``cols`` 是它能"看到"的特征列下标（含 0，即偏置）；
    ``weights`` 形状为 (5, len(cols))。
    """

    name: str
    reliability: float
    temperature: float
    cols: Tuple[int, ...]
    weights: Tuple[Tuple[float, ...], ...]
    note: str = ""

    def vector(self, case: Case) -> np.ndarray:
        full = np.asarray([1.0] + [float(getattr(case, f)) for f in FEATURES[1:]], dtype=float)
        return full[list(self.cols)]

    def score(self, x: np.ndarray) -> np.ndarray:
        return np.asarray(self.weights, dtype=float) @ x

    def distribution(self, x: np.ndarray) -> np.ndarray:
        z = self.score(x) / max(self.temperature, 1e-6)
        z = z - z.max()
        p = np.exp(z)
        return p / p.sum()

    def bpa(self, case: Case) -> Mass:
        return Mass.simple_support(THETA, self.distribution(self.vector(case)), self.reliability)


#: 三个"常规"传感器。初始权重为专家先验，可被 :func:`fit_sensors` 重新标定。
SENSORS: Tuple[Sensor, ...] = (
    Sensor(
        name="S1-签名IDS",
        reliability=0.78,
        temperature=1.0,
        cols=(0, 1, 3),  # 偏置 + 扫描 + 异常登录
        weights=(
            (1.60, -1.70, -1.50),
            (-0.90, 2.10, 0.10),
            (-1.20, -0.40, 2.20),
            (-1.60, -0.50, 0.30),
            (-1.80, -0.90, 0.60),
        ),
        note="只看得到已知攻击特征（扫描、异常登录），对漏洞面与数据外泄无感知",
    ),
    Sensor(
        name="S2-流量异常",
        reliability=0.70,
        temperature=1.3,
        cols=(0, 2, 4),  # 偏置 + 流量异常 + 漏洞命中
        weights=(
            (1.50, -1.60, -1.20),
            (-0.70, 1.70, 0.20),
            (-1.00, 0.70, 0.40),
            (-1.30, 0.40, 0.70),
            (-1.60, 0.50, 0.60),
        ),
        note="只看得到流量形态与漏洞命中，难以区分探测与横向移动（固有模糊性）",
    ),
    Sensor(
        name="S3-攻击面评估",
        reliability=0.62,
        temperature=1.5,
        cols=(0, 5, 4),  # 偏置 + 高危 CVSS + 漏洞命中
        weights=(
            (1.20, -1.40, -1.10),
            (-0.60, 0.20, 0.40),
            (-0.85, 0.35, 0.55),
            (-0.35, 0.70, 1.30),
            (-0.25, 1.05, 1.05),
        ),
        note="静态评估，只看漏洞与暴露面，不知道攻击是否真的发生（可靠度最低）",
    ),
)

#: 一个低质情报源：用于冲突证据实验。
UNRELIABLE_SENSOR = Sensor(
    name="S4-低质情报",
    reliability=0.55,
    temperature=0.7,
    cols=(0, 1, 3, 4),
    weights=(
        (0.80, 0.30, 0.10, -0.50),
        (-0.40, -0.20, 0.30, 0.20),
        (-0.10, -0.10, 0.10, 0.10),
        (0.20, 0.00, 0.50, 0.30),
        (0.50, 0.20, 0.40, 0.60),
    ),
    note="来源不明的情报：偏向外泄与提权，与签名 IDS 系统性冲突",
)


# --------------------------------------------------------------------------------------
# 基本接口
# --------------------------------------------------------------------------------------
def bpas_for_case(case: Case, sensors: Sequence[Sensor] = SENSORS) -> List[Mass]:
    return [s.bpa(case) for s in sensors]


def sensor_distributions(case: Case, sensors: Sequence[Sensor] = SENSORS) -> Dict[str, np.ndarray]:
    return {s.name: s.distribution(s.vector(case)) for s in sensors}


def add_unreliable_source(case: Case) -> Mass:
    return UNRELIABLE_SENSOR.bpa(case)


def sensor_accuracy(case: Case, sensor: Sensor) -> bool:
    d = sensor.distribution(sensor.vector(case))
    return STAGES[int(np.argmax(d))] == case.true_stage


# --------------------------------------------------------------------------------------
# 数据驱动标定（多项逻辑斯蒂回归）
# --------------------------------------------------------------------------------------
def _batch(cases: Sequence[Case], cols: Sequence[int]) -> Tuple[np.ndarray, np.ndarray]:
    X = np.zeros((len(cases), len(cols)))
    y = np.zeros(len(cases), dtype=int)
    for i, c in enumerate(cases):
        full = np.asarray([1.0] + [float(getattr(c, f)) for f in FEATURES[1:]], dtype=float)
        X[i] = full[list(cols)]
        y[i] = STAGE_INDEX[c.true_stage]
    return X, y


def fit_sensors(
    cases: Sequence[Case],
    sensors: Sequence[Sensor] = SENSORS,
    iters: int = 400,
    lr: float = 0.6,
    l2: float = 1e-3,
    seed: int = 0,
) -> List[Sensor]:
    """用带标注数据标定每个传感器的权重（多项逻辑斯蒂回归）。

    保持 ``cols``、``reliability``、``temperature`` 不变，只更新 ``weights``，
    这样"传感器只能看到部分特征"这一结构性限制被严格保留，
    融合增益仍来自互补性而非某个传感器变强。
    """
    rng = np.random.default_rng(seed)
    out: List[Sensor] = []
    for s in sensors:
        X, y = _batch(cases, s.cols)
        n, d = X.shape
        k = len(STAGES)
        W = np.asarray(s.weights, dtype=float).copy()
        if W.shape != (k, d):
            W = rng.normal(0, 0.1, size=(k, d))
        Y = np.zeros((n, k))
        Y[np.arange(n), y] = 1.0

        for _ in range(iters):
            Z = X @ W.T
            Z -= Z.max(axis=1, keepdims=True)
            P = np.exp(Z)
            P /= P.sum(axis=1, keepdims=True)
            grad = (P - Y).T @ X / n + l2 * W
            W -= lr * grad
        out.append(replace(s, weights=tuple(tuple(float(v) for v in row) for row in W)))
    return out
