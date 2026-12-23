'use strict';
/**
 * demo.js —— 命令行演示：一路展示"知识表示 → 知识增强 → 推理 → 查询"
 * 运行： node src/demo.js
 */
const { DefectDiagnosisSystem } = require('./app');

const line = (c = '─') => console.log(c.repeat(96));
const title = (t) => { console.log(); line('═'); console.log(`  ${t}`); line('═'); };

function main() {
  const t0 = process.hrtime.bigint();
  const sys = new DefectDiagnosisSystem();
  const buildMs = Number(process.hrtime.bigint() - t0) / 1e6;

  title('第 1 步  知识表示：属性图（Property Graph）');
  const raw = sys.rawStats();
  console.log(`知识库构建耗时: ${buildMs.toFixed(1)} ms`);
  console.log(`实体(节点): ${raw.nodes} 个    关系(边): ${raw.edges} 条    实体类型: ${raw.types} 类    关系类型: ${raw.relations} 类`);
  console.log('\n实体类型分布:');
  for (const t of sys.graph.types().sort((a, b) => b.count - a.count)) {
    console.log(`   ${t.type.padEnd(10, '　')} ${String(t.count).padStart(4)}`);
  }

  title('第 2 步  RDF 三元组视图（同一知识库的另一种表示）');
  const rdf = sys.rdfView(6);
  console.log(`三元组总数: ${rdf.triples.triples}（其中 rdf:type 断言 ${rdf.triples.typeAssertions} 条）`);
  console.log('片段示例:');
  for (const s of rdf.sample.slice(0, 6)) console.log('   ' + s);

  title('第 3 步  产生式规则库');
  const rs = sys.engine.stats();
  console.log(`规则总数: ${rs.rules} 条，平均条件数: ${rs.avgConditions}`);
  for (const c of rs.byCategory) console.log(`   ${c.category.padEnd(18, '　')} ${c.count} 条`);

  title('第 4 步  前向链推理（知识增强：把推理结果写回知识图）');
  const run = sys.runInference();
  console.log(`推理轮次: ${run.rounds.length}    规则触发次数: ${run.ruleFirings.length}    新增事实: ${run.derivedFacts}    耗时: ${run.timeMs.toFixed(2)} ms`);
  console.log(`知识规模: 节点 ${run.enhanced.nodesBefore} → ${run.enhanced.nodesAfter}，边 ${run.enhanced.edgesBefore} → ${run.enhanced.edgesAfter}（+${run.enhanced.newEdges}）`);
  console.log('\n推理过程（按轮次，节选）:');
  for (const r of run.rounds) console.log(`   第 ${r.round} 轮：议程 ${r.agenda} 项，执行 ${r.fired} 条`);

  title('第 5 步  推理结论（设备缺陷诊断结果）');
  for (const row of sys.diagnosisReport()) {
    console.log(`\n■ ${row.device}（${row.type}）  缺陷等级: ${row.level}   一致性: ${row.consistency}`);
    for (const d of row.defects) console.log(`   · 缺陷: ${d.label} [${d.level || '未定级'}]  判定依据: ${d.evidence || '-'}`);
    if (row.causes.length) console.log(`   · 可能原因: ${row.causes.join('；')}`);
    if (row.measures.length) console.log(`   · 处置措施: ${row.measures.join('；')}`);
    if (row.verifies.length) console.log(`   · 建议复测: ${row.verifies.join('；')}`);
  }

  title('第 6 步  DGA 三比值法在线计算（知识驱动查表）');
  for (const gases of [
    { 氢气: 168, 甲烷: 92, 乙炔: 12.4, 乙烯: 66, 乙烷: 21 },
    { 氢气: 210, 甲烷: 45, 乙炔: 0.3, 乙烯: 28, 乙烷: 12 },
    { 氢气: 60, 甲烷: 130, 乙炔: 1.2, 乙烯: 320, 乙烷: 70 },
  ]) {
    const r = sys.dgaDiagnose(gases);
    console.log(`\n气体(μL/L) H2=${gases.氢气} CH4=${gases.甲烷} C2H2=${gases.乙炔} C2H4=${gases.乙烯} C2H6=${gases.乙烷}`);
    console.log(`   比值 C2H2/C2H4=${r.ratios['C2H2/C2H4']}  CH4/H2=${r.ratios['CH4/H2']}  C2H4/C2H6=${r.ratios['C2H4/C2H6']}`);
    console.log(`   编码 ${r.code}  →  故障类型: ${r.fault}  →  缺陷等级: ${r.level}`);
    console.log(`   说明: ${r.note}`);
  }

  title('第 7 步  知识图谱路径查询（多跳）');
  const p1 = sys.pathQuery('2号主变', '包含部件', { minLen: 1, maxLen: 1 });
  console.log(`【查询 1】2号主变 --包含部件--> ?    共 ${p1.total} 条，耗时 ${p1.timeMs.toFixed(2)} ms`);
  for (const r of p1.results) console.log(`   ${r.text}`);
  const p2 = sys.pathQuery('2号主变', ['存在缺陷', '可能原因', '处置措施'], { minLen: 3, maxLen: 3 });
  console.log(`\n【查询 2】2号主变 -[存在缺陷→可能原因→处置措施]-> ?    共 ${p2.total} 条（3 跳），耗时 ${p2.timeMs.toFixed(2)} ms`);
  for (const r of p2.results.slice(0, 6)) console.log(`   ${r.text}`);
  const p3 = sys.interpret('FIND * FROM 101断路器 VIA 存在缺陷,可能原因,处置措施 DEPTH 3..3');
  console.log(`\n【查询 3】类 Cypher 语句解释执行：FIND * FROM 101断路器 VIA 存在缺陷,可能原因,处置措施 DEPTH 3..3`);
  console.log(`   命中 ${p3.total} 条路径，耗时 ${p3.timeMs.toFixed(2)} ms`);
  for (const r of p3.results.slice(0, 4)) console.log(`   ${r.text}`);

  title('第 8 步  模式查询（变量化三元组匹配，类 SPARQL）');
  const pq = sys.patternQuery([['?缺陷', '可能原因', '?原因'], ['?原因', '处置措施', '?措施']], ['?缺陷', '?原因', '?措施']);
  console.log(`命中 ${pq.count} 条，耗时 ${pq.timeMs.toFixed(2)} ms（示例 5 条）`);
  for (const r of pq.rows.slice(0, 5)) console.log(`   ${r['?缺陷']} → ${r['?原因']} → ${r['?措施']}`);

  title('第 9 步  两实体连通性（最短路径解释）');
  const c = sys.connect('2号主变', '局部放电兼过热');
  console.log(c.connected ? `连通，最短路径长度 ${c.length}：${c.text}` : '不连通');

  title('第 10 步  What-if 推演（临时改变一个监测值，观察结论变化）');
  const wi = sys.whatIf({ device: '2号主变', part: '冷却器组', prop: '风扇状态', value: '停运' });
  console.log(`场景: 把「2号主变-冷却器组」的风扇状态改为"停运"`);
  console.log(`推理新增事实: ${wi.addedFacts} 条`);
  console.log(`原结论: ${(wi.conclusionBefore?.defects || []).map((d) => d.label).join('、') || '无'}`);
  console.log(`新结论: ${(wi.conclusionAfter?.defects || []).map((d) => d.label).join('、') || '无'}`);
  console.log(`新增缺陷: ${wi.newDefects.map((d) => `${d.label}[${d.level}]`).join('、') || '无'}`);
  console.log(`（推演结束后知识图已回滚: ${wi.restored}）`);

  title('第 11 步  一致性与模型自检（OWL 式公理校验）');
  const cc = sys.consistencyCheck();
  console.log(`检查节点 ${cc.checkedNodes} 个、关系 ${cc.checkedEdges} 条、公理 ${cc.axioms} 条 → ${cc.passed ? '未发现冲突' : `发现 ${cc.issues.length} 处问题`}`);
  for (const i of cc.issues.slice(0, 5)) console.log(`   ! ${i.subject}: ${i.issue}`);

  title('第 12 步  解释能力：为每条结论给出规则与绑定（可追溯推理）');
  const ex = sys.explain('101断路器');
  for (const f of ex.firings.slice(0, 6)) {
    const bind = Object.entries(f.binding).map(([k, v]) => `${k}=${v}`).join(', ');
    console.log(`   [${f.rule}] ${f.description}`);
    console.log(`        绑定: ${bind}`);
    if (f.conclusions.length) console.log(`        结论: ${f.conclusions[0]}`);
  }

  title('运行结束');
  console.log(`总耗时: ${(Number(process.hrtime.bigint() - t0) / 1e6).toFixed(1)} ms`);
  line();
}

if (require.main === module) {
  try {
    main();
  } catch (e) {
    console.error('演示运行失败:', e.message);
    console.error(e.stack);
    process.exit(1);
  }
}

module.exports = { main };
