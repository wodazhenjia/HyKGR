/** 规则静态检查：找出动作中引用了但在条件里未出现的变量 */
const path = require('path');
const { buildRules } = require(path.join(__dirname, '..', 'src', 'kb', 'rules.js'));
const rules = buildRules();
let bad = 0;
for (const r of rules) {
  const whenVars = new Set((r.when.match(/\?\w+/g) || []));
  const actionVars = new Set();
  const walk = (o) => {
    if (typeof o === 'string') { (o.match(/\?\w+/g) || []).forEach((v) => actionVars.add(v)); }
    else if (o && typeof o === 'object') Object.values(o).forEach(walk);
  };
  r.then.forEach(walk);
  const missing = [...actionVars].filter((v) => !whenVars.has(v));
  if (missing.length) { bad++; console.log(`[${r.id}] 动作引用了未在条件中绑定的变量: ${missing.join(', ')}`); }
}
console.log(bad === 0 ? `规则静态检查通过（${rules.length} 条规则，动作变量均已在条件中绑定）` : `发现 ${bad} 条规则存在未绑定变量`);
