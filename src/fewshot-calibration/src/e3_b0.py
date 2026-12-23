"""E3: plain supervised ResNet12-S (non-episodic) as the naive baseline B0, plus B0' ridge probe."""
from __future__ import annotations

import argparse
import json
import os
import time

import numpy as np
import torch
import torch.nn.functional as F

from common import CACHE, LOGS, SEED, jdump, seed_everything
from data import load_images, load_meta, test_transform, train_transform
from models import ResNet12S, count_params


def ridge_predict(xs: np.ndarray, ys: np.ndarray, xq: np.ndarray, lam: float = 1.0):
    """Closed-form ridge on support (5-way, k-shot) -> predictions for query."""
    n_way, k, d = xs.shape
    y = np.eye(n_way, dtype=np.float64)[ys.reshape(-1)]
    X = xs.reshape(-1, d).astype(np.float64)
    A = X.T @ X + lam * np.eye(d)
    W = np.linalg.solve(A, X.T @ y)
    logits = xq.astype(np.float64) @ W
    return logits.argmax(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-class", type=int, default=120)
    ap.add_argument("--epochs", type=int, default=5)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--tag", default="b0")
    ap.add_argument("--threads", type=int, default=16)
    args = ap.parse_args()

    torch.set_num_threads(args.threads)
    seed_everything(SEED)
    rng = np.random.default_rng(SEED)
    rng_t = torch.Generator().manual_seed(SEED)

    images = load_images()
    meta = load_meta()
    train = meta["splits"]["train"]
    classes = train["classes"]
    n_way = len(classes)
    by_class = {int(c): np.array(v)[: args.per_class] for c, v in train["images_by_class"].items()}

    model = ResNet12S(num_classes=n_way).to(memory_format=torch.channels_last)
    print(f"B0 params={count_params(model)} classes={n_way} per_class={args.per_class} epochs={args.epochs}", flush=True)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=5e-4)

    steps_per_epoch = (n_way * args.per_class) // args.batch
    t0 = time.time()
    hist = []
    for epoch in range(args.epochs):
        idx_all = rng.permutation(n_way * args.per_class)
        run = 0.0
        for s in range(steps_per_epoch):
            sel = idx_all[s * args.batch : (s + 1) * args.batch]
            ids, ys = [], []
            for j in sel:
                c = classes[j // args.per_class]
                ids.append(by_class[c][j % args.per_class])
                ys.append(j // args.per_class)
            x = torch.from_numpy(np.ascontiguousarray(images[np.array(ids)]))
            x = train_transform(x, rng_t).contiguous(memory_format=torch.channels_last)
            y = torch.from_numpy(np.array(ys, dtype=np.int64))
            opt.zero_grad(set_to_none=True)
            with torch.autocast("cpu", dtype=torch.bfloat16):
                loss = F.cross_entropy(model(x), y)
            loss.backward()
            opt.step()
            run += loss.item()
        acc = None
        # quick train-batch accuracy
        with torch.no_grad(), torch.autocast("cpu", dtype=torch.bfloat16):
            pred = model(x).argmax(1)
        acc = (pred == y).float().mean().item()
        hist.append({"epoch": epoch + 1, "loss": run / steps_per_epoch, "batch_acc": acc})
        print(f"epoch {epoch + 1}/{args.epochs} loss={run / steps_per_epoch:.3f} batch_acc={acc:.3f} {time.time() - t0:.0f}s", flush=True)

    torch.save(model.state_dict(), os.path.join(LOGS, f"{args.tag}.pt"))
    model.eval()

    # cache test-split features for episode evaluation
    test = meta["splits"]["test"]
    t_ids = np.arange(test["offset"], test["offset"] + test["n"])
    feats = np.empty((len(t_ids), model.out_dim), dtype=np.float32)
    with torch.no_grad():
        for i in range(0, len(t_ids), 256):
            x = torch.from_numpy(np.ascontiguousarray(images[t_ids[i : i + 256]]))
            x = test_transform(x).contiguous(memory_format=torch.channels_last)
            with torch.autocast("cpu", dtype=torch.bfloat16):
                f = model(x, return_features=True)
            feats[i : i + f.shape[0]] = f.float().numpy()
    np.save(os.path.join(CACHE, "feats_b0.npy"), feats)

    # episode evaluation: nearest centroid + ridge probe
    man = np.load(os.path.join(os.path.dirname(CACHE), "episodes", "test_5way_5shot.npz"))
    cls, sup, qry = man["classes"], man["support"], man["query"]
    off = test["offset"]
    n_ep = len(cls)
    correct_nc, correct_ridge = [], []
    # map global image id -> local index in feats
    for e in range(n_ep):
        ls = sup[e] - off
        lq = qry[e] - off
        xs = feats[ls.reshape(-1)].reshape(len(cls[e]), sup.shape[2], -1)
        xq = feats[lq.reshape(-1)]
        yq = np.repeat(np.arange(len(cls[e])), qry.shape[2])
        protos = xs.mean(axis=1)
        d = ((xq[:, None, :] - protos[None]) ** 2).sum(-1)
        correct_nc.append(float((d.argmin(1) == yq).mean()))
        pred = ridge_predict(xs, np.arange(len(cls[e])), xq)
        correct_ridge.append(float((pred == yq).mean()))

    out = {
        "config": vars(args),
        "history": hist,
        "params": count_params(model),
        "test_5way_5shot_nearest_centroid": float(np.mean(correct_nc)),
        "test_5way_5shot_ridge": float(np.mean(correct_ridge)),
        "per_episode_nc": correct_nc,
        "per_episode_ridge": correct_ridge,
    }
    jdump(out, os.path.join(LOGS, "b0_metrics.json"))
    print(
        f"B0 test 5w5s: nearest-centroid={np.mean(correct_nc) * 100:.2f}%  ridge={np.mean(correct_ridge) * 100:.2f}%",
        flush=True,
    )


if __name__ == "__main__":
    main()

