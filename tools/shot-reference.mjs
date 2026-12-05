// A picture of the reference, and a picture of our world side by side.
//
//   node tools/shot-reference.mjs
//
// The reference is only an artistic direction: it is not copied, and its
// picture is kept out of the repository (ref/ is in .gitignore).
import { createServer } from 'node:http';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', 'site');
const REF = join(HERE, '..', 'ref');
await mkdir(REF, { recursive: true });

const server = createServer(async (req, res) => {
  const p = normalize(decodeURIComponent(req.url.split('?')[0])).replace(/^[/\\]+/, '');
  try {
    const buf = await readFile(join(ROOT, p === '' ? 'index.html' : p));
    const type = extname(p) === '.js' ? 'text/javascript'
      : extname(p) === '.json' ? 'application/json'
      : extname(p) === '.css' ? 'text/css' : 'text/html; charset=utf-8';
    res.writeHead(200, { 'content-type': type });
    res.end(buf);
  } catch { res.writeHead(404); res.end('x'); }
});
await new Promise(r => server.listen(8188, '127.0.0.1', r));

const b = await launch({ headless: process.env.HEADFUL ? false : true });
await b.send('Emulation.setDeviceMetricsOverride',
  { width: 1200, height: 800, deviceScaleFactor: 1, mobile: false });

/* the reference */
await b.goto('https://akella.github.io/codevember-2026/13/');
await b.wait(9000);
/* the labyrinth only starts when the page is touched */
await b.click(600,400);
await b.wait(10000);
await b.shot(join(REF, 'cover.jpg'));
const ref = null;
await b.shot(join(HERE, 'ref-cover.jpg'));
console.log('the reference ->', join(REF, 'cover.jpg')); 

/* our world, at the same size */
await b.close();
const b2 = await launch({ headless: true });
await b2.send('Emulation.setDeviceMetricsOverride',
  { width: 1200, height: 800, deviceScaleFactor: 1, mobile: false });
await b2.goto('http://127.0.0.1:8188/world/index.html');
await b.wait(4500);
const ours = await b2.eval(`(async()=>{
  const T=window.__test;
  for(const id of ['anchors','hint','card','qa','scrim']){
    const e=document.getElementById(id); if(e) e.style.display='none';
  }
  document.querySelectorAll('.anchor').forEach(e=>e.style.display='none');
  const cv=T.renderer.domElement;
  T.renderer.render(T.scene,T.camera);
  return cv.toDataURL('image/png');
})()`);
await writeFile(join(HERE, '..', '_scratch', 'shots', 'light-ours.png'), Buffer.from(ours.split(',')[1], 'base64'));
await writeFile(join(HERE, 'ref-ours.png'), Buffer.from(ours.split(',')[1], 'base64'));
console.log('our world ->', join(HERE, '..', '_scratch', 'shots', 'light-ours.png'));

/* and the two side by side */
const refData='data:image/jpeg;base64,'+(await readFile(join(HERE,'ref-cover.jpg'))).toString('base64');
const side = await b2.eval(`(async()=>{
  const load=(src)=>new Promise(r=>{const i=new Image(); i.onload=()=>r(i); i.onerror=()=>r(null); i.src=src;});
  const one=await load(${JSON.stringify(ours)});
  const two=await load(${JSON.stringify(refData)});
  if(!one) return null;
  const W=1200, H=800;
  const c=document.createElement('canvas');
  c.width=W*2; c.height=H;
  const g=c.getContext('2d');
  g.fillStyle='#222'; g.fillRect(0,0,c.width,c.height);
  g.drawImage(one,0,0,W,H);
  if(two) g.drawImage(two,W,0,W,H);
  g.fillStyle='#fff'; g.font='20px monospace';
  g.fillText("LYNDRA WORLD",20,H-20);
  if(two) g.fillText("the reference",W+20,H-20);
  return c.toDataURL('image/png');
})()`);
await writeFile(join(HERE, '..', '_scratch', 'shots', 'light-side-by-side.png'),
  Buffer.from(side.split(',')[1], 'base64'));
console.log('side by side ->', join(HERE, '..', '_scratch', 'shots', 'light-side-by-side.png'));
await b2.close();
server.close();
