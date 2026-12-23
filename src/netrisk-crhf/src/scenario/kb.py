"""Campus-Net 的一阶谓词逻辑知识库（KB）。

知识库由两部分组成：

1. **规则（内涵知识）** —— 11 条一阶逻辑规则，覆盖可达传播、漏洞可利用性、
   初始立足、横向移动、凭据窃取、权限提升、域管接管、数据外泄、风险定级、
   补丁缓解。每条规则都给出中文名、所属族与教材式公式。
2. **事实（外延知识）** —— 由 :mod:`src.scenario.topology` 场景配置自动生成，
   约 90 条原子事实。

统一约定
--------
* 变量以 ``?`` 前缀书写，自由变量在全称闭包下等价于全称量词；
* ``Unpatched`` 之所以作为显式正谓词而不是使用 ``¬Patched``，是因为在开放世界
  语义下负事实不可枚举；这是 FOL 建模绕不开的工程约束（报告 3.4 节讨论）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from ..fol.cnf import cnf_steps, to_cnf
from ..fol.parser import parse_formula
from ..fol.terms import Atom, Clause, Const, Literal, Var
from .topology import CampusNet, build_campus_net

__all__ = [
    "Rule",
    "RULES",
    "KnowledgeBase",
    "build_kb",
    "QUERIES",
    "QuerySpec",
    "build_queries",
]


# --------------------------------------------------------------------------------------
# 规则定义
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Rule:
    """一条 FOL 规则。"""

    rid: str            # 规则编号，如 R05
    family: str         # 所属族
    name: str           # 中文名
    text: str           # 一阶逻辑公式（DSL）
    note: str = ""      # 建模说明

    def formula(self):
        return parse_formula(self.text)


RULES: Tuple[Rule, ...] = (
    Rule(
        "R01", "可达传播", "可达性传递",
        "∀?x. ∀?y. ∀?z. (Reachable(?x, ?y) ∧ Reachable(?y, ?z) → Reachable(?x, ?z))",
        "攻击图的核心递归公理；也是搜索空间爆炸的主要来源（报告 4.1 节分析）",
    ),
    Rule(
        "R02", "漏洞可利用", "可利用性判定",
        "∀?h. ∀?c. (Vuln(?h, ?c) ∧ PublicExploit(?c) ∧ Unpatched(?h, ?c) → Exploitable(?h, ?c))",
        "三要素齐备才可被利用：存在漏洞 ∧ 有公开利用 ∧ 未打补丁",
    ),
    Rule(
        "R03", "初始立足", "公网可达 → 初始立足",
        "∀?h. ∀?c. (Exploitable(?h, ?c) ∧ PublicReachable(?h) → InitialAccess(?h))",
        "",
    ),
    Rule(
        "R04", "初始立足", "立足即失陷",
        "∀?h. (InitialAccess(?h) → Compromised(?h))",
        "",
    ),
    Rule(
        "R05", "横向移动", "已控主机 → 相邻主机失陷",
        "∀?x. ∀?y. ∀?c. (Compromised(?x) ∧ Reachable(?x, ?y) ∧ Exploitable(?y, ?c) → Compromised(?y))",
        "攻击链的推进规则，配合 R01 可穿透多跳防火墙策略",
    ),
    Rule(
        "R06", "凭据窃取", "凭据存储被控 → 账号失窃",
        "∀?h. ∀?a. (Compromised(?h) ∧ CredStore(?h) ∧ Account(?a, ?h) → CredentialStolen(?a))",
        "",
    ),
    Rule(
        "R07", "权限提升", "管理员账号所在主机 → 提权",
        "∀?h. ∀?a. (Compromised(?h) ∧ Account(?a, ?h) ∧ AdminAccount(?a) → RootPriv(?h))",
        "",
    ),
    Rule(
        "R08", "域控接管", "域控失陷 → 域管理员",
        "∀?h. ∀?a. (Compromised(?h) ∧ DomainController(?h) ∧ Account(?a, ?h) ∧ AdminAccount(?a) → DomainAdmin(?a))",
        "Zerologon 类攻击的直接后果",
    ),
    Rule(
        "R09", "数据外泄", "域管 → 全域数据泄露",
        "∀?a. ∀?h. (DomainAdmin(?a) ∧ DataAccess(?h) → DataBreach(?h))",
        "域管等价于对全部数据资产的控制权",
    ),
    Rule(
        "R10", "数据外泄", "根权限 + 数据访问 + 关键资产 → 泄露",
        "∀?h. (RootPriv(?h) ∧ DataAccess(?h) ∧ CriticalAsset(?h) → DataBreach(?h))",
        "",
    ),
    Rule(
        "R11", "风险定级", "泄露且关键 → 高风险",
        "∀?h. (DataBreach(?h) ∧ CriticalAsset(?h) → HighRisk(?h))",
        "",
    ),
    Rule(
        "R12", "补丁缓解", "已打补丁 → 不可利用",
        "∀?h. ∀?c. (Patched(?h, ?c) → ¬Exploitable(?h, ?c))",
        "含负文字，用于验证引擎对否定结论的证明能力；同时用于检验 KB 一致性",
    ),
)


# --------------------------------------------------------------------------------------
# 知识库
# --------------------------------------------------------------------------------------
@dataclass
class KnowledgeBase:
    """规则 + 事实构成的一阶逻辑知识库。

    ``materialize_closure=True`` 时：
      * ``Reachable`` 取传递闭包后的全部事实；
      * 递归公理 R01 被移除（避免归结在递归谓词上无限展开）。
    这是本项目最重要的一处工程权衡，报告 4.1 节对其代价与收益做了量化。
    """

    net: CampusNet
    rules: List[Rule] = field(default_factory=lambda: list(RULES))
    include_mitigation: bool = True
    materialize_closure: bool = True

    clauses: List[Clause] = field(default_factory=list)
    rule_clauses: Dict[str, List[Clause]] = field(default_factory=dict)
    fact_formulas: List[str] = field(default_factory=list)

    # ---- 构造 ----
    def __post_init__(self) -> None:
        self._build()

    def _build(self) -> None:
        self.clauses = []
        self.rule_clauses = {}
        self.fact_formulas = []

        # 规则
        for r in self.rules:
            if r.rid == "R12" and not self.include_mitigation:
                continue
            if r.rid == "R01" and self.materialize_closure:
                continue
            cls = to_cnf(r.formula(), label=r.rid)
            if len(cls) != 1:
                raise ValueError(f"规则 {r.rid} 未转换为单一子句：{cls}")
            self.rule_clauses[r.rid] = cls
            self.clauses.extend(cls)

        # 事实
        self.fact_formulas = self.net.facts(self.materialize_closure)
        for i, text in enumerate(self.fact_formulas):
            f = parse_formula(text)
            cls = to_cnf(f, label=f"F{i:03d}")
            if len(cls) != 1:
                raise ValueError(f"事实 {text} 未转换为单一子句")
            self.clauses.extend(cls)

    # ---- 统计 ----
    def stats(self) -> Dict[str, object]:
        return {
            "rules": len(self.rule_clauses),
            "facts": len(self.fact_formulas),
            "clauses": len(self.clauses),
            "literals": sum(len(c) for c in self.clauses),
            "predicates": len(self.predicates()),
        }

    def predicates(self) -> List[str]:
        out = set()
        for c in self.clauses:
            for lit in c.literals:
                out.add(lit.pred)
        return sorted(out)

    # ---- 展示 ----
    def rule_table(self) -> List[Dict[str, str]]:
        rows = []
        for r in self.rules:
            if r.rid == "R12" and not self.include_mitigation:
                continue
            if r.rid == "R01" and self.materialize_closure:
                continue
            rows.append(
                {
                    "编号": r.rid,
                    "族": r.family,
                    "名称": r.name,
                    "子句形式": str(self.rule_clauses[r.rid][0]),
                }
            )
        return rows

    def cnf_trace(self, rid: str) -> List[Tuple[str, str]]:
        """返回指定规则的 CNF 逐步推导过程（供报告附录使用）。"""
        for r in self.rules:
            if r.rid == rid:
                return cnf_steps(r.formula())
        raise KeyError(rid)


def build_kb(
    net: Optional[CampusNet] = None,
    include_mitigation: bool = True,
    materialize_closure: bool = True,
) -> KnowledgeBase:
    return KnowledgeBase(
        net or build_campus_net(),
        include_mitigation=include_mitigation,
        materialize_closure=materialize_closure,
    )


# --------------------------------------------------------------------------------------
# 查询集
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class QuerySpec:
    """一个待证目标。

    ``expect`` 为 ``True`` 表示"应当可证"，``False`` 表示"应当不可证"（反证失败即验证了否定）。
    """

    qid: str
    name: str
    kind: str          # ground | existential | negative
    goal: Tuple[Literal, ...]
    expect: bool
    note: str = ""

    def clause(self) -> Clause:
        return Clause(frozenset(self.goal), self.qid)

    def describe(self) -> str:
        lits = " ∨ ".join(str(l) for l in self.goal)
        return f"{self.qid} ⊢ {lits}"


def build_queries(net: Optional[CampusNet] = None) -> List[QuerySpec]:
    """构造六个典型查询，覆盖正例、存在量词、负结论与不可达证明。"""

    def P(pred: str, *args: str, neg: bool = False) -> Literal:
        return Literal(Atom(pred, tuple(Const(a) for a in args)), neg)

    qs = [
        QuerySpec(
            "Q1", "核心数据库是否失陷", "ground",
            (P("Compromised", "db_01"),), True,
            "沿 6 跳攻击链验证横向移动",
        ),
        QuerySpec(
            "Q2", "核心数据库是否数据泄露", "ground",
            (P("DataBreach", "db_01"),), True,
            "验证 R10 与整条链路",
        ),
        QuerySpec(
            "Q3", "是否存在任一主机数据泄露", "existential",
            (Literal(Atom("DataBreach", (Var("v0"),)), False),), True,
            "反证法：加 ¬DataBreach(?v0)，蕴含 ∀h ¬DataBreach(h)",
        ),
        QuerySpec(
            "Q4", "域管理员账号是否被接管", "ground",
            (P("DomainAdmin", "domainadmin"),), True,
            "验证 R08 域控接管链",
        ),
        QuerySpec(
            "Q5", "监控节点是否数据泄露", "negative",
            (P("DataBreach", "mon_01"),), False,
            "死路验证：mon-01 无漏洞、非关键资产，应证不出",
        ),
        QuerySpec(
            "Q6", "已打补丁的 db-02 是否可被利用", "negative",
            (P("Exploitable", "db_02", "CVE_2023_21980"),), False,
            "验证 R02 的 Unpatched 前提与 R12 缓解规则",
        ),
    ]
    return qs
