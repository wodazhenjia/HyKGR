"""E2: cache backbone features for every image (train/val/test)."""
from __future__ import annotations

import argparse
import os
import time

import numpy as np
import torch

from common import CACHE, jdump, seed_everything
from data import load_images, load_meta, test_transform
from models import ResNet12S


@torch.no_grad()
def extract(model, images, batch: int = 256, autocast: bool = True):
    n = len(images)
    feats = None
    t0 = time.time()
    for i in range(0, n, batch):
        x = torch.from_numpy(np.ascontiguousarray(images[i : i + batch]))
        x = test_transform(x).contiguous(memory_format=torch.channels_last)
        with torch.autocast("cpu", dtype=torch.bfloat16, enabled=autocast):
            f = model(x)
        f = f.float().numpy()
        if feats is None:
            feats = np.empty((n, f.shape[1]), dtype=np.float32)
        feats[i : i + f.shape[0]] = f
        if (i // batch) % 40 == 0:
            rate = (i + batch) / max(1e-6, time.time() - t0)
            print(f"  {i + batch}/{n}  {rate:.0f} img/s", flush=True)
    return feats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="resnet12s")
    ap.add_argument("--ckpt", default=None)
    ap.add_argument("--widths", default="32,80,160,320")
    args = ap.parse_args()

    torch.set_num_threads(16)
    seed_everything()
    images = load_images()
    meta = load_meta()

    model = ResNet12S(widths=tuple(int(w) for w in args.widths.split(",")))
    ckpt = args.ckpt or os.path.join(os.path.dirname(CACHE), "..", "results", "logs", "backbone_seed0.pt")
    ckpt = os.path.abspath(ckpt)
    model.load_state_dict(torch.load(ckpt, map_location="cpu"))
    model.eval().to(memory_format=torch.channels_last)

    t0 = time.time()
    feats = extract(model, images)
    np.save(os.path.join(CACHE, f"feats_{args.tag}.npy"), feats)
    jdump(
        {
            "tag": args.tag,
            "ckpt": ckpt,
            "n": int(feats.shape[0]),
            "dim": int(feats.shape[1]),
            "elapsed_s": round(time.time() - t0, 1),
            "splits": {k: {"offset": v["offset"], "n": v["n"]} for k, v in meta["splits"].items()},
        },
        os.path.join(CACHE, f"feats_{args.tag}.json"),
    )
    print(f"saved feats {feats.shape} in {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
