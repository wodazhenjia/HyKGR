"""第三轮微调：再压掉约 150 字，确保严格低于 8000。"""

from __future__ import annotations

import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "deliverables" / "build_report.py"

PAIRS = [
    (
        '''         "该拓扑刻意植入了两处真实世界高频错误：一是 DMZ 到办公区的 SMB(445) 未收敛，"
         "二是运维区到核心区全端口放通。二者叠加构成了一条从互联网直达核心数据库的 6 跳攻击链："
         "internet → web-01 → mail-01 → ws-03 → jump-01 → db-01，为确定性推理提供了有实质深度的验证目标。"
         "同时 dns-01 无漏洞、mon-01 非关键资产，构成“死路”，用于检验推理器的不可达证明能力。")''',
        '''         "该拓扑植入两处真实世界高频错误：DMZ 到办公区的 SMB(445) 未收敛、运维区到核心区全端口放通。"
         "二者叠加构成从互联网直达核心库的 6 跳攻击链：internet → web-01 → mail-01 → ws-03 → jump-01 → db-01。"
         "同时 dns-01 无漏洞、mon-01 非关键资产，构成“死路”，用于检验不可达证明能力。")''',
    ),
    (
        '''         "领域本体包含 6 类概念：主机、安全域、服务、漏洞、账号、权限级别。对应 23 个谓词，"
         "其中内涵谓词（由规则定义）如 Exploitable、Compromised、RootPriv、DataBreach、HighRisk；"
         "外延谓词（由事实给出）如 Host、Zone、Service、Vuln、Unpatched、Reachable、Account、CriticalAsset。")''',
        '''         "本体含 6 类概念（主机、安全域、服务、漏洞、账号、权限）与 23 个谓词：内涵谓词由规则定义"
         "（Exploitable、Compromised、RootPriv、DataBreach、HighRisk），外延谓词由事实给出"
         "（Host、Zone、Service、Vuln、Unpatched、Reachable、Account、CriticalAsset）。")''',
    ),
    (
        '''    bullet(doc, "从零实现一阶谓词归结演绎引擎（不依赖任何推理库），包含 Skolem 化、最一般合一、"
                "因子化、支持集策略、谓词索引、包含消去与子句选择启发式，并可完整输出证明树与逐步推理路径；")''',
        '''    bullet(doc, "从零实现一阶归结引擎（不依赖推理库），含 Skolem 化、合一、因子化、支持集、谓词索引、"
                "包含消去与子句选择启发式，可输出证明树与逐步推理路径；")''',
    ),
    (
        '''    bullet(doc, "在同一 Campus-Net 场景下实现贝叶斯网络（变量消元与似然加权）与 D-S 证据理论（五种经典组合规则），"
                "并完成精度、复杂度、参数敏感性、抗干扰四个维度的量化对比；")''',
        '''    bullet(doc, "在同一场景下实现贝叶斯网络（VE 与 LW）与 D-S（五种组合规则），并完成精度、复杂度、"
                "参数敏感性、抗干扰四维量化对比；")''',
    ),
]


def main() -> int:
    src = io.open(TARGET, encoding="utf-8").read()
    ok = 0
    for i, (old, new) in enumerate(PAIRS, 1):
        if src.count(old) != 1:
            print(f"✗ R{i} 未命中")
            continue
        src = src.replace(old, new)
        ok += 1
    io.open(TARGET, "w", encoding="utf-8", newline="\n").write(src)
    print(f"完成 {ok}/{len(PAIRS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
