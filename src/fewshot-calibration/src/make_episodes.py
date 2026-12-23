"""Build fixed episode manifests (val for model selection, test for reporting)."""
from __future__ import annotations

import os

import numpy as np

from common import EPISODES, jdump
from data import load_meta, make_manifest

SPECS = [
    ("train_5way_5shot", "train", 5, 5, 10, 5000, 999),
    ("val_5way_5shot", "val", 5, 5, 10, 1000, 777),
    ("val_5way_1shot", "val", 5, 1, 10, 500, 778),
    ("test_5way_5shot", "test", 5, 5, 15, 2000, 2026),
    ("test_5way_1shot", "test", 5, 1, 15, 2000, 2027),
]


def main():
    meta = load_meta()
    info = {}
    for name, split, n_way, k, q, n_ep, seed in SPECS:
        by_class = {int(c): np.array(v) for c, v in meta["splits"][split]["images_by_class"].items()}
        classes = meta["splits"][split]["classes"]
        path = os.path.join(EPISODES, f"{name}.npz")
        make_manifest(path, classes, by_class, n_way, k, q, n_ep, seed)
        z = np.load(path)
        info[name] = {
            "path": path,
            "split": split,
            "n_way": n_way,
            "k_shot": k,
            "q_query": q,
            "n_episodes": n_ep,
            "seed": seed,
            "shape": list(z["support"].shape),
        }
        print(f"{name}: support {z['support'].shape} query {z['query'].shape}", flush=True)
    jdump(info, os.path.join(EPISODES, "manifest_index.json"))


if __name__ == "__main__":
    main()
