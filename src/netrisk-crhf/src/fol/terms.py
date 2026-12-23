"""一阶谓词逻辑的基础语法对象：项、原子、文字、子句。

设计约定
--------
* 变量用 ``Var`` 表示，语法层写作 ``?x``；常量用 ``Const``；复合项（Skolem 函数项）用 ``Func``。
* 所有对象均为不可变（``frozen dataclass``）且可哈希，便于做子句集合运算与子句索引。
* 文字的极性用 ``Literal.neg`` 表示，不参与项的递归。

这一层刻意不做任何"智能"处理，只负责语法表示与替换（substitution），
以便上层 CNF 转换与归结算法可以各自独立测试。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, Iterable, Iterator, List, Optional, Sequence, Tuple, Union

__all__ = [
    "Var",
    "Const",
    "Func",
    "Term",
    "Atom",
    "Literal",
    "Clause",
    "is_var",
    "is_const",
    "is_func",
    "vars_of",
    "apply",
    "rename_vars",
    "Substitution",
]

# 替换：变量名 -> 项
Substitution = Dict[str, "Term"]


# --------------------------------------------------------------------------------------
# 项
# --------------------------------------------------------------------------------------
@dataclass(frozen=True, order=True)
class Var:
    """逻辑变量。语法写作 ``?x``。"""

    name: str

    def __str__(self) -> str:  # pragma: no cover - 展示用
        return "?" + self.name


@dataclass(frozen=True, order=True)
class Const:
    """常量（个体）。例如主机名 ``db_01``、CVE 编号 ``CVE_2021_44228``。"""

    name: str

    def __str__(self) -> str:  # pragma: no cover - 展示用
        return self.name


@dataclass(frozen=True, order=True)
class Func:
    """复合项，主要用于 Skolem 化时产生的 Skolem 函数。"""

    name: str
    args: Tuple["Term", ...] = ()

    def __str__(self) -> str:  # pragma: no cover - 展示用
        if not self.args:
            return self.name
        return f"{self.name}({', '.join(str(a) for a in self.args)})"


Term = Union[Var, Const, Func]


def is_var(t: Term) -> bool:
    return isinstance(t, Var)


def is_const(t: Term) -> bool:
    return isinstance(t, Const)


def is_func(t: Term) -> bool:
    return isinstance(t, Func)


def vars_of(t: Term) -> FrozenSet[str]:
    """返回项中出现的全部变量名。"""
    if isinstance(t, Var):
        return frozenset((t.name,))
    if isinstance(t, Const):
        return frozenset()
    acc: set[str] = set()
    stack: List[Term] = [t]
    while stack:
        cur = stack.pop()
        if isinstance(cur, Var):
            acc.add(cur.name)
        elif isinstance(cur, Func):
            stack.extend(cur.args)
    return frozenset(acc)


def contains_var(t: Term, name: str) -> bool:
    """occurs check 用：项中是否含指定变量。"""
    if isinstance(t, Var):
        return t.name == name
    if isinstance(t, Const):
        return False
    return any(contains_var(a, name) for a in t.args)


# --------------------------------------------------------------------------------------
# 原子 / 文字
# --------------------------------------------------------------------------------------
@dataclass(frozen=True, order=True)
class Atom:
    """原子公式，例如 ``Reachable(db_01, ws_01)``。"""

    pred: str
    args: Tuple[Term, ...] = ()

    def __str__(self) -> str:  # pragma: no cover - 展示用
        if not self.args:
            return self.pred
        return f"{self.pred}({', '.join(str(a) for a in self.args)})"

    def vars_of(self) -> FrozenSet[str]:
        acc: set[str] = set()
        for a in self.args:
            acc |= vars_of(a)
        return frozenset(acc)


@dataclass(frozen=True, order=True)
class Literal:
    """文字 = 带极性的原子。``neg=True`` 表示否定。"""

    atom: Atom
    neg: bool = False

    def __str__(self) -> str:  # pragma: no cover - 展示用
        return ("¬" if self.neg else "") + str(self.atom)

    @property
    def pred(self) -> str:
        return self.atom.pred

    @property
    def args(self) -> Tuple[Term, ...]:
        return self.atom.args

    def negate(self) -> "Literal":
        return Literal(self.atom, not self.neg)

    def vars_of(self) -> FrozenSet[str]:
        return self.atom.vars_of()


def term_sort_key(t: Term) -> tuple:
    """项的稳定排序键（避免字符串化开销）。"""
    if isinstance(t, Var):
        return (0, t.name, ())
    if isinstance(t, Const):
        return (1, t.name, ())
    return (2, t.name, tuple(term_sort_key(a) for a in t.args))


def literal_sort_key(l: "Literal") -> tuple:
    """文字的稳定排序键。"""
    return (l.pred, l.neg, tuple(term_sort_key(a) for a in l.atom.args))


# --------------------------------------------------------------------------------------
# 子句
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Clause:
    """子句 = 文字的析取。用 ``frozenset`` 存储以自动去重（幕等律）。

    空子句（``literals`` 为空）表示矛盾，是归结反证的终点。
    """

    literals: FrozenSet[Literal] = field(default_factory=frozenset)
    # label 仅用于溯源展示（来自哪条规则），不参与逻辑等价性判断
    label: str = ""

    # ---- 构造辅助 ----------------------------------------------------------------
    @staticmethod
    def of(*lits: Literal, label: str = "") -> "Clause":
        return Clause(frozenset(lits), label)

    @staticmethod
    def from_atom(atom: Atom, neg: bool = False, label: str = "") -> "Clause":
        return Clause(frozenset((Literal(atom, neg),)), label)

    # ---- 基本属性 ----------------------------------------------------------------
    def __len__(self) -> int:
        return len(self.literals)

    def is_empty(self) -> bool:
        return not self.literals

    def is_unit(self) -> bool:
        return len(self.literals) == 1

    def is_tautology(self) -> bool:
        """子句中同时含有 P 与 ¬P。"""
        for lit in self.literals:
            if lit.negate() in self.literals:
                return True
        return False

    def vars_of(self) -> FrozenSet[str]:
        acc: set[str] = set()
        for lit in self.literals:
            acc |= lit.vars_of()
        return frozenset(acc)

    def sorted_literals(self) -> List[Literal]:
        """稳定排序，便于展示与复现实验输出。

        排序键刻意避开 ``str()``：字符串格式化在归结热路径上会被调用数十万次，
        改用纯结构比较（项的类型秩 + 符号名 + 递归参数）可显著提速。
        """
        return sorted(self.literals, key=literal_sort_key)

    def key(self) -> FrozenSet[Literal]:
        return self.literals

    def __str__(self) -> str:  # pragma: no cover - 展示用
        if not self.literals:
            return "□"
        return " ∨ ".join(str(l) for l in self.sorted_literals())

    def show(self, label: bool = False) -> str:  # pragma: no cover - 展示用
        body = str(self)
        return f"[{self.label}] {body}" if (label and self.label) else body


# --------------------------------------------------------------------------------------
# 替换
# --------------------------------------------------------------------------------------
def apply(t: Term, subst: Substitution) -> Term:
    """把替换作用到项上（递归实例化，解引用到不动点）。"""
    if isinstance(t, Var):
        seen: set[str] = set()
        cur: Term = t
        while isinstance(cur, Var) and cur.name in subst and cur.name not in seen:
            seen.add(cur.name)
            cur = subst[cur.name]
        return cur
    if isinstance(t, Const):
        return t
    if not subst:
        return t
    return Func(t.name, tuple(apply(a, subst) for a in t.args))


def apply_to_atom(a: Atom, subst: Substitution) -> Atom:
    if not subst:
        return a
    return Atom(a.pred, tuple(apply(x, subst) for x in a.args))


def apply_to_literal(l: Literal, subst: Substitution) -> Literal:
    if not subst:
        return l
    return Literal(apply_to_atom(l.atom, subst), l.neg)


def apply_to_clause(c: Clause, subst: Substitution) -> Clause:
    if not subst:
        return c
    return Clause(frozenset(apply_to_literal(l, subst) for l in c.literals), c.label)


def rename_vars(t: Term, mapping: Dict[str, str]) -> Term:
    if isinstance(t, Var):
        return Var(mapping.get(t.name, t.name))
    if isinstance(t, Const):
        return t
    return Func(t.name, tuple(rename_vars(a, mapping) for a in t.args))


def rename_clause(c: Clause, mapping: Dict[str, str]) -> Clause:
    """变量换名（标准化变量分离），避免不同子句间变量冲突。"""
    return Clause(
        frozenset(
            Literal(Atom(l.atom.pred, tuple(rename_vars(x, mapping) for x in l.atom.args)), l.neg)
            for l in c.literals
        ),
        c.label,
    )


def compose(s1: Substitution, s2: Substitution) -> Substitution:
    """替换复合：先作用 s2 再作用 s1（``s1 ∘ s2``）。"""
    out: Substitution = dict(s1)
    for k, v in s2.items():
        out[k] = apply(v, s1)
    return out


def fresh_vars(names: Iterable[str], tag: str) -> Dict[str, str]:
    """为一组变量生成带标签的新名字，用于变量标准化分离。"""
    return {n: f"{n}__{tag}" for n in names}
