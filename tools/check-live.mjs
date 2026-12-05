// Check the published site, not the working copy: load every page from
// GitHub Pages and confirm it renders, with no console errors.
//
//   node tools/check-live.mjs

import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const BASE = 'https://qiqiuu776-collab.github.io/global-media-hub';

const PAGES = [
  ['/', 'Overview', 'h1'],
  ['/intelligence.html', 'Intelligence', 'h1'],
  ['/research.html', 'Research Detail', 'h1'],
  ['/dashboard.html', 'Account Dashboard', '#kpis'],
  ['/world/index.html', '3D world', 'canvas'],
];

const b = await launch({ headless: true });
await b.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

for (const [path, name, sel] of PAGES) {
  await b.goto(BASE + path);
  await b.wait(2200);
  const errs = b.events
    .filter(e => e.method === 'Runtime.consoleAPICalled' && e.params.type === 'error')
    .map(e => e.params.args.map(a => a.value ?? a.description ?? '').join(' '));
  const exc = b.events
    .filter(e => e.method === 'Runtime.exceptionThrown')
    .map(e => e.params.exceptionDetails?.exception?.description || 'exception');
  const state = await b.eval(`(() => {
    const el = document.querySelector('${sel}');
    return {
      title: document.title,
      present: !!el,
      text: el ? el.innerText.slice(0, 60).replace(/\\n/g, ' | ') : null,
      kpis: document.querySelectorAll('#kpis .kpi').length,
      rows: document.querySelectorAll('tbody tr').length,
    };
  })()`);
  console.log(`${path.padEnd(22)} ${name.padEnd(18)} ${state.present ? 'OK ' : 'MISSING'} ` +
              `| ${state.text} | kpis ${state.kpis} rows ${state.rows}` +
              (errs.length ? ` | console errors: ${errs.join(' / ')}` : '') +
              (exc.length ? ` | exceptions: ${exc.join(' / ')}` : ''));
  b.events.length = 0;
}

b.close();
