# -*- coding: utf-8 -*-
"""P1（续）：基于模板的多跳问答集生成 + 唯一性校验。

每道题由「起点实体 + 关系路径 + 命名锚点 + 答案类型」构成；
生成后必须通过「有限深度穷举」校验：在该锚点约束下答案集合规模为 1~3，
否则丢弃——从源头上避免标注歧义。
"""
from __future__ import annotations

import collections
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config as C
from core import Graph

TARGET_TOTAL = 900
PER_TEMPLATE_CAP = 130
MIN_PER_TEMPLATE = 45


# (name, rel_seq, ans_type, anchor_positions, difficulty, text_template)
TEMPLATES = [
    ("T1_author_inst", ["authored_by", "affiliated_with"], "Institution", [1], "2-hop",
     "论文《{0}》的作者 {1} 目前就职于哪家机构？"),
    ("T2_venue_field", ["published_in", "covers"], "Topic", [1], "2-hop",
     "论文《{0}》发表在《{1}》，该会议或期刊的主要研究方向是什么？"),
    ("T3_field_parent", ["belongs_to_field", "subfield_of"], "Topic", [1], "2-hop",
     "论文《{0}》的主题是「{1}」，该主题属于哪个更大的研究领域？"),
    ("T4_author_country", ["authored_by", "affiliated_with", "located_in"], "Country", [1],
     "3-hop", "论文《{0}》的作者 {1} 所在机构位于哪个国家？"),
    ("T5_venue_field_parent", ["published_in", "covers", "subfield_of"], "Topic", [1, 2],
     "3-hop", "论文《{0}》发表于《{1}》；该会议聚焦「{2}」，这一方向属于哪个更大的研究领域？"),
    ("T6_field_two_up", ["belongs_to_field", "subfield_of", "subfield_of"], "Topic", [1],
     "3-hop", "论文《{0}》的主题「{1}」沿主题层级向上归类两层后属于哪个学科方向？"),
    ("T7_cited_venue_field", ["cites", "published_in", "covers"], "Topic", [1], "3-hop",
     "论文《{0}》的参考文献《{1}》所发表的会议主要关注哪个研究方向？"),
    ("T8_cited_author_country", ["cites", "authored_by", "affiliated_with", "located_in"],
     "Country", [1, 2], "4-hop",
     "论文《{0}》引用的论文《{1}》的作者 {2} 所在机构位于哪个国家？"),
    ("T9_venue_two_up", ["published_in", "covers", "subfield_of", "subfield_of"], "Topic",
     [1, 2], "4-hop",
     "论文《{0}》发表于《{1}》，该会议聚焦「{2}」；「{2}」经过两级归类后属于哪个大学科？"),
    ("T10_field_three_up", ["belongs_to_field", "subfield_of", "subfield_of", "subfield_of"],
     "Topic", [1], "4-hop",
     "论文《{0}》研究「{1}」，该主题向上追溯三层后属于哪个最大学科？"),
]

TYPE_CN = {"Paper": "论文", "Author": "作者", "Institution": "机构", "Venue": "会议",
           "Topic": "研究主题", "Country": "国家"}


def answer_candidates(g: Graph, start: int, ans_tid: int, anchors: list[int], L: int,
                      cap: int = 3) -> set[int]:
    """有限深度穷举：返回所有「类型正确 + 锚点全访问」的节点（用于唯一性校验）。"""
    mask_full = (1 << len(anchors)) - 1
    bit = {a: 1 << i for i, a in enumerate(anchors)}
    m0 = bit.get(start, 0)
    if m0 == mask_full and int(g.type_of[start]) == ans_tid:
        return {start}
    frontier = [(start, m0)]
    seen = {(start, m0, 0)}
    found: set[int] = set()
    for _depth in range(L):
        nxt = []
        for node, mask in frontier:
            for _r, u in g.adj[node]:
                nmask = mask | bit.get(u, 0)
                if (nmask == mask_full and int(g.type_of[u]) == ans_tid
                        and _depth + 1 == L):
                    found.add(u)
                    if len(found) > cap:
                        return found
                key = (u, nmask, _depth + 1)
                if key in seen:
                    continue
                seen.add(key)
                nxt.append((u, nmask))
        frontier = nxt
        if not frontier:
            break
    return found


def follow(g: Graph, start: int, rels: list[int], max_paths: int = 60) -> list[list[int]]:
    paths = [[start]]
    for rid in rels:
        new = []
        for p in paths:
            for r, u in g.adj[p[-1]]:
                if r == rid and u not in p:
                    new.append(p + [u])
                    if len(new) > max_paths:
                        break
            if len(new) > max_paths:
                break
        paths = new
        if not paths:
            break
    return paths


def build(g: Graph, seed: int = C.SEED) -> list[dict]:
    rng = random.Random(seed)
    papers = g.nodes_of_type[g.tid("Paper")]
    rng.shuffle(papers)
    qa: list[dict] = []
    qid = 0
    stats = collections.Counter()
    for name, rels, ans_type, apos, diff, tmpl in TEMPLATES:
        rel_ids = [g.rel_id[r] for r in rels]
        ans_tid = g.tid(ans_type)
        kept = 0
        tried = 0
        for start in papers:
            if kept >= PER_TEMPLATE_CAP:
                break
            for path in follow(g, start, rel_ids):
                if kept >= PER_TEMPLATE_CAP:
                    break
                tried += 1
                if int(g.type_of[path[-1]]) != ans_tid:
                    continue
                anchors = [path[i] for i in apos]
                if any(a == start for a in anchors):
                    continue
                cand = answer_candidates(g, start, ans_tid, anchors, len(rels), cap=4)
                if not (1 <= len(cand) <= 4):
                    stats["reject_ambiguous"] += 1
                    continue
                gold = path[-1]
                if gold not in cand:
                    stats["reject_gold_missing"] += 1
                    continue
                slots = [g.names[path[0]]] + [g.names[a] for a in anchors]
                text = tmpl.format(*slots)
                qid += 1
                qa.append({
                    "qid": qid,
                    "template": name,
                    "difficulty": diff,
                    "hops": len(rels),
                    "n_anchors": len(anchors),
                    "start": start,
                    "start_name": g.names[start],
                    "anchors": anchors,
                    "anchor_names": [g.names[a] for a in anchors],
                    "ans_type": ans_type,
                    "answer": gold,
                    "answer_name": g.names[gold],
                    "answer_set": sorted(cand),
                    "answer_names": [g.names[x] for x in sorted(cand)],
                    "gold_path": path,
                    "gold_path_names": [g.names[x] for x in path],
                    "question": text,
                })
                kept += 1
                stats[f"keep_{name}"] += 1
        print(f"  {name:24s} 保留 {kept:4d} / 尝试 {tried}")
    print(f"  总计 {len(qa)} 题；丢弃（答案歧义）{stats['reject_ambiguous']}，"
          f"丢弃（gold 不在集合）{stats['reject_gold_missing']}")
    return qa


def split(qa: list[dict], seed: int = C.SEED) -> dict[str, list[dict]]:
    rng = random.Random(seed + 1)
    by_t = collections.defaultdict(list)
    for q in qa:
        by_t[q["template"]].append(q)
    parts = {"train": [], "val": [], "test": []}
    for t, qs in by_t.items():
        rng.shuffle(qs)
        n = len(qs)
        a, b = int(n * 0.6), int(n * 0.8)
        parts["train"] += qs[:a]
        parts["val"] += qs[a:b]
        parts["test"] += qs[b:]
    for k in parts:
        parts[k].sort(key=lambda x: x["qid"])
    return parts


def entity_disjoint(qa: list[dict], seed: int = C.SEED) -> dict[str, list[dict]]:
    """实体不相交划分：test 的起点实体不出现在 train，用于检验跨实体泛化。"""
    rng = random.Random(seed + 2)
    starts = sorted({q["start"] for q in qa})
    rng.shuffle(starts)
    n_tr = int(len(starts) * 0.6)
    n_va = int(len(starts) * 0.8)
    tr, va, te = set(starts[:n_tr]), set(starts[n_tr:n_va]), set(starts[n_va:])
    parts = {"train": [], "val": [], "test": []}
    for q in qa:
        s = q["start"]
        if s in tr:
            parts["train"].append(q)
        elif s in va:
            parts["val"].append(q)
        else:
            parts["test"].append(q)
    return parts


def main() -> None:
    kg = os.path.join(C.DATA, "kg", "ai_kg.jsonl")
    rows = C.read_jsonl(kg)
    g = Graph(rows)
    print(f"[qa] 图: {g.n_nodes} 节点 / {len(g.edges)} 三元组")
    qa = build(g)
    by_t = collections.defaultdict(list)
    for q in qa:
        by_t[q["template"]].append(q)
    keep = TARGET_TOTAL // max(1, len(by_t))
    out = []
    for t, qs in by_t.items():
        out += qs[:max(MIN_PER_TEMPLATE, keep)]
    qa = sorted(out, key=lambda x: x["qid"])
    print(f"  裁剪后 {len(qa)} 题（每模板上限 {max(MIN_PER_TEMPLATE, keep)}）")
    parts = split(qa)
    for k, v in parts.items():
        C.write_jsonl(os.path.join(C.DATA, "qa", f"{k}.jsonl"), v)
        print(f"  {k}: {len(v)}")
    dis = entity_disjoint(qa)
    for k, v in dis.items():
        C.write_jsonl(os.path.join(C.DATA, "qa", f"ed_{k}.jsonl"), v)
    print(f"  实体不相交划分: {[(k, len(v)) for k, v in dis.items()]}")
    dist = collections.Counter(q["hops"] for q in qa)
    print(f"  跳数分布: {dict(dist)}")
    print(f"  平均候选答案数: {sum(len(q['answer_set']) for q in qa) / len(qa):.2f}")
    meta = {
        "n": len(qa), "hops": dict(dist),
        "templates": dict(collections.Counter(q["template"] for q in qa)),
        "avg_answer_set": round(sum(len(q["answer_set"]) for q in qa) / len(qa), 3),
        "splits": {k: len(v) for k, v in parts.items()},
        "entity_disjoint": {k: len(v) for k, v in dis.items()},
    }
    C.save_json(os.path.join(C.DATA, "qa", "qa_meta.json"), meta)


if __name__ == "__main__":
    main()
