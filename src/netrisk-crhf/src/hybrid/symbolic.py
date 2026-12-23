"""CRHF 的符号层：用一阶逻辑规则从观测信号推出"可能阶段集"。

这一层是混合框架与纯概率方法的**本质区别**：它用领域规则给出
**硬约束**（哪些假设在当前证据下根本不可能），从而把不确定推理的
搜索空间从整个 Θ 收缩到可采纳子集 A。

规则的设计原则
--------------
1. 只用**单调**规则（不用否定文字作前提），保证正向链接可判定且在有限轮内收敛；
   "无任何信号"这类条件通过一个显式的 ``AllQuiet`` 谓词表达——这与报告 3.4 节
   讨论的"FOL 无法表达缺省否定"是同一个工程约束的延续。
2. 每条规则都对应可审计的领域语义（哪些信号能支撑哪个阶段）；
3. 规则**不直接给出结论**，只给出"可能性"，最终判断仍由概率层完成——
   这正是"规则锁定基础结论、不确定性修正偏差"的实现方式。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

from ..fol.cnf import to_cnf
from ..fol.parser import parse_formula
from ..fol.terms import Atom, Clause, Const, Literal, Var
from ..evidence.dataset import STAGES, Case, CaseDataset
from ..rule.chaining import forward_chain

__all__ = ["CASE_RULES", "build_case_kb", "infer_possible", "AdmissibleResult"]

#: 案例级符号规则。``?c`` 为案例常量，阶段用常量 normal/probe/lateral/privesc/exfil。
CASE_RULES: List[Tuple[str, str, str]] = [
    ("S01", "扫描信号 → 探测阶段可能",
     "∀?c. (ScanSeen(?c) → Possible(?c, probe))"),
    ("S02", "流量异常且有告警 → 探测阶段可能",
     "∀?c. (TrafficAnom(?c) ∧ AlertRaised(?c) → Possible(?c, probe))"),
    ("S03", "异常登录 → 横向移动可能",
     "∀?c. (LoginAnom(?c) → Possible(?c, lateral))"),
    ("S04", "漏洞命中且高危 CVSS → 提权可能",
     "∀?c. (VulnHit(?c) ∧ HighCVSS(?c) → Possible(?c, privesc))"),
    ("S05", "异常登录 + 漏洞命中 → 横向移动可能",
     "∀?c. (LoginAnom(?c) ∧ VulnHit(?c) → Possible(?c, lateral))"),
    ("S06", "可提权且为关键资产 → 数据外泄可能",
     "∀?c. (Possible(?c, privesc) ∧ CrownJewel(?c) → Possible(?c, exfil))"),
    ("S07", "全静默 → 正常阶段可能",
     "∀?c. (AllQuiet(?c) → Possible(?c, normal))"),
    # 阶段蕴含链：高阶段成立时低阶段必然已经过（攻击链不可跳跃）
    ("S08", "外泄 ⇒ 提权", "∀?c. (Possible(?c, exfil) → Possible(?c, privesc))"),
    ("S09", "提权 ⇒ 横向", "∀?c. (Possible(?c, privesc) → Possible(?c, lateral))"),
    ("S10", "横向 ⇒ 探测", "∀?c. (Possible(?c, lateral) → Possible(?c, probe))"),
]


@dataclass
class AdmissibleResult:
    """符号层的输出。"""

    admissible: List[Set[str]]              # 每个案例的可采纳阶段集
    supported: List[Set[str]]               # 被至少一条规则**直接**支持的阶段
    rule_hits: List[int]                    # 触发规则数
    derived: List[Dict[str, object]]        # 完整推导事实（便于解释）
    elapsed_s: float = 0.0

    def pruning_ratio(self) -> float:
        """平均搜索空间收缩率：1 - |A|/|Θ|。"""
        if not self.admissible:
            return 0.0
        n = len(self.admissible)
        return 1.0 - sum(len(a) for a in self.admissible) / (n * len(STAGES))


def _case_facts(c: Case) -> List[str]:
    cid = f"case{c.cid}"
    f: List[str] = [f"Case({cid})"]
    if c.scan:
        f.append(f"ScanSeen({cid})")
    if c.traffic_anomaly:
        f.append(f"TrafficAnom({cid})")
    if c.anomaly_login:
        f.append(f"LoginAnom({cid})")
    if c.vuln_scan_hit:
        f.append(f"VulnHit({cid})")
    if c.cvss_high:
        f.append(f"HighCVSS({cid})")
    if c.ids_alert > 0:
        f.append(f"AlertRaised({cid})")
    if c.ids_alert >= 2:
        f.append(f"AlertHigh({cid})")
    if c.asset_value >= 0.7:
        f.append(f"CriticalAsset({cid})")
    if c.asset_value >= 0.82:
        f.append(f"CrownJewel({cid})")
    if not (c.scan or c.traffic_anomaly or c.anomaly_login or c.vuln_scan_hit) and c.ids_alert == 0:
        f.append(f"AllQuiet({cid})")
    return f


def build_case_kb(cases: Sequence[Case]) -> List[Clause]:
    """把全部案例与规则编译成子句集。"""
    clauses: List[Clause] = []
    for c in cases:
        for text in _case_facts(c):
            cls = to_cnf(parse_formula(text), label=f"F{c.cid}")
            if len(cls) != 1:
                raise ValueError(f"事实未转换为单子句: {text}")
            clauses.extend(cls)
    for rid, _name, text in CASE_RULES:
        cls = to_cnf(parse_formula(text), label=rid)
        if len(cls) != 1:
            raise ValueError(f"规则 {rid} 未转换为单子句")
        clauses.extend(cls)
    return clauses


def _extract_possible(res) -> Tuple[Dict[int, Set[str]], Dict[int, Set[str]], Dict[int, int]]:
    adm: Dict[int, Set[str]] = {}
    sup: Dict[int, Set[str]] = {}
    hits: Dict[int, int] = {}

    for c in res.new_facts:
        lits = [l for l in c.literals if not l.neg]
        if len(lits) != 1:
            continue
        lit = lits[0]
        if lit.pred != "Possible" or len(lit.args) != 2:
            continue
        cconst, stage = lit.args
        if not isinstance(cconst, Const) or not isinstance(stage, Const):
            continue
        cid = int(cconst.name.replace("case", ""))
        adm.setdefault(cid, set()).add(stage.name)
        hits[cid] = hits.get(cid, 0) + 1
        # 阶段蕴含规则（S08-S10）产生的是"推导出的可能"，不算直接支持
        if c.label not in ("S08", "S09", "S10"):
            sup.setdefault(cid, set()).add(stage.name)
    return adm, sup, hits


def infer_possible(cases: Sequence[Case], max_rounds: int = 50) -> AdmissibleResult:
    """对一批案例执行符号层推理。"""
    import time

    t0 = time.perf_counter()
    kb = build_case_kb(cases)
    res = forward_chain(kb, max_rounds=max_rounds)
    adm, sup, hits = _extract_possible(res)

    admissible: List[Set[str]] = []
    supported: List[Set[str]] = []
    rule_hits: List[int] = []
    derived: List[Dict[str, object]] = []
    for c in cases:
        a = adm.get(c.cid, set())
        # normal 始终作为基假设保留（"一切正常"无法被证伪）
        a = set(a) | {"normal"}
        admissible.append(a)
        supported.append(sup.get(c.cid, set()))
        rule_hits.append(hits.get(c.cid, 0))
        derived.append({"cid": c.cid, "admissible": sorted(a), "rules": hits.get(c.cid, 0)})

    return AdmissibleResult(
        admissible=admissible,
        supported=supported,
        rule_hits=rule_hits,
        derived=derived,
        elapsed_s=time.perf_counter() - t0,
    )
