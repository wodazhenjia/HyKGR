/* Web 前端：知识图谱可视化 + 推理过程演示（零依赖，手写 SVG 力导向布局） */
'use strict';
const $ = (s) => document.querySelector(s);
const api = async (url, body) => {
  const r = await fetch(url, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
  return r.json();
};
const esc = (s) => String(s === undefined || s === null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const levelPill = (lv) => {
  const c = lv === '危急缺陷' ? 'c1' : lv === '严重缺陷' ? 'c2' : lv === '一般缺陷' ? 'c3' : '';
  return `<span class="pill ${c}">${esc(lv || '—')}</span>`;
};

/* ------------------------------ 导航 ------------------------------ */
function activateView(id) {
  const btn = [...document.querySelectorAll('nav button')].find((x) => x.dataset.v === id);
  if (!btn) return;
  document.querySelectorAll('nav button').forEach((x) => x.classList.toggle('on', x === btn));
  document.querySelectorAll('.view').forEach((v) => v.classList.toggle('on', v.id === id));
  if (id === 'v-graph') renderGraph();
  if (id === 'v-eval' && !window.__evalLoaded) loadEval();
}
document.querySelectorAll('nav button').forEach((b) => b.onclick = () => {
  location.hash = b.dataset.v;   // 支持 #v-graph 这类深链接，便于录屏时直接跳转
  activateView(b.dataset.v);
});
window.addEventListener('hashchange', () => activateView(location.hash.replace('#', '')));

/* ------------------------------ 类型配色 ------------------------------ */
const TYPE_COLOR = {
  变电设备: '#4ea1ff', 设备类型: '#2b6fb0', 部件: '#31d0aa', 部件类型: '#1f7f68',
  缺陷: '#ffb648', 故障类型: '#e08c1a', 原因: '#c084fc', 措施: '#7dd3fc',
  征兆: '#f87171', 缺陷等级: '#fb7185', 编码规则: '#94a3b8', 比值项: '#a3b8d8',
  比值区间: '#64748b', 编码组合: '#8b9dc3', 监测项类型: '#22d3ee', 验证手段: '#86efac',
  关系类型: '#475569',
};
const colorOf = (t) => TYPE_COLOR[t] || '#8b9dc3';

/* ============================== 1 总览 ============================== */
async function loadOverview() {
  const d = await api('/api/overview');
  const o = d.overview, inf = d.inference;
  $('#hdrStat').textContent = `节点 ${o.current.nodes} · 关系 ${o.current.edges} · 规则 ${o.ruleStats.rules}`;
  $('#kpis').innerHTML = [
    ['实体（节点）', o.current.nodes, '知识表示：属性图'],
    ['关系（边）', o.current.edges, `推理前 ${o.raw.edges} → 推理后 ${o.current.edges}`],
    ['知识增强新增事实', inf ? inf.derivedFacts : 0, `规则触发 ${inf ? inf.ruleFirings : 0} 次`],
    ['推理耗时', (inf ? inf.timeMs : 0) + ' ms', `${inf ? inf.rounds : 0} 轮前向链`],
    ['规则数量', o.ruleStats.rules, `平均条件数 ${o.ruleStats.avgConditions}`],
    ['实体类型', o.raw.types, `关系类型 ${o.raw.relations} 类`],
  ].map(([k, v, s]) => `<div class="kpi"><b>${esc(v)}</b><span>${esc(k)}</span><div class="muted">${esc(s)}</div></div>`).join('');

  $('#tTypes').innerHTML = '<tr><th>实体类型</th><th>数量</th><th>占比</th></tr>' + o.types.map((t) =>
    `<tr><td><span class="dot" style="background:${colorOf(t.type)}"></span>${esc(t.type)}</td><td>${t.count}</td>
     <td><span class="bar" style="width:120px"><i style="width:${(t.count / o.current.nodes * 100).toFixed(1)}%"></i></span></td></tr>`).join('');
  $('#tRels').innerHTML = '<tr><th>关系类型</th><th>数量</th></tr>' + o.relations.map((r) => `<tr><td>${esc(r.rel)}</td><td>${r.count}</td></tr>`).join('');

  const rows = (await api('/api/diagnosis')).rows;
  $('#tDev').innerHTML = '<tr><th>设备</th><th>类型</th><th>缺陷等级</th><th>推理得到的缺陷</th><th>处置措施</th></tr>' + rows.map((r) =>
    `<tr><td><b>${esc(r.device)}</b></td><td>${esc(r.type)}</td><td>${levelPill(r.level)}</td>
     <td>${r.defects.map((d) => `${esc(d.label)}<span class="muted">(${esc(d.evidence)})</span>`).join('<br>') || '<span class="muted">—</span>'}</td>
     <td class="muted">${r.measures.slice(0, 3).map(esc).join('；')}${r.measures.length > 3 ? ' …' : ''}</td></tr>`).join('');

  const c = d.consistency;
  $('#consistency').innerHTML = c.passed
    ? `<span class="pill c3">通过</span> 检查 ${c.checkedNodes} 个实体、${c.checkedEdges} 条受公理约束的关系，共 ${c.axioms} 条定义域/值域公理，未发现冲突。`
    : `<span class="pill c1">发现 ${c.issueCount} 处</span>` + c.issues.map((i) => `<div class="muted">· ${esc(i.subject)}：${esc(i.issue)}</div>`).join('');

  const g = await api('/api/graph');
  const sel = $('#gRoot');
  sel.innerHTML = ['2号主变', '101断路器', '102隔离开关', '110kV GIS间隔'].map((x) => `<option>${x}</option>`).join('') +
    g.nodes.filter((n) => ['缺陷', '故障类型', '原因', '措施'].includes(n.type)).slice(0, 60).map((n) => `<option>${esc(n.label)}</option>`).join('');
  const qf = $('#qFrom');
  qf.innerHTML = g.nodes.filter((n) => ['变电设备', '缺陷', '故障类型', '原因'].includes(n.type)).map((n) => `<option>${esc(n.label)}</option>`).join('');
  const wd = $('#wiDevice');
  wd.innerHTML = ['2号主变', '101断路器', '102隔离开关', '110kV GIS间隔'].map((x) => `<option>${x}</option>`).join('');
  wd.onchange = fillParts;
  fillParts();
  window.__graph = g;

  const inf2 = await api('/api/traces');
  renderTraces(inf2.traces);
  renderDiag(rows);
  window.__traces = inf2.traces;
}
async function fillParts() {
  const g = window.__graph;
  const dev = $('#wiDevice').value;
  const parts = g.edges.filter((e) => e.from === dev && e.rel === '包含部件').map((e) => e.to);
  $('#wiPart').innerHTML = parts.map((p) => `<option>${esc(p)}</option>`).join('');
}

/* ============================== 2 图谱可视化 ============================== */
let sim = null;
async function renderGraph(all = false) {
  let data;
  if (all) data = await api('/api/graph');
  else data = await api('/api/subgraph', { label: $('#gRoot').value, hops: Number($('#gHops').value) });
  const nodes = data.nodes.map((n) => ({ ...n, x: 0, y: 0, vx: 0, vy: 0 }));
  const idx = new Map(nodes.map((n, i) => [n.label, i]));
  const links = data.edges.filter((e) => idx.has(e.from) && idx.has(e.to)).map((e) => ({ ...e, s: idx.get(e.from), t: idx.get(e.to) }));

  const W = $('#cy').clientWidth || 900, H = 600;
  nodes.forEach((n, i) => { const a = i / nodes.length * Math.PI * 2; n.x = W / 2 + Math.cos(a) * Math.min(W, H) * 0.34; n.y = H / 2 + Math.sin(a) * H * 0.36; });

  const svg = $('#cy');
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.innerHTML = `<g id="vp"><g id="lg"></g><g id="ng"></g></g>`;
  const vp = svg.querySelector('#vp'), lg = svg.querySelector('#lg'), ng = svg.querySelector('#ng');

  const maxDeg = Math.max(1, ...nodes.map((n) => n.degree || 1));
  const rad = (n) => 6 + 12 * Math.sqrt((n.degree || 1) / maxDeg);

  lg.innerHTML = links.map((l, i) => `<line data-i="${i}" stroke="#31527d" stroke-width="1.1" marker-end="url(#ar)"></line>`).join('') +
    `<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#31527d"></path></marker></defs>`;
  ng.innerHTML = nodes.map((n, i) =>
    `<g class="nd" data-i="${i}" style="cursor:pointer"><circle r="${rad(n).toFixed(1)}" fill="${colorOf(n.type)}" fill-opacity="0.85" stroke="#0b1526" stroke-width="1.4"></circle>
     <text x="${(rad(n) + 4).toFixed(1)}" y="4" font-size="11" fill="#dbe7f7">${esc(String(n.label).slice(0, 14))}</text></g>`).join('');

  const circles = [...ng.querySelectorAll('circle')];
  const lines = [...lg.querySelectorAll('line')];
  const labels = [...ng.querySelectorAll('text')];
  const gs = [...ng.querySelectorAll('g')];

  function tick() {
    for (let i = 0; i < nodes.length; i++) { nodes[i].vx *= 0.86; nodes[i].vy *= 0.86; }
    for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j];
      let dx = b.x - a.x, dy = b.y - a.y, d2 = dx * dx + dy * dy || 0.01, d = Math.sqrt(d2);
      const f = 2600 / d2;
      const ux = dx / d, uy = dy / d;
      a.vx -= ux * f; a.vy -= uy * f; b.vx += ux * f; b.vy += uy * f;
    }
    for (const l of links) {
      const a = nodes[l.s], b = nodes[l.t];
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 0.01;
      const f = (d - 105) * 0.012;
      const ux = dx / d, uy = dy / d;
      a.vx += ux * f; a.vy += uy * f; b.vx -= ux * f; b.vy -= uy * f;
    }
    for (const n of nodes) {
      n.vx += (W / 2 - n.x) * 0.0035; n.vy += (H / 2 - n.y) * 0.0035;
      n.x += Math.max(-14, Math.min(14, n.vx)); n.y += Math.max(-14, Math.min(14, n.vy));
      n.x = Math.max(30, Math.min(W - 30, n.x)); n.y = Math.max(22, Math.min(H - 22, n.y));
    }
    for (let i = 0; i < nodes.length; i++) {
      gs[i].setAttribute('transform', `translate(${nodes[i].x.toFixed(1)},${nodes[i].y.toFixed(1)})`);
    }
    for (let i = 0; i < links.length; i++) {
      const a = nodes[links[i].s], b = nodes[links[i].t];
      lines[i].setAttribute('x1', a.x); lines[i].setAttribute('y1', a.y);
      lines[i].setAttribute('x2', b.x); lines[i].setAttribute('y2', b.y);
    }
  }
  let alive = true;
  let step = 0;
  (function loop() {
    if (!alive) return;
    tick(); step++;
    if (step < 400) sim = requestAnimationFrame(loop);
  })();

  /* 拖动 + 点击 */
  let drag = null;
  const pt2 = (ev) => { const r = svg.getBoundingClientRect(); return { x: (ev.clientX - r.left) * W / r.width, y: (ev.clientY - r.top) * H / r.height }; };
  gs.forEach((g, i) => {
    g.addEventListener('mousedown', (ev) => { drag = i; ev.preventDefault(); });
    g.addEventListener('click', () => showNode(nodes[i]));
  });
  svg.addEventListener('mousemove', (ev) => {
    if (drag === null) return;
    const p = pt2(ev); nodes[drag].x = p.x; nodes[drag].y = p.y; nodes[drag].vx = 0; nodes[drag].vy = 0;
    tick();
  });
  window.addEventListener('mouseup', () => { drag = null; });

  $('#gLegend').innerHTML = [...new Set(nodes.map((n) => n.type))].map((t) => `<span><i class="dot" style="background:${colorOf(t)}"></i>${esc(t)}</span>`).join('');
  window.__simAlive = () => { alive = false; };
}
function showNode(n) {
  const g = window.__graph;
  const outs = g.edges.filter((e) => e.from === n.label);
  const ins = g.edges.filter((e) => e.to === n.label);
  $('#gDetail').innerHTML = `<h2>实体详情：${esc(n.label)}</h2>
    <div class="row"><span class="pill">类型：${esc(n.type)}</span><span class="pill">出边 ${outs.length}</span><span class="pill">入边 ${ins.length}</span></div>
    <table><tr><th>属性</th><th>值</th></tr>${Object.entries(n.props || {}).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join('') || '<tr><td colspan=2 class="muted">无属性</td></tr>'}</table>
    <h2 style="margin-top:12px">关系</h2>
    <table><tr><th>方向</th><th>关系</th><th>对端实体</th></tr>
    ${outs.map((e) => `<tr><td>→ 出</td><td>${esc(e.rel)}</td><td>${esc(e.to)}</td></tr>`).join('')}
    ${ins.map((e) => `<tr><td>← 入</td><td>${esc(e.rel)}</td><td>${esc(e.from)}</td></tr>`).join('')}</table>`;
}

/* ============================== 3 推理过程 ============================== */
function renderTraces(traces) {
  const f = $('#tFilter').value;
  const list = traces.filter((t) => !f || t.rule.startsWith(f));
  $('#tStat').textContent = `共 ${list.length} 条规则触发记录（总 ${traces.length} 条）`;
  const byRound = {};
  for (const t of list) (byRound[t.round] = byRound[t.round] || []).push(t);
  $('#traces').innerHTML = Object.keys(byRound).sort().map((r) => `
    <div class="card" style="background:#131f34">
      <h2>第 ${r} 轮（${byRound[r].length} 条规则触发）</h2>
      ${byRound[r].map((t) => `
        <div class="traceItem" onclick="this.querySelector('.body').classList.toggle('hidden')">
          <div class="h"><span class="badge">${esc(t.rule)}</span><b>${esc(t.description)}</b>
            <span class="badge next">特异性 ${t.specificity}</span><span class="badge next">优先级 ${t.priority}</span></div>
          <div class="muted">${esc((t.conclusions[0] || '').slice(0, 180))}</div>
          <div class="body hidden"><pre>变量绑定: ${esc(JSON.stringify(t.binding, null, 1))}
断言事实: ${esc(JSON.stringify(t.asserted, null, 1))}
全部结论: ${esc((t.conclusions || []).join('\n'))}</pre></div>
        </div>`).join('')}
    </div>`).join('') || '<div class="muted">无匹配记录</div>';
}
async function renderDiag(rows) {
  $('#tDiag').innerHTML = '<tr><th>设备</th><th>缺陷等级</th><th>三比值编码</th><th>DGA 故障类型</th><th>缺陷结论（判定规则）</th><th>可能原因</th><th>建议复测</th></tr>' + rows.map((r) =>
    `<tr><td><b>${esc(r.device)}</b></td><td>${levelPill(r.level)}</td><td>${esc(r.dgaCode || '—')}</td><td>${esc(r.dgaFault || '—')}</td>
     <td>${r.defects.map((d) => `${esc(d.label)} <span class="muted">[${esc(d.evidence)}]</span>`).join('<br>')}</td>
     <td class="muted">${r.causes.map(esc).join('；')}</td><td class="muted">${r.verifies.map(esc).join('；')}</td></tr>`).join('');
}

/* ============================== 4 DGA ============================== */
async function runDga() {
  const body = { 氢气: +$('#gH2').value, 甲烷: +$('#gCH4').value, 乙炔: +$('#gC2H2').value, 乙烯: +$('#gC2H4').value, 乙烷: +$('#gC2H6').value };
  const r = await api('/api/dga', body);
  if (r.error) { $('#dgaOut').innerHTML = `<span class="pill c1">${esc(r.error)}</span>`; return; }
  const step = (k, v) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`;
  $('#dgaOut').innerHTML = `
    <div class="row">${levelPill(r.level)}<span class="pill">三比值编码：${esc(r.code)}</span><span class="pill">判定：${esc(r.fault)}</span>
      <span class="pill ${r.quality.是否满足含气量条件 ? 'c3' : 'c2'}">含气量条件：${r.quality.是否满足含气量条件 ? '满足' : '不满足'}</span></div>
    <div class="grid g2">
      <table><tr><th>计算步骤</th><th>结果</th></tr>
        ${step('C2H2/C2H4', r.ratios['C2H2/C2H4'] + ' → 编码 ' + r.codes['C2H2/C2H4'])}
        ${step('CH4/H2', r.ratios['CH4/H2'] + ' → 编码 ' + r.codes['CH4/H2'])}
        ${step('C2H4/C2H6', r.ratios['C2H4/C2H6'] + ' → 编码 ' + r.codes['C2H4/C2H6'])}
        ${step('编码组合', r.code)}${step('命中编码表条目', (r.matchedCombos || []).join('、') || '无')}
        ${step('注意值', `乙炔 ${r.quality.乙炔注意值}、氢气 ${r.quality.氢气注意值}、总烃 ${r.quality.总烃注意值} μL/L`)}
      </table>
      <div><b>说明：</b><div class="muted" style="margin-top:6px">${esc(r.note)}</div></div>
    </div>`;
}
async function loadCodeTable() {
  const g = await api('/api/graph');
  const bands = g.nodes.filter((n) => n.type === '比值区间');
  const combos = g.nodes.filter((n) => n.type === '编码组合').sort((a, b) => a.props.编码.localeCompare(b.props.编码));
  $('#tRatio').innerHTML = '<tr><th>比值项</th><th>区间</th><th>编码</th></tr>' + bands.map((b) => `<tr><td>${esc(b.props.比值项)}</td><td>${esc(b.label)}</td><td><b>${esc(b.props.编码)}</b></td></tr>`).join('');
  $('#tCode').innerHTML = '<tr><th>编码组合</th><th>判定故障</th><th>缺陷等级</th></tr>' + combos.map((c) => `<tr><td><b>${esc(c.props.编码)}</b></td><td>${esc(c.props.判定故障)}</td><td>${levelPill(c.props.判定等级)}</td></tr>`).join('');
}

/* ============================== 5 查询 ============================== */
async function runPath() {
  const r = await api('/api/query/path', { from: $('#qFrom').value, rels: $('#qRels').value.split(',').map((s) => s.trim()).filter(Boolean), minLen: +$('#qMin').value, maxLen: +$('#qMax').value });
  if (r.error) { $('#qOut').innerHTML = `<span class="pill c1">${esc(r.error)}</span>`; return; }
  $('#qOut').innerHTML = `<div class="row"><span class="pill c3">命中 ${r.total} 条路径</span><span class="pill">耗时 ${r.timeMs.toFixed(3)} ms</span></div>
    <table><tr><th>#</th><th>路径</th><th>长度</th></tr>${r.results.slice(0, 40).map((p, i) => `<tr><td>${i + 1}</td><td>${esc(p.text)}</td><td>${p.length}</td></tr>`).join('') || '<tr><td colspan=3 class="muted">无结果</td></tr>'}</table>`;
}
async function runInterpret() {
  const r = await api('/api/query/interpret', { text: $('#qText').value.trim() });
  if (r.error) { $('#qOut2').innerHTML = `<span class="pill c1">${esc(r.error)}</span>`; return; }
  $('#qOut2').innerHTML = `<div class="row"><span class="pill c3">命中 ${r.total} 条</span><span class="pill">耗时 ${r.timeMs.toFixed(3)} ms</span></div>
    <table><tr><th>路径</th></tr>${r.results.slice(0, 30).map((p) => `<tr><td>${esc(p.text)}</td></tr>`).join('')}</table>`;
}
async function runAsk() {
  const r = await api('/api/query/ask', { question: $('#qText').value.trim() });
  $('#qOut2').innerHTML = `<pre>${esc(r.answer || r.error || '')}</pre>`;
}
async function runPattern() {
  const where = $('#pWhere').value.split(';').map((s) => s.split('|').map((x) => x.trim()));
  const r = await api('/api/query/pattern', { where, select: null });
  const keys = r.rows.length ? Object.keys(r.rows[0]) : [];
  $('#pOut').innerHTML = `<div class="row"><span class="pill c3">命中 ${r.count} 条</span><span class="pill">耗时 ${r.timeMs.toFixed(3)} ms</span></div>
    <table><tr>${keys.map((k) => `<th>${esc(k)}</th>`).join('')}</tr>${r.rows.slice(0, 40).map((row) => `<tr>${keys.map((k) => `<td>${esc(row[k])}</td>`).join('')}</tr>`).join('')}</table>`;
}

/* ============================== 6 评价 ============================== */
async function loadEval() {
  const r = await api('/api/eval');
  if (r.error) { $('#evalKpi').innerHTML = `<div class="kpi">${esc(r.error)}</div>`; return; }
  window.__evalLoaded = true;
  $('#evalKpi').innerHTML = [
    ['缺陷诊断准确率', r.deviceAccuracy + '%', '10 条标注用例'],
    ['DGA 编码准确率', r.dgaCodeAccuracy + '%', '5 条用例'],
    ['DGA 结论准确率', r.dgaFaultAccuracy + '%', '含含气量条件校验'],
    ['知识增强增幅', r.inference.growthPercent + '%', `边 ${r.inference.edgesBefore}→${r.inference.edgesAfter}`],
    ['规则触发次数', r.inference.ruleFirings, `${r.inference.rounds} 轮推理`],
    ['推理耗时', r.inference.timeMs + ' ms', `5 次平均 ${r.inference.avgMs} ms`],
    ['CPU', r.env.cpus + ' 核', r.env.cpuModel],
    ['内存 / 系统', r.env.totalMemGB + ' GB', r.env.osVersion],
  ].map(([k, v, s]) => `<div class="kpi"><b>${esc(v)}</b><span>${esc(k)}</span><div class="muted">${esc(s)}</div></div>`).join('');

  $('#tDevCase').innerHTML = '<tr><th>用例</th><th>设备</th><th>期望结论</th><th>命中</th></tr>' + r.deviceCases.map((c) =>
    `<tr><td>${c.id}</td><td>${esc(c.device)}</td><td>${esc(c.expected)}</td><td>${c.hit ? '<span class="pill c3">✔</span>' : '<span class="pill c1">✘</span>'}</td></tr>`).join('');
  $('#tDgaCase').innerHTML = '<tr><th>用例</th><th>期望编码</th><th>实得编码</th><th>判定结论</th><th>命中</th></tr>' + r.dgaCases.map((c) =>
    `<tr><td>${c.id}</td><td>${esc(c.expectCode)}</td><td>${esc(c.gotCode)}</td><td>${esc(c.gotFault)}</td><td>${c.hitCode ? '<span class="pill c3">✔</span>' : '<span class="pill c1">✘</span>'}</td></tr>`).join('');
  $('#tCost').innerHTML = '<tr><th>方式</th><th>单次耗时</th></tr>' + r.queryCost.map((q) => `<tr><td>${esc(q.method)}</td><td>${q.ms} ms</td></tr>`).join('');
  $('#tPath').innerHTML = '<tr><th>用例</th><th>查询</th><th>命中</th><th>耗时</th></tr>' + r.pathCases.map((p) =>
    `<tr><td>${p.id}</td><td>${esc(p.from)} -[${esc(p.rels.join('→'))}*${p.min}..${p.max}]-></td><td>${p.results}</td><td>${p.ms} ms</td></tr>`).join('');
}

/* ============================== 7 规则 ============================== */
async function loadRules() {
  const r = await api('/api/rules');
  $('#ruleStat').innerHTML = `共 <b>${r.stats.rules}</b> 条规则，平均条件数 ${r.stats.avgConditions}。分类：` + r.stats.byCategory.map((c) => `${esc(c.category)} ${c.count} 条`).join('；');
  $('#tRules').innerHTML = '<tr><th>编号</th><th>分类</th><th>说明</th><th>条件（IF）</th><th>动作（THEN）</th><th>触发次数</th></tr>' + r.rules.map((x) =>
    `<tr><td><b>${esc(x.id)}</b></td><td>${esc(x.category)}</td><td>${esc(x.description)}</td>
     <td><code style="font-size:11px">${esc(x.when)}</code></td>
     <td class="muted">${x.then.map(esc).join('<br>')}</td><td>${x.fires}</td></tr>`).join('');

  const rf = await api('/api/rdf');
  $('#rdfStat').innerHTML = `三元组 ${rf.triples.triples} 条（rdf:type 断言 ${rf.triples.typeAssertions} 条）；RDFS 公理物化：${rf.materialization.rounds} 轮，新增 ${rf.materialization.addedTriples} 条。`;
  $('#rdfPre').textContent = rf.sample.join('\n');
}

/* ============================== 事件绑定 ============================== */
$('#gLoad').onclick = () => { if (window.__simAlive) window.__simAlive(); renderGraph(false); };
$('#gAll').onclick = () => { if (window.__simAlive) window.__simAlive(); renderGraph(true); };
$('#tFilter').onchange = () => renderTraces(window.__traces || []);
$('#dgaRun').onclick = runDga;
$('#dgaEg1').onclick = () => { setG(168, 92, 12.4, 66, 21); runDga(); };
$('#dgaEg2').onclick = () => { setG(60, 130, 1.2, 320, 70); runDga(); };
$('#dgaEg3').onclick = () => { setG(12, 0.8, 0.1, 1.5, 2); runDga(); };
function setG(a, b, c, d, e) { $('#gH2').value = a; $('#gCH4').value = b; $('#gC2H2').value = c; $('#gC2H4').value = d; $('#gC2H6').value = e; }
$('#qRun').onclick = runPath;
$('#qInterp').onclick = runInterpret;
$('#qAsk').onclick = runAsk;
$('#pRun').onclick = runPattern;
$('#wiRun').onclick = async () => {
  const r = await api('/api/whatif', { device: $('#wiDevice').value, part: $('#wiPart').value, prop: $('#wiProp').value, value: $('#wiValue').value });
  if (r.error) { $('#wiOut').innerHTML = `<span class="pill c1">${esc(r.error)}</span>`; return; }
  const cmp = (a, b) => `<div class="grid g2"><div><b>推演前结论</b><div class="muted">${(a.defects || []).map((d) => esc(d.label)).join('、') || '无'}</div></div>
    <div><b>推演后结论</b><div class="muted">${(b.defects || []).map((d) => esc(d.label)).join('、') || '无'}</div></div></div>`;
  $('#wiOut').innerHTML = `<div class="row"><span class="pill">场景：${esc(r.scenario.part)}.${esc(r.scenario.prop)} = ${esc(r.scenario.value)}</span>
    <span class="pill c3">新增事实 ${r.addedFacts} 条</span>
    <span class="pill ${r.newDefects.length ? 'c1' : 'c3'}">新增缺陷 ${r.newDefects.map((d) => esc(d.label)).join('、') || '无'}</span>
    <span class="pill">推演已回滚</span></div>${cmp(r.conclusionBefore, r.conclusionAfter)}`;
};

/* 启动 */
loadOverview();
loadCodeTable();
loadRules();
/* 深链接（如 http://127.0.0.1:3100/#v-graph）直接打开对应视图，便于录屏演示 */
(function deepLink() {
  const go = () => { if (location.hash) activateView(location.hash.replace('#', '')); };
  if (document.readyState === 'complete') setTimeout(go, 60);
  else window.addEventListener('load', () => setTimeout(go, 60));
})();
