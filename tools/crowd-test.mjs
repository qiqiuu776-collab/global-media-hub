// The crowd's own test bench.
//   node tools/crowd-test.mjs                 desktop, 1440x900
//   node tools/crowd-test.mjs --phone         390x844, touch, DPR 3, 4x slower CPU
//   node tools/crowd-test.mjs --headful       a real window with a real GPU
//
// It measures the things that matter: whether the feet slide, whether the
// legs are real legs, whether anybody is standing inside a wall, whether
// two people ever take the same cell, and how long a frame of crowd costs.
// At the end it writes one filmstrip (12 frames of a walker on the level,
// 12 going up a flight, 12 coming down) so the walk can be seen.
import { createServer } from 'node:http';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', 'site');
const argv = process.argv.slice(2);
const PHONE = argv.includes('--phone');
const HEADFUL = argv.includes('--headful');
const OUT = join(HERE, '..', '_scratch', 'shots', 'crowd');
await mkdir(OUT, { recursive: true });

const W = PHONE ? 390 : 1440, H = PHONE ? 844 : 900;

/* a plain static server for the site */
const server = createServer(async (req, res) => {
  const p = normalize(decodeURIComponent(req.url.split('?')[0])).replace(/^[/\\]+/, '');
  try {
    const buf = await readFile(join(ROOT, p === '' ? 'index.html' : p));
    res.writeHead(200, { 'content-type': extname(p) === '.js' ? 'text/javascript' : 'text/html; charset=utf-8' });
    res.end(buf);
  } catch { res.writeHead(404); res.end('x'); }
});
await new Promise(r => server.listen(8177, '127.0.0.1', r));

const b = await launch({ headless: !HEADFUL });
if (PHONE) {
  await b.send('Emulation.setDeviceMetricsOverride',
    { width: W, height: H, deviceScaleFactor: 3, mobile: true, screenWidth: W, screenHeight: H });
  await b.send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
  await b.send('Emulation.setCPUThrottlingRate', { rate: 4 });
}
await b.goto('http://127.0.0.1:8177/world/index.html');
await b.wait(1200);
/* the world moved under /world/; the old address is the overview page now */
if (!(await b.eval('!!window.__test'))) {
  await b.goto('http://127.0.0.1:8177/index.html');
  await b.wait(3500);
} else {
  await b.wait(2300);
}

const label = PHONE ? 'phone 390x844 dpr3 cpu x4' : 'desktop 1440x900';
const report = await b.eval(`(async()=>{
  const T=window.__test;
  const out={};
  const stats=T.crowdStats();
  out.count={target:stats.target, walkers:T.crowd.length, onStairs:stats.onStairs,
    plannedStops:T.crowd.filter(w=>w.wantStop).length, why:stats.why,
    stairShare:+(stats.onStairs/Math.max(1,T.crowd.length)).toFixed(3),
    sharedCells:stats.shared};

  /* ---------- 1. the feet must not slide ---------- */
  const dt=1/60;
  const prev=new Map();
  const skate=[], reach=[], badReach=[], kneeBack=[], badBone=[], kneeBend=[], swingSpeed=[], thighErr=[], shinErr=[], badKnee=[], badFoot=0, footN=0;
  const speedOf=T.crowd.map(w=>w.speed);
  /* Long enough to cover several turns at the end of a route: the legs
     only break after a walker has turned round and started walking back,
     and a four-second window never saw that happen. */
  for(let f=0;f<2400;f++){
    T.crowdTick(dt);
    const J=T.crowdJoints();
    for(let i=0;i<J.length;i++){
      const j=J[i];
      if(j.state!=='walk'&&j.state!=='stop'){ prev.delete(i+':0'); prev.delete(i+':1'); continue; }
      for(let L=0;L<2;L++){
        const p=j.feet[L], key=i+':'+L;
        /* the swing foot: how fast does it travel compared with the body */
        if(j.swing[L]){
          const q2=prev.get('s'+i+':'+L);
          if(q2) swingSpeed.push(Math.hypot(p[0]-q2[0],p[2]-q2[2])/dt/speedOf[i]);
          prev.set('s'+i+':'+L,[p[0],p[1],p[2]]);
        } else prev.delete('s'+i+':'+L);
        if(j.swing[L]) continue;                    /* only the planted foot */
        const q=prev.get(key);
        if(q) skate.push(Math.hypot(p[0]-q[0],p[2]-q[2])/dt/speedOf[i]);
        prev.set(key,[p[0],p[1],p[2]]);
        /* the leg has to be a real leg */
        for(let K=0;K<2;K++){
          const h=j.hips[K],a=j.ankles[K],kn=j.knees[K];
          const d=Math.hypot(h[0]-a[0],h[1]-a[1],h[2]-a[2]);
          reach.push(d/j.legLen);
          if(d/j.legLen>1.05) badReach.push({i:i,K:K,st:j.state,sw:j.swing,u:+j.u.toFixed(2),
            d:+d.toFixed(2),legLen:+j.legLen.toFixed(3),h:h.map(x=>+x.toFixed(1)),a:a.map(x=>+x.toFixed(1))});
          const th=Math.hypot(h[0]-kn[0],h[1]-kn[1],h[2]-kn[2])/j.thigh;
          const sh=Math.hypot(kn[0]-a[0],kn[1]-a[1],kn[2]-a[2])/j.shin;
          const te=Math.abs(th-1), se=Math.abs(sh-1);
          thighErr.push(te); shinErr.push(se);
          if(te>0.01||se>0.01) badBone.push({i:i,K:K,L:L,st:j.state,sw:j.swing,u:+j.u.toFixed(2),
            dir:j.dir,te:+te.toFixed(3),se:+se.toFixed(3),
            h:h.map(x=>+x.toFixed(2)),kn:kn.map(x=>+x.toFixed(2)),a:a.map(x=>+x.toFixed(2)),
            thigh:+j.thigh.toFixed(3),shin:+j.shin.toFixed(3)});
          /* the knee must be in front, never behind */
          const v=[a[0]-h[0],a[1]-h[1],a[2]-h[2]];
          const kk=[kn[0]-h[0],kn[1]-h[1],kn[2]-h[2]];
          const vv=v[0]*v[0]+v[1]*v[1]+v[2]*v[2];
          const t=(kk[0]*v[0]+kk[1]*v[1]+kk[2]*v[2])/(vv||1);
          const px=h[0]+v[0]*t, py=h[1]+v[1]*t, pz=h[2]+v[2]*t;
          const off=Math.hypot(kn[0]-px,kn[1]-py,kn[2]-pz);
          badKnee.push(off);
          /* how far the knee is bent */
          const bend=180-Math.acos(Math.max(-1,Math.min(1,
            (j.thigh*j.thigh+j.shin*j.shin-d*d)/(2*j.thigh*j.shin))))*180/Math.PI;
          kneeBend.push(bend);
          /* in front of the hip-ankle line, on the side the walker faces */
          const f=j.facing;
          const front=((kn[0]-px)*f[0]+(kn[2]-pz)*f[1]);
          if(front<-1e-6) kneeBack.push({i:i,K:K,off:+off.toFixed(3),front:+front.toFixed(3)});
        }
      }
    }
  }
  const mx=a=>{let m=-Infinity;for(let i=0;i<a.length;i++) if(a[i]>m) m=a[i];return m;};
  const q=(a,p)=>{const s=a.slice().sort((x,y)=>x-y);return s[Math.min(s.length-1,Math.floor(s.length*p))]||0;};
  const med=q(skate,0.5), p95=q(skate,0.95);
  out.skate={n:skate.length, median:+med.toFixed(4), p95:+p95.toFixed(4),
    pass: med<0.03 && p95<0.10};
  out.gait={kneeBendMedian:+q(kneeBend,0.5).toFixed(1),kneeBendMax:+mx(kneeBend).toFixed(1),
    kneeBendP95:+q(kneeBend,0.95).toFixed(1),
    swingFootSpeedMedian:+q(swingSpeed,0.5).toFixed(2),swingFootSpeedP95:+q(swingSpeed,0.95).toFixed(2)};
  out.legs={badBone:badBone.slice(0,5),nBadBone:badBone.length,kneeBack:kneeBack.slice(0,4),nKneeBack:kneeBack.length,badReach:badReach.slice(0,6),nBad:badReach.length,reachMax:+mx(reach).toFixed(4),
    reachPass:mx(reach)<=0.999,
    thighErr:+(mx(thighErr)||0).toFixed(4),
    shinErr:+(mx(shinErr)||0).toFixed(4),
    thighPass:mx(thighErr)<0.005, shinPass:mx(shinErr)<0.005,
    kneeBendMax:+(mx(badKnee)||0).toFixed(3)};

  /* ---------- 2. nobody standing inside a wall ---------- */
  const J=T.crowdJoints();
  let inside=0, checked=0;
  for(const j of J){
    for(let L=0;L<2;L++){
      const f=j.feet[L];
      checked++;
      if(T.badFeet([{x:f[0],y:f[1],z:f[2]}])) inside++;
    }
  }
  /* the head and the body as well: the feet can be on the ground while
     the chest is inside a block that stands beside the path */
  const S=T.S;
  const topOf=(x,z)=>T.surfaceAt(x,z);
  let bodyIn=0, bodyChecked=0;
  const bodyBad=[];
  for(let i=0;i<T.crowd.length;i++){
    const j=J[i];
    if(!j.hips) continue;
    const hip=j.hips[0];
    const head=[hip[0], hip[1]+0.35*j.H, hip[2]];
    const chest=[hip[0], hip[1]+0.13*j.H, hip[2]];
    bodyChecked++;
    for(const p of [head,chest]){
      const t=topOf(p[0],p[2]);
      if(t>p[1]+0.02){
        bodyIn++;
        if(bodyBad.length<6) bodyBad.push({i,head:head.map(x=>+x.toFixed(2)),
          chest:chest.map(x=>+x.toFixed(2)),top:+t.toFixed(2)});
        break;
      }
    }
  }
  out.geometry={feetChecked:checked, feetInside:inside,
    bodyChecked, bodyInside:bodyIn, bodyBad,
    pass:inside===0&&bodyIn===0};

  /* ---------- 2a. how many people are actually in view ---------- */
  const cam=T.camera; cam.updateMatrixWorld(); cam.updateProjectionMatrix();
  let inView=0; const vv={x:0,y:0,z:0};
  const proj=new T.camera.position.constructor();
  for(const w of T.crowd){
    if(!w.last) continue;
    proj.set(w.last.bx,w.last.hy,w.last.bz).project(cam);
    if(Math.abs(proj.x)<1&&Math.abs(proj.y)<1&&proj.z<1) inView++;
  }
  const her=T.hiker.position;
  const near=T.crowd.map(w=>w.last?Math.hypot(w.last.bx-her.x,w.last.bx*0-w.last.bz+her.z):1e9)
    .sort((a,b)=>a-b);
  /* how many people the camera could show at all: the ground cells in the
     frame, and the walkers the spread rule allows in them */
  const visCells=new Set(), visBlocks=new Set();
  for(const p of T.PLACES){
    const x=(p.rect[0]+p.rect[1])/2, z=(p.rect[2]+p.rect[3])/2;
    proj.set(x,p.y+0.5,z).project(cam);
    if(Math.abs(proj.x)<1&&Math.abs(proj.y)<1&&proj.z<1){
      visCells.add(p.i+','+p.k);
      visBlocks.add((p.i>>2)+'_'+(p.k>>2));
    }
  }
  out.view={inView:inView, within25:near.filter(x=>x<25).length, within50:near.filter(x=>x<50).length,
    camDist:+cam.position.distanceTo(her).toFixed(0),
    visibleWidth:+(2*cam.position.distanceTo(her)*Math.tan(cam.fov*Math.PI/360)*cam.aspect).toFixed(1),
    visCells:visCells.size, visBlocks:visBlocks.size,
    maxInView:visBlocks.size*window.CFG.crowdPerBlock};

  /* ---------- 2b. the stops and the turns ---------- */
  for(const w of T.crowd) if(w) w.stopped=false;   /* they may stop again */
  const seenStop=new Set(), seenTurn=new Set(), seenPause=new Set();
  const stateTime={walk:0,stop:0,turn:0,pause:0};
  for(let f=0;f<4000;f++){
    T.crowdTick(1/30);
    const J=T.crowdJoints();
    for(let i=0;i<J.length;i++){
      stateTime[J[i].state]=(stateTime[J[i].state]||0)+1;
      if(J[i].state==='stop') seenStop.add(i);
      if(J[i].state==='turn') seenTurn.add(i);
      if(J[i].state==='pause') seenPause.add(i);
    }
  }
  out.behaviour={stops:seenStop.size,turns:seenTurn.size,pauses:seenPause.size,
    plannedStops:T.crowd.filter(w=>w.wantStop).length,
    stopShare:+(seenStop.size/T.crowd.length).toFixed(2),
    stateTime:stateTime};

  /* ---------- 3. no two routes in the same cell ---------- */
  const seen=new Map(); let shared=0;
  for(let i=0;i<T.crowd.length;i++) for(const c of T.crowd[i].cells){
    const k=c[0]+','+c[1];
    if(seen.has(k)){ if(seen.get(k)!==i) shared++; }
    else seen.set(k,i);
  }
  /* the 4x4 blocks */
  const blk=new Map();
  for(let i=0;i<T.crowd.length;i++){
    const mine=new Set();
    for(const c of T.crowd[i].cells) mine.add((c[0]>>2)+'_'+(c[1]>>2));
    for(const k of mine) blk.set(k,(blk.get(k)||0)+1);
  }
  let worst=0; for(const v of blk.values()) if(v>worst) worst=v;
  out.spread={sharedCells:shared, worstBlock:worst, cap:window.CFG.crowdPerBlock,
    pass:shared===0&&worst<=window.CFG.crowdPerBlock};

  /* ---------- 4. what a frame of crowd costs ---------- */
  /* the render loop is stopped first: what is wanted here is the cost of
     the crowd, not of the crowd plus everything else the page is doing */
  window.requestAnimationFrame=()=>0;
  const runs=[];
  for(let r=0;r<7;r++){
    const t0=performance.now();
    for(let i=0;i<90;i++) T.crowdTick(dt);
    runs.push((performance.now()-t0)/90);
  }
  runs.sort((a,b)=>a-b);
  /* the smallest run is the truest: the others are the page, the browser
     and the phone emulation getting in the way */
  const ms=runs[0];
  /* the budget is two milliseconds a frame; a phone runs the same code on
     a quarter of the speed, so it gets four times the milliseconds */
  const budget=${PHONE?8.0:2.0};
  out.perf={msPerFrame:+ms.toFixed(3), median:+runs[3].toFixed(3), budget, pass:ms<=budget};

  out.pass=out.skate.pass&&out.legs.reachPass&&out.legs.thighPass&&out.legs.shinPass
    &&out.geometry.pass&&out.spread.pass&&out.perf.pass
    &&out.count.onStairs>=Math.floor(out.count.target*0.3)
    &&out.count.onStairs<=Math.ceil(out.count.target*0.4);
  return out;
})()`);

console.log(label);
console.log(JSON.stringify(report, null, 1));

/* ---------- 5. the filmstrip ---------- */
const strip = await b.eval(`(async()=>{
  const T=window.__test;
  window.requestAnimationFrame=()=>0;          /* stop the loop, we drive it */
  const cv=T.renderer.domElement;
  T.renderer.setSize(200,280,false);
  /* the filmstrip is always the same shape, whatever the screen is */
  T.camera.aspect=200/280;
  const oldFov=T.camera.fov; T.camera.fov=28; T.camera.zoom=1; T.camera.updateProjectionMatrix();
  /* the city is the one big instanced mesh; a flight of treads is a trench
     between two walls, and no camera can stand beside it, so for the
     stair pictures the city is put out of the way and the climb is seen
     from the side, against nothing */
  const meshes=[];
  T.scene.traverse(o=>{ if(o.isInstancedMesh) meshes.push(o); });
  meshes.sort((a,b)=>b.count-a.count);
  const city=meshes[0];
  let open=false;          /* the city is out of the picture */
  /* and only one walker is in the picture: the others are put out of the
     way, so that the filmstrip is about one walk */
  const bodies=meshes.filter(m=>m!==city);
  const solo=(w)=>{
    const keep=T.crowd.indexOf(w);
    for(const m of bodies){
      const a=m.instanceMatrix.array;
      /* the body parts of walker n are at instance n, but the limbs are
         at 2n and 2n+1: keeping "the instance n" for a limb mesh keeps
         the wrong leg, and films the walker with no legs at all */
      const two=(m.geometry.type==='CapsuleGeometry'&&m.geometry.parameters.radius===0.05);
      for(let i=0;i<m.count;i++){
        const mine=two?(i===keep*2||i===keep*2+1):(i===keep);
        if(mine) continue;
        a.fill(0,i*16,i*16+16);
      }
      m.instanceMatrix.needsUpdate=true;
    }
  };
  /* Is there a clear line from a to b?  The ground is the only thing
     that can hide it: a flight of treads is open above, but the cube
     beside it is not.  surfaceAt() gives the tread of a flight and the
     top of a cube, which is exactly what a sight line at hip height
     has to clear. */
  const clear=(ax,ay,az,bx,by,bz)=>{
    const dx=bx-ax, dy=by-ay, dz=bz-az;
    const n=Math.max(24,Math.ceil(Math.hypot(dx,dz)*3));
    for(let i=1;i<n;i++){
      const t=i/n;
      const px=ax+dx*t, py=ay+dy*t, pz=az+dz*t;
      /* the ground the walker is standing on is not in the way: the last
         step or two round their feet is their own */
      if(Math.hypot(px-bx,py-by,pz-bz)<1.2) continue;
      if(T.surfaceAt(px,pz)>py+0.12) return false;
    }
    return true;
  };
  /* Where to put the camera for a side view of this walker.  The figure is
     the subject, so the camera stands at the height of the hips and looks
     at them: the whole body is then in the frame.  It also has to be a
     spot the camera can stand and see from -- so this returns null when
     there is no such spot, and the walker is not the one to film. */
  const place=(w,mode)=>{
    const feet=w.last.feet[0], hips=w.last.hips[0];
    const fx=w.facing.x, fz=w.facing.z;
    const side=[fz,-fx];                 /* to the walker's right */
    const front=[fx,fz];
    const cands=[];
    const add=(dx,dz,d,h)=>cands.push([dx,dz,d,h]);
    /* the side first: on the level it shows the walk best.  The camera
       stands far enough back that the whole figure -- hat to feet -- is
       in the picture: any closer and the hat is cut off at the top, and
       a filmstrip of a headless torso says nothing about the walk. */
    for(const d of [4.9,5.7,6.5]) for(const h of [0.9,1.2]){
      add(side[0],side[1],d,h); add(-side[0],-side[1],d,h);
    }
    for(const d of [4.9,5.7]) for(const a of [0.6,-0.6,1.1,-1.1]){
      const ca=Math.cos(a), sa=Math.sin(a);
      add(side[0]*ca-side[1]*sa, side[1]*ca+side[0]*sa, d, 0.95);
    }
    for(const d of [4.9,5.7]) for(const h of [0.9,1.2]){
      add(front[0],front[1],d,h); add(-front[0],-front[1],d,h);
    }
    const ty0=feet.y+0.62*w.H;      /* the middle of the figure */
    for(const [dx,dz,d,h] of cands){
      const tx=feet.x+dx*d, tz=feet.z+dz*d, ty=feet.y+h;
      if(T.surfaceAt(tx,tz)>ty-0.25) continue;        /* inside a wall */
      if(!open && !clear(tx,ty,tz,hips.x,ty0,hips.z)) continue;
      return {cx:tx,cy:ty,cz:tz,ty:ty0};
    }
    return null;
  };
  const shot=(w,mode)=>{
    const hips=w.last.hips[0];
    const p=place(w,mode);
    let cx,cy,cz,ty=hips.y;
    if(p){ cx=p.cx; cy=p.cy; cz=p.cz; ty=p.ty; }
    else { cx=hips.x+8; cy=hips.y+0.6; cz=hips.z+8; }
    T.camera.position.set(cx,cy,cz);
    T.camera.lookAt(hips.x,ty,hips.z);
    T.camera.updateMatrixWorld();
    T.renderer.render(T.scene,T.camera);
    return cv.toDataURL('image/png');
  };
  const crowd=T.crowd;
  /* the walk on the level: the first one that can be seen from the side */
  let level=-1, stair=-1;
  for(let i=0;i<crowd.length;i++){
    if(crowd[i].stair) continue;
    if(!crowd[i].last) continue;
    if(place(crowd[i],'side')){ level=i; break; }
  }
  if(level<0) for(let i=0;i<crowd.length;i++){ if(!crowd[i].stair){ level=i; break; } }
  for(let i=0;i<crowd.length;i++){ if(crowd[i].stair){ stair=i; break; } }
  const step=(w,n,mode)=>{ const imgs=[]; for(let f=0;f<n;f++){ T.crowdTick(0.1); imgs.push(shot(w,mode)); } return imgs; };
  const cases=[];
  cases.push(step(crowd[level],12,'side'));                /* on the level */
  /* up the stairs: keep walking until they are climbing */
  const w=crowd[stair];
  let up=[], down=[], prevY=w.last.hips[0].y;
  city.visible=false; open=true;
  for(let f=0;f<4000&&up.length<12;f++){
    T.crowdTick(0.1);
    const y=w.last.hips[0].y;
    if(y-prevY>0.02){ solo(w); up.push(shot(w,'front')); }
    prevY=y;
  }
  /* and back down again */
  for(let f=0;f<8000&&down.length<12;f++){
    T.crowdTick(0.1);
    const y=w.last.hips[0].y;
    if(y-prevY<-0.02){ solo(w); down.push(shot(w,'front')); }
    prevY=y;
  }
  if(up.length<12) up=step(w,12,'front');
  if(down.length<12) down=step(w,12,'front');
  city.visible=true; open=false;
  cases.push(up); cases.push(down);
  /* four big frames, to look at the figure itself */
  T.renderer.setSize(600,600,false);
  T.camera.aspect=1; T.camera.updateProjectionMatrix();
  const big=[];
  for(let f=0;f<4;f++){ T.crowdTick(0.18); big.push(shot(crowd[level],'side')); }
  /* one picture: three rows of twelve */
  const W0=200,H0=280;
  const sheet=document.createElement('canvas');
  sheet.width=W0*12; sheet.height=H0*3;
  const g=sheet.getContext('2d');
  g.fillStyle='#222'; g.fillRect(0,0,sheet.width,sheet.height);
  for(let r=0;r<3;r++) for(let c=0;c<12;c++){
    const d=cases[r][c]; if(!d) continue;
    const img=new Image();
    let bad=false;
    await new Promise(res=>{img.onload=res; img.onerror=()=>{bad=true;res();}; img.src=d;});
    if(bad||!img.width){ window.__bad=(window.__bad||[]); window.__bad.push([r,c,(d||'').slice(0,40),d?d.length:0]); continue; }
    g.drawImage(img,c*W0,r*H0,W0,H0);
  }
  const bs=document.createElement('canvas');
  bs.width=600*4; bs.height=600;
  const bg=bs.getContext('2d');
  for(let c=0;c<4;c++){
    const img=new Image();
    await new Promise(res=>{img.onload=res; img.onerror=res; img.src=big[c];});
    bg.drawImage(img,c*600,0,600,600);
  }
  return JSON.stringify({bad:window.__bad||[],sheet:sheet.toDataURL('image/png'),big:bs.toDataURL('image/png')});
})()`);
const parsed=JSON.parse(strip);
if(parsed.bad.length) console.log('BAD TILES', JSON.stringify(parsed.bad).slice(0,600));
await writeFile(join(OUT, PHONE ? 'filmstrip-phone.png' : 'filmstrip.png'),
  Buffer.from(parsed.sheet.split(',')[1], 'base64'));
await writeFile(join(OUT, PHONE ? 'figure-phone.png' : 'figure.png'),
  Buffer.from(parsed.big.split(',')[1], 'base64'));
console.log('filmstrip ->', join(OUT, PHONE ? 'filmstrip-phone.png' : 'filmstrip.png'));

await b.close();
server.close();
process.exit(report.pass ? 0 : 1);
