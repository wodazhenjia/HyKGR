"""Backbones: ResNet12-S (few-shot standard shape, reduced width) and 4-conv (MAML)."""
from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F


class Block(nn.Module):
    """CloserLook-style residual block: 3x3 -> 3x3 -> 1x1, downsample at the end."""

    def __init__(self, cin: int, cout: int):
        super().__init__()
        self.conv1 = nn.Conv2d(cin, cout, 3, padding=1, bias=False)
        self.bn1 = nn.BatchNorm2d(cout)
        self.conv2 = nn.Conv2d(cout, cout, 3, padding=1, bias=False)
        self.bn2 = nn.BatchNorm2d(cout)
        self.conv3 = nn.Conv2d(cout, cout, 1, bias=False)
        self.bn3 = nn.BatchNorm2d(cout)
        self.short = (
            nn.Identity()
            if cin == cout
            else nn.Sequential(nn.Conv2d(cin, cout, 1, bias=False), nn.BatchNorm2d(cout))
        )
        self.pool = nn.AvgPool2d(2)
        self.relu = nn.ReLU(inplace=True)

    def forward(self, x):
        out = self.relu(self.bn1(self.conv1(x)))
        out = self.relu(self.bn2(self.conv2(out)))
        out = self.bn3(self.conv3(out))
        out = out + self.short(x)
        out = self.relu(out)
        return self.pool(out)


class ResNet12S(nn.Module):
    """4 blocks x 3 convs = 12 conv layers. widths (32,80,160,320), GAP -> 320-d."""

    def __init__(self, widths=(32, 80, 160, 320), num_classes: int = 0):
        super().__init__()
        self.stem = nn.Sequential(
            nn.Conv2d(3, widths[0], 3, padding=1, bias=False),
            nn.BatchNorm2d(widths[0]),
            nn.ReLU(inplace=True),
        )
        blocks = []
        cin = widths[0]
        for w in widths:
            blocks.append(Block(cin, w))
            cin = w
        self.blocks = nn.Sequential(*blocks)
        self.out_dim = widths[-1]
        self.classifier = nn.Linear(self.out_dim, num_classes) if num_classes else None

    def forward(self, x, return_features: bool = False):
        x = self.stem(x)
        x = self.blocks(x)
        f = F.adaptive_avg_pool2d(x, 1).flatten(1)
        if return_features or self.classifier is None:
            return f
        return self.classifier(f)


class FourConvNet(nn.Module):
    """Canonical MAML backbone: 4 x (conv3x3 + BN + ReLU + maxpool2)."""

    def __init__(self, width: int = 32, num_classes: int = 0):
        super().__init__()
        layers = []
        cin = 3
        for _ in range(4):
            layers += [
                nn.Conv2d(cin, width, 3, padding=1, bias=False),
                nn.BatchNorm2d(width),
                nn.ReLU(inplace=True),
                nn.MaxPool2d(2),
            ]
            cin = width
        self.body = nn.Sequential(*layers)
        self.out_dim = width
        self.classifier = nn.Linear(width, num_classes) if num_classes else None

    def forward(self, x):
        x = self.body(x)
        f = F.adaptive_avg_pool2d(x, 1).flatten(1)
        if self.classifier is None:
            return f
        return self.classifier(f)


def count_params(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def cosine_logits(feats: torch.Tensor, protos: torch.Tensor, scale: float = 10.0) -> torch.Tensor:
    """feats [N,d], protos [C,d] -> logits [N,C] with cosine similarity * scale."""
    f = F.normalize(feats, dim=1)
    p = F.normalize(protos, dim=1)
    return scale * (f @ p.t())


def protos_from_support(feats: torch.Tensor, ys: torch.Tensor, n_way: int) -> torch.Tensor:
    d = feats.shape[1]
    protos = torch.zeros(n_way, d, dtype=feats.dtype, device=feats.device)
    counts = torch.zeros(n_way, dtype=feats.dtype, device=feats.device)
    protos.index_add_(0, ys, feats)
    counts.index_add_(0, ys, torch.ones_like(ys, dtype=feats.dtype))
    return protos / counts.clamp_min(1).unsqueeze(1)
