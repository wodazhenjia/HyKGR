"""冒烟测试：验证 DSL 解析 → CNF 转换 → 归结证明 的主链路可用。

用经典的"苏格拉底三段论"作为最小可验证样例：
    前提1: ∀?x. (Man(?x) → Mortal(?x))
    前提2: Man(socrates)
    结论:  Mortal(socrates)

反证法应能在很少的步数内推出空子句。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.fol.cnf import cnf_steps, to_cnf
from src.fol.parser import parse_formula
from src.fol.resolution import Prover, ProverOptions, negate_goal
from src.fol.terms import Atom, Clause, Const, Literal
from src.fol.unification import canonical_key, unify_atoms
from src.fol.terms import Var, Func


def test_parser_basic():
    f = parse_formula("∀?x. (Man(?x) → Mortal(?x))")
    print("parse:", f)
    assert "Man" in str(f)


def test_unification():
    a = Atom("Reachable", (Var("x"), Const("db_01")))
    b = Atom("Reachable", (Const("ws_01"), Var("y")))
    s = unify_atoms(a, b)
    print("unify:", s)
    assert s == {"x": Const("ws_01"), "y": Const("db_01")}

    # occurs check
    a2 = Atom("P", (Var("x"),))
    b2 = Atom("P", (Func("f", (Var("x"),)),))
    assert unify_atoms(a2, b2) is None


def test_cnf_pipeline():
    f = parse_formula("∀?x. (Man(?x) → Mortal(?x))")
    steps = cnf_steps(f)
    for name, text in steps:
        print(f"  {name}: {text}")
    clauses = to_cnf(f)
    assert len(clauses) == 1, clauses
    print("  CNF:", clauses[0])


def test_socrates():
    p1 = parse_formula("∀?x. (Man(?x) → Mortal(?x))")
    p2 = parse_formula("Man(socrates)")
    goal = parse_formula("Mortal(socrates)")

    kb = to_cnf(p1) + to_cnf(p2)
    neg = negate_goal(Clause(frozenset([Literal(Atom("Mortal", (Const("socrates"),)), False)])))

    prover = Prover(ProverOptions(use_index=True, use_subsumption=True))
    res = prover.prove(kb, neg)
    print("socrates summary:", res.summary())
    assert res.proved, "三段论应当可证"
    for cid in res.proof_cids:
        print("   ", res.records[cid].describe())


def test_recursive_reachable():
    """传递闭包规则：可达性的传递推理。"""
    rules = [
        "∀?x.∀?y.∀?z. (Reachable(?x, ?y) ∧ Reachable(?y, ?z) → Reachable(?x, ?z))",
        "Reachable(a, b)",
        "Reachable(b, c)",
        "Reachable(c, d)",
    ]
    kb = []
    for r in rules:
        kb.extend(to_cnf(parse_formula(r)))

    goal_atom = Atom("Reachable", (Const("a"), Const("d")))
    neg = negate_goal(Clause(frozenset([Literal(goal_atom, False)])))
    prover = Prover(ProverOptions(use_index=True, use_subsumption=True, max_given=2000))
    res = prover.prove(kb, neg)
    print("reachable summary:", res.summary())
    assert res.proved, "a→d 应当可达"


if __name__ == "__main__":
    for fn in [test_parser_basic, test_unification, test_cnf_pipeline, test_socrates, test_recursive_reachable]:
        print(f"\n=== {fn.__name__} ===")
        fn()
    print("\nALL SMOKE TESTS PASSED")
