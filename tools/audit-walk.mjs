// An audit of the crowd as the page actually shows it.
//   node tools/audit-walk.mjs
//
// It answers three questions the unit test cannot:
//   1. how big is a walker on the screen, in pixels?
//   2. do the drawn body parts fit the skeleton the IK solved?
//   3. does the walk read when you watch it from the game's own camera?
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
await new Promise(r => server.listen(8178, '127.0.0.1', r));

const b = await launch({ headless: true });
await b.goto('http://127.0.0.1:8178/world/index.html?explore=1');
await b.wait(2600);
if(!(await b.eval('!!window.__test'))){
  await b.goto('http://127.0.0.1:8178/index.html?explore=1');
  await b.wait(2500);
}

const res = await b.eval(`(async()=>{
  const T=window.__test;
  const out={};

  /* ---------- 1. how big is a walker on the screen? ---------- */
  const cv=T.renderer.domElement;
  const cam=T.camera; cam.updateMatrixWorld();
  const proj=new T.camera.position.constructor();
  let px=[], sizes=[];
  for(const w of T.crowd){
    if(!w.last) continue;
    proj.set(w.last.bx,w.last.hy,w.last.bz).project(cam);
    if(Math.abs(proj.x)>1||Math.abs(proj.y)>1||proj.z>1) continue;
    /* the head of the figure is about H above the hips */
    const top=proj.clone(); top.y+=w.H*0.55/Math.abs(cam.position.distanceTo(w.last.bx?{x:w.last.bx,y:w.last.hy,z:w.last.bz}:w.last.bx));
    px.push({x:(proj.x*0.5+0.5)*cv.clientWidth,y:(-proj.y*0.5+0.5)*cv.clientHeight});
  }
  /* the height of a walker in pixels, measured from the projection */
  const dist=cam.position.distanceTo({x:T.hiker.position.x,y:T.hiker.position.y,z:T.hiker.position.z});
  const vh=2*dist*Math.tan(cam.fov*Math.PI/360);
  const H=T.crowd.length?T.crowd[0].H:1.3;
  out.onScreen={walkersInView:px.length, viewHeightUnits:+vh.toFixed(1),
    figureHeightUnits:+H.toFixed(2), figureHeightPx:+(H/vh*cv.clientHeight).toFixed(1),
    canvas:[cv.clientWidth,cv.clientHeight], camDist:+dist.toFixed(0), fov:cam.fov};

  /* ---------- 2. do the drawn parts fit the skeleton? ---------- */
  /* the instanced meshes are found by their geometry, and the first
     instance of each is read as a matrix and turned into a box */
  const boxes={};
  T.scene.traverse(o=>{
    if(!o.isInstancedMesh) return;
    const g=o.geometry;
    let key=null;
    if(g.type==='SphereGeometry'&&g.parameters.radius===0.105) key='head';
    else if(g.type==='CylinderGeometry'&&g.parameters.height===0.09) key='hat';
    else if(g.type==='BoxGeometry') key='pack';
    else if(g.type==='CapsuleGeometry'){
      if(g.parameters.length===0.26) key='torso';
      else key='limb';
    }
    if(!key||boxes[key]) return;
    const m=o.instanceMatrix.array;
    const p=new T.camera.position.constructor(m[12],m[13],m[14]);
    /* the scale of the instance, in world units */
    const sx=Math.hypot(m[0],m[1],m[2]), sy=Math.hypot(m[4],m[5],m[6]), sz=Math.hypot(m[8],m[9],m[10]);
    let w=0,h=0,dd=0;
    if(key==='head'){ w=2*sx; h=2*sy; dd=2*sz; }
    else if(key==='hat'){ w=2*sx; h=sy; dd=2*sz; }
    else if(key==='pack'){ w=sx; h=sy; dd=sz; }
    else if(key==='torso'){ w=2*sx; h=sy+2*sx; dd=2*sz; }
    else { w=2*sx; h=sy; dd=2*sz; }
    boxes[key]={w:+w.toFixed(3),h:+h.toFixed(3),d:+dd.toFixed(3),at:[+p.x.toFixed(2),+p.y.toFixed(2),+p.z.toFixed(2)]};
  });
  /* the first walker: where its hips and feet are, and how tall the drawn
     figure is from the sole of the foot to the top of the hat */
  const w0=T.crowd.find(w=>w.last);
  const hips=w0.last.hips[0], foot=w0.last.feet[0];
  out.figure={H:+w0.H.toFixed(3), legLen:+w0.legLen.toFixed(3),
    hipY:+(hips.y-foot.y).toFixed(3),
    parts:boxes,
    hatTopAboveFoot:+((boxes.hat?boxes.hat.at[1]+boxes.hat.h/2:0)-(foot.y)).toFixed(2),
    headCentreAboveFoot:+((boxes.head?boxes.head.at[1]:0)-(foot.y)).toFixed(2),
    torsoTopAboveFoot:+((boxes.torso?boxes.torso.at[1]+boxes.torso.h/2:0)-(foot.y)).toFixed(2),
    torsoBottomAboveFoot:+((boxes.torso?boxes.torso.at[1]-boxes.torso.h/2:0)-(foot.y)).toFixed(2)};

  /* ---------- 3. the gait, measured in the world ---------- */
  /* one walker on the level, watched for a second */
  const lv=T.crowd.find(w=>!w.stair&&w.last);
  let minF=[1e9,1e9],maxF=[-1e9,-1e9],hipY=[1e9,-1e9],stride=[],prevFoot=null;
  const J0=T.crowdJoints();
  const i0=T.crowd.indexOf(lv);
  let lastPlant=null;
  for(let f=0;f<120;f++){
    T.crowdTick(1/60);
    const J=T.crowdJoints()[i0];
    for(let L=0;L<2;L++){
      const p=J.feet[L];
      if(p[1]<minF[1]) minF[1]=p[1];
      if(p[1]>maxF[1]) maxF[1]=p[1];
      if(!J.swing[L]){
        if(lastPlant&&lastPlant[1]===p[1]){
          const d=Math.hypot(p[0]-lastPlant[0],p[2]-lastPlant[2]);
          if(d>0.001&&d<1.0) stride.push(d);
        }
        lastPlant=p.slice();
      }
    }
    if(J.hips[0][1]<hipY[0]) hipY[0]=J.hips[0][1];
    if(J.hips[0][1]>hipY[1]) hipY[1]=J.hips[0][1];
  }
  out.gait={stepLength:+(w0.SL).toFixed(3), figureHeight:+w0.H.toFixed(3),
    stepOverHeight:+(w0.SL/w0.H).toFixed(3),
    footLift:+(maxF[1]-minF[1]).toFixed(3), footLiftOverH:+((maxF[1]-minF[1])/w0.H).toFixed(3),
    hipBob:+(hipY[1]-hipY[0]).toFixed(3), hipBobOverH:+((hipY[1]-hipY[0])/w0.H).toFixed(3),
    strideMedian:+(stride.sort((a,b)=>a-b)[Math.floor(stride.length/2)]||0).toFixed(3),
    strideOverH:+((stride.sort((a,b)=>a-b)[Math.floor(stride.length/2)]||0)/w0.H).toFixed(3)};

  /* ---------- 4. the walk from the game's own camera ---------- */
  /* the page is drawn as it is, and a crop around one walker is blown up
     so that what the eye actually gets can be judged */
  window.requestAnimationFrame=()=>0;
  T.renderer.render(T.scene,T.camera);
  const full=cv.toDataURL('image/png');
  /* a crop: the walker nearest the middle of the screen */
  let best=null,bd=1e9;
  for(const w of T.crowd){
    if(!w.last) continue;
    const p=new T.camera.position.constructor(w.last.bx,w.last.hy,w.last.bz).project(cam);
    if(Math.abs(p.x)>0.9||Math.abs(p.y)>0.9||p.z>1) continue;
    const d=Math.abs(p.x)+Math.abs(p.y);
    if(d<bd){ bd=d; best=w; }
  }
  let crop=null;
  if(best){
    const p=new T.camera.position.constructor(best.last.bx,best.last.hy,best.last.bz).project(cam);
    const cx=(p.x*0.5+0.5)*cv.clientWidth, cy=(-p.y*0.5+0.5)*cv.clientHeight;
    const src=document.createElement('canvas');
    src.width=cv.width; src.height=cv.height;
    src.getContext('2d').drawImage(cv,0,0);
    const dpr=cv.width/cv.clientWidth;
    const half=Math.max(24,Math.round(best.H/ (2*dist*Math.tan(cam.fov*Math.PI/360)) * cv.clientHeight * 2.2));
    const out2=document.createElement('canvas');
    out2.width=half*2*dpr; out2.height=half*2*dpr;
    out2.getContext('2d').drawImage(src,(cx-half)*dpr,(cy-half)*dpr,half*2*dpr,half*2*dpr,0,0,half*2*dpr,half*2*dpr);
    crop=out2.toDataURL('image/png');
  }
  /* and a second crop, a third of a second later, to see the walk move */
  let crop2=null;
  for(let f=0;f<20;f++) T.crowdTick(1/60);
  T.renderer.render(T.scene,T.camera);
  if(best){
    const p=new T.camera.position.constructor(best.last.bx,best.last.hy,best.last.bz).project(cam);
    const cx=(p.x*0.5+0.5)*cv.clientWidth, cy=(-p.y*0.5+0.5)*cv.clientHeight;
    const src=document.createElement('canvas');
    src.width=cv.width; src.height=cv.height;
    src.getContext('2d').drawImage(cv,0,0);
    const dpr=cv.width/cv.clientWidth;
    const half=Math.max(24,Math.round(best.H/(2*dist*Math.tan(cam.fov*Math.PI/360))*cv.clientHeight*2.2));
    const out2=document.createElement('canvas');
    out2.width=half*2*dpr; out2.height=half*2*dpr;
    out2.getContext('2d').drawImage(src,(cx-half)*dpr,(cy-half)*dpr,half*2*dpr,half*2*dpr,0,0,half*2*dpr,half*2*dpr);
    crop2=out2.toDataURL('image/png');
  }
  return JSON.stringify({out,full,crop,crop2});
})()`);
const parsed = JSON.parse(res);
console.log(JSON.stringify(parsed.out, null, 1));
await writeFile(join(OUT, 'audit-page.png'), Buffer.from(parsed.full.split(',')[1], 'base64'));
if (parsed.crop) await writeFile(join(OUT, 'audit-crop-a.png'), Buffer.from(parsed.crop.split(',')[1], 'base64'));
if (parsed.crop2) await writeFile(join(OUT, 'audit-crop-b.png'), Buffer.from(parsed.crop2.split(',')[1], 'base64'));
console.log('->', OUT);
await b.close();
server.close();
