import { fileURLToPath } from 'node:url';
import { generate, loadModel } from './solution/model.mjs';

const [prompt = 'the', profile = '1'] = process.argv.slice(2);
if (!['0', '1'].includes(profile)) throw new RangeError('Use profile 0 or 1');
const rom = fileURLToPath(new URL('../tinygpt/inference_rom/', import.meta.url));
console.log(JSON.stringify(generate(prompt, 16, loadModel(rom, Number(profile)))));
