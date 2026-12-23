"""Download GATE-engine/mini_imagenet parquet shards from hf-mirror, resumable via HTTP Range."""
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = "https://hf-mirror.com/datasets/GATE-engine/mini_imagenet/resolve/main/data"
FILES = [
    "train-00000-of-00006-c7140eef5412dc9b.parquet",
    "train-00001-of-00006-cca25eb9a700a98a.parquet",
    "train-00002-of-00006-361ce01fe69ee584.parquet",
    "train-00003-of-00006-0d3c2a1a8099d74e.parquet",
    "train-00004-of-00006-cc1185f5721ab207.parquet",
    "train-00005-of-00006-b275fae4d289bd66.parquet",
    "validation-00000-of-00002-d9e5dc4f127ac79e.parquet",
    "validation-00001-of-00002-7f75e124744adcea.parquet",
    "test-00000-of-00002-a07875a8dd83cc9a.parquet",
    "test-00001-of-00002-5ef02806b1ca244c.parquet",
]
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "raw")


def head_size(url: str) -> int:
    req = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(req, timeout=30) as r:
        return int(r.headers["Content-Length"])


def fetch(name: str, retries: int = 40):
    url = f"{BASE}/{name}"
    total = head_size(url)
    dst = os.path.join(OUT, name)
    tmp = dst + ".part"
    if os.path.exists(dst) and os.path.getsize(dst) == total:
        return name, total, 0.0
    t0 = time.time()
    stall = 0
    for _ in range(retries):
        have = os.path.getsize(tmp) if os.path.exists(tmp) else 0
        if have >= total:
            break
        before = have
        try:
            req = urllib.request.Request(url, headers={"Range": f"bytes={have}-"})
            with urllib.request.urlopen(req, timeout=60) as r:
                status = getattr(r, "status", 200)
                mode = "ab" if status == 206 else "wb"
                if mode == "wb":
                    have = 0
                with open(tmp, mode) as f:
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk)
                        have += len(chunk)
                        if have >= total:
                            break
        except Exception:  # noqa: BLE001
            pass
        if have <= before:
            stall += 1
            time.sleep(min(30, 2 * stall))
        else:
            stall = 0
    if os.path.exists(tmp) and os.path.getsize(tmp) == total:
        os.replace(tmp, dst)
        return name, total, time.time() - t0
    raise IOError(f"{name}: got {os.path.getsize(tmp) if os.path.exists(tmp) else 0}/{total}")


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    total = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(fetch, n) for n in FILES]
        for fut in as_completed(futs):
            name, size, dt = fut.result()
            total += size
            print(f"[{time.time() - t0:7.1f}s] {name} {size / 1e6:.1f}MB {dt:.0f}s", flush=True)
    print(f"TOTAL {total / 1e9:.2f} GB in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print("FAILED:", e, file=sys.stderr)
        sys.exit(1)
