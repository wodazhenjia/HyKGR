"""NVD / CVE 数据加载与 CVSS 统计。

数据来源
--------
本文件读取由 :mod:`src.evidence.fetch_nvd` 抓取并缓存的 ``data/cache/nvd_cves.json``
（NVD REST API 2.0，1,122 条真实 CVE 记录，覆盖 nginx / openssh / mysql /
windows server / exchange / fortinet / log4j / openssl / tomcat / jenkins / postgresql）。

在作业中的用途
--------------
1. **参数标定**：用真实 CVSS BaseScore 的分布去标定风险贝叶斯网络中 ``cvss_high``
   节点的先验概率（而不是凭感觉给一个 0.3）。
2. **BPA 构造**：把 CVSS 的攻击向量/复杂度/所需权限映射为 D-S 证据的
   基本可信度分配（见 :mod:`src.ds.mass`）。
3. **现代性补充**：NSL-KDD 是 1999 年流量，NVD 数据覆盖到 2024 年，
   二者结合可以缓解"数据集过时"这一答辩必问点。
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

__all__ = ["CVERecord", "NVDCorpus", "load_nvd", "cvss_high_rate"]

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "cache" / "nvd_cves.json"

#: CVSS v3.1 攻击向量 → 网络可达性权重（用于 BPA 构造）
AV_WEIGHT: Dict[str, float] = {"N": 1.0, "A": 0.7, "L": 0.45, "P": 0.25}
AC_WEIGHT: Dict[str, float] = {"L": 1.0, "H": 0.6}
PR_WEIGHT: Dict[str, float] = {"N": 1.0, "L": 0.8, "H": 0.55}


@dataclass
class CVERecord:
    cve_id: str
    base: float
    severity: str
    attack_vector: str
    attack_complexity: str
    privileges_required: str
    year: int
    keyword: str = ""

    @property
    def exploitability(self) -> float:
        """可被实际利用的程度（0-1），融合 AV/AC/PR 与 BaseScore。"""
        av = AV_WEIGHT.get(self.attack_vector or "N", 0.8)
        ac = AC_WEIGHT.get(self.attack_complexity or "L", 0.8)
        pr = PR_WEIGHT.get(self.privileges_required or "N", 0.8)
        return float(np.clip((self.base / 10.0) * av * ac * pr, 0.0, 1.0))


@dataclass
class NVDCorpus:
    records: List[CVERecord]

    def __len__(self) -> int:
        return len(self.records)

    def bases(self) -> np.ndarray:
        return np.asarray([r.base for r in self.records], dtype=float)

    def severity_counts(self) -> Dict[str, int]:
        return dict(Counter(r.severity or "UNKNOWN" for r in self.records))

    def vector_counts(self) -> Dict[str, int]:
        return dict(Counter(r.attack_vector or "?" for r in self.records))

    def high_rate(self, threshold: float = 9.0) -> float:
        b = self.bases()
        return float((b >= threshold).mean())

    def sample(self, n: int, rng: np.random.Generator) -> List[CVERecord]:
        if not self.records:
            raise ValueError("NVD 语料为空")
        idx = rng.integers(0, len(self.records), size=n)
        return [self.records[int(i)] for i in idx]

    def summary(self) -> Dict[str, object]:
        b = self.bases()
        return {
            "count": len(self.records),
            "base_mean": round(float(b.mean()), 3) if len(b) else 0.0,
            "base_p50": round(float(np.percentile(b, 50)), 3) if len(b) else 0.0,
            "base_p90": round(float(np.percentile(b, 90)), 3) if len(b) else 0.0,
            "high_rate_ge_9": round(self.high_rate(9.0), 4),
            "severity": self.severity_counts(),
            "attack_vector": self.vector_counts(),
        }


def load_nvd(path: Optional[Path] = None) -> NVDCorpus:
    p = Path(path) if path else CACHE
    if not p.exists():
        raise FileNotFoundError(
            f"未找到 NVD 缓存 {p}。请先运行 `python -m src.evidence.fetch_nvd` 抓取数据。"
        )
    payload = json.loads(p.read_text(encoding="utf-8"))
    out: List[CVERecord] = []
    for row in payload.get("cves", []):
        m = row.get("cvss_v31") or row.get("cvss_v2")
        if not m or m.get("base") is None:
            continue
        year = 0
        pub = row.get("published") or ""
        if len(pub) >= 4 and pub[:4].isdigit():
            year = int(pub[:4])
        out.append(
            CVERecord(
                cve_id=row.get("id", ""),
                base=float(m.get("base") or 0.0),
                severity=(m.get("severity") or "").upper(),
                attack_vector=str(m.get("attackVector") or "N"),
                attack_complexity=str(m.get("attackComplexity") or "L"),
                privileges_required=str(m.get("privilegesRequired") or "N"),
                year=year,
                keyword=row.get("keyword", ""),
            )
        )
    if not out:
        raise ValueError("NVD 缓存中没有可用的 CVSS v3.1 记录")
    return NVDCorpus(out)


def cvss_high_rate(threshold: float = 9.0) -> float:
    """便捷函数：真实语料中 CVSS ≥ threshold 的比例（用于标定先验）。"""
    return load_nvd().high_rate(threshold)
