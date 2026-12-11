// 카카오 클라이언트 Content.ggpk 를 읽기 전용으로 열어 pathofexile-dat 로 표를 꺼낸다.
// 사용: node ggpk-export.mjs <Content.ggpk> <출력 폴더>   (출력 폴더에 config.json)
import * as fs from 'node:fs/promises';
import * as path from 'node:path';
import { FileLoader } from 'pathofexile-dat/bundles.js';
import { exportTables } from './node_modules/pathofexile-dat/dist/cli/export-tables.js';

const [ggpkPath, outDir] = process.argv.slice(2);
const fh = await fs.open(ggpkPath, 'r'); // 읽기 전용

async function read(off, len) {
  const b = Buffer.alloc(len);
  const { bytesRead } = await fh.read(b, 0, len, off);
  if (bytesRead !== len) throw new Error(`short read @${off}`);
  return b;
}

async function record(off) {
  const h = await read(off, 8);
  return { len: h.readUInt32LE(0), tag: h.toString('latin1', 4, 8), off };
}

const root = await record(0);
if (root.tag !== 'GGPK') throw new Error('not a GGPK');
const g = await read(8, 4 + 16);
const version = g.readUInt32LE(0);
const charSize = version === 4 ? 4 : 2;
const decode = (b) => charSize === 4
  ? Array.from({ length: b.length / 4 }, (_, i) => String.fromCodePoint(b.readUInt32LE(i * 4))).join('')
  : b.toString('utf16le');
const offsets = [Number(g.readBigUInt64LE(4)), Number(g.readBigUInt64LE(12))];

async function readDir(off) {
  const r = await record(off);
  const b = await read(off + 8, r.len - 8);
  const nameLen = b.readUInt32LE(0), count = b.readUInt32LE(4);
  let p = 8 + 32;
  const name = decode(b.subarray(p, p + (nameLen - 1) * charSize)); p += nameLen * charSize;
  const entries = [];
  for (let i = 0; i < count; i++) { entries.push(Number(b.readBigUInt64LE(p + 4))); p += 12; }
  return { name, entries };
}

async function fileOrDir(off) {
  const r = await record(off);
  if (r.tag === 'PDIR') return { dir: await readDir(off) };
  if (r.tag !== 'FILE') return null;
  const b = await read(off + 8, 4 + 32);
  const nameLen = b.readUInt32LE(0);
  const nb = await read(off + 8 + 36, (nameLen - 1) * charSize);
  const dataOff = off + 8 + 36 + nameLen * charSize;
  return { file: { name: decode(nb), off: dataOff, size: r.len - (dataOff - off) } };
}

let rootDir;
for (const o of offsets) { const r = await record(o); if (r.tag === 'PDIR') rootDir = await readDir(o); }
const files = new Map();
async function walk(dir, prefix) {
  for (const e of dir.entries) {
    const x = await fileOrDir(e);
    if (x?.dir) await walk(x.dir, prefix + x.dir.name + '/');
    else if (x?.file) files.set(prefix + x.file.name, x.file);
  }
}
let bundlesDir;
for (const e of rootDir.entries) { const x = await fileOrDir(e); if (x?.dir?.name === 'Bundles2') bundlesDir = x.dir; }
await walk(bundlesDir, '');
console.log(`GGPK v${version}, Bundles2 files: ${files.size}`);

const bundleLoader = {
  cache: new Map(),
  async fetchFile(name) {
    if (this.cache.has(name)) return this.cache.get(name);
    const f = files.get(name);
    if (!f) throw new Error(`missing bundle ${name}`);
    const b = new Uint8Array(await read(f.off, f.size));
    this.cache.set(name, b);
    return b;
  },
  clearBundleCache() { this.cache.clear(); },
};
const loader = await FileLoader.create(bundleLoader);
const config = JSON.parse(await fs.readFile(path.join(outDir, 'config.json'), 'utf-8'));
config.steam = 'Path of Exile 2'; // 표 구조를 PoE2 기준으로
process.chdir(outDir);
await exportTables(config, path.join(outDir, 'tables'), loader);
for (const p of config.files || []) {
  const c = await loader.tryGetFileContents(p);
  if (c) { const out = path.join(outDir, 'files', p); await fs.mkdir(path.dirname(out), { recursive: true }); await fs.writeFile(out, c); }
  else console.log('no file', p);
}
await fh.close();
console.log('done');
