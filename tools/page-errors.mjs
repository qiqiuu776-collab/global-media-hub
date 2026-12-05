// Print whatever the page says on the console: the errors, mostly.
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';
import { launch } from './cdp.mjs';

const ROOT = join(process.cwd(), 'site');
const server = createServer(async (req, res) => {
  const p = normalize(decodeURIComponent(req.url.split('?')[0])).replace(/^[/\\]+/, '');
  try {
    const buf = await readFile(join(ROOT, p === '' ? 'index.html' : p));
    res.writeHead(200, { 'content-type': extname(p) === '.js' ? 'text/javascript' : 'text/html; charset=utf-8' });
    res.end(buf);
  } catch { res.writeHead(404); res.end('x'); }
});
await new Promise(r => server.listen(8183, '127.0.0.1', r));
const b = await launch({ headless: true });
await b.goto('http://127.0.0.1:8183/world/index.html');
await b.wait(3500);
for (const e of b.events) {
  if (e.method === 'Runtime.exceptionThrown')
    console.log('EXCEPTION', JSON.stringify(e.params.exceptionDetails).slice(0, 1200));
  if (e.method === 'Runtime.consoleAPICalled' && e.params.type === 'error')
    console.log('CONSOLE', JSON.stringify(e.params.args).slice(0, 600));
  if (e.method === 'Log.entryAdded' && e.params.entry.level === 'error')
    console.log('LOG', e.params.entry.text.slice(0, 600));
}
console.log('__test?', await b.eval('!!window.__test'));
await b.close();
server.close();
process.exit(0);
