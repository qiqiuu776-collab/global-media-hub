// A tiny Chrome DevTools Protocol driver — no external packages.
// Node 22+ has a global WebSocket, so this needs nothing installed.
// usage: node _scratch/cdp.mjs <url> <script.mjs>
import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';

export async function launch(opts = {}) {
  const headless = opts.headless !== false;
  const port = 9222 + Math.floor(Math.random() * 500);
  const dir = mkdtempSync(join(tmpdir(), 'cdp-'));
  const args = [
    '--hide-scrollbars', '--mute-audio', '--no-first-run',
    `--remote-debugging-port=${port}`, `--user-data-dir=${dir}`,
    '--window-size=1400,900', 'about:blank'
  ];
  if (headless) args.unshift('--headless=new', '--disable-gpu', '--use-gl=swiftshader', '--enable-unsafe-swiftshader');
  else args.unshift(
    // a window that is occluded or in the background gets its rAF throttled
    // to zero, which makes frame timing meaningless
    '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding',
    '--disable-background-timer-throttling', '--disable-features=CalculateNativeWinOcclusion',
    '--window-position=0,0'
  );
  const proc = spawn(CHROME, args, { stdio: 'ignore' });
  // wait for the debugging endpoint
  let target = null;
  for (let i = 0; i < 60; i++) {
    await new Promise(r => setTimeout(r, 250));
    try {
      const r = await fetch(`http://127.0.0.1:${port}/json/list`);
      const list = await r.json();
      target = list.find(t => t.type === 'page');
      if (target) break;
    } catch { /* not up yet */ }
  }
  if (!target) { proc.kill(); throw new Error('chrome did not come up'); }
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });

  let id = 0;
  const pending = new Map();
  const events = [];
  ws.onmessage = (m) => {
    const msg = JSON.parse(m.data);
    if (msg.id !== undefined) {
      const p = pending.get(msg.id); pending.delete(msg.id);
      if (msg.error) p.rej(new Error(JSON.stringify(msg.error)));
      else p.res(msg.result);
    } else events.push(msg);
  };
  const send = (method, params = {}) => new Promise((res, rej) => {
    const i = ++id; pending.set(i, { res, rej });
    ws.send(JSON.stringify({ id: i, method, params }));
  });
  const api = {
    send, events, proc, port,
    async goto(url) {
      await send('Page.enable'); await send('Runtime.enable'); await send('Log.enable');
      await send('Page.navigate', { url });
      await new Promise(r => setTimeout(r, 600));
    },
    async eval(expr) {
      const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || 'eval threw');
      return r.result.value;
    },
    async shot(path, opts = {}) {
      const params = { format: 'png' };
      if (opts.full) {
        const m = await send('Page.getLayoutMetrics');
        const size = m.cssContentSize;
        params.captureBeyondViewport = true;
        params.clip = {
          x: 0, y: 0,
          width: Math.ceil(size.width),
          height: Math.ceil(opts.maxHeight ? Math.min(size.height, opts.maxHeight) : size.height),
          scale: 1,
        };
      }
      const r = await send('Page.captureScreenshot', params);
      writeFileSync(path, Buffer.from(r.data, 'base64'));
      return path;
    },
    async addInit(source) {
      await send('Page.addScriptToEvaluateOnNewDocument', { source });
    },
    async click(x, y) {
      for (const type of ['mousePressed', 'mouseReleased']) {
        await send('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1, buttons: type === 'mousePressed' ? 1 : 0 });
      }
    },
    async wait(ms) { await new Promise(r => setTimeout(r, ms)); },
    close() { try { ws.close(); } catch {} proc.kill(); }
  };
  return api;
}
