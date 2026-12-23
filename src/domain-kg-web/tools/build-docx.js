'use strict';
/**
 * build-docx.js —— 从模版生成课堂报告 Word 文档（零依赖，自行构造 OOXML 并打包）
 * 用法： node tools/build-docx.js
 * 说明：严格沿用参考模版的字体/字号/行距（正文宋体 10.5pt、标题加粗、1.5 倍行距、左对齐、首行缩进 2 字符），
 *       并在模版章节结构基础上补充课堂汇报 1 所要求的四项核心内容。
 */
const fs = require('fs');
const path = require('path');
const { zipSync, unzipSync } = require(path.join(__dirname, '..', 'src', 'core', 'zip.js'));
const { content, TABLE_FIGS } = require('./report-content.js');

const ROOT = path.join(__dirname, '..');
const TEMPLATE = path.join(ROOT, '..', '1. 2026秋人工智能课堂报告参考模版.docx');
const CHART_DIR = path.join(ROOT, 'results', 'charts');
const OUT_DOCX = path.join(ROOT, '..', '2026秋人工智能课堂报告-变电设备缺陷诊断知识图谱.docx');

const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const TNR = '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman" w:eastAsia="宋体"/><w:lang w:val="en-US" w:eastAsia="zh-CN"/>';
const TNR_HEI = '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman" w:eastAsia="黑体"/><w:lang w:val="en-US" w:eastAsia="zh-CN"/>';
const LINE = '<w:spacing w:line="360" w:lineRule="auto"/>';
const IND = '<w:ind w:firstLine="420" w:firstLineChars="200"/>';

/** 普通段落（正文，首行缩进 2 字符） */
function p(text, { size = 21, bold = false, indent = true, align = 'left', font = TNR, spacing = LINE } = {}) {
  const rpr = `<w:rPr>${font}${bold ? '<w:b/><w:bCs/>' : ''}<w:sz w:val="${size}"/><w:szCs w:val="${size + 4}"/></w:rPr>`;
  const ppr = `<w:pPr>${spacing}${align !== 'left' ? `<w:jc w:val="${align}"/>` : ''}${indent ? IND : ''}<w:rPr>${font}${bold ? '<w:b/><w:bCs/>' : ''}<w:sz w:val="${size}"/></w:rPr></w:pPr>`;
  return `<w:p>${ppr}<w:r>${rpr}<w:t xml:space="preserve">${esc(text)}</w:t></w:r></w:p>`;
}

/** 空段落 */
const blank = () => `<w:p><w:pPr>${LINE}</w:pPr></w:p>`;

/** 章节标题：与模版一致——加粗，正文同字号 */
const heading = (t) => p(t, { bold: true, indent: false });

/** 图片段落（EMU：1 px = 9525 EMU，按 96 DPI 计算） */
function image(relId, id, cx, cy, name) {
  return `<w:p><w:pPr><w:spacing w:line="360" w:lineRule="auto"/><w:jc w:val="center"/></w:pPr><w:r><w:rPr>${TNR}</w:rPr><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="${cx}" cy="${cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:docPr id="${id}" name="Picture ${id}"/><wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="${id}" name="${esc(name)}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="${relId}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="${cx}" cy="${cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>`;
}

/** 图题（居中，小一号字） */
const caption = (t) => p(t, { size: 19, indent: false, align: 'center', font: TNR });

/** 表格（简单网格） */
function table(rows, widths, { header = true, size = 18 } = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const grid = widths.map((w) => `<w:gridCol w:w="${Math.round((w / total) * 9000)}"/>`).join('');
  const cell = (t, i, isHead) => {
    const rpr = `<w:rPr>${TNR}${isHead ? '<w:b/>' : ''}<w:sz w:val="${size}"/></w:rPr>`;
    return `<w:tc><w:tcPr><w:tcW w:w="${Math.round((widths[i] / total) * 9000)}" w:type="dxa"/>${isHead ? '<w:shd w:val="clear" w:color="auto" w:fill="EAF2FF"/>' : ''}<w:vAlign w:val="center"/></w:tcPr>
<w:p><w:pPr><w:spacing w:line="240" w:lineRule="auto"/><w:jc w:val="${isHead ? 'center' : 'left'}"/></w:pPr><w:r>${rpr}<w:t xml:space="preserve">${esc(t)}</w:t></w:r></w:p></w:tc>`;
  };
  const body = rows.map((r, ri) => `<w:tr>${r.map((c, ci) => cell(c, ci, header && ri === 0)).join('')}</w:tr>`).join('');
  return `<w:tbl><w:tblPr><w:tblStyle w:val="3"/><w:tblW w:w="9000" w:type="dxa"/><w:tblBorders>
<w:top w:val="single" w:sz="4" w:color="8FAFD0"/><w:left w:val="single" w:sz="4" w:color="8FAFD0"/>
<w:bottom w:val="single" w:sz="4" w:color="8FAFD0"/><w:right w:val="single" w:sz="4" w:color="8FAFD0"/>
<w:insideH w:val="single" w:sz="4" w:color="8FAFD0"/><w:insideV w:val="single" w:sz="4" w:color="8FAFD0"/>
</w:tblBorders><w:tblCellMar><w:top w:w="40" w:type="dxa"/><w:bottom w:w="40" w:type="dxa"/><w:left w:w="80" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr>
<w:tblGrid>${grid}</w:tblGrid>${body}</w:tbl>${blank()}`;
}

/** 代码块（等宽字体、单倍行距、灰色底纹） */
function code(lines) {
  const ppr = `<w:pPr><w:spacing w:line="260" w:lineRule="auto" w:before="0" w:after="0"/><w:shd w:val="clear" w:color="auto" w:fill="F5F7FA"/><w:ind w:left="160"/><w:rPr><w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:eastAsia="宋体"/><w:sz w:val="17"/></w:rPr></w:pPr>`;
  const rpr = `<w:rPr><w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:eastAsia="宋体"/><w:sz w:val="17"/><w:color w:val="1F3864"/></w:rPr>`;
  return lines.map((l) => `<w:p>${ppr}<w:r>${rpr}<w:t xml:space="preserve">${esc(l)}</w:t></w:r></w:p>`).join('') + blank();
}

/* ============================ 组装正文 ============================ */
/** 调试用：按阶段渐进构造，用于定位导致 Word 打不开的标记 */
function buildMode(mode, images) {
  const parts = [];
  const A = parts.push.bind(parts);
  const figs = {};
  for (const img of images) figs[img.key] = img;

  const stage = {
    title: () => {
      A(p('《人工智能》课堂报告', { size: 32, bold: true, indent: false, align: 'center', font: TNR_HEI }));
      A(blank());
      A(p(content.title, { size: 28, bold: true, indent: false, align: 'center', font: TNR_HEI }));
      A(p(content.subtitle, { size: 21, indent: false, align: 'center' }));
      A(blank());
    },
    infotable: () => A(table(content.infoTable, [1600, 3200, 1600, 2600], { header: false, size: 20 })),
    sections: () => {
      for (const sec of content.sections) {
        A(heading(sec.h));
        for (const b of sec.body) {
          if (typeof b === 'string') A(p(b));
          else if (b.t === 'plain') A(p(b.v, { indent: b.indent !== false, bold: !!b.bold, size: b.size || 21 }));
        }
      }
    },
    onetable: () => {
      const t = content.sections.flatMap((s) => s.body).find((b) => b && b.t === 'table');
      A(table(t.rows, t.widths, { size: t.size || 18 }));
    },
    onecode: () => {
      const c = content.sections.flatMap((s) => s.body).find((b) => b && b.t === 'code');
      A(code(c.v));
    },
    onefig: () => {
      const im = figs.fig3;
      A(image(im.relId, im.id, im.cx, im.cy, im.file));
      A(caption('图 X  测试图注'));
    },
    refs: () => {
      A(heading(content.refsTitle));
      content.refs.forEach((r, i) => A(p(`[${i + 1}] ${r}`, { indent: false })));
    },
    appendix: () => {
      for (const sec of content.appendix) {
        A(heading(sec.h));
        for (const b of sec.body) if (typeof b === 'string') A(p(b));
      }
    },
  };
  for (const key of mode.split(',')) {
    if (!stage[key]) throw new Error('未知阶段: ' + key);
    stage[key]();
  }
  return parts.join('');
}

/** 调试用：只输出标题与正文段落（不含表格/代码/图片） */
function buildFullText() {
  const parts = [];
  const A = parts.push.bind(parts);
  for (const sec of content.sections) {
    A(heading(sec.h));
    for (const b of sec.body) {
      if (typeof b === 'string') A(p(b));
      else if (b.t === 'plain') A(p(b.v, { indent: b.indent !== false, bold: !!b.bold, size: b.size || 21 }));
    }
  }
  A(heading(content.refsTitle));
  content.refs.forEach((r, i) => A(p(`[${i + 1}] ${r}`, { indent: false })));
  return parts.join('');
}

function buildBody(images, skip = false) {
  const parts = [];
  const A = parts.push.bind(parts);
  let codeCount = 0, tableCount = 0, figCount = 0;

  /* 标题页 */
  A(p('《人工智能》课堂报告', { size: 32, bold: true, indent: false, align: 'center', font: TNR_HEI }));
  A(blank());
  A(p(content.title, { size: 28, bold: true, indent: false, align: 'center', font: TNR_HEI }));
  A(p(content.subtitle, { size: 21, indent: false, align: 'center' }));
  A(blank());
  A(table(content.infoTable, [1600, 3200, 1600, 2600], { header: false, size: 20 }));
  A(blank());

  /* 正文各节 */
  const figs = {};
  for (const img of images) figs[img.key] = img;

  for (const sec of content.sections) {
    A(heading(sec.h));
    for (const b of sec.body) {
      if (typeof b === 'string') A(p(b));
      else if (b.t === 'plain') A(p(b.v, { indent: b.indent !== false, bold: !!b.bold, size: b.size || 21 }));
      else if (b.t === 'code') {
        if (!skip && Number(process.env.MAX_CODE || 0) > 0 && codeCount >= Number(process.env.MAX_CODE)) { codeCount++; continue; }
        codeCount++;
        A(code(b.v));
      }
      else if (b.t === 'table') {
        if (!skip && Number(process.env.MAX_TABLE || 0) > 0 && tableCount >= Number(process.env.MAX_TABLE)) { tableCount++; continue; }
        tableCount++;
        A(table(b.rows, b.widths, { header: b.header !== false, size: b.size || 18 }));
      }
      else if (b.t === 'fig') {
        const im = figs[b.key];
        if (im && !im.hidden) {
          const cx = im.cx, cy = im.cy;
          if (!skip && Number(process.env.MAX_FIG || 0) > 0 && figCount >= Number(process.env.MAX_FIG)) { figCount++; continue; }
          figCount++;
          A(image(im.relId, im.id, cx, cy, im.file));
          if (b.cap) A(caption(b.cap));
        }
      }
    }
  }

  /* 参考文献 */
  A(heading(content.refsTitle));
  content.refs.forEach((r, i) => A(p(`[${i + 1}] ${r}`, { indent: false })));

  /* 附录 */
  for (const sec of content.appendix) {
    A(heading(sec.h));
    for (const b of sec.body) {
      if (typeof b === 'string') A(p(b));
      else if (b.t === 'code') A(code(b.v));
      else if (b.t === 'table') A(table(b.rows, b.widths, { header: b.header !== false, size: b.size || 18 }));
      else if (b.t === 'fig') {
        const im = figs[b.key];
        if (im && !im.hidden) {
          A(image(im.relId, im.id, im.cx, im.cy, im.file));
          if (b.cap) A(caption(b.cap));
        }
      }
    }
  }

  return parts.join('');
}

/* ============================ 主流程 ============================ */
function main() {
  const tpl = unzipSync(fs.readFileSync(TEMPLATE));
  const docXml = tpl.get('word/document.xml').toString('utf8');
  const sectPr = (/<w:sectPr[\s\S]*?<\/w:sectPr>/.exec(docXml) || [''])[0];

  // 收集图片
  const pics = [
    { key: 'fig1', file: 'fig1.png', w: 1000, h: 520, note: '知识图谱结构' },
    { key: 'fig7', file: 'fig7.png', w: 1040, h: 430, note: '知识表示方法对比' },
    { key: 'fig9', file: 'fig9.png', w: 1000, h: 400, note: '系统架构' },
    { key: 'fig2', file: 'fig2.png', w: 1020, h: 300, note: 'DGA推理链' },
    { key: 'fig3', file: 'fig3.png', w: 1000, h: 420, note: '推理机流程' },
    { key: 'fig4', file: 'fig4.png', w: 880, h: 400, note: '准确率' },
    { key: 'fig5', file: 'fig5.png', w: 920, h: 380, note: '耗时对比' },
    { key: 'fig6', file: 'fig6.png', w: 880, h: 360, note: '知识增强规模' },
    { key: 'fig8', file: 'fig8.png', w: 1000, h: 400, note: '局限与改进' },
  ];
  const MAX_W = 5_600_000; // 约 15.6cm
  const media = [];
  const rels = [];
  let rid = 10;
  pics.forEach((pic, i) => {
    const src = path.join(CHART_DIR, pic.file);
    if (!fs.existsSync(src)) { pic.missing = true; return; }
    const scale = Math.min(MAX_W / (pic.w * 9525), 1);
    pic.cx = Math.round(pic.w * 9525 * scale);
    pic.cy = Math.round(pic.h * 9525 * scale);
    pic.relId = `rId${++rid}`;
    pic.id = 100 + i;
    media.push({ name: `word/media/${pic.file}`, data: fs.readFileSync(src) });
    rels.push(`<Relationship Id="${pic.relId}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/${pic.file}"/>`);
  });
  const available = pics.filter((p) => !p.missing);

  // 调试开关：SKIP_IMAGES=1 时只输出文字（用于定位排版问题），并把输出改名
  const skipImages = process.env.SKIP_IMAGES === '1';
  if (skipImages) for (const p of available) p.hidden = true;

  // Content_Types 追加 png 默认类型（模版中原本没有）
  let ct = tpl.get('[Content_Types].xml').toString('utf8');
  if (!ct.includes('Extension="png"')) {
    ct = ct.replace('<Default Extension="xml"', '<Default Extension="png" ContentType="image/png"/><Default Extension="xml"');
  }

  const body = process.env.FULLTEXT === '1'
    ? buildFullText()
    : (process.env.BODYMODE
      ? buildMode(process.env.BODYMODE, available)
      : buildBody(available, skipImages));
  const newDoc = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><w:body>${body}${sectPr || ''}</w:body></w:document>`;

  // 原 document.xml.rels 追加图片关系
  let docRels = tpl.get('word/_rels/document.xml.rels').toString('utf8');
  docRels = docRels.replace('</Relationships>', rels.join('') + '</Relationships>');

  const files = [];
  for (const [name, data] of tpl) {
    if (name === 'word/document.xml') files.push({ name, data: Buffer.from(newDoc, 'utf8') });
    else if (name === 'word/_rels/document.xml.rels') files.push({ name, data: Buffer.from(docRels, 'utf8') });
    else if (name === '[Content_Types].xml') files.push({ name, data: Buffer.from(ct, 'utf8') });
    else files.push({ name, data });
  }
  for (const m of media) files.push(m);

  const outPath = process.env.OUT_NAME
    ? path.join(ROOT, 'results', process.env.OUT_NAME)
    : (skipImages ? OUT_DOCX.replace('.docx', '-无图调试.docx') : OUT_DOCX);
  fs.writeFileSync(outPath, zipSync(files));
  const OUT_USED = outPath;
  const stat = fs.statSync(OUT_USED);
  console.log(`Word 报告已生成：${OUT_USED}`);
  console.log(`  大小 ${(stat.size / 1024).toFixed(1)} KB，插图 ${media.length} 张`);
  const words = content.sections.reduce((s, sec) => s + sec.body.filter((b) => typeof b === 'string').reduce((a, b) => a + b.length, 0), 0);
  console.log(`  正文字数约 ${words} 字（不含表格与图注）`);
}

if (require.main === module) main();
module.exports = { main };
