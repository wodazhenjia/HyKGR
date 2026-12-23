"""交互式菜单：一键运行小样本特征校准实验的各阶段。

由 运行.bat 以虚拟环境解释器启动，所有中文提示在 Python 侧输出，
避免 Windows 批处理的代码页问题。
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.environ.get("PPT_SKILL_DIR") or r"C:\Users\LSY\.dsh\skills\ppt-master"
_DEFAULT_PROJ = r"C:\Users\LSY\.dsh\projects\fewshot-calib_20261129"
# 代码包内自带 ppt-project/，找不到本机原工程时自动回退，便于换机复用
PROJ = os.environ.get("PPT_PROJ") or (
    _DEFAULT_PROJ if os.path.isdir(_DEFAULT_PROJ) else os.path.join(ROOT, "ppt-project")
)

PY = sys.executable


def say(msg: str = "") -> None:
    print(msg, flush=True)


def run(steps, env_extra=None, title=""):
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env.setdefault("PYTHONIOENCODING", "utf-8")
    if env_extra:
        env.update(env_extra)
    for label, cmd, cwd in steps:
        say(f"\n=== {label} ===")
        say("$ " + " ".join(cmd))
        r = subprocess.run(cmd, cwd=cwd or ROOT, env=env)
        if r.returncode != 0:
            say(f"\n[失败] {label} 返回码 {r.returncode}")
            say("常见原因：依赖缺失（选 1 检查）、数据未下载（选 2）、或线程数过高导致内存不足。")
            return False
    say(f"\n[完成] {title}")
    return True


def env_check():
    say("\n[环境检查]")
    ok = True
    say(f"  解释器 : {PY}")
    say(f"  工作目录: {ROOT}")
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    say("  [OK] 虚拟环境 .venv" if os.path.exists(py) else "  [X ] 未发现 .venv（选 2 会自动创建）")
    r = subprocess.run(
        [PY, "-c", "import torch,onnxruntime,sklearn,docx;"
                   "print('  [OK] 依赖 torch', torch.__version__, '| ort', onnxruntime.__version__)"],
        cwd=ROOT, env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True, text=True, encoding="utf-8",
    )
    if r.returncode == 0:
        say(r.stdout.rstrip())
    else:
        last = (r.stderr.strip().splitlines() or ["未知错误"])[-1]
        say(f"  [X ] 依赖不完整：{last}")
        say("       → 选 2 会自动创建 .venv 并安装依赖")
    ok &= r.returncode == 0
    for path, label in (
        (os.path.join(ROOT, "data", "mini_imagenet_84.npy"), "数据集 data/mini_imagenet_84.npy"),
        (os.path.join(ROOT, "results", "tables", "summary.json"), "结果汇总 results/tables/summary.json"),
        (os.path.join(ROOT, "实验报告_小样本特征校准.docx"), "实验报告 docx"),
        (os.path.join(ROOT, "汇报PPT_小样本特征校准.pptx"), "汇报 PPT"),
    ):
        say(f"  [OK] {label}" if os.path.exists(path) else f"  [X ] 缺少 {label}")
    say("")


def full():
    say("\n[全流程] 预计 70-90 分钟，可 Ctrl+C 中断\n")
    py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        say("未发现 .venv，开始创建并安装依赖（3-5 分钟）...")
        if subprocess.run([sys.executable, "-m", "venv", ".venv"], cwd=ROOT).returncode != 0:
            return
        pip = py
        for args in (
            [pip, "-m", "pip", "install", "--upgrade", "pip", "-i", "https://pypi.tuna.tsinghua.edu.cn/simple", "--quiet"],
            [pip, "-m", "pip", "install", "torch", "torchvision", "--index-url", "https://download.pytorch.org/whl/cpu"],
            [pip, "-m", "pip", "install", "pyarrow", "onnx", "onnxruntime", "onnxscript", "scikit-learn",
             "matplotlib", "python-docx", "-i", "https://pypi.tuna.tsinghua.edu.cn/simple"],
        ):
            if subprocess.run(args, cwd=ROOT).returncode != 0:
                say("[失败] 依赖安装中断")
                return
        say("请重新运行本脚本（现在会用 .venv 解释器）。")
        return

    steps = [
        ("1/10 下载数据", [py, "src\\download.py"], ROOT),
        ("2/10 解码预处理", [py, "src\\prep.py"], ROOT),
        ("3/10 生成 episode manifest", [py, "src\\make_episodes.py"], ROOT),
        ("4/10 E0 吞吐标定", [py, "src\\e0_bench.py"], ROOT),
        ("5/10 E1 主干训练（约 21 分钟）", [py, "src\\e1_train.py", "--episodes", "1800", "--seed", "2026",
                                          "--tag", "seed0"], ROOT),
        ("6/10 E2 特征缓存", [py, "src\\e2_cache.py", "--tag", "resnet12s", "--ckpt",
                            "results\\logs\\backbone_seed0.pt"], ROOT),
        ("7/10 E3 普通 ResNet 基线", [py, "src\\e3_b0.py", "--per-class", "120", "--epochs", "5",
                                    "--threads", "8"], ROOT),
        ("7b/10 E3 基线评估", [py, "src\\e3b_b0_eval.py"], ROOT),
        ("8/10 E4 FOMAML", [py, "src\\e4_maml.py", "--steps", "1500", "--meta-batch", "4",
                            "--eval-episodes", "800", "--threads", "8"], ROOT),
        ("8b/10 E5 消融", [py, "src\\e5_calib.py"], ROOT),
        ("8c/10 E5b 九行复算", [py, "src\\e5b_rows.py"], ROOT),
        ("9/10 E6 漂移诊断", [py, "src\\e6_drift.py"], ROOT),
        ("9b/10 E7 端侧", [py, "src\\e7_edge.py"], ROOT),
        ("10/10 E8 汇总", [py, "src\\e8_report.py"], ROOT),
        ("10b/10 幻灯片版图表", [py, "src\\figure_deck.py"], ROOT),
        ("10c/10 实验报告 docx", [py, "src\\make_report.py"], ROOT),
    ]
    run(steps, {"DSH_THREADS": "8", "OMP_NUM_THREADS": "1"}, "全部实验与报告已更新")


def tables():
    run([
        ("E8 表格与图", [PY, "src\\e8_report.py"], ROOT),
        ("幻灯片版图表", [PY, "src\\figure_deck.py"], ROOT),
        ("实验报告 docx", [PY, "src\\make_report.py"], ROOT),
    ], {"OMP_NUM_THREADS": "1"}, "results/tables、results/figures、实验报告 docx 已更新")


def e5b():
    run([("E5b 九行消融复算", [PY, "src\\e5b_rows.py"], ROOT)],
        {"OMP_NUM_THREADS": "1", "DSH_THREADS": "4"}, "消融已重算，可再选 3 刷新表格")


def e7():
    run([("E7 端侧指标", [PY, "src\\e7_edge.py"], ROOT)],
        {"OMP_NUM_THREADS": "1", "PYTHONIOENCODING": "utf-8"}, "e7_edge.json 已更新，可再选 3 刷新表格")


def ppt():
    if not os.path.exists(os.path.join(SKILL, "scripts", "svg_to_pptx.py")):
        say(f"\n[X ] 未找到 ppt-master：{SKILL}")
        return
    if not os.path.isdir(os.path.join(PROJ, "svg_output")):
        say(f"\n[X ] 未找到幻灯片工程：{PROJ}")
        return
    steps = [
        ("1/3 SVG 质量门", [PY, os.path.join(SKILL, "scripts", "svg_quality_checker.py"), PROJ,
                            "--canonical-authoring", "--stage", "final", "--json"], ROOT),
        ("2/3 打包预览", [PY, os.path.join(SKILL, "scripts", "finalize_svg.py"), PROJ], ROOT),
        ("3/3 导出 PPTX", [PY, os.path.join(SKILL, "scripts", "svg_to_pptx.py"), PROJ], ROOT),
    ]
    if not run(steps, {"OMP_NUM_THREADS": "1", "PYTHONIOENCODING": "utf-8"}, "PPT 已重新导出"):
        return
    exp = os.path.join(PROJ, "exports")
    files = [f for f in os.listdir(exp) if f.lower().endswith(".pptx")]
    if not files:
        say("[X ] exports 下没有 pptx")
        return
    newest = max((os.path.join(exp, f) for f in files), key=os.path.getmtime)
    dst = os.path.join(ROOT, "汇报PPT_小样本特征校准.pptx")
    import shutil

    shutil.copyfile(newest, dst)
    say(f"已复制为 {dst}")


def open_dirs():
    for p in (ROOT, os.path.join(ROOT, "results", "figures"), os.path.join(ROOT, "results", "tables")):
        if os.path.isdir(p):
            os.startfile(p)  # noqa: S606
    for f in ("汇报PPT_小样本特征校准.pptx", "实验报告_小样本特征校准.docx"):
        fp = os.path.join(ROOT, f)
        if os.path.exists(fp):
            os.startfile(fp)  # noqa: S606


MENU = """
============================================================
  小样本特征校准 · 实验与汇报材料一键运行
------------------------------------------------------------
  [1] 环境检查
  [2] 全流程实验（下载-预处理-训练-E1~E8，约 70-90 分钟）
  [3] 只重算表格与图 + 实验报告 docx（约 1 分钟）
  [4] 只重跑消融复算 E5b（约 1 分钟）
  [5] 只重导端侧指标 E7（约 3 分钟）
  [6] 重新生成 PPT（导出链，约 1 分钟）
  [7] 打开产出目录
  [0] 退出
============================================================
"""

ACTIONS = {
    "1": env_check,
    "2": full,
    "3": tables,
    "4": e5b,
    "5": e7,
    "6": ppt,
    "7": open_dirs,
}


def main() -> int:
    once = not sys.stdin.isatty() or len(sys.argv) > 1
    while True:
        say(MENU)
        if len(sys.argv) > 1:
            choice = sys.argv[1]
        else:
            try:
                choice = input("请输入编号后回车: ").strip()
            except EOFError:
                return 0
        if choice in ("0", "q", "Q"):
            return 0
        act = ACTIONS.get(choice)
        if not act:
            say("无效编号。")
        else:
            act()
        if once:
            return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    sys.exit(main())
