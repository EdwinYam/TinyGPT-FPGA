export { loadModel } from '../rom.mjs';
export { unpack } from '../lanes.mjs';

export function ascii(text) {
  if (!/^[\x00-\x7f]{1,48}$/.test(text)) throw new RangeError('Expected 1–48 ASCII bytes');
  return [...text].map(character => character.charCodeAt(0));
}

export function argmax(values) {
  return values.reduce((best, value, index) => value > values[best] ? index : best, 0);
}

export function roundedShift(value, shift) {
  const denominator = 2 ** shift;
  return Math.floor((value + (shift === 0 ? 0 : denominator / 2)) / denominator);
}

export function quantize(values) {
  const maximum = Math.max(...values.map(Math.abs));
  const shift = maximum === 0 ? 0 : Math.max(0, Math.floor(Math.log2(maximum)) - 6);
  const lanes = values.map(value => Math.min(127, Math.max(-127, roundedShift(value, shift))));
  return { shift, lanes };
}

export function dot(weights, lanes) {
  return weights.reduce((total, weight, index) => total + weight * lanes[index], 0);
}

export function tiledDot(weights, lanes, width = 16) {
  let sum = 0;
  for (let start = 0; start < weights.length; start += width) {
    sum += dot(weights.slice(start, start + width), lanes.slice(start, start + width));
  }
  return sum;
}

export function linear(matrix, vector) {
  const { shift, lanes } = quantize(vector);
  return matrix.map(({ weights, scale, bias }) =>
    roundedShift(tiledDot(weights, lanes) * scale, 20 - shift) + bias);
}

export function layerNorm(vector, parameters, inverse) {
  const mean = Math.floor(vector.reduce((a, b) => a + b, 0) / 32);
  const centered = vector.map(value => value - mean);
  const variance = Math.floor(dot(centered, centered) / 32) + 10;
  const exponent = Math.floor(Math.log2(variance));
  const fraction = Math.floor(variance * 128 / 2 ** exponent) % 128;
  const inv = inverse[exponent * 128 + fraction];
  return centered.map((value, index) => {
    const [gamma, beta] = parameters[index];
    return roundedShift(roundedShift(value * inv, 16) * gamma, 10) + beta;
  });
}

export function attend(query, entries, exp) {
  return [0, 16].flatMap(start => {
    const q = query.slice(start, start + 16);
    const scores = entries.map(({ key }) => Math.floor(dot(key.slice(start, start + 16), q) / 4096));
    const maxScore = Math.max(...scores);
    const weight = scores.map(score => exp[Math.min(255, Math.floor((maxScore - score + 32) / 64))]);
    const denominator = weight.reduce((a, b) => a + b, 0);
    return Array.from({ length: 16 }, (_, lane) => {
      const numerator = dot(weight, entries.map(({ value }) => value[start + lane]));
      return Math.trunc(numerator / denominator);
    });
  });
}

export class Context {
  entries = [];

  append(token, model) {
    const position = this.entries.length;
    const hidden = model.tokens[token].map((value, lane) => value + model.positions[position][lane]);
    const qkv = linear(model.matrices[0], layerNorm(hidden, model.norms[0], model.inverse));
    this.entries.push({ key: qkv.slice(32, 64), value: qkv.slice(64) });
    return { hidden, query: qkv.slice(0, 32) };
  }
}

export function decode(state, entries, model) {
  const add = (left, right) => left.map((value, index) => value + right[index]);
  const projected = linear(model.matrices[1], attend(state.query, entries, model.exp));
  const residual = add(state.hidden, projected);
  const up = linear(model.matrices[2], layerNorm(residual, model.norms[1], model.inverse));
  const activated = up.map(value => {
    if (value < -8192) return 0;
    if (value > 8192) return value;
    return model.gelu[256 + Math.floor((value + 16) / 32)];
  });
  const down = linear(model.matrices[3], activated);
  const normalized = layerNorm(add(residual, down), model.norms[2], model.inverse);
  return argmax(linear(model.matrices[4], normalized));
}

export function generate(prompt, count, model) {
  const tokens = ascii(prompt);
  if (!Number.isInteger(count) || count < 1 || tokens.length + count > 64) throw new RangeError('Context overflow');
  const context = new Context();
  let state;
  for (const token of tokens) state = context.append(token, model);
  let result = '';
  for (let i = 0; i < count; i++) {
    const next = decode(state, context.entries, model);
    result += String.fromCharCode(next);
    if (i + 1 < count) state = context.append(next, model);
  }
  return result;
}
