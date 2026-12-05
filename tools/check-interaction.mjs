// Click things for real: open the mobile drawer, walk the dashboard's
// sub-section nav, and check the drawer's links land where they claim.
//
//   node tools/check-interaction.mjs

import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', 'site');
const PORT = 8184;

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

/* ---------------------------------------------------------- mobile drawer */
await b.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
await b.goto(`http://127.0.0.1:${PORT}/index.html`);
await b.wait(700);

const box = await b.eval(`(() => {
  const t = document.querySelector('.nav-toggle');
  const r = t.getBoundingClientRect();
  return { x: r.x + r.width / 2, y: r.y + r.height / 2, visible: r.width > 0 && r.height > 0 };
})()`);
console.log('toggle button:', box);

await b.click(box.x, box.y);
await b.wait(400);
console.log('after click ->', await b.eval(`(() => ({
  navOpen: document.body.classList.contains('nav-open'),
  scrimOn: document.querySelector('.scrim').classList.contains('is-on'),
  sideLeft: document.getElementById('side').getBoundingClientRect().left,
  sideWidth: document.getElementById('side').getBoundingClientRect().width,
  drawerVisible: getComputedStyle(document.getElementById('side')).transform,
}))()`));
await b.shot(join(HERE, '..', '_scratch', 'shots', 'overview-phone-drawer.png'));

// the drawer links must be reachable and lead somewhere real
console.log('drawer links:', await b.eval(`(() => {
  const side = document.getElementById('side');
  const r = side.getBoundingClientRect();
  return [...side.querySelectorAll('a[href]')].map(a => {
    const b = a.getBoundingClientRect();
    return { text: a.textContent.trim().slice(0, 22), href: a.getAttribute('href'),
             onScreen: b.x >= r.x - 1 && b.y >= 0 && b.bottom <= window.innerHeight + 1 };
  });
})()`));

/* ------------------------------------------- dashboard section navigation */
await b.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await b.goto(`http://127.0.0.1:${PORT}/dashboard.html`);
await b.wait(900);

const links = await b.eval(`(() => {
  const out = [];
  for (const a of document.querySelectorAll('.side-children a[data-section]')) {
    const r = a.getBoundingClientRect();
    out.push({ id: a.getAttribute('data-section'), x: r.x + r.width / 2, y: r.y + r.height / 2 });
  }
  return out;
})()`);

for (const l of links) {
  await b.click(l.x, l.y);
  await b.wait(700);
  const res = await b.eval(`(() => {
    const h = document.querySelector('.shell-head').getBoundingClientRect().height;
    const node = document.getElementById('${l.id}');
    const top = node.getBoundingClientRect().top;
    return {
      hash: location.hash,
      sectionTop: Math.round(top),
      headerH: Math.round(h),
      current: [...document.querySelectorAll('.side-children a.is-current')].map(a => a.getAttribute('data-section')),
    };
  })()`);
  console.log('clicked', l.id, '->', JSON.stringify(res));
}

// the tree must collapse and expand
const chev = await b.eval(`(() => {
  const c = document.querySelector('.side-chev');
  const r = c.getBoundingClientRect();
  return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
})()`);
await b.click(chev.x, chev.y);
await b.wait(300);
console.log('tree after chevron click ->', await b.eval(`(() => ({
  open: document.getElementById('side-tree').classList.contains('is-open'),
  collapsed: document.getElementById('side-tree').classList.contains('is-collapsed'),
  expanded: document.querySelector('.side-chev').getAttribute('aria-expanded'),
}))()`));

b.close();
srv.close();
