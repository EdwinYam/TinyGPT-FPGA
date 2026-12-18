import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const [stage = 'all', edition = 'starter'] = process.argv.slice(2);
assert(['starter', 'solution'].includes(edition), 'Choose starter or solution');
const m = await import('./' + edition + '/model.mjs');
const rom = fileURLToPath(new URL('../tinygpt/inference_rom/', import.meta.url));
const constant = value => Array(32).fill(value);
const checks = {
  '01': () => {
    assert.deepEqual(m.ascii('the'), [116, 104, 101]);
    assert.throws(() => m.ascii(''));
    assert.throws(() => m.ascii('é'));
    assert.throws(() => m.ascii('a'.repeat(49)));
    assert.equal(m.argmax([-8, -2, -2]), 1);
  },
  '02': () => {
    assert.equal(m.roundedShift(-3, 1), -1);
    assert.equal(m.roundedShift(-3, 0), -3);
    assert.deepEqual(m.quantize([-257, -3, 127, 511]), { shift: 2, lanes: [-64, -1, 32, 127] });
    assert.equal(m.dot([-127, 127, -2], [-127, -127, 9]), -18);
  },
  '03': () => {
    const x = Array.from({ length: 35 }, (_, i) => i - 17);
    const w = Array.from({ length: 35 }, (_, i) => (i % 7) - 3);
    for (const width of [1, 4, 8, 16]) assert.equal(m.tiledDot(w, x, width), m.dot(w, x));
    assert.deepEqual(m.unpack(0x7f80fen, 8, 3), [-2, -128, 127]);
  },
  '04': () => {
    assert.deepEqual(m.linear([{ weights: [-3, 2, 1], scale: 2 ** 19, bias: -4 }], [10, -5, 4]), [-22]);
    assert.deepEqual(m.linear([{ weights: [2], scale: 2 ** 20, bias: 3 }], [256]), [515]);
    const model = m.loadModel(rom, 1);
    assert.deepEqual(model.matrices.map(matrix => [matrix.length, matrix[0].weights.length]),
      [[96, 32], [32, 32], [128, 32], [32, 128], [128, 32]]);
  },
  '05': () => {
    const model = m.loadModel(rom, 0);
    const parameters = Array.from({ length: 32 }, (_, i) => [1024, i]);
    assert.deepEqual(m.layerNorm(constant(42), parameters, model.inverse), parameters.map(pair => pair[1]));
    const v = [-1024, 1024, ...Array(30).fill(0)];
    const normalized = m.layerNorm(v, parameters, model.inverse);
    assert(normalized[0] < 0 && normalized[1] > 0);
    assert.equal(normalized[2], 2);
  },
  '06': () => {
    const model = m.loadModel(rom, 0);
    const entries = [{ key: constant(768), value: constant(-3) }];
    assert.deepEqual(m.attend(constant(1024), entries, model.exp), constant(-3));
    entries.push({ key: constant(768), value: constant(0) });
    assert.deepEqual(m.attend(constant(1024), entries, model.exp), constant(-1));
    entries[0].key.fill(2048, 0, 16);
    const result = m.attend(constant(1024), entries, model.exp);
    assert(result[0] < result[16]);
  },
  '07': () => {
    const model = m.loadModel(rom, 1);
    const context = new m.Context();
    for (const token of m.ascii('the')) context.append(token, model);
    assert.equal(context.entries.length, 3);
    assert.equal(context.entries[0].key.length, 32);
    const previous = context.entries[0];
    const state = context.append(32, model);
    assert.equal(context.entries[0], previous);
    assert.equal(state.query.length, 32);
    assert.equal(context.entries.length, 4);
  },
  '08': () => {
    const reference = JSON.parse(readFileSync(rom + 'reference.json', 'utf8'));
    let bytes = 0;
    for (const [profile, name] of ['general', 'creative'].entries()) {
      const model = m.loadModel(rom, profile);
      for (const [prompt, expected] of Object.entries(reference[name])) {
        const actual = m.generate(prompt, 24, model);
        assert.equal(actual, expected, name + ' ' + prompt);
        bytes += actual.length;
      }
      assert.throws(() => m.generate('x'.repeat(48), 17, model));
    }
    assert.equal(bytes, 768);
    console.log('32 cases, 768 matching ASCII bytes');
  },
};
assert(stage === 'all' || Object.hasOwn(checks, stage), 'Choose a chapter from 01 to 08, or all');
for (const [name, verify] of Object.entries(checks)) {
  if (stage !== 'all' && stage !== name) continue;
  verify();
  console.log('PASS chapter ' + name);
}

