"""Smoke test for calib.py plumbing (random features, no real data needed)."""
import numpy as np
import torch

import calib

rng = np.random.default_rng(0)
d = 32
N, K, Q = 5, 5, 15
feats = rng.normal(size=(300, d)).astype(np.float32)
# make classes somewhat separable so accuracy is not degenerate
for c in range(5):
    feats[c * 50 : (c + 1) * 50] += np.eye(d)[c] * 1.5

sup = np.array([[c * 50 + i for i in range(K)] for c in range(N)])
qry = np.array([[c * 50 + 5 + i for i in range(Q)] for c in range(N)])
man = (np.arange(N)[None], sup[None], qry[None])

for wh in ("none", "diag", "full"):
    for metric in ("cos", "euc"):
        r = calib.eval_manifest(feats, man, whitening=wh, rho=0.5, metric=metric)
        print(f"wh={wh:5s} metric={metric} acc={r['acc']:.3f} conf_mean={r['conf'].mean():.3f}")

r = calib.eval_manifest(feats, man, whitening="full", rho=0.5, metric="euc",
                        pau_cfg={"T": 3, "tau": 0.1, "gate": True})
print("pau:", r["acc"])
r = calib.eval_manifest_perclass(feats, man)
print("perclass:", r["acc"])
r = calib.eval_manifest(feats, man, whitening="none", metric="cos", standardize_first=False)
print("raw proto:", r["acc"])

S, Qd = calib.gather_episode(feats, sup, qry)
zS, zQ = calib.apply_pipeline(S, Qd, "full", 0.5)
logits, protos = calib.pau(zS, zQ, metric="euc", T=3, tau=0.1, gate=True, return_protos=True)
print("protos", protos.shape, "logits", logits.shape)

train_man = (np.arange(N)[None] + 0, sup[None], qry[None])
head = calib.train_affine(feats, train_man, steps=20, lr=1e-2, lam_coral=0.1, lam_var=0.01, verbose=False)
print("head ok", head.w.shape, float(head.w.mean()))
print("SMOKE OK")
