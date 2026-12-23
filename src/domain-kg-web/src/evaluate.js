'use strict';
/**
 * evaluate.js —— 测试与评价：推理精度、耗时、知识增强效果、路径查询性能
 * 运行： node src/evaluate.js
 * 输出： results/eval.json（供报告与图表使用）+ 控制台报表
 */
const fs = require('fs');
const path = require('path');
const { DefectDiagnosisSystem } = require('./app');

/* 标注测试集：每条用例给出设备 + 监测数据 + 人工判定的期望结论 */
const DEVICE_CASES = [
  { id: 'T01', device: '2号主变', expected: '高能放电兼过热', level: '危急缺陷', source: 'DGA三比值(乙炔12.4μL/L)' },
  { id: 'T02', device: '101断路器', expected: 'SF6气体压力低', level: '严重缺陷', source: 'SF6压力0.52MPa<告警0.55' },
  { id: 'T03', device: '101断路器', expected: '机构卡涩/拒动', level: '危急缺陷', source: '分闸时间62ms>标准45ms×1.15' },
  { id: 'T04', device: '102隔离开关', expected: '触头及导电回路过热', level: '危急缺陷', source: '红外温升72K>60K' },
  { id: 'T05', device: '102隔离开关', expected: '隔离开关传动机构锈蚀', level: '一般缺陷', source: '机构状态=锈蚀' },
  { id: 'T06', device: '110kV GIS间隔', expected: 'GIS局部放电异常', level: '严重缺陷', source: '特高频局放68dBm>50' },
  { id: 'T07', device: '110kV GIS间隔', expected: 'SF6气体压力低', level: '严重缺陷', source: 'SF6压力0.44MPa<告警0.45' },
  { id: 'T08', device: '2号主变', expected: '套管破损或严重污秽', level: '危急缺陷', source: '套管状态异常/外观破损' },
  { id: 'T09', device: '2号主变', expected: '变压器油温异常升高', level: '严重缺陷', source: '油温86℃>告警85℃' },
  { id: 'T10', device: '2号主变', expected: '高能放电兼过热', level: '危急缺陷', source: '三比值结论与特征气体辅助判据竞争，按严重度保留' },
];

/* DGA 标注测试集（三比值法，含边界与"含量不足"用例） */
const DGA_CASES = [
  { id: 'D01', gases: { 氢气: 168, 甲烷: 92, 乙炔: 12.4, 乙烯: 66, 乙烷: 21 }, expectCode: '1 1 2', expectFault: '高能放电兼过热' },
  { id: 'D02', gases: { 氢气: 40, 甲烷: 200, 乙炔: 0.5, 乙烯: 30, 乙烷: 15 }, expectCode: '0 2 1', expectFault: '中温过热(150~300℃)' },
  { id: 'D03', gases: { 氢气: 60, 甲烷: 130, 乙炔: 1.2, 乙烯: 320, 乙烷: 70 }, expectCode: '0 2 2', expectFault: '高温过热(>300℃)' },
  { id: 'D04', gases: { 氢气: 210, 甲烷: 45, 乙炔: 0.3, 乙烯: 28, 乙烷: 12 }, expectCode: '0 1 1', expectFault: '中温过热(150~300℃)' },
  { id: 'D05', gases: { 氢气: 12, 甲烷: 0.8, 乙炔: 0.1, 乙烯: 1.5, 乙烷: 2 }, expectCode: '0 0 0', expectFault: '无故障' },
];

/* 知识图谱路径查询测试集 */
const PATH_CASES = [
  { id: 'P1', from: '2号主变', rels: ['包含部件'], min: 1, max: 1 },
  { id: 'P2', from: '2号主变', rels: ['存在缺陷', '可能原因'], min: 2, max: 2 },
  { id: 'P3', from: '2号主变', rels: ['存在缺陷', '可能原因', '处置措施'], min: 3, max: 3 },
  { id: 'P4', from: '110kV GIS间隔', rels: ['存在缺陷', '可能原因', '处置措施'], min: 3, max: 3 },
];

function timeIt(fn, repeat = 1) {
  const t0 = process.hrtime.bigint();
  let out;
  for (let i = 0; i < repeat; i++) out = fn();
  const t1 = process.hrtime.bigint();
  return { out, ms: Number(t1 - t0) / 1e6 / repeat };
}

function main() {
  const outDir = path.join(__dirname, '..', 'results');
  if (!fs.existsSync(outDir)) fs.mkdirSync(outDir, { recursive: true });

  const report = { generatedAt: new Date().toISOString(), env: {} };
  report.env = {
    node: process.version,
    platform: `${process.platform} ${process.arch}`,
    cpus: require('os').cpus().length,
    cpuModel: require('os').cpus()[0].model,
    totalMemGB: +(require('os').totalmem() / 1024 ** 3).toFixed(2),
    osVersion: `${require('os').type()} ${require('os').release()}`,
  };

  /* ---------- 1. 知识规模与推理性能 ---------- */
  const build = timeIt(() => new DefectDiagnosisSystem(), 5);
  const sys = build.out;
  const raw = sys.rawStats();
  const infer = timeIt(() => {
    const s2 = new DefectDiagnosisSystem();
    return s2.runInference();
  }, 5);
  const run = sys.runInference();
  report.knowledge = {
    buildMs: +build.ms.toFixed(2),
    nodes: raw.nodes,
    edges: raw.edges,
    entityTypes: raw.types,
    relationTypes: raw.relations,
    rules: sys.rules.length,
    rulesByCategory: sys.engine.stats().byCategory,
    rdfTriples: sys.rdfView().triples.triples,
  };
  report.inference = {
    rounds: run.rounds.length,
    ruleFirings: run.ruleFirings.length,
    derivedFacts: run.derivedFacts,
    timeMs: +run.timeMs.toFixed(2),
    avgMs: +infer.ms.toFixed(2),
    edgesBefore: run.enhanced.edgesBefore,
    edgesAfter: run.enhanced.edgesAfter,
    growthPercent: +(((run.enhanced.edgesAfter - run.enhanced.edgesBefore) / run.enhanced.edgesBefore) * 100).toFixed(1),
    conclusions: run.conclusions.length,
  };

  /* ---------- 2. 缺陷诊断精度（逐条用例） ---------- */
  const rows = [];
  let hit = 0;
  for (const c of DEVICE_CASES) {
    const t = timeIt(() => sys.query.ask(`${c.device}有什么缺陷`), 20);
    const found = (t.out.defects || []).map((d) => d.defect);
    const ok = found.includes(c.expected);
    if (ok) hit++;
    rows.push({ ...c, predicted: found, hit: ok, queryMs: +t.ms.toFixed(3) });
  }
  report.deviceCases = rows;
  report.deviceAccuracy = +(hit / DEVICE_CASES.length * 100).toFixed(1);

  /* ---------- 3. DGA 三比值精度 ---------- */
  const dgaRows = [];
  let codeHit = 0;
  for (const c of DGA_CASES) {
    const t = timeIt(() => sys.dgaDiagnose(c.gases), 20);
    const r = t.out;
    const okCode = r.code === c.expectCode;
    const okFault = String(r.fault).includes(c.expectFault) || (c.expectFault === '待定' && r.level === '待定');
    if (okCode) codeHit++;
    dgaRows.push({ ...c, gotCode: r.code, gotFault: r.fault, gotLevel: r.level, hitCode: okCode, hitFault: okFault, ms: +t.ms.toFixed(3) });
  }
  report.dgaCases = dgaRows;
  report.dgaCodeAccuracy = +(codeHit / DGA_CASES.length * 100).toFixed(1);
  report.dgaFaultAccuracy = +(dgaRows.filter((r) => r.hitFault).length / DGA_CASES.length * 100).toFixed(1);

  /* ---------- 4. 路径查询性能 ---------- */
  const pathRows = [];
  for (const c of PATH_CASES) {
    const t = timeIt(() => sys.pathQuery(c.from, c.rels, { minLen: c.min, maxLen: c.max }), 50);
    pathRows.push({ ...c, results: t.out.total, ms: +t.ms.toFixed(4) });
  }
  report.pathCases = pathRows;

  /* ---------- 5. 三种查询方式耗时对比 ---------- */
  report.queryCost = [
    { method: '一跳邻接查询（包含部件）', ms: +timeIt(() => sys.pathQuery('2号主变', ['包含部件'], { minLen: 1, maxLen: 1 }), 200).ms.toFixed(4) },
    { method: '三跳路径查询（缺陷→原因→措施）', ms: +timeIt(() => sys.query.evidenceChain('2号主变'), 200).ms.toFixed(4) },
    { method: '模式查询（变量化三元组）', ms: +timeIt(() => sys.patternQuery([['?d', '可能原因', '?c'], ['?c', '处置措施', '?m']]), 100).ms.toFixed(4) },
    { method: '前向链规则推理（全库）', ms: +timeIt(() => { const s3 = new DefectDiagnosisSystem(); s3.runInference(); }, 5).ms.toFixed(2) },
    { method: 'RDF 三元组转换+公理物化', ms: +timeIt(() => sys.rdfView(), 5).ms.toFixed(2) },
  ];

  /* ---------- 6. 一致性与知识增强指标 ---------- */
  const cc = sys.consistencyCheck();
  report.consistency = { checkedNodes: cc.checkedNodes, checkedEdges: cc.checkedEdges, axioms: cc.axioms, issues: cc.issueCount, passed: cc.passed };

  const wi = sys.whatIf({ device: '2号主变', part: '变压器本体', prop: '油温', value: 95 });
  report.whatIf = {
    scenario: wi.scenario,
    addedFacts: wi.addedFacts,
    newDefects: wi.newDefects.map((d) => `${d.label}(${d.level})`),
  };

  /* ---------- 7. 推理可解释性 ---------- */
  report.explainability = {
    rulesWithTrace: sys.rules.length,
    conclusionsTraceable: run.conclusions.length,
    sampleConclusion: run.conclusions.find((c) => c.includes('三比值')) || run.conclusions[0],
  };

  fs.writeFileSync(path.join(outDir, 'eval.json'), JSON.stringify(report, null, 2), 'utf8');

  /* ---------- 控制台报表 ---------- */
  const line = (s = '─') => console.log(s.repeat(96));
  console.log('\n【测试环境】');
  console.log(`  操作系统: ${report.env.osVersion} (${report.env.platform})`);
  console.log(`  CPU: ${report.env.cpuModel} × ${report.env.cpus} 核`);
  console.log(`  内存: ${report.env.totalMemGB} GB     运行时: Node.js ${report.env.node}`);
  line();
  console.log('\n【一、知识规模与推理性能】');
  console.log(`  知识库构建: 节点 ${report.knowledge.nodes} / 边 ${report.knowledge.edges} / 实体类型 ${report.knowledge.entityTypes} / 关系类型 ${report.knowledge.relationTypes}`);
  console.log(`  规则库: ${report.knowledge.rules} 条（${report.knowledge.rulesByCategory.map((c) => c.category + ':' + c.count).join('，')}）`);
  console.log(`  RDF 三元组视图: ${report.knowledge.rdfTriples} 条`);
  console.log(`  前向链推理: ${report.inference.rounds} 轮，规则触发 ${report.inference.ruleFirings} 次，新增事实 ${report.inference.derivedFacts} 条`);
  console.log(`  推理耗时: ${report.inference.timeMs} ms（5 次平均 ${report.inference.avgMs} ms）`);
  console.log(`  知识增强效果: 边 ${report.inference.edgesBefore} → ${report.inference.edgesAfter}（+${report.inference.growthPercent}%）`);
  line();
  console.log('\n【二、缺陷诊断用例（10 条标注用例）】');
  for (const r of rows) console.log(`  ${r.id} ${r.hit ? '✔' : '✘'} ${r.device.padEnd(14, '　')} 期望: ${r.expected.padEnd(14, '　')} 推理结果: ${r.predicted.join('、')}   ${r.queryMs} ms`);
  console.log(`  → 诊断准确率: ${report.deviceAccuracy}%（${hit}/${DEVICE_CASES.length}）`);
  line();
  console.log('\n【三、DGA 三比值判据用例（5 条）】');
  for (const r of dgaRows) console.log(`  ${r.id} ${r.hitCode ? '✔' : '✘'} 期望编码 ${r.expectCode} 实得 ${r.gotCode} → ${r.gotFault}（${r.ms} ms）`);
  console.log(`  → 编码准确率: ${report.dgaCodeAccuracy}%   结论准确率: ${report.dgaFaultAccuracy}%`);
  line();
  console.log('\n【四、路径查询性能】');
  for (const r of pathRows) console.log(`  ${r.id} ${r.from} -[${r.rels.join('→')}*${r.min}..${r.max}]-> 命中 ${String(r.results).padStart(3)} 条   ${r.ms} ms`);
  line();
  console.log('\n【五、不同查询/推理方式单次耗时对比】');
  for (const q of report.queryCost) console.log(`  ${q.method.padEnd(34, '　')} ${q.ms} ms`);
  line();
  console.log('\n【六、一致性与可解释性】');
  console.log(`  本体公理校验: 检查 ${cc.checkedEdges} 条受约束关系、${cc.axioms} 条公理 → ${cc.passed ? '未发现冲突' : cc.issueCount + ' 处冲突'}`);
  console.log(`  What-if 推演: ${wi.addedFacts} 条新事实，新增缺陷 ${report.whatIf.newDefects.join('、') || '无'}`);
  console.log(`  可追溯结论: ${report.explainability.conclusionsTraceable} 条（示例）`);
  console.log(`    ${String(report.explainability.sampleConclusion).slice(0, 150)}`);
  line('═');
  console.log(`结果已写入 results/eval.json`);
}

if (require.main === module) main();
module.exports = { main, DEVICE_CASES, DGA_CASES, PATH_CASES };
