'use strict';
/**
 * svg.js —— 极简 SVG 生成工具（服务于报告图表的自动绘制）
 */
const FONT = "'Microsoft YaHei','Segoe UI',sans-serif";

function esc(s) {
  return String(s === undefined || s === null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

class SVG {
  constructor(w, h, bg = '#ffffff') {
    this.w = w; this.h = h;
    this.parts = [`<rect width="${w}" height="${h}" fill="${bg}"/>`];
  }
  rect(x, y, w, h, { fill = '#fff', stroke = '#333', sw = 1, r = 0, dash = '', opacity = 1 } = {}) {
    this.parts.push(`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"${dash ? ` stroke-dasharray="${dash}"` : ''} opacity="${opacity}"/>`);
    return this;
  }
  circle(cx, cy, r, { fill = '#fff', stroke = 'none', sw = 1 } = {}) {
    this.parts.push(`<circle cx="${cx}" cy="${cy}" r="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>`);
    return this;
  }
  line(x1, y1, x2, y2, { stroke = '#333', sw = 1, dash = '', marker = '' } = {}) {
    this.parts.push(`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${stroke}" stroke-width="${sw}"${dash ? ` stroke-dasharray="${dash}"` : ''}${marker ? ` marker-end="url(#${marker})"` : ''}/>`);
    return this;
  }
  path(d, { fill = 'none', stroke = '#333', sw = 1, marker = '' } = {}) {
    this.parts.push(`<path d="${d}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"${marker ? ` marker-end="url(#${marker})"` : ''}/>`);
    return this;
  }
  text(x, y, t, { size = 13, fill = '#1a1a1a', anchor = 'start', weight = '400', family = FONT, rotate = null, opacity = 1 } = {}) {
    this.parts.push(`<text x="${x}" y="${y}" font-family="${family}" font-size="${size}" fill="${fill}" text-anchor="${anchor}" font-weight="${weight}" opacity="${opacity}"${rotate ? ` transform="rotate(${rotate} ${x} ${y})"` : ''}>${esc(t)}</text>`);
    return this;
  }
  /** 多行文本 */
  texts(x, y, arr, { size = 12, fill = '#1a1a1a', lh = 1.5, anchor = 'start', weight = '400' } = {}) {
    arr.forEach((t, i) => this.text(x, y + i * size * lh, t, { size, fill, anchor, weight }));
    return this;
  }
  defsArrow(id, color = '#5b6b82') {
    this.parts.unshift(`<defs><marker id="${id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="${color}"/></marker></defs>`);
    return this;
  }
  /** 圆角文本框（自动居中文字） */
  box(x, y, w, h, title, { fill = '#eaf2ff', stroke = '#4a7ebb', sub = [], tsize = 13, ssize = 11, tcolor = '#12365e' } = {}) {
    this.rect(x, y, w, h, { fill, stroke, sw: 1.3, r: 7 });
    const cx = x + w / 2;
    if (sub && sub.length) {
      this.text(cx, y + h / 2 - (sub.length * 5) + 6, title, { size: tsize, anchor: 'middle', weight: '600', fill: tcolor });
      sub.forEach((s, i) => this.text(cx, y + h / 2 + 12 + i * 13, s, { size: ssize, anchor: 'middle', fill: '#4a5b70' }));
    } else {
      this.text(cx, y + h / 2 + tsize * 0.36, title, { size: tsize, anchor: 'middle', weight: '600', fill: tcolor });
    }
    return this;
  }
  toSVG() { return `<svg xmlns="http://www.w3.org/2000/svg" width="${this.w}" height="${this.h}" viewBox="0 0 ${this.w} ${this.h}">${this.parts.join('')}</svg>`; }
}

/** 横向柱状图 */
function barChart(w, h, { title, items, max, unit = '', color = '#4a7ebb' }) {
  const s = new SVG(w, h);
  const L = 168, R = 60, T = 46, B = 30;
  const plotW = w - L - R;
  const rowH = (h - T - B) / items.length;
  s.text(L - 150, 26, title, { size: 15, weight: '700', fill: '#12365e' });
  const mx = max || Math.max(...items.map((i) => i.value)) * 1.15;
  for (let g = 0; g <= 5; g++) {
    const x = L + (plotW * g) / 5;
    s.line(x, T - 8, x, h - B + 4, { stroke: '#e4e9f0', sw: 1 });
    s.text(x, h - B + 20, ((mx * g) / 5).toFixed(mx > 20 ? 0 : 1) + unit, { size: 10, anchor: 'middle', fill: '#8798ad' });
  }
  items.forEach((it, i) => {
    const y = T + i * rowH;
    const bw = Math.max(2, (it.value / mx) * plotW);
    s.text(L - 10, y + rowH * 0.62, it.label, { size: 12, anchor: 'end', fill: '#33455c' });
    s.rect(L, y + rowH * 0.22, bw, rowH * 0.5, { fill: it.color || color, stroke: 'none', r: 3 });
    s.text(L + bw + 7, y + rowH * 0.62, it.display || (it.value + unit), { size: 12, fill: '#1a6b52', weight: '600' });
  });
  return s;
}

/** 分组柱状图（两组对比） */
function groupBarChart(w, h, { title, groups, legend }) {
  const s = new SVG(w, h);
  const L = 70, R = 30, T = 56, B = 54;
  const plotW = w - L - R, plotH = h - T - B;
  s.text(L - 40, 26, title, { size: 15, weight: '700', fill: '#12365e' });
  legend.forEach((lg, i) => {
    const x = w - 260 + i * 120;
    s.rect(x, 18, 12, 12, { fill: lg.color, stroke: 'none', r: 2 });
    s.text(x + 17, 29, lg.label, { size: 12, fill: '#33455c' });
  });
  for (let g = 0; g <= 4; g++) {
    const y = T + plotH - (plotH * g) / 4;
    s.line(L, y, w - R, y, { stroke: '#e4e9f0' });
    s.text(L - 8, y + 4, (g * 25) + '%', { size: 10, anchor: 'end', fill: '#8798ad' });
  }
  const gw = plotW / groups.length;
  groups.forEach((gr, i) => {
    const bw = Math.min(30, gw / 3.4);
    gr.values.forEach((v, j) => {
      const x = L + i * gw + gw / 2 - (gr.values.length * bw) / 2 - 4 + j * (bw + 8);
      const bh = (v / 100) * plotH;
      s.rect(x, T + plotH - bh, bw, bh, { fill: legend[j].color, stroke: 'none', r: 3 });
      s.text(x + bw / 2, T + plotH - bh - 5, v + '%', { size: 11, anchor: 'middle', fill: '#12365e', weight: '600' });
    });
    s.text(L + i * gw + gw / 2, h - B + 22, gr.label, { size: 12, anchor: 'middle', fill: '#33455c' });
    if (gr.sub) s.text(L + i * gw + gw / 2, h - B + 40, gr.sub, { size: 10, anchor: 'middle', fill: '#8798ad' });
  });
  return s;
}

/** 折线/步骤图：推理流程 */
function flowChart(w, h, steps) {
  const s = new SVG(w, h);
  const n = steps.length;
  const bw = (w - 60 - (n - 1) * 26) / n;
  steps.forEach((st, i) => {
    const x = 30 + i * (bw + 26), y = 60;
    s.box(x, y, bw, 96, st.title, { fill: st.fill || '#eaf2ff', stroke: st.stroke || '#4a7ebb', sub: st.sub, tsize: 13, ssize: 11 });
    if (i < n - 1) s.line(x + bw, y + 48, x + bw + 24, y + 48, { stroke: '#5b6b82', sw: 1.6, marker: 'arr' });
  });
  return s;
}

module.exports = { SVG, barChart, groupBarChart, flowChart, esc, FONT };
