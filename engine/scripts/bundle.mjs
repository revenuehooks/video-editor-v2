// Video Editor v2 — the bundle, built once and reused until src/ or the lockfile changes (~3 s saved per run).
// public/ is symlinked, not copied, so a re-cut video is always picked up.
import path from 'node:path';
import fs from 'node:fs';
import crypto from 'node:crypto';
import {bundle} from '@remotion/bundler';

export const CACHE = path.resolve('node_modules/.cache/video-editor-v2');

const editBundle = async () => {
  const h = crypto.createHash('sha1');
  for (const f of [...fs.readdirSync('src', {recursive: true}).sort().map((f) => path.join('src', f)), 'package-lock.json'])
    if (fs.statSync(f).isFile()) h.update(f).update(fs.readFileSync(f));
  const name = `bundle-${h.digest('hex').slice(0, 16)}`, dir = path.join(CACHE, name);
  if (fs.existsSync(dir)) return dir;
  fs.mkdirSync(CACHE, {recursive: true});
  const tmp = `${dir}.${process.pid}`;
  await bundle({entryPoint: path.resolve('src/index.tsx'), outDir: tmp, symlinkPublicDir: true});
  for (const old of fs.readdirSync(CACHE)) if (old.startsWith('bundle-') && !old.includes('.')) fs.rmSync(path.join(CACHE, old), {recursive: true, force: true});
  fs.renameSync(tmp, dir);
  return dir;
};
console.log(await editBundle());
