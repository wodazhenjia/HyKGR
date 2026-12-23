"""Decode parquet shards into a single uint8 [N,3,84,84] array + meta.json."""
from __future__ import annotations

import io
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pyarrow.parquet as pq
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
DATA = os.path.join(ROOT, "data")
SIZE = 84


def decode_one(item) -> np.ndarray:
    b = item["bytes"] if isinstance(item, dict) else item
    im = Image.open(io.BytesIO(b)).convert("RGB").resize((SIZE, SIZE), Image.BILINEAR)
    return np.asarray(im, dtype=np.uint8).transpose(2, 0, 1)


def process_split(files, pool: ThreadPoolExecutor):
    arrays, labels = [], []
    for fp in files:
        pf = pq.ParquetFile(fp)
        n = pf.metadata.num_rows
        print(f"  {os.path.basename(fp)} rows={n}", flush=True)
        for batch in pf.iter_batches(batch_size=512, columns=["image", "label"]):
            imgs = batch.column(0).to_pylist()
            labs = batch.column(1).to_numpy(zero_copy_only=False)
            decoded = list(pool.map(decode_one, imgs))
            arrays.append(np.stack(decoded))
            labels.append(np.asarray(labs, dtype=np.int64))
    return np.concatenate(arrays), np.concatenate(labels)


def main():
    groups = {"train": [], "val": [], "test": []}
    for fn in sorted(os.listdir(RAW)):
        if not fn.endswith(".parquet"):
            continue
        split = "val" if fn.startswith("validation") else ("test" if fn.startswith("test") else "train")
        groups[split].append(os.path.join(RAW, fn))

    all_x, all_y, split_ids = [], [], {}
    offset = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for split in ("train", "val", "test"):
            print(f"[{split}]", flush=True)
            x, y = process_split(groups[split], pool)
            ulab = np.unique(y)
            print(f"  images={len(x)} classes={len(ulab)} label range=({ulab.min()},{ulab.max()})", flush=True)
            remap = {int(old): i for i, old in enumerate(ulab)}
            y = np.array([remap[int(v)] for v in y], dtype=np.int64)
            all_x.append(x)
            all_y.append(y)
            split_ids[split] = {"offset": offset, "n": int(len(x)), "n_classes": int(len(ulab))}
            offset += len(x)

    x = np.concatenate(all_x)
    y = np.concatenate(all_y).astype(np.int64)
    print(f"total {x.shape} {x.dtype} labels {y.shape}", flush=True)

    # per-class image ids (global indices), class ids are per-split
    meta_splits = {}
    for split in ("train", "val", "test"):
        off, n = split_ids[split]["offset"], split_ids[split]["n"]
        ys = y[off : off + n]
        classes = sorted(int(c) for c in np.unique(ys))
        by_class = {c: (np.nonzero(ys == c)[0] + off).tolist() for c in classes}
        counts = {c: len(v) for c, v in by_class.items()}
        bad = {c: k for c, k in counts.items() if k != 600}
        print(f"[{split}] classes={len(classes)} per-class counts={set(counts.values())} bad={bad}", flush=True)
        meta_splits[split] = {"offset": off, "n": n, "classes": classes, "images_by_class": by_class}

    np.save(os.path.join(DATA, "mini_imagenet_84.npy"), x)
    with open(os.path.join(DATA, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(
            {
                "size": SIZE,
                "n": int(len(x)),
                "source": "GATE-engine/mini_imagenet (hf-mirror)",
                "splits": meta_splits,
            },
            f,
            ensure_ascii=False,
        )
    print("saved data/mini_imagenet_84.npy and data/meta.json", flush=True)

    # contact sheet for eyeballing
    rng = np.random.default_rng(0)
    idx = rng.choice(len(x), 64, replace=False)
    from PIL import ImageDraw

    sheet = Image.new("RGB", (8 * SIZE, 8 * SIZE))
    for k, i in enumerate(idx):
        im = Image.fromarray(x[i].transpose(1, 2, 0))
        sheet.paste(im, ((k % 8) * SIZE, (k // 8) * SIZE))
    sheet = sheet.resize((8 * SIZE * 2, 8 * SIZE * 2), Image.NEAREST)
    sheet.save(os.path.join(DATA, "sanity_contact_sheet.png"))
    print("saved data/sanity_contact_sheet.png", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        import traceback

        traceback.print_exc()
        sys.exit(1)

