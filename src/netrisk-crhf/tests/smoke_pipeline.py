"""端到端冒烟测试：数据 → BN → D-S → 符号层 → CRHF。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from src.evidence.dataset import STAGES, build_cases
from src.evidence.nslkdd import load_nslkdd
from src.evidence.nvd import load_nvd
from src.evidence.sensors import SENSORS, fit_sensors, sensor_accuracy
from src.prob.bayesnet import posterior
from src.prob.learn import cases_to_samples, fit_network
from src.scenario.risknet import build_risknet
from src.hybrid.symbolic import infer_possible
from src.hybrid.crhf import SYSTEMS, evaluate, ds_stage_distribution


def main():
    print("== 真实数据加载 ==")
    nsl = load_nslkdd(max_per_file=4000, seed=7)
    print("  NSL-KDD:", len(nsl), "|", nsl.category_counts())
    nvd = load_nvd()
    print("  NVD:", len(nvd), "| CVSS>=9 比例:", nvd.summary()["high_rate_ge_9"])

    print("\n== 案例集 ==")
    tr = build_cases(n=600, seed=2024, nsl=nsl, nvd=nvd)
    te = build_cases(n=600, seed=99, nsl=nsl, nvd=nvd)
    print("  train:", tr.stage_counts(), "leak", round(tr.leak_rate(), 3))
    print("  test :", te.stage_counts(), "leak", round(te.leak_rate(), 3))

    print("\n== 贝叶斯网络：专家参数 vs 学习参数 ==")
    bn_expert = build_risknet()
    samples = cases_to_samples(tr.cases)
    bn_learned = fit_network(bn_expert, samples, alpha=1.0)
    for name, bn in (("专家", bn_expert), ("学习", bn_learned)):
        print(f"  {name}: P(data_leak=1) =", round(float(posterior(bn, "data_leak")[1]), 4))

    print("\n== D-S 单案例 ==")
    c = te.cases[1]
    sensors = fit_sensors(tr.cases, SENSORS, iters=300, lr=0.6)
    print("  传感器标定完成；单源准确率：",
          {s.name: round(float(np.mean([sensor_accuracy(x, s) for x in te.cases])), 3) for s in sensors})
    print("  obs:", c.obs_dict(), "ids=", c.ids_alert, "truth:", c.true_stage)
    for rule in ["Dempster", "Yager", "Murphy", "Jousselme", "PCR5", "AWCR"]:
        dd, k = ds_stage_distribution(c, rule, sensors)
        print(f"  {rule:<10}", np.round(dd, 3), "->", STAGES[int(np.argmax(dd))], "K=%.3f" % k)

    print("\n== 符号层 ==")
    adm_te = infer_possible(te.cases)
    print(f"  剪枝率 {adm_te.pruning_ratio():.3f}, 规则命中率 {np.mean([h > 0 for h in adm_te.rule_hits]):.3f}")

    print("\n== 系统对比（测试集 600 案例）==")
    for name, cfg in SYSTEMS.items():
        for bn_name, bn in (("expert", bn_expert), ("learned", bn_learned)):
            if name == "RulesOnly" and bn_name == "learned":
                continue
            need_adm = cfg.use_symbolic or cfg.warm_start
            r = evaluate(te.cases, bn, cfg, adm_te if need_adm else None, sensors=sensors)
            m = r["metrics"]
            print(
                f"  {name + '/' + bn_name:<22} acc={m['accuracy']:.4f} f1={m['macro_f1']:.4f} "
                f"cons={m['rule_consistency']:.3f} expl={m['explainable']:.3f} {m['ms_per_case']:.2f}ms"
            )


if __name__ == "__main__":
    main()
