// Audit the static site: load every page, collect console errors and failed
// requests, check that every internal link resolves, and shoot each page at
// desktop and phone width.
//
//   node tools/audit-site.mjs
//
// Screenshots land in _scratch/shots/.

import { createServer } from 'node:http';
import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', 'site');
const SHOTS = join(HERE, '..', '_scratch', 'shots');
const PORT = 8181;

const TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.woff2': 'font/woff2',
};

const server = createServer(async (req, res) => {
  const p = normalize(decodeURIComponent(req.url.split('?')[0])).replace(/^[/\\]+/, '');
  try {
    const buf = await readFile(join(ROOT, p === '' ? 'index.html' : p));
    res.writeHead(200, { 'content-type': TYPES[extname(p)] || 'application/octet-stream' });
    res.end(buf);
  } catch {
    res.writeHead(404); res.end('not found');
  }
});
await new Promise(r => server.listen(PORT, '127.0.0.1', r));
await mkdir(SHOTS, { recursive: true });

const PAGES = [
  { path: '/index.html', name: 'overview' },
  { path: '/dashboard.html', name: 'dashboard' },
  { path: '/overview.html', name: 'overview-alias' },
  { path: '/global-media-hub/index.html', name: 'legacy-path' },
  { path: '/intelligence.html', name: 'intelligence' },
  { path: '/research.html', name: 'research' },
  { path: '/world/index.html', name: 'world' },
];

const VIEWS = [
  { tag: 'desktop', width: 1440, height: 900, mobile: false },
  { tag: 'phone', width: 390, height: 844, mobile: true },
];

const b = await launch({ headless: true });
const report = [];

for (const page of PAGES) {
  for (const view of VIEWS) {
    await b.send('Emulation.setDeviceMetricsOverride', {
      width: view.width, height: view.height,
      deviceScaleFactor: 1, mobile: view.mobile,
    });
    await b.goto(`http://127.0.0.1:${PORT}${page.path}`);
    await b.wait(900);

    // console errors and failed requests since the last navigation
    const errs = b.events
      .filter(e => e.method === 'Runtime.consoleAPICalled' && e.params.type === 'error')
      .map(e => e.params.args.map(a => a.value ?? a.description ?? a.type).join(' '));
    const failed = b.events
      .filter(e => e.method === 'Runtime.exceptionThrown')
      .map(e => e.params.exceptionDetails?.exception?.description || 'exception');
    const notFound = b.events
      .filter(e => e.method === 'Network.loadingFailed')
      .map(e => e.params.errorText);

    const info = await b.eval(`(() => {
      const links = [...document.querySelectorAll('a[href]')]
        .map(a => a.getAttribute('href'))
        .filter(h => h && !/^(mailto:|tel:|javascript:|#|https?:)/.test(h));
      const anchors = [...document.querySelectorAll('a[href^="#"]')]
        .map(a => a.getAttribute('href').slice(1))
        .filter(id => id && !document.getElementById(id));
      return {
        title: document.title,
        links: [...new Set(links)],
        brokenAnchors: [...new Set(anchors)],
        scrollH: document.documentElement.scrollHeight,
        text: document.body.innerText.length,
      };
    })()`);

    const file = join(SHOTS, `${page.name}-${view.tag}.png`);
    await b.shot(file);

    // check every internal link resolves
    const linkStatus = [];
    for (const href of info.links) {
      const r = await fetch(`http://127.0.0.1:${PORT}/${href.replace(/^\//, '')}`);
      linkStatus.push(`${r.status} ${href}`);
    }

    report.push({
      page: page.path, view: view.tag,
      title: info.title,
      consoleErrors: errs, exceptions: failed, networkFailed: notFound,
      brokenAnchors: info.brokenAnchors,
      badLinks: linkStatus.filter(s => !s.startsWith('2')),
      scrollH: info.scrollH, textLen: info.text,
    });

    // reset event log for the next page
    b.events.length = 0;
  }
}

b.close();
server.close();
await writeFile(join(SHOTS, 'report.json'), JSON.stringify(report, null, 2));
console.log(JSON.stringify(report, null, 2));
