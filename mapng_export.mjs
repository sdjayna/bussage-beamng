#!/usr/bin/env node
// Build a MapNG level export from map-settings.json without the MapNG app.
//
// MapNG's desktop app runs two Node processes: generateJob.mjs fetches and
// processes the terrain (elevation, imagery, OSM), and exportJob.mjs turns
// that terrain into a BeamNG level ZIP. The app writes their job.json files;
// this driver writes the same two from the repo's settings.
//
//   node mapng_export.mjs --mapng ../mapng --out bussage-export.zip
//
// --settings defaults to map-settings.json, --options to mapng-options.json
// when it exists. The MapNG checkout must be the build the settings name.
import { execFileSync, spawn } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const arg = (name, fallback) => {
  const i = process.argv.indexOf(`--${name}`);
  return i > 0 ? process.argv[i + 1] : fallback;
};
const flag = (name) => process.argv.includes(`--${name}`);

const mapng = path.resolve(arg('mapng', path.join(ROOT, '..', 'mapng')));
const settingsPath = path.resolve(arg('settings', path.join(ROOT, 'map-settings.json')));
const optionsPath = path.resolve(arg('options', path.join(ROOT, 'mapng-options.json')));
const out = path.resolve(arg('out', path.join(ROOT, 'bussage-export.zip')));
const work = path.resolve(arg('work', path.join(path.dirname(out), '.mapng-work')));
const heapMb = Number(arg('heap-mb', 8192));

const settings = JSON.parse(fs.readFileSync(settingsPath, 'utf8'));
const options = fs.existsSync(optionsPath) ? JSON.parse(fs.readFileSync(optionsPath, 'utf8')) : {};
const version = JSON.parse(fs.readFileSync(path.join(mapng, 'desktop', 'package.json'), 'utf8')).version;
const commit = (() => {
  try {
    return execFileSync('git', ['-C', mapng, 'rev-parse', '--short', 'HEAD']).toString().trim();
  } catch {
    return 'unknown';
  }
})();

if (settings.mapngBuild && settings.mapngBuild !== commit) {
  throw new Error(`map-settings.json names MapNG ${settings.mapngBuild}; the checkout is ${commit}`);
}
if (fs.existsSync(out)) throw new Error(`${out} exists: choose an unused output path`);

const centre = { lat: settings.centre.latitude, lng: settings.centre.longitude };
const resolution = Number(settings.resolution);
const mpp = Number(settings.metresPerSample);

/** Run one MapNG runner and return its final 'done' message. */
function runRunner(name, dir) {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [`--max-old-space-size=${heapMb}`, path.join(mapng, 'desktop', 'runner', name), dir], {
      cwd: mapng,
      env: { ...process.env, MAPNG_ASSETS: path.join(mapng, 'public') },
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    let buffer = '';
    let done = null;
    let failure = null;
    let stderr = '';
    const line = (text) => {
      if (!text.startsWith('{')) return;
      let message;
      try { message = JSON.parse(text); } catch { return; }
      if (message.type === 'error') { failure = message; return; }
      if (message.type === 'done') { done = message; return; }
      if (message.type === 'progress') {
        const update = message.update || message.step;
        if (update) console.log(`[${name}] ${update}`);
        return;
      }
    };
    child.stdout.on('data', (chunk) => {
      buffer += chunk;
      let at;
      while ((at = buffer.indexOf('\n')) >= 0) {
        line(buffer.slice(0, at));
        buffer = buffer.slice(at + 1);
      }
    });
    child.stderr.on('data', (chunk) => { stderr += chunk; });
    child.on('close', (code) => {
      if (buffer) line(buffer);
      if (failure) reject(new Error(`${name}: ${failure.message}`));
      else if (done) resolve(done);
      else reject(new Error(`${name} exited ${code} without a result${stderr ? `:\n${stderr.slice(-2000)}` : ''}`));
    });
    child.on('error', reject);
  });
}

/** Every file a job value points at, from one directory to another. */
function copyRefs(value, from, to) {
  if (Array.isArray(value)) return value.forEach((v) => copyRefs(v, from, to));
  if (!value || typeof value !== 'object') return;
  if (typeof value.$file === 'string') {
    const name = path.basename(value.$file);
    const source = path.join(from, name);
    if (!fs.existsSync(source)) throw new Error(`Missing job value ${source}`);
    fs.copyFileSync(source, path.join(to, name));
    return;
  }
  Object.values(value).forEach((v) => copyRefs(v, from, to));
}

async function main() {
  fs.mkdirSync(work, { recursive: true });
  const session = path.join(work, 'generate');
  fs.mkdirSync(session, { recursive: true });
  const generate = {
    center: centre,
    resolution,
    includeOSM: settings.includeOSM !== false,
    useUSGS: false,
    useGPXZ: false,
    useKRON86: false,
    gpxzApiKey: '',
    generationOptions: {
      processingMetersPerPixel: mpp,
      ...(settings.elevation !== 'global' ? { useMapterhorn: true } : {}),
    },
    localStorage: {},
  };
  fs.writeFileSync(path.join(session, 'job.json'), JSON.stringify(generate));
  console.log(`Generating ${resolution}² at ${mpp} m/px around ${centre.lat}, ${centre.lng} with MapNG ${commit}`);
  const generated = await runRunner('generateJob.mjs', session);
  console.log(`Terrain generated: ${generated.width} x ${generated.height} in ${generated.seconds.toFixed(1)} s`);

  const terrain = JSON.parse(fs.readFileSync(path.join(session, 'terrain.json'), 'utf8'));
  const job = path.join(work, 'export');
  fs.mkdirSync(job, { recursive: true });
  copyRefs(terrain, session, job);
  const exportOptions = {
    ...options,
    levelName: settings.level,
    requestedResolution: resolution,
    appVersion: version,
    platform: 'desktop',
    ...(typeof settings.leftHandTraffic === 'boolean' ? { rightHandDrive: settings.leftHandTraffic } : {}),
    ...(typeof settings.embeddedMapData === 'boolean' ? { bundleOsm: settings.embeddedMapData } : {}),
  };
  const exportJob = {
    center: centre,
    terrainData: terrain,
    options: exportOptions,
    outputDir: path.join(job, 'out'),
    sources: { dir: path.join(job, 'export-sources'), mode: 'record' },
  };
  fs.writeFileSync(path.join(job, 'job.json'), JSON.stringify(exportJob));
  console.log(`Exporting level ${exportOptions.levelName} with MapNG ${commit}`);
  const exported = await runRunner('exportJob.mjs', job);
  console.log(`Level exported: ${exported.filename}, ${(exported.size / 2 ** 20).toFixed(1)} MB in ${exported.seconds.toFixed(1)} s`);

  fs.mkdirSync(path.dirname(out), { recursive: true });
  try { fs.renameSync(exported.path, out); }
  catch (error) {
    if (error.code !== 'EXDEV') throw error;
    fs.copyFileSync(exported.path, out);
    fs.rmSync(exported.path, { force: true });
  }
  const hash = crypto.createHash('sha256');
  hash.update(fs.readFileSync(out));
  const provenance = {
    mapngBuild: commit,
    mapngVersion: version,
    generatedAt: new Date().toISOString(),
    settings,
    options: exportOptions,
    zip: path.basename(out),
    bytes: fs.statSync(out).size,
    sha256: hash.digest('hex'),
    terrain: { width: generated.width, height: generated.height },
  };
  fs.writeFileSync(`${out}.mapng.json`, `${JSON.stringify(provenance, null, 2)}\n`);
  console.log(`Wrote ${out} (${provenance.bytes} bytes, sha256 ${provenance.sha256})`);
  if (!flag('keep')) fs.rmSync(work, { recursive: true, force: true });
}

main().catch((error) => {
  console.error(error?.stack || String(error));
  process.exit(1);
});
