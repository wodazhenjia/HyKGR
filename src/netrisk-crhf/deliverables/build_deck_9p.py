"""按已锁定的 design_spec / spec_lock（方向 C：叙事 + 极简留白）生成 9 页答辩 PPT。

坐标体系与 spec_lock 完全一致：画布 1280×720 px，1 px = 9525 EMU。
因此本文件里的每个位置/字号都可直接与 design_spec.md §II/§IV 对照。

输出： deliverables/网络安全风险评估推理系统_答辩演示_9页.pptx
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Pt

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "results" / "figures"
OUT = ROOT / "deliverables"
OUT.mkdir(parents=True, exist_ok=True)

# ---- spec_lock 锚点 ----
BG = RGBColor(0xFA, 0xFA, 0xF8)
SBG = RGBColor(0xEC, 0xEC, 0xE7)
PRIMARY = RGBColor(0x14, 0x16, 0x1A)
ACCENT = RGBColor(0xC8, 0x45, 0x2F)
SACCENT = RGBColor(0x5B, 0x6B, 0x7A)
TEXT = RGBColor(0x2B, 0x2F, 0x33)
SEC = RGBColor(0x6B, 0x70, 0x76)
DIV = RGBColor(0xD8, 0xD8, 0xD2)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

SANS = "微软雅黑"
SERIF = "宋体"

MARGIN_X, MARGIN_TOP, MARGIN_BOT = 88, 64, 56
W, H = 1280, 720
CONTENT_W = W - 2 * MARGIN_X


def px(v: float) -> Emu:
    """px → EMU（96 dpi）。"""
    return Emu(int(round(v * 9525)))


def pt_of(px_size: float) -> Pt:
    """规格里的 px 字号 → PowerPoint 磅值。"""
    return Pt(px_size * 0.75)


def new_deck() -> Presentation:
    prs = Presentation()
    prs.slide_width = px(W)
    prs.slide_height = px(H)
    return prs


def _blank(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    f = s.background.fill
    f.solid()
    f.fore_color.rgb = BG
    return s


def text(slide, x, y, w, h, s, size=30, bold=False, color=TEXT, font=SERIF,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line=1.45, space_after=0):
    box = slide.shapes.add_textbox(px(x), px(y), px(w), px(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for i, ln in enumerate(s.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line
        p.space_after = pt_of(space_after)
        r = p.add_run()
        r.text = ln
        r.font.size = pt_of(size)
        r.font.bold = bold
        r.font.color.rgb = color
        r.font.name = font
    return box


def rect(slide, x, y, w, h, color, shape=MSO_SHAPE.RECTANGLE):
    sh = slide.shapes.add_shape(shape, px(x), px(y), px(w), px(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = color
    sh.line.fill.background()
    sh.shadow.inherit = False
    return sh


def hairline(slide, x, y, w, color=DIV, thick=1):
    rect(slide, x, y, w, thick, color)


def motif(slide, length):
    """跨页母题：左侧起笔的强调色细线，长度随页码递增。"""
    rect(slide, MARGIN_X, 620, length, 5, ACCENT)


def dots(slide, current):
    """九点进度标记。"""
    for i in range(9):
        d = 7
        x = MARGIN_X + i * 16
        rect(slide, x, 40, d, d, ACCENT if i + 1 == current else DIV,
             MSO_SHAPE.OVAL if current else MSO_SHAPE.RECTANGLE)


def footer(slide, page):
    hairline(slide, MARGIN_X, 682, CONTENT_W)
    text(slide, MARGIN_X, 690, 700, 22, "netrisk-crhf · 网络安全风险评估推理系统", 18, color=SEC)
    text(slide, W - MARGIN_X - 120, 690, 120, 22, f"{page:02d} / 09", 18, color=SEC, align=PP_ALIGN.RIGHT)


def head(slide, title, kicker=None):
    """页头：论断式标题（56 px）。"""
    text(slide, MARGIN_X, 96, CONTENT_W, 72, title, 56, bold=True, color=PRIMARY, font=SANS, line=1.15)
    if kicker:
        text(slide, MARGIN_X, 178, CONTENT_W, 40, kicker, 30, color=SACCENT, font=SERIF, line=1.3)


def picture(slide, name, x, y, max_w, max_h):
    p = FIG / name
    if not p.exists():
        text(slide, x, y, max_w, 40, f"[缺图 {name}]", 18, color=ACCENT)
        return None
    pic = slide.shapes.add_picture(str(p), px(x), px(y))
    ratio = min(max_w / pic.width, max_h / pic.height)
    pic.width = Emu(int(pic.width * ratio))
    pic.height = Emu(int(pic.height * ratio))
    pic.left = px(x + (max_w - pic.width / 9525) / 2)
    return pic


# ======================================================================================
# P01 封面
# ======================================================================================
def p01(prs):
    s = _blank(prs)
    dots(s, 1)
    text(s, MARGIN_X, 210, CONTENT_W, 200,
         "基于一阶逻辑归结与证据理论融合的\n网络安全风险评估推理系统",
         56, bold=True, color=PRIMARY, font=SANS, line=1.25)
    rect(s, MARGIN_X, 452, 180, 5, ACCENT)
    text(s, MARGIN_X, 480, 900, 40, "从双算法复现到 CRHF 混合推理框架", 34, color=SACCENT)
    text(s, MARGIN_X, 560, CONTENT_W, 30,
         "蓝晟毓（组长）　黎锦鑫　李宇宏　陈培润　方梓栋", 30, color=TEXT)
    text(s, MARGIN_X, 600, CONTENT_W, 30,
         "《人工智能导论》推理技术分组创新作业", 18, color=SEC)
    footer(s, 1)


# ======================================================================================
# P02 割裂
# ======================================================================================
def p02(prs):
    s = _blank(prs)
    dots(s, 2)
    head(s, "三类推理范式，在同一个安全场景里各自失效")
    cols = [
        ("规则爆炸", "攻击图可写成上千条一阶规则，但朴素归结的搜索空间指数增长，无法在线使用"),
        ("告警噪声", "IDS 误报、CVSS 区间评分、多检测器结论互相冲突，二值逻辑零容忍"),
        ("黑箱评分", "纯概率打分不可审计、不满足合规溯源；纯规则又缺少不确定性度量"),
    ]
    cw = (CONTENT_W - 2 * 40) / 3
    for i, (t, b) in enumerate(cols):
        x = MARGIN_X + i * (cw + 40)
        rect(s, x, 250, 48, 5, ACCENT)
        text(s, x, 272, cw, 40, t, 34, bold=True, color=PRIMARY, font=SANS)
        text(s, x, 320, cw, 180, b, 26, color=TEXT, line=1.55)
    hairline(s, MARGIN_X, 508, CONTENT_W)
    text(s, MARGIN_X, 528, CONTENT_W, 80,
         "确定性推理负责证明“什么不可能”，不确定性推理负责“在噪声下给出信度”。",
         34, bold=True, color=PRIMARY, font=SANS, line=1.35)
    motif(s, 320)
    footer(s, 2)


# ======================================================================================
# P03 场景
# ======================================================================================
def p03(prs):
    s = _blank(prs)
    dots(s, 3)
    head(s, "一个场景，两套算法，同一批数据")
    kpis = [("15", "台主机 / 4 个安全域"), ("11", "条一阶规则 / 229 条事实"),
            ("101", "条闭包可达关系"), ("6", "跳关键攻击链")]
    cw = (CONTENT_W - 3 * 40) / 4
    for i, (v, lab) in enumerate(kpis):
        x = MARGIN_X + i * (cw + 40)
        rect(s, x, 232, cw, 140, SBG)
        text(s, x + 24, 252, cw - 48, 70, v, 96, bold=True, color=ACCENT, font=SANS, line=1.0)
        text(s, x + 24, 322, cw - 48, 40, lab, 26, color=TEXT, font=SERIF)
    text(s, MARGIN_X, 408, CONTENT_W, 36, "关键攻击链", 26, bold=True, color=SACCENT, font=SANS)
    text(s, MARGIN_X, 442, CONTENT_W, 40,
         "internet → web-01 → mail-01 → ws-03 → jump-01 → db-01", 30, color=TEXT)
    hairline(s, MARGIN_X, 500, CONTENT_W)
    text(s, MARGIN_X, 516, 700, 90,
         "dns-01 无漏洞、mon-01 非关键资产，构成“死路”，\n用于检验推理器的不可达证明能力。",
         26, color=TEXT, line=1.55)
    text(s, 760, 516, 420, 90,
         "NSL-KDD 11,998 条样本\nNVD/CVE 1,121 条真实 CVSS 记录", 26, color=SACCENT, line=1.55)
    motif(s, 420)
    footer(s, 3)


# ======================================================================================
# P04 可审计
# ======================================================================================
def p04(prs):
    s = _blank(prs)
    dots(s, 4)
    head(s, "6 个查询全部证对，但“证伪比证明贵”")
    picture(s, "E1_proof_tree.png", MARGIN_X, 216, 800, 380)
    text(s, MARGIN_X, 604, 800, 24, "图 | Q1（核心数据库失陷）的归结证明树", 18, color=SEC)
    x2 = MARGIN_X + 830
    w2 = W - MARGIN_X - x2
    items = [
        "6 个查询与预期完全一致，其中 2 个是“应当证不出来”",
        "Q1 证明树 26 步，每步的取代与归结都可追溯",
        "不可证的 Q5 须耗尽搜索空间，耗时 1.07 s；6 跳的 Q1 仅 76 ms",
        "反向链接快 1–2 个数量级，但依赖循环检查、不完备",
    ]
    y = 220
    for it in items:
        rect(s, x2, y + 10, 6, 6, ACCENT)
        box = text(s, x2 + 18, y, w2 - 18, 96, it, 26, color=TEXT, line=1.5)
        y += 104
    motif(s, 520)
    footer(s, 4)


# ======================================================================================
# P05 融合
# ======================================================================================
def p05(prs):
    s = _blank(prs)
    dots(s, 5)
    head(s, "三个各自不准的传感器，融合后超过任一单源")
    picture(s, "E4_fusion_gain.png", 700, 216, 490, 380)
    text(s, 700, 604, 490, 24, "图 | 证据融合相对单源证据的增益", 18, color=SEC)
    rows = [("签名 IDS", "0.607"), ("流量异常", "0.548"), ("攻击面评估", "0.475"),
            ("Dempster 融合", "0.622")]
    y = 230
    for k, v in rows:
        text(s, MARGIN_X, y, 300, 34, k, 26, color=TEXT)
        text(s, MARGIN_X + 300, y, 100, 34, v, 30, bold=True, color=SACCENT, font=SANS)
        y += 52
    hairline(s, MARGIN_X, y + 4, 440)
    text(s, MARGIN_X, y + 20, 300, 40, "AWCR 融合", 30, bold=True, color=PRIMARY, font=SANS)
    text(s, MARGIN_X + 300, y + 16, 140, 48, "0.685", 56, bold=True, color=ACCENT, font=SANS)
    text(s, MARGIN_X, y + 86, 520, 80,
         "每个传感器只能看到部分特征，\n这决定了融合必然有增益。", 26, color=SEC, line=1.5)
    motif(s, 620)
    footer(s, 5)


# ======================================================================================
# P06 爆炸
# ======================================================================================
def p06(prs):
    s = _blank(prs)
    dots(s, 6)
    head(s, "组合爆炸的真凶，不是剪枝不够")
    picture(s, "E2_time_vs_scale.png", MARGIN_X, 212, 520, 200)
    picture(s, "E2_space_vs_scale.png", MARGIN_X, 420, 520, 200)
    text(s, MARGIN_X, 622, 560, 22,
         "图 | 上：耗时随知识库规模变化　下：搜索空间变化（纵轴均为对数）", 18, color=SEC)
    x2 = 660
    block = [("超时组", "L0–L3 在 6 秒内均未完成证明，生成 3.6 万至 4.1 万子句", SACCENT),
             ("突破组", "L4 最轻子句优先：45 毫秒完成，搜索空间压至 294 条子句", ACCENT)]
    y = 236
    for t, b, c in block:
        rect(s, x2, y, 6, 96, c)
        text(s, x2 + 22, y, 500, 34, t, 30, bold=True, color=c, font=SANS)
        text(s, x2 + 22, y + 40, 500, 70, b, 26, color=TEXT, line=1.5)
        y += 148
    rect(s, x2, 520, 532, 92, SBG)
    text(s, x2 + 22, 538, 490, 60,
         "对路径搜索类问题，子句选择启发式才是分水岭。", 26, bold=True, color=PRIMARY, font=SANS, line=1.4)
    motif(s, 720)
    footer(s, 6)


# ======================================================================================
# P07 悖论
# ======================================================================================
def p07(prs):
    s = _blank(prs)
    dots(s, 7)
    head(s, "冲突悖论真实存在，AWCR 高出 6.3 个百分点")
    half = (CONTENT_W - 48) / 2
    text(s, MARGIN_X, 208, half, 32, "Zadeh 悖论：Dempster 把 P(B) 从 0.01 抬到 1.00",
         22, bold=True, color=SACCENT, font=SANS)
    picture(s, "E4_zadeh.png", MARGIN_X, 246, half, 260)
    x2 = MARGIN_X + half + 48
    text(s, x2, 208, half, 32, "六种组合规则在真实告警数据上的表现",
         22, bold=True, color=SACCENT, font=SANS)
    picture(s, "E4_rules.png", x2, 246, half, 260)
    hairline(s, MARGIN_X, 528, CONTENT_W)
    text(s, MARGIN_X, 546, 520, 70, "Dempster  0.622  →  AWCR  0.685",
         34, bold=True, color=PRIMARY, font=SANS)
    text(s, 640, 552, 552, 70,
         "同一批证据、同一批传感器，\n只换组合规则就差 6.3 个百分点。", 26, color=TEXT, line=1.45)
    motif(s, 820)
    footer(s, 7)


# ======================================================================================
# P08 工作点
# ======================================================================================
def p08(prs):
    s = _blank(prs)
    dots(s, 8)
    head(s, "混合不是更好，而是换成另一个工作点")
    picture(s, "E6_ablation.png", MARGIN_X, 212, 620, 190)
    picture(s, "E6_noise.png", MARGIN_X, 418, 620, 196)
    text(s, MARGIN_X, 622, 640, 22,
         "图 | 上：消融实验　下：观测噪声下的准确率衰减", 18, color=SEC)
    x2 = 760
    w2 = W - MARGIN_X - x2
    text(s, x2, 216, w2, 32, "代价", 30, bold=True, color=SACCENT, font=SANS)
    text(s, x2, 252, w2, 96,
         "干净数据准确率 0.652，\n比纯贝叶斯 0.685 低 3.3 个百分点", 26, color=TEXT, line=1.5)
    hairline(s, x2, 366, w2)
    text(s, x2, 384, w2, 32, "收益", 30, bold=True, color=ACCENT, font=SANS)
    text(s, x2, 420, w2, 120,
         "噪声 0.30 时 0.510 对 0.438，\n反超 7.3 个百分点\n规则一致率 0.82→1.00；可解释率 0→0.80",
         26, color=TEXT, line=1.5)
    hairline(s, x2, 560, w2)
    text(s, x2, 576, w2, 70,
         "规则约束是与噪声无关的结构先验，\n观测干净时反而成为信息瓶颈。", 20, color=SEC, line=1.45)
    motif(s, 920)
    footer(s, 8)


# ======================================================================================
# P09 收束
# ======================================================================================
def p09(prs):
    s = _blank(prs)
    dots(s, 9)
    head(s, "结论、边界与分工")
    left_w = 720
    text(s, MARGIN_X, 208, left_w, 30, "四条结论", 26, bold=True, color=SACCENT, font=SANS)
    concl = [
        "从零实现的两套算法在真实数据上达到设计预期，6/6 查询正确",
        "破解组合爆炸靠子句选择启发式（45 ms 对比超时），不是经典剪枝",
        "AWCR 比 Dempster 高 6.3 个百分点，并消除 Zadeh 悖论",
        "混合不必然提升平均精度，但显著改善鲁棒性与可解释性，可用 ρ、τ 调优",
    ]
    y = 248
    for i, c in enumerate(concl, 1):
        text(s, MARGIN_X, y, 26, 30, f"{i}", 26, bold=True, color=ACCENT, font=SANS)
        text(s, MARGIN_X + 32, y - 4, left_w - 32, 60, c, 24, color=TEXT, line=1.45)
        y += 62
    x2 = MARGIN_X + left_w + 40
    w2 = W - MARGIN_X - x2
    rect(s, x2, 200, w2, 250, SBG)
    text(s, x2 + 24, 220, w2 - 48, 30, "不足与边界", 24, bold=True, color=PRIMARY, font=SANS)
    text(s, x2 + 24, 256, w2 - 48, 180,
         "NSL-KDD 为 1999 年数据\n类别→阶段映射为显式假设\n参数学习未实现 EM\n规则利用方式仍可改进",
         20, color=TEXT, line=1.55)
    hairline(s, MARGIN_X, 520, CONTENT_W)
    text(s, MARGIN_X, 536, CONTENT_W, 26, "分工", 20, bold=True, color=SACCENT, font=SANS)
    text(s, MARGIN_X, 566, CONTENT_W, 60,
         "蓝晟毓 理论架构　·　黎锦鑫 归结引擎　·　李宇宏 概率与证据　·　陈培润 混合创新　·　方梓栋 成果汇总",
         22, color=TEXT, line=1.4)
    motif(s, CONTENT_W)
    footer(s, 9)


def build() -> Path:
    prs = new_deck()
    for fn in (p01, p02, p03, p04, p05, p06, p07, p08, p09):
        fn(prs)
    out = OUT / "网络安全风险评估推理系统_答辩演示_9页.pptx"
    prs.save(out)
    print(f"已生成：{out}（{len(prs.slides)} 页）")
    return out


if __name__ == "__main__":
    build()
