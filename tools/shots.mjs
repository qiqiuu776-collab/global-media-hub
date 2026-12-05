// Shoot the site into a tidy folder for review.
//
//   node tools/shots.mjs [outDir]

import { createServer } from 'node:http';
import { readFile, mkdir } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', 'site');
const OUT = process.argv[2] ? join(process.argv[2]) : join(HERE, '..', '_scratch', 'review');
const PORT = 8190;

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

async function desktop() {
  await b.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  const shots = [
    ['/index.html', null, '01-overview-hero'],
    ['/index.html', 'work', '02-overview-work'],
    ['/index.html', 'focus', '03-overview-focus'],
    ['/intelligence.html', null, '04-intelligence'],
    ['/intelligence.html', 'topics', '05-intelligence-topics'],
    ['/research.html', null, '06-research'],
    ['/dashboard.html', null, '07-dashboard-top'],
    ['/dashboard.html', 'distribution', '08-dashboard-distribution'],
    ['/dashboard.html', 'methodology', '09-dashboard-methodology'],
  ];
  for (const [path, id, name] of shots) {
    await b.goto(`http://127.0.0.1:${PORT}${path}`);
    await b.wait(1200);
    if (id) {
      await b.eval(`document.getElementById('${id}').scrollIntoView({block:'start'})`);
      await b.wait(600);
    }
    await b.shot(join(OUT, `${name}.png`));
    console.log('shot', name);
  }
}

async function phone() {
  await b.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  for (const [path, name] of [['/index.html', '10-overview-phone'], ['/intelligence.html', '11-intelligence-phone'], ['/dashboard.html', '12-dashboard-phone']]) {
    await b.goto(`http://127.0.0.1:${PORT}${path}`);
    await b.wait(1200);
    await b.shot(join(OUT, `${name}.png`));
    console.log('shot', name);
  }
  // the drawer, opened by a real click
  await b.goto(`http://127.0.0.1:${PORT}/index.html`);
  await b.wait(1000);
  const t = await b.eval(`(() => {
    const r = document.querySelector('.nav-toggle').getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  })()`);
  await b.click(t.x, t.y);
  await b.wait(600);
  await b.shot(join(OUT, '14-overview-drawer.png'));
  console.log('shot 14-overview-drawer');
}

async function world() {
  await b.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await b.goto(`http://127.0.0.1:${PORT}/world/index.html`);
  await b.wait(2500);
  await b.shot(join(OUT, '15-world-gate.png'));
  console.log('shot 15-world-gate');

  const qa = await b.eval(`(() => {
    const t = [...document.querySelectorAll('#gate .gopt')].find(x => /Quick Access/i.test(x.innerText));
    const r = t.getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  })()`);
  await b.click(qa.x, qa.y);
  await b.wait(1200);
  await b.shot(join(OUT, '16-world-quickaccess.png'));
  console.log('shot 16-world-quickaccess');

  await b.goto(`http://127.0.0.1:${PORT}/world/index.html`);
  await b.wait(2500);
  const ex = await b.eval(`(() => {
    const t = [...document.querySelectorAll('#gate .gopt')].find(x => /Explore/i.test(x.innerText));
    const r = t.getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  })()`);
  await b.click(ex.x, ex.y);
  await b.wait(3000);
  await b.shot(join(OUT, '17-world-scene.png'));
  console.log('shot 17-world-scene');
}

await desktop();
await phone();
await world();

b.close();
srv.close();
console.log('\n->', OUT);
