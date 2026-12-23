'use strict';
/**
 * make-charts.js —— 自动生成报告所需全部矢量图（SVG）与位图（PNG）
 * 运行： node tools/make-charts.js
 * 产物： code/results/charts/*.svg 与 *.png（PNG 由 Edge headless 渲染，用于插入 Word）
 */
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const { SVG, barChart, groupBarChart, flowChart } = require('./svg');

const ROOT = path.join(__dirname, '..');
const OUT = path.join(ROOT, 'results', 'charts');
if (!fs.existsSync(OUT)) fs.mkdirSync(OUT, { recursive: true });

const evalData = JSON.parse(fs.readFileSync(path.join(ROOT, 'results', 'eval.json'), 'utf8'));
const charts = {};

/* ============ 图 1：知识图谱总体结构（本体层 + 实例层） ============ */
function fig1() {
  const s = new SVG(1000, 520);
  s.defsArrow('a1');
  s.text(500, 30, '图 1  变电设备缺陷诊断知识图谱的结构（本体层 / 实例层 / 规则层）', { size: 16, anchor: 'middle', weight: '700', fill: '#12365e' });

  // 本体层
  s.rect(24, 52, 952, 112, { fill: '#f5f9ff', stroke: '#b9cde8', r: 10 });
  s.text(38, 74, '本体层（TBox）：类、关系公理', { size: 13, weight: '700', fill: '#2b5c94' });
  const concepts = ['变电设备', '电力变压器', '断路器', '隔离开关', 'GIS组合电器', '部件', '缺陷', '原因', '措施', '征兆', '缺陷等级', '编码规则'];
  concepts.forEach((c, i) => {
    const col = i % 6, row = Math.floor(i / 6);
    const x = 40 + col * 156, y = 84 + row * 38;
    s.rect(x, y, 142, 28, { fill: i < 5 ? '#dcebff' : '#eef3f9', stroke: '#8fb3dd', r: 6 });
    s.text(x + 71, y + 19, c, { size: 12, anchor: 'middle', fill: '#1c4a7a' });
  });

  // 实例层
  s.rect(24, 176, 952, 224, { fill: '#f7fdfb', stroke: '#b3e0d3', r: 10 });
  s.text(38, 198, '实例层（ABox）：4 台在运设备及其部件、监测项', { size: 13, weight: '700', fill: '#1c7a63' });
  const devs = [['2号主变', '电力变压器', 40], ['101断路器', '断路器', 268], ['102隔离开关', '隔离开关', 496], ['110kV GIS间隔', 'GIS组合电器', 724]];
  devs.forEach(([name, type, x]) => {
    s.box(x, 210, 190, 40, name, { fill: '#d9f2ea', stroke: '#31a98a', sub: [], tsize: 12 });
    s.text(x + 95, 264, type, { size: 10, anchor: 'middle', fill: '#5b7a72' });
    const parts = {
      '2号主变': ['变压器本体', '高压侧A相套管', 'DGA油样'],
      '101断路器': ['操动机构', 'SF6气室'],
      '102隔离开关': ['传动机构', '触头(导电回路)'],
      '110kV GIS间隔': ['盆式绝缘子', 'GIS气室'],
    }[name];
    parts.forEach((p, i) => {
      const y = 275 + i * 32;
      s.rect(x, y, 190, 25, { fill: '#ffffff', stroke: '#8ecfbd', r: 5 });
      s.text(x + 95, y + 17, p, { size: 11, anchor: 'middle', fill: '#26695a' });
      s.line(x + 95, y - 6, x + 95, y, { stroke: '#31a98a', sw: 1.2, marker: 'a1' });
    });
  });

  // 规则层
  s.rect(24, 412, 952, 88, { fill: '#fff8f0', stroke: '#e8c79a', r: 10 });
  s.text(38, 434, `规则层：产生式规则 ${evalData.knowledge.rules} 条（IF 条件 THEN 动作），前向链推理把结论写回知识图`, { size: 13, weight: '700', fill: '#8a5a12' });
  const cats = evalData.knowledge.rulesByCategory;
  let x = 40;
  cats.forEach((c) => {
    const w = 40 + c.category.length * 13;
    s.rect(x, 448, w, 32, { fill: '#ffeacd', stroke: '#d9a95c', r: 6 });
    s.text(x + w / 2, 469, `${c.category}（${c.count} 条）`, { size: 11.5, anchor: 'middle', fill: '#7a4c08' });
    x += w + 14;
  });
  return s;
}

/* ============ 图 2：DGA 三比值法推理流程 ============ */
function fig2() {
  const s = flowChart(1020, 300, [
    { title: '① 采集油样', sub: ['H₂ CH₄ C₂H₂', 'C₂H₄ C₂H₆ CO CO₂'], fill: '#eaf2ff', stroke: '#4a7ebb' },
    { title: '② 计算三比值', sub: ['C₂H₂/C₂H₄', 'CH₄/H₂', 'C₂H₄/C₂H₆'], fill: '#eaf2ff', stroke: '#4a7ebb' },
    { title: '③ 查区间得编码', sub: ['图谱中的"比值区间"', '实体 → 编码 0/1/2'], fill: '#f0f7e8', stroke: '#7aa54a' },
    { title: '④ 组合查编码表', sub: ['"编码组合"实体', '→ 故障类型 + 等级'], fill: '#f0f7e8', stroke: '#7aa54a' },
    { title: '⑤ 含气量校验', sub: ['乙炔≥5 氢气≥150', '总烃≥150 (μL/L)'], fill: '#fff5e6', stroke: '#d9a95c' },
    { title: '⑥ 写入知识图', sub: ['设备-存在缺陷→故障', '并定级、给处置措施'], fill: '#fdeef0', stroke: '#d97a8c' },
  ]);
  s.text(510, 40, '图 2  DGA 三比值法推理链（编码与编码表均以图谱实体存储，规则仅负责匹配）', { size: 15, anchor: 'middle', weight: '700', fill: '#12365e' });
  s.text(510, 200, '示例：C₂H₂/C₂H₄=0.188→编码1，CH₄/H₂=0.548→编码1，C₂H₄/C₂H₆=3.143→编码2 ⇒ 编码 1 1 2 ⇒ "高能放电兼过热"（危急缺陷）', { size: 12.5, anchor: 'middle', fill: '#33455c' });
  s.text(510, 232, '对照的"知识来源一致性"提示：不同资料对 CH₄/H₂ 行的编码顺序存在差异，系统实现时选择"编码与比值同向"口径，并在报告中说明该不确定性', { size: 11, anchor: 'middle', fill: '#8798ad' });
  return s;
}

/* ============ 图 3：推理机结构（前向链 + 冲突消解） ============ */
function fig3() {
  const s = new SVG(1000, 420);
  s.defsArrow('a3');
  s.text(500, 28, '图 3  产生式规则推理机工作流程（前向链 + 冲突消解 + 可追溯日志）', { size: 16, anchor: 'middle', weight: '700', fill: '#12365e' });

  const steps = [
    ['知识图（工作内存）', '181 节点 / 277 边'],
    ['模式匹配', '匹配(?a,关系,?b) 枚举变量绑定'],
    ['冲突集（议程）', '按 特异性 > 优先级 > 编号 排序'],
    ['执行动作', '断言新边 / 设属性 / 输出结论'],
  ];
  steps.forEach(([t, sub], i) => {
    const x = 40 + i * 235;
    s.box(x, 70, 200, 74, t, { fill: i === 3 ? '#fdeef0' : '#eaf2ff', stroke: i === 3 ? '#d97a8c' : '#4a7ebb', sub: [sub], tsize: 13, ssize: 10.5 });
    if (i < 3) s.line(x + 200, 107, x + 233, 107, { stroke: '#5b6b82', sw: 1.6, marker: 'a3' });
  });
  s.path('M 845 145 L 845 190 L 140 190 L 140 148', { stroke: '#5b6b82', sw: 1.6, marker: 'a3' });
  s.text(492, 208, '迭代至议程为空（本次 4 轮，共触发 53 条规则，新增 71 条事实）', { size: 12, anchor: 'middle', fill: '#8a5a12' });

  const boxes = [
    ['推理日志（可解释）', ['每条结论记录：规则号、变量绑定、', '断言事实 → 支持逐步溯源']],
    ['推理策略', ['前向链（数据驱动）：征兆→缺陷→原因→措施', '后向链（目标驱动）：给定结论反向找规则', '本体检查：定义域/值域公理校验一致性']],
    ['What-if 推演', ['临时修改监测值并重推理，', '对照结论差异后自动回滚']],
  ];
  boxes.forEach(([t, lines], i) => {
    const x = 40 + i * 315;
    s.rect(x, 240, 290, 140, { fill: '#f7f9fc', stroke: '#c3d2e4', r: 8 });
    s.text(x + 145, 264, t, { size: 13, anchor: 'middle', weight: '700', fill: '#2b5c94' });
    lines.forEach((l, j) => s.text(x + 145, 290 + j * 19, l, { size: 11, anchor: 'middle', fill: '#4a5b70' }));
  });
  return s;
}

/* ============ 图 4：诊断准确率 ============ */
function fig4() {
  return groupBarChart(880, 400, {
    title: '图 4  系统测试准确率（10 条缺陷诊断用例 + 5 条 DGA 用例）',
    groups: [
      { label: '缺陷诊断', sub: '10 条用例', values: [evalData.deviceAccuracy, 0] },
      { label: 'DGA 编码', sub: '5 条用例', values: [evalData.dgaCodeAccuracy, 0] },
      { label: 'DGA 结论', sub: '含含气量校验', values: [evalData.dgaFaultAccuracy, 0] },
      { label: '本体一致性', sub: '14 条公理', values: [100, 0] },
    ],
    legend: [{ label: '准确率', color: '#4a7ebb' }, { label: '—', color: '#ffffff' }],
  });
}

/* ============ 图 5：耗时对比（对数刻度条形） ============ */
function fig5() {
  const items = evalData.queryCost.map((q) => {
    const v = Number(q.ms);
    return { label: q.method.replace(/（.*?）/g, ''), value: v, display: q.ms + ' ms', color: v > 1 ? '#d97a8c' : '#31a98a' };
  });
  const s = new SVG(920, 380);
  s.text(20, 30, '图 5  不同查询 / 推理方式单次耗时对比（对数刻度，毫秒）', { size: 15, weight: '700', fill: '#12365e' });
  const L = 250, R = 120, T = 56, rowH = 46;
  const plotW = 920 - L - R;
  const vals = items.map((i) => Math.max(0.001, i.value));
  const lo = Math.log10(Math.min(...vals)) - 0.3, hi = Math.log10(Math.max(...vals)) + 0.3;
  const px = (v) => L + ((Math.log10(Math.max(0.001, v)) - lo) / (hi - lo)) * plotW;
  for (let e = Math.ceil(lo); e <= Math.floor(hi); e++) {
    const x = px(Math.pow(10, e));
    s.line(x, T - 10, x, T + items.length * rowH, { stroke: '#e4e9f0' });
    s.text(x, T + items.length * rowH + 18, `10^${e}`, { size: 10, anchor: 'middle', fill: '#8798ad' });
  }
  items.forEach((it, i) => {
    const y = T + i * rowH;
    const x2 = px(it.value);
    s.text(L - 12, y + 20, it.label, { size: 12, anchor: 'end', fill: '#33455c' });
    s.rect(L, y + 6, Math.max(2, x2 - L), 22, { fill: it.color, stroke: 'none', r: 3 });
    s.text(x2 + 8, y + 22, it.display, { size: 12, fill: it.color, weight: '600' });
  });
  s.text(L, T + items.length * rowH + 44, '说明：图查询与模式查询为亚毫秒级；全库规则推理约 8 ms；RDF 三元组转换+公理物化约 6 ms。', { size: 11, fill: '#8798ad' });
  return s;
}

/* ============ 图 6：知识增强前后规模 ============ */
function fig6() {
  const s = new SVG(880, 360);
  s.text(20, 30, '图 6  推理（知识增强）前后知识图规模对比', { size: 15, weight: '700', fill: '#12365e' });
  const data = [
    { label: '关系（边）', before: evalData.inference.edgesBefore, after: evalData.inference.edgesAfter },
    { label: '推理结论', before: 0, after: evalData.inference.conclusionsTraceable || evalData.inference.conclusions },
    { label: '规则触发次数', before: 0, after: evalData.inference.ruleFirings },
    { label: '新增事实', before: 0, after: evalData.inference.derivedFacts },
  ];
  const L = 130, R = 40, T = 66, rowH = 62, plotW = 880 - L - R;
  const max = Math.max(...data.map((d) => d.after)) * 1.1;
  data.forEach((d, i) => {
    const y = T + i * rowH;
    s.text(L - 12, y + 34, d.label, { size: 12.5, anchor: 'end', fill: '#33455c' });
    const w1 = (d.before / max) * plotW, w2 = (d.after / max) * plotW;
    s.rect(L, y + 6, Math.max(d.before ? 2 : 0, w1), 20, { fill: '#a9c6e8', stroke: 'none', r: 3 });
    s.rect(L, y + 32, Math.max(2, w2), 20, { fill: '#31a98a', stroke: 'none', r: 3 });
    s.text(L + Math.max(2, w2) + 8, y + 47, String(d.after), { size: 12, fill: '#1a6b52', weight: '600' });
    if (d.before) s.text(L + w1 + 8, y + 21, String(d.before), { size: 11, fill: '#5b7a9a' });
  });
  s.rect(600, 16, 12, 12, { fill: '#a9c6e8', stroke: 'none', r: 2 });
  s.text(618, 27, '推理前', { size: 12, fill: '#33455c' });
  s.rect(680, 16, 12, 12, { fill: '#31a98a', stroke: 'none', r: 2 });
  s.text(698, 27, '推理后', { size: 12, fill: '#33455c' });
  return s;
}

/* ============ 图 7：知识表示方法对比（表格图） ============ */
function fig7() {
  const s = new SVG(1040, 430);
  s.text(520, 28, '图 7  三种知识表示方法对比（属性图 / RDF 三元组 / 产生式规则）', { size: 16, anchor: 'middle', weight: '700', fill: '#12365e' });
  const cols = [150, 300, 300, 250];
  const heads = ['对比维度', '属性图（Property Graph）', 'RDF 三元组 / 本体（OWL）', '产生式规则（Production Rule）'];
  const rows = [
    ['知识单元', '节点 + 有向带标签边 + 键值属性', '(主语, 谓语, 宾语) 三元组集合', 'IF 条件 THEN 动作'],
    ['形式化基础', '图论（有向标注图）', '一阶逻辑片段；OWL 对应描述逻辑', '逻辑蕴含（霍恩子句）+ 演绎'],
    ['表达能力', '属性贴近工程对象，直观易用', '支持类层次、定义域/值域公理', '显式表达因果与处置等过程性知识'],
    ['推理方式', '路径遍历、图算法（BFS/最短路）', '公理物化、本体分类（TBox/ABox）', '前向链 / 后向链，可解释性好'],
    ['优点', '工程落地成熟（Neo4j 等）；查询快', '标准统一、可交换、可共享（W3C）', '结论可追溯；便于专家维护与修订'],
    ['缺点', '缺少形式语义，跨系统互操作弱', '大规模推理代价高；OWL DL 复杂度高', '规则数量膨胀；冲突消解需人工设计'],
    ['适用场景', '设备台账、拓扑、缺陷路径查询', '跨专业本体共享、知识标准化', '诊断决策、告警关联、处置建议'],
    ['本系统用法', '主存储：181 节点 / 277 边', '等价视图：981 条三元组 + 14 条公理', '18 条规则，4 轮推理新增 71 条事实'],
  ];
  const T = 48, rowH = 44;
  let x = 24;
  heads.forEach((hd, i) => {
    s.rect(x, T, cols[i], 36, { fill: '#2b5c94', stroke: '#2b5c94', r: 4 });
    s.text(x + cols[i] / 2, T + 24, hd, { size: 12, anchor: 'middle', fill: '#ffffff', weight: '600' });
    x += cols[i];
  });
  rows.forEach((r, ri) => {
    let xx = 24;
    const y = T + 36 + ri * rowH;
    r.forEach((c, ci) => {
      s.rect(xx, y, cols[ci], rowH, { fill: ri % 2 ? '#f7fafd' : '#eef4fa', stroke: '#cfdceb', r: 0 });
      s.text(xx + 9, y + 18, c.length > 22 ? c.slice(0, 22) : c, { size: 11, fill: ci === 0 ? '#2b5c94' : '#33455c', weight: ci === 0 ? '600' : '400' });
      if (c.length > 22) s.text(xx + 9, y + 34, c.slice(22, 44), { size: 11, fill: ci === 0 ? '#2b5c94' : '#33455c' });
      xx += cols[ci];
    });
  });
  return s;
}

/* ============ 图 8：现有局限与改进方向 ============ */
function fig8() {
  const s = new SVG(1000, 400);
  s.text(500, 28, '图 8  现存局限与改进方向', { size: 16, anchor: 'middle', weight: '700', fill: '#12365e' });
  const left = [
    ['知识来源不一致', '三比值编码表在不同资料中记法不同（CH₄/H₂ 行）'],
    ['知识规模小', '仅 4 台设备、18 条规则，未覆盖全电压等级设备'],
    ['依赖结构化输入', '监测数据来自人工录入，未对接在线监测系统'],
    ['规则维护成本', '规则间存在优先级竞争，需人工设计冲突消解顺序'],
    ['缺乏不确定性推理', '未引入置信度/概率，无法表达"疑似"结论'],
  ];
  const right = [
    ['引入标准原文与专家校核', '以 DL/T 722 附录原表为准，建立编码表版本管理'],
    ['知识图谱嵌入补全', 'TransE/RotatE 补全缺失关系，规则负责校验'],
    ['对接在线监测与文本抽取', '从缺陷文本中抽取实体关系，自动扩充图谱'],
    ['规则学习与冲突自动消解', '用关联规则挖掘（AMIE 类方法）自动生成候选规则'],
    ['知识增强大模型（KG-RAG）', '图谱作为证据源约束大模型输出，提升可解释性'],
  ];
  s.rect(24, 46, 460, 336, { fill: '#fdf1f2', stroke: '#e5b4bb', r: 10 });
  s.text(254, 74, '现存局限', { size: 14, anchor: 'middle', weight: '700', fill: '#a13b4d' });
  left.forEach(([t, d], i) => {
    const y = 96 + i * 56;
    s.rect(44, y, 420, 46, { fill: '#ffffff', stroke: '#e5b4bb', r: 6 });
    s.text(56, y + 19, t, { size: 12.5, weight: '600', fill: '#8c2f3f' });
    s.text(56, y + 36, d.length > 30 ? d.slice(0, 30) : d, { size: 10.5, fill: '#6b4a50' });
    if (d.length > 30) s.text(56, y + 45, d.slice(30, 60), { size: 10.5, fill: '#6b4a50' });
  });
  s.rect(516, 46, 460, 336, { fill: '#f0f9f5', stroke: '#a9d9c8', r: 10 });
  s.text(746, 74, '改进方向', { size: 14, anchor: 'middle', weight: '700', fill: '#1c7a63' });
  right.forEach(([t, d], i) => {
    const y = 96 + i * 56;
    s.rect(536, y, 420, 46, { fill: '#ffffff', stroke: '#a9d9c8', r: 6 });
    s.text(548, y + 19, t, { size: 12.5, weight: '600', fill: '#166b57' });
    s.text(548, y + 36, d.length > 30 ? d.slice(0, 30) : d, { size: 10.5, fill: '#3f5f57' });
    if (d.length > 30) s.text(548, y + 45, d.slice(30, 60), { size: 10.5, fill: '#3f5f57' });
  });
  return s;
}

/* ============ 图 9：系统界面/架构 ============ */
function fig9() {
  const s = new SVG(1000, 400);
  s.defsArrow('a9');
  s.text(500, 28, '图 9  系统实现架构（Node.js 零依赖实现）', { size: 16, anchor: 'middle', weight: '700', fill: '#12365e' });
  const layers = [
    ['展示层', ['Web 可视化界面（SVG 力导向图）', '推理过程时间线 / DGA 计算 / 路径查询 / 测试报告'], '#eaf2ff', '#4a7ebb'],
    ['服务层', ['HTTP 服务（Node 内置 http 模块，/api/* 共 14 个接口）'], '#f0f7e8', '#7aa54a'],
    ['应用层', ['app.js：知识图构建 → 规则推理 → 诊断汇总 → What-if 推演 → 一致性校验'], '#fff5e6', '#d9a95c'],
    ['核心层', ['graph.js 属性图 | rdf.js 三元组+公理物化 | rules.js 前向/后向链推理机 | query.js 路径与模式查询'], '#fdeef0', '#d97a8c'],
    ['知识层', ['knowledge-base.js 领域知识（181 实体 / 233 关系）', 'rules.js 规则集（18 条产生式规则）'], '#eef3f9', '#8fb3dd'],
  ];
  layers.forEach(([t, lines, fill, stroke], i) => {
    const y = 52 + i * 68;
    s.rect(24, y, 150, 56, { fill: '#2b5c94', stroke: '#2b5c94', r: 6 });
    s.text(99, y + 34, t, { size: 14, anchor: 'middle', fill: '#fff', weight: '700' });
    s.rect(182, y, 794, 56, { fill, stroke, r: 6 });
    lines.forEach((l, j) => s.text(196, y + (lines.length > 1 ? 22 + j * 20 : 34), l, { size: l.length > 48 ? 10.5 : 12, fill: '#33455c' }));
    if (i < layers.length - 1) s.line(99, y + 56, 99, y + 68, { stroke: '#5b6b82', sw: 1.4, marker: 'a9' });
  });
  return s;
}

const defs = { fig1, fig2, fig3, fig4, fig5, fig6, fig7, fig8, fig9 };

(async () => {
  const edgePaths = [
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  ];
  const edge = edgePaths.find((p) => fs.existsSync(p));

  for (const [name, fn] of Object.entries(defs)) {
    const svg = fn();
    const svgPath = path.join(OUT, `${name}.svg`);
    fs.writeFileSync(svgPath, svg.toSVG(), 'utf8');
    console.log(`SVG  ${name}.svg  ${svg.w}×${svg.h}`);
    if (!edge) continue;
    const html = `<!DOCTYPE html><html><head><meta charset="utf-8"><style>html,body{margin:0;padding:0;background:#fff}</style></head><body>${svg.toSVG()}</body></html>`;
    const htmlPath = path.join(OUT, `${name}.html`);
    fs.writeFileSync(htmlPath, html, 'utf8');
    try {
      execFileSync(edge, [
        '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-sandbox',
        '--force-device-scale-factor=2',
        `--window-size=${svg.w},${svg.h}`,
        `--screenshot=${path.join(OUT, `${name}.png`)}`,
        `file:///${htmlPath.replace(/\\/g, '/')}`,
      ], { stdio: 'ignore', timeout: 60000 });
      console.log(`PNG  ${name}.png`);
    } catch (e) {
      console.log(`PNG  ${name}.png 失败: ${e.message}`);
    }
  }
  console.log(`\n图表目录: ${OUT}`);
})();
