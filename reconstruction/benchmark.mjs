import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { ascii, Context, decode, generate, loadModel } from './solution/model.mjs';

for (const size of [32, 128]) {
  for (const lanes of [1, 4, 8, 16]) {
    const tiles = Math.ceil(size / lanes);
    console.log(`N=${size}, lanes=${lanes}, tiles=${tiles}, fetch/send cycles=${2 * tiles}, bytes/tile=${lanes}`);
  }
}

const rom = fileURLToPath(new URL('../tinygpt/inference_rom/', import.meta.url));
const model = loadModel(rom, 1);
const prompt = 'the';
const count = 16;
const prefix = ascii(prompt);
const cachedContext = new Context();
let cachedState;
for (const token of prefix) cachedState = cachedContext.append(token, model);

let replays = 0;
for (let index = 0; index < count; index++) {
  const replay = new Context();
  let replayState;
  for (const token of prefix) replayState = replay.append(token, model);
  replays += replay.entries.length;
  const predicted = decode(replayState, replay.entries, model);
  assert.equal(decode(cachedState, cachedContext.entries, model), predicted);
  prefix.push(predicted);
  if (index + 1 < count) cachedState = cachedContext.append(predicted, model);
}
const continuation = String.fromCharCode(...prefix.slice(prompt.length));
assert.equal(continuation, generate(prompt, count, model));
assert.equal(cachedContext.entries.length, 18);
assert.equal(replays, 168);
console.log(`QKV projections: cached=${cachedContext.entries.length}, replay=${replays}, continuation=${JSON.stringify(continuation)}`);
