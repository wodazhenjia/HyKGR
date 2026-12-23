"""E8: assemble tables + figures + summary from all experiment outputs."""
from __future__ import annotations

import csv
import json
import os

import numpy as np

from common import FIGURES, LOGS, TABLES, bootstrap_ci, jdump, paired_bootstrap, setup_matplotlib

LAB = {
    "B1_protonet": "B1 ProtoNet(episodic)",
    "R2_support_bn": "R2 +support-BN(一阶校准)",
    "R3_diag_whiten": "R3 +对角白化",
    "R4_fmc_full": "R4 +FMC 合并协方差(rho=0.5)",
    "R5_fmc_learned": "R5 +FMC 学习仿射",
    "R6_proto_pau": "R6 +PAU(原型自适应)",
    "R7_fmc_pau": "R7 FMC+PAU",
    "R8_fcpn_full": "R8 FCPN(完整, 本方案)",
    "R9_fcpn_flipgate": "R9 FCPN 切换门控",
}


def rd(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def wcsv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def ep(name, shot):
    p = os.path.join(LOGS, f"ep_{name}_{shot}.npy")
    return np.load(p) if os.path.exists(p) else None


def main():
    e5 = rd(os.path.join(TABLES, "e5_calibration.json"))
    e6 = rd(os.path.join(TABLES, "e6_drift.json"))
    e7 = rd(os.path.join(TABLES, "e7_edge.json"))
    b0 = rd(os.path.join(LOGS, "b0_metrics.json"))
    mam = rd(os.path.join(LOGS, "fomaml_metrics.json"))
    curve = rd(os.path.join(LOGS, "curve_seed0.json"))
    valfin = rd(os.path.join(LOGS, "val_final_seed0.json"))
    budget = rd(os.path.join(LOGS, "budget.json"))
    rows, tuning = e5["rows"], e5["tuning"]

    b1_5, b1_1 = ep("B1_protonet", "5shot"), ep("B1_protonet", "1shot")
    fcpn_5, fcpn_1 = ep("R8_fcpn_full", "5shot"), ep("R8_fcpn_full", "1shot")
    b0_5 = ep("B0_resnet_centroid", "5shot")
    b0r_5 = ep("B0_resnet_ridge", "5shot")
    mam_5 = np.array(mam["per_episode_5shot"], dtype=np.float32)
    mam_1 = np.array(mam["per_episode_1shot"], dtype=np.float32)

    summary = {"budget": budget, "val_final": valfin, "tuning": tuning}

    t1 = []

    def add(name, kind, arr, base=b1_5, note=""):
        a, lo, hi = bootstrap_ci(arr)
        if base is not None and len(base) >= len(arr):
            d, _, _, p = paired_bootstrap(arr, base[: len(arr)])
            t1.append([name, kind, f"{a:.2f}", f"[{lo:.2f}, {hi:.2f}]", f"{d:+.2f}", f"{p:.4f}", note])
        else:
            t1.append([name, kind, f"{a:.2f}", f"[{lo:.2f}, {hi:.2f}]", "—", "—", note])

    add("B0 普通ResNet + 最近原型", "I", b0_5)
    add("B0' 普通ResNet + ridge 探针", "I", b0r_5)
    add("B1 ProtoNet(episodic)", "I", b1_5, base=None, note="基线")
    add("MAML/FOMAML(4-conv-32)", "I", mam_5, note="800 episodes 子集")
    add("FCPN(校准+原型自适应)", "T", fcpn_5, note="本方案")
    wcsv(os.path.join(TABLES, "T1_main_5shot.csv"),
         ["方法", "类型(I/T)", "5way-5shot Acc(%)", "95%CI", "Delta vs ProtoNet", "pair p", "备注"], t1)

    t1b = []
    for name, arr in (("B0 普通ResNet + 最近原型", ep("B0_resnet_centroid", "1shot")),
                      ("B1 ProtoNet", b1_1),
                      ("MAML/FOMAML", mam_1),
                      ("FCPN(本方案)", fcpn_1)):
        a, lo, hi = bootstrap_ci(arr)
        d, _, _, p = paired_bootstrap(arr, b1_1[: len(arr)])
        t1b.append([name, f"{a:.2f}", f"[{lo:.2f}, {hi:.2f}]", f"{d:+.2f}", f"{p:.4f}"])
    wcsv(os.path.join(TABLES, "T1b_main_1shot.csv"),
         ["方法", "5way-1shot Acc(%)", "95%CI", "Delta vs ProtoNet", "pair p"], t1b)

    t2 = []
    for key in ("B1_protonet", "R2_support_bn", "R3_diag_whiten", "R4_fmc_full", "R5_fmc_learned",
                "R6_proto_pau", "R7_fmc_pau", "R8_fcpn_full", "R9_fcpn_flipgate"):
        r5, r1 = rows[key]["5shot"], rows[key]["1shot"]
        x5 = ep(key, "5shot")
        d, _, _, p = paired_bootstrap(x5, b1_5[: len(x5)])
        t2.append([LAB[key], f"{r5['acc']:.2f}", f"[{r5['ci'][0]:.2f}, {r5['ci'][1]:.2f}]",
                   f"{d:+.2f}", f"{p:.4f}", f"{r1['acc']:.2f}", f"{r5['ece']:.3f}",
                   f"{r5['n_episodes']}"])
    wcsv(os.path.join(TABLES, "T2_ablation.csv"),
         ["配置", "5shot Acc(%)", "95%CI", "Delta vs B1", "p", "1shot Acc(%)", "ECE(5shot)", "episodes"], t2)

    t3 = [[k, f"{v['acc']:.2f}", f"{v['ece']:.3f}"] for k, v in e5["strategies"].items()]
    wcsv(os.path.join(TABLES, "T3_strategies.csv"), ["校准策略", "5shot Acc(%)", "ECE"], t3)

    t4 = []
    for rho, v in e5["rho_scan"].items():
        t4.append(["rho(协方差收缩)", rho, f"{v * 100:.2f}"])
    for k, v in tuning["lam1"]["scores"].items():
        t4.append(["lambda1(CORAL)", k, f"{v * 100:.2f}"])
    for k, v in tuning["pau"]["scores"].items():
        t4.append(["PAU(T/tau/gate)", k, f"{v * 100:.2f}"])
    wcsv(os.path.join(TABLES, "T4_sensitivity.csv"), ["超参", "取值", "val 5way-5shot Acc(%)"], t4)

    t5 = []
    for stage, cn in (("raw", "原始特征"), ("calibrated", "均值方差校准+仿射"), ("pau", "再经 PAU 原型更新")):
        d = e6[stage]
        t5.append([cn, f"{d['coral']:.4f}", f"{d['fisher']:.3f}", f"{d['eff_rank']:.1f}",
                   f"{d['po']:.4f}", f"{d['mmd']:.5f}"])
    wcsv(os.path.join(TABLES, "T5_drift.csv"),
         ["特征阶段", "CORAL距离", "Fisher比", "有效秩", "原型偏移PO", "MMD"], t5)

    t6 = []
    for name, cn in (("fp32", "FP32 (ONNX)"), ("int8_dynamic", "INT8 动态量化"), ("int8_static", "INT8 静态QDQ")):
        lat = e7["latency_ms_1thread"][name]
        acc = e7["accuracy"]["int8_static"]["acc"] if name == "int8_dynamic" else e7["accuracy"][name]["acc"]
        t6.append([cn, f"{e7['size_mb'][name]:.2f}", f"{lat['p50']:.2f}", f"{lat['p95']:.2f}", f"{acc:.2f}"])
    wcsv(os.path.join(TABLES, "T6_edge.csv"), ["模型", "体积(MB)", "p50(ms)", "p95(ms)", "5shot Acc(%)"], t6)

    jdump({"T1": t1, "T1b": t1b, "T2": t2, "T3": t3, "T4": t4, "T5": t5, "T6": t6,
           "tuning": tuning, "drift": e6, "edge": {k: v for k, v in e7.items() if k != "accuracy"},
           "edge_acc": {k: v["acc"] for k, v in e7["accuracy"].items()}}, 
          os.path.join(TABLES, "summary.json"))

    plt = setup_matplotlib()
    C = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#56B4E9", "#E69F00", "#999999"]

    names = ["B0\n普通ResNet", "B0'\n+ridge", "B1\nProtoNet", "MAML", "FCPN\n(本方案)"]
    arrs = [b0_5, b0r_5, b1_5, mam_5, fcpn_5]
    vals, elo, ehi = [], [], []
    for a in arrs:
        m, lo, hi = bootstrap_ci(a)
        vals.append(m)
        elo.append(m - lo)
        ehi.append(hi - m)
    fig, ax = plt.subplots(figsize=(7.4, 4.0))
    ax.bar(np.arange(5), vals, yerr=[elo, ehi], capsize=4, color=C[:5], width=0.62)
    for i, v in enumerate(vals):
        ax.text(i, v + 1.0, f"{v:.1f}", ha="center", fontsize=9)
    ax.set_xticks(np.arange(5), names, fontsize=9)
    ax.set_ylabel("5-way 5-shot accuracy (%)")
    ax.set_title("Main results (mini-ImageNet, 5-way 5-shot)")
    ax.set_ylim(0, max(vals) + 8)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "F1_main.png"), dpi=300)
    fig.savefig(os.path.join(FIGURES, "F1_main.svg"))
    plt.close(fig)

    chain = ["B1_protonet", "R2_support_bn", "R3_diag_whiten", "R4_fmc_full", "R5_fmc_learned",
             "R6_proto_pau", "R8_fcpn_full"]
    lab = ["ProtoNet", "+BN\n(order 1)", "+diag\nwhiten", "+pooled cov\n(rho=0.5)", "+learned\naffine",
           "+PAU", "FCPN"]
    vals = [rows[k]["5shot"]["acc"] for k in chain]
    fig, ax = plt.subplots(figsize=(7.8, 3.9))
    ax.plot(range(len(vals)), vals, "-o", color=C[0], markersize=6)
    for i, v in enumerate(vals):
        ax.annotate(f"{v:.1f}", (i, v), textcoords="offset points", xytext=(0, 9), ha="center", fontsize=8)
    ax.set_xticks(range(len(lab)), lab, fontsize=8)
    ax.set_ylabel("5-way 5-shot accuracy (%)")
    ax.set_title("Ablation: cumulative modules (2,000 test episodes)")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "F2_ablation.png"), dpi=300)
    fig.savefig(os.path.join(FIGURES, "F2_ablation.svg"))
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(9.8, 3.2))
    for ax, key, ttl in zip(axes, ("coral", "fisher", "eff_rank"),
                            ("CORAL distance (lower=closer)", "Fisher ratio (higher=better)",
                             "Effective rank (anisotropy)")):
        v = [e6["raw"][key], e6["calibrated"][key], e6["pau"][key]]
        ax.bar(["raw", "calibrated", "+PAU"], v, color=[C[6], C[0], C[2]], width=0.6)
        for i, vv in enumerate(v):
            ax.text(i, vv, f"{vv:.3f}", ha="center", va="bottom", fontsize=8)
        ax.set_title(ttl, fontsize=8)
        ax.grid(axis="y", alpha=0.3)
    fig.suptitle("Feature drift diagnostics (val 5-shot, 300 episodes)", fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "F4_drift.png"), dpi=300)
    fig.savefig(os.path.join(FIGURES, "F4_drift.svg"))
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.3))
    cu = curve["curve"]
    axes[0].plot(cu["episode"], cu["loss"], color=C[0])
    axes[0].set_xlabel("episode")
    axes[0].set_ylabel("episodic training loss")
    axes[0].set_title("Backbone training loss (1,800 episodes)")
    axes[0].grid(alpha=0.3)
    pr = cu["probe"]
    axes[1].plot([p["episode"] for p in pr], [p["val_acc"] * 100 for p in pr], "-o", color=C[1])
    axes[1].set_xlabel("episode")
    axes[1].set_ylabel("val 5-way 5-shot (%)")
    axes[1].set_title("Backbone convergence probe (50 episodes/point)")
    axes[1].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "F5_curves.png"), dpi=300)
    fig.savefig(os.path.join(FIGURES, "F5_curves.svg"))
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5.8, 3.7))
    for i, (name, cn) in enumerate((("fp32", "FP32"), ("int8_static", "INT8 static"), ("int8_dynamic", "INT8 dynamic"))):
        lat = e7["latency_ms_1thread"][name]["p50"]
        acc = e7["accuracy"]["int8_static"]["acc"] if name == "int8_dynamic" else e7["accuracy"][name]["acc"]
        ax.scatter(lat, acc, s=100, color=C[i], label=f"{cn} - {e7['size_mb'][name]:.2f} MB")
        ax.annotate(f"({lat:.1f} ms, {acc:.1f}%)", (lat, acc), textcoords="offset points", xytext=(7, 6), fontsize=8)
    ax.set_xscale("log")
    ax.set_xlabel("latency p50 (ms, single thread, log)")
    ax.set_ylabel("5-way 5-shot accuracy (%)")
    ax.set_title("Edge trade-off: latency / accuracy / size (simulated)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "F6_edge.png"), dpi=300)
    fig.savefig(os.path.join(FIGURES, "F6_edge.svg"))
    plt.close(fig)

    print("tables + figures written", flush=True)


if __name__ == "__main__":
    main()
