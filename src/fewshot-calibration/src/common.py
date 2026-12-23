"""Shared config, paths, seeding, metrics."""
from __future__ import annotations

import json
import os
import random
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
CACHE = os.path.join(DATA, "cache")
EPISODES = os.path.join(DATA, "episodes")
RESULTS = os.path.join(ROOT, "results")
TABLES = os.path.join(RESULTS, "tables")
FIGURES = os.path.join(RESULTS, "figures")
LOGS = os.path.join(RESULTS, "logs")

for _d in (DATA, CACHE, EPISODES, RESULTS, TABLES, FIGURES, LOGS):
    os.makedirs(_d, exist_ok=True)

SEED = 2026
IMG_SIZE = 84
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def seed_everything(seed: int = SEED) -> None:
    random.seed(seed)
    np.random.seed(seed)
    os.environ["PYTHONHASHSEED"] = str(seed)
    try:
        import torch

        torch.manual_seed(seed)
        torch.set_num_threads(int(os.environ.get("DSH_THREADS", "16")))
    except ImportError:
        pass


def jdump(obj, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def jload(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


class Timer:
    def __init__(self, name: str = ""):
        self.name = name

    def __enter__(self):
        self.t0 = time.time()
        return self

    def __exit__(self, *exc):
        self.dt = time.time() - self.t0
        print(f"[timer] {self.name}: {self.dt:.1f}s", flush=True)


def bootstrap_ci(correct: np.ndarray, n_boot: int = 2000, alpha: float = 0.05, seed: int = 0):
    """Percentile bootstrap CI over episodes. correct: bool array [E]."""
    rng = np.random.default_rng(seed)
    x = correct.astype(np.float64)
    n = len(x)
    idx = rng.integers(0, n, size=(n_boot, n))
    means = x[idx].mean(axis=1) * 100.0
    lo, hi = np.percentile(means, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(x.mean() * 100.0), float(lo), float(hi)


def paired_bootstrap(a: np.ndarray, b: np.ndarray, n_boot: int = 10000, seed: int = 0):
    """Paired bootstrap on per-episode correctness: a (ours) vs b (base)."""
    rng = np.random.default_rng(seed)
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    d = a - b
    n = len(d)
    idx = rng.integers(0, n, size=(n_boot, n))
    boots = d[idx].mean(axis=1) * 100.0
    observed = float(d.mean() * 100.0)
    # two-sided p: fraction of bootstrap deltas on the other side of 0
    if observed >= 0:
        p = float((boots <= 0).mean())
    else:
        p = float((boots >= 0).mean())
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return observed, float(lo), float(hi), min(1.0, 2 * p)


def ece(conf: np.ndarray, correct: np.ndarray, n_bins: int = 15) -> float:
    """Expected Calibration Error."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    idx = np.digitize(conf, bins[1:-1])
    total = len(conf)
    val = 0.0
    for b in range(n_bins):
        m = idx == b
        if m.sum() == 0:
            continue
        val += (m.sum() / total) * abs(correct[m].mean() - conf[m].mean())
    return float(val)


def setup_matplotlib():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"):
        try:
            matplotlib.font_manager.findfont(name, fallback_to_default=False)
            plt.rcParams["font.family"] = name
            break
        except Exception:  # noqa: BLE001
            continue
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.dpi"] = 120
    plt.rcParams["savefig.bbox"] = "tight"
    return plt
