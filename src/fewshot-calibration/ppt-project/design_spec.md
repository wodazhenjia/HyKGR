<!-- ppt-master-schema: design-spec/v1 -->
# fewshot-calib - Design Spec

## I. Project Information

| Item | Value |
| --- | --- |
| Project Name | fewshot-calib_20261129 |
| Canvas Format | PPT 16:9 (1280×720) |
| Page Count | 13 |
| Primary Language | zh-CN |
| Target Audience | 课程评审老师与同班同学（人工智能方向）：具备深度学习基础，但未接触过小样本特征校准 |
| Communication Intent | 先解释小样本下 CNN 特征为何漂移，再用实验逐条判定三条可检验假设，最后落到工程可用的结论；负结果与正结果同等重要 |
| Desired Audience Outcome | 能复述三条假设各自的判定；理解协方差白化在 K=5 为何必然失效；记住两条工程结论——嵌入质量优先于训练范式、端侧用静态 QDQ |
| Core Message / Ask / Action | 校准的增益来自低阶统计量与原型更新，不来自高阶协方差；被证伪的假设本身构成可交付的知识边界 |
| Delivery Context | 课堂现场汇报（presenter-led），约 6–8 分钟，后排投影需可读 |
| Artifact Afterlife | 课后作为报告附件留档、答辩复用 |
| Reading Mode | balanced |
| Content Strategy | balanced：重构叙事、保留全部事实与数字，不改写实验结论 |
| Design Style | 结论先行 · 瑞士网格（pyramid + swiss-minimal） |
| AI Image Acquisition Path | not applicable |
| Generation Mode | continuous |
| Spec Refinement | disabled |
| Speaker Notes | enabled — 最终 Stage-2 建议值（默认开） |
| Custom Animations | enabled — 用户明确要求“加动画” |
| Narration Audio | disabled — 最终 Stage-2 建议值（默认关） |
| Created Date | 2026-11-29 |

## II. Canvas Specification

| Property | Value |
| --- | --- |
| Format | PPT 16:9 |
| Dimensions | 1280 × 720 |
| viewBox | `0 0 1280 720` |
| Margins | 页边 64px；上边 56px；下边 56px |
| Content Area | 1152 × 608（x 64–1216，y 56–664） |

## III. Visual Theme

### Theme Style

- **Mode**: pyramid
- **Visual style**: swiss-minimal
- **Theme**: 实验记录式瑞士网格——近黑文字块与单一大色块分区，纸白底，无阴影无渐变，靠网格与留白建立秩序
- **Tone**: 克制、可核查、结论先行；不庆祝涨点，先呈现边界

### Color Scheme

| Role | HEX | Purpose |
| --- | --- | --- |
| Background | #FAFAF8 | 纸白主底 |
| Secondary background | #E9E9E3 | 表头、分区块、图注底 |
| Primary | #14181C | 标题、大字块、主导色平面 |
| Accent | #0E6E6E | 成立/增益语义色，结构强调 |
| Secondary accent | #B4341F | 失效/负结果语义色 |
| Body text | #23282D | 正文 |
| Secondary text | #5A6067 | 图注、来源行、注释 |
| Divider | #D5D5CE | 细分隔线、表格边框 |
| Positive | #0E6E6E | 成立、增益 |
| Negative | #B4341F | 失效、下降 |

## IV. Typography System

### Font Plan

| Role | Character (Reference) | Primary | English if non-English | Fallback tail |
| --- | --- | --- | --- | --- |
| Title | 中性无衬线，字重对比承担层级 | Microsoft YaHei | Arial | sans-serif |
| Body | 同族常规字重，保证长句可读 | Microsoft YaHei | Arial | sans-serif |

- **Title stack**: `Microsoft YaHei, Arial, sans-serif`
- **Body stack**: `Microsoft YaHei, Arial, sans-serif`
- **Data stack**: `Consolas, Microsoft YaHei, monospace`

### Font Size Hierarchy

| Purpose | Anchor Size (px) |
| --- | ---: |
| Body | 24 |
| Title | 40 |
| Subtitle | 28 |
| Annotation | 18 |
| Lead | 30 |
| Footnote | 15 |
| Data | 56 |

## V. Layout Principles

### Deck-wide Direction

- **Hierarchy direction**: 结论句先落眼，随后是证据（图/表/数字），最后是来源与页码；页面自上而下读
- **Composition tendency**: 12 列隐式网格；单一大色块或一条通栏细线作为分区；数据页让图或表占 60% 以上面积
- **Cross-page continuity**: 左上角固定页眉标签（章节名 + 页码），右下角固定来源行；数字用等宽字体保持一致
- **Spacing posture**: 整体偏 open，P02/P07/P10 允许 dense
- **Spacing anchors**: 页边 64、块间距 32、栏间距 24、圆角 0、正文行高 1.5

## VI. Icon Usage Specification

- **Primary bundled library**: none

| Icon Path | Suitable Scenarios |
| --- | --- |

## VII. Visualization Reference List

| Page | Family | Template | Usage |
| --- | --- | --- | --- |
| P10 | table | metric_table | 并列六种校准策略的 5-shot 精度与 ECE |

## VIII. Image Resource List

| Filename | Dimensions | Ratio | Purpose | Type | Image pattern | Crop Policy | Acquire Via | Status | Reference | text_policy | page_role |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| images/F5_curves.png | 2789×959 | 2.91 | 证明主干在预算内已进入平台期 | 实验图表 | 通栏横向置于协议表下方，占页宽 92% | no-crop | user | Existing | 训练损失与验证集探针双面板 | none | local |
| images/F1_main.png | 2189×1172 | 1.87 | 主结果五种方法的精度对比 | 实验图表 | 左侧占 58% 宽度，右侧留结论文字位 | no-crop | user | Existing | 带 95% 置信区间的柱状图 | none | local |
| images/F2_ablation.png | 2309×1140 | 2.03 | 逐模块累加的增益来源 | 实验图表 | 通栏主体，标题下直接入场 | no-crop | user | Existing | 折线式消融阶梯 | none | local |
| images/F3_tsne.png | 2670×2393 | 1.12 | 校准前后 support/query 分布对照 | 实验图表 | 左侧近方形面板占 46%，右侧三指标文字 | no-crop | user | Existing | 2×2 t-SNE 拼图 | none | local |
| images/F6_edge.png | 1713×1079 | 1.59 | 延迟-精度-体积折衷 | 实验图表 | 右侧 55% 面板，左侧放三行数字 | no-crop | user | Existing | 散点帕累托图 | none | local |

## IX. Content Outline

### Part 1: 问题

#### Slide 01 - 封面

- **Audience move**: 从"又一个小样本报告"的预期 → 被一个具体数字对（47.20% → 49.25%）抓住，并看到"边界"二字
- **Relationships**: 主标题、副标题、数据对、来源行构成四层纵向顺序；数据对与标题为对比关系（数字先于文字）
- **Composition**: 左侧 2/3 放大字数据对，右侧窄栏竖排标题；底部一条通栏细线与来源行
- **Title**: 47.20% → 49.25%
- **Core message**: 小样本校准能拿到 2 个点，但它有明确的失效边界
- **Content**: · 主标题：小样本校准的增益与它的边界 · 副标题：CNN 特征漂移的三条假设与实验判定 · 数据对：47.20% → 49.25%（5-way 5-shot，mini-ImageNet） · 来源：人工智能汇报4 · 2026-11
- **Motion suggestion**: 数据对中 49.25% 由上一页的 47.20% 位置生长而来（morph 候选）

#### Slide 02 - 三个数字

- **Audience move**: 从"想知道结论" → 记住三个数字，并理解全文是围绕它们展开
- **Relationships**: 三个数字并列（对照关系：正、负、零），各自带一行解释与一个语义色
- **Composition**: 三等分横向，每列上数字下解释；数字用等宽字体，语义色只用于数字
- **Title**: 三个数字说完全文
- **Core message**: +2.05 有效、−7.35 失效、0.03 无损，分别对应主结果、协方差白化、INT8 量化
- **Content**: · +2.05 pt：完整方案相对 ProtoNet 的 5-shot 增益（p<0.001） · −7.35 pt：逐类协方差白化相对基线的下降 · 0.03 pt：INT8 静态量化相对 FP32 的精度损失
- **Motion suggestion**: 三个数字依次入场，顺序即重要性

#### Slide 03 - 为什么小样本会崩

- **Audience move**: 从"小样本就是样本少" → 认识到崩的是特征统计量，不是参数数量
- **Relationships**: 左（标注成本事实）与右（特征漂移机制）为并列对照；右侧三段为因果链
- **Composition**: 60/40 左右分栏，左栏大字陈述成本，右栏三段短句
- **Title**: 崩的不是参数，是特征统计量
- **Core message**: 每类 5 张标注时，support 的均值方差与训练集统计量不一致，分类边界在测试时整体偏移
- **Content**: · 左：医疗影像/工业缺陷/小众物种，每类可获标注常为个位数 · 右：训练集 BN 统计量 ≠ episode 内 support 统计量 · 右：类内方差各向异性，欧氏原型被大方差方向主导 · 右：query 的协方差与 support 不一致，原型系统性偏移
- **Motion suggestion**: 三段因果链按顺序入场

#### Slide 04 - 三条可检验假设

- **Audience move**: 从"机制听起来合理" → 看到每条假设都配了可证伪的预测，知道后面会被逐条判定
- **Relationships**: H1/H2/H3 三栏并列，每栏内"假设 → 预测"为顺序关系；三栏与后续页为对应关系
- **Composition**: 三等分列，列头用大号 H1/H2/H3，下接一句假设与一句预测
- **Title**: 三条假设，各自带一个可证伪的预测
- **Core message**: 把"漂移"拆成可测量的三条机制，才能在实验里判定对错
- **Content**: · H1 统计量失配 → 仅做 support 标准化就应拿到大部分增益 · H2 类内方差各向异性 → 协方差白化应带来增益 · H3 support-query 二阶漂移 → 转导式原型更新的增益应在 1-shot 更明显

### Part 2: 方法

#### Slide 05 - FCPN 结构

- **Audience move**: 从"三个名词" → 看清三件套在数据流上的位置与各自作用
- **Relationships**: support→FMC→affine→原型→分类为顺序主链；query 由下方并行进入 PAU 与 CORAL；损失由链条末段分出
- **Composition**: 横向主链贯穿页面中部，query 从下方汇入，损失在右侧收口
- **Title**: 先校准均值方差，再让原型跟着 query 走
- **Core message**: FMC 治一阶统计量，仿射头用 CORAL 对齐二阶统计，PAU 在测试期修正原型
- **Content**: · 主链：support → FMC（逐维标准化）→ 学习仿射（640 参数）→ 类均值原型 → 余弦分类 · 支路：query 参与 PAU 的软分配与 CORAL 对齐 · 损失：L = CE + λ1·CORAL + λ2·类内紧致
- **Motion suggestion**: 主链按数据流顺序推进，支路随后汇入

#### Slide 06 - 实验设置

- **Audience move**: 从"结果可信吗" → 确认协议、规模与算力都是可复核的
- **Relationships**: 协议表在上、训练曲线在下，为"设定 → 证据"顺序；表内为记录关系
- **Composition**: 上部协议表占 55% 高度，下部 F5 图通栏
- **Title**: 全部实验在 CPU 上 70 分钟跑完
- **Core message**: 1,800 episodes、2,000 测试 episode、固定 manifest，纯 CPU 可复现
- **Content**: · 数据：mini-ImageNet 100 类×600 张，84×84，64/16/20 划分 · 训练：5-way 5-shot 10-query，1,800 episodes · 测试：1-shot 与 5-shot 各 2,000 episodes（固定 manifest） · 加速：bf16 + channels_last + 特征缓存，E0 实测 0.771 s/步 · 图：主干损失与验证集探针
- **Visualization**: 记录式协议表（4 行 × 2 列），`protocol-table=no`
- **Images**: F5 曲线通栏置于表下

### Part 3: 结果

#### Slide 07 - 主结果

- **Audience move**: 从"到底涨了多少" → 看到 +2.05 pt 与置信区间，确认差异不是噪声
- **Relationships**: 左图为五方法对比，右侧三行文字为"结论 → 数字 → 显著性"顺序
- **Composition**: 左 58% 放 F1，右 42% 放结论与三个数字
- **Title**: 完整方案把 5-shot 从 47.20% 抬到 49.25%
- **Core message**: 相对 ProtoNet 提升 2.05 个百分点，配对 bootstrap p<0.001
- **Content**: · 结论句：增益稳定但不大 · 数字：49.25% ± 0.39（95% CI） · 数字：+2.05 pt，p<0.001 · 图：五方法柱状图与误差棒
- **Images**: F1 主图置左

#### Slide 08 - 普通 ResNet 的反例

- **Audience move**: 从"元学习更强" → 接受"好的嵌入 + 简单分类器"常常不输，修正对小样本方法的直觉
- **Relationships**: 两个大数字强对比（48.43 vs 47.20），下方一句解释为因果
- **Composition**: 居中对角两个巨号数字，中间一条细线；底部一行解释
- **Title**: 没做元学习的普通 ResNet，反而高 1.23 个点
- **Core message**: B0 48.43% > ProtoNet 47.20%，嵌入质量比训练范式更关键
- **Content**: · 左：B0 普通 ResNet + 最近原型 48.43% · 右：B1 ProtoNet（episodic）47.20% · 下：ridge 探针 44.88% 说明闭式解在 5-shot 会过拟合 · 下：MAML 39.46% 受主干容量限制，仅作范式参照

#### Slide 09 - 消融

- **Audience move**: 从"增益从哪来" → 看到是学习仿射与 PAU，不是白化
- **Relationships**: 折线阶梯表达"逐模块累加"的顺序与增减；两个负值点需要语义色标注
- **Composition**: F2 通栏占上部 62%，下部一行结论 + 三个关键点
- **Title**: 增益来自学习仿射与 PAU，不来自白化
- **Core message**: support-BN 只 +0.06，PAU 让 1-shot +1.48，完整方案 +2.05
- **Content**: · 图：ProtoNet → +BN → +对角白化 → +合并协方差 → +学习仿射 → +PAU → FCPN · 关键：support-BN 仅 +0.06（p=0.46，不显著） · 关键：合并协方差 −1.49，完整方案仍是最高
- **Images**: F2 消融图通栏

#### Slide 10 - 协方差白化为何失效

- **Audience move**: 从"为什么不用更强的统计量" → 理解 K=5 下 320 维协方差不可估，白化放大噪声
- **Relationships**: 表格为六种策略的并列比较；下方 ρ 扫描为单调关系（ρ 增大 → 精度回升）
- **Composition**: 上部原生表格占 58%，下部一行 ρ 扫描结论与条形提示
- **Title**: 协方差白化在 K=5 下必然失效
- **Core message**: 秩 4 的协方差估不了 320 维，ρ 从 0.3 到 1.0 精度单调回升，最好的白化是不白化
- **Content**: · 表：none 47.20 / support_bn 47.26 / diag 47.54 / pooled_cov ρ0.5 45.67 / per_class 39.85 / ours 49.25（附 ECE 列） · 下方：ρ 0.3→1.0 精度 43.45%→46.21%（val） · 下方：逐类协方差 −7.35 是预测中的反例
- **Visualization**: `calib-strategy=yes`（六行指标表）
- **Native-ready**: calib-strategy=yes

#### Slide 11 - 漂移诊断

- **Audience move**: 从"校准应该让分布更近" → 接受校准没让分布更近，却让原型偏移降了 26%
- **Relationships**: 左图为定性对照（原始 vs 校准后），右栏三个指标为定量证据；两者为"现象 → 量化"关系
- **Composition**: 左 46% 近方形 t-SNE，右 54% 三行指标
- **Title**: 校准没让分布更近，却让原型偏移降了 26%
- **Core message**: CORAL 距离反升（0.0234→0.0667），PAU 把原型偏移从 0.3773 压到 0.2793
- **Content**: · 图：2×2 t-SNE，support/query，原始 vs 校准后 · 指标：CORAL 0.0234 → 0.0667（升） · 指标：Fisher 0.341 → 0.301（略降） · 指标：原型偏移 0.3773 → 0.2793（−26%） · 解释：校准重塑类内结构，PAU 直接对准原型偏移
- **Images**: F3 t-SNE 置左

#### Slide 12 - 端侧

- **Audience move**: 从"模型能不能上端" → 看到静态量化 2.6 倍加速、精度几乎不动，且动态量化是坑
- **Relationships**: 右图为折衷关系（延迟 × 精度），左栏三行数字为并列指标
- **Composition**: 左 45% 三行指标，右 55% F6 图
- **Title**: 静态 INT8 快 2.6 倍，精度只掉 0.03 个点
- **Core message**: 9.18 ms → 3.55 ms，8.20 MB → 2.14 MB，45.06% → 45.03%
- **Content**: · 延迟：9.18 ms → 3.55 ms（p50，单线程） · 体积：8.20 MB → 2.14 MB · 精度：45.06% → 45.03%（Δ 0.03 pt） · 反例：动态量化 210.87 ms，慢 23 倍 · 声明：x86 CPU 模拟，非真机
- **Images**: F6 帕累托图置右

### Part 4: 结论

#### Slide 13 - 三条工程建议

- **Audience move**: 从"这是一次实验" → 带走三条可直接用在项目里的判断
- **Relationships**: 三条建议为并列；每条含"做什么 → 为什么"的顺序
- **Composition**: 左侧竖排序号 01/02/03，右侧三条建议；底部一行局限声明
- **Title**: 三条能直接用的工程建议
- **Core message**: 先训好嵌入；测试期只做低阶校准与原型更新；端侧用静态 QDQ
- **Content**: · 01 先把嵌入训好，再考虑复杂元学习 · 02 测试期只做均值方差校准与原型更新，不要估协方差 · 03 端侧优先静态 QDQ，避免动态量化的反量化开销 · 底：局限——单种子、模拟端侧、单数据集

## X. Speaker Notes Requirements

- **Generation**: enabled
- **Filename**: match each SVG filename under `notes/`
- **Content**: 每页一段口语化讲稿，先结论后支撑；数字与页面对应，不新增页面外事实；总时长按 6–8 分钟控制
- **Total duration**: 6–8 分钟
- **Notes style**: conversational
- **Presentation purpose**: 课堂现场汇报，让评审在 8 分钟内抓住三条假设的判定与两条工程结论
