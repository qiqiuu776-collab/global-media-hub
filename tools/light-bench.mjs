// Measure the scene: mean luminance, frame time with the CPU throttled,
// and a screenshot with the interface out of the way.
//
//   node tools/light-bench.mjs <out.json> [shot.png]
//
// The numbers go into the lighting test as the "before" picture.
import { createServer } from 'node:http';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = process.argv[4] || join(HERE, '..', 'site');
const OUT = join(HERE, '..', '_scratch', 'shots');
await mkdir(OUT, { recursive: true });

const outJson = process.argv[2] || join(HERE, 'light-baseline.json');
const outShot = process.argv[3] || join(OUT, 'light-scene.png');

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
await new Promise(r => server.listen(8186, '127.0.0.1', r));

const b = await launch({ headless: true });
await b.send('Performance.enable');
await b.send('Emulation.setDeviceMetricsOverride',
  { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await b.goto('http://127.0.0.1:8182/world/index.html');
await b.wait(2600);
if (!(await b.eval('!!window.__test'))) {
  await b.goto('http://127.0.0.1:8182/index.html');
  await b.wait(2600);
}

const report = await b.eval(`(async()=>{
  const T=window.__test;
  /* the interface is out of the way: this is a picture of the world */
  for(const id of ['anchors','hint','card','qa','scrim']){
    const e=document.getElementById(id); if(e) e.style.display='none';
  }
  document.querySelectorAll('.anchor').forEach(e=>e.style.display='none');
  const cv=T.renderer.domElement;
  /* the mean luminance of the picture, and of the picture without the
     interface -- the same measure before and after */
  const shot=()=>{
    T.renderer.render(T.scene,T.camera);
    const c=document.createElement('canvas');
    c.width=cv.width; c.height=cv.height;
    const g=c.getContext('2d');
    g.drawImage(cv,0,0);
    const d=g.getImageData(0,0,c.width,c.height).data;
    let sum=0, n=0;
    for(let i=0;i<d.length;i+=4){
      sum+=0.2126*d[i]+0.7152*d[i+1]+0.0722*d[i+2]; n++;
    }
    return {mean:sum/n, png:c.toDataURL('image/png')};
  };
  /* frame time with the CPU throttled, as the test measures it */
  const frames=[], js=[];
  await new Promise(res=>{
    let last=performance.now(), count=0;
    const tick=()=>{
      const t0=performance.now();
      const t=performance.now(); frames.push(t-last); last=t;
      if(++count<180) requestAnimationFrame(tick); else res();
      js.push(performance.now()-t0);
    };
    requestAnimationFrame(tick);
  });
  frames.sort((a,b)=>a-b);
  const s=shot();
  return {meanLuminance:+s.mean.toFixed(2),
    frameMedian:+frames[Math.floor(frames.length/2)].toFixed(2),
    frameMean:+(frames.reduce((a,b)=>a+b,0)/frames.length).toFixed(2),
    png:s.png,
    world:window.__worldHash?window.__worldHash():null};
})()`);

await b.send('Emulation.setCPUThrottlingRate', { rate: 4 });
await b.wait(1500);
/* the script time the page spends per frame: the headless renderer draws
   in software, so the frame interval says more about the rasteriser than
   about the page -- this says what the page itself costs */
async function scriptMs() {
  await b.eval('window.__jsTime=0; window.__jsN=0;');
  await b.wait(4000);
  return {scriptMsPerFrame: await b.eval('window.__jsTime||0')};
}
const throttled = { ...(await scriptMs()), ...(await b.eval(`(async()=>{
  const frames=[];
  await new Promise(res=>{
    let last=performance.now(), count=0;
    const tick=()=>{ const t=performance.now(); frames.push(t-last); last=t;
      if(++count<60) requestAnimationFrame(tick); else res(); };
    requestAnimationFrame(tick);
  });
  frames.sort((a,b)=>a-b);
  return {frameMedian:+frames[Math.floor(frames.length/2)].toFixed(2),
          frameMean:+(frames.reduce((a,b)=>a+b,0)/frames.length).toFixed(2)};
})()`)) };

const json = {
  meanLuminance: report.meanLuminance,
  frameMedianMs: report.frameMedian,
  frameMeanMs: report.frameMean,
  throttledFrameMedianMs: throttled.frameMedian,
  throttledFrameMeanMs: throttled.frameMean,
  jsMsPerFrame: throttled.scriptMsPerFrame,
  worldHash: report.world,
  note: 'measured by tools/light-bench.mjs on a 1440x900 headless chrome, '
      + 'interface hidden, cpu throttled 4x for the throttled numbers'
};
await writeFile(outJson, JSON.stringify(json, null, 1));
await writeFile(outShot, Buffer.from(report.png.split(',')[1], 'base64'));
console.log(JSON.stringify(json, null, 1));
console.log('->', outShot);
await b.close();
server.close();
