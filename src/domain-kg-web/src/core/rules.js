'use strict';
/**
 * rules.js —— 产生式规则（Production Rule）知识表示与前向/后向链推理机
 *
 * 知识表示：IF <条件> THEN <结论/动作>
 *   条件层：图模式匹配 匹配(?a,关系,?b) 与 数值/字符串/类型约束 的混合逻辑式，
 *           并可内嵌"查表"式知识（如 DGA 三比值编码表存放在图谱中，由规则查询）。
 *   动作层：在图中断言新事实（新边/新属性/新结论）——即"知识增强"。
 * 推理机制：① 前向链（数据驱动）：每轮重新匹配议程，冲突消解顺序 =
 *              条件数(特异性) > priority > 规则 id；② 后向链（目标驱动）：证明树。
 */

/* ============================ 1. 条件表达式解析 ============================ */
/**
 * 语法示例：
 *   匹配(?设备, 包含部件, ?部件)
 *   类型(?设备) = "电力变压器"
 *   属性(?套管, 状态) = "异常"
 *   数值(属性(?油样, 乙炔)) >= 5
 *   包含(属性(?套管, 现象), "破损")
 *   可达(?设备, 包含部件, ?部件, 3)
 *   A 且 B / A 或 B / 非 A / ( A )
 */
const FUNC_NAMES = new Set(['匹配', '类型', '属性', '数值', '包含', '可达',
  '比值', '区间编码', '区间查询', '温差', '排序', '拼接']);

function tokenize(src) {
  const tokens = [];
  const re = /\s*(>=|<=|!=|=|>|<|\(|\)|,|\?[A-Za-z_\u4e00-\u9fa5][\w\u4e00-\u9fa5]*|且|或|非|"[^"]*"|-?\d+(?:\.\d+)?|[A-Za-z_\u4e00-\u9fa5][\w\u4e00-\u9fa5:.\-#]*)/g;
  let m, last = 0;
  while ((m = re.exec(src)) !== null) {
    const gap = src.slice(last, m.index);
    if (gap.trim()) throw new Error(`条件表达式无法识别: "${gap}" （源: ${src}）`);
    tokens.push(m[1]);
    last = re.lastIndex;
  }
  if (src.slice(last).trim()) throw new Error(`条件表达式尾部无法解析: "${src.slice(last)}"`);
  return tokens;
}

function parseCondition(src) {
  const tokens = tokenize(src);
  let pos = 0;
  const peek = () => tokens[pos];
  const eat = (t) => (tokens[pos] === t ? (pos++, true) : false);

  function parseValue() {
    const t = tokens[pos++];
    if (t === undefined) throw new Error('表达式意外结束');
    if (FUNC_NAMES.has(t) && peek() === '(') { pos--; return parsePrimary(); }
    if (/^-?\d+(\.\d+)?$/.test(t)) return { kind: 'num', value: parseFloat(t) };
    if (t.startsWith('"')) return { kind: 'str', value: t.slice(1, -1) };
    if (t.startsWith('?')) return { kind: 'var', name: t };
    return { kind: 'str', value: t };
  }

  function parsePrimary() {
    if (eat('(')) {
      const n = parseOr();
      if (!eat(')')) throw new Error('括号不匹配');
      return n;
    }
    const name = tokens[pos++];
    if (!FUNC_NAMES.has(name)) throw new Error(`未知条件函数: ${name}`);
    if (!eat('(')) throw new Error(`期望 "(" ，得到 "${peek()}"`);
    const args = [];
    while (!eat(')')) {
      if (args.length && !eat(',')) throw new Error('函数参数缺少逗号');
      args.push(parseValue());
    }
    let cmp = null, rhs = null;
    if (['>=', '<=', '!=', '=', '>', '<'].includes(peek())) {
      cmp = tokens[pos++];
      rhs = parseValue();
    }
    return { op: 'call', name, args, cmp, rhs };
  }
  function parseNot() { return eat('非') ? { op: 'not', node: parseNot() } : parsePrimary(); }
  function parseAnd() { let l = parseNot(); while (eat('且')) l = { op: 'and', left: l, right: parseNot() }; return l; }
  function parseOr() { let l = parseAnd(); while (eat('或')) l = { op: 'or', left: l, right: parseAnd() }; return l; }

  const ast = parseOr();
  if (pos !== tokens.length) throw new Error(`条件表达式存在多余记号: ${tokens.slice(pos).join(' ')}`);
  return ast;
}

/* ============================ 2. 条件求值 ============================ */
function resolveArg(arg, binding, graph) {
  if (arg === undefined || arg === null) return undefined;
  if (arg.kind === 'num' || arg.kind === 'str') return arg.value;
  if (arg.kind === 'var') return binding[arg.name];
  if (arg.op === 'call') return evalCall(arg, binding, graph).value;
  return undefined;
}

/**
 * 把一个候选值绑定到若干变量参数上，返回新的绑定数组
 * 未绑定的变量被赋值；已绑定且值相同则保持；已绑定但值不同则丢弃（失败）
 */
function bindVars(args, value, base) {
  const out = [];
  const rec = (i, acc) => {
    if (i >= args.length) { out.push(acc); return; }
    const a = args[i];
    if (a && a.kind === 'var') {
      if (acc[a.name] === undefined) rec(i + 1, { ...acc, [a.name]: value });
      else if (acc[a.name] === value) rec(i + 1, acc);
    } else rec(i + 1, acc);
  };
  rec(0, base);
  return out;
}

/** 求值一个原子条件，返回 { ok, value, states }（states = 满足条件后的绑定数组） */
function evalCall(node, binding, graph) {
  const val = (i) => resolveArg(node.args[i], binding, graph);
  const raw = (i) => node.args[i];

  switch (node.name) {
    case '匹配': {
      // 语义：(?a)-[rel]->(?b)；?a 未绑定时枚举全图节点，?b 未绑定时枚举全部可达终点
      const sTok = raw(0), rTok = raw(1), oTok = raw(2);
      const rels = String(rTok.value).split('|');
      const sBound = sTok.kind === 'var' ? binding[sTok.name] : sTok.value;
      const oBound = oTok.kind === 'var' ? binding[oTok.name] : oTok.value;
      const starts = sBound !== undefined ? [sBound] : [...graph.nodes.values()].map((n) => n.label);
      const hits = [];
      for (const st of starts) {
        for (const r of rels) {
          for (const p of graph.matchPaths(st, r, { minLen: 1, maxLen: 1, limit: 500, distinctNode: false })) {
            const endLabel = graph.nodes.get(p.nodes[p.nodes.length - 1]).label;
            if (oBound !== undefined && oBound !== endLabel) continue;
            hits.push({ s: st, o: endLabel });
            if (hits.length >= 3000) break;
          }
        }
      }
      if (!hits.length) return { ok: false, states: [] };
      let states = [];
      for (const h of hits) {
        for (const b1 of bindVars([sTok], h.s, binding)) states.push(...bindVars([oTok], h.o, b1));
      }
      return { ok: states.length > 0, value: true, states };
    }
    case '可达': {
      const sTok = raw(0), rTok = raw(1), oTok = raw(2);
      const sBound = sTok.kind === 'var' ? binding[sTok.name] : sTok.value;
      const oBound = oTok.kind === 'var' ? binding[oTok.name] : oTok.value;
      if (sBound === undefined && oBound === undefined) {
        throw new Error('可达(): 起点与终点不能同时为未绑定变量');
      }
      const hops = raw(3) ? resolveArg(raw(3), binding, graph) : 2;
      const starts = sBound !== undefined ? [sBound] : [...graph.nodes.values()].map((n) => n.label);
      const hits = [];
      for (const st of starts) {
        for (const r of rels) {
          for (const p of graph.matchPaths(st, r, { minLen: 1, maxLen: hops, limit: 500, distinctNode: true })) {
            const endLabel = graph.nodes.get(p.nodes[p.nodes.length - 1]).label;
            if (oBound !== undefined && oBound !== endLabel) continue;
            hits.push({ s: st, o: endLabel, path: p });
            if (hits.length >= 3000) break;
          }
        }
      }
      if (!hits.length) return { ok: false, states: [] };
      let states = [];
      for (const h of hits) {
        for (const b1 of bindVars([sTok], h.s, binding)) states.push(...bindVars([oTok], h.o, b1));
      }
      return { ok: states.length > 0, value: true, states };
    }
    case '类型': {
      const n = graph.node(val(0));
      return { ok: n !== undefined, value: n ? n.type : undefined, states: [binding] };
    }
    case '属性': {
      const n = graph.node(val(0));
      if (!n) return { ok: false, states: [] };
      const keyTok = raw(1);
      // 情形一：属性名以变量给出 → 枚举该实体的属性键（键值对枚举）
      if (keyTok && keyTok.kind === 'var') {
        const boundKey = binding[keyTok.name];
        const keys = boundKey !== undefined ? [boundKey] : Object.keys(n.props);
        const states = [];
        for (const k of keys) {
          if (!Object.prototype.hasOwnProperty.call(n.props, k)) continue;
          states.push(...bindVars([keyTok], k, binding));
        }
        return { ok: states.length > 0, value: states.length ? n.props[states[0][keyTok.name]] : undefined, states };
      }
      const key = val(1);
      if (key === '类型') return { ok: true, value: n.type, states: [binding] };
      if (key === '名称') return { ok: true, value: n.label, states: [binding] };
      const has = Object.prototype.hasOwnProperty.call(n.props, key);
      return { ok: has, value: n.props[key], states: has ? [binding] : [] };
    }
    case '数值': {
      const v = val(0);
      const n = typeof v === 'number' ? v : parseFloat(v);
      return { ok: Number.isFinite(n), value: Number.isFinite(n) ? n : undefined, states: [binding] };
    }
    case '包含': {
      const hay = val(0), needle = val(1);
      const ok = hay !== undefined && needle !== undefined && String(hay).includes(String(needle));
      return { ok, value: ok, states: ok ? [binding] : [] };
    }
    case '比值': {
      const num = val(0), den = val(1);
      const a = typeof num === 'number' ? num : parseFloat(num);
      const b = typeof den === 'number' ? den : parseFloat(den);
      if (!Number.isFinite(a) || !Number.isFinite(b) || b === 0) return { ok: false, states: [] };
      return { ok: true, value: +(a / b).toFixed(4), states: [binding] };
    }
    case '区间编码': {
      // 区间编码(?比值项, ?数值, ?编码)：在图谱的"比值区间"中查出该数值落入区间的编码并绑定 ?编码
      const ratioName = val(0);
      const v = typeof val(1) === 'number' ? val(1) : parseFloat(val(1));
      if (!Number.isFinite(v) || !graph.node(ratioName)) return { ok: false, states: [] };
      const bands = graph.out(ratioName, '包含区间')
        .filter((band) => v >= band.props.下限 && v < band.props.上限);
      if (!bands.length) return { ok: false, states: [] };
      let states = [];
      for (const band of bands) states.push(...bindVars([raw(2)], String(band.props.编码), binding));
      return { ok: states.length > 0, value: String(bands[0].props.编码), states };
    }
    case '区间查询': {
      // 区间查询(?规则, ?属性, ?值, ?编码组合)：按属性值（如含气量）筛选编码组合并绑定 ?编码组合
      const ruleName = val(0), propName = val(1);
      const v = typeof val(2) === 'number' ? val(2) : parseFloat(val(2));
      if (!Number.isFinite(v)) return { ok: false, states: [] };
      const combos = graph.out(ruleName, '包含编码组合').filter((combo) => {
        const lo = combo.props[`${propName}下限`], hi = combo.props[`${propName}上限`];
        return lo !== undefined && v >= lo && v < hi;
      });
      if (!combos.length) return { ok: false, states: [] };
      let states = [];
      for (const combo of combos) states.push(...bindVars([raw(3)], combo.label, binding));
      return { ok: states.length > 0, value: combos[0].props.编码, states };
    }
    case '拼接': {
      // 拼接(?a, ?b, ?c)：把多个值按顺序连接（用于"编码三位数字 → 编码串"的精确比较）
      const parts = node.args.map((a) => resolveArg(a, binding, graph));
      if (parts.some((x) => x === undefined || x === null)) return { ok: false, states: [] };
      return { ok: true, value: parts.join(' '), states: [binding] };
    }
    case '温差': {
      // 温差(?部件, ?测量属性, ?基准属性)：返回测量值与基准值之差
      const n = graph.node(val(0));
      if (!n) return { ok: false, states: [] };
      const m = parseFloat(n.props[val(1)]);
      const base = parseFloat(n.props[val(2)]);
      if (!Number.isFinite(m) || !Number.isFinite(base)) return { ok: false, states: [] };
      return { ok: true, value: +(m - base).toFixed(2), states: [binding] };
    }
    case '排序': {
      const level = graph.node(String(val(0)));
      if (!level) return { ok: false, states: [] };
      const rank = level.props.严重度排序;
      return { ok: rank !== undefined, value: rank, states: rank !== undefined ? [binding] : [] };
    }
    default:
      throw new Error(`未知条件函数: ${node.name}`);
  }
}

/** 判断一个值能否安全地按数值比较（排除 "1 0 2" 这类含空格的编码串被 parseFloat 截断） */
function asNumber(v) {
  if (typeof v === 'number') return Number.isFinite(v) ? v : null;
  if (typeof v !== 'string') return null;
  const s = v.trim();
  if (!/^[+-]?(\d+(\.\d+)?|\.\d+)([eE][+-]?\d+)?$/.test(s)) return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
}

function compare(cmp, left, right) {
  const ln = asNumber(left);
  const rn = asNumber(right);
  const numeric = ln !== null && rn !== null;
  switch (cmp) {
    case '=': return numeric ? ln === rn : String(left) === String(right);
    case '!=': return numeric ? ln !== rn : String(left) !== String(right);
    case '>': return numeric ? ln > rn : String(left) > String(right);
    case '>=': return numeric ? ln >= rn : String(left) >= String(right);
    case '<': return numeric ? ln < rn : String(left) < String(right);
    case '<=': return numeric ? ln <= rn : String(left) <= String(right);
  }
  return false;
}

/** 求值条件 AST，返回满足条件的绑定数组（bindings） */
function evalNode(node, binding, graph) {
  if (node.op === 'and') {
    const states = expandAnd(node, binding, graph);
    return states.length ? states : null;
  }
  if (node.op === 'or') {
    const l = evalNode(node.left, binding, graph);
    if (l) return l;
    return evalNode(node.right, binding, graph);
  }
  if (node.op === 'not') {
    const r = evalNode(node.node, binding, graph);
    return r ? null : [binding];
  }
  // 原子：evalCall 负责完成变量绑定扩散（返回 states）
  const res = evalCall(node, binding, graph);
  if (!res.ok) return null;

  // 形如「函数(...) = ?变量」：把函数结果绑定到变量（计算结果并命名）
  if (node.cmp === '=' && node.rhs && node.rhs.kind === 'var' && binding[node.rhs.name] === undefined) {
    const states = [];
    for (const b of res.states || [binding]) states.push(...bindVars([node.rhs], res.value, b));
    return states.length ? states : null;
  }

  if (node.cmp) {
    if (!compare(node.cmp, res.value, resolveArg(node.rhs, binding, graph))) return null;
  }
  return res.states || [binding];
}

function expandAnd(node, binding, graph) {
  const left = evalNode(node.left, binding, graph);
  if (!left) return [];
  let out = [];
  for (const b of left) {
    const r = evalNode(node.right, b, graph);
    if (r) out.push(...r);
  }
  const seen = new Set();
  const uniq = [];
  for (const b of out) {
    const k = JSON.stringify(Object.entries(b).sort());
    if (!seen.has(k)) { seen.add(k); uniq.push(b); }
  }
  return uniq;
}

/* ============================ 3. 推理机 ============================ */
class RuleEngine {
  constructor(graph, rules) {
    this.graph = graph;
    this.rules = rules.map((r) => {
      const ast = typeof r.when === 'string' ? parseCondition(r.when) : r.when;
      return { ...r, ast, specificity: countAtoms(ast) };
    });
    this.maxRounds = 12;
  }

  /** 找出使某条规则成立的全部变量绑定 */
  activate(rule, binding = {}) {
    return evalNode(rule.ast, binding, this.graph) || [];
  }

  /** 后置动作：把规则的结论写入知识图（知识增强） */
  apply(rule, binding, { dryRun = false } = {}) {
    const g = this.graph;
    const record = {
      rule: rule.id, category: rule.category || '', description: rule.description,
      binding: { ...binding }, asserted: [], conclusions: [],
    };
    for (const act of rule.then) {
      switch (act.op) {
        case 'addEdge': {
          const s = resolvePlain(act.s, binding);
          const o = resolvePlain(act.o, binding);
          if (!s || !o || !g.node(s) || !g.node(o)) break;
          if (g.out(s, act.rel).some((n) => n.label === o)) break;
          if (!dryRun) g.addEdge(s, act.rel, o, act.props ? mapProps(act.props, binding) : {});
          record.asserted.push({ type: 'edge', s, rel: act.rel, o });
          break;
        }
        case 'setProp': {
          const target = resolvePlain(act.target, binding);
          const node = g.node(target);
          if (!node) break;
          const value = resolvePlain(act.value, binding);
          if (node.props[act.key] === value) break;
          if (!dryRun) node.props[act.key] = value;
          record.asserted.push({ type: 'prop', target, key: act.key, value });
          break;
        }
        case 'retract': {
          // 知识图修订：撤回（删除）一条已断言的关系，用于解决结论冗余/优先级覆盖
          const s = resolvePlain(act.s, binding);
          const o = resolvePlain(act.o, binding);
          if (!s || !o) break;
          const before = g.edges.length;
          if (!dryRun) {
            g.edges = g.edges.filter((e) => !(g.nodes.get(e.from).label === s && e.rel === act.rel && g.nodes.get(e.to).label === o));
            for (const map of [g._adjOut, g._adjIn]) for (const set of map.values()) set.clear();
            g.edges.forEach((e, i) => { g._adjOut.get(e.from).add(i); g._adjIn.get(e.to).add(i); });
          }
          if (before !== g.edges.length || dryRun) record.asserted.push({ type: 'retract', s, rel: act.rel, o });
          break;
        }
        case 'conclude': {
          const text = String(act.template).replace(/\{([^}]+)\}/g, (_, expr) => {
            const e = expr.trim();
            const v = resolveActionTerm(e, binding);
            return v === undefined ? e : String(v);
          });
          record.conclusions.push(text);
          break;
        }
      }
    }
    return record;
  }

  /** 前向链推理主循环 */
  run({ maxRounds = this.maxRounds, onRound = null, target = null } = {}) {
    const t0 = process.hrtime.bigint();
    const fired = new Set();
    const log = [];
    const rounds = [];
    let round = 0;

    while (round < maxRounds) {
      round++;
      const agenda = [];
      for (const rule of this.rules) {
        if (target && rule.id !== target) continue;
        for (const b of this.activate(rule)) {
          const key = `${rule.id}#${JSON.stringify(Object.entries(b).sort())}`;
          if (fired.has(key)) continue;
          agenda.push({ rule, binding: b, key });
        }
      }
      if (!agenda.length) { rounds.push({ round, agenda: 0, fired: 0, note: '议程为空，推理终止' }); break; }

      agenda.sort((a, b) =>
        b.rule.specificity - a.rule.specificity ||
        (b.rule.priority || 0) - (a.rule.priority || 0) ||
        (a.rule.id < b.rule.id ? -1 : 1));

      let firedThisRound = 0;
      for (const item of agenda) {
        if (fired.has(item.key)) continue;
        fired.add(item.key);
        const rec = this.apply(item.rule, item.binding);
        if (!rec.asserted.length && !rec.conclusions.length) continue;
        rec.round = round;
        rec.specificity = item.rule.specificity;
        rec.priority = item.rule.priority || 0;
        log.push(rec);
        firedThisRound++;
      }
      rounds.push({ round, agenda: agenda.length, fired: firedThisRound });
      if (onRound) onRound(round, log);
    }

    const t1 = process.hrtime.bigint();
    return {
      rounds,
      ruleFirings: log,
      derivedFacts: log.reduce((s, l) => s + l.asserted.length, 0),
      conclusions: log.flatMap((l) => l.conclusions),
      timeMs: Number(t1 - t0) / 1e6,
      maxRoundsReached: round >= maxRounds,
    };
  }

  /**
   * 后向链（目标驱动）证明：给定"目标事实"，递归寻找能推出它的规则及其子目标
   * 本实现按规则粒度展开证明树（不修改知识图），用于展示两种推理方向的差别。
   */
  prove(goal, maxDepth = 5) {
    const visited = new Set();
    const search = (goalText, depth) => {
      if (depth > maxDepth) return null;
      const hits = [];
      for (const rule of this.rules) {
        const text = (rule.conclusionTemplates || []).find((t) => t.includes(goalText));
        if (!text) continue;
        if (visited.has(`${rule.id}@${depth}`)) continue;
        visited.add(`${rule.id}@${depth}`);
        const states = this.activate(rule);
        if (!states.length) continue;
        const b = states[0];
        const subGoals = [];
        for (const atom of flattenAtoms(rule.ast)) {
          if (atom.name === '匹配' || atom.name === '可达') {
            const label = `${atom.args.map((a) => a.value || a.name).join(' ')}`;
            const resolved = label.replace(/\?\w+/g, (v) => b[v] || v);
            subGoals.push({ text: resolved, rule: null });
          }
        }
        hits.push({
          rule: rule.id, description: rule.description, binding: b,
          conditions: subGoals, matchedBy: text, depth,
        });
      }
      return hits.length ? hits[0] : null;
    };
    const node = search(goal, 0);
    return { goal, proved: !!node, proof: node, searchedRules: this.rules.length, maxDepth };
  }

  stats() {
    const byCat = new Map();
    for (const r of this.rules) byCat.set(r.category || '未分类', (byCat.get(r.category || '未分类') || 0) + 1);
    return {
      rules: this.rules.length,
      byCategory: [...byCat.entries()].map(([category, count]) => ({ category, count })),
      avgConditions: +(this.rules.reduce((s, r) => s + r.specificity, 0) / this.rules.length).toFixed(2),
    };
  }
}

/** 取值用：只做变量替换，不加任何装饰（用于 addEdge / setProp 等写入操作） */
function resolvePlain(term, binding) {
  if (term === undefined || term === null) return undefined;
  if (typeof term === 'string') {
    const m = /^\{(\?\w+)\}$/.exec(term.trim());
    if (m) return binding[m[1]];
    if (term.startsWith('?')) {
      const v = binding[term];
      return v === undefined ? term : v;
    }
    return term;
  }
  return term;
}

/** 展示用：未绑定变量加「」标记，便于阅读推理结论 */
function resolveActionTerm(term, binding) {
  if (term === undefined || term === null) return undefined;
  if (typeof term === 'string') {
    const m = /^\{(\?\w+)\}$/.exec(term.trim());
    if (m) return binding[m[1]] === undefined ? m[1] : String(binding[m[1]]);
    if (term.startsWith('?')) {
      const v = binding[term];
      return v === undefined ? term : `「${v}」`;
    }
    return term;
  }
  return term;
}
function mapProps(props, binding) {
  const out = {};
  for (const [k, v] of Object.entries(props)) out[k] = resolveActionTerm(v, binding);
  return out;
}
function countAtoms(node) {
  if (!node) return 0;
  if (node.op === 'and' || node.op === 'or') return countAtoms(node.left) + countAtoms(node.right);
  if (node.op === 'not') return countAtoms(node.node);
  return 1;
}
function flattenAtoms(node, acc = []) {
  if (!node) return acc;
  if (node.op === 'and' || node.op === 'or') { flattenAtoms(node.left, acc); flattenAtoms(node.right, acc); return acc; }
  if (node.op === 'not') return flattenAtoms(node.node, acc);
  acc.push(node);
  return acc;
}

module.exports = { RuleEngine, parseCondition, evalNode, evalCall };
