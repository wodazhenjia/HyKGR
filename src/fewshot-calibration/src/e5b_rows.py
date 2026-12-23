"""E5b: re-evaluate only the 9 ablation rows with per-episode arrays (reuses saved tuning)."""
from __future__ import annotations

import json
import os
import time

import numpy as np
import torch

import calib
from common import CACHE, EPISODES, LOGS, TABLES, bootstrap_ci, ece, jdump
from data import load_meta

TAG = os.environ.get("FEAT_TAG", "resnet12s")
RHO = 0.5


def load(name):
    z = np.load(os.path.join(EPISODES, f"{name}.npz"))
    return z["classes"], z["support"], z["query"]


def main():
    torch.set_num_threads(int(os.environ.get("DSH_THREADS", "12")))
    t0 = time.time()
    path = os.path.join(TABLES, "e5_calibration.json")
    with open(path, "r", encoding="utf-8") as f:
        res = json.load(f)
    tun = res["tuning"]
    lam1 = tun["lam1"]["best"]
    T, tau, gate = tun["pau"]["best"]["T"], tun["pau"]["best"]["tau"], tun["pau"]["best"]["gate"]
    print(f"tuning: lam1={lam1} T={T} tau={tau} gate={gate}", flush=True)

    feats = np.load(os.path.join(CACHE, f"feats_{TAG}.npy"), mmap_mode="r")
    meta = load_meta()
    tr = meta["splits"]["train"]
    train_feats = feats[tr["offset"] : tr["offset"] + tr["n"]]
    train_man = load("train_5way_5shot")
    head = calib.train_affine(train_feats, train_man, lam_coral=lam1,
                              lam_var=0.01 if lam1 > 0 else 0.0, steps=800, lr=1e-2, seed=0, verbose=False)
    head_ce = calib.train_affine(train_feats, train_man, lam_coral=0.0, lam_var=0.0,
                                 steps=800, lr=1e-2, seed=0, verbose=False)
    print(f"head trained {time.time() - t0:.0f}s", flush=True)

    test5, test1 = load("test_5way_5shot"), load("test_5way_1shot")
    ROWS = [
        ("B1_protonet", dict(std=False, wh="none", metric="cos")),
        ("R2_support_bn", dict(std=True, wh="none", metric="cos")),
        ("R3_diag_whiten", dict(std=True, wh="diag", metric="euc")),
        ("R4_fmc_full", dict(std=True, wh="full", rho=RHO, metric="euc")),
        ("R5_fmc_learned", dict(std=True, wh="full", rho=RHO, metric="euc", head="ce")),
        ("R6_proto_pau", dict(std=False, wh="none", metric="cos", pau="best")),
        ("R7_fmc_pau", dict(std=True, wh="full", rho=RHO, metric="euc", pau="best")),
        ("R8_fcpn_full", dict(std=True, wh="none", metric="cos", head="dar", pau="best")),
        ("R9_fcpn_flipgate", dict(std=True, wh="none", metric="cos", head="dar", pau="flip")),
    ]
    for name, cfg in ROWS:
        out = {}
        maxep = 1000 if name in ("R4_fmc_full", "R5_fmc_learned", "R7_fmc_pau") else None
        for shot, man in (("5shot", test5), ("1shot", test1)):
            pau_cfg = None
            if cfg.get("pau") == "best":
                pau_cfg = {"T": T, "tau": tau, "gate": gate}
            elif cfg.get("pau") == "flip":
                pau_cfg = {"T": T, "tau": tau, "gate": not gate}
            h = head if cfg.get("head") == "dar" else (head_ce if cfg.get("head") == "ce" else None)
            r = calib.eval_manifest(feats, man, whitening=cfg["wh"], rho=cfg.get("rho", RHO),
                                    metric=cfg["metric"], head=h, pau_cfg=pau_cfg,
                                    standardize_first=cfg["std"], max_episodes=maxep)
            vals = r["per_episode"].astype(np.float32)
            acc, lo, hi = bootstrap_ci(vals)
            out[shot] = {"acc": float(r["acc"] * 100), "ci": [lo, hi],
                         "ece": ece(r["conf"], r["correct_q"]), "n_episodes": int(len(vals))}
            np.save(os.path.join(LOGS, f"ep_{name}_{shot}.npy"), vals)
        res["rows"][name] = out
        print(f"  {name:18s} 5s={out['5shot']['acc']:.2f} [{out['5shot']['ci'][0]:.2f},{out['5shot']['ci'][1]:.2f}] "
              f"1s={out['1shot']['acc']:.2f}  ({time.time() - t0:.0f}s)", flush=True)

    res["elapsed_rows_recheck_s"] = round(time.time() - t0, 1)
    jdump(res, path)
    print("saved", path, flush=True)


if __name__ == "__main__":
    main()

