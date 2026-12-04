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
await b.goto('http://127.0.0.1:8177/index.html');
await b.wait(3500);

const label = PHONE ? 'phone 390x844 dpr3 cpu x4' : 'desktop 1440x900';
const report = await b.eval(`(async()=>{
  const T=window.__test;
  const out={};
  const stats=T.crowdStats();
  out.count={target:stats.target, walkers:T.crowd.length, onStairs:stats.onStairs,
    plannedStops:T.crowd.filter(w=>w.wantStop).length,
    stairShare:+(stats.onStairs/Math.max(1,T.crowd.length)).toFixed(3),
    sharedCells:stats.shared};

  /* ---------- 1. the feet must not slide ---------- */
  const dt=1/60;
  const prev=new Map();
  const skate=[], reach=[], badReach=[], kneeBack=[], badBone=[], kneeBend=[], swingSpeed=[], thighErr=[], shinErr=[], badKnee=[], badFoot=0, footN=0;
  const speedOf=T.crowd.map(w=>w.speed);
  for(let f=0;f<240;f++){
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
  const q=(a,p)=>{const s=a.slice().sort((x,y)=>x-y);return s[Math.min(s.length-1,Math.floor(s.length*p))]||0;};
  const med=q(skate,0.5), p95=q(skate,0.95);
  out.skate={n:skate.length, median:+med.toFixed(4), p95:+p95.toFixed(4),
    pass: med<0.03 && p95<0.10};
  out.gait={kneeBendMedian:+q(kneeBend,0.5).toFixed(1),kneeBendMax:+Math.max(...kneeBend).toFixed(1),
    kneeBendP95:+q(kneeBend,0.95).toFixed(1),
    swingFootSpeedMedian:+q(swingSpeed,0.5).toFixed(2),swingFootSpeedP95:+q(swingSpeed,0.95).toFixed(2)};
  out.legs={badBone:badBone.slice(0,5),nBadBone:badBone.length,kneeBack:kneeBack.slice(0,4),nKneeBack:kneeBack.length,badReach:badReach.slice(0,6),nBad:badReach.length,reachMax:+Math.max(...reach).toFixed(4),
    reachPass:Math.max(...reach)<=0.999,
    thighErr:+(Math.max(...thighErr)||0).toFixed(4),
    shinErr:+(Math.max(...shinErr)||0).toFixed(4),
    thighPass:Math.max(...thighErr)<0.005, shinPass:Math.max(...shinErr)<0.005,
    kneeBendMax:+(Math.max(...badKnee)||0).toFixed(3)};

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
  out.geometry={feetChecked:checked, feetInside:inside, pass:inside===0};

  /* ---------- 2b. the stops and the turns ---------- */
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
  out.spread={sharedCells:shared, worstBlock:worst, pass:shared===0&&worst<=3};

  /* ---------- 4. what a frame of crowd costs ---------- */
  const t0=performance.now();
  for(let i=0;i<60;i++) T.crowdTick(dt);
  const ms=(performance.now()-t0)/60;
  out.perf={msPerFrame:+ms.toFixed(3), pass:ms<=2.0};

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
  const oldFov=T.camera.fov; T.camera.fov=28; T.camera.updateProjectionMatrix();
  /* is there a clear line from the walker to where the camera would be? */
  const clear=(fx,fy,fz,tx,ty,tz)=>{
    const dx=tx-fx, dy=ty-fy, dz=tz-fz;
    const n=Math.max(20,Math.ceil(Math.hypot(dx,dz)));
    for(let i=1;i<n;i++){
      const t=i/n;
      const px=fx+dx*t, py=fy+dy*t, pz=fz+dz*t;
      const gi=Math.floor(px/T.S), gk=Math.floor(pz/T.S);
      if(T.fdir.has(T.K(gi,gk))) continue;      /* a flight is open above */
      if(T.topAt(gi,gk)*T.S>py+0.2) return false;
    }
    return true;
  };
  /* a side view of this walker, from whichever side is open */
  const shot=(w,mode)=>{
    /* on a staircase the camera has to stay down in the trench, or the
       walls of the flight hide everything */
    const p=mode==='front'?w.last.feet[0]:w.last.hips[0];
    const fx=w.facing.x, fz=w.facing.z;
    const sx=fz, sz=-fx;
    /* a staircase is walled in on both sides, so it is looked at from the
       front; on the level a side view shows the walk best */
    const side=[sx,sz], front=[fx,fz];
    const cands=[];
    if(mode==='front'){
      /* down in the trench, looking along it */
      for(const d of [3.5,5,7]) cands.push([front,d,0.35,0]);
      for(const d of [4,6]) cands.push([front,d,1.2,0]);
      for(const d of [1.5,2.5]) cands.push([side,d,7,0]);
    }else{
      for(const d of [5,6.5]) for(const a of [0,0.5,-0.5,1,-1,1.6,-1.6])
        cands.push([side,d,0.9,a]);
      for(const d of [4,6]) cands.push([front,d,0.8,0]);
    }
    let cx=p.x, cy=p.y+1.6, cz=p.z, got=false;
    for(const [dir,d,hgt,a] of cands){
      const ca=Math.cos(a), sa=Math.sin(a);
      const tx=p.x+(dir[0]*ca-dir[1]*sa)*d, tz=p.z+(dir[1]*ca+dir[0]*sa)*d;
      if(clear(p.x,p.y,p.z,tx,p.y+hgt,tz)){ cx=tx; cy=p.y+hgt; cz=tz; got=true; break; }
    }
    if(!got){ cx=p.x+side[0]*12; cy=p.y+1.6; cz=p.z+side[1]*12; }
    T.camera.position.set(cx,cy,cz);
    T.camera.lookAt(p.x,p.y+(mode==='front'?0.25:0.1),p.z);
    T.camera.updateMatrixWorld();
    T.renderer.render(T.scene,T.camera);
    return cv.toDataURL('image/png');
  };
  const crowd=T.crowd;
  let level=-1, stair=-1;
  for(let i=0;i<crowd.length;i++){
    if(level<0&&!crowd[i].stair) level=i;
    if(stair<0&&crowd[i].stair) stair=i;
  }
  const step=(w,n,mode)=>{ const imgs=[]; for(let f=0;f<n;f++){ T.crowdTick(0.1); imgs.push(shot(w,mode)); } return imgs; };
  const cases=[];
  cases.push(step(crowd[level],12,'side'));                /* on the level */
  /* up the stairs: keep walking until they are climbing */
  const w=crowd[stair];
  let up=[], down=[], prevY=w.last.hips[0].y;
  for(let f=0;f<4000&&up.length<12;f++){
    T.crowdTick(0.1);
    const y=w.last.hips[0].y;
    if(y-prevY>0.02) up.push(shot(w,'front'));
    prevY=y;
  }
  /* and back down again */
  for(let f=0;f<8000&&down.length<12;f++){
    T.crowdTick(0.1);
    const y=w.last.hips[0].y;
    if(y-prevY<-0.02) down.push(shot(w,'front'));
    prevY=y;
  }
  if(up.length<12) up=step(w,12,'front');
  if(down.length<12) down=step(w,12,'front');
  cases.push(up); cases.push(down);
  /* four big frames, to look at the figure itself */
  T.renderer.setSize(600,600,false);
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
