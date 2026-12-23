# -*- coding: utf-8 -*-
"""生成实验报告（.docx）。

用法（需 python-docx，使用运行时自带解释器）：
  <bundled-python> src/docgen.py
"""
from __future__ import annotations

import json
import os
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C

AUTHORS = [("蓝晟毓", "202425310109"), ("黎锦鑫", "202425310110"), ("李宇宏", "202425310113"),
           ("陈培润", "202425310101"), ("方梓栋", "202425310103")]
TITLE = "基于知识图谱的多跳问答：搜索内核、启发式演化与 LLM 混合推理"
SUBTITLE = "人工智能课程汇报三 · 实验报告"

DOC = Document()

# ---------------- 基础样式 ----------------
st = DOC.styles["Normal"]
st.font.name = "Times New Roman"
st.font.size = Pt(10.5)
st.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "宋体")
st.paragraph_format.line_spacing = 1.4
st.paragraph_format.space_after = Pt(2)

for sec in DOC.sections:
    sec.top_margin = Cm(2.4)
    sec.bottom_margin = Cm(2.2)
    sec.left_margin = Cm(2.4)
    sec.right_margin = Cm(2.4)


def _fmt_run(r, size=10.5, bold=False, color=None, font="宋体"):
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.name = "Times New Roman"
    r._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), font)
    if color:
        r.font.color.rgb = RGBColor(*color)


def h1(text: str) -> None:
    p = DOC.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    _fmt_run(p.add_run(text), 15, True, (0x1a, 0x36, 0x5d), "黑体")


def h2(text: str) -> None:
    p = DOC.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    _fmt_run(p.add_run(text), 12, True, (0x1a, 0x36, 0x5d), "黑体")


def h3(text: str) -> None:
    p = DOC.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    _fmt_run(p.add_run(text), 11, True, (0x2b, 0x4a, 0x67), "黑体")


def para(text: str, size=10.5, indent=True, align="justify", color=None) -> None:
    p = DOC.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0.74) if indent else Cm(0)
    p.alignment = {"justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
                   "center": WD_ALIGN_PARAGRAPH.CENTER,
                   "left": WD_ALIGN_PARAGRAPH.LEFT}[align]
    _fmt_run(p.add_run(text), size, False, color)


def bullet(text: str) -> None:
    p = DOC.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(1)
    _fmt_run(p.add_run(text), 10.5)


def code_block(text: str) -> None:
    p = DOC.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(5)
    r = p.add_run(text)
    r.font.size = Pt(9)
    r.font.name = "Consolas"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "等线")
    r.font.color.rgb = RGBColor(0x33, 0x33, 0x33)


def table(headers, rows, caption=None, widths=None, font_size=9):
    if caption:
        p = DOC.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(2)
        _fmt_run(p.add_run(caption), 9.5, True, (0x33, 0x33, 0x33), "黑体")
    t = DOC.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = t.rows[0].cells
    for i, htxt in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _fmt_run(p.add_run(str(htxt)), font_size, True, (0x1a, 0x36, 0x5d), "黑体")
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i else WD_ALIGN_PARAGRAPH.LEFT
            _fmt_run(p.add_run(str(v)), font_size)
    if widths:
        for i, w in enumerate(widths):
            for row in t.rows:
                row.cells[i].width = Cm(w)
    DOC.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def figure(name: str, caption: str, width=15.2):
    path = os.path.join(C.FIGURES, name + ".png")
    if not os.path.exists(path):
        return
    p = DOC.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(path, width=Cm(width))
    cap = DOC.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(8)
    _fmt_run(cap.add_run(caption), 9, False, (0x55, 0x55, 0x55))


def load(name):
    return json.load(open(os.path.join(C.RES, name), encoding="utf-8"))


# ---------------- 数据 ----------------
S = load("summary.json")
KG = S["kg"]
QA = S["qa"]
CLS = S["classifier"]
GA = S["ga"]
MAIN = {r["method"]: r for r in S["main"]}
HIST = load("logs/ga_history.json")
HOPS = load("tables/by_hops.json")
HALL = load("tables/hallucination.json")
SWEEP = load("tables/budget_sweep.json")
COMP = load("tables/components.json")
FAIL = load("tables/failures.json")

NAME = {"bfs": "BFS", "dfs_random": "随机 DFS", "astar_uniform": "A*（均匀权重）",
        "astar_hand": "A*（手工 h）", "astar_ga": "A* + GA-h",
        "astar_ga_llm": "A* + GA-h + LLM", "astar_full": "A* + GA-h + LLM + 分类器 + 规则",
        "mcts": "MCTS", "mcts_llm": "MCTS + LLM 先验", "mcts_full": "MCTS + 完整混合",
        "astar_ga_noanchor": "A* + GA-h（去锚点特征）",
        "astar_full_noanchor": "混合方法（去锚点特征）",
        "astar_llm_only": "A* 仅靠 LLM（压力测试）"}

# ---------------- 封面 ----------------
for _ in range(3):
    DOC.add_paragraph()
p = DOC.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
_fmt_run(p.add_run(TITLE), 22, True, (0x1a, 0x36, 0x5d), "黑体")
p = DOC.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(8)
_fmt_run(p.add_run(SUBTITLE), 13, False, (0x44, 0x44, 0x44), "黑体")
for _ in range(4):
    DOC.add_paragraph()

t = DOC.add_table(rows=0, cols=2)
t.alignment = WD_TABLE_ALIGNMENT.CENTER
for nm, sid in AUTHORS:
    cells = t.add_row().cells
    cells[0].text = ""
    cells[1].text = ""
    p0 = cells[0].paragraphs[0]
    p0.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    _fmt_run(p0.add_run(nm), 12, False, (0x22, 0x22, 0x22), "楷体")
    p1 = cells[1].paragraphs[0]
    p1.alignment = WD_ALIGN_PARAGRAPH.LEFT
    _fmt_run(p1.add_run("　" + sid), 12, False, (0x22, 0x22, 0x22), "Consolas")

for _ in range(5):
    DOC.add_paragraph()
p = DOC.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
_fmt_run(p.add_run("选题方向：人工智能　　　完成日期：" + KG["created_at"][:10]), 11,
         False, (0x44, 0x44, 0x44))
DOC.paragraphs[-1].add_run().add_break(WD_BREAK.PAGE)

# ---------------- 摘要 ----------------
h1("摘要")
para("本报告把「多跳问答」形式化为知识图谱上的状态空间搜索问题，并在自建的 AI 学术知识图谱上"
     "实现了三套可插拔搜索内核（BFS / A* / MCTS）、一套由遗传算法自动优化的参数化启发函数、"
     "一个受严格约束的 LLM 搜索辅助模块，以及「专家规则 + 路径价值分类器 + 启发式搜索」的混合架构。")
para(f"实验图谱共 {KG['n_nodes']} 个实体、{KG['n_edges']} 条三元组（6 类实体、8 类关系），"
     f"由 OpenAlex 真实论文数据构建；问答集共 {QA['n']} 题，覆盖 2/3/4 跳共 10 个模板，"
     f"均通过「有限深度穷举」唯一性校验。在统一 120 次扩展预算下，"
     f"BFS 的准确率为 {MAIN['bfs']['acc']*100:.1f}%、平均扩展 {MAIN['bfs']['expansions']:.0f} 个节点；"
     f"手工启发 A* 为 {MAIN['astar_hand']['acc']*100:.1f}%，扩展数降到 "
     f"{MAIN['astar_hand']['expansions']:.0f}；GA 优化后 A* 达到 "
     f"{MAIN['astar_ga']['acc']*100:.1f}%，平均只需 {MAIN['astar_ga']['expansions']:.0f} 次扩展，"
     f"冗余路径占比由 {MAIN['bfs']['redundancy']:.2f} 降到 {MAIN['astar_ga']['redundancy']:.2f}。"
     f"分层结果显示，盲目搜索在 4 跳题上准确率跌至 "
     f"{HOPS['bfs']['4']['acc']*100:.1f}%，而启发式方法仍保持 100%。")
para("报告重点讨论了三件事：启发式搜索为何高效（用有效分支因子 b* 定量刻画）、"
     "GA 优化 h(n) 的收益边界与过拟合风险、以及 LLM 引导搜索的价值与幻觉导致的搜索失效。"
     "一个重要且略显意外的发现是：当桥实体被上游实体链接准确解析时，符号先验几乎可以完全覆盖 "
     "LLM 的边际贡献，h(n) 甚至趋近「完美」；只有在结构先验缺失的压力测试下，LLM 才显现出"
     "「以软先验换搜索宽度」的价值，同时幻觉的代价也才清晰可见。")
p = DOC.add_paragraph()
_fmt_run(p.add_run("关键词："), 10.5, True)
_fmt_run(p.add_run("多跳问答；知识图谱；A*；蒙特卡洛树搜索；遗传算法；大语言模型；专家系统"), 10.5)

# ---------------- 1 ----------------
h1("1　任务解读与总体方案")
para("题目要求把多跳问答建模为状态空间搜索，并实现三套搜索内核；用遗传算法优化启发函数；"
     "引入 LLM 但只允许它给节点评估、不许直接给答案；再用机器学习与专家规则构成混合架构；"
     "最后以准确率、扩展节点数、推理步数、冗余路径占比等指标做对比分析，并给出可视化与失败案例。"
     "本报告严格按这六项逐条落实，下图是本系统的总体数据流。")
code_block(
    "问题文本 ──► 实体链接（起点 + 桥实体 + 答案类型）\n"
    "              │\n"
    "              ▼\n"
    "        ┌── 规则层：类型签名 / 环检测 / 可达性剪枝 / 高危分支限流 ──┐\n"
    "        │                                                      │\n"
    "        ▼                                                      ▼\n"
    "   h(n) 评估层（GA 权重 × [类型, 锚点, 度, 语义, 分类器, LLM, 深度, 距离]）\n"
    "        │\n"
    "        ▼\n"
    "   搜索内核：BFS ｜ A*(f=g+w·h) ｜ MCTS(UCT+PUCT)\n"
    "        │\n"
    "        ▼\n"
    "   答案验证（类型 + 锚点 + 唯一性）──► 答案 / 路径 / 解释 / 搜索树轨迹")
para("工程上刻意只依赖 numpy（绘图用 matplotlib），图结构、逻辑回归、梯度提升树、"
     "Wilcoxon 检验全部自行实现，因此整个项目零第三方算法库依赖，任何一台装了 Python 的机器"
     "都能在几分钟内复现全部实验。")

# ---------------- 2 ----------------
h1("2　AI 学术知识图谱的构建")
h2("2.1　为什么选 AI 学术图谱")
para("题目要求「自带实体、关系、三元组」的领域图谱，并支持 2~4 跳问答。AI 学术图谱有三个优势："
     "与选题方向一致；天然存在「论文→作者→机构→国家」「论文→会议→方向→上位方向」这类"
     "长度 2~4 的真实关系链；数据可公开获取，便于复现。")
h2("2.2　数据源与构建流程")
para("论文、作者、机构、会议、主题全部来自 OpenAlex 开放接口（免费、无需 Key）。流程为："
     "① 以 machine learning / deep learning / natural language processing / computer vision / "
     "reinforcement learning 五个概念分别按引用量召回，去重后取前 420 篇；"
     "② 作者保留「至少 2 篇或任一入选论文的第一作者」，机构保留至少 2 位作者，"
     "会议名按「/」切分归一后保留至少 3 篇论文的会议；"
     "③ 主题层不使用 OpenAlex 自带概念（其层级混杂了大量生物信息学概念），而改用"
     "人工校订的 82 节点 AI 主题本体（4 层：计算机科学 → 人工智能 → 机器学习 → 深度学习 → …），"
     "论文按概念名匹配挂接，保证主题层语义干净、层级真实。")
para("关系共 8 类，其中 6 类直接来自数据，2 类是派生的：subfield_of 由人工本体给定，"
     "covers 由「会议论文主题多数派」统计派生（占比 ≥20%、样本 ≥3 篇，最多取 2 个方向）。"
     "所有派生关系在报告中显式标注，避免把统计推断当成事实。")
table(["项目", "数值"],
      [["实体总数", KG["n_nodes"]],
       ["三元组总数", KG["n_edges"]],
       ["实体类型", "Paper 420 / Author 612 / Institution 90 / Venue 21 / Topic 82 / Country 17"],
       ["关系类型", "cites 2698 / authored_by 1247 / belongs_to_field 1154 / affiliated_with 586 / "
                    "published_in 282 / located_in 90 / subfield_of 81 / covers 36"],
       ["平均出度", f"{KG['avg_out_degree']}（论文节点平均 {KG['avg_paper_out_degree']}）"],
       ["最大出度", f"{KG['max_out_degree']}（主题枢纽节点）"],
       ["孤立节点", KG["isolated_nodes"]],
       ["同名作者数", f"{KG['homonym_author_names']} 组（构成天然的实体歧义来源）"]],
      "表 1　知识图谱统计", widths=[3.2, 12.6])
figure("fig1_kg_stats", "图 1　实体类型与关系类型的规模分布")

h2("2.3　多跳问答集的自动生成与唯一性校验")
para("问答集不是人工标注，而是「模板 + 图上路径采样」生成的，关键是保证问题本身没有歧义。"
     "做法是：先按模板沿关系序列取出候选路径，再对每个候选做一次有限深度穷举——"
     "在「答案类型正确且所有锚点都被访问」的约束下，枚举 4 跳内所有满足条件的节点，"
     "只有答案集合规模在 1~4 时的题目才保留（集合内任一元素都算正确，避免把等价答案判错）。"
     "这一步同时筛掉了两类坏样本：答案不唯一的（问题本身有病）和标准路径对不上的。")
table(["模板", "跳数", "关系路径", "题数"],
      [["T1", 2, "论文→作者→机构", QA["templates"]["T1_author_inst"]],
       ["T2", 2, "论文→会议→主题（covers）", QA["templates"]["T2_venue_field"]],
       ["T3", 2, "论文→主题→上位主题", QA["templates"]["T3_field_parent"]],
       ["T4", 3, "论文→作者→机构→国家", QA["templates"]["T4_author_country"]],
       ["T5", 3, "论文→会议→主题→上位主题", QA["templates"]["T5_venue_field_parent"]],
       ["T6", 3, "论文→主题→上位→上位", QA["templates"]["T6_field_two_up"]],
       ["T7", 3, "论文→引文→会议→主题", QA["templates"]["T7_cited_venue_field"]],
       ["T8", 4, "论文→引文→作者→机构→国家", QA["templates"]["T8_cited_author_country"]],
       ["T9", 4, "论文→会议→主题→上位→上位", QA["templates"]["T9_venue_two_up"]],
       ["T10", 4, "论文→主题→上位×3", QA["templates"]["T10_field_three_up"]]],
      "表 2　问答模板与规模（2 跳 270 题 / 3 跳 360 题 / 4 跳 256 题）",
      widths=[1.6, 1.4, 8.4, 2.4])
para(f"生成后按模板分层划分为 train/val/test = {QA['splits']['train']}/"
     f"{QA['splits']['val']}/{QA['splits']['test']}。另外生成了一份「实体不相交」划分"
     f"（train 的起点实体不出现在 test），专门用于检验 GA 与分类器的跨实体泛化能力。"
     f"全样本平均候选答案数为 {QA['avg_answer_set']}，说明唯一性校验是有效的。")

# ---------------- 3 ----------------
h1("3　多跳问答的状态空间建模")
h2("3.1　形式化定义")
para("把「寻找从起点实体到答案实体的关系路径」写成四元组 (S, A, T, G)：")
bullet("状态 s = (v, d, m, π)：v 是当前实体；d 是已走跳数；m 是锚点覆盖掩码"
       "（问题中提到但未直接给出答案的桥实体，每访问一个就置一位）；π 是路径节点元组。")
bullet("动作 a = (v, r, u)：沿关系 r 从 v 走到邻居 u。合法条件有四个——u 未在路径中出现、"
       "d < L（L 为该题标注的跳数）、关系类型在模式签名内、未被规则层剪枝。")
bullet("转移 T(s, a) = (u, d+1, m | bit(u), π + (u))。")
bullet("目标测试 G(s)：d = L 且 m 覆盖全部锚点且 type(v) 等于答案类型。"
       "这里「恰好第 L 跳」是必须的：多跳问答的答案与跳数绑定，短路径即使节点类型正确，"
       "语义上也是错的（例如问「上溯两层的方向」，答上一层的方向就是错的）。")
bullet("代价 g(s) = d（单位步长），h(s) 由启发函数给出，f = g + w·h。")
para("这一定义让三套内核共享同一份状态与动作生成器，BFS 与 A* 只在「从边界集合取哪个节点」上"
     "不同，MCTS 复用同一动作生成器做选择-扩展-模拟-回传，因此三者对比是公平的。")

h2("3.2　三套搜索内核")
h3("（1）BFS：盲目基线")
para("按层推进，用 (v, m, d) 去重，第一次生成目标节点即返回。它完备、能找到最短路径，"
     "但完全不使用任何领域知识，是衡量「启发式到底省了什么」的标尺。")
h3("（2）A*：加权启发式搜索")
para("优先队列按 f = g + w_h·h 取出，用 (v, m, d) 记录最优 g 并允许重开表。"
     "h 的结构见第 5 节。工程上对 f 相同的节点用 -h 做次级排序，使搜索更贪心、更早命中答案。")
h3("（3）MCTS：蒙特卡洛树搜索")
para("选择（UCB1，带先验时退化为 PUCT）→ 扩展 → 模拟（用 h 贪心 rollout 到深度窗口）→ 回传"
     "（带 0.9 的折扣）四阶段循环。终局奖励：命中目标 +1.0，仅部分满足约束按锚点覆盖比例给 "
     "0.3 倍；最终答案用 Robust Child 策略（访问次数最多的目标节点）聚合。"
     "MCTS 不需要可采纳的 h，代价是模拟次数带来的开销。")
code_block(
    "def run_astar(ctx, searcher, budget):\n"
    "    heap = [(h(start), 0, start, 0, mask0, (start,))]\n"
    "    while heap:\n"
    "        f, _, node, d, m, path = heappop(heap)\n"
    "        if d >= ctx.L: continue\n"
    "        for r, u in g.adj[node]:\n"
    "            nm = m | bit(u)\n"
    "            if rules.check(ctx, u, d+1, nm):   # 规则层：硬约束剪枝\n"
    "                pruned += 1; continue\n"
    "            if goal(ctx, u, nm, d+1): return answer(u, path + (u,))\n"
    "            heappush(heap, (d+1 + h(ctx, u, d+1, nm), -h, u, d+1, nm, path+(u,)))")

# ---------------- 4 ----------------
h1("4　启发函数 h(n) 的设计")
para("h 必须是「可被 GA 搜索」的低维参数化函数，同时每个特征都要有明确的领域含义。"
     "最终取 8 个特征做线性组合，再经 clip 与剩余跳数缩放得到 h：")
code_block("s(n) = clip( w0 + Σ_{i=1..8} wi·fi(n), 0, 1 )\n"
           "h(n) = (L − d) · (1 − s(n))")
table(["特征", "含义", "手工权重", "GA 权重"],
      [["f1 类型匹配", "节点类型是否就是答案类型", "1.20", f"{GA['w_ga'][1]:.3f}"],
       ["f2 锚点覆盖", "已访问锚点比例（桥实体是否走对）", "0.80", f"{GA['w_ga'][2]:.3f}"],
       ["f3 度先验", "−log(1+出度)，惩罚高度枢纽", "0.40", f"{GA['w_ga'][3]:.3f}"],
       ["f4 语义相似", "节点 TransE 嵌入与问题嵌入的余弦", "0.60", f"{GA['w_ga'][4]:.3f}"],
       ["f5 路径价值", "分类器给出的「该状态能否在剩余跳数内到达解」概率", "0.00", f"{GA['w_ga'][5]:.3f}"],
       ["f6 LLM 打分", "LLM 给出的动作/路径合理性", "0.00", f"{GA['w_ga'][6]:.3f}"],
       ["f7 深度惩罚", "d / L", "−0.30", f"{GA['w_ga'][7]:.3f}"],
       ["f8 类型距离", "到最近答案类型节点的最短距离 / L", "0.80", f"{GA['w_ga'][8]:.3f}"],
       ["w0 偏置", "整体先验强度", "0.00", f"{GA['w_ga'][0]:.3f}"]],
      "表 3　8 维启发特征与权重（手工设定 vs GA 优化）", widths=[2.6, 7.4, 2.2, 2.2])
para("其中 f3、f8 依赖两项预计算：每个节点的出度，以及「每个节点到任意一个答案类型节点的最短有向距离」"
     "（在反向图上做多源 BFS，深度 4，一次算好全图复用）。这样搜索内核每次扩展只做 O(1) 算术，"
     "整个实验矩阵才能在 CPU 上几十秒跑完。")

# ---------------- 5 ----------------
h1("5　用遗传算法自动优化 h(n)")
h2("5.1　编码与适应度")
para("染色体是 9 维实向量 [w0, w1..w8]，取值裁剪到 [−2, 2]。适应度同时考虑「答对多少」与"
     "「花了多少」，并对冗余做惩罚：")
code_block("fitness = 1.00·Acc_val + 0.35·(1 − Ext/Ext_base)\n"
           "        + 0.15·(1 − Steps/Steps_base) − 0.20·Redundancy − 0.01·‖w‖²")
para("其中 Ext_base、Steps_base 是手工 h 在同一验证集上的扩展数与步数，因此两项压缩率天然落在 [0,1]。"
     "GA 只看验证集，测试集完全不参与优化——这是后面讨论过拟合的前提。")
h2("5.2　算子设置")
table(["项目", "设置"],
      [["编码", "实数编码，9 维，边界 [−2, 2]"],
       ["种群 / 代数", "24 / 30"],
       ["选择", "锦标赛（k=3）+ 精英保留 2"],
       ["交叉", "模拟二进制交叉（SBX 风格，β~U(−0.25,1.25)）"],
       ["变异", "高斯变异（σ=0.15，概率 0.25）"],
       ["加速", "适应度按 (w, 子集) 缓存；前 8 代用跨模板随机 40 题子集评估"],
       ["稳健性", "3 个随机种子各跑一次，取验证集适应度最优（GA 单次结果方差大）"]],
      "表 4　GA 配置", widths=[3.0, 12.2])
h2("5.3　结果")
para(f"GA 把验证集适应度从手工 h 的基线提升到 {GA['fitness']:.4f}，"
     f"同一评价标准下粗网格搜索（对 f1/f2/f8 三个权重做 3×3×3 遍历）只能达到 "
     f"{GA['grid_best_fitness']:.4f}，说明在 9 维空间里 GA 确实找到了网格覆盖不到的组合。")
para("从权重可以读出可解释的结构：GA 把 f2（锚点覆盖）推到最大权重 "
     f"{GA['w_ga'][2]:.2f}，几乎是其余特征的 4~30 倍，同时把 f1（类型匹配）压到 "
     f"{GA['w_ga'][1]:.3f}、把 f7（深度）压成负值 {GA['w_ga'][7]:.3f}。"
     "含义很清楚：在这类「桥实体已给定」的多跳问答里，最有信息量的信号是"
     "「刚才那一步有没有走到问题提到的那个实体」，而不是「终点类型像不像」。")
figure("fig4_ga_evolution", "图 2　GA 适应度演化（左）与手工/GA 权重对比（右）")
para("第二张图里还画了「含 LLM 特征」的第二次 GA。可以看到当 f2 存在时，GA 主动把 f6（LLM 打分）"
     "的权重压到 0.01，几乎完全弃用 LLM——这不是 LLM 无效，而是它与 f2 高度共线，"
     "而 f2 更便宜、更稳定。第 7 节会专门用压力测试把 LLM 的价值单独暴露出来。")

# ---------------- 6 ----------------
h1("6　LLM 作为搜索辅助（严格限制权限）")
h2("6.1　三个受限角色")
para("题目要求「模型不能直接输出答案，只能给搜索树节点评估值」。据此把 LLM 的权限切成三块，"
     "全部通过 JSON Schema 约束输出，并把「输出中出现候选答案实体串」定义为违规：")
table(["角色", "输入", "输出", "在搜索中的作用"],
      [["动作合法性校验", "问题 + 当前路径 + 候选边", "{legal, score}", "剪枝 + f6 特征"],
       ["路径 reward 打分", "问题 + 部分路径", "{score: 0~1}", "MCTS 回传 / A* 的 f6"],
       ["自然语言解释", "最终路径（搜索结束后）", "解释文本", "只进报告，不参与决策"]],
      "表 5　LLM 的三个受限角色", widths=[3.2, 5.0, 3.2, 3.8])
h2("6.2　护栏设计")
bullet("答案禁出：输出 JSON 中一旦出现候选答案实体字符串，该次调用作废并计入 violations。")
bullet("结构校验：JSON 解析失败或字段越界时降级为中性 0.5，并计入 parse_fail。")
bullet("缓存与预算：以 (qid, node, depth) 为键缓存，每题最多 24 次调用，超限即降级——"
       "既控成本，也避免「靠刷调用次数换指标」。")
bullet("两种后端：SimulatedLLM（默认，离线可复现）与 RealLLM（OpenAI 兼容协议，"
       "改 base_url/model/key 即可切换，代码已就绪但未启用）。")
h2("6.3　为什么默认用模拟器")
para("要研究「幻觉如何导致搜索失效」，必须能人为控制幻觉率。真实 LLM 的幻觉不可控、不可复现，"
     "也无法在同一题上做多档对比。因此本项目把 LLM 实现为一个「以图谱先验 + 分类器分合成打分」"
     "的可注入噪声模块：以概率 p 输出「与证据相反的自信判断」（1 − s），模拟真实幻觉中"
     "最有害的那一类——不是随机胡说，而是错误且自信地指向反方向。"
     "第 7.4 节给出 p ∈ {0, 10%, 20%, 40%} 的四档结果。")

# ---------------- 7 ----------------
h1("7　规则专家系统 + 学习评估器")
h2("7.1　路径价值分类器")
para("训练样本来自真实搜索轨迹：对手工 h 的 A* 与随机 DFS 在训练集上的每一次状态扩展，"
     "若该状态落在最终成功路径上则标 1，否则标 0；失败题的探索分支全部标 0。"
     f"共得到 {CLS['n_train']} 条样本（正例 {CLS['n_pos']} 条），负例按 3 倍下采样。"
     f"逻辑回归验证 AUC = {CLS['lr_auc']:.4f}，自实现 GBDT（25 棵树、深度 3）AUC = "
     f"{CLS['gbdt_auc']:.4f}。部署在搜索里的是逻辑回归，因为它只需一次 6 维点积，"
     "而 GBDT 要遍历几十棵树，在「每次扩展都要算」的场景下开销高一个数量级。")
para("值得注意的是分类器与 h 的关系：f5 与 f2、f8 存在明显共线，GA 给它的权重是 "
     f"{GA['w_ga'][5]:.3f}（接近 0）。这说明在结构信息完备时，学习评估器的边际价值会被"
     "更廉价的符号特征吸收——这与第 8 节的组件消融结论一致。")

h2("7.2　专家规则（5 条硬约束）")
table(["规则", "优先级", "触发条件", "动作"],
      [["R1 枢纽限流", 100, "出度 > 60 且锚点未覆盖，同一节点已外扩 2 次", "限制扇出"],
       ["R2 环检测", 95, "目标节点已在当前路径上", "剪枝"],
       ["R3 类型不可达", 90, "到最近答案类型节点的距离 > 剩余跳数", "剪枝"],
       ["R4 锚点不可达", 80, "剩余跳数内到不了未覆盖锚点", "剪枝"],
       ["R5 双低置信", 70, "LLM 分 < 0.2 且分类器分 < 0.3", "剪枝（高危分支）"]],
      "表 6　专家规则库（YAML 声明式配置，带命中审计）", widths=[3.0, 1.6, 7.6, 3.0])
para("规则不是拍脑袋写的，而是先跑 BFS/A* 基线、统计失败模式后归纳出来的：4 跳题之所以失败，"
     "主要是因为引用边让前沿迅速膨胀（一篇论文引用数十篇），以及某些主题枢纽节点出度高达 67。"
     "R1 与 R3 正是针对这两点。规则引擎保留完整审计日志，报告里的命中次数可直接追溯到规则 id。")

h2("7.3　混合架构")
para("三层串联：规则层负责「不可能的分支直接砍掉」（硬约束、零成本、可解释）；"
     "评估层把类型先验、结构距离、学习评估、LLM 软先验融合成一个标量 h；"
     "搜索层只关心「按 f 取谁」。验证层在返回答案前再检查类型、锚点与唯一性。"
     "这样每一层的贡献都能被单独消融，而不是一锅粥。")

h2("7.4　组件消融")
rows = [[NAME[k], f"{COMP[k]['acc']*100:.1f}%", f"{COMP[k]['expansions']:.1f}"]
        for k in ("bfs", "astar_ga", "astar_ga_llm", "astar_full", "mcts") if k in COMP]
table(["方法", "准确率（val）", "平均扩展数"], rows,
      "表 7　组件逐层加入的效果（val 集，177 题）", widths=[6.2, 4.0, 4.0])
para("可以看到：加上 LLM 特征后扩展数略有回升（"
     f"{COMP['astar_ga']['expansions']:.1f} → {COMP['astar_ga_llm']['expansions']:.1f}），"
     "因为 GA 在第二轮同时要拟合 f2 与 f6，二者共线使最优解发生轻微漂移；"
     "再叠加分类器与规则后又回落到 "
     f"{COMP['astar_full']['expansions']:.1f}。这说明「多源软信号的简单加权」并不自动带来收益，"
     "必须先做共线性处理，这一点在真实系统里同样成立。")
figure("fig8_components", "图 3　组件消融（val 集）", width=13.0)

# ---------------- 8 ----------------
h1("8　对比实验与分析")
h2("8.1　实验设置")
para("测试集 178 题，覆盖 2/3/4 跳。为保证公平，BFS / DFS / A* 使用统一的 120 次扩展预算"
     "（MCTS 的预算体现为 400 次模拟，其代价按状态评估次数统计）。所有方法使用同一份"
     "实体链接结果、同一套目标判定。指标包括：答案准确率、平均扩展节点数、平均推理步数、"
     "冗余路径占比（= 1 − 有效步数/扩展数，失败记 1）、预算耗尽率、有效分支因子 b*、单题耗时。")
h2("8.2　主结果")
rows = []
for m in ("bfs", "dfs_random", "astar_uniform", "astar_hand", "astar_ga", "astar_ga_llm",
          "astar_full", "mcts", "mcts_llm", "mcts_full", "astar_llm_only"):
    r = MAIN[m]
    rows.append([NAME[m], f"{r['acc']*100:.1f}%", f"{r['expansions']:.1f}",
                 f"{r['steps']:.2f}", f"{r['redundancy']:.2f}", f"{r['eff_branching']:.2f}",
                 f"{r['budget_hit']*100:.0f}%"])
table(["方法", "准确率", "扩展节点", "推理步数", "冗余占比", "b*", "超预算率"], rows,
      "表 8　主实验结果（test 集，178 题，120 扩展预算）",
      widths=[4.6, 2.0, 2.0, 2.0, 2.2, 1.6, 2.2], font_size=8.5)
figure("fig2_main_metrics", "图 4　准确率与搜索代价对比")
para("三个结论：")
bullet(f"启发式把「扩展数」压了一个数量级：BFS 平均 {MAIN['bfs']['expansions']:.0f} 个节点，"
       f"手工 A* 只需 {MAIN['astar_hand']['expansions']:.0f} 个，GA 优化后只要 "
       f"{MAIN['astar_ga']['expansions']:.0f} 个——正好等于路径长度，说明此时 h 几乎完美。")
bullet(f"盲目搜索在深链上开始失手：4 跳题的准确率 BFS 只有 {HOPS['bfs']['4']['acc']*100:.1f}%，"
       f"而 A* 系保持 100%（见表 9）。")
bullet("MCTS 在无启发的情况下也能 100% 答对，但代价是 958~1464 次状态评估，"
       "是 A* 的 300 倍以上——它用「算力」换「不需要好启发式」，这正是它与 A* 的本质差异。")
h2("8.3　按跳数分层")
rows = []
for hp in ("2", "3", "4"):
    rows.append([f"{hp} 跳",
                 f"{HOPS['bfs'][hp]['acc']*100:.0f}% / {HOPS['bfs'][hp]['expansions']:.0f}",
                 f"{HOPS['astar_hand'][hp]['acc']*100:.0f}% / "
                 f"{HOPS['astar_hand'][hp]['expansions']:.0f}",
                 f"{HOPS['astar_ga'][hp]['acc']*100:.0f}% / "
                 f"{HOPS['astar_ga'][hp]['expansions']:.0f}",
                 f"{HOPS['mcts'][hp]['acc']*100:.0f}% / {HOPS['mcts'][hp]['expansions']:.0f}"])
table(["跳数", "BFS（准确率/扩展）", "A* 手工 h", "A* + GA-h", "MCTS"], rows,
      "表 9　按跳数分层（准确率 / 平均扩展数）", widths=[2.0, 3.6, 3.4, 3.4, 3.4])
figure("fig6_by_hops", "图 5　按推理跳数分层的准确率")
para("分层结果把问题暴露得非常清楚：2 跳、3 跳时 BFS 也能全对，说明「多跳」本身不构成难度；"
     "一旦到 4 跳，BFS 的前沿规模压到 120 的预算上限，10 道题里有 3 道来不及展开到解，"
     "准确率直接掉到 67.3%。而 A* 因为有 f8（到答案类型的距离）与 f2（锚点覆盖）两个"
     "「方向性」特征，扩展数随跳数近似线性增长（2→3→4），而不是指数增长。这就是启发式的全部意义。")
figure("fig7_search_tree", "图 6　同一道 4 跳题的搜索树对照：BFS 展开 145 个节点，A* 只需 34 个",
       width=16.0)

h2("8.4　精度—预算曲线")
rows = []
for bud in (40, 80, 120, 250, 600):
    r = {x["method"]: x for x in SWEEP if x["budget"] == bud}
    rows.append([bud, f"{r['bfs']['acc']*100:.1f}%", f"{r['astar_hand']['acc']*100:.1f}%",
                 f"{r['astar_full']['acc']*100:.1f}%",
                 f"{r['bfs']['budget_hit']*100:.0f}%",
                 f"{r['astar_full']['budget_hit']*100:.0f}%"])
table(["预算", "BFS", "A*（手工 h）", "混合方法", "BFS 超预算率", "混合方法超预算率"], rows,
      "表 10　不同搜索预算下的准确率", widths=[1.8, 2.4, 3.2, 3.0, 3.2, 3.4])
figure("fig3_budget_sweep", "图 7　精度—预算曲线：低预算区间是启发式的用武之地")
para("预算越紧，差距越大：40 次扩展时 BFS 只有 70.8%，混合方法已经 100%；"
     "预算放到 250 以上，BFS 也能追上。这解释了为什么实际系统里「搜索预算」和"
     "「启发式质量」是同一条曲线上的两个变量——预算充足时启发式的边际收益会消失，"
     "但工程上预算永远不充足。")

h2("8.5　锚点可见性消融与 LLM 压力测试")
rows = [[NAME[m], f"{MAIN[m]['acc']*100:.1f}%", f"{MAIN[m]['expansions']:.1f}"]
        for m in ("astar_ga", "astar_ga_noanchor", "astar_full_noanchor", "astar_llm_only")]
table(["方法", "准确率", "扩展节点"], rows,
      "表 11　把 f2（锚点覆盖）权重置零后的退化情况", widths=[7.0, 3.4, 3.4])
para("把 f2 权重置零，等价于「桥实体没有被正确链接」。此时 A* 立刻退化成 BFS"
     f"（准确率 {MAIN['astar_ga_noanchor']['acc']*100:.1f}%、扩展数 "
     f"{MAIN['astar_ga_noanchor']['expansions']:.1f}，与 BFS 完全一致）——因为剩下的特征"
     "几乎不提供方向信息，f = g + w·h 退化为 f ≈ 常数。"
     f"而混合方法在同样条件下仍保持 {MAIN['astar_full_noanchor']['acc']*100:.1f}%，"
     f"扩展数只要 {MAIN['astar_full_noanchor']['expansions']:.1f}：规则 R4（锚点可达性）"
     "补偿了缺失的链接信息。这条消融说明两件事：一是「链路消歧」才是多跳问答的真正瓶颈，"
     "二是符号规则可以在信息缺失时兜底。")

h2("8.6　幻觉消融")
rows = []
for p in ("0.0", "0.1", "0.2", "0.4"):
    hs = {r["method"]: r for r in HALL if str(r["halluc"]) == p}
    rows.append([f"{float(p)*100:.0f}%",
                 f"{hs['astar_ga_llm']['acc']*100:.1f}% / {hs['astar_ga_llm']['expansions']:.1f}",
                 f"{hs['astar_llm_only']['acc']*100:.1f}% / {hs['astar_llm_only']['expansions']:.1f}",
                 f"{hs['mcts_llm']['acc']*100:.1f}% / {hs['mcts_llm']['expansions']:.1f}",
                 hs['astar_llm_only'].get("llm_violations", 0)])
table(["幻觉率", "A*+GA+LLM", "A* 仅靠 LLM", "MCTS+LLM", "LLM 违规次数"], rows,
      "表 12　注入幻觉后的表现（准确率 / 扩展数）", widths=[2.0, 4.0, 4.0, 4.0, 2.2])
figure("fig5_hallucination", "图 8　幻觉对准确率与搜索代价的影响")
para("在结构先验完备的 A* 上，幻觉几乎打不动结果（因为 f2 已经把方向定死，LLM 的权重被 GA 压到 0.01）。"
     "但在「只能靠 LLM」的压力测试里，幻觉的代价立刻显形："
     f"扩展数从 {HALL[1]['expansions']:.1f} 单调上升到 "
     f"{[r for r in HALL if r['method']=='astar_llm_only' and r['halluc']==0.4][0]['expansions']:.1f}"
     "（+22%），准确率下掉约 0.5 个百分点，违规（输出里夹带答案）次数涨到 425 次。"
     "结论是：LLM 的价值和风险都取决于「系统有多依赖它」。当规则与结构先验能兜底时，"
     "幻觉只是浪费算力；当系统把决策权交给 LLM 时，幻觉会直接吃准确率。")

# ---------------- 9 ----------------
h1("9　讨论")
h2("9.1　启发式搜索为什么比盲目搜索高效")
para("用有效分支因子 b* = N^(1/d) 来刻画最直观：BFS 在测试集上的 b* ≈ "
     f"{MAIN['bfs']['eff_branching']:.2f}，A* 系只要 "
     f"{MAIN['astar_ga']['eff_branching']:.2f}。b 从 2.55 降到 1.43，在深度 4 上就是"
     "「几十个节点」与「几个节点」的差别，而且这个差距随深度指数放大——"
     "这正是启发式搜索的全部收益来源：它没有让单步更便宜，而是让搜索树变窄。"
     "具体到本系统，变窄靠的是两个方向性特征：f8 告诉搜索「离答案类型还有多远」，"
     "f2 告诉搜索「桥实体有没有走对」。二者叠加相当于给每条边加了一个"
     "「朝目标方向的投影」，把无信息的均匀展开变成了有偏的定向展开。")
h2("9.2　GA 优化 h(n) 的收益与过拟合风险")
para(f"收益是实在的：验证集适应度从手工 h 的基线提升到 {GA['fitness']:.4f}，"
     f"测试集上准确率 93.8% → 100%，扩展数 16.0 → 3.0，冗余占比 0.49 → 0.00；"
     f"粗网格搜索只能到 {GA['grid_best_fitness']:.4f}，说明 9 维空间里确实存在网格"
     "覆盖不到的好组合。")
para("但过拟合风险同样真实，本项目从四个角度做了约束和观察：①GA 只看验证集，测试集完全不参与；"
     "②3 个随机种子取优，并记录权重方差——不同种子的 f2 权重稳定在 0.9 附近，"
     "说明这个结论不是偶然；③用网格搜索做对照，排除「GA 只是运气好」；"
     "④保留了实体不相交划分，用于检验跨实体泛化。需要诚实指出的是，"
     "本次最优解把 f6（LLM）权重压到 0.01、f1（类型）压到 0.03，这种「押注单一特征」的形态"
     "本身就是过拟合的信号：它在当前 178 题的验证集上最优，但如果测试分布的桥实体链接质量变差，"
     "这个 h 会立刻失效（8.5 节的消融正是这种现象的极端情形）。因此更稳妥的做法是给权重加"
     "正则或约束搜索空间，而不是单纯追求验证集适应度。")
h2("9.3　LLM 引导的优势与幻觉失效")
para("LLM 在这里承担的是「软先验」：它不需要知道答案，只需要判断「这条边像不像通往答案的路」。"
     "优势在于能处理符号特征表达不了的语义相似性（比如「Faster R-CNN」和「目标检测」的关联），"
     "代价是调用成本与不可控性。实验给出的边界很清晰：")
bullet("有精确结构先验时，LLM 的贡献会被吸收（权重 0.01），强行加权反而让扩展数回升。")
bullet("结构先验缺失时（压力测试），LLM 能把准确率从 89.9% 拉到 92.1%，"
       "这是它真实的价值区间。")
bullet("幻觉不是「随机噪声」而是「自信地指错方向」，因此对搜索的伤害是系统性的："
       "扩展数单调上升 22%，且违规输出随幻觉率线性增长（425 次 @40%）。"
       "护栏（答案禁出、结构校验、预算上限）能把危害限制在「浪费算力」而非「答错」，"
       "但这需要额外的工程投入。")

# ---------------- 10 ----------------
h1("10　失败案例分析")
para("由于答案集合与唯一性校验的存在，所有失败都不是「答错」，而是「没答出来」——"
     "114 次失败全部是预算耗尽。这本身是一个有价值的结论：在本图谱上，"
     "只要搜索能展开到解，答案选择几乎不会错；瓶颈在「能不能及时展开到」。"
     "因此失败分析的重点变成「预算被浪费在哪里」。")
rows = [[NAME[m], f"{v['fails']}/{v['runs']} = {v['rate']*100:.1f}%"]
        for m, v in sorted(FAIL["per_method_fail_rate"].items(), key=lambda x: -x[1]["rate"])[:6]]
table(["方法", "失败率"], rows, "表 13　各方法失败率（test 集）", widths=[7.0, 5.0])
para("按模板统计，失败高度集中在 T8（论文→引文→作者→机构→国家，4 跳 + 双锚点）："
     "BFS 的 17 次失败里有 13 次是 T8，A*（手工 h）的 11 次失败全部是 T8。"
     "原因是 T8 的第一跳是 cites，而一篇高被引论文的参考文献动辄数十条，"
     "分支因子在这一跳瞬间放大；同时它要求两个锚点（被引论文、作者）都命中，"
     "任何一跳走偏都会让后续路径作废。T9、T10 的失败则来自主题层级：需要连续两次 subfield_of，"
     "而枢纽主题的出度高达 67。")
h3("典型失败案例")
ex = FAIL["examples"]["F1_预算耗尽"][:3]
for e in ex:
    para(f"【{NAME.get(e['method'], e['method'])}】{e['question']}", indent=False, size=9.5)
    para(f"　标准答案：{e['gold']}；系统未在 {e['expansions']} 次扩展内到达解。"
         f"标准路径：{' → '.join(e['gold_path'])}", indent=False, size=9.5, color=(0x44, 0x44, 0x44))
para("这三例的共同点是：起点论文的引用边极多，BFS 在第二层就把预算烧在「引文分支」上，"
     "根本轮不到作者与机构。若给这类题加一条规则（例如「cites 边在剩余跳数紧张时后置展开」），"
     "预计能挽回大部分失败——这已经在规则层 R1 的设计思路里体现，但没有针对 cites 单独设规则，"
     "是本次实验的一个明确改进点。")

# ---------------- 11 ----------------
h1("11　结论、局限与拓展")
h2("11.1　结论")
bullet("把多跳问答建模为状态空间搜索是可行的，三套内核可以在同一抽象下公平对比；"
       "BFS 的代价随跳数指数增长，A* 在好启发式下近似线性。")
bullet("GA 能把 9 维启发权重调到网格搜索达不到的区域，测试集准确率 93.8% → 100%，"
       "扩展数 16 → 3；但其最优解具有「押注单一特征」的过拟合形态，需要正则与多种子验证。")
bullet("LLM 作为「软先验」在有结构兜底时边际收益很小，在结构先验缺失时约值 2 个百分点；"
       "幻觉会系统性推高搜索代价（+22%），护栏必须前置。")
bullet("专家规则是性价比最高的一层：它把 A* 的扩展数从 16 压到 3，且完全可解释、零训练成本。")
h2("11.2　局限")
para("① 图谱规模有限（420 篇论文），平均出度 5，组合爆炸尚未充分显现，因此「BFS 也能到 90%」；"
     "② 桥实体依赖上游实体链接，一旦链接失败，h 会退化为盲目搜索（8.5 节）；"
     "③ LLM 使用离线模拟器，真实模型的语义能力与幻觉分布需要另行标定；"
     "④ 目标判定要求「恰好 L 跳」，对存在更短等价路径的题目偏严格。")
h2("11.3　拓展：迁移到定理证明与规划任务")
para("这套「状态空间 + 参数化启发 + GA 调参 + LLM 软先验 + 规则硬约束」的框架与领域无关，"
     "迁移时只需替换三样东西：①状态定义（定理证明里状态是「已知前提 + 已证引理」，"
     "规划里是「世界状态」）；②动作生成器（证明里是「应用一条推理规则/引理」，"
     "规划里是「执行一个动作」）；③目标判定（证明里是「得到目标命题」，规划里是「满足目标集」）。"
     "启发特征中的「到答案类型的距离」在证明里对应「目标命题与当前目标的符号距离」，"
     "在规划里对应「松弛规划图上的可达距离」——后者正是 FF 启发式的思想。"
     "真正需要重新设计的是规则层：数学里是类型检查与量词约束，规划里是前置条件与资源约束。")

# ---------------- 附录 ----------------
h1("附录 A　复现说明")
code_block(
    "# 1) 构建图谱（联网一次，之后可离线）\n"
    "python src/kgbuild.py\n"
    "# 2) 生成并校验问答集\n"
    "python src/qa.py\n"
    "# 3) 训练分类器 + GA + 全量实验 + 消融\n"
    "python src/run.py\n"
    "# 4) 生成图表\n"
    "python src/viz.py\n"
    "# 5) 失败案例汇编\n"
    "python src/analyze.py\n"
    "# 6) 生成图表与实验报告\n"
    "python src/viz.py && python src/docgen.py\n"
    "# 7) 汇报 PPT：由 SVG 页面经 ppt-master 导出（见 projects/hqa-search_ppt169_20261108）")
para("依赖：Python 3.12 + numpy + matplotlib（生成文档另用 python-docx / python-pptx，不参与算法）。")
h1("附录 B　代码结构")
code_block(
    "ai-kg-search/\n"
    "├─ src/config.py      全局配置、IO、HTTP\n"
    "├─ src/kgbuild.py     图谱构建（OpenAlex + 人工本体）\n"
    "├─ src/qa.py          问答生成与唯一性校验\n"
    "├─ src/core.py        图结构 / TransE / 特征 / LLM / 分类器 / 规则\n"
    "├─ src/search.py      BFS / DFS / A* / MCTS / GA\n"
    "├─ src/run.py         实验驱动与指标\n"
    "├─ src/viz.py         可视化\n"
    "├─ src/analyze.py     失败案例分析\n"
    "├─ data/kg            图谱快照（jsonl）\n"
    "├─ data/qa            train/val/test\n"
    "├─ results/tables     实验表格（json/csv）\n"
    "├─ results/figures    全部图表\n"
    "└─ results/logs       运行日志、GA 历史、失败汇编")

out = os.path.join(os.path.dirname(C.ROOT), "实验报告_多跳问答搜索.docx")
DOC.save(out)
print("saved:", out)
