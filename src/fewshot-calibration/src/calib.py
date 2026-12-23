"""Calibration + prototype adaptation library (E5/E6).

Pipeline: support statistics -> optional learned affine -> optional whitening -> metric -> optional PAU.
All operations act on cached features, so the whole search space is cheap to sweep.
"""
from __future__ import annotations

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


# ---------------------------------------------------------------- basics
def gather_episode(feats: np.ndarray, sup_ids: np.ndarray, qry_ids: np.ndarray):
    n_way, k = sup_ids.shape
    q = qry_ids.shape[1]
    S = feats[sup_ids.reshape(-1)].reshape(n_way, k, -1).astype(np.float32)
    Q = feats[qry_ids.reshape(-1)].reshape(n_way, q, -1).astype(np.float32)
    return S, Q


def standardize(S, Q, eps=1e-5):
    flat = S.reshape(-1, S.shape[-1])
    mu = flat.mean(0, keepdims=True)
    sd = flat.std(0, keepdims=True) + eps
    return (S - mu) / sd, (Q - mu) / sd


def pooled_within_cov(zS, eps=1e-6):
    n_way, k, d = zS.shape
    cov = np.zeros((d, d), dtype=np.float64)
    for c in range(n_way):
        x = zS[c].astype(np.float64)
        xc = x - x.mean(0, keepdims=True)
        cov += (xc.T @ xc) / max(1, k - 1)
    return cov / n_way + eps * np.eye(d)


def shrink_cov(cov, rho):
    d = cov.shape[0]
    tr = np.trace(cov) / d
    return (1.0 - rho) * cov + rho * tr * np.eye(d)


def whiten_matrix(cov):
    vals, vecs = np.linalg.eigh(cov)
    vals = np.clip(vals, 1e-8, None)
    return (vecs / np.sqrt(vals)) @ vecs.T


def whiten_apply(zS, zQ, cov):
    """Cholesky whitening (cheaper than eigendecomposition and numerically stable)."""
    L = np.linalg.cholesky(cov)
    s = zS.reshape(-1, zS.shape[-1])
    q = zQ.reshape(-1, zQ.shape[-1])
    ws = np.linalg.solve(L, s.T).T.reshape(zS.shape)
    wq = np.linalg.solve(L, q.T).T.reshape(zQ.shape)
    return ws, wq


def diag_whiten(zS, zQ, eps=1e-5):
    n_way = zS.shape[0]
    var = np.zeros(zS.shape[-1], dtype=np.float64)
    for c in range(n_way):
        var += zS[c].astype(np.float64).var(0) / n_way
    scale = 1.0 / np.sqrt(var + eps)
    return zS * scale, zQ * scale


# ---------------------------------------------------------------- scoring
def logits_vs_protos(p, zQ, metric="cos", scale=10.0):
    zQ = zQ.reshape(-1, zQ.shape[-1])
    if metric == "cos":
        zn = zQ / (np.linalg.norm(zQ, axis=-1, keepdims=True) + 1e-8)
        pn = p / (np.linalg.norm(p, axis=-1, keepdims=True) + 1e-8)
        return scale * (zn @ pn.T)
    d2 = ((zQ[:, None, :] - p[None]) ** 2).sum(-1)
    d2 = d2 / (d2.mean(1, keepdims=True) + 1e-8)  # row-normalised so euclidean logits are on a softmax-friendly scale
    return -scale * d2


def softmax(logits):
    m = logits.max(1, keepdims=True)
    e = np.exp(logits - m)
    return e / e.sum(1, keepdims=True)


def apply_pipeline(S, Q, whitening="none", rho=0.5, head=None, standardize_first=True):
    zS, zQ = standardize(S, Q) if standardize_first else (S, Q)
    if head is not None:
        with torch.no_grad():
            zS = head(torch.from_numpy(zS)).numpy()
            zQ = head(torch.from_numpy(zQ)).numpy()
    if whitening == "diag":
        zS, zQ = diag_whiten(zS, zQ)
    elif whitening == "full":
        zS, zQ = whiten_apply(zS, zQ, shrink_cov(pooled_within_cov(zS), rho))
    return zS, zQ


# ---------------------------------------------------------------- PAU
def _cosine(p, zQ):
    zn = zQ / (np.linalg.norm(zQ, axis=-1, keepdims=True) + 1e-8)
    pn = p / (np.linalg.norm(p, axis=-1, keepdims=True) + 1e-8)
    return zn @ pn.T


def pau(zS, zQ, metric="cos", T=3, tau=0.1, gate=True, scale=10.0, return_protos=False):
    """Transductive prototype refinement with leave-one-out gating.

    Soft assignment always uses cosine similarity (bounded, tau has a stable meaning);
    the final classification uses the caller's metric.
    """
    n_way, k, d = zS.shape
    zQ = zQ.reshape(-1, d)
    p = zS.mean(1)
    flat = zS.reshape(-1, d)
    yS = np.repeat(np.arange(n_way), k)

    def loo_acc(protos_now):
        if k < 2:
            return 1.0
        ok = 0
        for i in range(len(flat)):
            pm = protos_now.copy()
            pm[yS[i]] = (pm[yS[i]] * k - flat[i]) / (k - 1)
            s = _cosine(pm, flat[i : i + 1])[0]
            ok += int(s.argmax() == yS[i])
        return ok / len(flat)

    best = p.copy()
    best_acc = loo_acc(p) if (gate and k >= 2) else -1.0
    for _ in range(T):
        w = softmax(_cosine(p, zQ) / max(1e-8, tau))
        new = np.empty_like(p)
        for c in range(n_way):
            new[c] = (zS[c].sum(0) + (w[:, c : c + 1] * zQ).sum(0)) / (k + w[:, c].sum())
        if gate and k >= 2:
            acc = loo_acc(new)
            if acc < best_acc - 1e-9:
                break
            best_acc = acc
        best = new
        p = new
    if return_protos:
        return logits_vs_protos(best, zQ, metric, scale), best
    return logits_vs_protos(best, zQ, metric, scale)


# ---------------------------------------------------------------- evaluation
def eval_manifest(feats, manifest, whitening="none", rho=0.5, head=None,
                  metric="cos", pau_cfg=None, max_episodes=None, standardize_first=True):
    """Return dict with per-episode correctness and per-query confidence/labels."""
    classes, sup, qry = manifest
    n = len(classes) if max_episodes is None else min(max_episodes, len(classes))
    n_way, k = sup.shape[1], sup.shape[2]
    q = qry.shape[2]
    yq = np.repeat(np.arange(n_way), q)
    correct_ep, conf_all, corr_all = [], [], []
    for e in range(n):
        S, Q = gather_episode(feats, sup[e], qry[e])
        zS, zQ = apply_pipeline(S, Q, whitening, rho, head, standardize_first=standardize_first)
        if pau_cfg is not None:
            logits = pau(zS, zQ, metric=metric, T=pau_cfg.get("T", 3), tau=pau_cfg.get("tau", 0.1),
                         gate=pau_cfg.get("gate", True))
        else:
            logits = logits_vs_protos(zS.mean(1), zQ, metric)
        pred = logits.argmax(1)
        corr = pred == yq
        correct_ep.append(float(corr.mean()))
        prob = softmax(logits)
        conf_all.append(prob.max(1))
        corr_all.append(corr)
    return {
        "per_episode": np.array(correct_ep, dtype=np.float32),
        "conf": np.concatenate(conf_all),
        "correct_q": np.concatenate(corr_all),
        "acc": float(np.mean(correct_ep)),
    }


def perclass_mahalanobis(zS, zQ, shrink=0.2):
    """Per-class Mahalanobis with shrinkage; K=5 makes the estimate degenerate on purpose."""
    n_way, k, d = zS.shape
    zQ = zQ.reshape(-1, d)
    logits = np.empty((len(zQ), n_way), dtype=np.float64)
    for c in range(n_way):
        x = zS[c].astype(np.float64)
        mu = x.mean(0)
        xc = x - mu
        cov = (xc.T @ xc) / max(1, k - 1)
        cov = (1 - shrink) * cov + shrink * (np.trace(cov) / d) * np.eye(d)
        L = np.linalg.cholesky(cov + 1e-6 * np.eye(d))
        sol = np.linalg.solve(L, (zQ - mu).T)
        logits[:, c] = -(sol ** 2).sum(0)
    return 10.0 * logits


def eval_manifest_perclass(feats, manifest, max_episodes=None):
    classes, sup, qry = manifest
    n = len(classes) if max_episodes is None else min(max_episodes, len(classes))
    n_way, k = sup.shape[1], sup.shape[2]
    q = qry.shape[2]
    yq = np.repeat(np.arange(n_way), q)
    correct_ep, conf_all, corr_all = [], [], []
    for e in range(n):
        S, Q = gather_episode(feats, sup[e], qry[e])
        zS, zQ = standardize(S, Q)
        logits = perclass_mahalanobis(zS, zQ)
        pred = logits.argmax(1)
        corr = pred == yq
        correct_ep.append(float(corr.mean()))
        conf_all.append(softmax(logits).max(1))
        corr_all.append(corr)
    return {
        "per_episode": np.array(correct_ep, dtype=np.float32),
        "conf": np.concatenate(conf_all),
        "correct_q": np.concatenate(corr_all),
        "acc": float(np.mean(correct_ep)),
    }


# ---------------------------------------------------------------- affine head
class AffineCalib(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.w = nn.Parameter(torch.ones(d))
        self.b = nn.Parameter(torch.zeros(d))

    def forward(self, x):
        return x * self.w + self.b


def train_affine(train_feats, manifest, n_way=5, k=5, q=10, steps=1000, lr=1e-2,
                 lam_coral=0.0, lam_var=0.0, seed=0, verbose=True):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    cls, sup, qry = manifest
    d = train_feats.shape[1]
    head = AffineCalib(d)
    opt = torch.optim.Adam(head.parameters(), lr=lr)
    for step in range(steps):
        e = int(rng.integers(0, len(cls)))
        S, Q = gather_episode(train_feats, sup[e], qry[e])
        zS, zQ = standardize(S, Q)
        n_way, k = zS.shape[0], zS.shape[1]
        yq = torch.arange(n_way).repeat_interleave(zQ.shape[1])
        zS_t = head(torch.from_numpy(zS))
        zQ_t = head(torch.from_numpy(zQ))
        pn = F.normalize(zS_t.mean(1), dim=1)
        logits = 10.0 * F.normalize(zQ_t.reshape(-1, d), dim=1) @ pn.t()
        loss = F.cross_entropy(logits, yq)

        if lam_coral > 0:
            Cs = torch.cov(zS_t.reshape(-1, d).T)
            Cq = torch.cov(zQ_t.reshape(-1, d).T)
            loss = loss + lam_coral * ((Cs - Cq) ** 2).sum() / (4 * d * d)

        if lam_var > 0:
            sw = torch.zeros((), dtype=torch.float32)
            mus = []
            for c in range(n_way):
                zc = zS_t[c]
                sw = sw + zc.var(0, unbiased=False).sum()
                mus.append(zc.mean(0))
            sb = torch.stack(mus).var(0, unbiased=False).sum() * n_way
            loss = loss + lam_var * sw / sb.clamp_min(1e-3)

        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(head.parameters(), 1.0)
        opt.step()
        if verbose and step % 500 == 0:
            print(f"    affine step {step} loss={loss.item():.4f}", flush=True)
    return head










