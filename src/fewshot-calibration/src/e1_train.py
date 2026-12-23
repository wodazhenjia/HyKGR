"""E1: episodic training of ResNet12-S with ProtoNet CE loss (bf16, CPU)."""
from __future__ import annotations

import argparse
import json
import math
import os
import time

import numpy as np
import torch
import torch.nn.functional as F

from common import CACHE, LOGS, SEED, jdump, seed_everything, setup_matplotlib
from data import (
    load_images,
    load_meta,
    sample_episode,
    test_transform,
    train_transform,
)
from models import ResNet12S, cosine_logits, count_params, protos_from_support


def build_batch(images, sup_ids, qry_ids, rng_t, train: bool):
    """sup_ids [N,K], qry_ids [N,Q] -> x [N*(K+Q),3,H,W], y [N*(K+Q)]"""
    ids = np.concatenate([sup_ids.reshape(-1), qry_ids.reshape(-1)])
    n_way, k = sup_ids.shape
    q = qry_ids.shape[1]
    y = np.concatenate([np.repeat(np.arange(n_way), k), np.repeat(np.arange(n_way), q)])
    x = torch.from_numpy(np.ascontiguousarray(images[ids]))
    if train:
        x = train_transform(x, rng_t)
    else:
        x = test_transform(x)
    return x.contiguous(memory_format=torch.channels_last), torch.from_numpy(y)


@torch.no_grad()
def evaluate(model, images, manifest, n_episodes: int, use_autocast=True):
    model.eval()
    classes, sup, qry = manifest
    correct = []
    for e in range(n_episodes):
        n_way = classes.shape[1]
        k = sup.shape[2]
        q = qry.shape[2]
        x, y = build_batch(images, sup[e], qry[e], None, train=False)
        with torch.autocast("cpu", dtype=torch.bfloat16, enabled=use_autocast):
            f = model(x)
        f = f.float()
        f_sup, f_q = f[: n_way * k], f[n_way * k :]
        protos = protos_from_support(f_sup, y[: n_way * k], n_way)
        logits = cosine_logits(f_q, protos)
        pred = logits.argmax(1)
        correct.append((pred == y[n_way * k :]).float().mean().item())
    model.train()
    return float(np.mean(correct)), np.array(correct, dtype=np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=1800)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--tag", type=str, default="seed0")
    ap.add_argument("--widths", type=str, default="32,80,160,320")
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--wd", type=float, default=5e-4)
    ap.add_argument("--threads", type=int, default=16)
    ap.add_argument("--resume", type=str, default=None)
    args = ap.parse_args()

    torch.set_num_threads(args.threads)
    seed_everything(args.seed)
    rng = np.random.default_rng(args.seed)
    rng_t = torch.Generator().manual_seed(args.seed)

    images = load_images()
    meta = load_meta()
    train_classes = meta["splits"]["train"]["classes"]
    images_by_class = {int(c): np.array(v) for c, v in meta["splits"]["train"]["images_by_class"].items()}
    val_manifest = np.load(os.path.join(os.path.dirname(CACHE), "episodes", "val_5way_5shot.npz"))
    val_manifest = (val_manifest["classes"], val_manifest["support"], val_manifest["query"])

    widths = tuple(int(w) for w in args.widths.split(","))
    model = ResNet12S(widths=widths).to(memory_format=torch.channels_last)
    if args.resume:
        model.load_state_dict(torch.load(args.resume, map_location="cpu"))
        print(f"resumed from {args.resume}", flush=True)
    print(f"params={count_params(model)} widths={widths} episodes={args.episodes}", flush=True)

    decay, no_decay = [], []
    for n, p in model.named_parameters():
        (no_decay if p.ndim <= 1 else decay).append(p)
    opt = torch.optim.AdamW(
        [{"params": decay, "weight_decay": args.wd}, {"params": no_decay, "weight_decay": 0.0}], lr=args.lr
    )
    warmup = 100

    curve = {"episode": [], "loss": [], "probe": []}
    best_acc = -1.0
    t_start = time.time()
    run_loss = 0.0
    probe_at = {int(args.episodes * 0.3), int(args.episodes * 0.6), args.episodes}

    for ep in range(1, args.episodes + 1):
        lr = args.lr * (ep / warmup if ep < warmup else 0.5 * (1 + math.cos(math.pi * (ep - warmup) / max(1, args.episodes - warmup))))
        for g in opt.param_groups:
            g["lr"] = lr

        cls, sup, qry = sample_episode(rng, train_classes, images_by_class, 5, 5, 10)
        x, y = build_batch(images, sup, qry, rng_t, train=True)
        n_way, k = sup.shape

        opt.zero_grad(set_to_none=True)
        with torch.autocast("cpu", dtype=torch.bfloat16):
            f = model(x)
            f_sup, f_q = f[: n_way * k], f[n_way * k :]
            protos = protos_from_support(f_sup.float(), y[: n_way * k], n_way)
            logits = cosine_logits(f_q.float(), protos)
            loss = F.cross_entropy(logits, y[n_way * k :])
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
        opt.step()

        run_loss += loss.item()
        if ep % 50 == 0:
            curve["episode"].append(ep)
            curve["loss"].append(run_loss / 50)
            run_loss = 0.0
            print(f"ep {ep}/{args.episodes} loss={curve['loss'][-1]:.4f} lr={lr:.5f} {time.time() - t_start:.0f}s", flush=True)

        if ep in probe_at:
            acc, _ = evaluate(model, images, val_manifest, 50)
            curve["probe"].append({"episode": ep, "val_acc": acc})
            if acc > best_acc:
                best_acc = acc
                torch.save(model.state_dict(), os.path.join(LOGS, f"backbone_{args.tag}_best.pt"))
            print(f"  probe@{ep}: val 5w5s acc = {acc * 100:.2f}%  ({time.time() - t_start:.0f}s)", flush=True)

    torch.save(model.state_dict(), os.path.join(LOGS, f"backbone_{args.tag}.pt"))
    jdump({"config": vars(args), "curve": curve, "elapsed_s": time.time() - t_start}, os.path.join(LOGS, f"curve_{args.tag}.json"))

    # final val probe on 200 episodes
    acc, per_ep = evaluate(model, images, val_manifest, 200)
    jdump({"val_acc_200ep": acc}, os.path.join(LOGS, f"val_final_{args.tag}.json"))
    print(f"FINAL val 5w5s (200 ep) = {acc * 100:.2f}%  total {time.time() - t_start:.0f}s", flush=True)


if __name__ == "__main__":
    main()


