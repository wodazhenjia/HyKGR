"""Data loading, augmentation, episode sampling."""
from __future__ import annotations

import json
import os

import numpy as np
import torch
import torch.nn.functional as F

from common import DATA, EPISODES, IMG_SIZE, MEAN, STD

_MEAN_T = torch.tensor(MEAN).view(1, 3, 1, 1)
_STD_T = torch.tensor(STD).view(1, 3, 1, 1)


def load_images(mmap: bool = True) -> np.ndarray:
    """uint8 array [N,3,84,84]."""
    return np.load(os.path.join(DATA, "mini_imagenet_84.npy"), mmap_mode="r" if mmap else None)


def load_meta() -> dict:
    with open(os.path.join(DATA, "meta.json"), "r", encoding="utf-8") as f:
        return json.load(f)


def normalize(x_uint8: torch.Tensor) -> torch.Tensor:
    x = x_uint8.to(torch.float32).div_(255.0)
    return (x - _MEAN_T) / _STD_T


def test_transform(x_uint8: torch.Tensor) -> torch.Tensor:
    """Resize(92) + CenterCrop(84). x: uint8 [B,3,H,W]."""
    if x_uint8.shape[-1] != 92:
        x = F.interpolate(x_uint8.float(), size=(92, 92), mode="bilinear", align_corners=False)
    else:
        x = x_uint8.float()
    top = (92 - IMG_SIZE) // 2
    x = x[:, :, top : top + IMG_SIZE, top : top + IMG_SIZE]
    x = x.to(torch.uint8)
    return normalize(x)


def train_transform(x_uint8: torch.Tensor, rng: torch.Generator) -> torch.Tensor:
    """RandomResizedCrop(scale 0.5-1.0, ratio 3/4-4/3) + HFlip + ColorJitter(0.4). x: uint8 [B,3,84,84]."""
    b, _, h, w = x_uint8.shape
    out = torch.empty(b, 3, IMG_SIZE, IMG_SIZE, dtype=torch.uint8)
    flip = torch.rand(b, generator=rng) < 0.5
    for i in range(b):
        area = h * w * float(torch.empty(1).uniform_(0.5, 1.0, generator=rng))
        logr = float(torch.empty(1).uniform_(np.log(3 / 4), np.log(4 / 3), generator=rng))
        ratio = float(np.exp(logr))
        cw = int(round(np.sqrt(area * ratio)))
        ch = int(round(np.sqrt(area / ratio)))
        cw, ch = min(cw, w), min(ch, h)
        x0 = int(torch.randint(0, w - cw + 1, (1,), generator=rng))
        y0 = int(torch.randint(0, h - ch + 1, (1,), generator=rng))
        crop = x_uint8[i : i + 1, :, y0 : y0 + ch, x0 : x0 + cw].float()
        crop = F.interpolate(crop, size=(IMG_SIZE, IMG_SIZE), mode="bilinear", align_corners=False)
        out[i] = crop[0].to(torch.uint8)
    if flip.any():
        out[flip] = torch.flip(out[flip], dims=[3])

    # colour jitter: brightness / contrast / saturation (no hue, keeps it cheap)
    xf = out.float().div_(255.0)
    for i in range(b):
        bf = 1.0 + float(torch.empty(1).uniform_(-0.4, 0.4, generator=rng))
        cf = 1.0 + float(torch.empty(1).uniform_(-0.4, 0.4, generator=rng))
        sf = 1.0 + float(torch.empty(1).uniform_(-0.4, 0.4, generator=rng))
        img = xf[i] * bf
        gray = img.mean(dim=0, keepdim=True)
        img = gray + (img - gray) * sf
        m = img.mean()
        img = (img - m) * cf + m
        xf[i] = img.clamp_(0.0, 1.0)
    xu = xf.mul_(255.0).round_().clamp_(0, 255).to(torch.uint8)
    return normalize(xu)


def sample_episode(rng: np.random.Generator, classes, images_by_class, n_way, k_shot, q_query):
    """Return (classes [N], support ids [N,K], query ids [N,Q])."""
    cls = rng.choice(classes, size=n_way, replace=False)
    sup = np.empty((n_way, k_shot), dtype=np.int64)
    qry = np.empty((n_way, q_query), dtype=np.int64)
    for j, c in enumerate(cls):
        pool = images_by_class[int(c)]
        pick = rng.choice(pool, size=k_shot + q_query, replace=False)
        sup[j] = pick[:k_shot]
        qry[j] = pick[k_shot:]
    return cls.astype(np.int64), sup, qry


def make_manifest(path: str, classes, images_by_class, n_way, k_shot, q_query, n_episodes, seed):
    rng = np.random.default_rng(seed)
    cls = np.empty((n_episodes, n_way), dtype=np.int64)
    sup = np.empty((n_episodes, n_way, k_shot), dtype=np.int64)
    qry = np.empty((n_episodes, n_way, q_query), dtype=np.int64)
    for e in range(n_episodes):
        c, s, q = sample_episode(rng, classes, images_by_class, n_way, k_shot, q_query)
        cls[e], sup[e], qry[e] = c, s, q
    np.savez_compressed(path, classes=cls, support=sup, query=qry)
    return path


def load_manifest(path: str):
    z = np.load(path)
    return z["classes"], z["support"], z["query"]
