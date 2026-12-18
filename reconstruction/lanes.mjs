export function unpack(word, width, count) {
  return Array.from({ length: count }, (_, lane) =>
    Number(BigInt.asIntN(width, word >> BigInt(lane * width))));
}

