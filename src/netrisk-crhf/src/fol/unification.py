"""最一般合一（Most General Unifier, MGU）与子句规范化。

归结演绎的核心运算只有两个：**合一**与**抵消**。本模块负责前一环。

实现要点
--------
1. 采用"替换表 + 解引用到不动点"的经典算法（Robinson 1965），复杂度在常见知识库上可接受。
2. 含 **occurs check**，避免产生 ``?x -> f(?x)`` 这类无限项。
3. 额外提供 **α-等价规范化键**（``canonical_key``），用于在搜索中被重复生成的同构子句去重。
   这一步是收敛搜索空间的关键：没有它，归结会产生大量仅变量名不同的冗余子句。
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .terms import (
    Atom,
    Clause,
    Const,
    Func,
    Literal,
    Substitution,
    Term,
    Var,
    apply,
    compose,
    contains_var,
    is_var,
)

__all__ = ["unify_terms", "unify_atoms", "mgu_literals", "match_atom", "canonical_key", "canonical_atom"]


def _unify(t1: Term, t2: Term, subst: Substitution) -> bool:
    t1 = apply(t1, subst)
    t2 = apply(t2, subst)

    if t1 == t2:
        return True

    if is_var(t1) and is_var(t2):
        if t1.name == t2.name:  # pragma: no cover - 已被相等分支覆盖
            return True
        subst[t1.name] = t2
        return True

    if is_var(t1):
        if contains_var(t2, t1.name):
            return False  # occurs check: 禁止 ?x -> f(?x)
        subst[t1.name] = t2
        return True

    if is_var(t2):
        if contains_var(t1, t2.name):
            return False
        subst[t2.name] = t1
        return True

    if isinstance(t1, Const) or isinstance(t2, Const):
        return False  # 两个不同常量不可合一

    # 两者均为复合项
    assert isinstance(t1, Func) and isinstance(t2, Func)
    if t1.name != t2.name or len(t1.args) != len(t2.args):
        return False
    for a, b in zip(t1.args, t2.args):
        if not _unify(a, b, subst):
            return False
    return True


def unify_terms(t1: Term, t2: Term) -> Optional[Substitution]:
    """两个项的最一般合一；不可合一时返回 ``None``。"""
    subst: Substitution = {}
    return subst if _unify(t1, t2, subst) else None


def unify_atoms(a1: Atom, a2: Atom) -> Optional[Substitution]:
    """两个原子的最一般合一。谓词符号与元数必须一致。"""
    if a1.pred != a2.pred or len(a1.args) != len(a2.args):
        return None
    subst: Substitution = {}
    for x, y in zip(a1.args, a2.args):
        if not _unify(x, y, subst):
            return None
    return subst


def mgu_literals(l1: Literal, l2: Literal) -> Optional[Substitution]:
    """互补文字（``l2 == l1.negate()`` 的形态）之间的合一。

    调用方负责保证极性相反；这里只合一原子部分。
    """
    return unify_atoms(l1.atom, l2.atom)


def _unify_one_way(pat: Term, tgt: Term, subst: Substitution) -> bool:
    """单侧匹配：只允许给 *pat* 中的变量绑定，*tgt* 中的变量视为刚性符号。"""
    pat = apply(pat, subst)
    if is_var(pat):
        return True
    if isinstance(pat, Const):
        return pat == tgt
    if not isinstance(tgt, Func):
        return False
    if pat.name != tgt.name or len(pat.args) != len(tgt.args):
        return False
    return all(_unify_one_way(a, b, subst) for a, b in zip(pat.args, tgt.args))


def match_atom(pattern: Atom, target: Atom) -> Optional[Substitution]:
    """判断 ``pattern`` 能否匹配 ``target``（用于包含消去与规则包含检测）。"""
    if pattern.pred != target.pred or len(pattern.args) != len(target.args):
        return None
    subst: Substitution = {}
    for p, t in zip(pattern.args, target.args):
        if not _unify_one_way(p, t, subst):
            return None
    return subst


# --------------------------------------------------------------------------------------
# α-等价规范化
# --------------------------------------------------------------------------------------
def canonical_atom(a: Atom) -> Atom:
    """把原子中的变量按出现顺序重命名为 ``?v0, ?v1, ...``，得到 α-等价标准形。"""
    order: Dict[str, str] = {}

    def walk(t: Term) -> Term:
        if isinstance(t, Var):
            if t.name not in order:
                order[t.name] = f"v{len(order)}"
            return Var(order[t.name])
        if isinstance(t, Const):
            return t
        return Func(t.name, tuple(walk(x) for x in t.args))

    return Atom(a.pred, tuple(walk(x) for x in a.args))


def canonical_key(c: Clause) -> Tuple[Tuple[str, bool, Tuple[Term, ...]], ...]:
    """子句的 α-等价规范化键。

    两个仅变量名不同的子句会得到相同键，因此可以直接用于去重集合。
    为保证可哈希，变量名统一改写为 ``?v0...?vn``。
    """
    order: Dict[str, str] = {}
    out: List[Tuple[str, bool, Tuple[Term, ...]]] = []

    def walk(t: Term) -> Term:
        if isinstance(t, Var):
            if t.name not in order:
                order[t.name] = f"v{len(order)}"
            return Var(order[t.name])
        if isinstance(t, Const):
            return t
        return Func(t.name, tuple(walk(x) for x in t.args))

    for lit in c.sorted_literals():
        out.append((lit.atom.pred, lit.neg, tuple(walk(x) for x in lit.atom.args)))
    return tuple(out)
