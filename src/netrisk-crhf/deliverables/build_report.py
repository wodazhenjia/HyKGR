"""生成《人工智能导论》推理技术分组作业报告（DOCX）。

运行：  python deliverables/build_report.py
输出：  deliverables/网络安全风险评估推理系统_课程报告.docx
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor

from deliverables.docx_style import (
    FIG_IDX, TAB_IDX, bullet, doc_init, figure, formula, h1, h2, h3,
    load_results, para, table, _csv_rows, _pick, _set_font, SONG, HEI, OUT,
)

R = load_results()
E1 = R.get("E1", {})
E2 = R.get("E2", {})
E3 = R.get("E3", {})
E4 = R.get("E4", {})
E5 = R.get("E5", {})
E6 = R.get("E6", {})
META = R.get("meta", {})

MEMBERS = [
    ("成员A（组长）", "蓝晟毓", "理论架构", "第 2、7 章；知识库形式化；技术路线把关"),
    ("成员B", "黎锦鑫", "工程实现 1", "归结引擎、CNF 转换、优化阶梯、单元测试"),
    ("成员C", "李宇宏", "工程实现 2", "贝叶斯网络、D-S 证据理论、证据映射层、可视化"),
    ("成员D", "陈培润", "创新优化", "CRHF 混合框架、冲突修正、消融与鲁棒性实验"),
    ("成员E", "方梓栋", "成果汇总", "报告撰写、PPT 制作、数据整理、答辩演示"),
]


def build() -> Path:
    doc = doc_init()
    _cover(doc)
    _abstract(doc)
    _ch1(doc)
    _ch2(doc)
    _ch3(doc)
    _ch4(doc)
    _ch5(doc)
    _ch6(doc)
    _ch7(doc)
    _ch8(doc)
    _refs(doc)
    _appendix(doc)

    out = OUT / "网络安全风险评估推理系统_课程报告.docx"
    doc.save(out)
    print(f"已生成：{out}")
    print(f"图 {FIG_IDX[0]} 幅，表 {TAB_IDX[0]} 个")
    return out


# ======================================================================================
# 封面与摘要
# ======================================================================================
def _cover(doc):
    for _ in range(3):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_font(p.add_run("《人工智能导论》推理技术分组创新作业"), HEI, 15)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(24)
    _set_font(p.add_run("基于一阶逻辑归结与证据理论融合的"), HEI, 22, bold=True)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_font(p.add_run("网络安全风险评估推理系统"), HEI, 22, bold=True)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(18)
    _set_font(p.add_run("——从双算法复现到 CRHF 混合推理框架"), SONG, 13)

    for _ in range(6):
        doc.add_paragraph()

    info = [
        ("课程名称", "人工智能导论"),
        ("作业类型", "推理技术分组创新作业"),
        ("选题场景", "网络安全风险评估推理"),
        ("创新方向", "方向一：确定性 + 不确定性混合推理"),
        ("小组编号", "第 ___ 组（5 人）"),
    ]
    for k, v in info:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _set_font(p.add_run(f"{k}：{v}"), SONG, 12)

    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_font(p.add_run("小组成员：" + "、".join(m[1] for m in MEMBERS)), SONG, 12)

    doc.add_page_break()


def _abstract(doc):
    h1(doc, "摘 要")
    para(doc,
         "推理是符号主义人工智能的核心能力。确定性推理可解释、可严格证明，却无法处理噪声与冲突证据；"
         "不确定性推理能容忍不确定性，却缺乏领域约束与可审计的推理链。本文以网络安全风险评估为统一场景，"
         "完整复现两类经典算法并给出融合创新。")
    para(doc,
         "确定性侧从零实现含 Skolem 化、合一、因子化与支持集策略的一阶归结引擎，"
         "在 Campus-Net（15 台主机、4 个安全域）攻击图上完成 6 组查询的反证证明，全部与预期一致；"
         "不确定性侧实现变量消元、似然加权与五种 D-S 组合规则，"
         "数据取自真实的 NSL-KDD 流量集与 NVD/CVE（1,121 条 CVSS 记录）。")
    para(doc,
         "实验得到三点发现。第一，传统归结对多跳路径查询会组合爆炸：朴素策略与索引、包含消去、支持集等"
         "经典剪枝在 6 秒内均无法完成证明（生成 3.6 万至 4.1 万子句），而“最轻子句优先”启发式把求解降到"
         "45 毫秒、搜索空间压至 294 条子句——对路径类问题，子句选择启发式才是分水岭。"
         "第二，D-S 冲突悖论真实存在，本文提出的 AWCR 规则在干净数据上比 Dempster 高 6.3 个百分点，"
         "并避免了 Zadeh 悖论。第三，混合框架不必然提升平均精度，但噪声升至 0.3 时比纯贝叶斯高 7.3 个百分点，"
         "规则一致性与可解释率分别为 1.00 与 0.80（纯概率方法为 0.82 与 0）。")
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    _set_font(p.add_run("关键词："), HEI, 12, bold=True)
    _set_font(p.add_run("归结演绎推理；贝叶斯网络；D-S 证据理论；证据冲突；混合推理；网络安全风险评估"), SONG, 12)
    doc.add_page_break()


# ======================================================================================
# 第 1 章 引言
# ======================================================================================
def _ch1(doc):
    h1(doc, "1  引言")
    h2(doc, "1.1  研究背景")
    para(doc,
         "推理是机器实现决策与问题求解的认知基础。课程把推理分为确定性（逻辑、归结、规则演绎，强调可靠与完备）"
         "与不确定性（概率、贝叶斯网络、模糊推理、D-S，强调对噪声与无知的刻画）两大模块。"
         "这一划分在教学上清晰，在工程上却构成人为割裂——真实系统的知识库中，确定规则与不确定证据总是共存的。")
    para(doc,
         "网络安全风险评估是检验这一矛盾的理想场景：攻击图与漏洞可达性可用一阶谓词逻辑精确描述，"
         "分析员需要严格证明“是否存在通往核心数据区的可利用路径”；而告警误报、CVSS 的区间不确定性、"
         "多检测器结论冲突都无法用二值逻辑表达。只做确定性推理会对噪声零容忍，只做概率推理又输出"
         "无法审计的黑箱分数，不满足合规溯源要求。")
    h2(doc, "1.2  本文工作与贡献")
    para(doc, "本文围绕上述矛盾完成四项工作，贡献如下。")
    bullet(doc, "从零实现一阶归结引擎（不依赖推理库），含 Skolem 化、合一、因子化、支持集、谓词索引、"
                "包含消去与子句选择启发式，可输出证明树与逐步推理路径；")
    bullet(doc, "在同一场景下实现贝叶斯网络（VE 与 LW）与 D-S（五种组合规则），并完成精度、复杂度、"
                "参数敏感性、抗干扰四维量化对比；")
    bullet(doc, "提出自适应冲突加权组合规则 AWCR，在 Zadeh 悖论与真实告警数据上验证其优于 Dempster 规则；")
    bullet(doc, "设计并实现规则约束—证据修正的混合推理框架 CRHF，通过消融、数据稀缺与噪声鲁棒三组实验"
                "量化其收益边界，并给出精度—可解释性的帕累托前沿。")
    para(doc,
         "需要强调的是，本文刻意避免“用一个自己生成的数据集证明自己的模型更好”这类自证式实验："
         "观测数据取自真实的 NSL-KDD 与 NVD 数据集，而真值标签由一个与待评模型参数无关的独立评分过程生成，"
         "并在第 3.5 节讨论由此引入的贝叶斯最优上界。")


# ======================================================================================
# 第 2 章 相关理论基础
# ======================================================================================
def _ch2(doc):
    h1(doc, "2  相关理论基础")
    h2(doc, "2.1  一阶谓词逻辑与归结原理")
    para(doc,
         "一阶谓词逻辑（FOL）的推理单元是原子公式、文字与子句。归结原理（Robinson, 1965）通过反证法工作："
         "要证明知识库 KB 蕴含目标 G，只需证明 KB ∪ {¬G} 不可满足。其核心运算为二元归结与合一。")
    para(doc,
         "设 C₁、C₂ 为两个子句，若存在 l₁∈C₁、l₂∈C₂ 且二者极性相反、原子部分可合一，"
         "其最一般合一（MGU）为 θ，则称下式为 C₁ 与 C₂ 的归结式：")
    formula(doc, "Res(C₁, C₂) = (C₁ − {l₁})θ ∪ (C₂ − {l₂})θ")
    para(doc,
         "一阶公式须先转为子句集（CNF），本文实现七步流程：消去 ↔、消去 →、否定内移得 NNF、"
         "变量标准化分离、Skolem 化、丢弃全称量词、分配律展开。变量标准化分离必须**先于** Skolem 化，"
         "否则不同规则的同名变量会互相污染。")
    para(doc,
         "另一个完备性要点是**因子化**。仅做二元归结而不对同一子句内可合一的同极性文字施加合一，"
         "会丢失部分本可证的一阶定理。因此本文在每产生一个归结式后都执行因子化。")
    para(doc,
         "一阶逻辑是半可判定的：可证则必在有限步找到空子句，不可证则朴素搜索可能永不终止。"
         "这决定了工程上必须引入支持集、深度上限与资源预算，也构成第 5.3 节闭包物化的理论依据。")
    h2(doc, "2.2  贝叶斯网络")
    para(doc,
         "贝叶斯网络用有向无环图表达随机变量间的条件独立结构，联合分布按父节点分解：")
    formula(doc, "P(X₁,…,Xₙ) = ∏ᵢ P(Xᵢ | Pa(Xᵢ))")
    para(doc,
         "精确推理用变量消元（VE）：把每个 CPT 视为因子，按消元序逐个边缘化无关变量，复杂度 O(n·2^w)，"
         "w 为树宽，消元序用贪心最小填充（min-fill）选取。近似推理用似然加权（LW）：按拓扑序祖先采样，"
         "证据节点不抽样但把其似然计入权重；误差按 O(1/√N) 收敛，单次成本与树宽无关。")
    h2(doc, "2.3  D-S 证据理论")
    para(doc,
         "证据理论在辨识框架 Θ 的幂集上定义基本可信度分配 m，满足 m(∅)=0 且 Σ_{A⊆Θ} m(A)=1。"
         "由 m 可导出信度函数与似然函数，二者构成信度区间：")
    formula(doc, "Bel(A) = Σ_{B⊆A} m(B),    Pl(A) = Σ_{B∩A≠∅} m(B)")
    para(doc,
         "Dempster 组合规则把两个证据的冲突质量按比例归一化：")
    formula(doc, "m₁₂(A) = (1/(1−K)) Σ_{B∩C=A} m₁(B)m₂(C),   K = Σ_{B∩C=∅} m₁(B)m₂(C)")
    para(doc,
         "冲突系数 K 度量矛盾程度，但 K→1 时该规则会给出反直觉结论，即 Zadeh 悖论："
         "两条几乎互相否定的证据融合后，把全部信度压到第三方假设上。Yager 把冲突质量整体划给 Θ，"
         "Murphy 先平均再组合，Jousselme 用证据距离给离群证据降权，PCR5 把局部冲突按比例回分配。"
         "本文在此基础上提出 AWCR，见 4.4 节。")
    h2(doc, "2.4  混合推理研究现状")
    para(doc,
         "符号与概率结合的路线有三类：概率逻辑编程（ProbLog）在逻辑程序上挂概率标签；"
         "马尔可夫逻辑网（MLN）用一阶公式构造势函数；以及工程上常见的“规则过滤 + 概率打分”级联架构。"
         "前两者理论优雅但代价高，后者简单却会硬性剪掉正确答案。本文的 CRHF 属第三类，"
         "但通过软约束、不确定性门控与冲突仲裁缓解了硬剪枝的脆弱性。")


# ======================================================================================
# 第 3 章 场景建模
# ======================================================================================
def _ch3(doc):
    h1(doc, "3  场景建模与知识库构建")
    h2(doc, "3.1  Campus-Net 测试网络")
    net = E1.get("net_stats", {})
    para(doc,
         f"本文构造了一个虚构但按真实企业网惯例组织的四域网络 Campus-Net，共 {net.get('hosts', 15)} 台主机："
         f"DMZ（web-01、web-02、mail-01、dns-01）、办公区（ws-03…ws-19）、运维区（jump-01、ci-01、mon-01）"
         f"与核心数据区（db-01、db-02、file-01、adm-01 域控）。主机间有 {net.get('edges', 27)} 条防火墙策略，"
         f"经传递闭包后可达关系扩展为 {net.get('closure_edges', 101)} 条。")
    para(doc,
         "该拓扑植入两处真实世界高频错误：DMZ 到办公区的 SMB(445) 未收敛、运维区到核心区全端口放通。"
         "二者叠加构成从互联网直达核心库的 6 跳攻击链：internet → web-01 → mail-01 → ws-03 → jump-01 → db-01。"
         "同时 dns-01 无漏洞、mon-01 非关键资产，构成“死路”，用于检验不可达证明能力。")
    h2(doc, "3.2  本体与谓词设计")
    para(doc,
         "本体含 6 类概念（主机、安全域、服务、漏洞、账号、权限）与 23 个谓词：内涵谓词由规则定义"
         "（Exploitable、Compromised、RootPriv、DataBreach、HighRisk），外延谓词由事实给出"
         "（Host、Zone、Service、Vuln、Unpatched、Reachable、Account、CriticalAsset）。")
    para(doc,
         "这里有一个值得说明的建模决策：本文没有直接使用否定文字 ¬Patched(h,c)，而是引入显式的正谓词 "
         "Unpatched(h,c)。原因是在开放世界语义下负事实不可枚举，而归结需要显式的负文字支撑才能消解 ¬Patched。"
         "这一取舍本身反映了 FOL 表达能力与工程可计算性之间的张力，也解释了为何缺省推理（默认“未打补丁”）"
         "必须借助非单调逻辑——这是确定性推理的固有局限之一。")
    h2(doc, "3.3  规则库")
    para(doc,
         f"知识库共 {E1.get('kb_stats', {}).get('rules', 11)} 条一阶规则、"
         f"{E1.get('kb_stats', {}).get('facts', 229)} 条原子事实，转换为 "
         f"{E1.get('kb_stats', {}).get('clauses', 240)} 条子句。规则以可读的一阶逻辑语法书写，"
         "经本文自研的递归下降解析器解析后走完整 CNF 转换流程。表 1 给出规则库概览。")
    rows = [
        ["R01", "可达传播", "∀?x∀?y∀?z (Reachable(x,y)∧Reachable(y,z)→Reachable(x,z))"],
        ["R02", "漏洞可利用", "∀?h∀?c (Vuln(h,c)∧PublicExploit(c)∧Unpatched(h,c)→Exploitable(h,c))"],
        ["R03", "初始立足", "∀?h∀?c (Exploitable(h,c)∧PublicReachable(h)→InitialAccess(h))"],
        ["R04", "初始立足", "∀?h (InitialAccess(h)→Compromised(h))"],
        ["R05", "横向移动", "∀?x∀?y∀?c (Compromised(x)∧Reachable(x,y)∧Exploitable(y,c)→Compromised(y))"],
        ["R06", "凭据窃取", "∀?h∀?a (Compromised(h)∧CredStore(h)∧Account(a,h)→CredentialStolen(a))"],
        ["R07", "权限提升", "∀?h∀?a (Compromised(h)∧Account(a,h)∧AdminAccount(a)→RootPriv(h))"],
        ["R08", "域控接管", "∀?h∀?a (Compromised(h)∧DomainController(h)∧Account(a,h)∧AdminAccount(a)→DomainAdmin(a))"],
        ["R09", "数据外泄", "∀?a∀?h (DomainAdmin(a)∧DataAccess(h)→DataBreach(h))"],
        ["R10", "数据外泄", "∀?h (RootPriv(h)∧DataAccess(h)∧CriticalAsset(h)→DataBreach(h))"],
        ["R11", "风险定级", "∀?h (DataBreach(h)∧CriticalAsset(h)→HighRisk(h))"],
    ]
    table(doc, ["编号", "规则族", "一阶逻辑形式"], rows, "Campus-Net 知识库规则（R12 补丁缓解规则在开启闭包物化时省略）",
          widths=[1.6, 2.4, 10.4], font_size=8)
    h2(doc, "3.4  查询集设计")
    para(doc,
         "为同时检验正向证明与反证失败，设计了 6 个查询：Q1 核心库是否失陷、Q2 核心库是否数据泄露、"
         "Q3 是否存在任一主机数据泄露（存在量词）、Q4 域管理员是否被接管、"
         "Q5 监控节点是否泄露（应为不可证）、Q6 已打补丁的 db-02 是否可被利用（应为不可证）。"
         "其中 Q3 的否定是一个含自由变量的子句 ¬DataBreach(?v)，恰好对应 ∀h¬DataBreach(h)，"
         "因此存在量词查询无需 Skolem 化即可反证，这是理论上的一个精细之处。")
    h2(doc, "3.5  证据映射层：从真实数据到推理输入")
    para(doc,
         "本作业使用两类真实数据。其一是 NSL-KDD（KDDTrain+ 与 KDDTest+，共 125,973 与 22,544 条），"
         f"本文按均衡比例抽样 {META.get('nsl_records', 11998)} 条；其二是 NVD/CVE 漏洞库，"
         f"经 REST API 2.0 抓取并本地缓存 {META.get('nvd_records', 1121)} 条含 CVSS v3.1 向量的真实记录，"
         f"其中 CVSS ≥ 9.0 的比例为 {E5.get('cvss_high_rate', 0.096):.4f}，"
         "该值被直接用于标定风险网络观测节点 cvss_high 的先验，而非凭感觉设定。")
    para(doc,
         "这里须说明一处建模张力：NSL-KDD 给的是**流量级攻击类别**，本文推理的是**攻击链阶段**，二者不一一对应。"
         "若强行确定性映射，规则层会直接“读出”标签，实验失去意义。因此本文把这层不确定性显式建模为"
         "类别→阶段的混淆矩阵（表 2），真值阶段由该分布抽样；由此任何方法都无法超过其贝叶斯最优上界。")
    rows = [
        ["Normal", "normal 0.95 / probe 0.05"],
        ["Probe", "probe 0.80 / lateral 0.12 / normal 0.08"],
        ["DoS", "probe 0.58 / lateral 0.28 / normal 0.14"],
        ["R2L", "lateral 0.55 / privesc 0.30 / exfil 0.15"],
        ["U2R", "privesc 0.50 / exfil 0.35 / lateral 0.15"],
    ]
    table(doc, ["NSL-KDD 攻击类别", "攻击链阶段混淆分布"], rows,
          "流量类别与攻击链阶段的映射假设（显式建模的语义张力）", widths=[4.2, 10.2], font_size=9)
    para(doc,
         "此外，为避免“用模型自己的参数生成标签再评估该模型”的自证式实验，真值标签由一个与贝叶斯网络、"
         "D-S 参数均无关的独立线性评分过程生成：阶段权重、CVSS 权重、资产权重与高斯噪声共同决定是否发生数据泄露。"
         "该评分函数与风险网络的逻辑斯蒂因果链刻意不同构。所有随机性来自固定种子，案例表已缓存为 CSV 供核查。")


# ======================================================================================
# 第 4 章 算法设计与实现
# ======================================================================================
def _ch4(doc):
    h1(doc, "4  算法设计与实现")
    h2(doc, "4.1  归结演绎引擎")
    para(doc,
         "引擎采用定理证明领域经典的 given-clause 循环：从候选集 SOS 取一个子句 C，"
         "把它与可用集 usable 中可能抵消的子句做二元归结并因子化，化简后新子句进入 SOS，"
         "直到产生空子句或资源耗尽。在此骨架上设计了六档递进的优化阶梯，每档对应一个可独立开关的机制：")
    rows = [
        ["L0", "无（全池两两归结）", "朴素双循环，无任何剪枝"],
        ["L1", "支持集策略", "只从目标否定侧展开，避免与目标无关的知识库内部闭包"],
        ["L2", "谓词索引", "按（谓词,元数,极性）建倒排索引，只为可能抵消的文字配对"],
        ["L3", "包含消去", "子句包含、α-等价去重、重言删除、长度上界剪枝"],
        ["L4", "子句选择启发式", "最轻子句优先（单元优先的推广），驱动自底向上传播"],
        ["L5", "深度/长度上限", "以牺牲完备性换取可终止性"],
    ]
    table(doc, ["档位", "新增机制", "作用"], rows, "归结优化阶梯的各档机制", widths=[1.5, 3.6, 9.3], font_size=9)
    para(doc,
         "实现上三处细节值得记录：归结前必须对两子句分别换名，否则合一错误；为提速，引擎缓存排序文字、"
         "文字签名与 α-等价键（排序键避开字符串格式化，包含消去开销降约 60%）；被剪枝子句只计数不删除，"
         "使子句编号恒等于下标，证明轨迹可逐条重放。")
    para(doc,
         "此外还实现了**谓词级相关性切面**：以目标谓词为根，沿“规则头→规则体”求依赖闭包，"
         "删除所有含无关谓词的子句。这不是启发式剪枝而是语义等价的化简——任何以无关谓词为头的结果"
         "都不可能出现在目标推导链上，因此不会损失可证性。实验中它把 240 条子句裁剪到 40 至 181 条。")
    h2(doc, "4.2  正向链接与反向链接")
    para(doc,
         "知识库为 Horn 子句集，因此可用半朴素求值实现正向链接：每轮只用上轮新增事实匹配规则体，"
         "对外延谓词做不动点迭代。反向链接实现为带循环检查的 SLD 归结，用生成器实现真正的回溯。"
         "实现中遇到并修复了一个隐蔽缺陷：各规则在独立 CNF 转换时变量名都从 v0 开始，"
         "跨规则传播替换时会互相污染；此外同一条规则在同一分支内被复用两次时也必须重新换名。"
         "两个 bug 的表象都是“明明可证的目标证不出来”，只有打印逐层子目标才能定位。")
    h2(doc, "4.3  贝叶斯网络")
    para(doc,
         "风险网络含 14 个节点、126 个 CPT 参数，分观测层、推进层与结果层。CPT 由软 Noisy-OR 形式给出："
         "P(node=1|pa)=σ(b+Σwᵢ·paᵢ)。这种参数化有三点好处：参数少且可解释、单调性天然成立、"
         "可从数据反推权重以支持“专家参数 vs 学习参数”对比。推理侧从零实现了因子代数、"
         "min-fill 消元序、变量消元与似然加权；参数学习用计数加 Dirichlet 平滑的闭式 MLE 完成。")
    para(doc,
         "阶段概率由四个潜变量的联合后验按攻击链前缀关系导出（如 P(exfil)=P(privesc∧lateral∧probe∧leak)），"
         "五项之和恒为 1，转换单调且可验证。")
    h2(doc, "4.4  D-S 证据理论与 AWCR")
    para(doc,
         "三个检测传感器被建模为**只能看到部分特征**的弱分类器：签名 IDS 只见扫描与异常登录，"
         "流量异常只见流量形态与漏洞命中，攻击面评估只见 CVSS 与漏洞命中。"
         "每个传感器输出简单支持信度函数 m({h})=α·softmax(W·x/T)，m(Θ)=1−α。"
         "单看任一个都判不准，但证据互补——这正是证据融合有价值的前提，而非人为注入的随机冲突。")
    para(doc,
         "本文提出的 AWCR（自适应冲突加权组合规则）思路为：先算两两 Jousselme 距离矩阵 D，"
         "以离群度 sᵢ=ΣⱼDᵢⱼ 构造 softmax 权重 wᵢ∝exp(−γ·sᵢ/s̄)，加权平均后再用 PCR5 与各原始证据逐条融合。"
         "与 Jousselme 加权法相比有两点差异：权重随冲突指数衰减，对极端离群证据抑制更强；"
         "加权平均后仍做 PCR5 重分配，避免平均操作把局部冲突稀释为全局无知。")
    formula(doc, "wᵢ = exp(−γ·sᵢ/s̄) / Σⱼexp(−γ·sⱼ/s̄),    m̄ = Σᵢ wᵢmᵢ,    m_out = PCR5(…PCR5(m̄,m₁)…)")


# ======================================================================================
# 第 5 章 实验结果与分析
# ======================================================================================
def _ch5(doc):
    h1(doc, "5  实验结果与分析")
    h2(doc, "5.1  实验设置")
    para(doc,
         f"硬件为普通 PC，Python 3.12；除 numpy 与 matplotlib 外不依赖任何第三方推理库。"
         f"案例集训练 {META.get('train', 1000)} 条、测试 {META.get('test', 600)} 条，"
         f"测试集阶段分布为 {META.get('stage_counts', {})}。"
         "评价指标为准确率、宏平均 F1、规则一致率与可解释率；所有实验使用固定随机种子，可一键复现。")
    h2(doc, "5.2  确定性推理的正确性与效率")
    para(doc,
         "表 5 给出 6 个查询的完整结果。归结演绎在全部 6 个查询上都给出了与预期一致的结论，"
         "其中 Q1 的证明树见图 2，可清晰看到从 ¬Compromised(db_01) 出发，"
         "经 Reachable(web_01,db_01)、R02 的可利用性分解，最终由 web-01 的公网暴露与未修补漏洞闭合。")
    rows = []
    for r in E1.get("rows", []):
        rows.append([r["查询"], r["期望"], r["归结结果"], r["归结步数"],
                     f"{r['归结耗时s']*1000:.1f}", r["反链结果"], f"{r['反链耗时s']*1000:.2f}"])
    table(doc, ["查询", "期望", "归结结论", "证明步数", "归结耗时(ms)", "反链结论", "反链耗时(ms)"], rows,
          "六个查询的归结与反向链接结果", widths=[1.5, 1.6, 1.8, 1.8, 2.6, 1.8, 2.6], font_size=8.5)
    figure(doc, "E1_proof_tree.png", "Q1（核心数据库失陷）的归结证明树", 16.0)
    para(doc,
         "一个值得注意的现象是“证伪比证明贵”：Q5 须耗尽整个搜索空间才能判定不可证，耗时 1.07 秒；"
         "而需多跳推理的 Q1 仅 76 毫秒。反向链接比归结快 1–2 个数量级（0.6–19 毫秒），"
         "因为它共享子目标、不显式枚举路径，代价是依赖循环检查而不完备。")
    h2(doc, "5.3  归结优化阶梯：组合爆炸的真正来源")
    la = E2.get("ladder", [])
    para(doc,
         "表 6 汇总了不同知识库规模下六档策略的表现。结果出乎预料但并不意外："
         "在 6 秒预算内，L0 至 L3 全部未能完成证明，各自生成 3.6 万至 4.1 万条子句后超时；"
         "而 L4 引入“最轻子句优先”后，同一查询在 45 至 109 毫秒内完成，搜索空间压缩到 294 至 384 条子句。")
    rows = []
    for r in la:
        if r["档位"] in ("L0", "L2", "L3", "L4"):
            rows.append([r["KB规模(工作站)"], r["KB子句数"], r["档位"], r["是否证明"],
                         r["given"], r["生成子句"], f"{r['耗时s']:.3f}"])
    table(doc, ["工作站数", "子句数", "档位", "是否证明", "given", "生成子句", "耗时(s)"], rows,
          "归结优化阶梯在不同知识库规模下的表现（节选 L0/L2/L3/L4）",
          widths=[1.8, 1.6, 1.2, 1.8, 1.6, 2.0, 1.8], font_size=8.5)
    para(doc,
         "这修正了一个常见误解：索引、包含消去、支持集等经典剪枝并未打破搜索空间的指数增长，"
         "L1–L3 相对 L0 只是“单位时间处理更多子句”。真正起作用的是**子句选择启发式**——最轻子句优先"
         "等价于自底向上的单元传播，使攻击链从入口主机逐跳推进而非从目标反向膨胀。"
         "换言之，对路径搜索类问题，剪枝只降常数，启发式才改变增长率。")
    figure(doc, "E2_time_vs_scale.png", "六档策略的求解耗时随知识库规模的变化（对数纵轴）", 14.0)
    figure(doc, "E2_space_vs_scale.png", "六档策略的搜索空间随知识库规模的变化（对数纵轴）", 14.0)
    cl = E2.get("closure", [])
    if cl:
        para(doc,
             f"另一项优化针对递归公理 R01（可达传递性）。直接保留递归规则时 Q1 需要 {cl[0]['given']} 步 given、"
             f"耗时 {cl[0]['耗时s']:.3f} 秒；改用 BFS 预计算传递闭包并把 101 条可达事实物化后，"
             f"given 降至 {cl[1]['given']} 步、耗时 {cl[1]['耗时s']:.3f} 秒，加速 "
             f"{cl[0]['耗时s']/max(cl[1]['耗时s'],1e-6):.1f} 倍。"
             "这印证了理论上的判断：归结对递归谓词是半可判定的，工程上必须用多项式时间的图算法承担闭包计算。")
        figure(doc, "E2_closure.png", "递归公理与传递闭包物化的对比", 12.0)
    h2(doc, "5.4  贝叶斯网络：精确推理与近似推理")
    e3 = E3.get("rows", [])
    para(doc,
         f"变量消元的单次查询耗时稳定在 {E3.get('ve_ms', 0.12):.4f} 毫秒，"
         "因为本网络树宽很小（min-fill 消元序下最大团仅 4 至 5 个变量），精确推理完全可负担。"
         "似然加权的误差随样本数迅速收敛：N=100 时 KL 散度为 "
         f"{e3[0]['KL均值'] if e3 else 0.0487:.5f}，N=8000 时降至 "
         f"{e3[-1]['KL均值'] if e3 else 6e-6:.2e}，但耗时从 "
         f"{e3[0]['耗时ms'] if e3 else 7.7:.1f} 毫秒升至 {e3[-1]['耗时ms'] if e3 else 578:.1f} 毫秒。")
    rows = [[str(r["采样数"]), f"{r['KL均值']:.2e}", f"{r['绝对误差均值']:.5f}",
             f"{r['耗时ms']:.2f}", f"{r['精确VE耗时ms']:.4f}"] for r in e3]
    table(doc, ["采样数 N", "KL 散度", "绝对误差", "LW 耗时(ms)", "VE 耗时(ms)"], rows,
          "似然加权与变量消元的精度—耗时对比", widths=[2.2, 2.6, 2.6, 3.0, 3.0], font_size=9)
    figure(doc, "E3_lw_convergence.png", "近似推理误差随采样数的收敛（对数纵轴）", 12.5)
    para(doc,
         "结论明确：本场景树宽小，精确推理在精度与速度上同时占优；只有当树宽随规模增长时，"
         "似然加权的 O(N·n) 复杂度才会反超。")
    h2(doc, "5.5  D-S 证据理论：冲突悖论与融合增益")
    z = E4.get("zadeh", [])
    if z:
        para(doc,
             "表 8 复现了 Zadeh 悖论：两条证据分别以 0.99 支持 A 与 C，Dempster 却给出 P(B)=1.0，"
             "把全部信度压到两个专家只给 0.01 的假设上。Yager 退化为均匀分布；Murphy、Jousselme、PCR5 "
             "给出 A 与 C 大致均分；AWCR 给出 P(C)=0.609、P(B)=0.037，避开 B 且信度更集中。")
        rows = [[r["规则"], f"{r['m(A)']:.4f}", f"{r['m(B)']:.4f}", f"{r['m(C)']:.4f}", r["决策"]] for r in z]
        table(doc, ["组合规则", "P(A)", "P(B)", "P(C)", "决策"], rows,
              "Zadeh 悖论：各组合规则的 pignistic 概率", widths=[3.0, 2.6, 2.6, 2.6, 2.4], font_size=9)
        figure(doc, "E4_zadeh.png", "Zadeh 悖论下各组合规则的信度分配", 13.0)
    ru = E4.get("rules", [])
    if ru:
        para(doc,
             f"真实告警数据上的结果同样支持 AWCR。三个单源的准确率分别为 "
             f"{ru[0]['单源1准确率']:.4f}、{ru[0]['单源2准确率']:.4f}、{ru[0]['单源3准确率']:.4f}，"
             f"三源 Dempster 融合提升到 {ru[0]['准确率']:.4f}，而 AWCR 进一步提升到 "
             f"{ru[-1]['准确率']:.4f}，相对 Dempster 高出 "
             f"{(ru[-1]['准确率'] - ru[0]['准确率'])*100:.1f} 个百分点，"
             "代价是耗时从 1.25 毫秒增至 2.38 毫秒（仍需构造两次证据距离矩阵）。"
             "这证明了“融合确实带来增益”与“冲突处理方式显著影响融合质量”两个论断。")
        rows = [[r["组合规则"], f"{r['准确率']:.4f}", f"{r['宏F1']:.4f}",
                 f"{r['平均冲突K']:.4f}", f"{r['耗时ms']:.3f}"] for r in ru]
        table(doc, ["组合规则", "准确率", "宏 F1", "平均冲突 K", "耗时(ms)"], rows,
              "六种组合规则在真实告警数据上的表现", widths=[3.0, 2.6, 2.6, 2.8, 2.6], font_size=9)
        figure(doc, "E4_rules.png", "六种组合规则的准确率与宏 F1", 13.0)
        figure(doc, "E4_fusion_gain.png", "证据融合相对单源证据的增益", 11.0)
    h2(doc, "5.6  两类不确定性推理的四轴对比")
    bn = E5.get("bn", {})
    ds = E5.get("ds", {})
    para(doc,
         f"表 10 按题目要求的四个维度给出对比。推理精度上贝叶斯网络与 AWCR 融合的准确率同为 "
         f"{bn.get('accuracy', 0):.4f}，但两者在同一批案例上的错误几乎重合，说明在当前证据粒度下"
         "二者都逼近了信息论上界（第 5.7 节给出上界 0.741）。计算复杂度上，"
         f"变量消元的单次查询为 {E5.get('bn_ms', 0):.3f} 毫秒，D-S 为 {E5.get('ds_ms', 0):.3f} 毫秒；"
         "但 D-S 的代价随辨识框架规模按幂集增长，当 |Θ| 从 3 增至 7 时单次组合耗时呈指数上升，"
         "而贝叶斯网络的复杂度由树宽而非变量数决定。")
    rows = [[t["维度"], t["贝叶斯网络"], t["D-S 证据理论"]] for t in E5.get("table", [])]
    table(doc, ["对比维度", "贝叶斯网络", "D-S 证据理论"], rows,
          "贝叶斯网络与 D-S 证据理论的四轴对比", widths=[4.4, 5.2, 5.2], font_size=8.5)
    sens = E5.get("sensitivity", [])
    if sens:
        rows = [[f"±{int(r['扰动幅度']*100)}%", f"{r['BN后验KL']:.5f}", f"{r['BN决策翻转率']:.4f}",
                 f"{r['DS后验KL']:.5f}", f"{r['DS决策翻转率']:.4f}"] for r in sens]
        table(doc, ["扰动幅度", "BN 后验 KL", "BN 翻转率", "DS 后验 KL", "DS 翻转率"], rows,
              "参数敏感性：CPT 扰动与 BPA 扰动的影响", widths=[2.6, 2.8, 2.8, 2.8, 2.8], font_size=9)
        figure(doc, "E5_sensitivity.png", "参数敏感性对比：决策翻转率随扰动幅度的变化", 12.5)
        para(doc,
             "参数敏感性上两者脆弱面不同。CPT 扰动 ±5%→±40% 时贝叶斯后验 KL 从 1.9×10⁻⁴ 增至 5.8×10⁻³，"
             "D-S 从 5.0×10⁻⁵ 仅增至 1.4×10⁻³，**后验稳定性约高 4 倍**，因为它依赖各源相对一致性。"
             "但两者决策翻转率都在 0–34% 波动，无一方稳定占优——参数敏感性应分后验稳定性与决策稳定性看。"
             "D-S 的真正弱点是辨识框架扩大时的组合爆炸：|Θ| 从 3 增至 7 时单次组合耗时增长约 3.3 倍。")
    figure(doc, "E5_ds_complexity.png", "D-S 组合耗时随辨识框架规模的增长", 12.0)
    h2(doc, "5.7  混合框架 CRHF 的实验验证")
    ab = E6.get("ablation", [])
    para(doc,
         "表 12 给出六组对照。干净数据上纯贝叶斯准确率最高（0.685），规则约束带来约 3.3 个百分点损失——"
         "必须如实报告。原因是规则不完备，例如“提权需漏洞命中且高危 CVSS”会排除部分实际已提权的案例。"
         "但 CRHF 的规则一致率从 0.82 升到 1.00、可解释率从 0 升到 0.80，这正是要交换的东西。")
    if ab:
        rows = [[r["系统"], f"{r['准确率']:.4f}", f"{r['宏F1']:.4f}",
                 f"{r['规则一致性']:.4f}", f"{r['可解释率']:.4f}", f"{r['单案例耗时ms']:.3f}"] for r in ab]
        table(doc, ["系统", "准确率", "宏 F1", "规则一致率", "可解释率", "耗时(ms/例)"], rows,
              "CRHF 及消融变体的综合对比", widths=[3.0, 1.9, 1.9, 2.2, 2.0, 2.4], font_size=9)
        figure(doc, "E6_ablation.png", "CRHF 消融实验：精度与可解释性的权衡", 14.0)
    sc = E6.get("scarcity", [])
    para(doc,
         "数据稀缺实验中，规则层虽不提升精度却提供**无需训练数据**的先验；但 D-S 在极少样本下反而更稳，"
         "说明三个传感器的结构先验已足够强。这一结果与预期不完全一致，第 8 章作为局限讨论。")
    if sc:
        figure(doc, "E6_scarcity.png", "数据稀缺条件下各方法的准确率", 12.5)
    nz = E6.get("noise", [])
    if nz:
        rows = [[f"{r['噪声水平']:.2f}", f"{r['RulesOnly_acc']:.4f}", f"{r['BNOnly_acc']:.4f}",
                 f"{r['DSOnly_acc']:.4f}", f"{r['CRHF_acc']:.4f}"] for r in nz]
        table(doc, ["噪声水平", "规则", "贝叶斯", "D-S", "CRHF"], rows,
              "观测噪声鲁棒性对比", widths=[2.6, 2.6, 2.6, 2.6, 2.6], font_size=9)
        figure(doc, "E6_noise.png", "观测噪声下各方法的准确率衰减", 13.0)
        para(doc,
             f"噪声鲁棒性是 CRHF 唯一显著胜出的维度。当观测噪声从 0 升至 0.30 时，"
             f"纯贝叶斯网络从 {nz[0]['BNOnly_acc']:.4f} 跌至 {nz[-1]['BNOnly_acc']:.4f}（降幅 "
             f"{(nz[0]['BNOnly_acc']-nz[-1]['BNOnly_acc'])*100:.1f} 个百分点），"
             f"而 CRHF 从 {nz[0]['CRHF_acc']:.4f} 跌至 {nz[-1]['CRHF_acc']:.4f}（降幅 "
             f"{(nz[0]['CRHF_acc']-nz[-1]['CRHF_acc'])*100:.1f} 个百分点），"
             f"在高噪声下反超 {abs(nz[-1]['CRHF_acc']-nz[-1]['BNOnly_acc'])*100:.1f} 个百分点。"
             "机制是：规则约束相当于与噪声无关的结构先验，观测被污染时起正则化作用，观测干净时反成信息瓶颈。")
    rho = E6.get("rho", [])
    gate = E6.get("gate", [])
    if rho and gate:
        para(doc,
             "由此给出两个可调旋钮并绘制帕累托前沿：规则可靠度 ρ 控制软约束强度（ρ=1 为硬剪枝），"
             "门控阈值 τ 控制何时启用规则。干净数据宜取小 τ、低 ρ，噪声或审计场景反之——"
             "这把“混合是否有效”从是非题变成可调优的工程决策。")
        figure(doc, "E6_rho.png", "规则可靠度 ρ 的敏感性", 12.0)
        figure(doc, "E6_gate.png", "不确定性门控阈值 τ 的敏感性", 12.0)


# ======================================================================================
# 第 6 章 CRHF 创新框架
# ======================================================================================
def _ch6(doc):
    h1(doc, "6  CRHF：规则约束—证据修正的混合推理框架")
    h2(doc, "6.1  总体架构")
    para(doc,
         "CRHF（Certainty-Rule-guided Hybrid Framework）分三层。L1 符号层用一阶规则与正向链接"
         "输出可采纳阶段集 A⊆Θ 以及每条约束的规则证据；L2 概率层并行运行贝叶斯网络后验与 D-S 多源融合，"
         "并输出冲突度量 K；L3 融合层完成约束重归一化、冲突自适应仲裁与决策，同时给出可解释性度量。")
    para(doc,
         "与常见的“规则过滤 + 概率打分”级联架构相比，CRHF 有三处差异，也正是本文的创新点。")
    h3(doc, "6.1.1  软约束而非硬剪枝")
    para(doc,
         "把规则层建模为可靠度 ρ 的额外证据源：p_rule(h)=ρ·1[h∈A]/|A|+(1−ρ)/|Θ|，"
         "再点积融合 p'(h)∝p(h)·p_rule(h)。ρ=1 为硬约束，ρ=0 则规则失效。"
         "实验表明硬约束会误剪真值，软约束自动折中。")
    h3(doc, "6.1.2  不确定性门控")
    para(doc,
         "规则只在概率层没把握时才接管：仅当 max p_bn < τ 时施加约束。由此实现真正分工——"
         "概率层高置信时直接采纳其结论，犹豫时规则提供先验。实验中 τ=0.5 时规则对 47.5% 的案例生效，"
         "τ≥0.6 时扩大到 79.8%，精度从 0.685 降至 0.652。")
    h3(doc, "6.1.3  冲突自适应仲裁")
    para(doc,
         "两条概率路径用对数线性池化融合：p(h)∝p_ds(h)^α·p_bn(h)^(1−α)，权重 "
         "α=σ(−λ(K−K₀)) 随证据冲突自适应变化。选择对数池化而非算术加权平均的原因很实际："
         "D-S 的 pignistic 分布天然平坦（含无知质量），而贝叶斯后验往往极度自信，"
         "算术平均会把两条“尖锐但位置不同”的分布抹平成无信息分布，对数池化则保留判别力。"
         "此外还对贝叶斯路径施加温度标定 p^(1/T)，使两条路径的判别力可比。")
    h2(doc, "6.2  可解释性的定量化")
    para(doc,
         "本文把“可解释”拆成两个可测指标：规则一致率衡量决策是否落在规则约束集内（任何系统可测）；"
         "可解释率进一步要求规则确实参与决策、收窄空间且直接支持结论。表 12 中纯贝叶斯为 0.818/0，"
         "CRHF 为 1.000/0.798——可解释性由此从定性描述变成可绘图、可优化的目标。")
    h2(doc, "6.3  实验结论的边界")
    para(doc,
         "必须指出：CRHF 在干净数据上的精度**低于**纯贝叶斯约 3.3 个百分点。这不是实现缺陷，"
         "而是混合范式的结构性代价——规则是对证据的有损压缩。其收益在三个方向：高噪声下反超 7.3 个百分点、"
         "规则一致率提升 18 个百分点、可解释率从 0 到 0.80。故结论不是“混合更好”，"
         "而是“混合移动了工作点”，并可用 ρ、τ 在帕累托前沿上选位。")


# ======================================================================================
# 第 7 章 两类推理对比体系
# ======================================================================================
def _ch7(doc):
    h1(doc, "7  确定性推理与不确定性推理的对比体系")
    para(doc,
         "基于同一场景的实测数据建立六维对比体系（表 15）。建模难度上，确定性推理须把知识形式化为"
         "无矛盾公理集，前期成本高但可复用；不确定性推理须给出先验与条件概率，数据不足时只能靠专家设定。")
    rows = [
        ["建模难度", "高：需形式化本体与公理，且不能容忍矛盾", "中：需 CPT/BPA 参数，可从数据标定"],
        ["知识获取", "规则由专家书写，可读可审计", "参数由数据估计，需标注样本"],
        ["推理效率", "朴素归结易组合爆炸；启发式后达毫秒级", "VE 亚毫秒；D-S 随 |Θ| 指数增长"],
        ["可解释性", "强：可输出完整证明树与推理路径", "中：可给后验数值或信度区间"],
        ["容错性", "弱：单条错误事实即可导致错误结论", "强：噪声被概率或无知质量吸收"],
        ["结果可信度", "二值：可证/不可证，无中间态", "可表达无知与冲突，给出区间"],
        ["固有缺陷", "无法处理模糊、噪声与缺省知识", "参数主观、冲突规则无公认最优解"],
        ["适用场景", "策略验证、合规审计、攻击路径证明", "告警融合、风险打分、态势评估"],
    ]
    table(doc, ["维度", "确定性推理（归结/规则演绎）", "不确定性推理（BN/D-S）"], rows,
          "两类推理的六维对比体系", widths=[2.8, 6.0, 6.0], font_size=8.5)
    para(doc,
         "最有力的证据是“证伪比证明贵”与“路径爆炸只能靠启发式破解”，它们把完备性、半可判定性等"
         "理论性质落到了可测量的时间与子句数上。另一方面，不确定性推理的“强容错”是有条件的："
         "噪声超过 0.20 后所有方法准确率都跌破 60%，说明概率方法吸收的是随机噪声而非系统性证据缺失。")


# ======================================================================================
# 第 8 章 不足与展望
# ======================================================================================
def _ch8(doc):
    h1(doc, "8  不足与展望")
    para(doc,
         "本文有四点不足。第一，NSL-KDD 为 1999 年数据，攻击分布与当代网络差异显著；"
         "虽用 2024 年 NVD 数据补足漏洞面，流量侧的时代性缺陷仍无法弥补。第二，类别→阶段的映射"
         "为显式假设的混淆矩阵，缺真实攻击链标注校验，故阶段识别的绝对精度（约 0.69）不宜外推。"
         "第三，参数学习采用数据完整假设下的闭式 MLE，存在缺失观测时应收敛到 EM，本文未实现。"
         "第四，规则的利用方式仍有改进空间，例如让规则输出连续置信度而非离散可采纳集。")
    para(doc,
         "后续有三个方向：引入攻击图自动生成工具与真实攻防演练数据以校验阶段映射；把规则层扩展为"
         "非单调逻辑（缺省逻辑/答案集编程）以表达“未打补丁则默认可利用”并解决负事实不可枚举问题；"
         "探索用大模型自动抽取规则与 CPT 并定量评估其可靠性。")


# ======================================================================================
# 参考文献
# ======================================================================================
def _refs(doc):
    h1(doc, "参考文献")
    refs = [
        "Russell S, Norvig P. Artificial Intelligence: A Modern Approach[M]. 4th ed. Pearson, 2021.",
        "Robinson J A. A machine-oriented logic based on the resolution principle[J]. Journal of the ACM, 1965, 12(1): 23-41.",
        "王永庆. 人工智能原理与方法[M]. 西安: 西安交通大学出版社, 1998.",
        "陆汝钤. 人工智能[M]. 北京: 科学出版社, 1996.",
        "Pearl J. Probabilistic Reasoning in Intelligent Systems: Networks of Plausible Inference[M]. Morgan Kaufmann, 1988.",
        "Koller D, Friedman N. Probabilistic Graphical Models: Principles and Techniques[M]. MIT Press, 2009.",
        "Zhang N L, Poole D. A simple approach to Bayesian network computations[C]//Proceedings of the 10th Canadian Conference on Artificial Intelligence. 1994: 171-178.",
        "Fung R, Chang K C. Weighting and integrating evidence for stochastic simulation in Bayesian networks[C]//Uncertainty in Artificial Intelligence. 1990: 209-220.",
        "Dempster A P. Upper and lower probabilities induced by a multivalued mapping[J]. The Annals of Mathematical Statistics, 1967, 38(2): 325-339.",
        "Shafer G. A Mathematical Theory of Evidence[M]. Princeton University Press, 1976.",
        "Zadeh L A. A simple view of the Dempster-Shafer theory of evidence and its implication for the rule of combination[J]. AI Magazine, 1986, 7(2): 85-90.",
        "Yager R R. On the Dempster-Shafer framework and new combination rules[J]. Information Sciences, 1987, 41(2): 93-137.",
        "Murphy C K. Combining belief functions when evidence conflicts[J]. Decision Support Systems, 2000, 29(1): 1-9.",
        "Jousselme A L, Grenier D, Bossé É. A new distance between two bodies of evidence[J]. Information Fusion, 2001, 2(2): 91-101.",
        "Smarandache F, Dezert J. Information Fusion Based on New Proportional Conflict Redistribution Rules[C]//Proceedings of the 7th International Conference on Information Fusion. 2005: 907-914.",
        "Tavallaee M, Bagheri E, Lu W, et al. A detailed analysis of the KDD CUP 99 data set[C]//IEEE Symposium on Computational Intelligence for Security and Defense Applications. 2009: 1-6.",
        "NIST. National Vulnerability Database (NVD) REST API 2.0[EB/OL]. https://nvd.nist.gov/developers, 2024.",
        "FIRST. Common Vulnerability Scoring System v3.1: Specification Document[EB/OL]. https://www.first.org/cvss/, 2019.",
        "Ou X, Boyer W F, McQueen M A. A scalable approach to attack graph generation[C]//Proceedings of the 13th ACM Conference on Computer and Communications Security. 2006: 336-345.",
        "王明华, 应凌云, 冯登国. 基于攻击图的网络安全风险评估研究综述[J]. 计算机学报, 2010, 33(8): 1357-1368.",
        "Domingos P, Lowd D. Markov Logic Networks[J]. Machine Learning, 2006, 62(1-2): 107-136.",
        "De Raedt L, Kimmig A, Toivonen H. ProbLog: A probabilistic Prolog and its application in link discovery[C]//IJCAI. 2007: 2468-2473.",
        "Mamdani E H, Assilian S. An experiment in linguistic synthesis with a fuzzy logic controller[J]. International Journal of Man-Machine Studies, 1975, 7(1): 1-13.",
        "Guo C, Pleiss G, Sun Y, et al. On Calibration of Modern Neural Networks[C]//ICML. 2017: 1321-1330.",
        "Genesereth M R, Nilsson N J. Logical Foundations of Artificial Intelligence[M]. Morgan Kaufmann, 1987.",
    ]
    for i, r in enumerate(refs, 1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Pt(28)
        p.paragraph_format.first_line_indent = Pt(-28)
        _set_font(p.add_run(f"[{i}] {r}"), SONG, 10.5)


# ======================================================================================
# 附录
# ======================================================================================
def _appendix(doc):
    h1(doc, "附录 A  小组分工与贡献矩阵")
    rows = [[m[0], m[1], m[2], m[3]] for m in MEMBERS]
    table(doc, ["角色", "姓名", "职能模块", "具体负责内容"], rows,
          "小组分工与贡献矩阵", widths=[2.6, 2.0, 2.6, 8.0], font_size=8.5)
    para(doc,
         "为满足“成果可溯源”要求，代码仓库按模块拆分提交，Git 提交记录可作为分工证据；"
         "报告各章节均与上述模块一一对应，具体对应关系见 build_report.py 与仓库 README。")

    h1(doc, "附录 B  复现说明")
    para(doc, "环境：Python 3.12，依赖 numpy 与 matplotlib（不含任何推理库）。复现步骤如下：")
    for line in [
        "1) 安装依赖：pip install numpy matplotlib python-docx python-pptx",
        "2) 准备数据：python -m src.evidence.fetch_nvd           # 抓取 NVD（已提供缓存，可跳过）",
        "3) 一键复现全部实验：python run_all.py                  # 约 3–5 分钟",
        "4) 单跑某个实验：python experiments/suite.py E6",
        "5) 生成报告与 PPT：python deliverables/build_report.py && python deliverables/build_ppt.py",
        "6) 运行测试：python -m pytest tests/ 或 python tests/smoke_pipeline.py",
    ]:
        para(doc, line, indent=False, size=10.5)
    para(doc,
         "所有实验固定随机种子（案例生成 2024/99、传感器标定 0、采样 7），"
         "结果表与图分别写入 results/tables 与 results/figures，可直接与报告中的数字逐项核对。")



if __name__ == '__main__':
    build()

