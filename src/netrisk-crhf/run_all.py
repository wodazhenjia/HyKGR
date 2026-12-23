"""一键复现全部实验与交付物。

用法：
    python run_all.py              # 全流程（实验 → 图表 → 报告 → PPT）
    python run_all.py --skip-ppt   # 跳过 PPT
    python run_all.py --only E6    # 只跑某个实验

流程
----
1. 校验数据（NSL-KDD 是否就位；NVD 是否有缓存，缺失则抓取）
2. 运行 E1–E7 实验，写出 results/tables/*.csv 与 results/figures/*.png
3. 用实验结果生成 Word 报告与答辩 PPT
4. 打印关键指标摘要，便于人工核对

整个流程固定随机种子，重复运行结果完全一致（浮点运算在相同平台下逐位可复现）。
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def _run(desc: str, cmd: list[str]) -> bool:
    print(f"\n{'=' * 70}\n▶ {desc}\n{'=' * 70}", flush=True)
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=str(ROOT))
    dt = time.perf_counter() - t0
    ok = proc.returncode == 0
    print(f"{'✓' if ok else '✗'} {desc}（{dt:.1f}s）", flush=True)
    return ok


def check_data() -> None:
    raw = ROOT / "data" / "raw"
    need = ["KDDTrain+.txt", "KDDTest+.txt"]
    missing = [n for n in need if not (raw / n).exists()]
    if missing:
        print("⚠ 缺少 NSL-KDD 数据文件：" + ", ".join(missing))
        print("  请把 KDDTrain+.txt / KDDTest+.txt 放到 data/raw/ 下，")
        print("  或运行：python -m src.evidence.fetch_nvd 之外的自备下载脚本。")
    cache = ROOT / "data" / "cache" / "nvd_cves.json"
    if not cache.exists():
        print("⚠ 未找到 NVD 缓存，开始抓取（约 90 秒）…")
        _run("抓取 NVD/CVE 数据", [sys.executable, "-m", "src.evidence.fetch_nvd"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=[], help="只运行指定实验，如 E6")
    ap.add_argument("--skip-report", action="store_true")
    ap.add_argument("--skip-ppt", action="store_true")
    args = ap.parse_args()

    t_all = time.perf_counter()
    check_data()

    ok = _run("运行实验套件 E1–E7",
              [sys.executable, "experiments/suite.py", *args.only])
    if not ok:
        print("实验阶段失败，请检查上方日志。")
        return 1

    if not args.skip_report:
        _run("生成 Word 报告", [sys.executable, "deliverables/build_report.py"])

    if not args.skip_ppt:
        _run("生成答辩 PPT", [sys.executable, "deliverables/build_ppt.py"])

    print(f"\n{'=' * 70}\n全部完成，总耗时 {time.perf_counter() - t_all:.1f} 秒")
    print("产物位置：")
    print("  results/figures/   图表（PNG）")
    print("  results/tables/    原始数据表（CSV）与 results.json")
    print("  deliverables/      Word 报告与答辩 PPT")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
