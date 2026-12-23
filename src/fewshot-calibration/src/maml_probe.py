"""Quick probe: does FOMAML learn under different inner-loop settings? (diagnostic only)"""
from __future__ import annotations

import os
import sys

import numpy as np
import torch
import torch.nn.functional as F
from torch.func import functional_call

from common import SEED, seed_everything
from data import load_images, load_meta, sample_episode, train_transform
from models import FourConvNet


def make_batch(images, sup, qry, rng_t):
    n_way, k = sup.shape
    q = qry.shape[1]
    ids = np.concatenate([sup.reshape(-1), qry.reshape(-1)])
    x = torch.from_numpy(np.ascontiguousarray(images[ids]))
    x = train_transform(x, rng_t)
    y = torch.from_numpy(np.concatenate([np.repeat(np.arange(n_way), k), np.repeat(np.arange(n_way), q)]))
    return x.contiguous(memory_format=torch.channels_last), y, n_way * k


def run(inner_lr, inner_steps, outer_lr, steps=600, width=32):
    seed_everything(SEED)
    rng = np.random.default_rng(SEED)
    rng_t = torch.Generator().manual_seed(SEED)
    images = load_images()
    meta = load_meta()
    classes = meta["splits"]["train"]["classes"]
    by_class = {int(c): np.array(v) for c, v in meta["splits"]["train"]["images_by_class"].items()}
    model = FourConvNet(width, num_classes=5).to(memory_format=torch.channels_last)
    model.train()
    opt = torch.optim.Adam(model.parameters(), lr=outer_lr)
    hist = []
    for step in range(1, steps + 1):
        cls, sup, qry = sample_episode(rng, classes, by_class, 5, 5, 10)
        x, y, n_sup = make_batch(images, sup, qry, rng_t)
        xs, xq, ys, yq = x[:n_sup], x[n_sup:], y[:n_sup], y[n_sup:]
        fp = {k: v for k, v in model.named_parameters()}
        for _ in range(inner_steps):
            with torch.autocast("cpu", dtype=torch.bfloat16):
                loss = F.cross_entropy(functional_call(model, fp, (xs,)).float(), ys)
            g = torch.autograd.grad(loss, list(fp.values()))
            fp = {k: v - inner_lr * gg for (k, v), gg in zip(fp.items(), g)}
        with torch.autocast("cpu", dtype=torch.bfloat16):
            lq = F.cross_entropy(functional_call(model, fp, (xq,)).float(), yq)
        gq = torch.autograd.grad(lq, list(fp.values()))
        opt.zero_grad(set_to_none=True)
        for p, gg in zip(model.parameters(), gq):
            p.grad = gg.float()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 10.0)
        opt.step()
        if step % 100 == 0:
            with torch.no_grad():
                acc = (functional_call(model, fp, (xq,)).float().argmax(1) == yq).float().mean().item()
            hist.append((step, lq.item(), acc))
            print(f"  lr={inner_lr} steps={inner_steps} outer={outer_lr} | {step}: qloss={lq.item():.3f} acc={acc * 100:.1f}%", flush=True)
    return hist


if __name__ == "__main__":
    torch.set_num_threads(int(os.environ.get("DSH_THREADS", "6")))
    print("config A: lr 0.02 x2, outer 1e-3")
    run(0.02, 2, 1e-3, steps=600)
    print("config B: lr 0.1 x3, outer 3e-3")
    run(0.1, 3, 3e-3, steps=600)
