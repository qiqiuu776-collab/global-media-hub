// Full-page renders of the public pages and the dashboard, for review.
//
//   node tools/effects.mjs

import { createServer } from 'node:http';
import { readFile, mkdir } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', 'site');
const OUT = join(HERE, '..', '_scratch', 'effects');
const PORT = 8192;

await mkdir(OUT, { recursive: true });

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

const b = await launch({ headless: true });

const JOBS = [
  ['/index.html', 'effect-1-overview.png', 1440, 900, false, null],
  ['/intelligence.html', 'effect-2-intelligence.png', 1440, 900, false, null],
  ['/research.html', 'effect-3-research-detail.png', 1440, 900, false, null],
  ['/dashboard.html', 'effect-4-dashboard.png', 1440, 900, false, 3200],
  ['/index.html', 'effect-5-overview-mobile.png', 390, 844, true, null],
];

for (const [path, name, w, h, mobile, maxH] of JOBS) {
  await b.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile });
  await b.goto(`http://127.0.0.1:${PORT}${path}`);
  await b.wait(1400);
  await b.shot(join(OUT, name), { full: true, maxHeight: maxH || undefined });
  console.log('effect', name);
}

b.close();
srv.close();
console.log('->', OUT);
