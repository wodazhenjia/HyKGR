"""一阶谓词逻辑的可读语法（DSL）解析器。

为什么要自己写解析器？
----------------------
知识库若以 Python 构造函数书写，报告里无法展示"逻辑公式"本身，读者也难以校对。
本解析器让知识库可以直接写成教材形态的一阶逻辑公式：

    ∀?x. ∀?y. ∀?z. (Reachable(?x, ?y) ∧ Reachable(?y, ?z) → Reachable(?x, ?z))

支持的运算符（ASCII 与 Unicode 两种写法均可）：

    ============ =====================================================
    否定          ¬  ~  !  not
    合取          ∧  &  &&  /\\  and
    析取          ∨  |  ||  \\/  or
    蕴含          →  ->  =>  implies        （右结合）
    等值          ↔  <-> <=> iff
    全称          ∀  all  forall
    存在          ∃  some  exists
    ============ =====================================================

变量必须以 ``?`` 前缀书写（如 ``?x``），常量直接写标识符（如 ``db_01``），
这样变量与常量在词法层即可区分，避免大小写约定带来的歧义。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from .formula import And, Bool, Exists, Forall, Formula, Iff, Implies, Not, Or, Pred
from .terms import Atom, Const, Func, Term, Var

__all__ = ["parse_formula", "ParseError", "tokenize"]


class ParseError(ValueError):
    """语法错误，附带位置与原文便于定位。"""


@dataclass(frozen=True)
class Token:
    kind: str  # VAR | IDENT | LPAREN | RPAREN | COMMA | DOT | NOT | AND | OR | IMPLIES | IFF | FORALL | EXISTS | EOF
    text: str
    pos: int


_KEYWORDS = {
    "not": "NOT",
    "and": "AND",
    "or": "OR",
    "implies": "IMPLIES",
    "iff": "IFF",
    "all": "FORALL",
    "forall": "FORALL",
    "some": "EXISTS",
    "exists": "EXISTS",
}

_SYMBOLS = [
    ("<=>", "IFF"),
    ("<->", "IFF"),
    ("↔", "IFF"),
    ("=>", "IMPLIES"),
    ("->", "IMPLIES"),
    ("→", "IMPLIES"),
    ("&&", "AND"),
    ("/\\", "AND"),
    ("∧", "AND"),
    ("&", "AND"),
    ("||", "OR"),
    ("\\/", "OR"),
    ("∨", "OR"),
    ("|", "OR"),
    ("¬", "NOT"),
    ("~", "NOT"),
    ("!", "NOT"),
    ("∀", "FORALL"),
    ("∃", "EXISTS"),
    ("(", "LPAREN"),
    (")", "RPAREN"),
    (",", "COMMA"),
    (".", "DOT"),
]

_VAR_RE = re.compile(r"\?[A-Za-z_][A-Za-z0-9_]*")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def tokenize(text: str) -> List[Token]:
    toks: List[Token] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in " \t\r\n":
            i += 1
            continue
        m = _VAR_RE.match(text, i)
        if m:
            toks.append(Token("VAR", m.group(0)[1:], i))
            i = m.end()
            continue
        m = _IDENT_RE.match(text, i)
        if m:
            word = m.group(0)
            kind = _KEYWORDS.get(word.lower(), "IDENT")
            toks.append(Token(kind, word, i))
            i = m.end()
            continue
        for sym, kind in _SYMBOLS:
            if text.startswith(sym, i):
                toks.append(Token(kind, sym, i))
                i += len(sym)
                break
        else:
            raise ParseError(f"无法识别的字符 {ch!r}（位置 {i}）\n原文: {text}")
    toks.append(Token("EOF", "", n))
    return toks


class _Parser:
    def __init__(self, tokens: List[Token], src: str) -> None:
        self.toks = tokens
        self.src = src
        self.i = 0

    # ---- 基础 ----
    def peek(self) -> Token:
        return self.toks[self.i]

    def take(self, kind: Optional[str] = None) -> Token:
        t = self.toks[self.i]
        if kind is not None and t.kind != kind:
            raise ParseError(
                f"期望 {kind}，实际得到 {t.kind}({t.text!r})，位置 {t.pos}\n原文: {self.src}"
            )
        self.i += 1
        return t

    def accept(self, kind: str) -> bool:
        if self.peek().kind == kind:
            self.i += 1
            return True
        return False

    # ---- 语法 ----
    def formula(self) -> Formula:
        return self.iff()

    def iff(self) -> Formula:
        left = self.impl()
        while self.accept("IFF"):
            right = self.impl()
            left = Iff(left, right)
        return left

    def impl(self) -> Formula:
        left = self.disj()
        if self.accept("IMPLIES"):
            right = self.impl()  # 右结合
            return Implies(left, right)
        return left

    def disj(self) -> Formula:
        args = [self.conj()]
        while self.accept("OR"):
            args.append(self.conj())
        return args[0] if len(args) == 1 else Or(*args)

    def conj(self) -> Formula:
        args = [self.unary()]
        while self.accept("AND"):
            args.append(self.unary())
        return args[0] if len(args) == 1 else And(*args)

    def unary(self) -> Formula:
        if self.accept("NOT"):
            return Not(self.unary())
        if self.peek().kind == "FORALL":
            self.take()
            v = self.take("VAR").text
            self.accept("DOT")
            return Forall(v, self.unary())
        if self.peek().kind == "EXISTS":
            self.take()
            v = self.take("VAR").text
            self.accept("DOT")
            return Exists(v, self.unary())
        return self.primary()

    def primary(self) -> Formula:
        if self.accept("LPAREN"):
            f = self.formula()
            self.take("RPAREN")
            return f
        name = self.take("IDENT").text
        if self.peek().kind == "LPAREN":
            args = self.arglist()
            return Pred(Atom(name, args))
        return Pred(Atom(name, ()))

    def arglist(self) -> Tuple[Term, ...]:
        self.take("LPAREN")
        args: List[Term] = []
        if self.peek().kind != "RPAREN":
            args.append(self.term())
            while self.accept("COMMA"):
                args.append(self.term())
        self.take("RPAREN")
        return tuple(args)

    def term(self) -> Term:
        t = self.peek()
        if t.kind == "VAR":
            self.take()
            return Var(t.text)
        if t.kind == "IDENT":
            self.take()
            if self.peek().kind == "LPAREN":
                return Func(t.text, self.arglist())
            return Const(t.text)
        raise ParseError(f"期望项（变量/常量/函数），实际得到 {t.kind}({t.text!r})，位置 {t.pos}\n原文: {self.src}")


def parse_formula(text: str) -> Formula:
    """解析一条公式。末尾允许有 ``.``。"""
    toks = tokenize(text)
    p = _Parser(toks, text)
    f = p.formula()
    p.accept("DOT")
    if p.peek().kind != "EOF":
        t = p.peek()
        raise ParseError(f"公式解析未完成，剩余 {t.kind}({t.text!r})，位置 {t.pos}\n原文: {text}")
    return f
