// Check for horizontal overflow on every page at phone width, and report the
// elements that stick out.
//
//   node tools/check-layout.mjs

import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', 'site');
const PORT = 8191;

const srv = createServer(async (req, res) => {
  const p = normalize(decodeURIComponent(req.url.split('?')[0]).split('/').filter(Boolean).join('/'));
  try {
    const buf = await readFile(join(ROOT, p === '' ? 'index.html' : p));
    const T = extname(p);
    const CT = T === '.json' ? 'application/json'
      : T === '.js' ? 'text/javascript'
      : T === '.css' ? 'text/css'
      : 'text/html; charset=utf-8';
    res.writeHead(200, { 'content-type': CT });
    res.end(buf);
  } catch { res.writeHead(404); res.end('x'); }
});
await new Promise(r => srv.listen(PORT, '127.0.0.1', r));

const PAGES = ['/index.html', '/intelligence.html', '/research.html', '/dashboard.html'];
const b = await launch({ headless: true });

for (const width of [390, 1440]) {
  await b.send('Emulation.setDeviceMetricsOverride', { width, height: width === 390 ? 844 : 900, deviceScaleFactor: 1, mobile: width === 390 });
  for (const page of PAGES) {
    await b.goto(`http://127.0.0.1:${PORT}${page}`);
    await b.wait(900);
    const out = await b.eval(`(() => {
      const vw = document.documentElement.clientWidth;
      const bad = [];
      document.querySelectorAll('body *').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) return;
        if (r.right > vw + 1 || r.left < -1) {
          bad.push(el.tagName.toLowerCase() + '.' + (el.className || '').toString().split(' ')[0]
                   + ' [' + Math.round(r.left) + '..' + Math.round(r.right) + ']');
        }
      });
      return {
        vw,
        scrollW: document.documentElement.scrollWidth,
        offenders: [...new Set(bad)].slice(0, 12),
      };
    })()`);
    console.log(`${page} @${width}`, JSON.stringify(out));
  }
}

b.close();
srv.close();
