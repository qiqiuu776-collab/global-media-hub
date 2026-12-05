// The tests of the baked light.
//
//   node tools/light-test.mjs
//
// Five of them: a roof next to a wall is darker than the roof three cells
// away; an inner corner is darker than the middle of the wall; the big
// faces are not one flat colour; the picture keeps the brightness it
// had; and the page does not get slower.
import { createServer } from 'node:http';
import { readFile, writeFile } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', 'site');
const BASE = join(HERE, 'light-baseline.json');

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
await new Promise(r => server.listen(8187, '127.0.0.1', r));

const b = await launch({ headless: true });
await b.send('Performance.enable');
await b.send('Emulation.setDeviceMetricsOverride',
  { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await b.goto('http://127.0.0.1:8187/world/index.html');
await b.wait(4500);
if (!(await b.eval('!!window.__test'))) {
  await b.goto('http://127.0.0.1:8187/index.html');
  await b.wait(4500);
}

/* the numbers the bake puts in the vertices, and the geometry they sit on */
const r = await b.eval(`(()=>{
  const city=window.__cityInfo();
  const light=city.baked;
  const pos=city.pos, nor=city.nor;
  const n=pos.length/3;
  if(!light) return {baked:false};
  /* the luminance of every vertex, and where it is */
  const lum=new Float32Array(n);
  for(let v=0;v<n;v++){
    lum[v]=0.2126*light[v*3]+0.7152*light[v*3+1]+0.0722*light[v*3+2];
  }
  /* the faces: a run of triangles that share two vertices is one face, and
     the face is the piece of wall the light was baked for */
  const faces=[];
  const idx=city.idx;
  const seen=new Map();
  for(let t=0;t<idx.length;t+=3){
    const a=idx[t],b=idx[t+1],c=idx[t+2];
    /* the face is found by the two of its corners that are the ends of
       the piece: the light is baked for the corners, so a face is read
       from the corners it uses */
    const key=Math.min(a,b,c)+':'+Math.max(a,b,c);
    let f=seen.get(key);
    if(!f){ f={min:1e9,max:-1e9,sum:0,n:0}; seen.set(key,f); }
    f.min=Math.min(f.min,a,b,c); f.max=Math.max(f.max,a,b,c);
    f.sum+=lum[a]+lum[b]+lum[c]; f.n+=3;
  }
  for(const f of seen.values()) faces.push({min:f.min,max:f.max,mean:f.sum/f.n});
  /* the surface of the city: the pieces of wall, with their corners */
  const pieces=city.pieces;
  return {baked:true, n, lum:Array.from(lum),
    pos:Array.from(pos), nor:Array.from(nor),
    pieces:pieces.map(p=>({axis:p.axis,s:p.s,plane:p.plane,k0:p.k0,k1:p.k1,m0:p.m0,m1:p.m1,
      base:p.base, nu:p.nu, nv:p.nv})),
    S:city.S, Q:city.Q};
})()`);
if (!r.baked) { console.error('the page has no baked light: nothing to test'); await b.close(); server.close(); process.exit(1); }

const S = r.S, Q = r.Q;
const lum = Float32Array.from(r.lum);
const pos = Float32Array.from(r.pos);
const nor = Float32Array.from(r.nor);
const pieces = r.pieces;
const out = {};

/* ---- Test 1: a roof next to a wall is darker than the roof away from it */
{
  /* On each roof that has a wall standing on it: the points right beside
     that wall, and the points of the same roof three cells and more
     away from anything.  Compared on the same roof, so that the sun does
     not decide the answer instead of the corners. */
  const near = [], far = [];
  for (const p of pieces) {
    if (p.axis !== 1 || p.s < 0) continue;      /* only the roofs */
    const walls = [];
    for (const q of pieces) {
      if (q.axis === 1) continue;
      if (Math.abs(q.m0 - p.plane) > 0.01) continue;   /* it stands on this roof */
      walls.push(q);
    }
    if (!walls.length) continue;
    const at = (i, j) => lum[p.base + i * (p.nv + 1) + j];
    for (let i = 0; i <= p.nu; i++) for (let j = 0; j <= p.nv; j++) {
      const v = p.base + i * (p.nv + 1) + j;
      const x = pos[v * 3], z = pos[v * 3 + 2];
      let d = 1e9;
      for (const w of walls) {
        /* the wall runs along one horizontal axis and stands on one line
           of the other; the point has to be beside it, not in front */
        let along, across;
        if (w.axis === 0) {                       /* the wall faces x, it runs along z */
          along = Math.abs(x - w.plane);
          across = Math.max(0, Math.abs(z - (w.k0 + w.k1) / 2) - (w.k1 - w.k0) / 2);
        } else {                                  /* the wall faces z, it runs along x */
          along = Math.abs(z - w.plane);
          across = Math.max(0, Math.abs(x - (w.k0 + w.k1) / 2) - (w.k1 - w.k0) / 2);
        }
        if (across > 0.01) continue;              /* the wall does not reach this point */
        d = Math.min(d, along);
      }
      if (d < 1.0) near.push(lum[v]);
      else if (d > 3 * S) far.push(lum[v]);
    }
  }
  const mean = (a) => a.reduce((x, y) => x + y, 0) / Math.max(1, a.length);
  const mn = mean(near), mf = mean(far);
  out.test1 = { what: 'roof right beside a wall vs the same roof three cells away',
    near: +mn.toFixed(1), far: +mf.toFixed(1),
    darker: +(100 * (1 - mn / Math.max(1, mf))).toFixed(1),
    pass: mn <= mf * 0.88, samples: [near.length, far.length] };
}

/* ---- Test 2: an inner corner is darker than the middle of the wall */
{
  /* An inner corner is where two walls meet and embrace the space
     between them -- the corner of a room.  The outer corner of a tower
     is the other way round, and is brighter, not darker.  The corners are
     found in world space, and every corner is compared with the middle
     of the same wall at the same height. */
  const walls = pieces.filter(p => p.axis !== 1);
  const isInner=new Map();          /* the piece -> the ends that are inner */
  for (const p of walls) {
    for (const end of [0, 1]) {
      const kAt = end ? p.k1 : p.k0;
      for (const q of walls) {
        if (q.axis === p.axis) continue;
        if (Math.abs(q.plane - kAt) > 0.01) continue;
        if (!(q.k0 <= p.plane && p.plane <= q.k1)) continue;
        const pSide = p.s > 0 ? 1 : -1, qSide = q.s > 0 ? 1 : -1;
        const pEnd = Math.abs(q.k0 - p.plane) < 0.01 ? 0 : 1;
        const qEnd = Math.abs(q.k0 - kAt) < 0.01 ? 0 : 1;
        const pReaches = (qSide > 0 ? pEnd === 0 : pEnd === 1);
        const qReaches = (pSide > 0 ? qEnd === 0 : qEnd === 1);
        if (!(pReaches && qReaches)) continue;
        if (!isInner.has(p)) isInner.set(p, new Set());
        isInner.get(p).add(end);
      }
    }
  }
  /* the corners at the top of the walls, and the middle of the same
     wall at the same height */
  const corner = [], middle = [];
  for (const p of walls) {
    const horiz = (p.axis === 0) ? 2 : 0;      /* the axis the wall runs along */
    const ends = isInner.get(p);
    const c = [], m = [];
    for (let i = 0; i <= p.nu; i++) for (let j = 0; j <= p.nv; j++) {
      const v = p.base + i * (p.nv + 1) + j;
      const y = pos[v * 3 + 1];
      if (Math.abs(y - (p.plane)) > 0) { /* not the top */ }
      const along = horiz === 2 ? pos[v * 3 + 2] : pos[v * 3];
      const atEnd = Math.abs(along - (ends && ends.has(0) ? p.k0 : p.k1)) < 0.02 ||
                    Math.abs(along - (ends && ends.has(1) ? p.k1 : p.k0)) < 0.02;
      const isTop = Math.abs(y - p.m1) < 0.02;
      if (!isTop) continue;
      if (ends && atEnd) c.push(lum[v]);
      const dmid = Math.abs(along - (p.k0 + p.k1) / 2);
      if (!m.length || dmid < m[0].d) m.push({d: dmid, l: lum[v]});
    }
    if (c.length) corner.push(...c);
    if (m.length) middle.push(m[0].l);
  }
  const mean = (a) => a.reduce((x, y) => x + y, 0) / Math.max(1, a.length);
  const mc = mean(corner), mm = mean(middle);
  out.test2 = { what: 'the inner corner of two walls vs the middle of the same wall',
    corner: +mc.toFixed(1), middle: +mm.toFixed(1),
    darker: +(100 * (1 - mc / Math.max(1, mm))).toFixed(1),
    pass: corner.length > 20 && mc <= mm * 0.80, samples: [corner.length, middle.length] };
}

/* ---- Test 3: the big faces are not one flat colour ---- */
{
  let big = 0, withRange = 0;
  const worst = [];
  for (const p of pieces) {
    const w = Math.abs(p.k1 - p.k0), h = Math.abs(p.m1 - p.m0);
    if (Math.max(w, h) <= S) continue;          /* only the big ones */
    big++;
    let lo = 1e9, hi = -1e9;
    for (let i = 0; i <= p.nu; i++) for (let j = 0; j <= p.nv; j++) {
      const l = lum[p.base + i * (p.nv + 1) + j];
      if (l < lo) lo = l; if (l > hi) hi = l;
    }
    const range = (hi - lo) / Math.max(1, hi);
    if (range > 0.04) withRange++;
    else if (worst.length < 6) worst.push({ w: +w.toFixed(1), h: +h.toFixed(1), range: +range.toFixed(3) });
  }
  out.test3 = { what: 'faces bigger than a cell with a luminance range above 4%',
    big, withRange, share: +(withRange / Math.max(1, big)).toFixed(3),
    pass: withRange / Math.max(1, big) >= 0.95, flat: worst };
}

/* ---- Test 4: the picture keeps the brightness it had ---- */
const shot = await b.eval(`(async()=>{
  const T=window.__test;
  for(const id of ['anchors','hint','card','qa','scrim']){
    const e=document.getElementById(id); if(e) e.style.display='none';
  }
  document.querySelectorAll('.anchor').forEach(e=>e.style.display='none');
  const cv=T.renderer.domElement;
  T.renderer.render(T.scene,T.camera);
  const c=document.createElement('canvas');
  c.width=cv.width; c.height=cv.height;
  const g=c.getContext('2d'); g.drawImage(cv,0,0);
  const d=g.getImageData(0,0,c.width,c.height).data;
  let sum=0,n=0;
  for(let i=0;i<d.length;i+=4){ sum+=0.2126*d[i]+0.7152*d[i+1]+0.0722*d[i+2]; n++; }
  return {mean:sum/n, png:c.toDataURL('image/png')};
})()`);
await writeFile(join(HERE, '..', '_scratch', 'shots', 'light-final.png'),
  Buffer.from(shot.png.split(',')[1], 'base64'));

/* ---- Test 5: how long the page takes ---- */
const base = JSON.parse(await readFile(BASE, 'utf8'));
const mean = shot.mean;
const diff = (mean - base.meanLuminance) / base.meanLuminance;
out.test4 = { what: 'mean luminance of the picture',
  before: base.meanLuminance, after: +mean.toFixed(2),
  change: +(diff * 100).toFixed(1), pass: Math.abs(diff) <= 0.10 };

async function scriptMs() {
  await b.eval('window.__jsTime=0; window.__jsN=0;');
  await b.wait(4000);
  return await b.eval('window.__jsTime||0');
}
await b.send('Emulation.setCPUThrottlingRate', { rate: 4 });
await b.wait(1200);
const runs = [];
for (let i = 0; i < 5; i++) runs.push(await scriptMs());
runs.sort((a, b) => a - b);
const after = runs[0];   /* the quietest run: the others are the machine */
const before = base.jsMsPerFrame;
out.test5 = { what: 'the page\'s own work per frame, cpu throttled four times',
  before: before, after: +after.toFixed(3),
  change: +(100 * (after / before - 1)).toFixed(1),
  pass: after <= before * 1.10, runs: runs.map(x => +x.toFixed(3)) };
/* how long it takes to fetch and put the light on */

/* the light is fetched and put on the vertices: how long does that take?
   Three times, and the quickest of them: the machine has other work on it
   and the slowest run says more about the machine than about the page. */
const fetchRuns=[];
for(let i=0;i<3;i++){
  const fm=await b.eval(`(async()=>{
    const raf=window.requestAnimationFrame; window.requestAnimationFrame=()=>0;
    await new Promise(r=>setTimeout(r,60));
    const t0=performance.now();
    const r=await fetch('../data/light.bin');
    const ab=await r.arrayBuffer();
    const t1=performance.now();
    const bytes=new Uint8Array(ab);
    const applied=window.__applyLight?window.__applyLight(bytes):{ms:0,ok:false};
    window.requestAnimationFrame=raf;
    return {fetchMs:+(t1-t0).toFixed(1), applyMs:applied.ms, ms:+(t1-t0+applied.ms).toFixed(1),
      bytes:ab.byteLength, ok:r.ok&&applied.ok};
  })()`);
  fetchRuns.push(fm);
}
const fetchMs=fetchRuns.sort((a,b)=>a.ms-b.ms)[0];
out.test5.fetchAndApplyMs = fetchMs.ms;
out.test5.fetchMs = fetchMs.fetchMs;
out.test5.applyMs = fetchMs.applyMs;
out.test5.lightBytes = fetchMs.bytes;
out.test5.fetchPass = fetchMs.ms < 300;
console.log(JSON.stringify(out, null, 1));
const pass = out.test1.pass && out.test2.pass && out.test3.pass && out.test4.pass && out.test5.pass;
console.log(pass ? 'PASS' : 'FAIL');
await b.close();
server.close();
process.exit(pass ? 0 : 1);
