'use strict';
/**
 * rdf.js —— RDF 三元组知识表示（W3C 语义网标准表示法）
 * 核心逻辑：知识 = 一组 (主语, 谓语, 宾语) 三元组；节点属性显式化为三元组，
 *          可附带 rdfs:subClassOf / rdfs:subPropertyOf 公理，支持基于公理的蕴含推理。
 */

const RDF = 'http://www.w3.org/1999/02/22-rdf-syntax-ns#';
const RDFS = 'http://www.w3.org/2000/01/rdf-schema#';
const XSD = 'http://www.w3.org/2001/XMLSchema#';

class TripleStore {
  constructor() {
    /** 三元组以 "s|p|o" 字符串为主键，o 用 {lit:value} 形式标注字面量 */
    this.triples = new Set();
    this.index = { sp: new Map(), po: new Map(), os: new Map() };
    this.namespaces = { rdf: RDF, rdfs: RDFS, xsd: XSD, kg: 'http://example.org/substation-kg#' };
  }

  /** 展开前缀，如 kg:变压器 -> http://.../substation-kg#变压器 */
  expand(term) {
    if (typeof term !== 'string') return term;
    const m = /^([a-zA-Z]+):(.+)$/.exec(term);
    if (m && this.namespaces[m[1]] !== undefined) return this.namespaces[m[1]] + m[2];
    return term;
  }

  add(s, p, o, { literal = false } = {}) {
    const S = this.expand(s), P = this.expand(p);
    const O = literal ? { lit: o } : this.expand(o);
    const key = `${S}|${P}|${typeof O === 'string' ? O : JSON.stringify(O)}`;
    if (this.triples.has(key)) return false;
    this.triples.add(key);
    const push = (map, k, v) => {
      if (!map.has(k)) map.set(k, new Set());
      map.get(k).add(v);
    };
    push(this.index.sp, `${S}|${P}`, key);
    push(this.index.po, `${P}|${typeof O === 'string' ? O : JSON.stringify(O)}`, key);
    push(this.index.os, `${typeof O === 'string' ? O : JSON.stringify(O)}|${P}`, key);
    return true;
  }

  addAll(list) {
    let n = 0;
    for (const t of list) if (this.add(t[0], t[1], t[2], { literal: t[3] })) n++;
    return n;
  }

  parse(key) {
    const [S, P, O] = key.split('|');
    let obj;
    try { obj = O.startsWith('{') ? JSON.parse(O) : O; } catch { obj = O; }
    return { s: S, p: P, o: obj };
  }

  all() { return [...this.triples].map((k) => this.parse(k)); }

  /** 模式匹配：任一位置可为 null（通配） */
  match(s, p, o) {
    const S = s ? this.expand(s) : null;
    const P = p ? this.expand(p) : null;
    const O = o ? (o.startsWith('"') || o.startsWith('{') ? o : this.expand(o)) : null;
    const res = [];
    for (const k of this.triples) {
      const t = this.parse(k);
      if (S && t.s !== S) continue;
      if (P && t.p !== P) continue;
      if (O) {
        const ov = typeof t.o === 'string' ? t.o : JSON.stringify(t.o);
        if (ov !== O) continue;
      }
      res.push(t);
    }
    return res;
  }

  /** 取某主语的全部属性（节点 -> 键值对） */
  propertiesOf(subject) {
    const S = this.expand(subject);
    const out = {};
    for (const t of this.all()) {
      if (t.s !== S) continue;
      const p = t.p.replace(this.namespaces.kg, '');
      const v = typeof t.o === 'object' ? t.o.lit : t.o.replace(this.namespaces.kg, '');
      if (p.startsWith('type') && p !== 'type') continue;
      out[p] = v;
    }
    return out;
  }

  /* --------------- 基于 RDFS 公理的简单蕴含推理 --------------- */
  /**
   * 支持三类公理（TBox），用前向链计算 ABox 的蕴含闭包：
   *   1) rdfs:subClassOf        子类实例 -> 赋予父类类型
   *   2) rdfs:subPropertyOf     子属性三元组 -> 生成父属性三元组
   *   3) rdfs:domain / range    由三元组反推主语/宾语类型
   */
  materialize(maxRounds = 5) {
    const trace = [];
    let round = 0, added = 0;
    do {
      round++;
      let n = 0;
      const subClass = this.all().filter((t) => t.p === RDFS + 'subClassOf');
      const subProp = this.all().filter((t) => t.p === RDFS + 'subPropertyOf');
      const domain = this.all().filter((t) => t.p === RDFS + 'domain');
      const range = this.all().filter((t) => t.p === RDFS + 'range');

      // (1) 类型继承
      for (const t of this.all()) {
        if (t.p !== RDF + 'type' || typeof t.o !== 'string') continue;
        for (const ax of subClass) {
          if (ax.s !== t.o) continue;
          if (this.add(t.s, RDF + 'type', ax.o)) {
            n++;
            trace.push({ rule: 'subClassOf', subject: t.s, conclusion: `${ax.o.replace(this.namespaces.kg, '')}` });
          }
        }
      }
      // (2) 属性继承
      for (const t of this.all()) {
        for (const ax of subProp) {
          if (ax.s !== t.p) continue;
          if (this.add(t.s, ax.o, typeof t.o === 'object' ? t.o.lit : t.o, { literal: typeof t.o === 'object' })) n++;
        }
      }
      // (3) domain / range 反推类型
      for (const t of this.all()) {
        for (const ax of domain) {
          if (ax.s === t.p && this.add(t.s, RDF + 'type', ax.o)) n++;
        }
        if (typeof t.o === 'string') {
          for (const ax of range) {
            if (ax.s === t.p && this.add(t.o, RDF + 'type', ax.o)) n++;
          }
        }
      }
      added += n;
      trace.push({ round, newTriples: n });
      if (n === 0) break;
    } while (round < maxRounds);
    return { rounds: round, addedTriples: added, trace };
  }

  stats() {
    const preds = new Map();
    let types = 0;
    for (const k of this.triples) {
      const t = this.parse(k);
      preds.set(t.p, (preds.get(t.p) || 0) + 1);
      if (t.p === RDF + 'type') types++;
    }
    return {
      triples: this.triples.size,
      typeAssertions: types,
      predicates: [...preds.entries()].map(([p, c]) => ({ predicate: p.replace(this.namespaces.kg, '').replace(RDF, 'rdf:').replace(RDFS, 'rdfs:'), count: c })),
    };
  }

  toTurtle(limit = 0) {
    const lines = [];
    const all = this.all();
    const list = limit > 0 ? all.slice(0, limit) : all;
    for (const t of list) {
      const short = (x) => (typeof x === 'string' ? x.replace(this.namespaces.kg, 'kg:').replace(RDF, 'rdf:').replace(RDFS, 'rdfs:') : `"${x.lit}"`);
      lines.push(`${short(t.s)} ${short(t.p)} ${short(t.o)} .`);
    }
    return lines.join('\n');
  }
}

/**
 * 属性图 -> RDF 三元组 的等价变换（说明两种表示的可互译性）
 *   节点:   kg:实体 rdf:type kg:类型 ; kg:属性 "值"
 *   边:     kg:头 kg:关系 kg:尾 ; 边属性 kg:关系_属性 "值"
 *   本体:   kg:子类 rdfs:subClassOf kg:父类
 */
function fromPropertyGraph(g, ontology = {}) {
  const store = new TripleStore();
  const enc = (s) => `kg:${String(s).replace(/[^\u4e00-\u9fa5A-Za-z0-9_]/g, '_')}`;
  for (const n of g.nodes.values()) {
    store.add(enc(n.label), 'rdf:type', enc(n.type));
    for (const [k, v] of Object.entries(n.props)) {
      store.add(enc(n.label), enc(`属性_${k}`), String(v), { literal: typeof v !== 'string' });
    }
  }
  for (const e of g.edges) {
    const s = g.nodes.get(e.from).label;
    const o = g.nodes.get(e.to).label;
    store.add(enc(s), enc(e.rel), enc(o));
    for (const [k, v] of Object.entries(e.props)) {
      store.add(enc(o), enc(`边属性_${e.rel}_${k}`), String(v), { literal: true });
    }
  }
  for (const [sub, sup] of Object.entries(ontology)) {
    store.add(enc(sub), 'rdfs:subClassOf', enc(sup));
  }
  return store;
}

module.exports = { TripleStore, fromPropertyGraph, RDF, RDFS, XSD };
