"""一阶谓词逻辑公式层：抽象语法树（AST）。

为什么要单独有这一层？
----------------------
知识库如果直接以"子句数组"的形态手写，虽然安全，但报告里无法展示
**"公式 → 前束范式 → Skolem 化 → 子句集"** 这一完整的推导链条，
而这正是课程要求的"完整公式推导"。因此这里保留完整的公式层：

    文本(DSL) --parser--> Formula --cnf--> List[Clause] --resolution--> 证明

公式对象与 :mod:`src.fol.terms` 的项/文字对象严格分离：
前者是"人写的知识"，后者是"机器推理的数据结构"。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet, Iterable, List, Sequence, Tuple, Union

from .terms import Atom, Const, Func, Literal, Term, Var, vars_of

__all__ = [
    "Formula",
    "Pred",
    "Not",
    "And",
    "Or",
    "Implies",
    "Iff",
    "Forall",
    "Exists",
    "Bool",
    "free_vars",
    "universal_closure",
]


class Formula:
    """公式基类。"""

    __slots__ = ()

    def __str__(self) -> str:  # pragma: no cover - 展示用
        raise NotImplementedError


@dataclass(frozen=True)
class Bool(Formula):
    """真值常量。"""

    value: bool

    def __str__(self) -> str:  # pragma: no cover
        return "⊤" if self.value else "⊥"


@dataclass(frozen=True)
class Pred(Formula):
    """原子公式。"""

    atom: Atom

    def __str__(self) -> str:  # pragma: no cover
        return str(self.atom)


@dataclass(frozen=True)
class Not(Formula):
    """否定。"""

    f: Formula

    def __str__(self) -> str:  # pragma: no cover
        return f"¬{_wrap(self.f, 5)}"


@dataclass(frozen=True)
class And(Formula):
    """合取（n 元）。"""

    args: Tuple[Formula, ...]

    def __init__(self, *args: Formula) -> None:
        object.__setattr__(self, "args", tuple(args))

    def __str__(self) -> str:  # pragma: no cover
        return " ∧ ".join(_wrap(a, 3) for a in self.args) if self.args else "⊤"


@dataclass(frozen=True)
class Or(Formula):
    """析取（n 元）。"""

    args: Tuple[Formula, ...]

    def __init__(self, *args: Formula) -> None:
        object.__setattr__(self, "args", tuple(args))

    def __str__(self) -> str:  # pragma: no cover
        return " ∨ ".join(_wrap(a, 2) for a in self.args) if self.args else "⊥"


@dataclass(frozen=True)
class Implies(Formula):
    """蕴含 ``→``。"""

    left: Formula
    right: Formula

    def __str__(self) -> str:  # pragma: no cover
        return f"{_wrap(self.left, 2)} → {_wrap(self.right, 1)}"


@dataclass(frozen=True)
class Iff(Formula):
    """双向蕴含 ``↔``。"""

    left: Formula
    right: Formula

    def __str__(self) -> str:  # pragma: no cover
        return f"{_wrap(self.left, 2)} ↔ {_wrap(self.right, 1)}"


@dataclass(frozen=True)
class Forall(Formula):
    """全称量词。嵌套形式表示多个变量。"""

    var: str
    f: Formula

    def __str__(self) -> str:  # pragma: no cover
        return f"∀?{self.var}. {self.f}"


@dataclass(frozen=True)
class Exists(Formula):
    """存在量词。"""

    var: str
    f: Formula

    def __str__(self) -> str:  # pragma: no cover
        return f"∃?{self.var}. {self.f}"


# 运算符优先级，仅用于让 __str__ 输出可读的括号
_PREC = {"Iff": 1, "Implies": 2, "Or": 3, "And": 4, "Not": 5}


def _wrap(f: Formula, prec: int) -> str:  # pragma: no cover - 展示用
    name = type(f).__name__
    p = _PREC.get(name, 9)
    s = str(f)
    return f"({s})" if p < prec else s


# --------------------------------------------------------------------------------------
# 自由变量
# --------------------------------------------------------------------------------------
def free_vars(f: Formula, bound: FrozenSet[str] = frozenset()) -> FrozenSet[str]:
    """返回公式中未被量词约束的变量名集合。"""
    if isinstance(f, Bool):
        return frozenset()
    if isinstance(f, Pred):
        return f.atom.vars_of() - bound
    if isinstance(f, Not):
        return free_vars(f.f, bound)
    if isinstance(f, (And, Or)):
        acc: set[str] = set()
        for a in f.args:
            acc |= free_vars(a, bound)
        return frozenset(acc)
    if isinstance(f, (Implies, Iff)):
        return free_vars(f.left, bound) | free_vars(f.right, bound)
    if isinstance(f, Forall):
        return free_vars(f.f, bound | {f.var})
    if isinstance(f, Exists):
        return free_vars(f.f, bound | {f.var})
    raise TypeError(f"未知公式类型: {type(f)}")


def universal_closure(f: Formula) -> Formula:
    """全称闭包：把自由变量按名字排序后逐层套 ``∀``。

    知识库中的规则通常省略量词（逻辑程序风格的惯例），
    进入 CNF 前统一做全称闭包，使"自由变量 = 全称量化"的约定显式化。
    """
    for v in sorted(free_vars(f)):
        f = Forall(v, f)
    return f
