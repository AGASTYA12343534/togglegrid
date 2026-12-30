"""Bucketing. Must stay byte-for-byte identical to sdk/src/murmur.ts."""

import re

SCALE = 100_000
MASK = 0xFFFFFFFF
LONE = re.compile("[\ud800-\udfff]")


def clean(text):
    """Replace lone surrogates with U+FFFD, as JavaScript's TextEncoder does."""
    if not LONE.search(text):
        return text
    # Join any split pairs first, so that only truly lone halves are replaced.
    joined = text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "surrogatepass")
    return LONE.sub("\ufffd", joined)


def rotl(num, bits):
    return ((num << bits) | (num >> (32 - bits))) & MASK


def mix(part):
    part = (part * 0xCC9E2D51) & MASK
    return (rotl(part, 15) * 0x1B873593) & MASK


def murmur32(data, seed=0):
    """MurmurHash3 x86 32-bit. Returns an unsigned integer."""
    res = seed & MASK
    end = len(data) & ~3
    for pos in range(0, end, 4):
        res ^= mix(int.from_bytes(data[pos : pos + 4], "little"))
        res = (rotl(res, 13) * 5 + 0xE6546B64) & MASK
    if end < len(data):
        res ^= mix(int.from_bytes(data[end:], "little"))
    res ^= len(data)
    res ^= res >> 16
    res = (res * 0x85EBCA6B) & MASK
    res ^= res >> 13
    res = (res * 0xC2B2AE35) & MASK
    return res ^ (res >> 16)


def join(parts):
    """Prefix each part with its byte length, so ("ab", "c") and ("a", "bc") differ."""
    out = b""
    for part in parts:
        raw = clean(part).encode("utf-8")
        out += str(len(raw)).encode("ascii") + b":" + raw
    return out


def bucket(*parts):
    """Map the parts to an integer from 0 to 99999."""
    return (murmur32(join(parts)) * SCALE) >> 32
