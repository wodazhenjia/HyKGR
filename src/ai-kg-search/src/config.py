# -*- coding: utf-8 -*-
"""全局配置与通用工具。

本项目刻意只依赖 numpy（绘图另用 matplotlib），不引入 networkx / scikit-learn / scipy，
图结构、分类器、统计检验均自行实现。
"""
from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
RES = os.path.join(ROOT, "results")
TABLES = os.path.join(RES, "tables")
FIGURES = os.path.join(RES, "figures")
LOGS = os.path.join(RES, "logs")
CACHE = os.path.join(DATA, "cache")

for _d in (DATA, RES, TABLES, FIGURES, LOGS, CACHE):
    os.makedirs(_d, exist_ok=True)

SEED = 20261108
MAX_HOPS = 4

# 搜索预算（扩展节点数上限），保证不同方法在同等预算下比较
BUDGET_BFS = 120
BUDGET_ASTAR = 120
MCTS_SIMS = 400


def save_json(path: str, obj) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def load_json(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def read_jsonl(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path: str, rows) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def http_get_json(url: str, params: dict, retries: int = 3, timeout: int = 45):
    """带重试的极简 HTTP GET（stdlib，避免第三方依赖）。"""
    full = url + "?" + urllib.parse.urlencode(params)
    last = None
    for k in range(retries):
        try:
            req = urllib.request.Request(full, headers={"User-Agent": "ai-kg-hqa/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:  # noqa: PERF203
            last = e
            time.sleep(1.5 * (k + 1))
    raise RuntimeError(f"HTTP 失败: {full} -> {last}")


def seed_everything(seed: int = SEED) -> random.Random:
    random.seed(seed)
    return random.Random(seed)


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")
