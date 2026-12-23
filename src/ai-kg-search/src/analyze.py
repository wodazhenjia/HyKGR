# -*- coding: utf-8 -*-
"""失败案例分析：从 raw_test.jsonl 中抽取错例，按失败类型归类统计。

用法：python src/analyze.py
产出：results/tables/failures.json、results/logs/failures.md
"""
from __future__ import annotations

import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config as C
from core import Graph


def main() -> None:
    rows = C.read_jsonl(os.path.join(C.RES, "logs", "raw_test.jsonl"))
    g = Graph(C.read_jsonl(os.path.join(C.DATA, "kg", "ai_kg.jsonl")))
    qa = {q["qid"]: q for q in C.read_jsonl(os.path.join(C.DATA, "qa", "test.jsonl"))}

    out = collections.defaultdict(list)
    stats = collections.Counter()
    for r in rows:
        if r["correct"]:
            continue
        q = qa[r["qid"]]
        kind = None
        if r["budget_hit"]:
            kind = "F1_预算耗尽"
        elif r["answer"] is None:
            kind = "F2_前沿枯竭"
        elif r["steps"] != q["hops"]:
            kind = "F3_步数偏离"
        else:
            kind = "F4_答案选错"
        stats[f"{r['method']}|{kind}"] += 1
        stats[kind] += 1
        stats[f"tmpl|{r['method']}|{q['template']}"] += 1
        if len(out[kind]) < 6:
            out[kind].append({
                "method": r["method"], "qid": r["qid"], "question": q["question"],
                "gold": q["answer_name"], "pred": (g.names[r["answer"]]
                                                   if r["answer"] is not None else None),
                "expansions": r["expansions"], "steps": r["steps"],
                "gold_path": q["gold_path_names"], "hops": q["hops"],
                "template": q["template"], "budget_hit": r["budget_hit"],
            })

    per_method = collections.Counter(r["method"] for r in rows)
    fails = collections.Counter(r["method"] for r in rows if not r["correct"])
    summary = {
        "total_runs": len(rows),
        "per_method_fail_rate": {m: {"runs": per_method[m], "fails": fails[m],
                                     "rate": round(fails[m] / per_method[m], 4)}
                                 for m in per_method},
        "by_type": dict(stats),
        "examples": dict(out),
    }
    C.save_json(os.path.join(C.RES, "tables", "failures.json"), summary)

    lines = ["# 失败案例汇编（自动生成）", ""]
    lines.append("## 各方法失败率")
    for m, v in sorted(summary["per_method_fail_rate"].items(), key=lambda x: -x[1]["rate"]):
        lines.append(f"- {m}: {v['fails']}/{v['runs']} = {v['rate']:.1%}")
    lines.append("")
    lines.append("## 失败类型计数")
    for k in ("F1_预算耗尽", "F2_前沿枯竭", "F3_步数偏离", "F4_答案选错"):
        lines.append(f"- {k}: {stats.get(k, 0)}")
    lines.append("")
    for kind, exs in out.items():
        lines.append(f"## {kind}")
        for e in exs[:4]:
            lines.append(f"- [{e['method']}] q{e['qid']}（{e['hops']} 跳 / {e['template']}）")
            lines.append(f"  - 问题：{e['question']}")
            lines.append(f"  - 标准答案：{e['gold']}；预测：{e['pred']}")
            lines.append(f"  - 扩展 {e['expansions']} 节点 / {e['steps']} 步；标准路径 {e['gold_path']}")
        lines.append("")
    with open(os.path.join(C.RES, "logs", "failures.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("失败率：")
    for m, v in sorted(summary["per_method_fail_rate"].items(), key=lambda x: -x[1]["rate"]):
        print(f"  {m:22s} {v['fails']:3d}/{v['runs']:3d} = {v['rate']:.1%}")
    print("类型计数:", dict(stats))


if __name__ == "__main__":
    main()
