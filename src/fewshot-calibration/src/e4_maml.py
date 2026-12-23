"""E4: FOMAML baseline on the canonical 4-conv backbone, meta-batch gradient averaging."""
from __future__ import annotations

import argparse
import os
import time

import numpy as np
import torch
import torch.nn.functional as F
from torch.func import functional_call

from common import LOGS, SEED, jdump, seed_everything
from data import load_images, load_meta, sample_episode, test_transform, train_transform
from models import FourConvNet, count_params


def make_batch(images, sup, qry, rng_t=None):
    n_way, k = sup.shape
    q = qry.shape[1]
    ids = np.concatenate([sup.reshape(-1), qry.reshape(-1)])
    x = torch.from_numpy(np.ascontiguousarray(images[ids]))
    x = train_transform(x, rng_t) if rng_t is not None else test_transform(x)
    y = torch.from_numpy(np.concatenate([np.repeat(np.arange(n_way), k), np.repeat(np.arange(n_way), q)]))
    return x.contiguous(memory_format=torch.channels_last), y, n_way * k


def adapt(model, x_sup, y_sup, steps=3, lr=0.1):
    fp = {k: v for k, v in model.named_parameters()}
    for _ in range(steps):
        with torch.autocast("cpu", dtype=torch.bfloat16):
            loss = F.cross_entropy(functional_call(model, fp, (x_sup,)).float(), y_sup)
        g = torch.autograd.grad(loss, list(fp.values()))
        fp = {k: v - lr * gg for (k, v), gg in zip(fp.items(), g)}
    return fp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=1500)
    ap.add_argument("--meta-batch", type=int, default=4)
    ap.add_argument("--eval-episodes", type=int, default=800)
    ap.add_argument("--inner", type=int, default=3)
    ap.add_argument("--inner-lr", type=float, default=0.1)
    ap.add_argument("--outer-lr", type=float, default=3e-3)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--tag", default="fomaml")
    args = ap.parse_args()

    torch.set_num_threads(args.threads)
    seed_everything(SEED)
    rng = np.random.default_rng(SEED)
    rng_t = torch.Generator().manual_seed(SEED)

    images = load_images()
    meta = load_meta()
    classes = meta["splits"]["train"]["classes"]
    by_class = {int(c): np.array(v) for c, v in meta["splits"]["train"]["images_by_class"].items()}

    model = FourConvNet(32, num_classes=5).to(memory_format=torch.channels_last)
    model.train()
    print(f"FOMAML params={count_params(model)} steps={args.steps} meta_batch={args.meta_batch}", flush=True)
    opt = torch.optim.Adam(model.parameters(), lr=args.outer_lr)

    t0 = time.time()
    curve = {"step": [], "loss": []}
    run = 0.0
    for step in range(1, args.steps + 1):
        opt.zero_grad(set_to_none=True)
        losses = 0.0
        for _ in range(args.meta_batch):
            cls, sup, qry = sample_episode(rng, classes, by_class, 5, 5, 10)
            x, y, n_sup = make_batch(images, sup, qry, rng_t)
            fp = adapt(model, x[:n_sup], y[:n_sup], args.inner, args.inner_lr)
            with torch.autocast("cpu", dtype=torch.bfloat16):
                lq = F.cross_entropy(functional_call(model, fp, (x[n_sup:],)).float(), y[n_sup:])
            gq = torch.autograd.grad(lq, list(fp.values()))
            for p, g in zip(model.parameters(), gq):
                if p.grad is None:
                    p.grad = g.float().clone() / args.meta_batch
                else:
                    p.grad += g.float() / args.meta_batch
            losses += lq.item() / args.meta_batch
        torch.nn.utils.clip_grad_norm_(model.parameters(), 10.0)
        opt.step()

        run += losses
        if step % 50 == 0:
            curve["step"].append(step)
            curve["loss"].append(run / 50)
            run = 0.0
            print(f"step {step}/{args.steps} qloss={curve['loss'][-1]:.4f} {time.time() - t0:.0f}s", flush=True)

    torch.save(model.state_dict(), os.path.join(LOGS, f"{args.tag}.pt"))

    out = {"config": vars(args), "params": count_params(model), "curve": curve}
    for shot in ("5shot", "1shot"):
        man = np.load(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                   "data", "episodes", f"test_5way_{shot}.npz"))
        cls_m, sup_m, qry_m = man["classes"], man["support"], man["query"]
        n_eval = min(args.eval_episodes, len(cls_m))
        correct = []
        t1 = time.time()
        for e in range(n_eval):
            x, y, n_sup = make_batch(images, sup_m[e], qry_m[e], None)
            fp = adapt(model, x[:n_sup], y[:n_sup], args.inner, args.inner_lr)
            with torch.no_grad(), torch.autocast("cpu", dtype=torch.bfloat16):
                logits = functional_call(model, fp, (x[n_sup:],)).float()
            correct.append(float((logits.argmax(1) == y[n_sup:]).float().mean()))
            if e % 200 == 0:
                print(f"  eval {shot} {e}/{n_eval} {time.time() - t1:.0f}s", flush=True)
        out[f"test_5way_{shot}"] = float(np.mean(correct))
        out[f"per_episode_{shot}"] = correct
        print(f"FOMAML {shot} = {np.mean(correct) * 100:.2f}%", flush=True)

    jdump(out, os.path.join(LOGS, "fomaml_metrics.json"))


if __name__ == "__main__":
    main()
