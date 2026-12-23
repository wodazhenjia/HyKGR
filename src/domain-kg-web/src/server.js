'use strict';
/**
 * server.js —— 本地 Web 可视化服务（零依赖，仅用 Node 内置 http 模块）
 * 启动： node src/server.js  （或双击 启动系统.bat）
 * 访问： http://127.0.0.1:3100
 */
const http = require('http');
const fs = require('fs');
const path = require('path');
const { DefectDiagnosisSystem } = require('./app');

const PORT = Number(process.env.PORT || 3100);
const HOST = '127.0.0.1';
const WEB_DIR = path.join(__dirname, '..', 'web');
const RESULT_DIR = path.join(__dirname, '..', 'results');

const sys = new DefectDiagnosisSystem();
sys.runInference();

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
};

function sendJSON(res, data, code = 200) {
  const body = JSON.stringify(data);
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
  res.end(body);
}

function readBody(req) {
  return new Promise((resolve) => {
    let buf = '';
    req.on('data', (c) => { buf += c; if (buf.length > 1e6) req.destroy(); });
    req.on('end', () => {
      try { resolve(buf ? JSON.parse(buf) : {}); } catch { resolve({}); }
    });
  });
}

const routes = {
  'GET /api/overview': () => ({
    overview: sys.overview(),
    inference: sys.lastRun ? {
      rounds: sys.lastRun.rounds.length,
      ruleFirings: sys.lastRun.ruleFirings.length,
      derivedFacts: sys.lastRun.derivedFacts,
      timeMs: +sys.lastRun.timeMs.toFixed(2),
      conclusions: sys.lastRun.conclusions,
      enhanced: sys.lastRun.enhanced,
    } : null,
    consistency: sys.consistencyCheck(),
  }),
  'GET /api/graph': () => sys.dumpGraph(),
  'GET /api/diagnosis': () => ({ rows: sys.diagnosisReport() }),
  'GET /api/rules': () => ({
    stats: sys.engine.stats(),
    rules: sys.rules.map((r) => ({
      id: r.id, category: r.category, description: r.description,
      when: r.when, priority: r.priority || 0,
      then: r.then.map((t) => (t.op === 'conclude' ? `输出结论` : t.op === 'addEdge' ? `断言 ${t.s} -[${t.rel}]-> ${t.o}` : t.op === 'setProp' ? `设置 ${t.target}.${t.key}` : `撤回 ${t.s} -[${t.rel}]-> ${t.o}`)),
      fires: (sys.lastRun ? sys.lastRun.ruleFirings.filter((f) => f.rule === r.id).length : 0),
    })),
  }),
  'GET /api/traces': () => ({
    traces: (sys.lastRun ? sys.lastRun.ruleFirings : []).map((f, i) => ({
      seq: i + 1, round: f.round, rule: f.rule, category: f.category, description: f.description,
      specificity: f.specificity, priority: f.priority,
      binding: f.binding, asserted: f.asserted, conclusions: f.conclusions,
    })),
  }),
  'GET /api/rdf': () => sys.rdfView(40),
  'POST /api/query/path': (body) => sys.pathQuery(body.from, body.rels || ['包含部件'], {
    minLen: body.minLen || 1, maxLen: body.maxLen || 3, targetType: body.targetType || null,
  }),
  'POST /api/query/pattern': (body) => sys.patternQuery(body.where, body.select),
  'POST /api/query/interpret': (body) => sys.interpret(body.text),
  'POST /api/query/ask': (body) => sys.query.ask(body.question),
  'POST /api/dga': (body) => sys.dgaDiagnose(body),
  'POST /api/whatif': (body) => sys.whatIf(body),
  'POST /api/explain': (body) => sys.explain(body.device),
  'POST /api/subgraph': (body) => sys.subgraph(body.label, body.hops || 2),
  'GET /api/eval': () => {
    const p = path.join(RESULT_DIR, 'eval.json');
    if (!fs.existsSync(p)) return { error: '尚未运行评价脚本：node src/evaluate.js' };
    return JSON.parse(fs.readFileSync(p, 'utf8'));
  },
};

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://${HOST}:${PORT}`);
  const key = `${req.method} ${url.pathname}`;

  if (key === 'GET /' || key === 'GET /index.html') {
    const file = path.join(WEB_DIR, 'index.html');
    res.writeHead(200, { 'Content-Type': MIME['.html'] });
    res.end(fs.readFileSync(file));
    return;
  }
  if (req.method === 'GET' && url.pathname.startsWith('/static/')) {
    const rel = url.pathname.replace('/static/', '');
    const file = path.join(WEB_DIR, rel);
    if (!file.startsWith(WEB_DIR) || !fs.existsSync(file)) { res.writeHead(404); res.end('404'); return; }
    res.writeHead(200, { 'Content-Type': MIME[path.extname(file)] || 'application/octet-stream' });
    res.end(fs.readFileSync(file));
    return;
  }
  if (req.method === 'GET' && url.pathname.startsWith('/results/')) {
    const rel = url.pathname.replace('/results/', '');
    const file = path.join(RESULT_DIR, rel);
    if (!file.startsWith(RESULT_DIR) || !fs.existsSync(file)) { res.writeHead(404); res.end('404'); return; }
    res.writeHead(200, { 'Content-Type': MIME[path.extname(file)] || 'application/octet-stream' });
    res.end(fs.readFileSync(file));
    return;
  }

  const handler = routes[key];
  if (!handler) { sendJSON(res, { error: `未知接口: ${key}` }, 404); return; }
  try {
    const body = req.method === 'POST' ? await readBody(req) : {};
    sendJSON(res, handler(body));
  } catch (e) {
    sendJSON(res, { error: e.message, stack: e.stack }, 500);
  }
});

if (require.main === module) {
  server.listen(PORT, HOST, () => {
    const o = sys.overview();
    console.log('════════════════════════════════════════════════════════════');
    console.log('  变电设备缺陷诊断知识图谱系统 —— 已启动');
    console.log('════════════════════════════════════════════════════════════');
    console.log(`  访问地址: http://${HOST}:${PORT}`);
    console.log(`  知识规模: 节点 ${o.current.nodes}，关系 ${o.current.edges}`);
    console.log(`  规则数量: ${o.ruleStats.rules}`);
    console.log(`  推理结论: ${sys.lastRun ? sys.lastRun.ruleFirings.length : 0} 条规则触发，${sys.lastRun ? sys.lastRun.derivedFacts : 0} 条新增事实`);
    console.log('  按 Ctrl+C 停止服务');
    console.log('════════════════════════════════════════════════════════════');
  });
}

module.exports = { server, sys };
