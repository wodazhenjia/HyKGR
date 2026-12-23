"""生成答辩演示 PPT（12 页主讲版 + 6 页备用详版）。

运行： python deliverables/build_ppt.py
输出： deliverables/网络安全风险评估推理系统_答辩演示.pptx

风格：16:9、深蓝主色 + 浅灰底、无衬线中文字体，适合 2–3 分钟课堂汇报。
"""

from __future__ import annotations

import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "results" / "figures"
OUT = ROOT / "deliverables"
OUT.mkdir(parents=True, exist_ok=True)

NAVY = RGBColor(0x1F, 0x38, 0x64)
BLUE = RGBColor(0x2E, 0x5C, 0x8A)
ACCENT = RGBColor(0xC0, 0x50, 0x4D)
GREY = RGBColor(0x59, 0x59, 0x59)
LIGHT = RGBColor(0xF2, 0xF5, 0xF9)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GOLD = RGBColor(0xB8, 0x86, 0x0B)

FONT = "微软雅黑"
W, H = Inches(13.333), Inches(7.5)


def new_deck() -> Presentation:
    prs = Presentation()
    prs.slide_width = W
    prs.slide_height = H
    return prs


def _bg(slide, color=LIGHT):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _text(slide, left, top, width, height, text, size=18, bold=False,
          color=NAVY, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line=1.25):
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line
        r = p.add_run()
        r.text = ln
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
        r.font.name = FONT
    return box


def _bar(slide, top=None):
    """标题下方的装饰条。"""
    top = top or Inches(1.18)
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.62), top, Inches(1.5), Inches(0.06))
    s.fill.solid()
    s.fill.fore_color.rgb = ACCENT
    s.line.fill.background()


def _page(prs, title, kicker=None, bg=WHITE):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide, bg)
    _text(slide, Inches(0.6), Inches(0.35), Inches(11.5), Inches(0.45),
          title, size=28, bold=True, color=NAVY)
    _bar(slide)
    if kicker:
        _text(slide, Inches(0.62), Inches(1.30), Inches(12.0), Inches(0.4),
              kicker, size=13, color=GREY)
    return slide


def _pic(slide, name, left, top, width=None, height=None):
    p = FIG / name
    if not p.exists():
        return None
    kw = {}
    if width:
        kw["width"] = width
    if height:
        kw["height"] = height
    return slide.shapes.add_picture(str(p), left, top, **kw)


def _bullets(slide, items, left, top, width, height, size=15, color=GREY, gap=8):
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        p.line_spacing = 1.3
        if isinstance(it, tuple):
            head, body = it
            r = p.add_run()
            r.text = "▎" + head + "　"
            r.font.size = Pt(size)
            r.font.bold = True
            r.font.color.rgb = NAVY
            r.font.name = FONT
            r2 = p.add_run()
            r2.text = body
            r2.font.size = Pt(size)
            r2.font.color.rgb = color
            r2.font.name = FONT
        else:
            r = p.add_run()
            r.text = "• " + it
            r.font.size = Pt(size)
            r.font.color.rgb = color
            r.font.name = FONT
    return box


def _kpi(slide, left, top, w, h, value, label, color=BLUE):
    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, w, h)
    box.fill.solid()
    box.fill.fore_color.rgb = WHITE
    box.line.color.rgb = color
    box.line.width = Pt(1.4)
    box.adjustments[0] = 0.08
    _text(slide, left, top + Inches(0.12), w, Inches(0.55), value,
          size=26, bold=True, color=color, align=PP_ALIGN.CENTER)
    _text(slide, left, top + Inches(0.72), w, h - Inches(0.75), label,
          size=11, color=GREY, align=PP_ALIGN.CENTER)


def _footer(slide, idx, total):
    _text(slide, Inches(0.62), Inches(7.02), Inches(6), Inches(0.3),
          "《人工智能导论》推理技术分组作业 · 网络安全风险评估推理", size=9, color=GREY)
    _text(slide, Inches(11.6), Inches(7.02), Inches(1.1), Inches(0.3),
          f"{idx} / {total}", size=9, color=GREY, align=PP_ALIGN.RIGHT)


# ======================================================================================
# 幻灯片
# ======================================================================================
def s01_cover(prs, total):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide, NAVY)
    band = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(4.55), W, Inches(0.08))
    band.fill.solid()
    band.fill.fore_color.rgb = ACCENT
    band.line.fill.background()

    _text(slide, Inches(0.9), Inches(1.55), Inches(11.5), Inches(0.6),
          "《人工智能导论》推理技术分组创新作业", size=16, color=RGBColor(0xC9, 0xD6, 0xE8))
    _text(slide, Inches(0.9), Inches(2.35), Inches(11.5), Inches(1.9),
          "基于一阶逻辑归结与证据理论融合的\n网络安全风险评估推理系统", size=40, bold=True, color=WHITE, line=1.2)
    _text(slide, Inches(0.9), Inches(4.85), Inches(11.5), Inches(0.5),
          "确定性推理复现　·　不确定性双算法对比　·　CRHF 混合推理框架", size=17, color=RGBColor(0xC9, 0xD6, 0xE8))
    _text(slide, Inches(0.9), Inches(6.1), Inches(11.5), Inches(0.9),
          "蓝晟毓（组长）　黎锦鑫　李宇宏　陈培润　方梓栋", size=15, color=WHITE)
    _footer(slide, 1, total)


def s02_problem(prs, total):
    s = _page(prs, "问题：安全运营中心的三个真实痛点", "为什么单一推理范式不够用")
    _bullets(s, [
        ("规则爆炸", "攻击图与防火墙策略可写成上千条一阶规则，但朴素归结存在组合爆炸，无法在线使用"),
        ("告警噪声", "IDS 误报率高、CVSS 是区间评分、多检测器结论互相冲突——二值逻辑零容忍"),
        ("黑箱评分", "纯机器学习打分不可审计，无法满足合规溯源；而纯规则又缺少不确定性度量"),
    ], Inches(0.75), Inches(1.75), Inches(6.6), Inches(4.2), size=15)

    box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.75), Inches(1.85), Inches(5.0), Inches(3.6))
    box.fill.solid()
    box.fill.fore_color.rgb = WHITE
    box.line.color.rgb = BLUE
    box.line.width = Pt(1.4)
    _text(s, Inches(8.0), Inches(2.05), Inches(4.5), Inches(0.4), "本文的主张", size=16, bold=True, color=ACCENT)
    _bullets(s, [
        "确定性推理负责“证明什么不可能”",
        "不确定性推理负责“在噪声下给出信度”",
        "二者不是替代关系，而是分工关系",
    ], Inches(8.0), Inches(2.55), Inches(4.5), Inches(2.6), size=13)
    _footer(s, 2, total)


def s03_scene(prs, total):
    s = _page(prs, "统一场景：Campus-Net 测试网络", "15 台主机 · 4 个安全域 · 27 条防火墙策略 · 6 跳攻击链")
    _kpi(s, Inches(0.75), Inches(1.75), Inches(2.5), Inches(1.35), "11", "一阶逻辑规则", BLUE)
    _kpi(s, Inches(3.4), Inches(1.75), Inches(2.5), Inches(1.35), "229", "原子事实", BLUE)
    _kpi(s, Inches(6.05), Inches(1.75), Inches(2.5), Inches(1.35), "101", "闭包可达关系", BLUE)
    _kpi(s, Inches(8.7), Inches(1.75), Inches(2.5), Inches(1.35), "6 跳", "关键攻击链深度", ACCENT)
    _bullets(s, [
        ("植入的真实错误", "DMZ→办公区 SMB(445) 未收敛；运维区→核心区全端口放通"),
        ("攻击链", "internet → web-01 → mail-01 → ws-03 → jump-01 → db-01"),
        ("死路验证", "dns-01 无漏洞、mon-01 非关键资产，用于检验不可达证明"),
        ("真实数据", "NSL-KDD 11,998 条流量样本 + NVD/CVE 1,121 条真实 CVSS 记录"),
    ], Inches(0.75), Inches(3.45), Inches(11.8), Inches(3.2), size=14)
    _footer(s, 3, total)


def s04_deterministic(prs, total):
    s = _page(prs, "确定性推理：从知识库到可审计证明", "自研 FOL 引擎：Skolem 化 · 合一 · 因子化 · 支持集 · 谓词索引 · 包含消去")
    _pic(s, "E1_proof_tree.png", Inches(0.55), Inches(1.62), height=Inches(5.1))
    _text(s, Inches(8.35), Inches(1.72), Inches(4.4), Inches(0.4), "本实验的关键结论", size=16, bold=True, color=ACCENT)
    _bullets(s, [
        "6 个查询全部与预期一致（含 2 个不可证）",
        "Q1 证明树 26 步：可完整审计每一步取代与归结",
        "“证伪比证明贵”：不可证查询需耗尽搜索空间，耗时 1.07 s",
        "反向链接比归结快 1–2 个数量级，但依赖循环检查、不完备",
    ], Inches(8.35), Inches(2.25), Inches(4.4), Inches(4.0), size=12.5)
    _footer(s, 4, total)


def s05_uncertain(prs, total):
    s = _page(prs, "不确定性推理：贝叶斯网络 + D-S 证据理论", "同一场景、同一批案例，双算法并行建模")
    _bullets(s, [
        ("贝叶斯网络", "14 节点因果图，从零实现变量消元与似然加权；CPT 由数据 MLE 标定"),
        ("D-S 证据理论", "3 个只能看到部分特征的传感器，各输出简单支持信度函数"),
        ("同一场景", "观测层与阶段真值共享，保证对比公平"),
    ], Inches(0.7), Inches(1.7), Inches(6.0), Inches(2.6), size=14)
    _pic(s, "E5_sensitivity.png", Inches(0.6), Inches(3.9), height=Inches(2.9))
    _pic(s, "E4_fusion_gain.png", Inches(7.0), Inches(1.75), height=Inches(4.9))
    _footer(s, 5, total)


def s06_compare(prs, total):
    s = _page(prs, "基础对比：两类推理的六维差异", "题目要求的“建立完整对比体系”")
    _kpi(s, Inches(0.75), Inches(1.7), Inches(2.6), Inches(1.3), "0.685", "贝叶斯网络准确率", BLUE)
    _kpi(s, Inches(3.5), Inches(1.7), Inches(2.6), Inches(1.3), "0.685", "AWCR 融合准确率", BLUE)
    _kpi(s, Inches(6.25), Inches(1.7), Inches(2.6), Inches(1.3), "0.24 ms", "VE 单次查询", BLUE)
    _kpi(s, Inches(9.0), Inches(1.7), Inches(2.9), Inches(1.3), "2.44 ms", "D-S 单次融合", ACCENT)
    _bullets(s, [
        ("建模难度", "确定性需无矛盾公理集；不确定性需 CPT/BPA 参数，可从数据标定"),
        ("推理效率", "VE 亚毫秒且与树宽相关；D-S 随 |Θ| 幂集规模指数增长（|Θ|=3→7 耗时×3.3）"),
        ("容错性", "确定性单条错误事实即可致错；不确定性把噪声吸收为无知质量"),
        ("可解释性", "确定性可输出完整证明树；不确定性给出后验或信度区间 [Bel, Pl]"),
    ], Inches(0.75), Inches(3.3), Inches(11.9), Inches(3.3), size=13.5)
    _footer(s, 6, total)


def s07_ladder(prs, total):
    s = _page(prs, "进阶优化①：组合爆炸的真正来源", "六档归结优化阶梯 × 4 种知识库规模的量化实验")
    _pic(s, "E2_time_vs_scale.png", Inches(0.5), Inches(1.6), height=Inches(4.5))
    _pic(s, "E2_space_vs_scale.png", Inches(6.85), Inches(1.6), height=Inches(4.5))
    box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.55), Inches(6.2), Inches(12.2), Inches(0.72))
    box.fill.solid()
    box.fill.fore_color.rgb = WHITE
    box.line.color.rgb = ACCENT
    box.line.width = Pt(1.4)
    _text(s, Inches(0.75), Inches(6.32), Inches(11.9), Inches(0.5),
          "关键发现：L0–L3（支持集 / 索引 / 包含消去）在 6 s 内全部超时（生成 3.6–4.1 万子句）；"
          "L4“最轻子句优先”45 ms 完成，搜索空间压缩至 294 条 —— 剪枝只降常数，启发式才改变增长率",
          size=12.5, bold=True, color=NAVY)
    _footer(s, 7, total)


def s08_conflict(prs, total):
    s = _page(prs, "进阶优化②：D-S 冲突悖论与 AWCR", "Zadeh 悖论复现 + 六种组合规则在真实告警数据上的对比")
    _pic(s, "E4_zadeh.png", Inches(0.55), Inches(1.65), height=Inches(4.2))
    _pic(s, "E4_rules.png", Inches(6.6), Inches(1.65), height=Inches(4.2))
    _bullets(s, [
        ("悖论", "Dempster 把 P(B) 从 0.01 抬到 1.00 —— 教科书级反直觉结论"),
        ("AWCR", "干净数据准确率 0.685，比 Dempster 高 6.3 个百分点；悖论上避开 B 且信度更集中"),
    ], Inches(0.7), Inches(6.05), Inches(12.0), Inches(1.0), size=12.5)
    _footer(s, 8, total)


def s09_crhf(prs, total):
    s = _page(prs, "创新：CRHF 规则约束—证据修正混合框架", "对应题目“方向一：确定性 + 不确定性混合推理”")
    # 三层架构图
    layers = [
        ("L1 符号层（确定性）", "一阶规则 + 正向链接 → 可采纳集 A、规则证据链", BLUE),
        ("L2 概率层（不确定性）", "贝叶斯后验 + D-S 融合 → 证据分布、冲突度 K", RGBColor(0x4F, 0x81, 0xBD)),
        ("L3 融合层", "软约束重归一化 + 冲突自适应仲裁 → 决策 + 可解释报告", ACCENT),
    ]
    y = 1.75
    for name, desc, color in layers:
        box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.75), Inches(y), Inches(5.6), Inches(1.15))
        box.fill.solid()
        box.fill.fore_color.rgb = WHITE
        box.line.color.rgb = color
        box.line.width = Pt(1.6)
        _text(s, Inches(0.95), Inches(y + 0.12), Inches(5.2), Inches(0.4), name, size=15, bold=True, color=color)
        _text(s, Inches(0.95), Inches(y + 0.58), Inches(5.2), Inches(0.5), desc, size=11, color=GREY)
        y += 1.42

    _text(s, Inches(6.9), Inches(1.72), Inches(5.8), Inches(0.4), "三个可验证的创新机制", size=16, bold=True, color=ACCENT)
    _bullets(s, [
        ("软约束", "规则作为可靠度 ρ 的证据源，ρ=1 退化为硬剪枝，避免误剪真值"),
        ("不确定性门控", "仅当 max p_bn < τ 时规则接管，概率层自信时不干预"),
        ("冲突自适应仲裁", "对数线性池化，权重 α=σ(−λ(K−K₀)) 随证据冲突变化"),
        ("可解释性定量", "规则一致率 + 可解释率两个可绘图指标"),
    ], Inches(6.9), Inches(2.25), Inches(5.8), Inches(4.2), size=12.5)
    _footer(s, 9, total)


def s10_ablation(prs, total):
    s = _page(prs, "创新验证：消融实验与鲁棒性", "代价与收益都要说清楚")
    _pic(s, "E6_ablation.png", Inches(0.5), Inches(1.62), height=Inches(4.15))
    _pic(s, "E6_noise.png", Inches(7.05), Inches(1.62), height=Inches(4.15))
    _bullets(s, [
        ("代价", "干净数据上 CRHF 准确率 0.652，比纯贝叶斯 0.685 低 3.3 个百分点"),
        ("收益", "噪声 0.30 时反超 7.3 个百分点；规则一致率 0.82→1.00；可解释率 0→0.80"),
    ], Inches(0.7), Inches(6.15), Inches(12.0), Inches(0.95), size=12.5)
    _footer(s, 10, total)


def s11_conclusion(prs, total):
    s = _page(prs, "结论与不足", "诚实报告边界，比夸大结论更有说服力")
    _bullets(s, [
        ("结论 1", "从零实现的两套推理算法在真实数据上全部达到设计预期，6/6 查询正确"),
        ("结论 2", "对路径类查询，子句选择启发式而非经典剪枝才是破解组合爆炸的关键（45 ms vs 超时）"),
        ("结论 3", "AWCR 冲突加权规则比 Dempster 高 6.3 个百分点，并消除 Zadeh 悖论"),
        ("结论 4", "混合推理不必然提升平均精度，但显著改善噪声鲁棒性与可解释性，可用 ρ、τ 在帕累托前沿上调"),
    ], Inches(0.75), Inches(1.75), Inches(11.9), Inches(3.0), size=14.5)
    _text(s, Inches(0.75), Inches(4.9), Inches(11.9), Inches(0.4), "不足与展望", size=16, bold=True, color=ACCENT)
    _bullets(s, [
        "NSL-KDD 为 1999 年数据，流量侧时代性缺陷无法用 NVD 补足",
        "流量类别→攻击链阶段的映射为显式假设，缺少真实攻击链标注校验",
        "参数学习仅实现数据完整下的闭式 MLE，缺失数据需 EM",
        "后续：非单调逻辑表达缺省知识；大模型自动构建知识库",
    ], Inches(0.75), Inches(5.35), Inches(11.9), Inches(1.7), size=12)
    _footer(s, 11, total)


def s12_thanks(prs, total):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide, NAVY)
    _text(slide, Inches(0.9), Inches(2.25), Inches(11.5), Inches(1.0),
          "分工与致谢", size=34, bold=True, color=WHITE)
    band = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.95), Inches(3.3), Inches(1.6), Inches(0.07))
    band.fill.solid()
    band.fill.fore_color.rgb = ACCENT
    band.line.fill.background()

    rows = [
        ("蓝晟毓（组长）", "理论架构　第 2、7 章、知识库形式化"),
        ("黎锦鑫", "工程实现 1　归结引擎、优化阶梯、单元测试"),
        ("李宇宏", "工程实现 2　贝叶斯网络、D-S、证据映射"),
        ("陈培润", "创新优化　CRHF 框架、冲突修正、消融实验"),
        ("方梓栋", "成果汇总　报告、PPT、数据整理、答辩"),
    ]
    y = 3.65
    for name, role in rows:
        _text(slide, Inches(0.95), Inches(y), Inches(3.4), Inches(0.35), name, size=14, bold=True, color=WHITE)
        _text(slide, Inches(4.4), Inches(y), Inches(8.0), Inches(0.35), role, size=13,
              color=RGBColor(0xC9, 0xD6, 0xE8))
        y += 0.52
    _text(slide, Inches(0.95), Inches(6.5), Inches(11.5), Inches(0.4),
          "感谢聆听，请各位老师批评指正", size=15, color=RGBColor(0xC9, 0xD6, 0xE8))
    _footer(slide, 12, total)


# ---- 备用详版 ----
def a01_kb(prs, total, idx):
    s = _page(prs, "备用：知识库规则全表", "11 条一阶规则，可读语法直接书写")
    rows = [
        ("R01", "可达传播", "Reachable(x,y) ∧ Reachable(y,z) → Reachable(x,z)"),
        ("R02", "漏洞可利用", "Vuln(h,c) ∧ PublicExploit(c) ∧ Unpatched(h,c) → Exploitable(h,c)"),
        ("R03", "初始立足", "Exploitable(h,c) ∧ PublicReachable(h) → InitialAccess(h)"),
        ("R04", "初始立足", "InitialAccess(h) → Compromised(h)"),
        ("R05", "横向移动", "Compromised(x) ∧ Reachable(x,y) ∧ Exploitable(y,c) → Compromised(y)"),
        ("R06", "凭据窃取", "Compromised(h) ∧ CredStore(h) ∧ Account(a,h) → CredentialStolen(a)"),
        ("R07", "权限提升", "Compromised(h) ∧ Account(a,h) ∧ AdminAccount(a) → RootPriv(h)"),
        ("R08", "域控接管", "Compromised(h) ∧ DomainController(h) ∧ AdminAccount(a) → DomainAdmin(a)"),
        ("R09", "数据外泄", "DomainAdmin(a) ∧ DataAccess(h) → DataBreach(h)"),
        ("R10", "数据外泄", "RootPriv(h) ∧ DataAccess(h) ∧ CriticalAsset(h) → DataBreach(h)"),
        ("R11", "风险定级", "DataBreach(h) ∧ CriticalAsset(h) → HighRisk(h)"),
    ]
    y = 1.72
    for rid, fam, text in rows:
        _text(s, Inches(0.7), Inches(y), Inches(0.75), Inches(0.3), rid, size=11, bold=True, color=BLUE)
        _text(s, Inches(1.5), Inches(y), Inches(1.7), Inches(0.3), fam, size=11, color=GREY)
        _text(s, Inches(3.3), Inches(y), Inches(9.4), Inches(0.3), text, size=10.5, color=NAVY)
        y += 0.44
    _footer(s, idx, total)


def a02_ve(prs, total, idx):
    s = _page(prs, "备用：贝叶斯网络的精确与近似推理", "变量消元 vs 似然加权的精度—耗时权衡")
    _pic(s, "E3_lw_convergence.png", Inches(0.6), Inches(1.7), height=Inches(3.4))
    _pic(s, "E3_lw_time.png", Inches(6.6), Inches(1.7), height=Inches(3.4))
    _bullets(s, [
        "VE 单次 0.12 ms，本网络树宽仅 4–5，精确推理完全可负担",
        "LW 误差按 O(1/√N) 收敛：N=100 时 KL=4.9e−2，N=8000 时 KL=6e−6",
        "结论：小树宽下精确推理精度与速度双优；只有树宽随规模增长时近似才有优势",
    ], Inches(0.7), Inches(5.4), Inches(12.0), Inches(1.5), size=12.5)
    _footer(s, idx, total)


def a03_closure(prs, total, idx):
    s = _page(prs, "备用：递归公理的组合爆炸与闭包物化", "FOL 半可判定性的工程应对")
    _pic(s, "E2_closure.png", Inches(0.6), Inches(1.75), height=Inches(3.6))
    _bullets(s, [
        "保留递归公理 R01：Q1 需 341 步 given，耗时 0.212 s",
        "物化传递闭包（101 条可达事实）：131 步，0.055 s，加速 3.9 倍",
        "理论依据：归结对递归谓词半可判定，必须用多项式时间图算法承担闭包计算",
    ], Inches(7.2), Inches(2.0), Inches(5.6), Inches(3.5), size=12.5)
    _footer(s, idx, total)


def a04_rho(prs, total, idx):
    s = _page(prs, "备用：精度—可解释性帕累托前沿", "两个旋钮：规则可靠度 ρ 与门控阈值 τ")
    _pic(s, "E6_rho.png", Inches(0.6), Inches(1.75), height=Inches(3.5))
    _pic(s, "E6_gate.png", Inches(6.7), Inches(1.75), height=Inches(3.5))
    _bullets(s, [
        "ρ=0 完全不用规则（精度 0.685）；ρ≥0.3 后精度稳定在 0.652，但可解释率升至 0.80",
        "τ=0.5 时规则仅对 47.5% 案例生效，τ≥0.6 时扩大到 79.8%",
        "实践建议：干净数据取小 τ、低 ρ；噪声或审计场景反之",
    ], Inches(0.7), Inches(5.5), Inches(12.0), Inches(1.4), size=12.5)
    _footer(s, idx, total)


def a05_ladder_table(prs, total, idx):
    s = _page(prs, "备用：归结优化阶梯完整数据", "4 种规格 × 6 档策略的测量结果")
    heads = ["规模", "子句数", "档位", "是否证明", "given", "生成子句", "耗时(s)"]
    import csv
    rows = []
    p = ROOT / "results" / "tables" / "E2_ladder.csv"
    if p.exists():
        with open(p, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                rows.append([r["KB规模(工作站)"], r["KB子句数"], r["档位"], r["是否证明"],
                             r["given"], r["生成子句"], r["耗时s"]])
    y = 1.75
    for i, h in enumerate(heads):
        _text(s, Inches(0.7 + i * 1.72), Inches(y), Inches(1.7), Inches(0.3), h, size=11, bold=True, color=NAVY)
    y += 0.36
    for row in rows[:24]:
        for i, v in enumerate(row):
            _text(s, Inches(0.7 + i * 1.72), Inches(y), Inches(1.7), Inches(0.26), str(v), size=9.5, color=GREY)
        y += 0.215
    _footer(s, idx, total)


def a06_metrics(prs, total, idx):
    s = _page(prs, "备用：关键指标定义", "所有指标均可从代码与结果表逐项复核")
    _bullets(s, [
        ("准确率 / 宏F1", "五分类阶段识别的主指标，宏 F1 对类别不平衡更稳健"),
        ("规则一致率", "决策落在规则可采纳集 A 内的比例，用于检验纯概率方法是否违反领域约束"),
        ("可解释率", "决策同时满足“规则参与、收窄空间、直接支持”的比例"),
        ("剪枝率", "被重言/去重/包含消去的子句占生成总数的比例"),
        ("解释覆盖率 ECR", "可给出完整规则链与数值证据的决策比例"),
    ], Inches(0.75), Inches(1.8), Inches(11.9), Inches(4.6), size=14)
    _footer(s, idx, total)


# ======================================================================================
def build() -> Path:
    prs = new_deck()
    total = 12
    s01_cover(prs, total)
    s02_problem(prs, total)
    s03_scene(prs, total)
    s04_deterministic(prs, total)
    s05_uncertain(prs, total)
    s06_compare(prs, total)
    s07_ladder(prs, total)
    s08_conflict(prs, total)
    s09_crhf(prs, total)
    s10_ablation(prs, total)
    s11_conclusion(prs, total)
    s12_thanks(prs, total)

    a01_kb(prs, 18, 13)
    a02_ve(prs, 18, 14)
    a03_closure(prs, 18, 15)
    a04_rho(prs, 18, 16)
    a05_ladder_table(prs, 18, 17)
    a06_metrics(prs, 18, 18)

    out = OUT / "网络安全风险评估推理系统_答辩演示.pptx"
    prs.save(out)
    print(f"已生成：{out}（{len(prs.slides.__iter__.__self__._sldIdLst)} 页）")
    return out


if __name__ == '__main__':
    build()

