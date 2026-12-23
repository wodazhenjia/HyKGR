"""NSL-KDD 数据集加载与"攻击阶段"映射。

数据集来源
----------
NSL-KDD 是 KDD Cup 99 的去冗余修订版（Tavallaee et al., 2009），
文件为 CSV，41 个特征 + 攻击类型标签 + 难度分。
本作业使用 ``KDDTrain+.txt``（125,973 条）与 ``KDDTest+.txt``（22,544 条）。

用途定位
--------
NSL-KDD 提供的是**流量级**证据，而本作业的推理对象是**攻击链级**风险。
二者之间需要一层显式的语义映射（报告 3.3 节）：把 4 大攻击类别映射到
攻击链阶段，作为贝叶斯网络的观测层与 D-S 的证据源。

这是本作业在"数据真实性"上最需要说清楚的一点：
我们不假装 NSL-KDD 就是攻击链标注数据，而是把它当作**真实观测噪声的来源**。
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

__all__ = ["NSLKDD", "load_nslkdd", "ATTACK_CATEGORY", "CATEGORY_STAGE", "STAGE_NAMES"]

ROOT = Path(__file__).resolve().parents[2]

#: 攻击类型 → 4 大类别（沿用 NSL-KDD 官方划分）
ATTACK_CATEGORY: Dict[str, str] = {
    # DoS
    "back": "DoS", "land": "DoS", "neptune": "DoS", "pod": "DoS", "smurf": "DoS",
    "teardrop": "DoS", "mailbomb": "DoS", "processtable": "DoS", "udpstorm": "DoS",
    "apache2": "DoS", "worm": "DoS",
    # Probe
    "ipsweep": "Probe", "nmap": "Probe", "portsweep": "Probe", "satan": "Probe",
    "mscan": "Probe", "saint": "Probe",
    # R2L
    "ftp_write": "R2L", "guess_passwd": "R2L", "imap": "R2L", "multihop": "R2L",
    "phf": "R2L", "spy": "R2L", "warezclient": "R2L", "warezmaster": "R2L",
    "sendmail": "R2L", "named": "R2L", "snmpgetattack": "R2L", "snmpguess": "R2L",
    "xlock": "R2L", "xsnoop": "R2L", "httptunnel": "R2L",
    # U2R
    "buffer_overflow": "U2R", "loadmodule": "U2R", "perl": "U2R", "rootkit": "U2R",
    "sqlattack": "U2R", "xterm": "U2R", "ps": "U2R",
}

#: 攻击类别 → 攻击链阶段（观测节点名）。这一映射是本作业的显式建模假设。
CATEGORY_STAGE: Dict[str, List[str]] = {
    "Normal": [],
    "Probe": ["scan"],
    "DoS": ["traffic_anomaly", "service_down_hint"],
    "R2L": ["anomaly_login"],
    "U2R": ["privesc_hint", "vuln_scan_hit"],
}

STAGE_NAMES = ["Normal", "Probe", "DoS", "R2L", "U2R"]

FEATURE_NAMES = [
    "duration", "protocol_type", "service", "flag", "src_bytes", "dst_bytes", "land",
    "wrong_fragment", "urgent", "hot", "num_failed_logins", "logged_in", "num_compromised",
    "root_shell", "su_attempted", "num_root", "num_file_creations", "num_shells",
    "num_access_files", "num_outbound_cmds", "is_host_login", "is_guest_login", "count",
    "srv_count", "serror_rate", "srv_serror_rate", "rerror_rate", "srv_rerror_rate",
    "same_srv_rate", "diff_srv_rate", "srv_diff_host_rate", "dst_host_count",
    "dst_host_srv_count", "dst_host_same_srv_rate", "dst_host_diff_srv_rate",
    "dst_host_same_src_port_rate", "dst_host_srv_diff_host_rate", "dst_host_serror_rate",
    "dst_host_srv_serror_rate", "dst_host_rerror_rate", "dst_host_srv_rerror_rate",
]

NUMERIC_IDX = [i for i, n in enumerate(FEATURE_NAMES) if n not in ("protocol_type", "service", "flag")]


@dataclass
class NSLKDD:
    """加载后的 NSL-KDD 子集。"""

    records: List[Dict[str, object]]
    labels: List[str]           # 4 大类别 + Normal
    attack_names: List[str]     # 原始攻击名
    source: str = ""

    def __len__(self) -> int:
        return len(self.records)

    def category_counts(self) -> Dict[str, int]:
        return dict(Counter(self.labels))

    def numeric_matrix(self) -> np.ndarray:
        rows = []
        for r in self.records:
            rows.append([float(r[FEATURE_NAMES[i]]) for i in NUMERIC_IDX])
        return np.asarray(rows, dtype=float)


def _detect_files() -> List[Path]:
    return [ROOT / "data" / "raw" / "KDDTrain+.txt", ROOT / "data" / "raw" / "KDDTest+.txt"]


def _norm_label(raw: str) -> str:
    raw = raw.strip().rstrip(".")
    if raw == "normal":
        return "Normal"
    return ATTACK_CATEGORY.get(raw, "Unknown")


def load_nslkdd(
    max_per_file: Optional[int] = None,
    files: Optional[Sequence[Path]] = None,
    seed: int = 0,
) -> NSLKDD:
    """加载数据集。``max_per_file`` 不为 None 时做分层抽样以控制实验耗时。"""
    paths = [Path(p) for p in (files or _detect_files())]
    paths = [p for p in paths if p.exists()]
    if not paths:
        raise FileNotFoundError(
            "未找到 NSL-KDD 数据文件。请运行 `python -m src.data_setup` 下载，"
            "或把 KDDTrain+.txt / KDDTest+.txt 放到 data/raw/ 下。"
        )

    rng = np.random.default_rng(seed)
    records: List[Dict[str, object]] = []
    labels: List[str] = []
    atk: List[str] = []

    for p in paths:
        local: List[Tuple[Dict[str, object], str, str]] = []
        with open(p, "r", encoding="utf-8", errors="ignore") as f:
            for row in csv.reader(f):
                if len(row) < 42:
                    continue
                rec = {FEATURE_NAMES[i]: row[i] for i in range(41)}
                name = row[41].strip()
                cat = _norm_label(name)
                local.append((rec, cat, name))
        if max_per_file is not None and len(local) > max_per_file:
            # 分层抽样：按类别等比例抽取，避免破坏类别分布
            by_cat: Dict[str, List[int]] = defaultdict(list)
            for i, (_, c, _) in enumerate(local):
                by_cat[c].append(i)
            chosen: List[int] = []
            for c, idxs in by_cat.items():
                k = max(1, int(round(max_per_file * len(idxs) / len(local))))
                pick = rng.choice(idxs, size=min(k, len(idxs)), replace=False)
                chosen.extend(int(x) for x in pick)
            chosen.sort()
            local = [local[i] for i in chosen]
        for rec, cat, name in local:
            records.append(rec)
            labels.append(cat)
            atk.append(name)

    return NSLKDD(records=records, labels=labels, attack_names=atk,
                  source=", ".join(p.name for p in paths))
