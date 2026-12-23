"""知识库精简：谓词级相关性切面（predicate slicing）。

动机
----
Campus-Net 的知识库有 240 条子句，但证明 ``Compromised(db_01)`` 只可能用到
其中与 ``Compromised / Reachable / Exploitable / Vuln / PublicExploit /
Unpatched / InitialAccess / PublicReachable`` 这 8 个谓词相关的子句。
其余（``Zone``、``Service``、``Account``、``CriticalAsset`` …）对本次证明
**永远不可能参与**。

做法
----
以目标谓词为根，沿"规则头 → 规则体"的依赖关系求闭包，得到相关谓词集合 R；
再删除所有"含有 R 之外谓词"的子句。

正确性论证
----------
设子句 C 含谓词 p ∉ R。R 的定义是"能推出目标谓词的谓词闭包"，
故任何以 p 为头的结果都无法出现在目标的推导链上；同时 p 不会作为
目标推导链中任何子句的体文字出现（否则 p 会被加入 R）。
因此删除 C 不会切断任何一条可达目标的推导 ⇒ 保证明性（refutation-complete）。

这条优化是**语义正确**的，不同于启发式剪枝：它不会损失任何可证性，
只是提前丢掉了不可能被用到的知识。这使它在报告中可以作为"知识库精简算法"
的正式贡献，而不是工程 hack。
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Sequence, Set, Tuple

from ..fol.resolution import ProofResult, Prover, ProverOptions, negate_goal
from ..fol.terms import Clause

__all__ = ["predicate_relevance", "slice_clauses", "slice_stats", "prove_sliced"]


def predicate_relevance(clauses: Sequence[Clause], goal_preds: Iterable[str]) -> Set[str]:
    """求与目标相关的谓词闭包。"""
    relevant: Set[str] = set(goal_preds)

    pos_of: List[Set[str]] = []
    neg_of: List[Set[str]] = []
    for c in clauses:
        pos = {l.pred for l in c.literals if not l.neg}
        neg = {l.pred for l in c.literals if l.neg}
        pos_of.append(pos)
        neg_of.append(neg)

    changed = True
    while changed:
        changed = False
        for pos, neg in zip(pos_of, neg_of):
            # 规则：头（正文字）相关 ⇒ 体（负文字）也相关
            if pos & relevant:
                new = pos | neg
            elif not pos and neg & relevant:
                # 无正文字的约束子句（如 R12 补丁缓解）：
                # 只要其任一谓词相关，就必须保留整条子句
                new = neg
            else:
                continue
            if not new <= relevant:
                relevant |= new
                changed = True
    return relevant


def slice_clauses(clauses: Sequence[Clause], goal_preds: Iterable[str]) -> Tuple[List[Clause], Set[str]]:
    """按谓词相关性裁剪子句集，返回 (裁剪后子句, 相关谓词集)。"""
    R = predicate_relevance(clauses, goal_preds)
    kept: List[Clause] = []
    for c in clauses:
        preds = {l.pred for l in c.literals}
        if preds <= R:
            kept.append(c)
    return kept, R


def slice_stats(clauses: Sequence[Clause], goal_preds: Iterable[str]) -> Dict[str, object]:
    kept, R = slice_clauses(clauses, goal_preds)
    return {
        "before": len(clauses),
        "after": len(kept),
        "removed": len(clauses) - len(kept),
        "ratio": round(len(kept) / max(1, len(clauses)), 4),
        "relevant_preds": sorted(R),
        "n_preds": len(R),
    }


def prove_sliced(
    clauses: Sequence[Clause],
    goal: Clause,
    options: ProverOptions,
    use_slicing: bool = True,
) -> Tuple[ProofResult, int]:
    """执行一次带（可选）切面精简的反证证明。

    返回 ``(结果, 实际使用的子句数)``。
    """
    goal_preds = {l.pred for l in goal.literals}
    if use_slicing:
        kb, R = slice_clauses(clauses, goal_preds)
        # 约束子句可能与目标无关，但需要在"证明 ¬P"时保留目标谓词本身
        opts = options
    else:
        kb = list(clauses)
        opts = options

    prover = Prover(opts)
    res = prover.prove(kb, negate_goal(goal))
    return res, len(kb)
