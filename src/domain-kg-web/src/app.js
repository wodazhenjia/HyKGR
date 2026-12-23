'use strict';
/**
 * app.js —— 推理应用层：把知识表示、规则推理与路径查询组装成可调用的系统服务
 */
const path = require('path');
const req = (p) => require(path.join(__dirname, p));
const { KnowledgeGraph } = req('core/graph');
const { TripleStore, fromPropertyGraph } = req('core/rdf');
const { RuleEngine } = req('core/rules');
const { QueryEngine } = req('core/query');
const { buildKnowledgeGraph } = req('kb/knowledge-base');
const { buildRules } = req('kb/rules');

/** 与设备类型对应的部件类型，供"新增实例"使用 */
const PART_TYPE_BY_KEYWORD = [
  ['本体', '本体'], ['套管', '套管'], ['分接开关', '有载分接开关'], ['冷却', '冷却系统'],
  ['储油柜', '储油柜'], ['机构', '操动机构'], ['传动', '传动机构'], ['气室', 'SF6气室'],
  ['灭弧室', '灭弧室'], ['触头', '触头与导电回路'], ['盆式绝缘子', '盆式绝缘子'],
  ['电流互感器', '电流互感器'], ['避雷器', '避雷器'], ['绝缘子', '绝缘子'],
  ['监测', '在线监测装置'], ['DGA', '监测项'], ['油样', '监测项'],
];

class DefectDiagnosisSystem {
  constructor() {
    this.graph = buildKnowledgeGraph();
    this.rules = buildRules();
    this.engine = new RuleEngine(this.graph, this.rules);
    this.query = new QueryEngine(this.graph);
    this.lastRun = null;
    /* 推理前快照：用于对比"知识增强"新增了多少事实 */
    this.baseline = {
      nodes: this.graph.nodes.size,
      edges: this.graph.edges.length,
    };
  }

  /** 推理前的原始知识规模（未做任何推理） */
  rawStats() {
    return {
      nodes: this.baseline.nodes,
      edges: this.baseline.edges,
      types: this.graph.types().length,
      relations: this.graph.relations().length,
    };
  }

  /** 执行前向链推理（幂等：重复运行不会重复断言） */
  runInference({ maxRounds = 12 } = {}) {
    const t0 = process.hrtime.bigint();
    const result = this.engine.run({ maxRounds });
    const t1 = process.hrtime.bigint();
    this.lastRun = result;
    return {
      ...result,
      totalTimeMs: Number(t1 - t0) / 1e6,
      enhanced: {
        nodesBefore: this.baseline.nodes,
        nodesAfter: this.graph.nodes.size,
        edgesBefore: this.baseline.edges,
        edgesAfter: this.graph.edges.length,
        newEdges: this.graph.edges.length - this.baseline.edges,
      },
    };
  }

  /** 系统总览 */
  overview() {
    return {
      raw: this.rawStats(),
      current: { nodes: this.graph.nodes.size, edges: this.graph.edges.length },
      ruleStats: this.engine.stats(),
      types: this.graph.types().sort((a, b) => b.count - a.count),
      relations: this.graph.relations(),
      devices: this.graph.byType('变电设备').map((d) => ({
        label: d.label, type: d.props.设备类型, props: d.props,
        parts: this.graph.out(d.label, '包含部件').length,
      })),
    };
  }

  /** 用推理得到的结论汇总设备诊断结果 */
  diagnosisReport() {
    const rows = [];
    for (const d of this.graph.byType('变电设备')) {
      if (d.label === '变电设备') continue; // 跳过类型层节点
      const defects = this.graph.out(d.label, '存在缺陷');
      const parts = this.graph.out(d.label, '包含部件');
      // 过滤"无故障"这一非缺陷结论
      const realDefects = defects.filter((x) => !x.label.includes('无故障'));
      const measures = [...new Set(this.graph.out(d.label, '处置建议').map((m) => m.label))];
      const verifies = [...new Set(this.graph.out(d.label, '建议复测').map((m) => m.label))];
      const causes = [...new Set(defects.flatMap((x) => this.graph.out(x.label, '可能原因').map((c) => c.label)))];
      const evidenceOf = (x) => x.props['判定规则'] || x.props['判定依据'] || '-';
      rows.push({
        device: d.label,
        type: d.props.设备类型,
        level: realDefects.length ? (d.props.缺陷等级 || '未定级') : (d.props.DGA结论 ? '无故障' : '—'),
        consistency: d.props.一致性 || '正常',
        dgaCode: d.props.三比值编码 || null,
        dgaFault: d.props.DGA故障类型 || null,
        dgaConclusion: d.props.DGA结论 || null,
        defects: realDefects.map((x) => ({
          label: x.label,
          level: x.props.缺陷等级,
          evidence: evidenceOf(x),
        })),
        parts: parts.length,
        causes,
        measures,
        verifies,
      });
    }
    return rows;
  }

  /** 解释某条推理结论：给出触发规则、完整绑定与相关路径 */
  explain(deviceLabel) {
    const device = this.graph.node(deviceLabel);
    if (!device) return { error: `实体不存在: ${deviceLabel}` };
    const firings = (this.lastRun ? this.lastRun.ruleFirings : []).filter((f) =>
      Object.values(f.binding).includes(deviceLabel));
    const defects = this.graph.out(deviceLabel, '存在缺陷');
    return {
      device: deviceLabel,
      props: device.props,
      firings,
      defects: defects.map((d) => ({
        label: d.label,
        level: d.props.缺陷等级,
        relationProps: d.props,
        causes: this.graph.out(d.label, '可能原因').map((c) => ({
          label: c.label,
          measures: this.graph.out(c, '处置措施').map((m) => m.label),
        })),
        signs: this.graph.out(d.label, '对应征兆').map((s) => s.label),
        verify: this.graph.out(d.label, '验证手段').map((s) => s.label),
      })),
    };
  }

  /** DGA 三比值在线计算（知识驱动：区间与编码表均来自图谱） */
  dgaDiagnose(gases) {
    const { 氢气, 甲烷, 乙炔, 乙烯, 乙烷 } = gases;
    const 总烃 = Number(gases.总烃) || +(甲烷 + 乙炔 + 乙烯 + 乙烷).toFixed(2);
    const need = { 氢气, 甲烷, 乙炔, 乙烯, 乙烷 };
    for (const [k, v] of Object.entries(need)) {
      if (!Number.isFinite(Number(v))) return { error: `缺少或非法的气体含量: ${k}` };
    }
    const r1 = +(乙炔 / 乙烯).toFixed(4);
    const r2 = +(甲烷 / 氢气).toFixed(4);
    const r3 = +(乙烯 / 乙烷).toFixed(4);
    const codeOf = (ratioName, v) => {
      for (const band of this.graph.out(ratioName, '包含区间')) {
        if (v >= band.props.下限 && v < band.props.上限) return String(band.props.编码);
      }
      return null;
    };
    const c1 = codeOf('C2H2/C2H4', r1);
    const c2 = codeOf('CH4/H2', r2);
    const c3 = codeOf('C2H4/C2H6', r3);
    const code = [c1, c2, c3].join(' ');
    const combos = this.graph.out('DGA三比值法(DL/T 722-2014)', '包含编码组合')
      .filter((c) => c.props.编码 === code);
    // 含气量约束（乙炔/氢气/总烃）用于区分同编码的不同场景
    const valid = combos.filter((c) =>
      (c.props.乙炔下限 === undefined || (乙炔 >= c.props.乙炔下限 && 乙炔 < c.props.乙炔上限)) &&
      (c.props.氢气下限 === undefined || (氢气 >= c.props.氢气下限 && 氢气 < c.props.氢气上限)) &&
      (c.props.总烃下限 === undefined || (总烃 >= c.props.总烃下限 && 总烃 < c.props.总烃上限)));
    const pick = valid[0];
    const existsButUnconstrained = !pick && combos.length > 0;
    return {
      input: { 氢气, 甲烷, 乙炔, 乙烯, 乙烷 },
      ratios: { 'C2H2/C2H4': r1, 'CH4/H2': r2, 'C2H4/C2H6': r3 },
      codes: { 'C2H2/C2H4': c1, 'CH4/H2': c2, 'C2H4/C2H6': c3 },
      code,
      fault: pick ? pick.props.判定故障 : (existsButUnconstrained ? `${combos[0].props.判定故障}（含气量条件不满足，待定）` : '编码表未命中，需结合其他试验综合判断'),
      level: pick ? pick.props.判定等级 : '待定',
      note: pick ? pick.props.说明
        : (existsButUnconstrained
          ? '编码组合在编码表中存在，但本次气体含量未同时满足该组合的含气量条件（乙炔≥5μL/L 或 氢气≥150μL/L 或 总烃≥150μL/L），按规程应结合产气速率与 CO2/CO 等辅助判据综合判断。'
          : '编码表未命中，建议采用特征气体辅助判据并跟踪产气速率'),
      matchedCombos: valid.length ? valid.map((c) => c.label) : combos.map((c) => c.label),
      quality: {
        是否满足含气量条件: valid.length > 0,
        乙炔注意值: 5,
        氢气注意值: 150,
        总烃注意值: 150,
      },
    };
  }

  /** 路径查询：设备 → 缺陷 → 原因 → 措施 */
  pathQuery(from, rels, opts) {
    return this.query.pathQuery(from, rels, opts);
  }

  patternQuery(where, select) {
    return this.query.pattern(where, select);
  }

  interpret(text) {
    return this.query.interpret(text);
  }

  connect(a, b) {
    return this.query.connect(a, b);
  }

  /** 上下文子图（Web 可视化用） */
  subgraph(label, hops = 2) {
    const n = this.graph.neighborhood(label, hops);
    return {
      root: label,
      nodes: n.nodes.map((x) => ({ id: x.id, label: x.label, type: x.type, props: x.props })),
      edges: n.edges.map((e) => ({
        id: e.id, from: this.graph.nodes.get(e.from).label, to: this.graph.nodes.get(e.to).label,
        rel: e.rel, props: e.props,
      })),
    };
  }

  /** 全图导出（Web 可视化与统计） */
  dumpGraph() {
    return {
      nodes: [...this.graph.nodes.values()].map((n) => ({
        id: n.id, label: n.label, type: n.type, props: n.props,
        degree: this.graph.edgesOf(n.label, 'out').length + this.graph.edgesOf(n.label, 'in').length,
      })),
      edges: this.graph.edges.map((e) => ({
        id: e.id, from: this.graph.nodes.get(e.from).label, to: this.graph.nodes.get(e.to).label, rel: e.rel, props: e.props,
      })),
    };
  }

  /** RDF 视图（同一知识库的另一种表示） */
  rdfView(limit = 60) {
    const store = fromPropertyGraph(this.graph, {
      电力变压器: '变电设备', 断路器: '变电设备', 隔离开关: '变电设备', GIS组合电器: '变电设备',
    });
    const before = store.triples.size;
    const mat = store.materialize();
    return {
      triples: store.stats(),
      sample: store.toTurtle(limit).split('\n'),
      materialization: { ...mat, triplesBefore: before, triplesAfter: store.triples.size },
    };
  }

  /** What-if 推演：临时写入新事实后重新推理，再回滚（证明推理是"知识驱动"的） */
  whatIf({ device, part, prop, value }) {
    const d = this.graph.node(device);
    if (!d) return { error: `设备不存在: ${device}` };
    let p = this.graph.node(part);
    let created = false;
    if (!p) {
      const type = (PART_TYPE_BY_KEYWORD.find(([k]) => part.includes(k)) || [, '部件'])[1];
      p = this.graph.addNode('部件', part, { 部件类型: type, 备注: 'What-if 临时实例' });
      this.graph.addEdge(device, '包含部件', part);
      created = true;
    }
    const had = Object.prototype.hasOwnProperty.call(p.props, prop);
    const old = p.props[prop];
    p.props[prop] = typeof value === 'number' ? value : Number.isFinite(Number(value)) ? Number(value) : value;

    const rollback = () => {
      if (had) p.props[prop] = old; else delete p.props[prop];
      if (created) {
        // 移除临时节点及其边（附带清理推理产生的边）
        this.graph.edges = this.graph.edges.filter((e) => e.from !== p.id && e.to !== p.id);
        this.graph.nodes.delete(p.id);
        this.graph._labelIndex.delete(p.label);
        this.graph._typeIndex.get(p.type).delete(p.id);
        for (const map of [this.graph._adjOut, this.graph._adjIn]) map.delete(p.id);
        this.graph.edges.forEach((e, i) => {
          this.graph._adjOut.get(e.from).add(i);
          this.graph._adjIn.get(e.to).add(i);
        });
      }
      this.engine = new RuleEngine(this.graph, this.rules);
    };

    const before = this.runInference();
    const after = this.diagnosisReport().find((r) => r.device === device);
    rollback();
    const restored = this.diagnosisReport().find((r) => r.device === device);
    return {
      scenario: { device, part, prop, value },
      addedFacts: before.derivedFacts,
      conclusionBefore: restored,
      conclusionAfter: after,
      newDefects: (after?.defects || []).filter((x) => !(restored?.defects || []).some((y) => y.label === x.label)),
      restored: true,
    };
  }

  /** 一致性自检（G4 类规则 + 本体公理校验） */
  consistencyCheck() {
    const issues = [];
    for (const n of this.graph.nodes.values()) {
      if (n.props['一致性']) issues.push({ subject: n.label, issue: n.props['一致性'] });
    }
    const axioms = [];
    for (const n of this.graph.byType('关系类型')) {
      if (n.props['定义域'] && n.props['值域']) axioms.push({ rel: n.label, domain: n.props['定义域'], range: n.props['值域'] });
    }
    let checkedEdges = 0;
    for (const e of this.graph.edges) {
      const ax = axioms.find((a) => a.rel === e.rel);
      if (!ax) continue;
      checkedEdges++;
      const sNode = this.graph.nodes.get(e.from);
      const oNode = this.graph.nodes.get(e.to);
      // 值域校验：允许子类（通过"父类"关系上溯）；公理中可用 "A|B" 表示多个合法类
      const isA = (node, cls) => {
        let cur = node, guard = 0;
        while (cur && guard++ < 6) {
          if (cls.split('|').some((c) => cur.label === c || cur.type === c)) return true;
          const parents = this.graph.out(cur.label, '父类');
          cur = parents[0] ? this.graph.nodes.get(parents[0].id) : null;
        }
        return false;
      };
      if (!isA(sNode, ax.domain)) issues.push({ subject: sNode.label, issue: `关系「${e.rel}」定义域为 ${ax.domain}，实际主语类型为 ${sNode.type}` });
      if (!isA(oNode, ax.range)) issues.push({ subject: oNode.label, issue: `关系「${e.rel}」值域为 ${ax.range}，实际宾语类型为 ${oNode.type}` });
    }
    return {
      checkedNodes: this.graph.nodes.size,
      checkedEdges,
      axioms: axioms.length,
      issues: issues.slice(0, 50),
      issueCount: issues.length,
      passed: issues.length === 0,
    };
  }
}

module.exports = { DefectDiagnosisSystem };
