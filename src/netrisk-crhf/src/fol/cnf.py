"""一阶谓词逻辑 → 子句集（CNF）的完整转换管线。

这是"归结原理"实现中最容易出错、也是报告中最需要逐步骤展示的一环。
本模块把经典教材（Russell & Norvig, AIMA 第 9 章；王永庆《人工智能原理与方法》）
给出的七步流程逐条落地，并记录每一步的中间公式：

    1. 消去 ↔            eliminate_iff
    2. 消去 →            eliminate_implies
    3. 否定内移 (NNF)     push_negation
    4. 变量标准化分离     standardize_apart
    5. Skolem 化         skolemize
    6. 丢弃全称量词       drop_universals
    7. 分配律展开取子句   distribute

其中第 4 步（bound 变量唯一化）在本实现中被"提前"用于保证第 5 步替换的正确性：
若不先把各规则的变量名区分开，Skolem 替换可能误伤其它规则的同名变量。
"""

from __future__ import annotations

from typing import Callable, Dict, List, Sequence, Tuple

from .formula import And, Bool, Exists, Forall, Formula, Iff, Implies, Not, Or, Pred, free_vars, universal_closure
from .terms import Atom, Clause, Const, Func, Literal, Substitution, Term, Var

__all__ = [
    "to_cnf",
    "cnf_steps",
    "eliminate_iff",
    "eliminate_implies",
    "push_negation",
    "standardize_apart",
    "skolemize",
    "drop_universals",
    "distribute",
]


# --------------------------------------------------------------------------------------
# 公式上的替换（含约束变量遮蔽保护）
# --------------------------------------------------------------------------------------
def _subst_term(t: Term, subst: Substitution) -> Term:
    if isinstance(t, Var):
        return subst.get(t.name, t)
    if isinstance(t, Const):
        return t
    return Func(t.name, tuple(_subst_term(a, subst) for a in t.args))


def subst_formula(f: Formula, subst: Substitution) -> Formula:
    """把替换作用到公式（只在自由出现处生效）。"""
    if isinstance(f, Bool):
        return f
    if isinstance(f, Pred):
        return Pred(Atom(f.atom.pred, tuple(_subst_term(a, subst) for a in f.atom.args)))
    if isinstance(f, Not):
        return Not(subst_formula(f.f, subst))
    if isinstance(f, And):
        return And(*(subst_formula(a, subst) for a in f.args))
    if isinstance(f, Or):
        return Or(*(subst_formula(a, subst) for a in f.args))
    if isinstance(f, Implies):
        return Implies(subst_formula(f.left, subst), subst_formula(f.right, subst))
    if isinstance(f, Iff):
        return Iff(subst_formula(f.left, subst), subst_formula(f.right, subst))
    if isinstance(f, Forall):
        inner = {k: v for k, v in subst.items() if k != f.var}
        return Forall(f.var, subst_formula(f.f, inner))
    if isinstance(f, Exists):
        inner = {k: v for k, v in subst.items() if k != f.var}
        return Exists(f.var, subst_formula(f.f, inner))
    raise TypeError(f"未知公式类型: {type(f)}")


# --------------------------------------------------------------------------------------
# 步骤 1-2：连接词消去
# --------------------------------------------------------------------------------------
def eliminate_iff(f: Formula) -> Formula:
    """``A ↔ B`` 化为 ``(A → B) ∧ (B → A)``。"""
    if isinstance(f, Iff):
        a, b = eliminate_iff(f.left), eliminate_iff(f.right)
        return And(Implies(a, b), Implies(b, a))
    return _map_children(f, eliminate_iff)


def eliminate_implies(f: Formula) -> Formula:
    """``A → B`` 化为 ``¬A ∨ B``。"""
    if isinstance(f, Implies):
        a, b = eliminate_implies(f.left), eliminate_implies(f.right)
        return Or(Not(a), b)
    return _map_children(f, eliminate_implies)


def _map_children(f: Formula, fn: Callable[[Formula], Formula]) -> Formula:
    if isinstance(f, (Bool, Pred)):
        return f
    if isinstance(f, Not):
        return Not(fn(f.f))
    if isinstance(f, And):
        return And(*(fn(a) for a in f.args))
    if isinstance(f, Or):
        return Or(*(fn(a) for a in f.args))
    if isinstance(f, Implies):
        return Implies(fn(f.left), fn(f.right))
    if isinstance(f, Iff):
        return Iff(fn(f.left), fn(f.right))
    if isinstance(f, Forall):
        return Forall(f.var, fn(f.f))
    if isinstance(f, Exists):
        return Exists(f.var, fn(f.f))
    raise TypeError(f"未知公式类型: {type(f)}")


# --------------------------------------------------------------------------------------
# 步骤 3：否定内移 → 否定范式 NNF
# --------------------------------------------------------------------------------------
def push_negation(f: Formula) -> Formula:
    """把 ``¬`` 推到原子级（De Morgan + 量词对偶）。"""
    return _nnf(f, False)


def _nnf(f: Formula, neg: bool) -> Formula:
    if isinstance(f, Bool):
        return Bool(not f.value) if neg else f
    if isinstance(f, Pred):
        return Not(f) if neg else f
    if isinstance(f, Not):
        return _nnf(f.f, not neg)
    if isinstance(f, And):
        kids = tuple(_nnf(a, neg) for a in f.args)
        return Or(*kids) if neg else And(*kids)
    if isinstance(f, Or):
        kids = tuple(_nnf(a, neg) for a in f.args)
        return And(*kids) if neg else Or(*kids)
    if isinstance(f, Forall):
        return Exists(f.var, _nnf(f.f, neg)) if neg else Forall(f.var, _nnf(f.f, neg))
    if isinstance(f, Exists):
        return Forall(f.var, _nnf(f.f, neg)) if neg else Exists(f.var, _nnf(f.f, neg))
    raise TypeError(f"NNF 阶段出现未消去的连接词: {type(f).__name__}")


# --------------------------------------------------------------------------------------
# 步骤 4：变量标准化分离
# --------------------------------------------------------------------------------------
def standardize_apart(f: Formula, _counter: List[int] | None = None) -> Formula:
    """把所有约束变量重命名为全局唯一名（``v0``, ``v1``, ...）。"""
    if _counter is None:
        _counter = [0]

    def walk(g: Formula) -> Formula:
        if isinstance(g, (Bool, Pred)):
            return g
        if isinstance(g, Not):
            return Not(walk(g.f))
        if isinstance(g, And):
            return And(*(walk(a) for a in g.args))
        if isinstance(g, Or):
            return Or(*(walk(a) for a in g.args))
        if isinstance(g, Implies):
            return Implies(walk(g.left), walk(g.right))
        if isinstance(g, Iff):
            return Iff(walk(g.left), walk(g.right))
        if isinstance(g, Forall):
            fresh = f"v{_counter[0]}"
            _counter[0] += 1
            return Forall(fresh, walk(subst_formula(g.f, {g.var: Var(fresh)})))
        if isinstance(g, Exists):
            fresh = f"v{_counter[0]}"
            _counter[0] += 1
            return Exists(fresh, walk(subst_formula(g.f, {g.var: Var(fresh)})))
        raise TypeError(f"未知公式类型: {type(g)}")

    return walk(f)


# --------------------------------------------------------------------------------------
# 步骤 5：Skolem 化
# --------------------------------------------------------------------------------------
def skolemize(f: Formula, _counter: List[int] | None = None) -> Formula:
    """存在量词实例化为 Skolem 常量 / Skolem 函数。

    * 若 ``∃x`` 外侧无全称量词 → 用新常量 ``sk_n``；
    * 否则 → 用 ``sk_n(y1,...,yk)``，其中 ``yi`` 为外侧全部全称变量。
    """
    if _counter is None:
        _counter = [0]
    all_vars: Dict[int, str] = {}

    def walk(g: Formula, scope: List[str]) -> Formula:
        if isinstance(g, (Bool, Pred)):
            return g
        if isinstance(g, Not):
            return Not(walk(g.f, scope))
        if isinstance(g, And):
            return And(*(walk(a, scope) for a in g.args))
        if isinstance(g, Or):
            return Or(*(walk(a, scope) for a in g.args))
        if isinstance(g, Implies):
            return Implies(walk(g.left, scope), walk(g.right, scope))
        if isinstance(g, Iff):
            return Iff(walk(g.left, scope), walk(g.right, scope))
        if isinstance(g, Forall):
            return Forall(g.var, walk(g.f, scope + [g.var]))
        if isinstance(g, Exists):
            name = f"sk{_counter[0]}"
            _counter[0] += 1
            if not scope:
                term: Term = Const(name)
            else:
                term = Func(name, tuple(Var(v) for v in scope))
            return walk(subst_formula(g.f, {g.var: term}), scope)
        raise TypeError(f"未知公式类型: {type(g)}")

    assert not free_vars(f), "Skolem 化前应先做全称闭包，避免自由变量"
    return walk(f, [])


# --------------------------------------------------------------------------------------
# 步骤 6：丢弃全称量词
# --------------------------------------------------------------------------------------
def drop_universals(f: Formula) -> Formula:
    while isinstance(f, Forall):
        f = f.f
    return _map_children(f, drop_universals) if not isinstance(f, (Bool, Pred)) else f


# --------------------------------------------------------------------------------------
# 步骤 7：分配律展开 → 子句集
# --------------------------------------------------------------------------------------
def _distribute(f: Formula) -> List[List[Literal]]:
    """返回析取范式：外层是合取（子句列表），内层是析取（文字列表）。"""
    if isinstance(f, Pred):
        return [[Literal(f.atom, False)]]
    if isinstance(f, Not):
        assert isinstance(f.f, Pred), "NNF 后 ¬ 只应包裹原子"
        return [[Literal(f.f.atom, True)]]
    if isinstance(f, Bool):
        return [[]] if f.value else [[]]  # 见下方说明
    if isinstance(f, And):
        out: List[List[Literal]] = []
        for a in f.args:
            out.extend(_distribute(a))
        return out
    if isinstance(f, Or):
        acc: List[List[Literal]] = [[]]
        for a in f.args:
            sub = _distribute(a)
            new_acc: List[List[Literal]] = []
            for left in acc:
                for right in sub:
                    new_acc.append(left + right)
            acc = new_acc
        return acc
    raise TypeError(f"分配律阶段出现非法结构: {type(f).__name__}")


def distribute(f: Formula) -> List[Clause]:
    """分配律展开并构造 :class:`Clause` 列表（自动去重、剔除重言子句）。"""
    raw = _distribute(drop_universals(f))
    out: List[Clause] = []
    seen = set()
    for lits in raw:
        c = Clause(frozenset(lits))
        if c.is_tautology():
            continue  # 重言子句永真，可安全删除
        k = c.key()
        if k in seen:
            continue
        seen.add(k)
        out.append(c)
    return out


# --------------------------------------------------------------------------------------
# 对外入口
# --------------------------------------------------------------------------------------
def to_cnf(f: Formula, label: str = "") -> List[Clause]:
    """把一个闭公式转换为子句集。"""
    f = universal_closure(f)
    clauses = distribute(skolemize(standardize_apart(push_negation(eliminate_implies(eliminate_iff(f))))))
    if label:
        return [Clause(c.literals, label) for c in clauses]
    return clauses


def cnf_steps(f: Formula) -> List[Tuple[str, str]]:
    """返回转换各阶段的中间公式，用于报告中的"公式推导"展示。"""
    steps: List[Tuple[str, str]] = []
    f = universal_closure(f)
    steps.append(("0. 原始公式（含全称闭包）", str(f)))
    f = eliminate_iff(f)
    steps.append(("1. 消去 ↔", str(f)))
    f = eliminate_implies(f)
    steps.append(("2. 消去 →", str(f)))
    f = push_negation(f)
    steps.append(("3. 否定内移（NNF）", str(f)))
    f = standardize_apart(f)
    steps.append(("4. 变量标准化分离", str(f)))
    f = skolemize(f)
    steps.append(("5. Skolem 化", str(f)))
    f2 = drop_universals(f)
    steps.append(("6. 丢弃全称量词", str(f2)))
    clauses = distribute(f)
    steps.append(("7. 分配律展开为子句集", "\n".join(f"   C{i + 1}: {c}" for i, c in enumerate(clauses))))
    return steps
