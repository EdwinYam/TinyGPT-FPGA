export function ascii(text) {
  throw new Error('TODO 01: convert 1–48 ASCII characters to token IDs');
}

export function argmax(values) {
  throw new Error('TODO 01: return the index of the first maximum');
}

export function roundedShift(value, shift) {
  throw new Error('TODO 02: add the rounding bias and divide toward negative infinity');
}

export function quantize(values) {
  throw new Error('TODO 02: choose a shared shift, then round and clamp');
}

export function dot(weights, lanes) {
  throw new Error('TODO 02: accumulate the signed lane products');
}

export function tiledDot(weights, lanes, width = 16) {
  throw new Error('TODO 03: do one dot product per tile and sum all partial results');
}

export function unpack(word, width, count) {
  throw new Error('TODO 03: unpack signed lanes from least significant to most significant');
}

export function linear(matrix, vector) {
  throw new Error('TODO 04: quantize once, then accumulate, rescale and add bias per row');
}

export function layerNorm(vector, parameters, inverse) {
  throw new Error('TODO 05: mean, variance, inverse-square-root LUT, gamma and beta');
}

export function attend(query, entries, exp) {
  throw new Error('TODO 06: two heads, three passes for scores, weights and V aggregation');
}

export class Context {
  entries = [];

  append(token, model) {
    throw new Error('TODO 07: embed, normalize, project QKV and append K/V');
  }
}

export function decode(state, entries, model) {
  throw new Error('TODO 08: attention, two residuals, GELU FFN and logits');
}

export function generate(prompt, count, model) {
  throw new Error('TODO 08: prefill prompt, decode and feed back the new ASCII byte');
}

export { loadModel } from '../rom.mjs';
