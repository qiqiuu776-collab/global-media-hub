// Bake the light of the city into the colours of its vertices.
//
//   node tools/bake-light.mjs
//
// The world is built by the page (there is one implementation of the
// city, not two), and this tool takes the result and walks over it with
// a ray caster: the sun in its cone, the sky in a hundred and more
// directions, one bounce off whatever the sky hits, and the gold boxes
// in the rooms.  What comes out is one colour per vertex, written to
// site/data/light.bin.
//
// The bake is cached: if the file is there and the world has not moved,
// it is not done again.
import { createServer } from 'node:http';
import { readFile, writeFile, mkdir, stat } from 'node:fs/promises';
import { extname, join, normalize, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', 'site');
const OUT = join(ROOT, 'data', 'light.bin');

/* ---- the light of the world ---------------------------------------- */
const SKY = [0.92, 0.76, 0.82];        /* the cool muted pink of the sky */
const SUN = [1.00, 0.90, 0.76];        /* the warm cream of the sun */
const GOLD = [1.00, 0.62, 0.30];       /* the light of a gold box */
const SKY_RAYS = 96;
const SUN_RAYS = 32;
const SUN_CONE = Math.cos(25 * Math.PI / 180);
const SKY_LEN = 40;
const GOLD_R = 25;
const BOUNCE = 0.35;
const SKY_LEAK = 0.10;      /* the sky that still comes round a corner */
const SKY_GAIN = 0.55;       /* how much the sky gives */
const SUN_GAIN = 1.35;       /* how much the sun gives */
const FACE_TOP = [1.000, 0.920, 0.850];
const FACE_SIDE = [1.000, 0.775, 0.690];
const FACE_UNDER = [0.800, 0.550, 0.500];

/* ---- the world, from the page -------------------------------------- */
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
await new Promise(r => server.listen(8184, '127.0.0.1', r));

const b = await launch({ headless: true });
await b.goto('http://127.0.0.1:8184/world/index.html');
await b.wait(4500);
if (!(await b.eval('!!window.__bakeData'))) {
  await b.goto('http://127.0.0.1:8184/index.html');
  await b.wait(4500);
}
const data = await b.eval('JSON.stringify(window.__bakeData())');
await b.close();
server.close();
const W = JSON.parse(data);

/* the light is cached: if the city has not moved, the light that is
   already baked is left alone */
const stamp=join(ROOT,'data','light.hash');
let lastHash=null;
try{ lastHash=(await readFile(stamp,'utf8')).trim(); }catch{}

/* the hash of the city, the same one the page prints */
function hashBlocks(blocks) {
  let h = 0x811c9dc5 >>> 0;
  const put = (s) => { for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; } };
  put('cubes:' + blocks.length + ';');
  for (const c of blocks) put(c[0].toFixed(4) + ',' + c[1].toFixed(4) + ',' + c[2].toFixed(4) + ',' +
    c[3].toFixed(4) + ',' + c[4].toFixed(4) + ',' + c[5].toFixed(4) + ',' + c[6].toFixed(5) + ',' +
    c[7] + ',' + c[8] + ',' + c[9] + ',' + c[10] + ';');
  return h.toString(16).padStart(8, '0');
}
if (hashBlocks(W.blocks) !== W.hash) {
  console.error('the blocks the page has and the ones this tool read are not the same city');
  process.exit(1);
}
console.log('the city:', W.blocks.length, 'blocks, hash', W.hash, 'grid hash', W.gridHash);
if (lastHash === W.hash && !process.env.FORCE) {
  try { await stat(OUT); console.log('the city has not moved: the light that is baked is left alone'); await b.close(); server.close(); process.exit(0); } catch {}
}
console.log('the surface:', W.verts.length / 3, 'points,', W.gold.length, 'gold boxes');

/* ---- the grid of the city, rebuilt from the blocks ----------------- */
const { S, RISER } = W;
const Q = RISER;
let x0 = 1e9, x1 = -1e9, z0 = 1e9, z1 = -1e9, y1 = 0;
for (const c of W.blocks) {
  x0 = Math.min(x0, c[0] - c[3] / 2); x1 = Math.max(x1, c[0] + c[3] / 2);
  z0 = Math.min(z0, c[2] - c[5] / 2); z1 = Math.max(z1, c[2] + c[5] / 2);
  y1 = Math.max(y1, c[1] + c[4] / 2);
}
const GX = Math.max(1, Math.round((x1 - x0) / Q));
const GZ = Math.max(1, Math.round((z1 - z0) / Q));
const GY = Math.max(1, Math.round(y1 / Q) + 1);
if (GX !== W.GX || GY !== W.GY || GZ !== W.GZ || Math.abs(x0 - W.x0) > 1e-3 || Math.abs(z0 - W.z0) > 1e-3) {
  console.error('the grid this tool built is not the grid the page built');
  process.exit(1);
}
const occ = new Int32Array(GX * GY * GZ).fill(-1);
const idxOf = (gx, gy, gz) => (gy * GZ + gz) * GX + gx;
for (let n = 0; n < W.blocks.length; n++) {
  const c = W.blocks[n];
  const a = [Math.round((c[0] - c[3] / 2 - x0) / Q), Math.round((c[1] - c[4] / 2) / Q), Math.round((c[2] - c[5] / 2 - z0) / Q)];
  const z = [Math.round((c[0] + c[3] / 2 - x0) / Q) - 1, Math.round((c[1] + c[4] / 2) / Q) - 1, Math.round((c[2] + c[5] / 2 - z0) / Q) - 1];
  for (let gy = a[1]; gy <= z[1]; gy++) for (let gz = a[2]; gz <= z[2]; gz++) for (let gx = a[0]; gx <= z[0]; gx++)
    occ[idxOf(gx, gy, gz)] = n;
}
/* the same hash the page prints for its own grid */
{
  let h = 0x811c9dc5 >>> 0;
  const put = (s) => { for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; } };
  put(W.GX + ',' + W.GY + ',' + W.GZ + ',' + W.x0.toFixed(4) + ',' + W.z0.toFixed(4) + ';');
  for (let i = 0; i < occ.length; i++) put(occ[i] + ',');
  if (h.toString(16).padStart(8, '0') !== W.gridHash) {
    console.error('the grid this tool built is not the grid the page built');
    process.exit(1);
  }
}

/* ---- the ray caster ------------------------------------------------ */
/* the ray walks the grid cell by cell (the grid is a quarter of a cell
   wide, so the steps are short and the shadow edges are clean) */
function cast(ox, oy, oz, dx, dy, dz, maxLen) {
  let gx = Math.floor((ox - x0) / Q), gy = Math.floor(oy / Q), gz = Math.floor((oz - z0) / Q);
  const stepX = dx > 0 ? 1 : -1, stepY = dy > 0 ? 1 : -1, stepZ = dz > 0 ? 1 : -1;
  const tDeltaX = dx !== 0 ? Math.abs(Q / dx) : Infinity;
  const tDeltaY = dy !== 0 ? Math.abs(Q / dy) : Infinity;
  const tDeltaZ = dz !== 0 ? Math.abs(Q / dz) : Infinity;
  const bx = x0 + (gx + (dx > 0 ? 1 : 0)) * Q, by = gy * Q, bz = z0 + (gz + (dz > 0 ? 1 : 0)) * Q;
  let tMaxX = dx !== 0 ? (bx - ox) / dx : Infinity;
  let tMaxY = dy !== 0 ? (by - oy) / dy : Infinity;
  let tMaxZ = dz !== 0 ? (bz - oz) / dz : Infinity;
  let t = 0, axis = 0, len = 0;
  for (let step = 0; step < 4096; step++) {
    if (tMaxX < tMaxY && tMaxX < tMaxZ) { gx += stepX; t = tMaxX; tMaxX += tDeltaX; axis = 0; }
    else if (tMaxY < tMaxZ) { gy += stepY; t = tMaxY; tMaxY += tDeltaY; axis = 1; }
    else { gz += stepZ; t = tMaxZ; tMaxZ += tDeltaZ; axis = 2; }
    len = t;
    if (t > maxLen) return null;
    if (gy < 0) {
      /* below the city is the ground it stands on: the walls are
         shadowed by it, and it gives some of its colour back */
      const t = oy / -dy;
      if (t > maxLen) return null;
      return { blk: -1, dist: t, albedo: W.ground };
    }
    if (gx < 0 || gz < 0 || gx >= GX || gy >= GY || gz >= GZ) return null;
    const blk = occ[idxOf(gx, gy, gz)];
    if (blk >= 0) {
      /* the colour of the surface that was hit: the face it was hit on */
      const c = W.blocks[blk];
      let face = FACE_SIDE;
      if (axis === 1) face = (Math.abs(dy) > 0 ? FACE_TOP : FACE_UNDER);
      const hx = ox + dx * t, hy = oy + dy * t, hz = oz + dz * t;
      return { blk, dist: len, albedo: [face[0] * c[6], face[1] * c[6], face[2] * c[6]] };
    }
  }
  return null;
}

/* ---- the bake ------------------------------------------------------ */
const verts = W.verts, normals = W.normals;
const n = verts.length / 3;
const sun = W.sun;
const gold = W.gold.map(g => ({ x: g[0], y: g[1], z: g[2], s: g[3] }));
/* a fixed sequence of directions, the same every time: the bake must come
   out the same twice */
let seed = 0x2f6e2b1 >>> 0;
const rand = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
/* the directions of the sky: cosine weighted over the hemisphere around
   the normal of the point */
const skyLocal = [];
for (let i = 0; i < SKY_RAYS; i++) {
  const a = rand() * Math.PI * 2, r = Math.sqrt(rand());
  skyLocal.push([r * Math.cos(a), r * Math.sin(a), Math.sqrt(Math.max(0, 1 - r * r))]);
}
/* the directions of the sun: inside its cone, around the sun */
const sunLocal = [];
{
  const sl = Math.sqrt(Math.max(0, 1 - sun[1] * sun[1]));
  const t = sl > 1e-6 ? [sun[2] / sl, 0, -sun[0] / sl] : [1, 0, 0];
  const b = [sun[1] * t[2] - sun[2] * t[1], sun[2] * t[0] - sun[0] * t[2], sun[0] * t[1] - sun[1] * t[0]];
  const maxA = Math.acos(SUN_CONE);
  for (let i = 0; i < SUN_RAYS; i++) {
    const a = rand() * Math.PI * 2, th = maxA * Math.sqrt(rand());
    const c = Math.cos(th), s = Math.sin(th);
    sunLocal.push([
      c * sun[0] + s * (Math.cos(a) * t[0] + Math.sin(a) * b[0]),
      c * sun[1] + s * (Math.cos(a) * t[1] + Math.sin(a) * b[1]),
      c * sun[2] + s * (Math.cos(a) * t[2] + Math.sin(a) * b[2])]);
  }
}
const raw=new Float32Array(n*3);
const t0 = Date.now();
for (let v = 0; v < n; v++) {
  const px = verts[v * 3], py = verts[v * 3 + 1], pz = verts[v * 3 + 2];
  const nx = normals[v * 3], ny = normals[v * 3 + 1], nz = normals[v * 3 + 2];
  /* the point a little off the surface, so the ray does not start inside
     its own block */
  const ox = px + nx * 0.02, oy = py + ny * 0.02, oz = pz + nz * 0.02;
  /* a frame around the normal, to turn the local directions into the world */
  let tx, ty, tz;
  if (Math.abs(nx) < 0.9) { tx = -nz; ty = 0; tz = nx; } else { tx = -ny; ty = nx; tz = 0; }
  const tl = Math.hypot(tx, ty, tz) || 1; tx /= tl; ty /= tl; tz /= tl;
  const bx = ny * tz - nz * ty, by = nz * tx - nx * tz, bz = nx * ty - ny * tx;
  /* the sky */
  let skyW = 0, skyR = 0, skyG = 0, skyB = 0;
  for (const d of skyLocal) {
    const wx = tx * d[0] + bx * d[1] + nx * d[2];
    const wy = ty * d[0] + by * d[1] + ny * d[2];
    const wz = tz * d[0] + bz * d[1] + nz * d[2];
    const dot = wx * nx + wy * ny + wz * nz;
    if (dot <= 0) continue;
    const hit = cast(ox, oy, oz, wx, wy, wz, SKY_LEN);
    if (!hit) {
      skyW += dot; skyR += dot * SKY[0]; skyG += dot * SKY[1]; skyB += dot * SKY[2];
    } else {
      /* the sky is shut off here, but the surface it hit gives some of
         its own light back */
      skyW += dot * SKY_LEAK;
      skyR += dot * SKY_LEAK * SKY[0] + dot * BOUNCE * hit.albedo[0];
      skyG += dot * SKY_LEAK * SKY[1] + dot * BOUNCE * hit.albedo[1];
      skyB += dot * SKY_LEAK * SKY[2] + dot * BOUNCE * hit.albedo[2];
    }
  }
  skyW /= SKY_RAYS; skyR /= SKY_RAYS; skyG /= SKY_RAYS; skyB /= SKY_RAYS;
  /* the sun */
  let sunW = 0;
  for (const d of sunLocal) {
    const dot = d[0] * nx + d[1] * ny + d[2] * nz;
    if (dot <= 0) continue;
    if (!cast(ox, oy, oz, d[0], d[1], d[2], SKY_LEN)) sunW += dot;
  }
  sunW /= SUN_RAYS;
  /* the gold boxes: one shadow ray each */
  let goldR = 0, goldG = 0, goldB = 0;
  for (const g of gold) {
    const dx = g.x - ox, dy = g.y - oy, dz = g.z - oz;
    const d = Math.hypot(dx, dy, dz);
    if (d < 1e-3 || d > GOLD_R * 1.6) continue;
    const ux = dx / d, uy = dy / d, uz = dz / d;
    const dot = ux * nx + uy * ny + uz * nz;
    if (dot <= 0) continue;
    if (cast(ox, oy, oz, ux, uy, uz, d)) continue;
    const fall = 1 / (1 + (d * d) / (GOLD_R * GOLD_R));
    goldR += dot * fall * GOLD[0]; goldG += dot * fall * GOLD[1]; goldB += dot * fall * GOLD[2];
  }
  /* the colour of the point: the sky it can see, the sun that reaches it,
     the light that comes back off the walls and the light of the gold */
  const r = skyR * SKY_GAIN + sunW * SUN_GAIN * SUN[0] + goldR * 0.6;
  const g = skyG * SKY_GAIN + sunW * SUN_GAIN * SUN[1] + goldG * 0.6;
  const bq = skyB * SKY_GAIN + sunW * SUN_GAIN * SUN[2] + goldB * 0.6;
  raw[v * 3] = r; raw[v * 3 + 1] = g; raw[v * 3 + 2] = bq;
  if (v % 20000 === 0) process.stdout.write('.');
}
/* the light is scaled so that the brightest points reach the full colour:
   without that the highlights are cut off at the ceiling and the
   gradients are flattened into one flat shade */
const out=new Uint8Array(n*3);
{
  const sorted=Array.from(raw).filter((x,i)=>i%3===0).sort((a,b)=>a-b);
  const hi=sorted[Math.floor(sorted.length*0.995)]||1;
  const gain=1/Math.max(0.05,hi);
  for(let i=0;i<out.length;i++) out[i]=Math.max(0,Math.min(255,Math.round(raw[i]*gain*255)));
  console.log('normalised by', gain.toFixed(3), 'from', hi.toFixed(3));
}
console.log('');
await mkdir(dirname(OUT), { recursive: true });
await writeFile(OUT, Buffer.from(out));
await writeFile(stamp, W.hash);
console.log('baked', n, 'points in', ((Date.now() - t0) / 1000).toFixed(1), 's ->', OUT,
  (out.length / 1024).toFixed(0), 'KB');
