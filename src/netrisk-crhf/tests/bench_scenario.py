"""Campus-Net 推理基准：验证归结引擎在真实场景知识库上的正确性与效率。

E1 实验执行体，同时充当引擎端到端回归测试。

运行：
    python tests/bench_scenario.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.fol.resolution import Prover, ProverOptions, negate_goal
from src.optimize.slicing import prove_sliced, slice_stats
from src.scenario.kb import KnowledgeBase, build_kb, build_queries
from src.scenario.topology import build_campus_net


def run_queries(kb: KnowledgeBase, level: int, budget: float = 30.0, slicing: bool = True, verbose: bool = True):
    net = kb.net
    qs = build_queries(net)
    rows = []
    for q in qs:
        goal_preds = [lit.pred for lit in q.goal]
        opt = ProverOptions.level(level, goal_preds=goal_preds, time_budget_s=budget)
        t0 = time.perf_counter()
        r, n_clauses = prove_sliced(kb.clauses, q.clause(), opt, use_slicing=slicing)
        dt = time.perf_counter() - t0
        ok = r.proved == q.expect
        rows.append((q, r, dt, ok))
        if verbose:
            print(
                f"  {q.qid} {q.name:<20} expect={str(q.expect):<5} got={str(r.proved):<5} "
                f"{'OK' if ok else 'FAIL'} given={r.given:<5} gen={r.generated:<6} "
                f"kb={n_clauses:<4} {dt:7.3f}s t/o={r.timeout}"
            )
    return rows


def main() -> int:
    net = build_campus_net()
    print("=== 场景统计 ===")
    for k, v in net.stats().items():
        print(f"  {k}: {v}")

    kb = build_kb(net, materialize_closure=True)
    print("\n=== 知识库统计（闭包物化） ===")
    for k, v in kb.stats().items():
        print(f"  {k}: {v}")

    print("\n=== 切面精简效果（按查询） ===")
    for q in build_queries(net):
        gp = [lit.pred for lit in q.goal]
        st = slice_stats(kb.clauses, gp)
        print(f"  {q.qid}: {st['before']} -> {st['after']} 子句, 相关谓词 {st['n_preds']} 个")

    print("\n=== 闭包物化 KB + L4 + 切面：六查询 ===")
    rows = run_queries(kb, level=4, slicing=True)
    bad = [q.qid for q, _, _, ok in rows if not ok]
    if bad:
        print(f"\n!! 断言失败: {bad}")
        return 1

    print("\n=== 对照：不用切面（L4） ===")
    run_queries(kb, level=4, budget=25.0, slicing=False)

    return 0


if __name__ == "__main__":
    sys.exit(main())
