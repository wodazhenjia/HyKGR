'use strict';
/**
 * query.js —— 知识图谱路径查询与可解释推理链构造
 * 提供三类查询：
 *   1) 多跳路径查询：从一个实体出发，沿指定关系序列枚举可达路径（知识图谱路径查询）
 *   2) 模式查询：形如 (?a)-[关系]->(?b) 的变量化三元组匹配（类 SPARQL）
 *   3) 意图式自然语言化查询：FIND 目标类型 FROM 起点 [VIA 关系] [DEPTH a..b]
 */

const DEFAULT_REL_HINTS = {
  变压器: ['包含部件'],
  断路器: ['包含部件'],
  隔离开关: ['包含部件'],
  GIS: ['包含部件'],
};

class QueryEngine {
  constructor(graph) {
    this.graph = graph;
  }

  /* ------------------------- 1. 多跳路径查询 ------------------------- */
  /**
   * @param {string} from 起点实体名
   * @param {string|string[]} rels 关系序列（长度不足时循环使用最后一项）
   * @param {{minLen?:number,maxLen?:number,targetType?:string,limit?:number}} opts
   */
  pathQuery(from, rels = ['包含部件'], opts = {}) {
    const { minLen = 1, maxLen = 3, targetType = null, limit = 100 } = opts;
    const t0 = process.hrtime.bigint();
    const paths = this.graph.matchPaths(from, rels, { minLen, maxLen, limit, targetLabel: null });
    const filtered = targetType
      ? paths.filter((p) => this.graph.nodes.get(p.nodes[p.nodes.length - 1]).type === targetType)
      : paths;
    const t1 = process.hrtime.bigint();
    return {
      from, rels, minLen, maxLen, targetType,
      total: filtered.length,
      timeMs: Number(t1 - t0) / 1e6,
      results: filtered.slice(0, limit).map((p) => this.explainPath(p)),
    };
  }

  /** 把路径节点 id 序列翻译成人类可读的链式解释 */
  explainPath(path) {
    const g = this.graph;
    const items = [];
    for (let i = 0; i < path.nodes.length; i++) {
      const n = g.nodes.get(path.nodes[i]);
      items.push({ label: n.label, type: n.type });
      if (i < path.rels.length) items.push({ rel: path.rels[i] });
    }
    return {
      length: path.length,
      chain: items,
      text: items.map((x) => x.rel || x.label).join(' → '),
      start: g.nodes.get(path.nodes[0]).label,
      end: g.nodes.get(path.nodes[path.nodes.length - 1]).label,
    };
  }

  /** 两点间最短路径 + 解释 */
  connect(a, b) {
    const p = this.graph.shortestPath(a, b);
    if (!p) return { connected: false, a, b };
    return { connected: true, a, b, ...this.explainPath(p) };
  }

  /* ------------------------- 2. 模式查询 ------------------------- */
  /** 变量化三元组匹配，例：pattern([['?d','可能原因','?c'],['?c','类型','原因']]) */
  pattern(where, select = null) {
    const t0 = process.hrtime.bigint();
    const rows = this.graph.query({ where, select });
    const t1 = process.hrtime.bigint();
    return { rows, count: rows.length, timeMs: Number(t1 - t0) / 1e6 };
  }

  /** 设备的"缺陷证据链"：设备 → 部件 → 征兆/缺陷 → 原因 → 措施（多跳 + 模式混合） */
  evidenceChain(deviceLabel) {
    const g = this.graph;
    const device = g.node(deviceLabel);
    if (!device) return { error: `实体不存在: ${deviceLabel}` };
    const t0 = process.hrtime.bigint();
    const chain = [];
    const parts = g.out(deviceLabel, '包含部件');
    for (const p of parts) {
      const defects = g.out(p.label, '已诊断缺陷');
      for (const d of defects) {
        for (const c of g.out(d.label, '可能原因')) {
          for (const m of g.out(c, '处置措施')) {
            chain.push({
              device: deviceLabel, part: p.label, defect: d.label,
              level: d.props.缺陷等级 || '-', cause: c.label, measure: m.label,
              hop: 4,
            });
          }
        }
      }
    }
    const t1 = process.hrtime.bigint();
    return { device: deviceLabel, chains: chain, count: chain.length, timeMs: Number(t1 - t0) / 1e6 };
  }

  /* ------------------ 3. 意图式查询（简化的类 Cypher 语法） ------------------ */
  /**
   * 语法：FIND <目标实体类型|*> FROM <起点实体> [VIA <关系>[,<关系>...]] [DEPTH <a>..<b>]
   * 例：  FIND * FROM 2号主变 VIA 包含部件 DEPTH 1..3
   */
  interpret(text) {
    const src = String(text).trim();
    const m = /^FIND\s+(\S+)\s+FROM\s+(\S+)(?:\s+VIA\s+([^\s]+))?(?:\s+DEPTH\s+(\d+)\.\.(\d+))?$/i.exec(src);
    if (!m) throw new Error('查询语法错误。示例：FIND * FROM 2号主变 VIA 包含部件 DEPTH 1..3');
    const [, targetToken, from, via, d1, d2] = m;
    const rels = via ? via.split(',').map((s) => s.replace(/^:|:/g, '')) : ['包含部件'];
    const targetType = targetToken === '*' ? null : targetToken;
    return this.pathQuery(from, rels, {
      minLen: d1 ? parseInt(d1, 10) : 1,
      maxLen: d2 ? parseInt(d2, 10) : 3,
      targetType,
    });
  }

  /** 中文数字（用于抽取"2号主变"式实体名，不做 NLP 分词） */
  static isTypeNode(n) {
    return n.type.endsWith('类型') || n.type === '关系类型';
  }

  /** 自然语言式的缺陷溯源（供 Web 端"一句话查询"使用） */
  ask(question) {
    const g = this.graph;
    const devices = [...g.byType('变电设备'), ...g.byType('设备')]
      .filter((d) => d.label !== '变电设备');
    const hit = devices.find((d) => question.includes(d.label));
    if (!hit) {
      return { understood: false, answer: '未在问题中识别到知识库内的设备实体。', candidates: devices.map((d) => d.label) };
    }
    // 缺陷来源：设备直接结论 + 部件级诊断结论
    const pool = [
      ...g.out(hit.label, '存在缺陷'),
      ...g.out(hit.label, '包含部件').flatMap((p) => g.out(p.label, '已诊断缺陷')),
    ];
    const rank = (x) => (g.node(x.props.缺陷等级)?.props.严重度排序 ?? 9);    const uniq = [...new Map(pool.map((x) => [x.label, x])).values()].sort((a, b) => rank(a) - rank(b));
    if (!uniq.length) {
      return { understood: true, device: hit.label, answer: `实体 ${hit.label} 当前没有推理得到的缺陷结论。`, defects: [] };
    }
    const detail = uniq.map((d) => ({
      defect: d.label,
      level: d.props.缺陷等级 || '未定级',
      causes: g.out(d.label, '可能原因').map((c) => c.label),
      measures: g.out(d.label, '可能原因').flatMap((c) => g.out(c, '处置措施').map((m) => m.label)),
      verify: g.out(d.label, '验证手段').map((x) => x.label),
    }));
    const worst = detail[0];
    const answers = detail.map((d) =>
      `${hit.label} → 「${d.defect}」（${d.level}）：可能原因 ${d.causes.join('、') || '待查'}；处置建议 ${[...new Set(d.measures)].join('；') || '按规程处理'}` +
      (d.verify.length ? `；建议复测 ${d.verify.join('、')}` : ''));
    return {
      understood: true,
      device: hit.label,
      level: hit.props.缺陷等级 || worst.level,
      dgaCode: hit.props.三比值编码 || null,
      dgaFault: hit.props.DGA故障类型 || null,
      defects: detail,
      answer: answers.join('\n'),
      summary: `${hit.label} 共推理得到 ${detail.length} 项缺陷，最严重为「${worst.defect}」（${worst.level}）。`,
    };
  }
}

module.exports = { QueryEngine };
