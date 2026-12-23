'use strict';
/**
 * graph.js —— 属性图（Property Graph）知识表示与存储
 * 核心逻辑：以「节点 + 有向带标签的边 + 键值属性」三元结构表达知识，
 *          等价于 Neo4j 的数据模型，是工业界知识图谱的主流落地表示。
 */

let AUTO_ID = 0;

class KnowledgeGraph {
  constructor(name = 'substation-defect-kg') {
    this.name = name;
    this.nodes = new Map();   // id -> {id, type, label, props}
    this.edges = [];          // {id, from, to, rel, props}
    this._adjOut = new Map(); // id -> Set(edgeIndex)
    this._adjIn = new Map();
    this._labelIndex = new Map(); // label -> id（同名实体唯一）
    this._typeIndex = new Map();  // type -> Set(id)
  }

  /* ---------------------------- 写入 ---------------------------- */
  addNode(type, label, props = {}) {
    const exist = this._labelIndex.get(label);
    if (exist) return this.nodes.get(exist);
    const id = `N${++AUTO_ID}`;
    const node = { id, type, label, props: { ...props } };
    this.nodes.set(id, node);
    this._labelIndex.set(label, id);
    if (!this._typeIndex.has(type)) this._typeIndex.set(type, new Set());
    this._typeIndex.get(type).add(id);
    this._adjOut.set(id, new Set());
    this._adjIn.set(id, new Set());
    return node;
  }

  addEdge(fromLabel, rel, toLabel, props = {}) {
    const from = this._labelIndex.get(fromLabel);
    const to = this._labelIndex.get(toLabel);
    if (!from) throw new Error(`addEdge: 头实体不存在 -> ${fromLabel}`);
    if (!to) throw new Error(`addEdge: 尾实体不存在 -> ${toLabel}`);
    // 去重：同一 (头, 关系, 尾) 只保留一条，属性合并
    for (const idx of this._adjOut.get(from)) {
      const e = this.edges[idx];
      if (e.rel === rel && e.to === to) {
        Object.assign(e.props, props);
        return e;
      }
    }
    const edge = { id: `E${this.edges.length + 1}`, from, to, rel, props: { ...props } };
    this.edges.push(edge);
    const idx = this.edges.length - 1;
    this._adjOut.get(from).add(idx);
    this._adjIn.get(to).add(idx);
    return edge;
  }

  /* ---------------------------- 读取 ---------------------------- */
  node(label) {
    const id = this._labelIndex.get(label);
    return id ? this.nodes.get(id) : undefined;
  }
  byType(type) {
    return [...(this._typeIndex.get(type) || [])].map((id) => this.nodes.get(id));
  }
  types() {
    return [...this._typeIndex.keys()].map((t) => ({ type: t, count: this._typeIndex.get(t).size }));
  }
  relations() {
    const m = new Map();
    for (const e of this.edges) m.set(e.rel, (m.get(e.rel) || 0) + 1);
    return [...m.entries()].map(([rel, count]) => ({ rel, count })).sort((a, b) => b.count - a.count);
  }
  /** 出边邻居：labels -> node[] */
  out(label, rel = null) {
    const id = this._labelIndex.get(label);
    if (!id) return [];
    const res = [];
    for (const idx of this._adjOut.get(id)) {
      const e = this.edges[idx];
      if (rel && e.rel !== rel) continue;
      res.push(this.nodes.get(e.to));
    }
    return res;
  }
  /** 入边邻居 */
  in(label, rel = null) {
    const id = this._labelIndex.get(label);
    if (!id) return [];
    const res = [];
    for (const idx of this._adjIn.get(id)) {
      const e = this.edges[idx];
      if (rel && e.rel !== rel) continue;
      res.push(this.nodes.get(e.from));
    }
    return res;
  }
  edgesOf(label, dir = 'out') {
    const id = this._labelIndex.get(label);
    if (!id) return [];
    const set = dir === 'out' ? this._adjOut.get(id) : this._adjIn.get(id);
    return [...set].map((i) => this.edges[i]);
  }

  /* ---------------------- 多跳路径查询（核心） ---------------------- */
  /**
   * 变长路径查询：MATCH (a)-[r:rel*minLen..maxLen]->(b)
   * @returns {Array<{nodes:string[], rels:string[], length:number}>} 所有路径
   */
  matchPaths(fromLabel, pattern, opts = {}) {
    const { minLen = 1, maxLen = 3, limit = 500, distinctNode = true, targetLabel = null } = opts;
    const start = this._labelIndex.get(fromLabel);
    if (!start) return [];
    const results = [];
    const rels = Array.isArray(pattern) ? pattern : [pattern];

    const walk = (curId, nodePath, relPath, relIdx) => {
      if (results.length >= limit) return;
      const r = rels[Math.min(relIdx, rels.length - 1)];
      for (const idx of this._adjOut.get(curId)) {
        const e = this.edges[idx];
        if (e.rel !== r) continue;
        if (distinctNode && nodePath.includes(e.to)) continue;
        const np = [...nodePath, e.to];
        const rp = [...relPath, e.rel];
        const len = rp.length;
        const endOk = !targetLabel || this.nodes.get(e.to).label === targetLabel;
        if (len >= minLen && endOk) {
          results.push({ nodes: np, rels: rp, length: len });
          if (results.length >= limit) return;
        }
        if (len < maxLen) walk(e.to, np, rp, relIdx + 1);
      }
    };
    walk(start, [start], [], 0);
    return results;
  }

  /** 最短路径（BFS，边数最少），返回节点与关系序列 */
  shortestPath(fromLabel, toLabel) {
    const s = this._labelIndex.get(fromLabel);
    const t = this._labelIndex.get(toLabel);
    if (!s || !t) return null;
    const prev = new Map([[s, null]]);
    const queue = [s];
    while (queue.length) {
      const cur = queue.shift();
      if (cur === t) break;
      for (const idx of this._adjOut.get(cur)) {
        const e = this.edges[idx];
        if (prev.has(e.to)) continue;
        prev.set(e.to, { from: cur, rel: e.rel });
        queue.push(e.to);
      }
    }
    if (!prev.has(t)) return null;
    const nodes = [];
    const rels = [];
    let cur = t;
    while (cur) {
      nodes.unshift(cur);
      const p = prev.get(cur);
      if (p) { rels.unshift(p.rel); cur = p.from; } else cur = null;
    }
    return { nodes, rels, length: rels.length };
  }

  /** k 跳邻域子图（用于可视化局部展开） */
  neighborhood(label, hops = 2) {
    const root = this._labelIndex.get(label);
    if (!root) return { nodes: [], edges: [] };
    const seen = new Set([root]);
    let frontier = [root];
    const usedEdges = new Set();
    for (let h = 0; h < hops; h++) {
      const next = [];
      for (const id of frontier) {
        for (const idx of this._adjOut.get(id)) {
          const e = this.edges[idx];
          usedEdges.add(idx);
          if (!seen.has(e.to)) { seen.add(e.to); next.push(e.to); }
        }
        for (const idx of this._adjIn.get(id)) {
          const e = this.edges[idx];
          usedEdges.add(idx);
          if (!seen.has(e.from)) { seen.add(e.from); next.push(e.from); }
        }
      }
      frontier = next;
      if (!frontier.length) break;
    }
    return {
      nodes: [...seen].map((id) => this.nodes.get(id)),
      edges: [...usedEdges].map((i) => this.edges[i]),
    };
  }

  /* --------------------- 简单模式匹配引擎 --------------------- */
  /**
   * query(pattern)：支持
   *   ['?d', '导致', '?c']            变量三元组匹配
   *   [{ s:'?d', rel:'导致', o:'?c' }]
   *   { select:['?c'], where:[...], filter:(b)=>bool }
   */
  query(input) {
    const q = Array.isArray(input) ? { select: null, where: input, filter: null } : input;
    const where = q.where.map((t) =>
      Array.isArray(t) ? { s: t[0], rel: t[1], o: t[2] } : t
    );
    let bindings = [{}];

    for (const term of where) {
      const next = [];
      for (const b of bindings) {
        const resolve = (tok) => {
          if (typeof tok !== 'string') return tok;
          if (tok.startsWith('?')) return b[tok] !== undefined ? b[tok] : null; // null = 未绑定
          return this._labelIndex.get(tok) || tok;
        };
        const sv = resolve(term.s);
        const ov = resolve(term.o);
        let candidates;
        if (sv) candidates = this.edgesOf(this.nodes.get(sv).label, 'out');
        else candidates = this.edges;

        for (const e of candidates) {
          if (term.rel && term.rel !== '*' && e.rel !== term.rel) continue;
          if (sv && e.from !== sv) continue;
          if (ov && e.to !== ov) continue;
          const nb = { ...b };
          let ok = true;
          const bind = (tok, val) => {
            if (typeof tok !== 'string' || !tok.startsWith('?')) return true;
            if (nb[tok] === undefined) nb[tok] = val;
            else if (nb[tok] !== val) ok = false;
            return ok;
          };
          bind(term.s, e.from);
          bind(term.o, e.to);
          if (ok) next.push(nb);
        }
      }
      bindings = next;
      if (!bindings.length) break;
    }

    if (q.filter) bindings = bindings.filter((b) => q.filter(b, this));
    const select = q.select || [...new Set(where.flatMap((t) => [t.s, t.o]).filter((s) => typeof s === 'string' && s.startsWith('?')))];
    return bindings.map((b) => {
      const row = {};
      for (const v of select) {
        const id = b[v];
        row[v] = this.nodes.has(id) ? this.nodes.get(id).label : id;
      }
      return row;
    });
  }

  /* ---------------------------- 统计 ---------------------------- */
  stats() {
    return {
      name: this.name,
      nodes: this.nodes.size,
      edges: this.edges.length,
      types: this.types(),
      relations: this.relations(),
    };
  }

  toJSON() {
    return {
      name: this.name,
      nodes: [...this.nodes.values()],
      edges: this.edges,
    };
  }
}

module.exports = { KnowledgeGraph };
