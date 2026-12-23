# -*- coding: utf-8 -*-
"""核心层：知识图谱对象、类型距离、TransE 嵌入、启发式特征、LLM 辅助、分类器、专家规则。

设计要点
--------
* 只用 numpy，不依赖 networkx / sklearn；
* 所有“昂贵”的先验（到某类型节点的最短距离、锚点反向可达距离、节点嵌入）都预先算好并缓存，
  保证搜索内核每次扩展只做 O(1) 的算术，实验才能在 CPU 上跑得动。
"""
from __future__ import annotations

import math
import os
import random
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config as C

UNREACH = 99


# --------------------------------------------------------------------------- #
# 图
# --------------------------------------------------------------------------- #
class Graph:
    def __init__(self, rows):
        nodes = [r for r in rows if r["kind"] == "node"]
        edges = [r for r in rows if r["kind"] == "edge"]
        self.n_nodes = len(nodes)
        self.names = [n["name"] for n in nodes]
        self.meta = [n.get("meta", {}) for n in nodes]
        tnames = sorted({n["type"] for n in nodes})
        self.type_names = tnames
        self.type_id = {t: i for i, t in enumerate(tnames)}
        self.type_of = np.array([self.type_id[n["type"]] for n in nodes], dtype=np.int16)
        rnames = sorted({e["r"] for e in edges})
        self.rel_names = rnames
        self.rel_id = {r: i for i, r in enumerate(rnames)}
        self.rel_of = np.array([self.rel_id[e["r"]] for e in edges], dtype=np.int16)

        self.adj: list[list[tuple[int, int]]] = [[] for _ in range(self.n_nodes)]
        self.radj: list[list[tuple[int, int]]] = [[] for _ in range(self.n_nodes)]
        self.edges = []
        for e in edges:
            s, r, t = int(e["s"]), int(self.rel_id[e["r"]]), int(e["t"])
            self.adj[s].append((r, t))
            self.radj[t].append((r, s))
            self.edges.append((s, r, t))
        self.out_deg = np.array([len(a) for a in self.adj], dtype=np.int16)
        self.name2id = {}
        for i, n in enumerate(self.names):
            self.name2id.setdefault(n, i)
        self.nodes_of_type = {i: np.where(self.type_of == i)[0].tolist()
                              for i in range(len(tnames))}
        self._type_dist: dict[int, np.ndarray] = {}

    # -- 基础查询 -----------------------------------------------------------
    def tid(self, name: str) -> int:
        return self.type_id[name]

    def type_dist(self, tname: str, maxd: int = 4) -> np.ndarray:
        """每个节点到「任意一个该类型节点」的最短有向距离（沿 radj 反向 BFS）。"""
        ti = self.tid(tname)
        if ti in self._type_dist:
            return self._type_dist[ti]
        d = np.full(self.n_nodes, UNREACH, dtype=np.int16)
        frontier = list(self.nodes_of_type[ti])
        for v in frontier:
            d[v] = 0
        for k in range(maxd):
            nxt = []
            for v in frontier:
                for _r, u in self.radj[v]:
                    if d[u] == UNREACH:
                        d[u] = k + 1
                        nxt.append(u)
            frontier = nxt
            if not frontier:
                break
        self._type_dist[ti] = d
        return d

    def reverse_dist(self, target: int, maxd: int) -> dict[int, int]:
        """从 target 反向 BFS，得到「其余节点到 target 的最短距离」。"""
        d = {target: 0}
        frontier = [target]
        for k in range(maxd):
            nxt = []
            for v in frontier:
                for _r, u in self.radj[v]:
                    if u not in d:
                        d[u] = k + 1
                        nxt.append(u)
            frontier = nxt
            if not frontier:
                break
        return d


# --------------------------------------------------------------------------- #
# TransE 嵌入（numpy 手写，用于 f4 语义相似特征）
# --------------------------------------------------------------------------- #
def train_transe(g: Graph, dim: int = 32, epochs: int = 45, margin: float = 1.0,
                 lr: float = 0.05, batch: int = 512, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n, nr = g.n_nodes, len(g.rel_names)
    E = rng.normal(0, 0.1, (n, dim)).astype(np.float64)
    R = rng.normal(0, 0.1, (nr, dim)).astype(np.float64)
    S = np.array([e[0] for e in g.edges], dtype=np.int64)
    Rl = np.array([e[1] for e in g.edges], dtype=np.int64)
    T = np.array([e[2] for e in g.edges], dtype=np.int64)
    for _ in range(epochs):
        perm = rng.permutation(len(S))
        for st in range(0, len(S), batch):
            idx = perm[st:st + batch]
            s, r, t = S[idx], Rl[idx], T[idx]
            neg = rng.integers(0, n, len(idx))
            es, er, et, en = E[s], R[r], E[t], E[neg]
            vp = es + er - et
            vn = es + er - en
            dp = np.linalg.norm(vp, axis=1) + 1e-9
            dn = np.linalg.norm(vn, axis=1) + 1e-9
            active = (margin + dp - dn) > 0
            if not active.any():
                continue
            gp = vp[active] / dp[active, None]
            gn = vn[active] / dn[active, None]
            np.add.at(E, s[active], -lr * (gp - gn))
            np.add.at(E, t[active], lr * gp)
            np.add.at(E, neg[active], -lr * gn)
            np.add.at(R, r[active], -lr * (gp - gn))
    E = E / (np.linalg.norm(E, axis=1, keepdims=True) + 1e-9)
    np.save(os.path.join(C.CACHE, "transe.npy"), E)
    return E


def load_or_train_transe(g: Graph) -> np.ndarray:
    p = os.path.join(C.CACHE, "transe.npy")
    if os.path.exists(p):
        E = np.load(p)
        if E.shape[0] == g.n_nodes:
            return E
    return train_transe(g)


# --------------------------------------------------------------------------- #
# 问题上下文 + 特征
# --------------------------------------------------------------------------- #
class Context:
    """一道题在搜索过程中的只读上下文（跨方法复用，避免重复计算）。"""

    def __init__(self, g: Graph, q: dict, emb: np.ndarray, cls=None):
        self.q = q
        self.qid = q["qid"]
        self.L = int(q["hops"])
        self.start = int(q["start"])
        self.ans_tid = g.tid(q["ans_type"])
        self.anchors = [int(a) for a in q["anchors"]]
        self.mask_full = (1 << len(self.anchors)) - 1
        self.bit = {a: 1 << i for i, a in enumerate(self.anchors)}
        self.answer_set = {int(x) for x in q["answer_set"]}
        self.dist_ans = g.type_dist(q["ans_type"], C.MAX_HOPS + 1)
        self.anchor_dist = [g.reverse_dist(a, C.MAX_HOPS) for a in self.anchors]
        vecs = [emb[self.start]] + [emb[a] for a in self.anchors]
        v = np.mean(vecs, axis=0)
        self.q_vec = v / (np.linalg.norm(v) + 1e-9)
        self.emb = emb
        self.g = g
        self._cls = cls
        self._f_cache: dict[int, np.ndarray] = {}

    # 分类器特征列：f1 类型, f2 锚点, f3 度, f4 语义, f7 深度, f8 距离
    _CLS_COLS = (0, 1, 2, 3, 6, 7)

    def cls_score(self, node: int, depth: int, mask: int) -> float:
        """路径价值分类器（逻辑回归）对当前状态的打分，推理时只做一次 6 维点积。"""
        if self._cls is None:
            return 0.0
        f = self.features(node, depth, mask)
        z = float(self._cls.b) + float(np.dot(self._cls.w, f[list(self._CLS_COLS)]))
        if z < -30.0:
            return 0.0
        if z > 30.0:
            return 1.0
        return 1.0 / (1.0 + math.exp(-z))

    def emb_sim(self, node: int) -> float:
        return float(np.dot(self.emb[node], self.q_vec))

    def static_features(self, node: int) -> np.ndarray:
        """与「已走深度」无关的特征：f1 类型匹配, f3 度先验, f4 语义相似, f8 剩余距离。"""
        f = self._f_cache.get(node)
        if f is not None:
            return f
        g = self.g
        f1 = 1.0 if g.type_of[node] == self.ans_tid else 0.0
        f3 = -math.log1p(float(g.out_deg[node])) / math.log1p(200.0)
        f4 = self.emb_sim(node)
        da = int(self.dist_ans[node])
        f8 = -1.0 if da > C.MAX_HOPS else da / float(C.MAX_HOPS)
        arr = np.array([f1, f3, f4, f8], dtype=np.float64)
        self._f_cache[node] = arr
        return arr

    def features(self, node: int, depth: int, mask: int, extra: dict | None = None) -> np.ndarray:
        """8 维特征向量：f1 类型, f2 锚点, f3 度, f4 语义, f5 分类器, f6 LLM, f7 深度, f8 距离。"""
        st = self.static_features(node)
        f2 = 1.0 if mask == self.mask_full else (mask.bit_count() / max(1, len(self.anchors)))
        f5 = 0.0
        f6 = 0.0
        if extra:
            f5 = extra.get("cls", 0.0)
            f6 = extra.get("llm", 0.0)
        f7 = depth / float(self.L)
        return np.array([st[0], f2, st[1], st[2], f5, f6, f7, st[3]], dtype=np.float64)


FEATURE_NAMES = ["f1_type_match", "f2_anchor_cover", "f3_degree_prior", "f4_semantic_sim",
                 "f5_path_value", "f6_llm_score", "f7_depth_penalty", "f8_dist_to_answer"]


def h_value(ctx: Context, node: int, depth: int, mask: int, w: np.ndarray,
            extra: dict | None = None) -> float:
    """h(n) = (L - d) * (1 - s(n))，s(n) = clip(w·f(n) + w0, 0, 1)，w[0] 为偏置。"""
    f = ctx.features(node, depth, mask, extra)
    s = float(np.dot(w[1:], f)) + w[0]
    if s < 0.0:
        s = 0.0
    elif s > 1.0:
        s = 1.0
    return (ctx.L - depth) * (1.0 - s)


# --------------------------------------------------------------------------- #
# LLM 辅助（动作校验 / 路径打分 / 解释），带护栏与离线模拟器
# --------------------------------------------------------------------------- #
class LLMGuard:
    """约束 LLM 只能给搜索树节点评估值，不能直接输出答案。"""

    def __init__(self):
        self.calls = 0
        self.cache_hits = 0
        self.violations = 0
        self.parse_fail = 0


class SimulatedLLM:
    """离线 LLM 模拟器：用图谱先验 + 分类器分合成“合理性打分”。

    支持注入幻觉率 p：以概率 p 用随机分数覆盖真实判断，模拟 LLM 认知错误，
    用于受控地研究「幻觉如何导致搜索失效」。真实后端见 RealLLM。
    """

    def __init__(self, p_halluc: float = 0.0, seed: int = 11, budget: int = 24):
        self.p = p_halluc
        self.rng = random.Random(seed)
        self.guard = LLMGuard()
        self.cache: dict[tuple, float] = {}
        self.budget = budget
        self.spent: dict[str, int] = {}

    def score(self, ctx: Context, node: int, depth: int, mask: int, cls: float) -> float:
        key = (ctx.qid, node, depth)
        v = self.cache.get(key)
        if v is not None:
            self.guard.cache_hits += 1
            return v
        used = self.spent.get(ctx.qid, 0)
        if used >= self.budget:  # 预算耗尽 -> 中性降级
            return 0.5
        self.spent[ctx.qid] = used + 1
        self.guard.calls += 1
        f = ctx.features(node, depth, mask)
        base = (0.42 * f[0] + 0.26 * f[1] + 0.22 * (0.5 + 0.5 * f[3])
                + 0.10 * cls)
        base += self.rng.gauss(0.0, 0.06)
        if self.rng.random() < self.p:  # 幻觉：给出与证据相反的"自信"判断
            base = 1.0 - base
            if self.rng.random() < 0.3:
                self.guard.violations += 1
        v = min(1.0, max(0.0, base))
        self.cache[key] = v
        return v


class RealLLM:
    """OpenAI 兼容后端（DeepSeek / 通义 / OpenAI）。默认不启用，需环境变量提供 Key。

    严格约束：只返回 {"legal": bool, "score": float}，提示词中不含答案，输出做答案泄漏检测。
    """

    def __init__(self, api_key: str, base_url: str, model: str, budget: int = 24):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.guard = LLMGuard()
        self.cache: dict[tuple, float] = {}
        self.budget = budget
        self.spent: dict[str, int] = {}

    def _ask(self, prompt: str) -> dict:
        import json
        import urllib.request
        body = json.dumps({
            "model": self.model,
            "temperature": 0.0,
            "messages": [{"role": "system", "content": "你是搜索树评估器，只输出 JSON。"},
                         {"role": "user", "content": prompt}],
        }).encode()
        req = urllib.request.Request(
            self.base_url + "/chat/completions", data=body,
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            js = json.loads(r.read().decode())
        txt = js["choices"][0]["message"]["content"]
        txt = txt[txt.find("{"): txt.rfind("}") + 1]
        return json.loads(txt)

    def score(self, ctx: Context, node: int, depth: int, mask: int, cls: float) -> float:
        key = (ctx.qid, node, depth)
        if key in self.cache:
            self.guard.cache_hits += 1
            return self.cache[key]
        if self.spent.get(ctx.qid, 0) >= self.budget:
            return 0.5
        self.spent[ctx.qid] = self.spent.get(ctx.qid, 0) + 1
        self.guard.calls += 1
        g = ctx.g
        path = ctx.q.get("_path_names", "")
        prompt = (f"问题：{ctx.q['text']}\n当前路径：{path} -> {g.names[node]}\n"
                  f"该节点类型：{g.type_names[int(g.type_of[node])]}\n"
                  "它是否可能是通往答案的合理中间节点？只输出 "
                  '{"legal": true/false, "score": 0~1}')
        try:
            js = self._ask(prompt)
            ans = ctx.q.get("answer", "")
            if ans and ans.lower() in json.dumps(js, ensure_ascii=False).lower():
                self.guard.violations += 1
                return 0.5
            return min(1.0, max(0.0, float(js.get("score", 0.5))))
        except Exception:
            self.guard.parse_fail += 1
            return 0.5


# --------------------------------------------------------------------------- #
# 路径价值分类器（逻辑回归 + 梯度提升树，纯 numpy）
# --------------------------------------------------------------------------- #
class LogisticRegression:
    def __init__(self, lr: float = 0.3, epochs: int = 300, l2: float = 1e-3):
        self.lr, self.epochs, self.l2 = lr, epochs, l2
        self.w = None
        self.b = 0.0

    def fit(self, X: np.ndarray, y: np.ndarray) -> "LogisticRegression":
        n, d = X.shape
        self.w = np.zeros(d)
        self.b = 0.0
        pos = max(1e-6, float(y.mean()))
        cw = np.where(y > 0.5, 0.5 / pos, 0.5 / max(1e-6, 1 - pos))
        for _ in range(self.epochs):
            z = X @ self.w + self.b
            p = 1.0 / (1.0 + np.exp(-z))
            g = (p - y) * cw
            self.w -= self.lr * (X.T @ g / n + self.l2 * self.w)
            self.b -= self.lr * float(g.mean())
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        return 1.0 / (1.0 + np.exp(-(X @ self.w + self.b)))


class _Tree:
    """极简 CART 回归树（用于 GBDT 的负梯度拟合）。"""

    __slots__ = ("feat", "thr", "left", "right", "value")

    def __init__(self):
        self.feat = -1
        self.thr = 0.0
        self.left = None
        self.right = None
        self.value = 0.0


class GBDT:
    def __init__(self, n_trees: int = 40, depth: int = 3, lr: float = 0.1,
                 min_samples: int = 25, n_bins: int = 24, seed: int = 5):
        self.n_trees, self.depth, self.lr = n_trees, depth, lr
        self.min_samples = min_samples
        self.n_bins = n_bins
        self.rng = np.random.default_rng(seed)
        self.trees: list[_Tree] = []
        self.base = 0.0

    def _build(self, X, g, h, depth):
        t = _Tree()
        t.value = float(-g.sum() / (h.sum() + 1e-9))
        if depth >= self.depth or len(X) < self.min_samples:
            return t
        best = (1e18, -1, 0.0, 0.0)
        gsum, hsum = g.sum(), h.sum()
        for fi in range(X.shape[1]):
            col = X[:, fi]
            qs = np.quantile(col, np.linspace(0.1, 0.9, self.n_bins))
            uniq = np.unique(qs)
            for thr in uniq:
                m = col <= thr
                nl = int(m.sum())
                if nl < self.min_samples or len(X) - nl < self.min_samples:
                    continue
                gl, hl = g[m].sum(), h[m].sum()
                gr, hr = gsum - gl, hsum - hl
                loss = -(gl * gl / (hl + 1e-9) + gr * gr / (hr + 1e-9))
                if loss < best[0]:
                    best = (loss, fi, float(thr), 0.0)
        if best[1] < 0:
            return t
        _, fi, thr, _ = best
        m = X[:, fi] <= thr
        t.feat, t.thr = fi, thr
        t.left = self._build(X[m], g[m], h[m], depth + 1)
        t.right = self._build(X[~m], g[~m], h[~m], depth + 1)
        return t

    def fit(self, X: np.ndarray, y: np.ndarray) -> "GBDT":
        p = np.clip(y.mean(), 1e-4, 1 - 1e-4)
        self.base = float(np.log(p / (1 - p)))
        F = np.full(len(y), self.base)
        self.trees = []
        for _ in range(self.n_trees):
            p = 1.0 / (1.0 + np.exp(-F))
            g = p - y
            h = np.maximum(p * (1 - p), 1e-6)
            tree = self._build(X, g, h, 0)
            self.trees.append(tree)
            F += self.lr * self._predict_tree_batch(tree, X)
        return self

    @staticmethod
    def _one(tree: _Tree, x: np.ndarray) -> float:
        while tree.feat >= 0:
            tree = tree.left if x[tree.feat] <= tree.thr else tree.right
        return tree.value

    def _predict_tree_batch(self, tree, X):
        out = np.empty(len(X))
        for i, x in enumerate(X):
            out[i] = self._one(tree, x)
        return out

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        F = np.full(len(X), self.base)
        for t in self.trees:
            F += self.lr * self._predict_tree_batch(t, X)
        return 1.0 / (1.0 + np.exp(-F))


def auc_score(y: np.ndarray, p: np.ndarray) -> float:
    order = np.argsort(p)
    ranks = np.empty(len(p))
    ranks[order] = np.arange(1, len(p) + 1)
    n_pos = float(y.sum())
    n_neg = float(len(y) - n_pos)
    if n_pos == 0 or n_neg == 0:
        return 0.5
    return float((ranks[y > 0.5].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


# --------------------------------------------------------------------------- #
# 专家规则（轻量规则引擎：硬约束 + 审计）
# --------------------------------------------------------------------------- #
class RuleEngine:
    RULES = [
        ("R1", 100, "hub_cap", "高度枢纽节点（出度>60）且锚点未覆盖，限制其外扩"),
        ("R2", 95, "cycle", "路径重复节点，剪枝"),
        ("R3", 90, "unreachable_type", "剩余跳数不足以到达任何答案类型节点，剪枝"),
        ("R4", 80, "anchor_unreachable", "剩余跳数内无法到达未覆盖锚点，剪枝"),
        ("R5", 70, "low_confidence", "LLM 与分类器同时低置信，剪枝（高危分支）"),
    ]

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.hits = {k: 0 for k, *_ in self.RULES}
        self.hub_seen: dict[int, int] = {}

    def check(self, ctx: Context, node: int, depth: int, mask: int,
              extra: dict, on_path: set[int]) -> str | None:
        """返回 None 表示放行，否则返回规则 id。"""
        if not self.enabled:
            return None
        g = ctx.g
        remaining = ctx.L - depth
        if mask != ctx.mask_full:
            if g.out_deg[node] > 60:
                n = self.hub_seen.get(node, 0)
                if n >= 2:
                    self.hits["R1"] += 1
                    return "R1"
                self.hub_seen[node] = n + 1
            for i, ad in enumerate(ctx.anchor_dist):
                if not (mask >> i) & 1:
                    d = ad.get(node, UNREACH)
                    if d > remaining:
                        self.hits["R4"] += 1
                        return "R4"
        da = int(ctx.dist_ans[node])
        if da > remaining:
            self.hits["R3"] += 1
            return "R3"
        if extra.get("llm", 1.0) < 0.2 and extra.get("cls", 1.0) < 0.3:
            self.hits["R5"] += 1
            return "R5"
        return None

    def report(self) -> dict:
        return dict(self.hits)
