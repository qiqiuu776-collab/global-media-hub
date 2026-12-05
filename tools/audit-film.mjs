// A filmstrip that can be judged: the whole figure in frame, side on,
// twelve frames of one walk on the level, one going up, one coming down.
//   node tools/audit-film.mjs
import { createServer } from 'node:http';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', 'site');
const OUT = join(HERE, '..', '_scratch', 'shots', 'crowd');
await mkdir(OUT, { recursive: true });

const server = createServer(async (req, res) => {
  const p = normalize(decodeURIComponent(req.url.split('?')[0])).replace(/^[/\\]+/, '');
  try {
    const buf = await readFile(join(ROOT, p === '' ? 'index.html' : p));
    res.writeHead(200, { 'content-type': extname(p) === '.js' ? 'text/javascript' : 'text/html; charset=utf-8' });
    res.end(buf);
  } catch { res.writeHead(404); res.end('x'); }
});
await new Promise(r => server.listen(8179, '127.0.0.1', r));

const b = await launch({ headless: true });
await b.goto('http://127.0.0.1:8179/world/index.html');
await b.wait(2600);
if(!(await b.eval('!!window.__test'))) await b.goto('http://127.0.0.1:8179/index.html');
await b.wait(2500);

const raw = await b.eval(`(async()=>{
  const T=window.__test;
  window.requestAnimationFrame=()=>0;
  const cv=T.renderer.domElement;
  T.renderer.setSize(240,320,false);
  T.camera.aspect=240/320; T.camera.fov=30; T.camera.zoom=1; T.camera.updateProjectionMatrix();
  const meshes=[]; T.scene.traverse(o=>{ if(o.isInstancedMesh) meshes.push(o); });
  meshes.sort((a,b)=>b.count-a.count);
  const city=meshes[0];
  const bodies=meshes.filter(m=>m!==city);
  const solo=(w)=>{
    const keep=T.crowd.indexOf(w);
    for(const m of bodies){
      const a=m.instanceMatrix.array;
      /* the body parts of walker n are at instance n, but the limbs are at
         2n and 2n+1 -- so keeping "the instance n" for a limb mesh keeps
         the wrong leg and films the walker with no legs at all */
      const two=(m.geometry.type==='CapsuleGeometry'&&m.geometry.parameters.radius===0.05);
      for(let i=0;i<m.count;i++){
        const mine=two?(i===keep*2||i===keep*2+1):(i===keep);
        if(mine) continue;
        a.fill(0,i*16,i*16+16);
      }
      m.instanceMatrix.needsUpdate=true;
    }
  };
  /* a camera that has the whole figure in frame: it stands off to the side,
     at the height of the hips, far enough that the head and the feet are
     both inside the picture */
  const sideCam=(w,dist)=>{
    const feet=w.last.feet[0], hips=w.last.hips[0];
    const fx=w.facing.x, fz=w.facing.z;
    const sx=fz, sz=-fx;
    const cy=hips.y-0.15*w.H;
    return {x:hips.x+sx*dist, y:cy, z:hips.z+sz*dist, tx:hips.x, ty:hips.y, tz:hips.z};
  };
  const shot=(w,dist)=>{
    const c=sideCam(w,dist);
    T.camera.position.set(c.x,c.y,c.z);
    T.camera.lookAt(c.tx,c.ty,c.tz);
    T.camera.updateMatrixWorld();
    T.renderer.render(T.scene,T.camera);
    return cv.toDataURL('image/png');
  };
  /* the level walker: one that is walking, on the flat, with the lens able
     to see it from the side */
  const crowd=T.crowd;
  let level=-1;
  for(let i=0;i<crowd.length;i++){
    const w=crowd[i];
    if(w.stair||!w.last||w.state!=='walk') continue;
    if(w.u<w.len*0.15||w.u>w.len*0.55) continue;
    level=i; break;
  }
  if(level<0) for(let i=0;i<crowd.length;i++){
    const w=crowd[i];
    if(w.stair||!w.last||w.state!=='walk') continue;
    level=i; break;
  }
  if(level<0) for(let i=0;i<crowd.length;i++) if(!crowd[i].stair){ level=i; break; }
  const wLevel=crowd[level];
  const dist=3.6*wLevel.H;
  const rowLevel=[];
  for(let f=0;f<12;f++){ T.crowdTick(0.09); solo(wLevel); rowLevel.push(shot(wLevel,dist)); }

  /* the stair walker: up and then down, the city put out of the way */
  let stair=-1;
  for(let i=0;i<crowd.length;i++) if(crowd[i].stair){ stair=i; break; }
  const wS=crowd[stair];
  const up=[],down=[];
  let prevY=wS.last.hips[0].y;
  city.visible=false;
  for(let f=0;f<6000&&up.length<12;f++){
    T.crowdTick(0.08);
    const y=wS.last.hips[0].y;
    if(y-prevY>0.015){ solo(wS); up.push(shot(wS,dist)); }
    prevY=y;
  }
  for(let f=0;f<9000&&down.length<12;f++){
    T.crowdTick(0.08);
    const y=wS.last.hips[0].y;
    if(y-prevY<-0.015){ solo(wS); down.push(shot(wS,dist)); }
    prevY=y;
  }
  city.visible=true;

  /* the gait, measured properly: one walker on the level, watched for two
     seconds -- the lift of the foot, the stride, the bob of the hips */
  const lv=T.crowd.find(w=>!w.stair&&w.last&&w.state==='walk');
  const i0=T.crowd.indexOf(lv);
  const per=[];
  let lift=0, bob=[], plant=[null,null], stride=[];
  for(let f=0;f<180;f++){
    T.crowdTick(1/60);
    const J=T.crowdJoints()[i0];
    for(let L=0;L<2;L++){
      const p=J.feet[L];
      if(!J.swing[L]){
        if(plant[L]&&plant[L][1]===p[1]){
          const d=Math.hypot(p[0]-plant[L][0],p[2]-plant[L][2]);
          if(d>1e-4&&d<0.9) stride.push(d);
        }
        plant[L]=p.slice();
      } else {
        lift=Math.max(lift,p[1]-(plant[L]?plant[L][1]:p[1]));
      }
    }
    bob.push(J.hips[0][1]);
  }
  const med=a=>{const s=a.slice().sort((x,y)=>x-y);return s[Math.floor(s.length/2)]||0;};
  const gait={stepLength:+lv.SL.toFixed(3), H:+lv.H.toFixed(3),
    strideMedian:+med(stride).toFixed(3), strideOverH:+(med(stride)/lv.H).toFixed(3),
    footLiftMax:+lift.toFixed(3), footLiftOverH:+(lift/lv.H).toFixed(3),
    hipBob:+(Math.max(...bob)-Math.min(...bob)).toFixed(3),
    hipBobOverH:+((Math.max(...bob)-Math.min(...bob))/lv.H).toFixed(3)};

  const sheet=document.createElement('canvas');
  sheet.width=240*12; sheet.height=320*3;
  const g=sheet.getContext('2d');
  g.fillStyle='#222'; g.fillRect(0,0,sheet.width,sheet.height);
  const rows=[rowLevel,up,down];
  for(let r=0;r<3;r++) for(let c=0;c<12;c++){
    const d=rows[r][c]; if(!d) continue;
    const img=new Image();
    await new Promise(res=>{img.onload=res;img.onerror=res;img.src=d;});
    if(img.width) g.drawImage(img,c*240,r*320,240,320);
  }
  return JSON.stringify({sheet:sheet.toDataURL('image/png'),gait,
    levelIdx:level, stairIdx:stair, levelState:wLevel.state, upN:up.length, downN:down.length});
})()`);
const parsed = JSON.parse(raw);
console.log(JSON.stringify(parsed.gait, null, 1));
console.log('level idx', parsed.levelIdx, 'stair idx', parsed.stairIdx, 'up frames', parsed.upN, 'down frames', parsed.downN);
await writeFile(join(OUT, 'audit-film.png'), Buffer.from(parsed.sheet.split(',')[1], 'base64'));
console.log('->', join(OUT, 'audit-film.png'));
await b.close();
server.close();
