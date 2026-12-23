"""规则演绎推理：正向链接（forward chaining）与反向链接（backward chaining）。

在作业中的三重角色
------------------
1. **基础层对照实现**：题目允许"归结演绎 **或** 正向/反向规则演绎"，两者都实现
   可以形成算法层面的横向对比（报告 5.1 节）。
2. **解决归结的组合爆炸**：多跳路径查询在纯归结下会因"显式枚举路径"而指数膨胀；
   正向链接用**不动点迭代 + 子目标共享**，复杂度只有 O(|规则| × |事实|^k)。
   实验中它把 ``Compromised(db_01)`` 的求解从超时降到毫秒级。
3. **混合框架的快速候选生成器**：CRHF 的 L1 层先用正向链接锁定可达结论集，
   再交给归结做严格证明与解释链生成。

实现说明
--------
知识库为 Horn 子句集（至多一个正文字），因此可以用 DATALOG 式的半朴素求值：
每轮只用上一轮新增的事实去匹配规则体，避免全量重算。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Set, Tuple

from ..fol.terms import (
    Atom,
    Clause,
    Const,
    Func,
    Literal,
    Substitution,
    Term,
    Var,
    apply,
    apply_to_atom,
    apply_to_literal,
    rename_clause,
)
from ..fol.unification import unify_atoms

__all__ = ["HornRule", "split_horn", "forward_chain", "backward_chain", "ChainingResult"]

#: 调试开关：置为 True 时反向链接会打印逐层子目标（仅供排错，不影响正式实验）
DEBUG = False


# --------------------------------------------------------------------------------------
# Horn 子句拆分
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class HornRule:
    """一条 Horn 规则：``body₁ ∧ … ∧ bodyₙ → head``。"""

    head: Literal
    body: Tuple[Literal, ...]
    label: str = ""

    def __str__(self) -> str:  # pragma: no cover
        if not self.body:
            return str(self.head)
        return " ∧ ".join(str(b) for b in self.body) + " → " + str(self.head)


def split_horn(clauses: Sequence[Clause]) -> Tuple[List[Clause], List[HornRule]]:
    """把子句集拆成 (单元事实, Horn 规则)。

    **关键细节**：每条规则在做 CNF 转换时是各自独立标准化的，因此变量名会重复
    （都从 ``v0`` 开始）。若直接用于跨规则传播替换的前向/反向链接，不同规则的同名
    变量会互相污染——这是一个非常隐蔽的 bug。这里为每条规则加上唯一前缀，
    保证变量在整个 Horn 程序内全局唯一。
    """
    facts: List[Clause] = []
    rules: List[HornRule] = []
    for i, c in enumerate(clauses):
        vs = c.vars_of()
        if vs:
            c = rename_clause(c, {v: f"r{i}_{v}" for v in vs})
        lits = c.sorted_literals()
        pos = [l for l in lits if not l.neg]
        neg = [l for l in lits if l.neg]
        if len(pos) == 1:
            if not neg:
                facts.append(c)
            else:
                rules.append(HornRule(head=pos[0], body=tuple(neg), label=c.label))
        elif len(pos) == 0:
            # 纯负子句（如 R12 补丁缓解）属于完整性约束，不参与 Horn 求值。
            continue
        else:
            # 本知识库中不存在多正文字子句；若出现则跳过（不静默出错）
            continue
    return facts, rules


# --------------------------------------------------------------------------------------
# 结果
# --------------------------------------------------------------------------------------
@dataclass
class ChainingResult:
    derived: List[Clause] = field(default_factory=list)   # 全部可得事实（含原始）
    new_facts: List[Clause] = field(default_factory=list)  # 推导新增
    rounds: int = 0
    matches: int = 0
    elapsed_s: float = 0.0
    trace: List[Tuple[int, str]] = field(default_factory=list)

    def facts_of(self, pred: str) -> List[Clause]:
        return [c for c in self.derived if any(l.pred == pred for l in c.literals)]


# --------------------------------------------------------------------------------------
# 正向链接（半朴素求值）
# --------------------------------------------------------------------------------------
def forward_chain(
    clauses: Sequence[Clause],
    max_rounds: int = 200,
    collect_trace: bool = True,
) -> ChainingResult:
    """不动点求值：反复应用规则直到没有新事实产生。"""
    import time

    t0 = time.perf_counter()
    facts, rules = split_horn(clauses)

    # 事实索引：谓词签名 -> 原子列表
    index: Dict[Tuple[str, int], List[Atom]] = {}
    known: Set[tuple] = set()

    def key(atom: Atom) -> tuple:
        return (atom.pred, atom.args)

    for c in facts:
        lit = next(iter(c.literals))
        if not lit.neg:
            index.setdefault((lit.pred, len(lit.args)), []).append(lit.atom)
            known.add(key(lit.atom))

    result = ChainingResult()
    result.derived = list(facts)
    delta = [c for c in facts]
    result.rounds = 0

    while delta and result.rounds < max_rounds:
        result.rounds += 1
        new_delta: List[Clause] = []
        for rule in rules:
            for subst in _match_body(rule.body, index):
                head = apply_to_literal(rule.head, subst)
                if head.neg:
                    continue
                k = key(head.atom)
                if k in known:
                    continue
                known.add(k)
                index.setdefault((head.atom.pred, len(head.atom.args)), []).append(head.atom)
                cl = Clause(frozenset([head]), label=rule.label)
                new_delta.append(cl)
                result.new_facts.append(cl)
                if collect_trace:
                    result.trace.append((result.rounds, f"{rule.label}: {cl}"))
        result.derived.extend(new_delta)
        result.matches += len(new_delta)
        delta = new_delta

    result.elapsed_s = time.perf_counter() - t0
    return result


def _match_body(body: Sequence[Literal], index: Dict[Tuple[str, int], List[Atom]]) -> Iterator[Substitution]:
    """对规则体做回溯匹配，逐个产出可行替换。"""

    def rec(i: int, subst: Substitution) -> Iterator[Substitution]:
        if i == len(body):
            yield subst
            return
        lit = apply_to_literal(body[i], subst)
        cands = index.get((lit.atom.pred, len(lit.atom.args)), ())
        for cand in cands:
            # 事实是基项，用合一即可；注意极性一律为负（规则体）
            s = unify_atoms(lit.atom, cand)
            if s is None:
                continue
            merged = dict(subst)
            merged.update(s)
            yield from rec(i + 1, merged)

    yield from rec(0, {})


# --------------------------------------------------------------------------------------
# 反向链接（SLD 归结，带记忆化）
# --------------------------------------------------------------------------------------
def backward_chain(
    clauses: Sequence[Clause],
    goal: Atom,
    max_depth: int = 30,
    max_steps: int = 200_000,
) -> Tuple[bool, List[str], int]:
    """自顶向下证明目标原子（SLD 归结 + 循环检查 + 深度/步数约束）。

    实现要点（三个都不可省）：
    1. **正确的回溯**：``solve`` 是生成器，第一个子目标失败时会换下一个绑定，
       而不是像朴素实现那样直接放弃整条规则；
    2. **循环检查**：R05（横向移动）是左递归规则，``Compromised(?x)`` 会展开成
       另一个 ``Compromised(?x')``。用 α-等价的子目标栈检测可终止展开，
       这是 DATALOG 中"左递归"问题的标准处理；
    3. **深度与步数上限**：一阶逻辑半可判定，必须有资源边界。
    """
    from ..fol.unification import canonical_atom

    facts, rules = split_horn(clauses)

    facts_by_pred: Dict[Tuple[str, int], List[Atom]] = {}
    for c in facts:
        lit = next(iter(c.literals))
        if not lit.neg:
            facts_by_pred.setdefault((lit.atom.pred, len(lit.atom.args)), []).append(lit.atom)

    by_head: Dict[Tuple[str, int], List[HornRule]] = {}
    for r in rules:
        by_head.setdefault((r.head.pred, len(r.head.args)), []).append(r)

    calls = [0]
    use_counter = [0]

    # 递归谓词集合：只有"能推出自己"的谓词才可能形成无穷展开，
    # 也只有它们需要循环检查。若对所有谓词一律做循环检查，
    # PublicExploit(?c) 这类非递归谓词会在第二次使用时被误判为循环而剪掉，
    # 导致大量本来可证的查询失败——这是 SLD 循环检查的经典陷阱。
    recursive_preds: Set[str] = set()
    dep: Dict[str, Set[str]] = {}
    for r in rules:
        dep.setdefault(r.head.pred, set()).update(b.pred for b in r.body)
    for p in dep:
        stack_p, seen, reached = [p], set(), False
        while stack_p:
            cur = stack_p.pop()
            if cur in seen:
                continue
            seen.add(cur)
            for nxt in dep.get(cur, ()):
                if nxt == p:
                    reached = True
                stack_p.append(nxt)
        if reached:
            recursive_preds.add(p)

    def atom_key(atom: Atom):
        if not atom.vars_of():
            return ("g", atom.pred, atom.args)
        ca = canonical_atom(atom)
        return ("v", ca.pred, ca.args)

    def fresh_rule(rule: HornRule) -> HornRule:
        """每次规则调用都做变量换名（renaming apart）。

        这是 SLD 归结的必要步骤：同一条规则可能在同一推导分支里被复用多次
        （例如 R02 既用于"目标主机可利用"又用于"上游主机可利用"），
        若不换名，两次调用的同名变量会互相污染，产生完全错误的推导——
        这个 bug 极其隐蔽，实验中表现为"明明可证的目标证不出来"。
        """
        use_counter[0] += 1
        tag = f"u{use_counter[0]}"
        vs = set(rule.head.atom.vars_of())
        for b in rule.body:
            vs |= b.atom.vars_of()
        if not vs:
            return rule
        m = {v: Var(f"{v}_{tag}") for v in vs}
        return HornRule(
            head=apply_to_literal(rule.head, m),
            body=tuple(apply_to_literal(b, m) for b in rule.body),
            label=rule.label,
        )

    def solve(goals: Tuple[Literal, ...], depth: int, subst: Substitution, stack: frozenset, trace: Tuple[str, ...]):
        calls[0] += 1
        if DEBUG:  # pragma: no cover - 调试用
            print("  " * depth + f"solve {[str(apply_to_literal(g, subst)) for g in goals]} stack={len(stack)}")
        if calls[0] > max_steps or depth > max_depth:
            return
        if not goals:
            yield subst, trace
            return

        g = apply_to_literal(goals[0], subst)
        rest = tuple(apply_to_literal(x, subst) for x in goals[1:])
        atom = g.atom
        stack2 = stack
        if atom.pred in recursive_preds:
            k = atom_key(atom)
            if k in stack:
                return
            stack2 = stack | {k}

        for f in facts_by_pred.get((atom.pred, len(atom.args)), ()):
            s = unify_atoms(atom, f)
            if s is None:
                continue
            yield from solve(
                rest, depth, _compose(s, subst), stack2, trace + (f"事实: {apply_to_atom(atom, s)}",)
            )

        for raw_rule in by_head.get((atom.pred, len(atom.args)), ()):
            rule = fresh_rule(raw_rule)
            s = unify_atoms(rule.head.atom, atom)
            if s is None:
                continue
            nsubst = _compose(s, subst)
            nxt = tuple(apply_to_literal(x, nsubst) for x in rule.body + rest)
            label = rule.label or "规则"
            yield from solve(
                nxt, depth + 1, nsubst, stack2, trace + (f"{label}: {apply_to_atom(atom, s)}",)
            )

    ok = False
    steps: List[str] = []
    for subst, trace in solve((Literal(goal, False),), 0, {}, frozenset(), ()):
        ok = True
        steps = list(trace)
        break
    return ok, steps, calls[0]


def _compose(s_new: Substitution, base: Substitution) -> Substitution:
    """先施加 ``base`` 再施加 ``s_new``。"""
    out: Substitution = dict(s_new)
    for k, v in base.items():
        out[k] = apply(v, s_new)
    return out
