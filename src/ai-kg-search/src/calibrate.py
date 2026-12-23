# -*- coding: utf-8 -*-
"""标定：不同搜索预算下各方法的准确率/扩展数，用于确定报告中的主实验预算。"""
from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config as C
import run as R
import search as S


def main() -> None:
    g, emb, parts = R.load_all()
    test = parts["test"]
    ctxs = [R.Context(g, q, emb, None) for q in test]
    w_hand = R.W_HAND
    print(f"test={len(ctxs)}")
    for budget in (40, 80, 120, 250, 600, 3000):
        for meth, w, flags in (("bfs", w_hand, (False, False, False)),
                               ("astar_hand", w_hand, (False, False, False)),
                               ("astar_full", w_hand, (True, True, True))):
            use_llm, use_cls, use_rules = flags
            llm = R.SimulatedLLM(p_halluc=0.0, seed=101) if use_llm else None
            rules = R.RuleEngine(enabled=use_rules)
            searcher = S.Searcher(g, w, llm=llm, cls=None, rules=rules,
                                  use_llm=use_llm, use_cls=False, use_rules=use_rules)
            acc, ext, hit = 0, 0.0, 0
            for ctx in ctxs:
                if meth == "bfs":
                    r = S.run_bfs(ctx, searcher, budget=budget)
                else:
                    r = S.run_astar(ctx, searcher, budget=budget)
                ok = r["answer"] is not None and r["answer"] in ctx.answer_set
                acc += 1 if ok else 0
                ext += r["expansions"]
                hit += 1 if r.get("budget_hit") else 0
            n = len(ctxs)
            print(f"  budget={budget:5d} {meth:12s} acc={acc/n:.3f} "
                  f"ext={ext/n:7.1f} timeout={hit/n:.2f}")


if __name__ == "__main__":
    main()
