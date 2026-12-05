// Run an expression in the live page and print the result.
//   node tools/eval-page.mjs "<expression>"
// The expression has `T` (window.__test) in scope.
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', 'site');
/* the expression may be given inline, or as a file: node tools/eval-page.mjs @file.js */
let expr = process.argv[2] || '';
if (expr.startsWith('@')) expr = await readFile(process.argv[2].slice(1), 'utf8');
if (!expr) { console.error('usage: node tools/eval-page.mjs "<expression>" | @file.js'); process.exit(1); }

const server = createServer(async (req, res) => {
  const p = normalize(decodeURIComponent(req.url.split('?')[0])).replace(/^[/\\]+/, '');
  try {
    const buf = await readFile(join(ROOT, p === '' ? 'index.html' : p));
    res.writeHead(200, { 'content-type': extname(p) === '.js' ? 'text/javascript' : 'text/html; charset=utf-8' });
    res.end(buf);
  } catch { res.writeHead(404); res.end('x'); }
});
await new Promise(r => server.listen(8180, '127.0.0.1', r));

const b = await launch({ headless: true });
await b.goto('http://127.0.0.1:8180/world/index.html');
await b.wait(4500);
if(!(await b.eval('!!window.__test'))) await b.goto('http://127.0.0.1:8180/index.html');
await b.wait(2500);
const out = await b.eval(`(()=>{const T=window.__test; return JSON.stringify((()=>{${expr}})(),null,1)})()`);
console.log(typeof out === 'string' ? out : JSON.stringify(out, null, 1));
await b.close();
server.close();
