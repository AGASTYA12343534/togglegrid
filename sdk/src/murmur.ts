// Bucketing. Must stay byte-for-byte identical to app/core/murmur.py.

export const SCALE = 100_000;
const enc = new TextEncoder();

/** Replace lone surrogates with U+FFFD. With the `u` flag, valid pairs do not match. */
export function clean(text: string): string {
  return text.replace(/\p{Surrogate}/gu, "\ufffd");
}

const rotl = (num: number, bits: number) => (num << bits) | (num >>> (32 - bits));

function mix(part: number): number {
  return Math.imul(rotl(Math.imul(part, 0xcc9e2d51), 15), 0x1b873593);
}

/** MurmurHash3 x86 32-bit. Returns an unsigned integer. */
export function murmur32(data: Uint8Array, seed = 0): number {
  let res = seed | 0;
  const end = data.length & ~3;
  for (let pos = 0; pos < end; pos += 4) {
    res ^= mix(data[pos]! | (data[pos + 1]! << 8) | (data[pos + 2]! << 16) | (data[pos + 3]! << 24));
    res = Math.imul(rotl(res, 13), 5) + 0xe6546b64 | 0;
  }
  let tail = 0;
  for (let pos = data.length - 1; pos >= end; pos--) tail = (tail << 8) | data[pos]!;
  if (end < data.length) res ^= mix(tail);
  res ^= data.length;
  res = Math.imul(res ^ (res >>> 16), 0x85ebca6b);
  res = Math.imul(res ^ (res >>> 13), 0xc2b2ae35);
  // JavaScript bitwise results are signed. Without >>> 0, half of all buckets go negative.
  return (res ^ (res >>> 16)) >>> 0;
}

/** Prefix each part with its byte length, so ("ab", "c") and ("a", "bc") differ. */
export function join(parts: string[]): Uint8Array {
  let text = "";
  for (const part of parts) {
    const good = clean(part);
    text += `${enc.encode(good).length}:${good}`;
  }
  return enc.encode(text);
}

/** Map the parts to an integer from 0 to 99999. The product stays below 2^53. */
export function bucket(...parts: string[]): number {
  return Math.floor((murmur32(join(parts)) * SCALE) / 2 ** 32);
}
