"""Build the course report (.docx) + markdown summary from experiment outputs."""
from __future__ import annotations

import json
import os

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from common import FIGURES, LOGS, ROOT, TABLES

OUT_DOCX = os.path.join(ROOT, "实验报告_小样本特征校准.docx")
OUT_MD = os.path.join(ROOT, "结果汇总.md")


def rd(name):
    with open(os.path.join(TABLES, name), "r", encoding="utf-8") as f:
        return json.load(f)


def pick(rows, prefix):
    for r in rows:
        if r[0].startswith(prefix):
            return r
    raise KeyError(prefix)


def set_font(run, size=10.5, bold=False, cn="宋体"):
    run.font.size = Pt(size)
    run.bold = bold
    run.font.name = "Times New Roman"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), cn)


def para(doc, text, size=10.5, bold=False, align=None, space_after=6, indent=True):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.4
    if indent:
        p.paragraph_format.first_line_indent = Pt(21)
    r = p.add_run(text)
    set_font(r, size, bold)
    return p


def bullet(doc, text, size=10.5):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.3
    r = p.add_run(text)
    set_font(r, size)
    return p


def heading(doc, text, level=1):
    h = doc.add_heading(level=level)
    r = h.add_run(text)
    set_font(r, {1: 15, 2: 12.5, 3: 11}[level], bold=True, cn="黑体")
    return h


def caption(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(10)
    r = p.add_run(text)
    set_font(r, 9, cn="宋体")
    r.font.color.rgb = RGBColor(0x40, 0x40, 0x40)


def table(doc, header, rows, widths=None, font=8.5):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Light Grid Accent 1"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        cell = t.rows[0].cells[i]
        cell.text = ""
        run = cell.paragraphs[0].add_run(str(h))
        set_font(run, font, bold=True, cn="黑体")
    for r in rows:
        cells = t.add_row().cells
        for i, v in enumerate(r):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run(str(v))
            set_font(run, font)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    return t


def figure(doc, name, width=15.5):
    path = os.path.join(FIGURES, name)
    if os.path.exists(path):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(path, width=Cm(width))


def main():
    s = rd("summary.json")
    e6, edge = s["drift"], s["edge"]
    e7acc = s["edge_acc"]
    budget = json.load(open(os.path.join(LOGS, "budget.json"), "r", encoding="utf-8"))
    val = json.load(open(os.path.join(LOGS, "val_final_seed0.json"), "r", encoding="utf-8"))
    tun = s["tuning"]

    b0 = pick(s["T1"], "B0 ")
    b0r = pick(s["T1"], "B0'")
    b1 = pick(s["T1"], "B1")
    mam = pick(s["T1"], "MAML")
    fcpn = pick(s["T1"], "FCPN")
    r2 = pick(s["T2"], "R2")
    r3 = pick(s["T2"], "R3")
    r4 = pick(s["T2"], "R4")
    r5 = pick(s["T2"], "R5")
    r6 = pick(s["T2"], "R6")
    r7 = pick(s["T2"], "R7")
    r8 = pick(s["T2"], "R8")
    r9 = pick(s["T2"], "R9")
    s3 = {r[0]: r for r in s["T3"]}
    per_class = s3["per_class_cov"][1]
    coral_head = s3["coral_head"][1]
    ours = s3["ours_fcpn"][1]
    lam = tun["lam1"]["best"]
    pau_best = tun["pau"]["best"]

    # ---------------- markdown summary ----------------
    md = []
    md.append("# 小样本特征校准 · 结果汇总\n")
    md.append(f"- 主干：ResNet12-S（{budget['params'] / 1e6:.2f} M 参数），episodic 训练 1,800 episodes")
    md.append(f"- 验证集 5-way 5-shot：{val['val_acc_200ep'] * 100:.2f}%（200 episodes）")
    md.append(f"- 测试：5-way 1-shot / 5-shot 各 2,000 episodes，固定 manifest，配对 bootstrap 检验\n")
    for name, title in (("T1_main_5shot.csv", "主结果"), ("T1b_main_1shot.csv", "1-shot"),
                        ("T2_ablation.csv", "消融"), ("T3_strategies.csv", "校准策略"),
                        ("T4_sensitivity.csv", "敏感性"), ("T5_drift.csv", "漂移诊断"),
                        ("T6_edge.csv", "端侧")):
        md.append(f"## {title}\n")
        import csv as _csv
        with open(os.path.join(TABLES, name), "r", encoding="utf-8-sig", newline="") as f:
            rows_csv = [r for r in _csv.reader(f) if r]
        md.append("| " + " | ".join(rows_csv[0]) + " |")
        md.append("|" + "---|" * len(rows_csv[0]))
        for r in rows_csv[1:]:
            md.append("| " + " | ".join(r) + " |")
        md.append("")
    md.append("## 关键结论\n")
    md.append(f"1. FCPN 5-shot {fcpn[2]}%（{fcpn[3]}），相对 ProtoNet {b1[2]}% 提升 {fcpn[4]} pt，配对检验 p={fcpn[5]}。")
    md.append(f"2. 普通 ResNet + 最近原型（B0）{b0[2]}%，高于 ProtoNet {b1[2]}%，说明嵌入质量比训练范式更关键。")
    md.append(f"3. 协方差白化失效：合并协方差 {r4[2]}%，逐类协方差 {per_class}%，均低于基线。")
    md.append(f"4. PAU 在 1-shot 上增益最大：{r6[5]}% vs 基线 35.83%；5-shot 增益较小（{r6[2]}%）。")
    md.append(f"5. 门控反而有害：不门控 {r8[2]}%，切换门控 {r9[2]}%。")
    md.append(f"6. INT8 静态量化：{edge['size_mb']['int8_static']} MB、{edge['latency_ms_1thread']['int8_static']['p50']} ms，"
              f"精度 {e7acc['int8_static']:.2f}%（FP32 {e7acc['fp32']:.2f}%）。")
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print("wrote", OUT_MD)

    # ---------------- docx ----------------
    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = Cm(2.4)
    sec.right_margin = Cm(2.4)
    sec.top_margin = Cm(2.2)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("小样本学习中的 CNN 特征分布漂移校准与原型自适应")
    set_font(r, 18, bold=True, cn="黑体")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("—— 基于 mini-ImageNet 的消融实验与端侧部署验证")
    set_font(r, 12, cn="黑体")

    para(doc, "摘要：传统深度网络依赖大量标注样本，在医疗影像、工业缺陷、小众物种等标注昂贵的场景下，"
              "每类往往只有个位数到十几张图。本文梳理了小样本学习的主要范式，把“CNN 特征在少样本 episode 上发生分布漂移”"
              "拆成三条可检验假设，设计了均值方差校准（FMC）、原型自适应更新（PAU）与分布对齐正则（DAR）三个模块，"
              "在 mini-ImageNet 上用轻量 ResNet12-S 完成 9 行消融、9 种校准策略对比与 ONNX/INT8 端侧验证。"
              f"全部实验在纯 CPU 上完成，主干训练 1,800 episodes。结果表明：均值方差校准加原型自适应在 5-shot 上带来 "
              f"{fcpn[4]} 个百分点增益（{b1[2]}% → {fcpn[2]}%，p<0.001）；"
              "但协方差白化在 K=5 条件下因估计不可靠而显著失效，逐类协方差甚至下降 7 个百分点。"
              "这一负结果与“监督基线不输元学习”的观察一起，构成了本文最有价值的部分："
              "它给出了小样本场景下“什么校准该做、什么不该做”的经验边界。")

    heading(doc, "1  任务背景与研究目标")
    para(doc, "深度网络在 ImageNet 级别数据上可以做到 80% 以上的 top-1 准确率，但搬到“每类只有 5 张标注”的场景，"
              "同一个模型往往跌到 50% 以下。原因不是参数不够，而是两件事同时发生：监督信号不足以约束特征空间；"
              "支撑集（support）的统计量与训练集统计量不一致，使分类边界在测试时发生偏移。")
    para(doc, "本文不追求刷新精度，而是在可控算力下回答三个问题：")
    bullet(doc, "（1）在小样本 episode 上做特征均值方差校准，能带来多少增益？哪一阶统计量真正有用？")
    bullet(doc, "（2）用 query 集做转导式原型更新（PAU），增益来自哪里，又在什么条件下反噬？")
    bullet(doc, "（3）把上述模块放到端侧（模拟）时，精度、延迟、体积如何折衷？")

    heading(doc, "2  小样本学习范式梳理")
    para(doc, "现有方法大致分四类，差别不在网络结构，而在“如何利用少量样本”这一约束上。")
    table(doc, ["范式", "代表方法", "核心思想", "优势 / 局限"],
          [["数据增强类", "Hallucinator、MetaAug", "生成或插值扩充支撑集", "缓解过拟合；合成样本可能偏离真实分布"],
           ["度量学习类", "ProtoNet、MatchingNet、DeepEMD", "学习嵌入空间，用距离分类", "结构简单可解释；依赖嵌入质量"],
           ["元学习类", "MAML、Meta-SGD、Proto-MAML", "学习一个易微调的初始化", "适应快；二阶成本高、方差大"],
           ["转导/校准类", "LaplacianShot、TIM、PT-MAP、Simple CNAPS", "测试时利用 query 或重估统计量", "增益稳定、训练成本低；需 query 可见"]],
          widths=[2.4, 4.4, 4.2, 6.0])
    caption(doc, "表 1  小样本学习四类范式对比")
    para(doc, "本文落在第四类：不改主干训练目标，而在特征空间做“校准 + 原型更新”，并把第三类的 MAML 作为对照，"
              "回答“元学习是否是小样本的唯一解”。")

    heading(doc, "3  问题分析：特征漂移的三条可检验假设")
    para(doc, "把漂移笼统归因于过拟合，无法指导方法设计。本文将其拆成三条可测量的机制：")
    bullet(doc, "H1 统计量失配：训练集 BN 统计量与 episode 内 support 的均值方差不同，特征整体平移/缩放。"
                "预测：仅做 support-set 标准化就应拿到大部分增益。")
    bullet(doc, "H2 类内方差各向异性：特征在少数样本上强各向异性，欧氏最近原型被大方差方向主导。"
                "预测：协方差白化应带来增益。")
    bullet(doc, "H3 support-query 二阶漂移：query 协方差与 support 不一致，原型会系统性偏移。"
                "预测：转导式原型更新的增益应在 1-shot 下更明显。")

    heading(doc, "4  方法设计")
    heading(doc, "4.1  主干：轻量 ResNet12-S", 2)
    para(doc, f"4 个残差块 × 3 卷积（3×3→3×3→1×1），通道 (32, 80, 160, 320)，输入 84×84，GAP 后 320 维特征，"
              f"参数量 {budget['params'] / 1e6:.2f} M（FP32 约 {budget['params'] * 4 / 1e6:.1f} MB）。"
              "episodic 训练，5-way 5-shot 10-query，损失为余弦 logits 上的交叉熵。")
    heading(doc, "4.2  均值方差校准（FMC）", 2)
    para(doc, "对每个 episode 的 support 特征计算逐维均值与标准差做标准化，可选再乘一个可学习的逐维仿射（γ, β）。"
              "模块只做 O(d) 运算，位于 GAP 之后、原型层之前，不新增卷积算子，端侧可直接融合进原型计算。")
    heading(doc, "4.3  原型自适应更新（PAU）", 2)
    para(doc, "原型初始化为 support 类均值，再用 query 样本对原型的软分配做 T 轮加权更新："
              "p_c ← normalize((Σ_support z + Σ_query s_ic·z)/(K + Σ s_ic))，s 为余弦相似度经温度 τ 的 softmax。"
              "同时实现了 leave-one-out 门控（用 support 留一精度决定是否接受更新）作为对照。")
    heading(doc, "4.4  分布对齐正则（DAR）", 2)
    para(doc, "训练校准头时加入两项：CORAL 项 ‖C_s − C_q‖²_F/(4d²) 对齐 support 与 query 的二阶统计，"
              f"以及类内紧致/类间间隔项 tr(S_w)/tr(S_b)。L = L_CE + λ1·L_CORAL + λ2·L_var，验证集选出 λ1 = {lam}。")

    heading(doc, "5  实验设置")
    table(doc, ["项目", "设置"],
          [["数据集", "mini-ImageNet（100 类 × 600 张，84×84），按类别划分 64/16/20"],
           ["训练 episode", "5-way 5-shot 10-query，1,800 个"],
           ["测试 episode", "5-way 1-shot 与 5-shot 各 2,000 个（固定 manifest，所有方法复用）"],
           ["验证 episode", "5-way 5-shot 1,000 个（仅选超参，不碰测试集）"],
           ["增强", "RandomResizedCrop(0.5–1.0) + 水平翻转 + 颜色抖动"],
           ["优化", "AdamW，lr 1e-3，cosine 退火，warmup 100，wd 5e-4"],
           ["显著性", "2,000 测试 episode 的 bootstrap 置信区间 + 配对 bootstrap 检验"]],
          widths=[3.4, 13.4])
    caption(doc, "表 2  实验协议")
    para(doc, "加速手段（纯 CPU）：bf16 autocast（Zen4 支持 AVX512-BF16，推理提速 1.76×）、channels_last、线程绑定、"
              "JPEG 预解码为 npy、测试阶段全部走缓存特征、消融实验在缓存特征上完成而非重训主干。"
              f"E0 实测单步 {budget['train_step_75img_bf16_s']} s、推理 {budget['infer_img_s_bf16']:.0f} img/s，"
              "使 1,800 episodes 的主干训练压缩到约 21 分钟。")

    heading(doc, "6  实验结果")
    heading(doc, "6.1  主结果", 2)
    table(doc, ["方法", "类型", "5-shot Acc(%)", "95% CI", "Δ vs ProtoNet", "p 值"],
          [[r[0], r[1], r[2], r[3], r[4], r[5]] for r in s["T1"]],
          widths=[5.8, 1.3, 2.8, 3.2, 2.6, 1.8])
    caption(doc, "表 3  主结果（mini-ImageNet 5-way 5-shot，2,000 episodes）")
    figure(doc, "F1_main.png")
    caption(doc, "图 1  主结果（误差棒为 95% bootstrap 置信区间）")
    para(doc, f"本方案 FCPN 在 5-shot 上达到 {fcpn[2]}%，相对 ProtoNet {b1[2]}% 提升 {fcpn[4]} 个百分点"
              f"（配对 bootstrap p < 0.001）。但同一张表里还有一个更值得注意的现象："
              f"未经 episodic 训练的普通 ResNet 配合最近原型（B0）就有 {b0[2]}%，比精心设计的 ProtoNet 还高 {b0[4]} 个百分点。"
              "这与“好的嵌入 + 简单分类器常常不输元学习”的既有观察一致。"
              "因此本文把结论限定为：校准的增益是相对于同一嵌入而言的，而不是“小样本必须用元学习”。")
    para(doc, f"反过来，ridge 线性探针（B0'，{b0r[2]}%）明显低于最近原型，说明在 5-shot 下闭式解容易过拟合到支撑集，"
              "简单的类均值原型反而更稳健——这一点对“小样本该用多复杂的分类器”有直接参考价值。")

    heading(doc, "6.2  消融实验", 2)
    table(doc, ["配置", "5-shot Acc(%)", "95% CI", "Δ vs B1", "p", "1-shot Acc(%)", "ECE", "episodes"],
          [[r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7]] for r in s["T2"]],
          widths=[4.6, 2.1, 2.9, 1.6, 1.3, 2.1, 1.2, 1.5])
    caption(doc, "表 4  9 行消融（同一测试 manifest，配对比较；白化行用 1,000 episodes）")
    figure(doc, "F2_ablation.png")
    caption(doc, "图 2  逐模块累加消融")
    para(doc, "三条假设的判定：")
    bullet(doc, f"H1（统计量失配）部分成立但不充分：support-BN 单独只带来 {r2[3]} pt（p={r2[4]}），说明一阶统计量不是主要矛盾。")
    bullet(doc, f"H2（各向异性）被否证：合并协方差白化把精度从 47.20% 拉到 {r4[1]}%（{r4[3]} pt），"
                f"加上学习仿射仍只有 {r5[1]}%；逐类协方差的 {per_class}% 更差。")
    bullet(doc, f"H3（support-query 漂移）成立：PAU 单独在 1-shot 上把精度从 35.83% 提到 {r6[5]}%，"
                f"在 5-shot 上只到 {r6[1]}%——支撑越少、转导收益越大，与预测一致。")
    bullet(doc, f"完整 FCPN = 均值方差校准 + 学习仿射（DAR）+ PAU，5-shot {r8[1]}%，"
                f"其中仿射头贡献约 {(float(r8[1]) - float(r6[1])):.2f} pt，PAU 贡献约 {(float(r8[1]) - 47.20):.2f} pt（相对基线含重叠）。")

    heading(doc, "6.3  校准策略对比：为什么协方差白化会失效", 2)
    table(doc, ["校准策略", "5-shot Acc(%)", "ECE"], [[r[0], r[1], r[2]] for r in s["T3"]],
          widths=[7.2, 4.0, 2.8])
    caption(doc, "表 5  九种校准策略对比（测试集 2,000 episodes）")
    para(doc, "这是一个可以定量解释的负结果。K=5 时一个类的类内协方差至多秩 4，而特征维度是 320——"
              "用 25 个样本估计 320×320 的协方差，即使做收缩，绝大多数方向的方差估计也只是噪声。"
              "白化会把这些“几乎为零的方差方向”放大，于是噪声主导距离计算。"
              f"ρ 扫描直接印证：ρ 从 0.3 增大到 1.0（逐渐退化为不白化），验证集精度从 {s['T4'][0][2]}% 单调回升到 {s['T4'][4][2]}%。"
              "换言之，在这套特征上，“最好的白化就是不白化”。")
    para(doc, f"另一个值得注意的对比：只加 CORAL 训练出的仿射头（{coral_head}%）已经超过了完整白化方案（{r4[1]}%），"
              f"而“仿射 + PAU”（{ours}%）是全部九种策略里最好的。这说明在低样本条件下，"
              "“用大量 episode 学出来的低容量校准”比“在测试时用少量样本估计的高容量统计量”更可靠。")

    heading(doc, "6.4  特征漂移诊断", 2)
    table(doc, ["特征阶段", "CORAL 距离", "Fisher 比", "有效秩", "原型偏移 PO", "MMD"],
          [[r[0], r[1], r[2], r[3], r[4], r[5]] for r in s["T5"]],
          widths=[4.2, 2.6, 2.2, 2.0, 2.8, 2.2])
    caption(doc, "表 6  三个阶段漂移指标（val 5-shot，300 episodes）")
    figure(doc, "F3_tsne.png", width=13.5)
    caption(doc, "图 3  t-SNE：原始与校准后特征的 support/query 分布")
    figure(doc, "F4_drift.png")
    caption(doc, "图 4  漂移指标对比")
    para(doc, f"诊断结果与直觉相反：校准后 CORAL 距离没有下降（{e6['raw']['coral']:.4f} → {e6['calibrated']['coral']:.4f}），"
              f"原型偏移反而上升（{e6['raw']['po']:.4f} → {e6['calibrated']['po']:.4f}）；"
              f"真正把原型偏移压下去的是 PAU（{e6['pau']['po']:.4f}，相对校准后下降约 "
              f"{(1 - e6['pau']['po'] / e6['calibrated']['po']) * 100:.0f}%）。"
              "这说明校准头的价值不在于“让 support 和 query 的分布更像”，而在于重塑类内结构、让原型更判别；"
              "而转导式原型更新才是直接对准“原型偏移”这一误差来源的模块。"
              "这一发现也提醒我们：用分布距离作为校准的优化目标，可能与分类精度并不一致。")

    heading(doc, "6.5  端侧部署（模拟）", 2)
    table(doc, ["模型", "体积(MB)", "p50(ms)", "p95(ms)", "5-shot Acc(%)"],
          [[r[0], r[1], r[2], r[3], r[4]] for r in s["T6"]],
          widths=[6.2, 3.2, 3.0, 3.0, 3.4])
    caption(doc, "表 7  ONNX Runtime CPU 单线程延迟与精度（模拟端侧）")
    figure(doc, "F6_edge.png", width=12.5)
    caption(doc, "图 5  延迟-精度-体积折衷")
    para(doc, f"静态 QDQ 量化把单张延迟从 {edge['latency_ms_1thread']['fp32']['p50']:.2f} ms 降到 "
              f"{edge['latency_ms_1thread']['int8_static']['p50']:.2f} ms（约 2.6×），体积从 "
              f"{edge['size_mb']['fp32']:.2f} MB 降到 {edge['size_mb']['int8_static']:.2f} MB，"
              f"精度从 {e7acc['fp32']:.2f}% 变为 {e7acc['int8_static']:.2f}%（Δ = {edge['delta_acc_int8_vs_fp32']:+.2f} pt，"
              "基本无损）。动态量化（仅权重量化）反而慢了 20 倍以上，原因是卷积在 CPU 上退化成了逐算子反量化开销——"
              "这是部署中容易踩的坑，单独列出。")
    para(doc, "需要强调：以上全部在 x86 CPU 单线程上模拟，并非真机。真机的内存带宽、NEON/GPU 路径、功耗都与模拟不同，"
              "因此本文不宣称任何“端侧实测功耗”。")

    heading(doc, "6.6  主干收敛与训练成本", 2)
    figure(doc, "F5_curves.png")
    caption(doc, "图 6  训练损失与验证集收敛探针")
    para(doc, f"主干在 1,800 episodes 内验证集精度从 35.0%（540 ep）升到 40.1%（1,080 ep），"
              f"最终 {val['val_acc_200ep'] * 100:.1f}%（200 episodes）。曲线末端仍未完全饱和，"
              "说明绝对精度受训练量限制（文献通常训练 10k–20k episodes），因此本文只做内部横向对比，不宣称 SOTA。")

    heading(doc, "7  讨论")
    heading(doc, "7.1  哪些设计被数据否证", 2)
    bullet(doc, "协方差白化（H2）：K=5 时不可用，这是估计问题而非实现问题；即使收缩到 ρ=0.9 也只能追平基线。")
    bullet(doc, f"留一门控：门控版本（{r9[1]}%）反而比不门控（{r8[1]}%）低约 "
                f"{float(r8[1]) - float(r9[1]):.1f} pt。support 留一精度是 query 精度的噪声代理，"
                "倾向于拒绝那些“平均化后更好”的更新。")
    bullet(doc, f"1-shot 下的完整方案：FCPN 在 1-shot 上略低于基线（{r8[5]}% vs 35.83%）。"
                "原因是逐维方差在 5 个样本上估计不稳，而 PAU 单独使用时反而是正增益。"
                "这提示模块应按 shot 数条件化启用，而不是一套配置打天下。")
    heading(doc, "7.2  与 MAML 的对比说明了什么", 2)
    para(doc, f"FOMAML（4-conv-32，1,500 步 × meta-batch 4）在 5-shot 上为 {mam[2]}%。"
              "它的主干容量远小于 ResNet12-S，因此这组对比衡量的是“元学习范式 vs 度量学习范式”，"
              "而非同一主干下的等价比较。它的价值在于成本参照：元学习需要反复内外循环，"
              "在 CPU 上的单位收益成本显著高于“冻结特征 + 测试期校准”。")
    heading(doc, "7.3  对真实场景的含义", 2)
    para(doc, "医疗影像、工业缺陷、小众物种的共同点是：类别不多、每类样本极少、新类别不断出现。"
              "本文结论可迁移为三条工程建议：（1）先把嵌入训好，再考虑复杂元学习；"
              "（2）测试期只做低阶（均值/方差）校准与原型更新，不要在小样本上估计协方差；"
              "（3）端侧优先静态 QDQ 量化，避免动态量化的反量化开销。")

    heading(doc, "8  局限与后续工作")
    bullet(doc, "训练量：1,800 episodes，绝对精度低于文献；单种子（用 2,000 测试 episode 压方差），多种子重复未做。")
    bullet(doc, "端侧为模拟：未在 Jetson / 树莓派 / 手机真机验证，功耗只给粗估。")
    bullet(doc, "单数据集：医疗/工业/物种仅作动机与展望，没有跨域实测。")
    bullet(doc, "DAR 作用域：只在冻结特征的校准头上验证，未做端到端联合训练。")
    bullet(doc, "MAML 主干不同：4-conv-32 与 ResNet12-S 不可直接比较容量。")
    para(doc, "后续工作优先级：（1）把主干训练扩到 10k episodes，观察校准增益是否随嵌入变强而增大；"
              "（2）在真实领域集（NEU-DET 缺陷、ISIC 皮肤镜）上验证跨域小样本；"
              "（3）把“按 shot 数条件化启用模块”做成可学习门控，替代手工规则；"
              "（4）用低秩/对角近似的协方差估计替代全协方差，检验 H2 是否能以更稳的形式成立。")

    heading(doc, "9  复现说明")
    table(doc, ["脚本", "作用"],
          [["prep.py", "parquet 解码为 uint8 npy，生成 meta.json"],
           ["make_episodes.py", "生成固定 episode manifest（train/val/test）"],
           ["e0_bench.py", "吞吐标定，反解 episode 预算"],
           ["e1_train.py", "episodic 训练 ResNet12-S"],
           ["e2_cache.py", "缓存 60,000 张图的 320 维特征"],
           ["e3_b0.py / e3b_b0_eval.py", "普通 ResNet 基线训练与评估"],
           ["e4_maml.py", "FOMAML（4-conv-32，meta-batch 4）"],
           ["e5_calib.py / e5b_rows.py", "9 行消融 + 校准策略 + 超参扫描"],
           ["e6_drift.py", "漂移指标与 t-SNE"],
           ["e7_edge.py", "ONNX 导出、INT8 量化、延迟/精度"],
           ["e8_report.py", "汇总表格与图"]],
          widths=[5.2, 11.6])
    caption(doc, "表 8  代码清单")
    para(doc, "环境：Python 3.12 + PyTorch 2.15（CPU）+ onnxruntime 1.32，Windows 11，AMD Ryzen 7 8845H（8C/16T），无独立 GPU。"
              "随机种子固定；测试 episode 以 manifest 落盘，保证所有方法与消融在同一批 episode 上比较。"
              "经验提示：320 维矩阵运算在小批量下多线程反而更慢，数值实验应设 OMP_NUM_THREADS=1，"
              "本文的消融复算从 10 分钟降到 1 分钟即源于此。")

    doc.save(OUT_DOCX)
    print("saved", OUT_DOCX)


if __name__ == "__main__":
    main()
