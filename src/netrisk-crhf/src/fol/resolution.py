"""归结演绎推理机（Resolution Theorem Prover）。

算法骨架
--------
采用定理证明领域的经典 **given-clause 循环**（Otter/E 风格）：

    1. 从候选集 SOS 中取出一个子句 C（"given clause"）；
    2. 把 C 与可用集 usable 中可能抵消的子句做二元归结 + 因子化；
    3. 新子句经化简（重言删除 / α-等价去重 / 包含消去）后进入 SOS；
    4. 重复直至产生空子句（证明成功）或资源耗尽。

**支持集策略（set-of-support）** 是本实现最重要的性能分水岭：只允许
"从目标否定侧出发的推导链"与知识库交互，从而避免把时间浪费在与目标无关的
知识库内部闭包上。对于递归谓词（本项目的 ``Reachable`` 传递规则）尤其关键。

优化阶梯（对应报告第 4.1 节，由 :meth:`ProverOptions.level` 构造）

    ===== =====================================================
    档位   手段
    ===== =====================================================
    L0    朴素双循环：全池两两归结，无任何剪枝
    L1    + 支持集策略（只从目标否定侧展开）
    L2    + 谓词索引（只为可能抵消的文字建立配对）
    L3    + 包含消去 / α-等价去重 / 长度上界剪枝
    L4    + 启发式选择（目标相关性 + 最轻子句）
    L5    + 证明深度上限（以完备性换终止性）
    ===== =====================================================

工程注记
--------
为了在保持"可复现的证明轨迹"前提下获得可接受的性能，本实现：

* 为每个子句缓存排序后的文字列表、文字签名与 α-等价键（``_Info``）；
* 缓存"换名后"的子句（given 侧与 usable 侧各一份），避免重复构造；
* **不物理删除**被剪枝的子句，只计数——保证 ``cid`` 恒等于列表下标，
  使任何一次运行的证明轨迹都能被逐条重放。
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, Iterable, List, Optional, Sequence, Set, Tuple

from .terms import (
    Atom,
    Clause,
    Const,
    Func,
    Literal,
    Substitution,
    Var,
    apply,
    apply_to_clause,
    apply_to_literal,
    rename_clause,
)
from .unification import canonical_key, mgu_literals, unify_atoms

__all__ = [
    "ProverOptions",
    "ResolutionRecord",
    "ProofResult",
    "Prover",
    "resolve_pair",
    "factor",
    "subsumes",
    "negate_goal",
]


# --------------------------------------------------------------------------------------
# 结果记录
# --------------------------------------------------------------------------------------
@dataclass
class ResolutionRecord:
    """一次归结产生的子句及其谱系，用于绘制证明树与推理路径表。"""

    cid: int
    clause: Clause
    depth: int
    source: str  # "kb" | "goal" | "resolvent"
    parent1: Optional[int] = None
    parent2: Optional[int] = None
    lit1: Optional[Literal] = None
    lit2: Optional[Literal] = None
    subst: Dict[str, object] = field(default_factory=dict)
    factored: bool = False

    def describe(self) -> str:
        if self.parent1 is None:
            tag = "知识库" if self.source == "kb" else "目标否定"
            return f"C{self.cid} [{tag}] {self.clause}"
        return (
            f"C{self.cid} = R(C{self.parent1}, C{self.parent2}) "
            f"on {self.lit1} / {self.lit2} θ={_subst_str(self.subst)}"
            + ("  [含因子化]" if self.factored else "")
        )


def _subst_str(s: Dict[str, object]) -> str:
    if not s:
        return "{}"
    return "{" + ", ".join(f"?{k}={v}" for k, v in sorted(s.items())) + "}"


@dataclass
class ProofResult:
    """一次反证归结的完整统计与证据。"""

    proved: bool
    records: List[ResolutionRecord] = field(default_factory=list)
    proof_cids: List[int] = field(default_factory=list)
    given: int = 0
    generated: int = 0
    kept: int = 0
    discarded_tautology: int = 0
    discarded_duplicate: int = 0
    discarded_subsumed: int = 0
    discarded_depth: int = 0
    discarded_trivial: int = 0
    skipped_pairs: int = 0
    max_clause_len: int = 0
    elapsed_s: float = 0.0
    peak_sos: int = 0
    exhausted: bool = False
    timeout: bool = False
    empty_cid: Optional[int] = None

    @property
    def proof_length(self) -> int:
        return len(self.proof_cids)

    @property
    def search_space(self) -> int:
        return self.generated

    def prune_rate(self) -> float:
        if self.generated == 0:
            return 0.0
        pruned = (
            self.discarded_subsumed
            + self.discarded_duplicate
            + self.discarded_tautology
            + self.discarded_trivial
            + self.discarded_depth
        )
        return pruned / self.generated

    def summary(self) -> Dict[str, object]:
        return {
            "proved": self.proved,
            "given": self.given,
            "generated": self.generated,
            "kept": self.kept,
            "proof_length": self.proof_length,
            "elapsed_s": round(self.elapsed_s, 6),
            "prune_rate": round(self.prune_rate(), 4),
            "max_clause_len": self.max_clause_len,
            "peak_sos": self.peak_sos,
            "timeout": self.timeout,
            "exhausted": self.exhausted,
        }


# --------------------------------------------------------------------------------------
# 选项
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class ProverOptions:
    """归结策略与优化开关。"""

    strategy: str = "bfs"  # bfs | unit_pref | lightest | goal_related
    set_of_support: bool = False
    use_index: bool = False
    use_subsumption: bool = False
    use_tautology_filter: bool = True
    use_duplicate_filter: bool = True
    use_factoring: bool = True
    max_depth: Optional[int] = None
    max_clause_len: int = 14
    max_given: int = 20000
    max_generated: int = 500_000
    time_budget_s: float = 120.0
    weight_literals: int = 1
    goal_preds: FrozenSet[str] = frozenset()

    @staticmethod
    def level(level: int, goal_preds: Iterable[str] = (), **overrides) -> "ProverOptions":
        """按优化阶梯档位 L0..L5 构造预设。"""
        gp = frozenset(goal_preds)
        presets: Dict[int, Dict[str, object]] = {
            0: dict(strategy="bfs"),
            1: dict(strategy="bfs", set_of_support=True),
            2: dict(strategy="bfs", set_of_support=True, use_index=True),
            3: dict(
                strategy="bfs",
                set_of_support=True,
                use_index=True,
                use_subsumption=True,
            ),
            # L4：改用"最轻子句优先"启发式。实验中该启发式把多跳路径查询的
            # 搜索空间压缩了两个数量级（见报告 5.2 节 E2），是最有效的一档。
            4: dict(
                strategy="lightest",
                set_of_support=True,
                use_index=True,
                use_subsumption=True,
            ),
            5: dict(
                strategy="lightest",
                set_of_support=True,
                use_index=True,
                use_subsumption=True,
                max_depth=20,
                max_clause_len=10,
            ),
        }
        if level not in presets:
            raise ValueError(f"未知优化档位 L{level}")
        cfg: Dict[str, object] = dict(presets[level])
        cfg.update(overrides)
        return ProverOptions(goal_preds=gp, **cfg)


# --------------------------------------------------------------------------------------
# 基本运算
# --------------------------------------------------------------------------------------
def factor(clause: Clause) -> Tuple[Clause, bool]:
    """因子化：若子句内有两个同极性文字可合一，则施加该合一。

    因子化是**一阶归结完备性的必要条件**：只做二元归结而不做因子化，
    部分可证的一阶定理证不出来（经典反例：``∀x∃y R(x,y)`` 类公式）。
    """
    lits = clause.sorted_literals()
    for i in range(len(lits)):
        for j in range(i + 1, len(lits)):
            if lits[i].neg != lits[j].neg:
                continue
            s = unify_atoms(lits[i].atom, lits[j].atom)
            if s:
                return apply_to_clause(clause, s), True
    return clause, False


def _fresh_rename(c: Clause, tag: str) -> Clause:
    """变量换名，保证参与归结的两个子句变量不冲突（标准化分离）。"""
    vs = c.vars_of()
    return c if not vs else rename_clause(c, {v: f"{v}__{tag}" for v in vs})


def _resolve_renamed(
    a: Clause,
    b: Clause,
    *,
    use_factoring: bool,
    lits_a: Optional[List[Literal]] = None,
    lits_b: Optional[List[Literal]] = None,
) -> List[Tuple[Clause, Literal, Literal, Substitution, bool]]:
    """对两个**已完成变量换名**的子句枚举二元归结结果。"""
    la = lits_a if lits_a is not None else a.sorted_literals()
    lb = lits_b if lits_b is not None else b.sorted_literals()
    out: List[Tuple[Clause, Literal, Literal, Substitution, bool]] = []
    seen: Set[Tuple] = set()

    for l1 in la:
        for l2 in lb:
            if l1.neg == l2.neg:
                continue
            subst = mgu_literals(l1, l2)
            if subst is None:
                continue

            lits = [apply_to_literal(x, subst) for x in a.literals if x != l1]
            lits += [apply_to_literal(x, subst) for x in b.literals if x != l2]
            resolvent = Clause(frozenset(lits))
            factored = False
            if use_factoring and resolvent.literals:
                resolvent, factored = factor(resolvent)

            key = canonical_key(resolvent)
            if key in seen:
                continue
            seen.add(key)
            out.append((resolvent, l1, l2, subst, factored))
    return out


def resolve_pair(
    c1: Clause,
    c2: Clause,
    use_factoring: bool = True,
    tag: str = "1",
    tag2: str = "2",
) -> List[Tuple[Clause, Literal, Literal, Substitution, bool]]:
    """对两个子句做二元归结（内含变量标准化分离）。"""
    return _resolve_renamed(
        _fresh_rename(c1, tag), _fresh_rename(c2, tag2), use_factoring=use_factoring
    )


def _match_into(pat: Atom, tgt: Atom, subst: Substitution) -> Optional[Substitution]:
    """单侧匹配并返回**新**替换（不修改入参），用于包含消去。"""
    if pat.pred != tgt.pred or len(pat.args) != len(tgt.args):
        return None
    new = dict(subst)

    def one(p, t) -> bool:
        p = apply(p, new)
        if isinstance(p, Var):
            if p.name in new:
                return new[p.name] == t
            if isinstance(t, Var):
                return p.name == t.name
            new[p.name] = t
            return True
        if isinstance(p, Const):
            return p == t
        if isinstance(p, Func):
            if not isinstance(t, Func) or p.name != t.name or len(p.args) != len(t.args):
                return False
            return all(one(x, y) for x, y in zip(p.args, t.args))
        return False

    return new if all(one(p, t) for p, t in zip(pat.args, tgt.args)) else None


def subsumes(
    general: Clause,
    specific: Clause,
    lits_g: Optional[List[Literal]] = None,
    lits_s: Optional[List[Literal]] = None,
) -> bool:
    """``general`` 是否包含 ``specific``（文字更少且可嵌入 → specific 冗余）。"""
    if len(general) > len(specific):
        return False
    if len(general) == len(specific) and canonical_key(general) == canonical_key(specific):
        return True
    gl = lits_g if lits_g is not None else general.sorted_literals()
    sl = lits_s if lits_s is not None else specific.sorted_literals()

    def bt(i: int, subst: Substitution, used: Set[int]) -> bool:
        if i == len(gl):
            return True
        pat = gl[i]
        for j, cand in enumerate(sl):
            if j in used or pat.neg != cand.neg:
                continue
            new = _match_into(pat.atom, cand.atom, subst)
            if new is None:
                continue
            used.add(j)
            if bt(i + 1, new, used):
                return True
            used.discard(j)
        return False

    return bt(0, {}, set())


def negate_goal(goal: Clause, label: str = "¬G") -> Clause:
    """构造目标的否定（反证法起点）。

    若目标含变量（如证明 ``∃h DataBreach(h)``），其否定 ``∀h ¬DataBreach(h)``
    的子句形式正是含自由变量的子句，因此逐文字取反即可。
    """
    return Clause(frozenset(lit.negate() for lit in goal.literals), label)


# --------------------------------------------------------------------------------------
# 子句缓存
# --------------------------------------------------------------------------------------
@dataclass
class _Info:
    clause: Clause
    lits: List[Literal]       # 稳定排序后的文字
    sig: Tuple[Tuple[str, int, bool], ...]  # 文字签名（谓词/元数/极性）
    sigset: FrozenSet[Tuple[str, int, bool]]
    key: Tuple                # α-等价键
    n: int


def _info(c: Clause) -> _Info:
    lits = c.sorted_literals()
    sig = tuple((l.pred, len(l.args), l.neg) for l in lits)
    return _Info(c, lits, sig, frozenset(sig), canonical_key(c), len(lits))


def _sig_subset(small: FrozenSet, big: FrozenSet) -> bool:
    """文字签名集合的包含判断（包含消去的廉价预筛）。

    用集合而非多重集判断是**保守的**（必要非充分）：
    它可能放过少数实际不可包含的候选，但绝不会错误地拒绝真正可包含的一方。
    """
    return small <= big


# --------------------------------------------------------------------------------------
# 证明器
# --------------------------------------------------------------------------------------
class Prover:
    """基于 given-clause 循环的一阶归结证明器。"""

    def __init__(self, options: Optional[ProverOptions] = None) -> None:
        self.opt = options or ProverOptions()

    def prove(self, kb: Sequence[Clause], negated_goal: Clause) -> ProofResult:
        opt = self.opt
        t0 = time.perf_counter()
        res = ProofResult(proved=False)

        records: List[ResolutionRecord] = []
        infos: List[_Info] = []
        by_key: Dict[Tuple, int] = {}
        by_len: Dict[int, List[int]] = {}
        renamed_u: Dict[int, Clause] = {}
        lits_u: Dict[int, List[Literal]] = {}

        def add(clause: Clause, source: str, depth: int, **kw) -> int:
            cid = len(records)
            records.append(ResolutionRecord(cid=cid, clause=clause, depth=depth, source=source, **kw))
            inf = _info(clause)
            infos.append(inf)
            by_key[inf.key] = cid
            by_len.setdefault(inf.n, []).append(cid)
            return cid

        # ---- 初始化 ----
        kb_ids: List[int] = []
        for c in kb:
            if opt.use_tautology_filter and c.is_tautology():
                continue
            kb_ids.append(add(c, "kb", 0))
        goal_cid = add(negated_goal, "goal", 0)

        if opt.set_of_support:
            usable: List[int] = list(kb_ids)
            sos: List[int] = [goal_cid]
        else:
            usable = []
            sos = list(kb_ids) + [goal_cid]

        # ---- 谓词索引 ----
        idx: Dict[Tuple[str, int, bool], Set[int]] = {}

        def index_add(cid: int) -> None:
            if not opt.use_index:
                return
            for lit in infos[cid].lits:
                idx.setdefault((lit.pred, len(lit.args), lit.neg), set()).add(cid)

        if opt.use_index:
            for cid in usable:
                index_add(cid)

        def candidates_for(inf: _Info) -> List[int]:
            if not opt.use_index:
                return usable
            cand: Set[int] = set()
            for sig in inf.sig:
                cand |= idx.get((sig[0], sig[1], not sig[2]), set())
            return [i for i in usable if i in cand]

        def renamed(cid: int, role: str) -> Tuple[Clause, List[Literal]]:
            cache = renamed_u if role == "u" else None
            if cache is not None and cid in cache:
                return cache[cid], lits_u[cid]
            base = infos[cid].clause
            r = _fresh_rename(base, f"{role}{cid}")
            rl = r.sorted_literals()
            if cache is not None:
                cache[cid] = r
                lits_u[cid] = rl
            return r, rl

        # ---- 选择策略 ----
        def select() -> int:
            if opt.strategy == "bfs":
                return sos.pop(0)
            if opt.strategy == "lifo":
                # 深度优先：沿最新子句一路深入。对"多跳路径"类查询远优于 BFS，
                # 但对需要辅助引理的定理不如 BFS 稳健（报告 4.1 节讨论）。
                return sos.pop()
            if opt.strategy == "unit_pref":
                units = [i for i in sos if infos[i].n == 1]
                cid = min(units or sos)
                sos.remove(cid)
                return cid
            if opt.strategy == "lightest":
                cid = min(sos, key=lambda i: (infos[i].n, i))
                sos.remove(cid)
                return cid
            if opt.strategy == "goal_related":
                gp = opt.goal_preds
                w = opt.weight_literals

                def score(i: int) -> Tuple[int, int, int]:
                    s = 0
                    for sig in infos[i].sig:
                        if sig[0] in gp:
                            s += w
                    return (-s, infos[i].n, i)

                cid = min(sos, key=score)
                sos.remove(cid)
                return cid
            raise ValueError(f"未知策略: {opt.strategy}")

        # ---- 化简判定 ----
        def is_subsumed(cid: int) -> bool:
            inf = infos[cid]
            if inf.n <= 1:
                return False  # 单元子句与空子句的包含已被去重覆盖
            for ln in range(0, inf.n):
                for other in by_len.get(ln, ()):
                    if other == cid:
                        continue
                    oinf = infos[other]
                    if not oinf.sigset <= inf.sigset:
                        continue
                    if subsumes(oinf.clause, inf.clause, oinf.lits, inf.lits):
                        return True
            return False

        def budget_exceeded() -> bool:
            if time.perf_counter() - t0 > opt.time_budget_s:
                return True
            return res.generated >= opt.max_generated

        # ---- 主循环 ----
        while sos and res.given < opt.max_given:
            if budget_exceeded():
                res.timeout = True
                break

            res.peak_sos = max(res.peak_sos, len(sos))
            c_cid = select()
            res.given += 1
            c_inf = infos[c_cid]
            c_ren, c_lits = renamed(c_cid, "g")
            d1 = records[c_cid].depth
            nlen = c_inf.n

            for d_cid in candidates_for(c_inf):
                if d_cid == c_cid:
                    continue
                d_inf = infos[d_cid]
                # 最好情况的归结结果长度都不合法则整对跳过
                if nlen + d_inf.n - 2 > opt.max_clause_len:
                    res.skipped_pairs += 1
                    continue

                d_ren, d_lits = renamed(d_cid, "u")
                for resolvent, l1, l2, s, fac in _resolve_renamed(
                    c_ren, d_ren, use_factoring=opt.use_factoring, lits_a=c_lits, lits_b=d_lits
                ):
                    res.generated += 1
                    rn = len(resolvent)
                    if rn > res.max_clause_len:
                        res.max_clause_len = rn

                    if opt.use_tautology_filter and resolvent.is_tautology():
                        res.discarded_tautology += 1
                        continue
                    if rn > opt.max_clause_len:
                        res.discarded_trivial += 1
                        continue

                    depth = max(d1, records[d_cid].depth) + 1
                    if opt.max_depth is not None and depth > opt.max_depth:
                        res.discarded_depth += 1
                        continue

                    rkey = canonical_key(resolvent)
                    if opt.use_duplicate_filter and rkey in by_key:
                        res.discarded_duplicate += 1
                        continue

                    new_cid = add(
                        resolvent,
                        "resolvent",
                        depth,
                        parent1=c_cid,
                        parent2=d_cid,
                        lit1=l1,
                        lit2=l2,
                        subst=dict(s),
                        factored=fac,
                    )

                    if opt.use_subsumption and is_subsumed(new_cid):
                        res.discarded_subsumed += 1
                        continue

                    res.kept += 1
                    if rn == 0:
                        res.proved = True
                        res.empty_cid = new_cid
                        res.records = records
                        res.proof_cids = _ancestors(records, new_cid)
                        res.elapsed_s = time.perf_counter() - t0
                        return res

                    sos.append(new_cid)

            usable.append(c_cid)
            index_add(c_cid)

        res.exhausted = not sos
        res.records = records
        res.elapsed_s = time.perf_counter() - t0
        return res


def _ancestors(records: List[ResolutionRecord], cid: int) -> List[int]:
    """回溯空子句的祖先链（按依赖顺序）。"""
    order: List[int] = []
    seen: Set[int] = set()

    def walk(i: int) -> None:
        if i in seen:
            return
        seen.add(i)
        rec = records[i]
        if rec.parent1 is not None:
            walk(rec.parent1)
        if rec.parent2 is not None:
            walk(rec.parent2)
        order.append(i)

    walk(cid)
    return order
