# -*- coding: utf-8 -*-
"""P1：构建 AI 学术知识图谱。

数据来源：OpenAlex Works API（免费、无需 Key）。
构图策略：
  1. 以 5 个 AI 核心概念（机器学习/深度学习/NLP/计算机视觉/强化学习）分别按引用量召回论文；
  2. 人工校订 AI 主题本体（约 70 个节点，4 层），论文通过概念名匹配挂接到本体——保证主题层干净、层级真实；
  3. 派生关系：subfield_of（本体给定）、covers（会议主题多数派，统计派生）。

用法：python src/kgbuild.py
产出：data/kg/ai_kg.jsonl、data/kg/snapshot_meta.json
"""
from __future__ import annotations

import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config as C

API_WORKS = "https://api.openalex.org/works"
API_CONCEPTS = "https://api.openalex.org/concepts"
MAILTO = "ai-kg-hqa@example.com"

CONCEPT_QUERIES = ["machine learning", "deep learning", "natural language processing",
                   "computer vision", "reinforcement learning"]
PER_CONCEPT = 130

COUNTRY_CN = {
    "US": "美国", "CN": "中国", "GB": "英国", "DE": "德国", "CA": "加拿大", "FR": "法国",
    "CH": "瑞士", "JP": "日本", "IL": "以色列", "AU": "澳大利亚", "NL": "荷兰",
    "SG": "新加坡", "KR": "韩国", "SE": "瑞典", "IT": "意大利", "ES": "西班牙",
    "IN": "印度", "BR": "巴西", "TW": "中国台湾", "HK": "中国香港", "AT": "奥地利",
    "BE": "比利时", "DK": "丹麦", "FI": "芬兰", "NO": "挪威", "PL": "波兰",
    "RU": "俄罗斯", "TR": "土耳其", "IR": "伊朗", "SA": "沙特阿拉伯", "AE": "阿联酋",
    "IE": "爱尔兰", "NZ": "新西兰", "PT": "葡萄牙", "CZ": "捷克", "GR": "希腊",
    "HU": "匈牙利", "MX": "墨西哥", "ZA": "南非", "EG": "埃及", "TH": "泰国",
    "MY": "马来西亚", "ID": "印度尼西亚", "PK": "巴基斯坦", "UA": "乌克兰",
}

# 人工校订的 AI 主题本体（child, parent）；parent=None 为根
TAXONOMY = [
    ("computer science", None),
    ("artificial intelligence", "computer science"),
    ("machine learning", "artificial intelligence"),
    ("deep learning", "machine learning"),
    ("artificial neural network", "artificial intelligence"),
    ("convolutional neural network", "deep learning"),
    ("recurrent neural network", "deep learning"),
    ("transformer (deep learning)", "deep learning"),
    ("generative adversarial network", "deep learning"),
    ("autoencoder", "deep learning"),
    ("attention mechanism", "deep learning"),
    ("representation learning", "deep learning"),
    ("transfer learning", "machine learning"),
    ("self-supervised learning", "machine learning"),
    ("semi-supervised learning", "machine learning"),
    ("supervised learning", "machine learning"),
    ("unsupervised learning", "machine learning"),
    ("reinforcement learning", "machine learning"),
    ("deep reinforcement learning", "reinforcement learning"),
    ("q-learning", "reinforcement learning"),
    ("markov decision process", "reinforcement learning"),
    ("multi-agent system", "artificial intelligence"),
    ("classification (machine learning)", "supervised learning"),
    ("regression analysis", "supervised learning"),
    ("support vector machine", "supervised learning"),
    ("clustering", "unsupervised learning"),
    ("dimensionality reduction", "unsupervised learning"),
    ("word embedding", "unsupervised learning"),
    ("ensemble learning", "machine learning"),
    ("random forest", "ensemble learning"),
    ("gradient boosting", "ensemble learning"),
    ("boosting", "ensemble learning"),
    ("overfitting", "machine learning"),
    ("regularization (machine learning)", "machine learning"),
    ("feature selection", "machine learning"),
    ("federated learning", "machine learning"),
    ("natural language processing", "artificial intelligence"),
    ("machine translation", "natural language processing"),
    ("sentiment analysis", "natural language processing"),
    ("question answering", "natural language processing"),
    ("named entity recognition", "natural language processing"),
    ("language model", "natural language processing"),
    ("large language model", "language model"),
    ("text classification", "natural language processing"),
    ("information extraction", "natural language processing"),
    ("automatic summarization", "natural language processing"),
    ("computer vision", "artificial intelligence"),
    ("image classification", "computer vision"),
    ("object detection", "computer vision"),
    ("semantic segmentation", "computer vision"),
    ("image generation", "computer vision"),
    ("face recognition", "computer vision"),
    ("optical flow", "computer vision"),
    ("pose estimation", "computer vision"),
    ("knowledge representation", "artificial intelligence"),
    ("knowledge graph", "knowledge representation"),
    ("ontology", "knowledge representation"),
    ("link prediction", "knowledge representation"),
    ("reasoning", "artificial intelligence"),
    ("automated reasoning", "reasoning"),
    ("commonsense reasoning", "reasoning"),
    ("search algorithm", "artificial intelligence"),
    ("heuristic search", "search algorithm"),
    ("a* search algorithm", "search algorithm"),
    ("monte carlo tree search", "search algorithm"),
    ("evolutionary computation", "artificial intelligence"),
    ("genetic algorithm", "evolutionary computation"),
    ("genetic programming", "evolutionary computation"),
    ("particle swarm optimization", "evolutionary computation"),
    ("expert system", "artificial intelligence"),
    ("bayesian network", "artificial intelligence"),
    ("speech recognition", "artificial intelligence"),
    ("recommender system", "artificial intelligence"),
    ("adversarial machine learning", "machine learning"),
    ("explainable artificial intelligence", "artificial intelligence"),
    ("data mining", "artificial intelligence"),
    ("information retrieval", "computer science"),
    ("data science", "computer science"),
    ("statistics", "computer science"),
    ("bayesian inference", "statistics"),
    ("markov chain monte carlo", "statistics"),
    ("mathematical optimization", "computer science"),
]

# 概念名 -> 本体节点（别名表，覆盖 OpenAlex 的常见写法）
ALIASES = {
    "convolutional neural network": "convolutional neural network",
    "cnn": "convolutional neural network",
    "recurrent neural network": "recurrent neural network",
    "long short-term memory": "recurrent neural network",
    "transformer": "transformer (deep learning)",
    "generative adversarial network": "generative adversarial network",
    "generative adversarial networks": "generative adversarial network",
    "autoencoder": "autoencoder",
    "attention": "attention mechanism",
    "representation learning": "representation learning",
    "deep learning": "deep learning",
    "neural network": "artificial neural network",
    "artificial neural network": "artificial neural network",
    "perceptron": "artificial neural network",
    "backpropagation": "artificial neural network",
    "softmax function": "artificial neural network",
    "machine learning": "machine learning",
    "reinforcement learning": "reinforcement learning",
    "q-learning": "q-learning",
    "markov decision process": "markov decision process",
    "multi-agent system": "multi-agent system",
    "support vector machine": "support vector machine",
    "random forest": "random forest",
    "gradient boosting": "gradient boosting",
    "boosting": "boosting",
    "ensemble learning": "ensemble learning",
    "overfitting": "overfitting",
    "feature selection": "feature selection",
    "federated learning": "federated learning",
    "transfer learning": "transfer learning",
    "clustering": "clustering",
    "cluster analysis": "clustering",
    "dimensionality reduction": "dimensionality reduction",
    "word embedding": "word embedding",
    "natural language processing": "natural language processing",
    "machine translation": "machine translation",
    "sentiment analysis": "sentiment analysis",
    "question answering": "question answering",
    "named entity recognition": "named entity recognition",
    "language model": "language model",
    "large language model": "large language model",
    "text classification": "text classification",
    "information extraction": "information extraction",
    "automatic summarization": "automatic summarization",
    "computer vision": "computer vision",
    "image classification": "image classification",
    "object detection": "object detection",
    "semantic segmentation": "semantic segmentation",
    "image generation": "image generation",
    "face recognition": "face recognition",
    "optical flow": "optical flow",
    "pose estimation": "pose estimation",
    "knowledge graph": "knowledge graph",
    "knowledge representation": "knowledge representation",
    "ontology": "ontology",
    "link prediction": "link prediction",
    "reasoning": "reasoning",
    "automated reasoning": "automated reasoning",
    "commonsense reasoning": "commonsense reasoning",
    "heuristic search": "heuristic search",
    "a* search algorithm": "a* search algorithm",
    "monte carlo tree search": "monte carlo tree search",
    "genetic algorithm": "genetic algorithm",
    "genetic programming": "genetic programming",
    "particle swarm optimization": "particle swarm optimization",
    "evolutionary computation": "evolutionary computation",
    "expert system": "expert system",
    "bayesian network": "bayesian network",
    "speech recognition": "speech recognition",
    "recommender system": "recommender system",
    "information retrieval": "information retrieval",
    "data mining": "data mining",
    "data science": "data science",
    "statistics": "statistics",
    "bayesian inference": "bayesian inference",
    "markov chain monte carlo": "markov chain monte carlo",
    "mathematical optimization": "mathematical optimization",
    "artificial intelligence": "artificial intelligence",
}


def norm_concept(name: str) -> str:
    n = name.lower().strip()
    if n.endswith(")") and "(" in n:
        n = n[: n.rfind("(")].strip()
    return n


def concept_id_by_name(name: str) -> str | None:
    js = C.http_get_json(API_CONCEPTS, {"search": name, "per_page": 3, "mailto": MAILTO})
    best = None
    for r in js.get("results", []):
        if norm_concept(r.get("display_name", "")) == name:
            best = r["id"].split("/")[-1]
            break
    if best is None and js.get("results"):
        best = js["results"][0]["id"].split("/")[-1]
    return best


def fetch_works_by_concept(cid: str, per_page: int):
    params = {
        "filter": f"concepts.id:{cid},publication_year:2010-2025,cited_by_count:>120",
        "sort": "cited_by_count:desc",
        "per_page": per_page,
        "select": ("id,doi,title,publication_year,cited_by_count,authorships,"
                   "primary_location,concepts,referenced_works"),
        "mailto": MAILTO,
    }
    js = C.http_get_json(API_WORKS, params)
    return js.get("results", [])


def slim_work(w: dict):
    if not w.get("title") or not w.get("publication_year"):
        return None
    src = ((w.get("primary_location") or {}).get("source") or None)
    authors = []
    for a in w.get("authorships") or []:
        nm = (a.get("author") or {}).get("display_name")
        if not nm:
            continue
        insts = [{"id": i.get("id"), "name": i["display_name"], "cc": i.get("country_code")}
                 for i in (a.get("institutions") or []) if i.get("display_name")]
        authors.append({"id": (a.get("author") or {}).get("id"), "name": nm, "insts": insts})
    if not authors:
        return None
    concepts = [(c.get("display_name") or "") for c in (w.get("concepts") or [])]
    return {
        "id": w["id"], "doi": w.get("doi"),
        "title": " ".join(w["title"].split()),
        "year": w["publication_year"], "cites": w.get("cited_by_count", 0),
        "authors": authors,
        "venue": ({"id": src.get("id"), "name": src.get("display_name")} if src else None),
        "concepts": concepts,
        "refs": list(w.get("referenced_works") or []),
    }


def venue_name(raw: str) -> str:
    first = raw.split("/")[0].strip()
    if "arxiv" in first.lower():
        return "arXiv 预印本"
    return first


def main() -> None:
    C.seed_everything()
    papers_cache = os.path.join(C.CACHE, "papers_slim.json")
    offline = ("--offline" in sys.argv) or bool(os.environ.get("KG_OFFLINE"))
    if offline and os.path.exists(papers_cache):
        papers = C.load_json(papers_cache)
        print(f"[1-2/6] 离线模式：从缓存加载论文 {len(papers)} 篇")
    else:
        print("[1/6] 解析 AI 核心概念 ID ...")
        cids = {}
        for name in CONCEPT_QUERIES:
            cid = concept_id_by_name(name)
            cids[name] = cid
            print(f"    {name} -> {cid}")

        print("[2/6] 抓取论文 ...")
        raw = []
        for name, cid in cids.items():
            if not cid:
                continue
            try:
                got = fetch_works_by_concept(cid, PER_CONCEPT)
                print(f"    {name}: {len(got)}")
                raw.extend(got)
            except Exception as e:
                print(f"    [warn] {name} 抓取失败: {e}")
        slim = [s for s in (slim_work(w) for w in raw) if s]
        seen, papers = set(), []
        for p in slim:
            if p["id"] in seen:
                continue
            seen.add(p["id"])
            papers.append(p)
        papers.sort(key=lambda p: -p["cites"])
        papers = papers[:420]
        print(f"    去重后论文: {len(papers)}")
        C.save_json(papers_cache, papers)

    print("[3/6] 选择作者 / 机构 / 会议 ...")
    cnt = collections.Counter()
    first = set()
    for p in papers:
        for i, a in enumerate(p["authors"]):
            k = a["name"] + "|" + str(a["id"])
            cnt[k] += 1
            if i == 0:
                first.add(k)
    keep = {k for k in cnt if cnt[k] >= 2} | first
    authors = {}
    for p in papers:
        for a in p["authors"]:
            k = a["name"] + "|" + str(a["id"])
            if k not in keep:
                continue
            rec = authors.setdefault(k, {"id": a["id"], "name": a["name"],
                                         "inst": collections.Counter(), "papers": 0})
            rec["papers"] += 1
            for inst in a["insts"][:2]:
                rec["inst"][(inst["name"], inst.get("cc"))] += 1
    for p in papers:  # 每篇论文至少留一位作者
        if not any((a["name"] + "|" + str(a["id"])) in authors for a in p["authors"]):
            a = p["authors"][0]
            k = a["name"] + "|" + str(a["id"])
            authors[k] = {"id": a["id"], "name": a["name"], "inst": collections.Counter(),
                          "papers": 1}
            for inst in a["insts"][:1]:
                authors[k]["inst"][(inst["name"], inst.get("cc"))] += 1
    inst_cnt = collections.Counter()
    for rec in authors.values():
        for (nm, cc), _ in rec["inst"].items():
            inst_cnt[(nm, cc)] += 1
    institutions = {k: v for k, v in inst_cnt.items() if v >= 2}
    vcnt = collections.Counter()
    for p in papers:
        if p["venue"] and p["venue"]["name"]:
            vcnt[(p["venue"]["id"], venue_name(p["venue"]["name"]))] += 1
    venues = {k: v for k, v in vcnt.items() if v >= 3}
    print(f"    作者 {len(authors)} / 机构 {len(institutions)} / 会议 {len(venues)}")

    print("[4/6] 生成节点 ...")
    nodes, edges = [], []

    def add_node(name, ntype, **meta):
        nodes.append({"id": len(nodes), "name": name, "type": ntype, "meta": meta})
        return len(nodes) - 1

    def add_edge(s, r, t):
        edges.append({"s": s, "r": r, "t": t})

    paper_id = {p["id"]: add_node(p["title"], "Paper", year=p["year"], cites=p["cites"],
                                  doi=p.get("doi")) for p in papers}
    author_id = {k: add_node(r["name"], "Author", papers=r["papers"])
                 for k, r in authors.items() if r["papers"]}
    inst_id = {k: add_node(k[0], "Institution", cc=k[1]) for k in institutions}
    venue_id = {k[0]: add_node(k[1], "Venue", n=venues[k]) for k in venues if k[0]}

    depth, topic_id = {}, {}
    for name, par in TAXONOMY:
        d = 0 if par is None else depth[par] + 1
        depth[name] = d
        topic_id[name] = add_node(name, "Topic", level=d, parent=par)
    for name, par in TAXONOMY:
        if par:
            add_edge(topic_id[name], "subfield_of", topic_id[par])

    country_id = {}
    for (nm, cc) in institutions:
        if cc and cc not in country_id:
            country_id[cc] = add_node(COUNTRY_CN.get(cc, cc), "Country", code=cc)
    for (nm, cc), _ in institutions.items():
        if cc in country_id:
            add_edge(inst_id[(nm, cc)], "located_in", country_id[cc])

    print("[5/6] 生成三元组 ...")
    topic_of_paper = {}
    for p in papers:
        pid = paper_id[p["id"]]
        for a in p["authors"]:
            k = a["name"] + "|" + str(a["id"])
            if k not in author_id:
                continue
            aid = author_id[k]
            add_edge(pid, "authored_by", aid)
        if p["venue"] and p["venue"]["id"] in venue_id:
            add_edge(pid, "published_in", venue_id[p["venue"]["id"]])
        matched = []
        for cname in p["concepts"]:
            t = ALIASES.get(norm_concept(cname))
            if t and t not in matched:
                matched.append(t)
            if len(matched) >= 3:
                break
        if not matched:
            matched = ["artificial intelligence"]
        topic_of_paper[p["id"]] = matched
        for t in matched:
            add_edge(pid, "belongs_to_field", topic_id[t])
        for r in p["refs"]:
            if r in paper_id:
                add_edge(pid, "cites", paper_id[r])
    # 作者 -> 机构（取出现最多的 2 个）
    for k, rec in authors.items():
        if k not in author_id:
            continue
        for (nm, cc), _ in rec["inst"].most_common(2):
            if (nm, cc) in inst_id:
                add_edge(author_id[k], "affiliated_with", inst_id[(nm, cc)])

    # 会议 -> 主题（论文主题多数派，统计派生）
    vc = collections.defaultdict(collections.Counter)
    for p in papers:
        if not p["venue"] or p["venue"]["id"] not in venue_id:
            continue
        for t in topic_of_paper[p["id"]]:
            vc[p["venue"]["id"]][t] += 1
    covers = 0
    for vid, c in vc.items():
        total = sum(c.values())
        for topic, n in c.most_common(2):  # 一个会议最多覆盖 2 个主要方向
            if total >= 3 and n / total >= 0.2:
                add_edge(venue_id[vid], "covers", topic_id[topic])
                covers += 1

    rel_cnt = collections.Counter(e["r"] for e in edges)
    type_cnt = collections.Counter(n["type"] for n in nodes)
    used = {e["s"] for e in edges} | {e["t"] for e in edges}
    out_deg = collections.Counter(e["s"] for e in edges)
    homonym = collections.Counter(n["name"] for n in nodes if n["type"] == "Author")
    meta = {
        "created_at": C.now(),
        "source": "OpenAlex Works API; concepts: " + ", ".join(CONCEPT_QUERIES),
        "n_nodes": len(nodes), "n_edges": len(edges),
        "node_types": dict(type_cnt), "relations": dict(rel_cnt),
        "isolated_nodes": len(nodes) - len(used),
        "avg_out_degree": round(len(edges) / max(1, len(nodes)), 3),
        "max_out_degree": max(out_deg.values()) if out_deg else 0,
        "avg_paper_out_degree": round(
            sum(out_deg[paper_id[p["id"]]] for p in papers) / len(papers), 2),
        "homonym_author_names": sum(1 for v in homonym.values() if v >= 2),
        "taxonomy_nodes": len(TAXONOMY),
        "taxonomy_depth": max(depth.values()),
        "derived_relations": ["subfield_of（人工校订本体）", "covers（会议主题多数派统计派生）"],
    }
    print(f"    节点 {meta['n_nodes']} / 三元组 {meta['n_edges']} / 孤立 {meta['isolated_nodes']}"
          f" / 平均出度 {meta['avg_out_degree']} / 论文平均出度 {meta['avg_paper_out_degree']}"
          f" / 最大出度 {meta['max_out_degree']}")
    for k, v in sorted(rel_cnt.items(), key=lambda x: -x[1]):
        print(f"      {k:18s} {v}")

    kg_dir = os.path.join(C.DATA, "kg")
    os.makedirs(kg_dir, exist_ok=True)
    C.write_jsonl(os.path.join(kg_dir, "ai_kg.jsonl"),
                  [{"kind": "node", **n} for n in nodes] + [{"kind": "edge", **e} for e in edges])
    C.save_json(os.path.join(kg_dir, "snapshot_meta.json"), meta)
    print("[6/6] 完成 -> data/kg/ai_kg.jsonl")


if __name__ == "__main__":
    main()
