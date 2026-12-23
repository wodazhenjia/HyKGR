'use strict';
/**
 * build-pptx.js —— 生成课堂汇报 PPT（零依赖，直接构造 OOXML 并打包）
 * 用法： node tools/build-pptx.js
 * 说明：16:9 版面，含图表插图与每页演讲者备注（备注用于录制 3 分钟讲解视频）。
 */
const fs = require('fs');
const path = require('path');
const { zipSync } = require(path.join(__dirname, '..', 'src', 'core', 'zip.js'));
const E = require('../results/eval.json');

const ROOT = path.join(__dirname, '..');
const CHART = path.join(ROOT, 'results', 'charts');
const OUT = path.join(ROOT, '..', '2026秋人工智能课堂汇报PPT-变电设备缺陷诊断知识图谱.pptx');

const EMU_W = 12192000, EMU_H = 6858000;
const IN = 914400;
const FONT = '微软雅黑';
const esc = (s) => String(s === undefined || s === null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

/* --------------------------- 形状构造 --------------------------- */
function rect(id, x, y, w, h, fill, { line = null, radius = null } = {}) {
  x = Math.round(x); y = Math.round(y); w = Math.round(w); h = Math.round(h);
  const geom = radius ? `<a:prstGeom prst="roundRect"><a:avLst><a:gd name="adj" fmla="val ${radius}"/></a:avLst></a:prstGeom>` : '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>';
  return `<p:sp><p:nvSpPr><p:cNvPr id="${id}" name="Shape${id}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="${x}" y="${y}"/><a:ext cx="${w}" cy="${h}"/></a:xfrm>${geom}<a:solidFill><a:srgbClr val="${fill}"/></a:solidFill>${line ? `<a:ln w="${line.w}"><a:solidFill><a:srgbClr val="${line.c}"/></a:solidFill></a:ln>` : '<a:ln><a:noFill/></a:ln>'}</p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody></p:sp>`;
}

/** 文本框 */
function textbox(id, x, y, w, h, paras, {
  size = 18, color = '1F3864', bold = false, align = 'l', anchor = 't', spaceAfter = 8, lineSpacing = 120 } = {}) {
  x = Math.round(x); y = Math.round(y); w = Math.round(w); h = Math.round(h);
  const body = paras.map((p, i) => {
    const isObj = typeof p === 'object';
    const t = isObj ? p.t : p;
    const sz = isObj && p.size ? p.size : size;
    const cl = isObj && p.color ? p.color : color;
    const bd = isObj && p.bold !== undefined ? p.bold : bold;
    const ind = isObj && p.indent ? ` marL="${p.indent}" indent="-${p.indent}"` : '';
    const bl = isObj && p.bullet === false ? '' : (isObj && p.align && p.align !== 'l' ? '' : '<a:buChar char="•"/>');
    return `<a:p><a:pPr algn="${isObj && p.align ? p.align : align}"${ind}>${bl}<a:lnSpc><a:spcPct val="${isObj && p.lineSpacing ? p.lineSpacing : lineSpacing}"/></a:lnSpc><a:spcAft><a:spcPts val="${isObj && p.spaceAfter !== undefined ? p.spaceAfter : spaceAfter}"/></a:spcAft></a:pPr><a:r><a:rPr lang="zh-CN" sz="${sz * 100}" b="${bd ? 1 : 0}" dirty="0"><a:solidFill><a:srgbClr val="${cl}"/></a:solidFill><a:latin typeface="${FONT}"/><a:ea typeface="${FONT}"/></a:rPr><a:t>${esc(t)}</a:t></a:r></a:p>`;
  }).join('');
  return `<p:sp><p:nvSpPr><p:cNvPr id="${id}" name="Text${id}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="${x}" y="${y}"/><a:ext cx="${w}" cy="${h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr><p:txBody><a:bodyPr wrap="square" lIns="0" rIns="0" tIns="0" bIns="0" anchor="${anchor}"><a:normAutofit/></a:bodyPr><a:lstStyle/>${body}</p:txBody></p:sp>`;
}

/** 图片 */
function picture(id, relId, x, y, w, h, name) {
  x = Math.round(x); y = Math.round(y); w = Math.round(w); h = Math.round(h);
  return `<p:pic><p:nvPicPr><p:cNvPr id="${id}" name="${esc(name)}"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="${relId}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr><a:xfrm><a:off x="${x}" y="${y}"/><a:ext cx="${w}" cy="${h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>`;
}

/* --------------------------- 幻灯片内容 --------------------------- */
const SLIDES = [
  {
    layout: 'cover',
    title: '基于知识图谱的变电设备缺陷诊断推理系统',
    sub: '知识表示 · 知识增强 · 多跳推理',
    meta: ['《人工智能》课堂报告一', '选题方向：知识表示与知识推理', '2026 年秋季学期'],
    notes: '各位老师同学好，我汇报的题目是《基于知识图谱的变电设备缺陷诊断推理系统》。本次实践围绕知识表示、知识增强与推理三个环节，以变电站设备缺陷诊断为场景，完成了一个可运行的系统。汇报分为选题背景、知识表示方案、系统实现、测试结果与总结五部分。',
  },
  {
    title: '一、选题背景与目标',
    bullets: [
      { t: '痛点一：判据知识分散。变压器的油色谱三比值、断路器 SF6 气压、隔离开关红外测温等判据分布在多项行业标准与老师傅经验中，新人上手慢。', size: 15 },
      { t: '痛点二：结论冲突。同一设备常同时命中多条判据，人工难以判断哪条更严重。', size: 15 },
      { t: '痛点三：不可追溯。人工结论无法说明"为什么这样定级"，出了问题无法复核。', size: 15 },
      { t: '目标：把设备、部件、征兆、缺陷、原因、处置措施沉淀为可复用知识库；实现可追溯的自动推理；并用标注用例量化评价。', size: 15, bold: true, color: 'C00000' },
    ],
    notes: '先说背景。变电站设备缺陷诊断高度依赖专家经验，存在三个痛点：判据知识分散、多判据结论冲突、结论不可追溯。所以本项目有三个目标：一是把知识沉淀成可复用的知识库，二是实现可追溯的自动推理，三是用标注用例量化评价效果。',
  },
  {
    title: '二、三种知识表示方法（核心任务一）',
    table: {
      widths: [2.1, 3.4, 3.4, 3.4],
      rows: [
        ['对比维度', '属性图（Property Graph）', 'RDF 三元组 / 本体（OWL）', '产生式规则（Production Rule）'],
        ['知识单元', '节点＋有向标注边＋键值属性', '(主语, 谓语, 宾语) 三元组集合', 'IF 条件 THEN 动作'],
        ['形式化基础', '图论（有向标注图）', '一阶逻辑片段；OWL 对应描述逻辑', '霍恩子句＋演绎推理'],
        ['推理方式', '路径遍历、BFS、最短路', '公理物化、本体分类（TBox/ABox）', '前向链 / 后向链，可解释'],
        ['优点', '工程落地成熟、查询快、属性直观', '标准统一、可交换共享（W3C）', '结论可追溯、便于专家维护'],
        ['缺点', '缺形式语义、互操作弱', '大规模推理代价高、OWL DL 复杂', '规则膨胀、冲突消解需人工设计'],
        ['适用场景', '台账、拓扑、缺陷路径查询', '跨专业本体共享与标准化', '诊断决策、告警关联、处置建议'],
        ['本系统用法', '主存储：181 实体 / 233 关系', '等价视图：981 三元组 + 14 条公理', '18 条规则，4 轮推理新增 71 条事实'],
      ],
    },
    notes: '第二部分是知识表示。本系统同时用了三种主流方法：属性图做主存储，节点带类型和属性、边带关系名，与 Neo4j 模型一致；RDF 三元组加本体公理做标准化视图和一致性校验，用 subClassOf、domain、range 这类公理做蕴含推理；产生式规则表达诊断经验和因果链条。三者不是替代关系而是互补：属性图胜在表达和查询效率，RDF 胜在形式语义，规则胜在过程性知识和可解释性。',
  },
  {
    title: '三、知识图谱结构：本体层 + 实例层 + 规则层',
    image: 'fig1',
    notes: '这是知识图谱的整体结构，分三层。最上面是本体层，定义设备类型、部件、缺陷、原因、措施等类以及它们之间的关系公理；中间是实例层，本次构建了 4 台在运设备及其部件和监测项，包括 2 号主变、101 断路器、102 隔离开关和 110kV GIS 间隔；最下面是规则层，18 条产生式规则分 G1 到 G4 四组，前向链推理会把结论写回知识图。',
  },
  {
    title: '四、系统架构（Node.js 零依赖实现）',
    image: 'fig9',
    notes: '系统用 JavaScript 在 Node.js 上实现，不依赖任何第三方库，包括不用图数据库和推理引擎，所有核心模块自研，这样可以把知识表示和推理的内部机制完整展示出来。分五层：知识层放领域知识和规则集，核心层是属性图、RDF 三元组、推理机和查询引擎，应用层负责诊断汇总和推演，服务层是 14 个 REST 接口，展示层是 Web 可视化界面。',
  },
  {
    title: '五、推理机：前向链 + 冲突消解 + 可追溯',
    image: 'fig3',
    notes: '这是推理机的工作流程。知识图作为工作内存，每轮把全部规则与当前图做匹配，得到冲突集也叫议程，然后按"条件数即特异性优先、其次优先级、最后规则编号"的顺序做冲突消解并执行动作，动作可以断言新关系、设置新属性或输出结论，迭代到议程为空为止。本次全库推理用了 4 轮，触发 53 条规则，新增 71 条事实，耗时约 8 毫秒。每条触发都记录规则号、变量绑定和结论文本，所以结论天然可追溯。',
  },
  {
    title: '六、知识驱动查表：DGA 三比值法推理链',
    image: 'fig2',
    notes: '以油中溶解气体三比值法为例说明"知识驱动"的含义。判据知识，包括三个比值项的区间划分与编码、各种编码组合对应的故障类型和缺陷等级、以及含气量注意值条件，全部以实体和关系的形式存进知识图。规则只做一件事：计算三个比值，然后依次查询区间编码、查询编码表条目、校验含气量条件，最后把结论写回图中。如果标准修订了编码表，只需改知识库数据，规则不用动，这就是知识表示与业务逻辑解耦的价值。',
  },
  {
    title: '七、领域知识库与规则库',
    bullets: [
      { t: `知识规模：实体 ${E.knowledge.nodes} 个（${E.knowledge.entityTypes} 类）、关系 ${E.knowledge.edges} 条（${E.knowledge.relationTypes} 类）、RDF 三元组 ${E.knowledge.rdfTriples} 条`, size: 16 },
      { t: `规则库：${E.knowledge.rules} 条产生式规则 —— G1 征兆→缺陷 11 条、G2 缺陷→原因→措施 2 条、G3 定级与校验 2 条、G4 模型自检 3 条`, size: 16 },
      { t: '知识来源：Q/GDW 1906-2013《输变电一次设备缺陷分类标准》的设备分层与缺陷分级；DL/T 722-2014 三比值法判据（注：GB/T 7252-2001 已废止）；Q/GDW 1168-2013 试验规程', size: 16 },
      { t: '工程细节：同一设备被多条规则判出不同缺陷时，用"撤回旧结论 + 写入新结论"的图修订操作保证结论唯一', size: 16 },
      { t: '自检机制：14 条定义域/值域公理对 173 条受约束关系做一致性校验，本次未发现冲突', size: 16 },
    ],
    notes: '简单交代知识库规模：181 个实体、233 条关系、18 条规则。知识来源方面，设备分层和缺陷分级参照 Q/GDW 1906 标准，三比值判据参照现行的 DL/T 722-2014，这里特别说明 GB/T 7252-2001 已经废止。工程上还做了两件事：一是用"撤回旧结论再写新结论"的图修订操作保证同一设备的三比值结论唯一；二是用 14 条定义域和值域公理做本体一致性自检。',
  },
  {
    title: '八、系统运行演示（现场 Demo）',
    bullets: [
      { t: '① 知识图谱可视化：SVG 力导向布局，点击节点查看属性与邻居，支持 1~3 跳局部展开', size: 15 },
      { t: '② 推理过程时间线：逐轮展示每条规则的变量绑定、断言事实与结论文本', size: 15 },
      { t: '③ DGA 三比值计算器：输入五种气体含量，实时给出编码、故障类型与缺陷等级', size: 15 },
      { t: '④ 路径查询：设备 → 缺陷 → 原因 → 处置措施 的多跳查询与类 Cypher 语句解释执行', size: 15 },
      { t: '⑤ What-if 推演：临时改变一个监测值重新推理，观察结论变化后自动回滚', size: 15 },
      { t: '运行方式：node src/server.js → http://127.0.0.1:3100（零依赖，本地运行）', size: 15, bold: true, color: 'C00000' },
    ],
    notes: '系统提供五个交互功能：知识图谱可视化、推理过程时间线、DGA 三比值计算器、多跳路径查询和 What-if 推演。启动只需一条命令，访问本地 3100 端口即可。下面请看系统运行录像。',
  },
  {
    title: '九、测试结果：准确率与性能',
    image: 'fig4',
    notes: '测试结果。测试环境是 AMD Ryzen 7 8845H、16 核、内存 27.75GB、Node.js 24，全部在 CPU 上完成。指标包括四类：缺陷诊断 10 条标注用例准确率 100%，DGA 三比值 5 条用例编码准确率 100%、结论准确率 100%，本体一致性校验 14 条公理全部通过。需要说明的是，这些用例覆盖范围有限，准确率只在这 15 条用例上有效，不能外推为工程精度。',
  },
  {
    title: '十、测试结果：知识增强与耗时',
    image: 'fig5',
    notes: '耗时对比用对数刻度展示。图查询都是亚毫秒级的：一跳邻接查询约 0.003 毫秒，三跳路径查询约 0.005 毫秒，变量化模式查询约 0.03 毫秒；全库规则推理约 8 毫秒，RDF 三元组转换加公理物化约 6 毫秒。瓶颈在推理，因为当前实现每轮重新匹配全部规则，属于朴素的 O(规则数×图规模) 做法。',
  },
  {
    title: '十一、知识增强效果',
    image: 'fig6',
    notes: '这张图展示知识增强的效果。推理前知识图有 233 条关系，推理后增长到 277 条，增幅约 19%。新增的 71 条事实里，最有价值的是把原本需要三跳才能查到的"设备到处置措施"链路物化成一条直接关系，后续查询只需一跳。这就是把推理结果写回知识图带来的收益。',
  },
  {
    title: '十二、现存局限',
    bullets: [
      { t: '知识规模小：仅 4 台设备、18 条规则，未覆盖绕组变形、GIS 局放定位等复杂场景，准确率不可外推', size: 16 },
      { t: '不确定性表达弱：只有"命中/不命中"两态，没有置信度，多缺陷并存时只能按严重度排序', size: 16 },
      { t: '推理效率受限：每轮重新匹配全部规则，规则扩到数百条需引入 Rete 类增量匹配算法', size: 16 },
      { t: '知识来源不一致（本次最大发现）：三比值编码表在不同资料中记法不同，CH₄/H₂ 行的编码顺序存在互相矛盾的转述；仅"1 0 2＝高能放电""0 2 0＝低温过热"等少数条目被两个来源共同印证', size: 16, bold: true, color: 'C00000' },
      { t: '依赖结构化输入：监测值目前手工录入，尚未对接在线监测装置或从缺陷文本自动抽取', size: 16 },
    ],
    notes: '必须客观说明局限。第一，知识规模小，准确率不能外推。第二，只有命中与不命中两种状态，缺少置信度。第三，推理效率会随规则数增长而下降。第四点也是本次实践最重要的发现：三比值编码表在不同资料里的记法并不一致，特别是 CH4/H2 这一行的编码顺序存在互相矛盾的转述，同一组气体数据在不同资料下会得到不同的编码组合，两个来源共同印证的只有少数条目。这说明知识来源的一致性和可追溯性，是知识表示与推理系统落地时必须优先解决的前提——推理机的正确性依赖于知识的正确性。第五，数据还没有和真实系统对接。',
  },
  {
    title: '十三、改进方向与总结',
    layout: 'two',
    left: {
      title: '改进方向',
      items: [
        '以 DL/T 722 附录原表为准重建编码表，并给知识增加"来源与版本"元数据（provenance）',
        '引入确定性因子或贝叶斯网络，为缺陷结论附加置信度',
        '对接在线监测与缺陷文本抽取，实现知识自动扩充',
        '引入 Rete 增量匹配与知识图谱嵌入补全，形成"规则＋表示学习"混合推理',
      ],
    },
    right: {
      title: '收获与不足',
      items: [
        '理解了三种知识表示的差别：属性图重表达、RDF 重语义、规则重过程，混合使用更务实',
        '掌握了前向链推理机的模式匹配、冲突消解与可追溯日志机制',
        '体会到知识可靠性是推理系统的生命线',
        '不足：知识规模、不确定性推理与真实数据接入仍需完善',
      ],
    },
    notes: '最后说改进方向和收获。改进有四个方向：一是以标准附录原表重建编码表并给知识增加来源版本元数据；二是引入置信度做不确定性推理；三是对接在线监测和缺陷文本抽取，自动扩充知识；四是引入增量匹配算法和知识图谱嵌入做混合推理。收获方面，最大的体会是理解了三种知识表示方法的互补关系——属性图重表达、RDF 重语义、规则重过程，混合使用更务实；同时也真切体会到知识来源的可靠性是推理系统的生命线。不足之处也很清楚，后续会继续完善。汇报到此结束，谢谢大家。',
  },
  {
    title: '参考文献',
    layout: 'refs',
    refs: [
      '国家电网公司. 输变电一次设备缺陷分类标准: Q/GDW 1906—2013[S]. 2013.',
      '国家能源局. 变压器油中溶解气体分析和判断导则: DL/T 722—2014[S]. 中国电力出版社, 2014.',
      'Pan S, et al. Unifying large language models and knowledge graphs: a roadmap[J]. IEEE TKDE, 2024, 36(7): 3580-3599.',
      'Wang X, Han H, Gao B. Enhancing power transformer fault diagnosis through dynamic knowledge graph reasoning[J]. IEEE TIM, 2025, 74: 1-9.',
      '郭榕, 等. 电网故障处置知识图谱构建研究与应用[J]. 电网技术, 2021, 45(6): 2092-2100.',
      '张博文, 等. 变压器故障知识图谱构建关键技术研究及应用[J]. 电力信息与通信技术, 2022, 20(10): 44-53.',
      '陈鹏, 等. 基于知识图谱的电力设备缺陷问答系统研究[J]. 广西师范大学学报(自然科学版), 2024, 42(6): 149-163.',
      'Forgy C L. Rete: a fast algorithm for the many pattern/many object pattern match problem[J]. Artificial Intelligence, 1982, 19(1): 17-37.',
      'World Wide Web Consortium. RDF 1.1 concepts and abstract syntax[EB/OL]. 2014. https://www.w3.org/TR/rdf11-concepts/',
      'Apache Software Foundation. Apache Jena inference support[EB/OL]. https://jena.apache.org/documentation/inference/',
    ],
    notes: '这是主要参考文献，包括两项行业标准、知识图谱推理与知识增强的代表性论文，以及 W3C 规范和 Apache Jena、Neo4j 的官方文档。',
  },
];

/* --------------------------- 生成 PPTX --------------------------- */
function buildSlide(s, idx, media) {
  const shapes = [];
  let id = 10;
  const M = Math.round(0.62 * IN);

  // 顶栏
  shapes.push(rect(id++, 0, 0, EMU_W, Math.round(0.12 * IN), '2B5C94'));
  if (s.layout !== 'cover') shapes.push(rect(id++, 0, 0, Math.round(0.09 * IN), EMU_H, '2B5C94'));

  if (s.layout === 'cover') {
    shapes.push(rect(id++, 0, Math.round(1.5 * IN), EMU_W, Math.round(3.1 * IN), 'F2F7FE'));
    shapes.push(rect(id++, 0, Math.round(1.5 * IN), EMU_W, Math.round(0.06 * IN), '4A7EBB'));
    shapes.push(textbox(id++, M, Math.round(1.85 * IN), EMU_W - 2 * M, Math.round(1.1 * IN), [s.title], { size: 34, bold: true, color: '12365E', align: 'ctr', spaceAfter: 0 }));
    shapes.push(textbox(id++, M, Math.round(3.0 * IN), EMU_W - 2 * M, Math.round(0.5 * IN), [s.sub], { size: 19, color: '4A7EBB', align: 'ctr', bullet: false }));
    shapes.push(textbox(id++, M, Math.round(3.7 * IN), EMU_W - 2 * M, Math.round(0.9 * IN), s.meta, { size: 15, color: '5B6B82', align: 'ctr', bullet: false, spaceAfter: 4 }));
  } else {
    // 标题条
    shapes.push(rect(id++, 0, Math.round(0.10 * IN), EMU_W, Math.round(0.86 * IN), 'EAF2FF'));
    shapes.push(textbox(id++, M, Math.round(0.28 * IN), EMU_W - 2 * M, Math.round(0.62 * IN), [{ t: s.title, bullet: false }], { size: 23, bold: true, color: '12365E', spaceAfter: 0 }));

    if (s.image) {
      const dims = { fig1: [1000, 520], fig2: [1020, 300], fig3: [1000, 420], fig4: [880, 400], fig5: [920, 380], fig6: [880, 360], fig7: [1040, 430], fig8: [1000, 400], fig9: [1000, 400] }[s.image];
      const maxW = EMU_W - 2 * M, maxH = Math.round(EMU_H - 1.12 * IN - 0.28 * IN);
      const scale = Math.min(maxW / (dims[0] * 9525), maxH / (dims[1] * 9525));
      const w = Math.round(dims[0] * 9525 * scale), h = Math.round(dims[1] * 9525 * scale);
      const x = Math.round((EMU_W - w) / 2), y = Math.round(1.12 * IN + (maxH - h) / 2);
      const relId = `rId${100 + media.length}`;
      media.push({ file: s.image + '.png', relId, name: s.image + '.png', slide: idx });
      shapes.push(picture(id++, relId, x, y, w, h, s.image + '.png'));
    } else if (s.table) {
      const totalW = EMU_W - 2 * M;
      const sum = s.table.widths.reduce((a, b) => a + b, 0);
      const cols = s.table.widths.map((w) => Math.round((w / sum) * totalW));
      const rowH = 0.52 * IN;
      let y = Math.round(1.15 * IN);
      s.table.rows.forEach((r, ri) => {
        let x = Math.round(M);
        const head = ri === 0;
        const rh = Math.round(0.46 * IN);
        r.forEach((c, ci) => {
          shapes.push(rect(id++, x, y, cols[ci], rh, head ? '2B5C94' : (ri % 2 ? 'F7FAFD' : 'EEF4FA'), { line: { w: 9525, c: 'CFDCEB' } }));
          shapes.push(textbox(id++, Math.round(x + 0.06 * IN), Math.round(y + 0.05 * IN), Math.round(cols[ci] - 0.12 * IN), Math.round(rh - 0.1 * IN),
            [{ t: c, size: head ? 11 : 10, bold: head, color: head ? 'FFFFFF' : (ci === 0 ? '2B5C94' : '33455C'), bullet: false, spaceAfter: 0, lineSpacing: 100 }],
            { anchor: 'ctr' }));
          x += cols[ci];
        });
        y += rh;
      });
      shapes.push(textbox(id++, M, Math.round(EMU_H - 0.75 * IN), EMU_W - 2 * M, Math.round(0.4 * IN),
        [{ t: `数据来源：系统实际运行结果（实体 ${E.knowledge.nodes} / 关系 ${E.knowledge.edges} / 规则 ${E.knowledge.rules} / 三元组 ${E.knowledge.rdfTriples}）`, size: 10.5, color: '8798AD', bullet: false, spaceAfter: 0 }]));
    } else if (s.layout === 'two') {
      const colW = Math.round((EMU_W - 3 * M) / 2);
      [['left', M, 'EAF2FF', '2B5C94'], ['right', 2 * M + colW, 'F0F9F5', '1C7A63']].forEach(([key, x, fill, titleColor]) => {
        const col = s[key];
        shapes.push(rect(id++, Math.round(x), Math.round(1.15 * IN), colW, Math.round(EMU_H - 2.0 * IN), fill, { radius: 4000 }));
        shapes.push(textbox(id++, Math.round(x + 0.25 * IN), Math.round(1.35 * IN), Math.round(colW - 0.5 * IN), Math.round(0.5 * IN), [{ t: col.title, size: 20, bold: true, color: titleColor, bullet: false, spaceAfter: 0 }]));
        shapes.push(textbox(id++, Math.round(x + 0.25 * IN), Math.round(2.0 * IN), Math.round(colW - 0.5 * IN), Math.round(EMU_H - 3.1 * IN),
          col.items.map((t) => ({ t, size: 14, color: '33455C', spaceAfter: 10, lineSpacing: 115 }))));
      });
    } else if (s.layout === 'refs') {
      shapes.push(textbox(id++, M, Math.round(1.15 * IN), EMU_W - 2 * M, Math.round(EMU_H - 2.0 * IN),
        s.refs.map((t, i) => ({ t: `[${i + 1}] ${t}`, size: 12.5, color: '33455C', spaceAfter: 7, lineSpacing: 105, bullet: false }))));
    } else if (s.bullets) {
      shapes.push(textbox(id++, M, Math.round(1.2 * IN), EMU_W - 2 * M, Math.round(EMU_H - 2.0 * IN),
        s.bullets.map((b) => ({ ...b, color: b.color || '33455C', spaceAfter: 12, lineSpacing: 118 }))));
    }
  }

  // 页码
  if (s.layout !== 'cover') {
    shapes.push(textbox(id++, Math.round(EMU_W - 1.3 * IN), Math.round(EMU_H - 0.55 * IN), Math.round(0.8 * IN), Math.round(0.35 * IN),
      [{ t: String(idx), size: 11, color: '9FB3CD', bullet: false, align: 'r', spaceAfter: 0 }]));
  }

  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>${shapes.join('')}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>`;
}

/** 备注页（演讲者备注，用于录制讲解视频） */
function buildNotesSlide(text) {
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:notes xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr><p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes Placeholder"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="685800" y="4400550"/><a:ext cx="5486400" cy="3600450"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="zh-CN" dirty="0"/><a:t>${esc(text)}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>`;
}

function main() {
  const media = [];
  const slideFiles = [];
  SLIDES.forEach((s, i) => slideFiles.push({ name: `ppt/slides/slide${i + 1}.xml`, data: Buffer.from(buildSlide(s, i + 1, media), 'utf8') }));

  const mediaFiles = media.map((m) => ({ name: `ppt/media/${m.name}`, data: fs.readFileSync(path.join(CHART, m.file)) }));

  // 每页关系文件（含备注页关系）
  const slideRels = SLIDES.map((s, i) => {
    const my = media.filter((m) => m.slide === i + 1);
    const relXml = my.map((m) => `<Relationship Id="${m.relId}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/${m.name}"/>`).join('');
    const notesRel = s.notes ? `<Relationship Id="rId90" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide" Target="../notesSlides/notesSlide${i + 1}.xml"/>` : '';
    return {
      name: `ppt/slides/_rels/slide${i + 1}.xml.rels`,
      data: Buffer.from(`<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>${relXml}${notesRel}</Relationships>`, 'utf8'),
    };
  });

  // 备注页
  const notesFiles = [];
  const notesRels = [];
  SLIDES.forEach((s, i) => {
    if (!s.notes) return;
    notesFiles.push({ name: `ppt/notesSlides/notesSlide${i + 1}.xml`, data: Buffer.from(buildNotesSlide(s.notes), 'utf8') });
    notesRels.push({
      name: `ppt/notesSlides/_rels/notesSlide${i + 1}.xml.rels`,
      data: Buffer.from(`<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesMaster" Target="../notesMasters/notesMaster1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="../slides/slide${i + 1}.xml"/></Relationships>`, 'utf8'),
    });
  });

  const notesMaster = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:notesMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:notesStyle><a:lvl1pPr marL="0" indent="0"><a:defRPr sz="1200"/></a:lvl1pPr></p:notesStyle></p:notesMaster>`;

  const notesMasterRels = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/></Relationships>`;

  const sldIdLst = SLIDES.map((s, i) => `<p:sldId id="${256 + i}" r:id="rId${i + 2}"/>`).join('');
  const presentation = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" saveSubsetFonts="1"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>${sldIdLst}</p:sldIdLst><p:sldSz cx="${EMU_W}" cy="${EMU_H}"/><p:notesSz cx="${EMU_H}" cy="${EMU_W}"/></p:presentation>`;

  const presRels = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>${SLIDES.map((s, i) => `<Relationship Id="rId${i + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide${i + 1}.xml"/>`).join('')}</Relationships>`;

  const theme = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="KGTheme"><a:themeElements><a:clrScheme name="KG"><a:dk1><a:srgbClr val="12365E"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="2B5C94"/></a:dk2><a:lt2><a:srgbClr val="EAF2FF"/></a:lt2><a:accent1><a:srgbClr val="4A7EBB"/></a:accent1><a:accent2><a:srgbClr val="31A98A"/></a:accent2><a:accent3><a:srgbClr val="D97A8C"/></a:accent3><a:accent4><a:srgbClr val="D9A95C"/></a:accent4><a:accent5><a:srgbClr val="7AA54A"/></a:accent5><a:accent6><a:srgbClr val="8B9DC3"/></a:accent6><a:hlink><a:srgbClr val="0563C1"/></a:hlink><a:folHlink><a:srgbClr val="954F72"/></a:folHlink></a:clrScheme><a:fontScheme name="KGFont"><a:majorFont><a:latin typeface="微软雅黑"/><a:ea typeface="微软雅黑"/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="微软雅黑"/><a:ea typeface="微软雅黑"/><a:cs typeface=""/></a:minorFont></a:fontScheme><a:fmtScheme name="KGFmt"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst><a:lnStyleLst><a:ln w="6350"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="12700"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>`;

  const master = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>`;

  const masterRels = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/></Relationships>`;

  const layout = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1"><p:cSld name="空白"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>`;

  const layoutRels = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>`;

  const contentTypes = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/><Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/><Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/><Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/><Override PartName="/ppt/notesMasters/notesMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml"/>${SLIDES.map((s, i) => `<Override PartName="/ppt/slides/slide${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>`).join('')}${SLIDES.map((s, i) => (s.notes ? `<Override PartName="/ppt/notesSlides/notesSlide${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>` : '')).join('')}</Types>`;

  const rootRels = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/></Relationships>`;

  const files = [
    { name: '[Content_Types].xml', data: Buffer.from(contentTypes, 'utf8') },
    { name: '_rels/.rels', data: Buffer.from(rootRels, 'utf8') },
    { name: 'ppt/presentation.xml', data: Buffer.from(presentation, 'utf8') },
    { name: 'ppt/_rels/presentation.xml.rels', data: Buffer.from(presRels, 'utf8') },
    { name: 'ppt/slideMasters/slideMaster1.xml', data: Buffer.from(master, 'utf8') },
    { name: 'ppt/slideMasters/_rels/slideMaster1.xml.rels', data: Buffer.from(masterRels, 'utf8') },
    { name: 'ppt/slideLayouts/slideLayout1.xml', data: Buffer.from(layout, 'utf8') },
    { name: 'ppt/slideLayouts/_rels/slideLayout1.xml.rels', data: Buffer.from(layoutRels, 'utf8') },
    { name: 'ppt/theme/theme1.xml', data: Buffer.from(theme, 'utf8') },
    { name: 'ppt/notesMasters/notesMaster1.xml', data: Buffer.from(notesMaster, 'utf8') },
    { name: 'ppt/notesMasters/_rels/notesMaster1.xml.rels', data: Buffer.from(notesMasterRels, 'utf8') },
    ...slideFiles,
    ...slideRels,
    ...notesFiles,
    ...notesRels,
    ...mediaFiles,
  ];

  fs.writeFileSync(OUT, zipSync(files));
  console.log(`PPT 已生成：${OUT}`);
  console.log(`  页数 ${SLIDES.length}，插图 ${mediaFiles.length} 张，大小 ${(fs.statSync(OUT).size / 1024).toFixed(1)} KB`);
}

if (require.main === module) main();
