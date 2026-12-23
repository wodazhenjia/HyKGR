"""E0: throughput calibration -> budget.json (episode counts, fallback tier)."""
from __future__ import annotations

import json
import os
import time

import torch

from common import LOGS, SEED, jdump, seed_everything
from models import FourConvNet, ResNet12S, count_params

TRAIN_BOX_S = 28 * 60
B0_BOX_S = 12 * 60
MAML_BOX_S = 20 * 60
CACHE_BOX_S = 8 * 60
IMGS_PER_EPISODE = 5 * (5 + 10)


def timeit(fn, warmup=3, iters=8):
    for _ in range(warmup):
        fn()
    if torch.cuda.is_available():
        torch.cuda.synchronize()
    t0 = time.time()
    for _ in range(iters):
        fn()
    return (time.time() - t0) / iters


def bench_train_step(model, opt, batch, autocast: bool):
    x = torch.randn(batch, 3, 84, 84).contiguous(memory_format=torch.channels_last)
    y = torch.randint(0, 5, (batch,))
    model = model.to(memory_format=torch.channels_last)

    def step():
        opt.zero_grad(set_to_none=True)
        ctx = torch.autocast("cpu", dtype=torch.bfloat16) if autocast else torch.enable_grad()
        with ctx:
            f = model(x)
            logits = f @ f.t()
            loss = torch.nn.functional.cross_entropy(logits, y)
        loss.backward()
        opt.step()

    return timeit(step)


def bench_infer(model, batch=256, autocast=True):
    x = torch.randn(batch, 3, 84, 84).contiguous(memory_format=torch.channels_last)
    model.eval().to(memory_format=torch.channels_last)

    def run():
        with torch.no_grad(), torch.autocast("cpu", dtype=torch.bfloat16, enabled=autocast):
            model(x)

    dt = timeit(run, warmup=2, iters=5)
    return batch / dt  # img/s


def main():
    seed_everything(SEED)
    torch.set_num_threads(int(os.environ.get("DSH_THREADS", "16")))
    out = {"threads": torch.get_num_threads(), "torch": torch.__version__}

    model = ResNet12S()
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3)
    t_bf16 = bench_train_step(model, opt, IMGS_PER_EPISODE, True)
    t_fp32 = bench_train_step(ResNet12S(), torch.optim.AdamW(ResNet12S().parameters(), lr=1e-3), 32, False)
    out["train_step_75img_bf16_s"] = round(t_bf16, 3)
    out["train_step_32img_fp32_s"] = round(t_fp32, 3)
    out["params"] = count_params(model)

    infer_bf16 = bench_infer(ResNet12S(), autocast=True)
    infer_fp32 = bench_infer(ResNet12S(), autocast=False)
    out["infer_img_s_bf16"] = round(infer_bf16, 1)
    out["infer_img_s_fp32"] = round(infer_fp32, 1)

    # B0 supervised step (batch 64)
    b0 = ResNet12S(num_classes=64)
    b0opt = torch.optim.AdamW(b0.parameters(), lr=1e-3)
    out["b0_step_64img_bf16_s"] = round(bench_train_step(b0, b0opt, 64, True), 3)

    # MAML episode (4conv-32): inner 2 steps on 25 support + outer on 75 query
    m = FourConvNet(32, num_classes=5)
    inner_opt = torch.optim.SGD(m.parameters(), lr=0.02)

    def maml_step():
        sup = torch.randn(25, 3, 84, 84).contiguous(memory_format=torch.channels_last)
        qry = torch.randn(75, 3, 84, 84).contiguous(memory_format=torch.channels_last)
        ys = torch.randint(0, 5, (25,))
        yq = torch.randint(0, 5, (75,))
        m.zero_grad(set_to_none=True)
        with torch.autocast("cpu", dtype=torch.bfloat16):
            for _ in range(2):
                loss = torch.nn.functional.cross_entropy(m(sup), ys)
                grads = torch.autograd.grad(loss, list(m.parameters()), create_graph=False)
                for p, g in zip(m.parameters(), grads):
                    p.data.add_(g, alpha=-0.02)
            qloss = torch.nn.functional.cross_entropy(m(qry), yq)
        qloss.backward()

    out["maml_episode_s"] = round(timeit(maml_step, warmup=2, iters=5), 3)

    # ---- decisions ----
    t = out["train_step_75img_bf16_s"]
    tier = "L0"
    widths = [32, 80, 160, 320]
    if t > 4.5:
        tier = "L3"
    elif t > 3.0:
        tier = "L2"
        widths = [32, 64, 128, 256]
    usable = TRAIN_BOX_S * 0.93
    n_ep = int(min(1200, max(200, usable // t)))
    out["fallback_tier"] = tier
    out["widths"] = widths
    out["n_episodes"] = n_ep

    n_img_per_ep = IMGS_PER_EPISODE
    out["b0_batches_fit"] = int(B0_BOX_S * 0.9 // out["b0_step_64img_bf16_s"])
    out["maml_steps_fit"] = int(MAML_BOX_S * 0.9 // out["maml_episode_s"])
    out["cache_seconds_60k"] = round(60000 / out["infer_img_s_bf16"], 1)

    jdump(out, os.path.join(LOGS, "budget.json"))
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
