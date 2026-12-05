// Check that the dashboard's dynamic data actually renders, and that the
// world page loads three.js from the local copy (not the CDN fallback).
//
//   node tools/check-data.mjs

import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', 'site');
const PORT = 8182;

const server = createServer(async (req, res) => {
  const p = normalize(decodeURIComponent(req.url.split('?')[0])).replace(/^[/\\]+/, '');
  try {
    const buf = await readFile(join(ROOT, p === '' ? 'index.html' : p));
    const T = extname(p);
    const CT = T === '.json' ? 'application/json'
      : T === '.js' ? 'text/javascript; charset=utf-8'
      : T === '.css' ? 'text/css; charset=utf-8'
      : 'text/html; charset=utf-8';
    res.writeHead(200, { 'content-type': CT });
    res.end(buf);
  } catch { res.writeHead(404); res.end('x'); }
});
await new Promise(r => server.listen(PORT, '127.0.0.1', r));

const b = await launch({ headless: true });

await b.goto(`http://127.0.0.1:${PORT}/dashboard.html`);
await b.wait(1200);
console.log('--- dashboard ---');
console.log(await b.eval(`(() => {
  const n = id => document.getElementById(id);
  const rows = id => n(id) ? n(id).querySelectorAll('tr').length : -1;
  return {
    stamp: n('stamp')?.innerText,
    kpiCount: n('kpis')?.children.length,
    kpiText: n('kpis')?.innerText.slice(0, 220),
    loadError: n('load-error')?.hidden === false ? n('load-error').innerText : null,
    studioTiles: n('studio-tiles')?.children.length,
    draftRows: rows('draft-body'),
    profileBody: n('profile-body')?.innerText.length,
    audienceRows: rows('audience-body'),
    postsRows: rows('posts-body'),
    decayRows: rows('decay-body'),
    questionRows: rows('question-body'),
    clusterRows: rows('cluster-body'),
    bpGrid: n('bp-grid')?.children.length,
    coverageRows: rows('coverage-body'),
    limits: n('limits-list')?.children.length,
    sections: [...document.querySelectorAll('.sec[id]')].map(s => s.id),
    legacyAnchors: [...document.querySelectorAll('.legacy-anchor')].map(a => a.id),
  };
})()`));

// the old dashboard's own nav used these ids
console.log('--- legacy deep links resolve ---');
console.log(await b.eval(`(() => {
  const ids = ['drafts','profile','performance','behaviour','semantic','coverage','framework'];
  return ids.map(id => id + ': ' + (document.getElementById(id) ? 'ok' : 'MISSING'));
})()`));

await b.goto(`http://127.0.0.1:${PORT}/world/index.html`);
await b.wait(2500);
console.log('--- world ---');
console.log(await b.eval(`(() => ({
  canvas: !!document.querySelector('canvas'),
  canvasSize: (() => { const c = document.querySelector('canvas'); return c ? c.width + 'x' + c.height : null })(),
  threeFrom: performance.getEntriesByType('resource').map(e => e.name).filter(n => /three/.test(n)),
  gateText: (document.getElementById('gate')?.innerText || '').slice(0, 120),
}))()`));

b.close();
server.close();
