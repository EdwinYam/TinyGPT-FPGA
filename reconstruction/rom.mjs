import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import { unpack } from './lanes.mjs';

export function loadModel(directory, profile) {
  const read = name => readFileSync(join(directory, name + '.hex'), 'utf8')
    .trim().split(/\s+/).map(word => BigInt('0x' + word));
  const weights = read('weights');
  const coefficients = read('coefficients');
  const embeddings = read('embedding');
  const norms = read('norm');
  const shape = [[0, 0, 96, 2], [192, 96, 32, 2], [256, 128, 128, 2], [512, 256, 32, 8], [768, 288, 128, 2]];
  const matrices = shape.map(([weightBase, coeffBase, rows, tiles]) =>
    Array.from({ length: rows }, (_, row) => {
      const start = profile * 1024 + weightBase + row * tiles;
      const word = coefficients[profile * 512 + coeffBase + row];
      return {
        weights: weights.slice(start, start + tiles).flatMap(tile => unpack(tile, 8, 16)),
        scale: Number(BigInt.asIntN(24, word)),
        bias: Number(BigInt.asIntN(32, word >> 32n)),
      };
    }));
  const vectors = offset => Array.from({ length: offset === 0 ? 128 : 64 }, (_, row) => {
    const start = profile * 8192 + offset + row * 32;
    return embeddings.slice(start, start + 32).map(word => Number(BigInt.asIntN(16, word)));
  });
  return {
    matrices, tokens: vectors(0), positions: vectors(4096),
    norms: Array.from({ length: 3 }, (_, stage) => {
      const start = profile * 128 + stage * 32;
      return norms.slice(start, start + 32).map(word => unpack(word, 16, 2));
    }),
    inverse: read('inv').map(Number), exp: read('exp').map(Number),
    gelu: read('gelu').map(word => Number(BigInt.asIntN(16, word))),
  };
}
