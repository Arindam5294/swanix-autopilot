// node render.mjs <plan.json> <out.mp4>  - headless render of the Motion Canvas-style scene via Revideo.
import {renderVideo} from '@revideo/renderer';
import fs from 'node:fs';
import path from 'node:path';

const [planFile, out] = process.argv.slice(2);
const {plan} = JSON.parse(fs.readFileSync(planFile, 'utf8'));
const size = {'9:16': {x: 1080, y: 1920}, '16:9': {x: 1920, y: 1080}, '1:1': {x: 1080, y: 1080}}[plan.aspect] || {x: 1080, y: 1920};
const exe = process.env.MC_CHROME || undefined;
const file = await renderVideo({
  projectFile: './src/project.ts',
  variables: {plan},
  settings: {
    outFile: 'motion-canvas.mp4', outDir: path.resolve('output'), logProgress: true, workers: 1,
    projectSettings: {size, exporter: {name: '@revideo/core/ffmpeg', options: {format: 'mp4'}}},
    puppeteer: {headless: true, executablePath: exe, args: ['--no-sandbox', '--disable-dev-shm-usage']},
  },
});
fs.copyFileSync(file, out);
console.log('motion-canvas render ->', out);
