"""E3b: evaluate the trained plain-ResNet baseline B0 (nearest centroid + closed-form ridge)."""
from __future__ import annotations

import os

import numpy as np
import torch

from common import CACHE, EPISODES, LOGS, bootstrap_ci, jdump
from data import load_meta
from models import ResNet12S


def eval_estimators(feats_local, manifest, offset, lam=1.0):
    cls, sup, qry = manifest
    n_way, k = sup.shape[1], sup.shape[2]
    q = qry.shape[2]
    yq = np.repeat(np.arange(n_way), q)
    nc, rg = [], []
    for e in range(len(cls)):
        xs = feats_local[sup[e] - offset].reshape(n_way, k, -1).astype(np.float64)
        xq = feats_local[qry[e] - offset].reshape(-1, xs.shape[-1]).astype(np.float64)
        protos = xs.mean(1)
        d2 = ((xq[:, None, :] - protos[None]) ** 2).sum(-1)
        nc.append(float((d2.argmin(1) == yq).mean()))

        X = xs.reshape(-1, xs.shape[-1])
        Y = np.eye(n_way)[np.repeat(np.arange(n_way), k)]
        A = X.T @ X + lam * np.eye(X.shape[1])
        W = np.linalg.solve(A, X.T @ Y)
        rg.append(float(((xq @ W).argmax(1) == yq).mean()))
    return np.array(nc, dtype=np.float32), np.array(rg, dtype=np.float32)


def main():
    meta = load_meta()
    test = meta["splits"]["test"]
    off = test["offset"]
    feats = np.load(os.path.join(CACHE, "feats_b0.npy"))
    model = ResNet12S(widths=(32, 80, 160, 320), num_classes=64)
    sd = torch.load(os.path.join(LOGS, "b0.pt"), map_location="cpu")
    model.load_state_dict(sd)
    model.eval()

    out = {"params": sum(p.numel() for p in model.parameters())}
    for shot in ("5shot", "1shot"):
        z = np.load(os.path.join(EPISODES, f"test_5way_{shot}.npz"))
        man = (z["classes"], z["support"], z["query"])
        nc, rg = eval_estimators(feats, man, off)
        out[shot] = {
            "nearest_centroid": {"acc": float(nc.mean() * 100), "ci": list(bootstrap_ci(nc > 0.999)[1:])},
            "ridge": {"acc": float(rg.mean() * 100), "ci": list(bootstrap_ci(rg > 0.999)[1:])},
        }
        np.save(os.path.join(LOGS, f"ep_B0_resnet_centroid_{shot}.npy"), nc)
        np.save(os.path.join(LOGS, f"ep_B0_resnet_ridge_{shot}.npy"), rg)
        print(f"B0 {shot}: centroid={nc.mean() * 100:.2f}% ridge={rg.mean() * 100:.2f}%", flush=True)

    jdump(out, os.path.join(LOGS, "b0_metrics.json"))


if __name__ == "__main__":
    main()

