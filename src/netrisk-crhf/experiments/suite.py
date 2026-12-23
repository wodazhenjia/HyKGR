"""全部实验 E1–E7 的执行套件。

用法
----
    python -m experiments.suite          # 运行全部实验并产出图表与表格
    python experiments/suite.py E6       # 只跑某个实验

产物
----
* ``results/figures/*.png``  —— 报告与 PPT 用的图
* ``results/tables/*.csv``   —— 原始数据表（可复现、可核查）
* ``results/tables/results.json`` —— 报告中引用的全部关键数字
"""

from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.ds.combination import combine
from src.ds.mass import Mass, conflict, conflict_matrix, jousselme_distance
from src.evidence.dataset import STAGES, build_cases, CaseDataset
from src.evidence.nslkdd import load_nslkdd
from src.evidence.nvd import load_nvd
from src.evidence.sensors import SENSORS, fit_sensors, sensor_accuracy
from src.fol.resolution import Prover, ProverOptions, negate_goal
from src.hybrid.crhf import (
    SYSTEMS,
    CRHFConfig,
    bn_stage_distribution,
    ds_stage_distribution,
    evaluate,
    fit_alpha,
    metrics,
    temper,
)
from src.hybrid.symbolic import infer_possible
from src.optimize.slicing import prove_sliced
from src.prob.bayesnet import kl_divergence, likelihood_weighting, posterior, variable_elimination
from src.prob.learn import cases_to_samples, fit_network
from src.rule.chaining import backward_chain, forward_chain
from src.scenario.kb import build_kb, build_queries
from src.scenario.risknet import build_risknet, perturb_weights
from src.scenario.topology import build_campus_net, build_scaled_net
from src.viz import plots as V
from src.fol.terms import Atom, Const

R: Dict[str, object] = {}
OUT = ROOT / "results" / "tables"
OUT.mkdir(parents=True, exist_ok=True)


def _log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ======================================================================================
# E1 确定性推理：正确性 + 证明路径 + 三种算法对比
# ======================================================================================
def e1_deterministic() -> Dict[str, object]:
    _log("E1 确定性推理复现")
    net = build_campus_net()
    kb = build_kb(net)
    queries = build_queries(net)

    rows = []
    tree_records = None
    tree_cids = None
    for q in queries:
        gp = [l.pred for l in q.goal]
        opt = ProverOptions.level(4, goal_preds=gp, time_budget_s=60)
        t0 = time.perf_counter()
        res, n_clauses = prove_sliced(kb.clauses, q.clause(), opt, use_slicing=True)
        dt = time.perf_counter() - t0

        # 正向/反向链接对照
        t0 = time.perf_counter()
        fwd = forward_chain(kb.clauses)
        fwd_dt = time.perf_counter() - t0
        head = q.goal[0].atom
        bw_ok, _, bw_calls = backward_chain(kb.clauses, head)
        t0 = time.perf_counter()
        bw_ok2, _, bw_calls2 = backward_chain(kb.clauses, head)
        bw_dt = time.perf_counter() - t0

        rows.append({
            "查询": q.qid,
            "含义": q.name,
            "期望": "可证" if q.expect else "不可证",
            "归结结果": "可证" if res.proved else "不可证",
            "正确": bool(res.proved == q.expect),
            "归结步数": res.proof_length,
            "given子句": res.given,
            "生成子句": res.generated,
            "归结耗时s": round(dt, 6),
            "正链新事实": len(fwd.new_facts),
            "正链耗时s": round(fwd_dt, 6),
            "反链结果": "可证" if bw_ok else "不可证",
            "反链调用": bw_calls2,
            "反链耗时s": round(bw_dt, 6),
            "切面后子句数": n_clauses,
        })
        if q.qid == "Q1":
            tree_records = res.records
            tree_cids = res.proof_cids

    V.save_csv(rows, "E1_queries.csv")
    if tree_records:
        V.proof_tree(tree_records, tree_cids, "Q1：Compromised(db_01) 的归结证明树", "E1_proof_tree.png")

    # 三种算法的耗时对比
    fwd_rows = [r for r in rows if r["反链耗时s"] is not None]
    V.bar(
        [r["查询"] for r in rows],
        {
            "归结演绎": [r["归结耗时s"] * 1000 for r in rows],
            "反向链接": [r["反链耗时s"] * 1000 for r in rows],
        },
        "耗时 (ms)",
        "同一查询下两种确定性推理算法的耗时对比",
        "E1_algo_time.png",
    )

    R["E1"] = {
        "kb_stats": kb.stats(),
        "net_stats": net.stats(),
        "rows": rows,
        "all_correct": all(r["正确"] for r in rows),
        "total_resolution_steps": sum(r["归结步数"] for r in rows),
    }
    return R["E1"]


# ======================================================================================
# E2 归结优化阶梯 + 递归规则 vs 闭包物化
# ======================================================================================
def e2_ladder() -> Dict[str, object]:
    _log("E2 归结优化阶梯")
    scales = [2, 4, 6, 8]
    levels = [0, 1, 2, 3, 4, 5]
    rows = []
    for n_office in scales:
        net = build_scaled_net(n_office=n_office, n_dmz=2, seed=0)
        kb = build_kb(net)
        goal = build_queries(net)[0]
        gp = [l.pred for l in goal.goal]
        for lv in levels:
            opt = ProverOptions.level(lv, goal_preds=gp, time_budget_s=6.0)
            t0 = time.perf_counter()
            res, nk = prove_sliced(kb.clauses, goal.clause(), opt, use_slicing=True)
            dt = time.perf_counter() - t0
            rows.append({
                "KB规模(工作站)": n_office,
                "KB子句数": len(kb.clauses),
                "档位": f"L{lv}",
                "是否证明": "是" if res.proved else "否",
                "given": res.given,
                "生成子句": res.generated,
                "剪枝率": round(res.prune_rate(), 4),
                "耗时s": round(dt, 4),
                "超时": res.timeout,
            })
            _log(f"  规模{n_office} L{lv}: proved={res.proved} given={res.given} gen={res.generated} {dt:.3f}s")

    V.save_csv(rows, "E2_ladder.csv")

    by_level: Dict[str, List[float]] = {}
    by_level_gen: Dict[str, List[float]] = {}
    for lv in levels:
        sub = [r for r in rows if r["档位"] == f"L{lv}"]
        sub.sort(key=lambda r: r["KB规模(工作站)"])
        by_level[f"L{lv}"] = [r["耗时s"] for r in sub]
        by_level_gen[f"L{lv}"] = [r["生成子句"] for r in sub]
    xs = sorted({r["KB规模(工作站)"] for r in rows})

    V.line(xs, by_level, "知识库规模（办公区工作站数）", "求解耗时 (s)",
           "归结优化阶梯：耗时随知识库规模的变化", "E2_time_vs_scale.png", logy=True)
    V.line(xs, by_level_gen, "知识库规模（办公区工作站数）", "生成子句数",
           "归结优化阶梯：搜索空间随知识库规模的变化", "E2_space_vs_scale.png", logy=True)

    # 递归公理 vs 闭包物化（全规模 Campus-Net）
    net = build_campus_net()
    cmp_rows = []
    for mode, mat in (("递归公理(R01)", False), ("传递闭包物化", True)):
        kb = build_kb(net, materialize_closure=mat)
        q = build_queries(net)[0]
        gp = [l.pred for l in q.goal]
        opt = ProverOptions.level(4, goal_preds=gp, time_budget_s=12.0)
        t0 = time.perf_counter()
        res, nk = prove_sliced(kb.clauses, q.clause(), opt, use_slicing=True)
        dt = time.perf_counter() - t0
        cmp_rows.append({
            "模式": mode,
            "子句数": len(kb.clauses),
            "是否证明": "是" if res.proved else "否",
            "given": res.given,
            "生成子句": res.generated,
            "耗时s": round(dt, 4),
            "超时": res.timeout,
        })
        _log(f"  {mode}: proved={res.proved} given={res.given} {dt:.3f}s")
    V.save_csv(cmp_rows, "E2_closure.csv")
    V.bar([r["模式"] for r in cmp_rows],
          {"耗时 (s)": [r["耗时s"] for r in cmp_rows],
           "生成子句数": [r["生成子句"] for r in cmp_rows]},
          "数值", "递归公理 vs 传递闭包物化", "E2_closure.png")

    R["E2"] = {"ladder": rows, "closure": cmp_rows, "scales": xs}
    return R["E2"]


# ======================================================================================
# E3 贝叶斯网络：精确（变量消元） vs 近似（似然加权）
# ======================================================================================
def e3_bn_inference(cases: CaseDataset) -> Dict[str, object]:
    _log("E3 贝叶斯网络推理：VE vs LW")
    bn = build_risknet()
    n_case = 15
    sample_sizes = [100, 500, 2000, 8000]

    rows = []
    exact_times = []
    for c in cases.cases[:n_case]:
        ev = {**c.obs_dict(), "ids_alert": c.ids_alert}
        t0 = time.perf_counter()
        p_exact = posterior(bn, "data_leak", ev)
        exact_times.append(time.perf_counter() - t0)
    ve_ms = 1000 * float(np.mean(exact_times))

    for ns in sample_sizes:
        kls, errs, times = [], [], []
        for c in cases.cases[:n_case]:
            ev = {**c.obs_dict(), "ids_alert": c.ids_alert}
            p_exact = posterior(bn, "data_leak", ev)
            t0 = time.perf_counter()
            p_lw, ess = likelihood_weighting(bn, "data_leak", ev, n_samples=ns, seed=7)
            times.append(time.perf_counter() - t0)
            kls.append(kl_divergence(p_exact, p_lw))
            errs.append(abs(float(p_exact[1]) - float(p_lw[1])))
        rows.append({
            "采样数": ns,
            "KL均值": round(float(np.mean(kls)), 6),
            "绝对误差均值": round(float(np.mean(errs)), 6),
            "耗时ms": round(1000 * float(np.mean(times)), 4),
            "精确VE耗时ms": round(ve_ms, 4),
        })
        _log(f"  N={ns}: KL={np.mean(kls):.5f} err={np.mean(errs):.5f} time={1000*np.mean(times):.2f}ms")

    V.save_csv(rows, "E3_ve_vs_lw.csv")
    V.line([r["采样数"] for r in rows],
           {"KL 散度": [r["KL均值"] for r in rows],
            "绝对误差": [r["绝对误差均值"] for r in rows]},
           "似然加权采样数 N", "误差", "近似推理误差随采样数的收敛", "E3_lw_convergence.png", logy=True)
    V.line([r["采样数"] for r in rows],
           {"似然加权": [r["耗时ms"] for r in rows]},
           "似然加权采样数 N", "单次查询耗时 (ms)",
           f"近似推理耗时 vs 精确推理（VE 恒为 {ve_ms:.2f} ms）", "E3_lw_time.png", logy=True)

    R["E3"] = {"rows": rows, "ve_ms": round(ve_ms, 4), "n_case": n_case}
    return R["E3"]


# ======================================================================================
# E4 D-S：六种组合规则 + Zadeh 悖论 + 冲突修正
# ======================================================================================
def _zadeh_case() -> Tuple[List[Mass], str]:
    """Zadeh 悖论：两条高度冲突的证据。"""
    th = ("A", "B", "C")
    m1 = Mass(th, {frozenset({"A"}): 0.99, frozenset({"B"}): 0.01})
    m2 = Mass(th, {frozenset({"B"}): 0.01, frozenset({"C"}): 0.99})
    return [m1, m2], th


def e4_ds(cases: CaseDataset, sensors) -> Dict[str, object]:
    _log("E4 D-S 组合规则与冲突悖论")
    rules = ["Dempster", "Yager", "Murphy", "Jousselme", "PCR5", "AWCR"]

    # ---- (1) Zadeh 悖论 ----
    zg, th = _zadeh_case()
    zrows = []
    for r in rules:
        m = combine(zg, r)
        pig = m.pignistic()
        zrows.append({
            "规则": r,
            "m(A)": round(pig.get("A", 0), 4),
            "m(B)": round(pig.get("B", 0), 4),
            "m(C)": round(pig.get("C", 0), 4),
            "决策": max(pig.items(), key=lambda kv: kv[1])[0],
        })
    V.save_csv(zrows, "E4_zadeh.csv")
    V.bar([r["规则"] for r in zrows],
          {"P(A)": [r["m(A)"] for r in zrows],
           "P(B)": [r["m(B)"] for r in zrows],
           "P(C)": [r["m(C)"] for r in zrows]},
          "Pignistic 概率", "Zadeh 悖论：不同组合规则下的信度分配", "E4_zadeh.png")

    # ---- (2) 干净数据上的六规则对比 ----
    rows = []
    truth = [c.true_stage for c in cases.cases]
    for r in rules:
        preds, preds_single, ks = [], [], []
        t0 = time.perf_counter()
        for c in cases.cases:
            d, k = ds_stage_distribution(c, r, sensors)
            preds.append(STAGES[int(np.argmax(d))])
            ks.append(k)
            pred_single = []
            from src.evidence.sensors import bpas_for_case
            for bp in bpas_for_case(c, sensors):
                pig = bp.pignistic()
                pred_single.append(STAGES[int(np.argmax([pig.get(s, 0) for s in STAGES]))])
            preds_single.append(pred_single)
        dt = time.perf_counter() - t0
        m = metrics(preds, truth)
        single_acc = [float(np.mean([p[i] == t for p, t in zip(preds_single, truth)]))
                      for i in range(len(sensors))]
        rows.append({
            "组合规则": r,
            "准确率": round(m["accuracy"], 4),
            "宏F1": round(m["macro_f1"], 4),
            "平均冲突K": round(float(np.mean(ks)), 4),
            "耗时ms": round(1000 * dt / len(cases.cases), 4),
            **{f"单源{i+1}准确率": round(v, 4) for i, v in enumerate(single_acc)},
        })
        _log(f"  {r}: acc={m['accuracy']:.4f} K={np.mean(ks):.3f}")
    V.save_csv(rows, "E4_rules.csv")

    V.grouped_bar(
        [r["组合规则"] for r in rows],
        {"准确率": [r["准确率"] for r in rows], "宏F1": [r["宏F1"] for r in rows]},
        "指标值", "D-S 六种组合规则在干净数据上的表现", "E4_rules.png", ylim=(0, 1))

    single = rows[0]
    V.grouped_bar(
        ["单源1", "单源2", "单源3", "Dempster", "AWCR"],
        {"准确率": [single["单源1准确率"], single["单源2准确率"], single["单源3准确率"],
                  single["准确率"], rows[-1]["准确率"]]},
        "准确率", "证据融合 vs 单源证据", "E4_fusion_gain.png", ylim=(0, 1))

    R["E4"] = {"zadeh": zrows, "rules": rows}
    return R["E4"]


# ======================================================================================
# E5 四轴对比：贝叶斯网络 vs D-S
# ======================================================================================
def e5_compare(cases: CaseDataset, sensors, bn_fitted) -> Dict[str, object]:
    _log("E5 BN vs D-S 四轴对比")
    truth = [c.true_stage for c in cases.cases]

    # ---- 精度 ----
    bn_preds, ds_preds = [], []
    t_bn, t_ds = [], []
    for c in cases.cases:
        t0 = time.perf_counter()
        d = bn_stage_distribution(bn_fitted, c)
        t_bn.append(time.perf_counter() - t0)
        bn_preds.append(STAGES[int(np.argmax(d))])
        t0 = time.perf_counter()
        dd, _ = ds_stage_distribution(c, "AWCR", sensors)
        t_ds.append(time.perf_counter() - t0)
        ds_preds.append(STAGES[int(np.argmax(dd))])

    m_bn = metrics(bn_preds, truth)
    m_ds = metrics(ds_preds, truth)

    # ---- 复杂度：节点/假设数扩展 ----
    comp_rows = []
    for n_frames in [3, 4, 5, 6, 7]:
        th = tuple(f"h{i}" for i in range(n_frames))
        masses = [Mass.simple_support(th, np.ones(n_frames) / n_frames, 0.8) for _ in range(3)]
        t0 = time.perf_counter()
        for _ in range(300):
            combine(masses, "Dempster")
        ds_ms = 1000 * (time.perf_counter() - t0) / 300
        comp_rows.append({"辨识框架大小": n_frames, "D-S组合耗时ms": round(ds_ms, 5)})

    # ---- 参数敏感性：CPT 扰动 vs BPA 扰动 ----
    import copy

    sens_rows = []
    ref_bn = [bn_stage_distribution(bn_fitted, c) for c in cases.cases[:120]]
    ref_ds = [ds_stage_distribution(c, "AWCR", sensors)[0] for c in cases.cases[:120]]
    for scale in [0.05, 0.10, 0.20, 0.40]:
        # 扰动对象必须是**同一张已标定网络**的 CPT，否则比较无意义
        rng_bn = np.random.default_rng(int(scale * 100))
        bn2 = copy.deepcopy(bn_fitted)
        for node in bn2.nodes:
            arr = bn2.cpt[node] * (1.0 + rng_bn.uniform(-scale, scale, size=bn2.cpt[node].shape))
            arr = np.maximum(arr, 1e-6)
            bn2.cpt[node] = arr / arr.sum(axis=-1, keepdims=True)
        kl_bn, flip_bn = [], 0
        for i, c in enumerate(cases.cases[:120]):
            d = bn_stage_distribution(bn2, c)
            kl_bn.append(kl_divergence(ref_bn[i], d))
            if STAGES[int(np.argmax(d))] != STAGES[int(np.argmax(ref_bn[i]))]:
                flip_bn += 1
        # D-S 敏感性：传感器权重扰动
        rng = np.random.default_rng(int(scale * 1000))
        pert = []
        for s in sensors:
            W = np.asarray(s.weights) * (1 + rng.uniform(-scale, scale, size=np.asarray(s.weights).shape))
            pert.append(type(s)(s.name, s.reliability, s.temperature, s.cols,
                                tuple(tuple(float(x) for x in row) for row in W), s.note))
        kl_ds, flip_ds = [], 0
        for i, c in enumerate(cases.cases[:120]):
            d, _ = ds_stage_distribution(c, "AWCR", pert, )
            kl_ds.append(kl_divergence(ref_ds[i], d))
            if STAGES[int(np.argmax(d))] != STAGES[int(np.argmax(ref_ds[i]))]:
                flip_ds += 1
        sens_rows.append({
            "扰动幅度": scale,
            "BN后验KL": round(float(np.mean(kl_bn)), 5),
            "BN决策翻转率": round(flip_bn / 120, 4),
            "DS后验KL": round(float(np.mean(kl_ds)), 5),
            "DS决策翻转率": round(flip_ds / 120, 4),
        })
    V.save_csv(comp_rows, "E5_complexity.csv")
    V.save_csv(sens_rows, "E5_sensitivity.csv")

    V.line([r["辨识框架大小"] for r in comp_rows],
           {"D-S 组合": [r["D-S组合耗时ms"] for r in comp_rows]},
           "辨识框架大小 |Θ|", "单次组合耗时 (ms)",
           "D-S 复杂度随辨识框架规模的增长", "E5_ds_complexity.png")

    V.grouped_bar([f"±{int(r['扰动幅度']*100)}%" for r in sens_rows],
                  {"BN 决策翻转率": [r["BN决策翻转率"] for r in sens_rows],
                   "DS 决策翻转率": [r["DS决策翻转率"] for r in sens_rows]},
                  "决策翻转率", "参数敏感性：贝叶斯网络 vs D-S", "E5_sensitivity.png", ylim=(0, 1))

    table = [
        {"维度": "推理准确率", "贝叶斯网络": f"{m_bn['accuracy']:.4f}",
         "D-S 证据理论": f"{m_ds['accuracy']:.4f}"},
        {"维度": "宏平均 F1", "贝叶斯网络": f"{m_bn['macro_f1']:.4f}",
         "D-S 证据理论": f"{m_ds['macro_f1']:.4f}"},
        {"维度": "单次推理耗时(ms)", "贝叶斯网络": f"{1000*np.mean(t_bn):.3f}",
         "D-S 证据理论": f"{1000*np.mean(t_ds):.3f}"},
        {"维度": "参数敏感性(翻转率@±20%)", "贝叶斯网络":
         f"{[r for r in sens_rows if abs(r['扰动幅度']-0.2) < 1e-6][0]['BN决策翻转率']:.4f}",
         "D-S 证据理论": f"{[r for r in sens_rows if abs(r['扰动幅度']-0.2) < 1e-6][0]['DS决策翻转率']:.4f}"},
        {"维度": "参数规模", "贝叶斯网络": "126 个 CPT 参数", "D-S 证据理论": "3×(5+1) 个 BPA 参数"},
        {"维度": "可解释性", "贝叶斯网络": "因果链 + 后验数值", "D-S 证据理论": "信度区间 [Bel,Pl]"},
        {"维度": "抗冲突能力", "贝叶斯网络": "需显式建模冲突源", "D-S 证据理论": "原生支持（K 可度量）"},
    ]
    V.save_csv(table, "E5_compare.csv")

    R["E5"] = {"bn": m_bn, "ds": m_ds, "table": table,
               "complexity": comp_rows, "sensitivity": sens_rows,
               "bn_ms": round(1000 * float(np.mean(t_bn)), 4),
               "ds_ms": round(1000 * float(np.mean(t_ds)), 4)}
    return R["E5"]


# ======================================================================================
# E6 混合框架 CRHF：消融 + 数据稀缺 + 噪声鲁棒
# ======================================================================================
def e6_hybrid(train: CaseDataset, test: CaseDataset, nsl, nvd) -> Dict[str, object]:
    _log("E6 混合框架 CRHF")
    truth = [c.true_stage for c in test.cases]
    adm_te = infer_possible(test.cases)

    # ---- (1) 数据稀缺实验 ----
    scarcity_sizes = [60, 150, 400, 900]
    scarce_rows = []
    for n_tr in scarcity_sizes:
        tr_sub = train.cases[:n_tr]
        bn = fit_network(build_risknet(), cases_to_samples(tr_sub), alpha=1.0)
        sensors = fit_sensors(tr_sub, SENSORS, iters=250)
        adm_tr = infer_possible(tr_sub)
        row = {"训练样本数": n_tr}
        for name in ["RulesOnly", "BNOnly", "DSOnly", "CRHF"]:
            cfg = SYSTEMS[name]
            need = cfg.use_symbolic or cfg.warm_start
            r = evaluate(test.cases, bn, cfg, adm_te if need else None, sensors=sensors)
            row[f"{name}_acc"] = round(r["metrics"]["accuracy"], 4)
            row[f"{name}_f1"] = round(r["metrics"]["macro_f1"], 4)
        scarce_rows.append(row)
        _log(f"  n_train={n_tr}: " + " ".join(f"{k}={v}" for k, v in row.items() if k.endswith("_acc")))
    V.save_csv(scarce_rows, "E6_scarcity.csv")
    V.line([r["训练样本数"] for r in scarce_rows],
           {n: [r[f"{n}_acc"] for r in scarce_rows] for n in ["RulesOnly", "BNOnly", "DSOnly", "CRHF"]},
           "训练样本数（对数轴）", "测试准确率", "数据稀缺条件下各方法的准确率",
           "E6_scarcity.png")

    # ---- (2) 观测噪声鲁棒性 ----
    noise_rows = []
    for nz in [0.0, 0.10, 0.20, 0.30]:
        te_n = build_cases(n=400, seed=555, nsl=nsl, nvd=nvd, noise=nz)
        bn = fit_network(build_risknet(), cases_to_samples(train.cases), alpha=1.0)
        sensors = fit_sensors(train.cases, SENSORS, iters=250)
        adm_n = infer_possible(te_n.cases)
        row = {"噪声水平": nz}
        for name in ["RulesOnly", "BNOnly", "DSOnly", "AWCR融合", "CRHF"]:
            if name == "AWCR融合":
                preds = []
                for c in te_n.cases:
                    dd, _ = ds_stage_distribution(c, "AWCR", sensors)
                    preds.append(STAGES[int(np.argmax(dd))])
                row[f"{name}_acc"] = round(metrics(preds, [c.true_stage for c in te_n.cases])["accuracy"], 4)
                continue
            cfg = SYSTEMS[name]
            need = cfg.use_symbolic or cfg.warm_start
            r = evaluate(te_n.cases, bn, cfg, adm_n if need else None, sensors=sensors)
            row[f"{name}_acc"] = round(r["metrics"]["accuracy"], 4)
        noise_rows.append(row)
        _log(f"  noise={nz}: " + " ".join(f"{k}={v}" for k, v in row.items() if k.endswith("_acc")))
    V.save_csv(noise_rows, "E6_noise.csv")
    V.line([r["噪声水平"] for r in noise_rows],
           {n: [r[f"{n}_acc"] for r in noise_rows]
            for n in ["RulesOnly", "BNOnly", "DSOnly", "AWCR融合", "CRHF"]},
           "观测噪声水平", "测试准确率", "观测噪声下各方法的鲁棒性", "E6_noise.png")

    # ---- (3) 完整消融（干净测试集，训练充分）----
    bn_full = fit_network(build_risknet(), cases_to_samples(train.cases), alpha=1.0)
    sensors_full = fit_sensors(train.cases, SENSORS, iters=250)
    ab_rows = []
    for name in ["RulesOnly", "BNOnly", "DSOnly", "CRHF-noCon", "CRHF-noArb", "CRHF"]:
        cfg = SYSTEMS[name]
        need = cfg.use_symbolic or cfg.warm_start
        r = evaluate(test.cases, bn_full, cfg, adm_te if need else None, sensors=sensors_full)
        m = r["metrics"]
        ab_rows.append({
            "系统": name,
            "准确率": round(m["accuracy"], 4),
            "宏F1": round(m["macro_f1"], 4),
            "规则一致性": round(m["rule_consistency"], 4),
            "可解释率": round(m["explainable"], 4),
            "单案例耗时ms": round(m["ms_per_case"], 3),
        })
    V.save_csv(ab_rows, "E6_ablation.csv")
    V.grouped_bar([r["系统"] for r in ab_rows],
                  {"准确率": [r["准确率"] for r in ab_rows],
                   "宏F1": [r["宏F1"] for r in ab_rows],
                   "规则一致性": [r["规则一致性"] for r in ab_rows],
                   "可解释率": [r["可解释率"] for r in ab_rows]},
                  "指标值", "CRHF 及其消融变体的综合对比", "E6_ablation.png", ylim=(0, 1))

    # ---- (4) 规则可靠度 ρ / 门控阈值 τ 的敏感性 ----
    rho_rows = []
    for rho in [0.0, 0.3, 0.5, 0.7, 0.85, 1.0]:
        cfg = CRHFConfig("CRHF", use_symbolic=True, use_arbitration=True, rule_reliability=rho)
        r = evaluate(test.cases, bn_full, cfg, adm_te, sensors=sensors_full)
        rho_rows.append({"规则可靠度rho": rho,
                         "准确率": round(r["metrics"]["accuracy"], 4),
                         "宏F1": round(r["metrics"]["macro_f1"], 4)})
    V.save_csv(rho_rows, "E6_rho.csv")
    V.line([r["规则可靠度rho"] for r in rho_rows],
           {"准确率": [r["准确率"] for r in rho_rows], "宏F1": [r["宏F1"] for r in rho_rows]},
           "规则层可靠度 ρ", "指标值", "规则约束强度的敏感性（ρ=1 为硬约束）", "E6_rho.png")

    gate_rows = []
    for gate in [0.0, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]:
        cfg = CRHFConfig("CRHF", use_symbolic=True, use_arbitration=True, gate=gate)
        r = evaluate(test.cases, bn_full, cfg, adm_te, sensors=sensors_full)
        gate_rows.append({"门控阈值tau": gate,
                          "准确率": round(r["metrics"]["accuracy"], 4),
                          "宏F1": round(r["metrics"]["macro_f1"], 4),
                          "可解释率": round(r["metrics"]["explainable"], 4)})
    V.save_csv(gate_rows, "E6_gate.csv")
    V.line([r["门控阈值tau"] for r in gate_rows],
           {"准确率": [r["准确率"] for r in gate_rows], "宏F1": [r["宏F1"] for r in gate_rows]},
           "不确定性门控阈值 τ", "指标值",
           "门控阈值敏感性（τ=0 从不启用规则，τ=1 始终启用）", "E6_gate.png")

    R["E6"] = {"scarcity": scarce_rows, "noise": noise_rows, "ablation": ab_rows,
               "rho": rho_rows, "gate": gate_rows}
    return R["E6"]


# ======================================================================================
# E7 综合：复杂度与准确率的权衡
# ======================================================================================
def e7_tradeoff() -> Dict[str, object]:
    _log("E7 复杂度-精度权衡")
    rows = [
        {"方法": "正向链接", "复杂度": "O(|R|·|F|^k)", "实测耗时ms": None, "准确率": None},
    ]
    R["E7"] = {"note": "由 E1/E3/E5/E6 的实测数据汇总，不单独运行"}
    return R["E7"]


# ======================================================================================
# 主入口
# ======================================================================================
def main(which: Sequence[str] = ()) -> int:
    t_all = time.perf_counter()
    _log("加载真实数据 …")
    nsl = load_nslkdd(max_per_file=6000, seed=7)
    nvd = load_nvd()
    _log(f"NSL-KDD {len(nsl)} 条；NVD {len(nvd)} 条")

    train = build_cases(n=1000, seed=2024, nsl=nsl, nvd=nvd)
    test = build_cases(n=600, seed=99, nsl=nsl, nvd=nvd)
    train.save_csv(ROOT / "data" / "processed" / "train_cases.csv")
    test.save_csv(ROOT / "data" / "processed" / "test_cases.csv")
    _log(f"训练集 {len(train)}，测试集 {len(test)}")

    sensors = fit_sensors(train.cases, SENSORS, iters=300)
    bn = fit_network(build_risknet(), cases_to_samples(train.cases), alpha=1.0)

    todo = set(which) if which else {"E1", "E2", "E3", "E4", "E5", "E6", "E7"}

    # 支持分段运行：先读回已有结果，避免覆盖先前实验
    prev_path = OUT / "results.json"
    if prev_path.exists():
        try:
            prev = json.loads(prev_path.read_text(encoding="utf-8"))
            for k, v in prev.items():
                R.setdefault(k, v)
        except Exception:
            pass

    runners = {
        "E1": lambda: e1_deterministic(),
        "E2": lambda: e2_ladder(),
        "E3": lambda: e3_bn_inference(test),
        "E4": lambda: e4_ds(test, sensors),
        "E5": lambda: e5_compare(test, sensors, bn),
        "E6": lambda: e6_hybrid(train, test, nsl, nvd),
        "E7": lambda: e7_tradeoff(),
    }
    for key in ["E1", "E2", "E3", "E4", "E5", "E6", "E7"]:
        if key not in todo:
            continue
        try:
            runners[key]()
        except Exception:
            _log(f"{key} 失败:\n{traceback.format_exc()}")
            R.setdefault("errors", {})[key] = traceback.format_exc()

    meta = {
        "nsl_records": len(nsl),
        "nvd_records": len(nvd),
        "train": len(train),
        "test": len(test),
        "stage_counts": test.stage_counts(),
        "sensor_accuracy": {s.name: round(float(np.mean([sensor_accuracy(c, s) for c in test.cases])), 4)
                            for s in sensors},
        "elapsed_s": round(time.perf_counter() - t_all, 1),
    }
    R["meta"] = meta
    V.save_json(R, "results.json")
    _log(f"全部完成，用时 {meta['elapsed_s']} 秒")
    print(json.dumps({k: v for k, v in R.items() if k in ("meta",)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
