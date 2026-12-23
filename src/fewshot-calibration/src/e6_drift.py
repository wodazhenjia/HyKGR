"""E6: feature-drift diagnostics for the final pipeline (raw vs calibrated vs PAU) + t-SNE."""
from __future__ import annotations

import json
import os
import time

import numpy as np
import torch

import calib
from common import CACHE, EPISODES, FIGURES, TABLES, jdump, setup_matplotlib
from data import load_meta

TAG = os.environ.get("FEAT_TAG", "resnet12s")
N_EP = 300


def load(name):
    z = np.load(os.path.join(EPISODES, f"{name}.npz"))
    return z["classes"], z["support"], z["query"]


def coral(S, Q):
    d = S.shape[-1]
    Cs = np.cov(S.reshape(-1, d).T)
    Cq = np.cov(Q.reshape(-1, d).T)
    return float(np.linalg.norm(Cs - Cq) / (2 * d))


def fisher(S, Q):
    X = np.concatenate([S.reshape(-1, S.shape[-1]), Q.reshape(-1, Q.shape[-1])])
    y = np.concatenate([np.repeat(np.arange(S.shape[0]), S.shape[1]),
                        np.repeat(np.arange(Q.shape[0]), Q.shape[1])])
    mu = X.mean(0)
    sw = sb = 0.0
    for c in np.unique(y):
        xc = X[y == c]
        sw += ((xc - xc.mean(0)) ** 2).sum()
        sb += len(xc) * ((xc.mean(0) - mu) ** 2).sum()
    return float(sb / (sw + 1e-8))


def eff_rank(X):
    vals = np.linalg.eigvalsh(np.cov(X.T))
    vals = np.clip(vals, 0, None)
    p = vals / (vals.sum() + 1e-12)
    p = p[p > 1e-12]
    return float(np.exp(-(p * np.log(p)).sum()))


def mmd_rbf(A, B):
    A = A.astype(np.float64)
    B = B.astype(np.float64)
    Z = np.vstack([A, B])
    dz = ((Z[:, None, :] - Z[None, :, :]) ** 2).sum(-1)
    sig = np.sqrt(max(np.median(dz[dz > 0]), 1e-6))

    def k(X, Y):
        return np.exp(-((X[:, None, :] - Y[None, :, :]) ** 2).sum(-1) / (2 * sig ** 2))

    return float(k(A, A).mean() + k(B, B).mean() - 2 * k(A, B).mean())


def po(protos, oracle):
    return float((np.linalg.norm(protos - oracle, axis=1) /
                  (np.linalg.norm(oracle, axis=1) + 1e-8)).mean())


def main():
    torch.set_num_threads(int(os.environ.get("DSH_THREADS", "8")))
    t0 = time.time()
    with open(os.path.join(TABLES, "e5_calibration.json"), "r", encoding="utf-8") as f:
        tuned = json.load(f)["tuning"]
    lam1 = tuned["lam1"]["best"]
    T = tuned["pau"]["best"]["T"]
    tau = tuned["pau"]["best"]["tau"]
    gate = tuned["pau"]["best"]["gate"]

    feats = np.load(os.path.join(CACHE, f"feats_{TAG}.npy"), mmap_mode="r")
    meta = load_meta()
    tr = meta["splits"]["train"]
    train_feats = feats[tr["offset"] : tr["offset"] + tr["n"]]
    train_man = load("train_5way_5shot")
    head = calib.train_affine(train_feats, train_man, lam_coral=lam1,
                              lam_var=0.01 if lam1 > 0 else 0.0, steps=800, lr=1e-2, seed=0, verbose=False)

    classes, sup, qry = load("val_5way_5shot")
    n = min(N_EP, len(classes))
    rows = {"raw": [], "calibrated": [], "pau": []}
    for e in range(n):
        S, Q = calib.gather_episode(feats, sup[e], qry[e])
        raw = dict(coral=coral(S, Q), fisher=fisher(S, Q),
                   eff_rank=eff_rank(np.concatenate([S.reshape(-1, S.shape[-1]), Q.reshape(-1, Q.shape[-1])])),
                   po=po(S.mean(1), Q.mean(1)),
                   mmd=mmd_rbf(S.reshape(-1, S.shape[-1])[:250], Q.reshape(-1, Q.shape[-1])[:250]))
        rows["raw"].append(raw)

        zS, zQ = calib.apply_pipeline(S, Q, "none", 0.5, head)
        cal = dict(coral=coral(zS, zQ), fisher=fisher(zS, zQ),
                   eff_rank=eff_rank(np.concatenate([zS.reshape(-1, zS.shape[-1]), zQ.reshape(-1, zQ.shape[-1])])),
                   po=po(zS.mean(1), zQ.mean(1)),
                   mmd=mmd_rbf(zS.reshape(-1, zS.shape[-1])[:250], zQ.reshape(-1, zQ.shape[-1])[:250]))
        rows["calibrated"].append(cal)

        _, protos = calib.pau(zS, zQ, metric="cos", T=T, tau=tau, gate=gate, return_protos=True)
        pau_row = dict(cal)
        pau_row["po"] = po(protos, zQ.mean(1))
        rows["pau"].append(pau_row)
        if e % 50 == 0:
            print(f"  {e}/{n} {time.time() - t0:.0f}s", flush=True)

    out = {}
    for stage, rs in rows.items():
        out[stage] = {k: float(np.mean([r[k] for r in rs])) for k in rs[0]}
        out[stage]["n_episodes"] = n
        print(stage, {k: round(v, 4) for k, v in out[stage].items() if k != "n_episodes"}, flush=True)
    jdump(out, os.path.join(TABLES, "e6_drift.json"))

    # ---------------- t-SNE ----------------
    plt = setup_matplotlib()
    from sklearn.manifold import TSNE

    fig, axes = plt.subplots(2, 2, figsize=(9, 8))
    for ep_i in range(2):
        S, Q = calib.gather_episode(feats, sup[ep_i], qry[ep_i])
        for col, (title, (zS, zQ)) in enumerate((("raw features", (S, Q)),
                                                ("calibrated (std + affine)", calib.apply_pipeline(S, Q, "none", 0.5, head)))):
            X = np.concatenate([zS.reshape(-1, zS.shape[-1]), zQ.reshape(-1, zQ.shape[-1])])
            kinds = np.array(["s"] * (zS.shape[0] * zS.shape[1]) + ["q"] * (zQ.shape[0] * zQ.shape[1]))
            labels = np.concatenate([np.repeat(np.arange(zS.shape[0]), zS.shape[1]),
                                     np.repeat(np.arange(zQ.shape[0]), zQ.shape[1])])
            xy = TSNE(n_components=2, perplexity=12, init="pca", random_state=0).fit_transform(
                X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-8))
            ax = axes[ep_i, col]
            for c in range(zS.shape[0]):
                m = labels == c
                ax.scatter(xy[m & (kinds == "s"), 0], xy[m & (kinds == "s"), 1], marker="^", s=46,
                           edgecolor="k", linewidths=0.4, alpha=0.95)
                ax.scatter(xy[m & (kinds == "q"), 0], xy[m & (kinds == "q"), 1], marker="o", s=18, alpha=0.65)
            ax.set_title(f"ep{ep_i + 1} · {title}", fontsize=10)
            ax.set_xticks([])
            ax.set_yticks([])
    from matplotlib.lines import Line2D

    fig.legend(handles=[Line2D([], [], marker="^", ls="", color="gray", markeredgecolor="k", label="support"),
                        Line2D([], [], marker="o", ls="", color="gray", label="query")],
               loc="lower center", ncol=2, frameon=False)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(os.path.join(FIGURES, "F3_tsne.png"), dpi=300)
    fig.savefig(os.path.join(FIGURES, "F3_tsne.svg"))
    plt.close(fig)
    print(f"done {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
