"""E5: 9-row ablation + calibration-strategy comparison + sensitivity (all on cached features).

Design note (recorded after the val sweeps):
  - full pooled-covariance whitening is statistically hopeless at K=5 (rank-25 estimate in d=320)
    and is kept as a designed-but-rejected variant;
  - the headline model = mean/var standardisation + learned affine + gated-free PAU.
"""
from __future__ import annotations

import os
import time

import numpy as np
import torch

import calib
from common import CACHE, EPISODES, LOGS, TABLES, bootstrap_ci, ece, jdump
from data import load_meta

TAG = os.environ.get("FEAT_TAG", "resnet12s")
VAL_N = 500
RHO_FIXED = 0.5


def load(name):
    z = np.load(os.path.join(EPISODES, f"{name}.npz"))
    return z["classes"], z["support"], z["query"]


def main():
    torch.set_num_threads(int(os.environ.get("DSH_THREADS", "8")))
    t_all = time.time()
    feats = np.load(os.path.join(CACHE, f"feats_{TAG}.npy"), mmap_mode="r")
    meta = load_meta()
    tr = meta["splits"]["train"]
    train_feats = feats[tr["offset"] : tr["offset"] + tr["n"]]
    train_man = load("train_5way_5shot")

    val5, test5, test1 = load("val_5way_5shot"), load("test_5way_5shot"), load("test_5way_1shot")

    def ev(manifest, n=None, **kw):
        return calib.eval_manifest(feats, manifest, max_episodes=n, **kw)

    res = {"tag": TAG, "tuning": {}, "rows": {}, "strategies": {}, "rho_scan": {}}

    # ---- 1. rho scan (documents that whitening degrades at K=5) ----
    print("[tune] rho scan", flush=True)
    for rho in (0.3, 0.5, 0.7, 0.9, 1.0):
        r = ev(val5, VAL_N, whitening="full", rho=rho, metric="euc")
        res["rho_scan"][str(rho)] = r["acc"]
        print(f"  rho={rho}: {r['acc'] * 100:.2f}%", flush=True)

    # ---- 2. affine head (lambda1) ----
    print("[train] affine heads", flush=True)
    heads, lam_scores = {}, {}
    for lam1 in (0.0, 0.1, 0.3):
        t0 = time.time()
        h = calib.train_affine(train_feats, train_man, lam_coral=lam1,
                               lam_var=0.01 if lam1 > 0 else 0.0, steps=800, lr=1e-2, seed=0,
                               verbose=False)
        r = ev(val5, VAL_N, standardize_first=True, metric="cos", head=h)
        heads[lam1], lam_scores[lam1] = h, r["acc"]
        print(f"  lam1={lam1}: {r['acc'] * 100:.2f}%  ({time.time() - t0:.0f}s)", flush=True)
    best_lam1 = max(lam_scores, key=lam_scores.get)
    head_dar, head_ce = heads[best_lam1], heads[0.0]
    res["tuning"]["lam1"] = {"scores": {str(k): v for k, v in lam_scores.items()}, "best": best_lam1}

    # ---- 3. PAU grid on val over the affine head ----
    print("[tune] PAU grid", flush=True)
    grid = {}
    for T in (3, 5, 10):
        for tau in (0.1, 0.2, 0.5):
            for gate in (False, True):
                r = ev(val5, VAL_N, standardize_first=True, metric="cos", head=head_dar,
                       pau_cfg={"T": T, "tau": tau, "gate": gate})
                grid[f"T{T}_tau{tau}_gate{int(gate)}"] = r["acc"]
    key = max(grid, key=grid.get)
    parts = key.split("_")
    best_T, best_tau, best_gate = int(parts[0][1:]), float(parts[1][3:]), bool(int(parts[2][4:]))
    res["tuning"]["pau"] = {"scores": grid, "best": {"T": best_T, "tau": best_tau, "gate": best_gate}}
    print(f"  best PAU {key} -> {grid[key] * 100:.2f}%", flush=True)

    # ---- 4. nine rows on test ----
    print("[test] 9 rows", flush=True)
    ROWS = [
        ("B1_protonet", dict(std=False, wh="none", metric="cos")),
        ("R2_support_bn", dict(std=True, wh="none", metric="cos")),
        ("R3_diag_whiten", dict(std=True, wh="diag", metric="euc")),
        ("R4_fmc_full", dict(std=True, wh="full", rho=RHO_FIXED, metric="euc")),
        ("R5_fmc_learned", dict(std=True, wh="full", rho=RHO_FIXED, metric="euc", head="ce")),
        ("R6_proto_pau", dict(std=False, wh="none", metric="cos", pau="best")),
        ("R7_fmc_pau", dict(std=True, wh="full", rho=RHO_FIXED, metric="euc", pau="best")),
        ("R8_fcpn_full", dict(std=True, wh="none", metric="cos", head="dar", pau="best")),
        ("R9_fcpn_flipgate", dict(std=True, wh="none", metric="cos", head="dar", pau="flip")),
    ]
    for name, cfg in ROWS:
        out = {}
        for shot, man in (("5shot", test5), ("1shot", test1)):
            pau_cfg = None
            if cfg.get("pau") == "best":
                pau_cfg = {"T": best_T, "tau": best_tau, "gate": best_gate}
            elif cfg.get("pau") == "flip":
                pau_cfg = {"T": best_T, "tau": best_tau, "gate": not best_gate}
            head = head_ce if cfg.get("head") == "ce" else (head_dar if cfg.get("head") == "dar" else None)
            r = calib.eval_manifest(feats, man, whitening=cfg["wh"], rho=cfg.get("rho", RHO_FIXED),
                                    metric=cfg["metric"], head=head, pau_cfg=pau_cfg,
                                    standardize_first=cfg["std"])
            vals = r['per_episode'].astype(np.float32)
            acc, lo, hi = bootstrap_ci(vals)
            out[shot] = {"acc": float(r["acc"] * 100), "ci": [lo, hi],
                         "ece": ece(r["conf"], r["correct_q"]), "n_episodes": int(len(ok))}
            np.save(os.path.join(LOGS, f"ep_{name}_{shot}.npy"), vals)
        res["rows"][name] = out
        print(f"  {name:16s} 5s={out['5shot']['acc']:.2f} 1s={out['1shot']['acc']:.2f}", flush=True)

    # ---- 5. strategy table ----
    print("[test] strategies", flush=True)
    STRAT = [
        ("none", dict(std=False, wh="none", metric="cos")),
        ("support_bn", dict(std=True, wh="none", metric="cos")),
        ("diag", dict(std=True, wh="diag", metric="euc")),
        ("pooled_cov_rho0.5", dict(std=True, wh="full", rho=0.5, metric="euc")),
        ("pooled_cov_rho0.9", dict(std=True, wh="full", rho=0.9, metric="euc")),
        ("per_class_cov", None),
        ("coral_head", dict(std=True, wh="none", metric="cos", head="dar")),
        ("whiten_pau", dict(std=True, wh="full", rho=0.5, metric="euc", pau="best")),
        ("ours_fcpn", dict(std=True, wh="none", metric="cos", head="dar", pau="best")),
    ]
    for name, cfg in STRAT:
        if cfg is None:
            r = calib.eval_manifest_perclass(feats, test5)
        else:
            pau_cfg = {"T": best_T, "tau": best_tau, "gate": best_gate} if cfg.get("pau") else None
            head = head_dar if cfg.get("head") == "dar" else None
            r = calib.eval_manifest(feats, test5, whitening=cfg["wh"], rho=cfg.get("rho", RHO_FIXED),
                                    metric=cfg["metric"], head=head, pau_cfg=pau_cfg,
                                    standardize_first=cfg["std"])
        res["strategies"][name] = {"acc": float(r["acc"] * 100), "ece": ece(r["conf"], r["correct_q"])}
        print(f"  {name:18s} {res['strategies'][name]['acc']:.2f}", flush=True)

    res["elapsed_s"] = time.time() - t_all
    jdump(res, os.path.join(TABLES, "e5_calibration.json"))
    print(f"done in {res['elapsed_s']:.0f}s", flush=True)


if __name__ == "__main__":
    main()


