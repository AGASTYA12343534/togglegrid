// The shared files that both languages must pass. See tests/test_vectors.py.
// They are read as raw text and parsed here. A plain JSON import can turn a "__proto__"
// key into a real prototype, which would hide the cases that test for it.

import { describe, expect, it } from "vitest";
import bucketText from "../../vectors/bucket.json?raw";
import evalText from "../../vectors/eval.json?raw";
import fuzzText from "../../vectors/fuzz.json?raw";
import hashText from "../../vectors/hash.json?raw";
import { bucket, evaluate, murmur32 } from "../src/index.js";
import { join } from "../src/murmur.js";
import type { Attrs, Result, Ruleset } from "../src/index.js";

interface HashCase { name: string; hex: string; seed: number; want: number }
interface BucketCase { name: string; parts: string[]; hash: number; bucket: number }
interface EvalCase {
  name: string; rules: string; flag: string; key: string; attrs: Attrs; want: Partial<Result>;
}
interface FuzzSet {
  rules: Ruleset;
  cases: { flag: string; key: string; attrs: Attrs; want: Result }[];
}

const hashes: HashCase[] = JSON.parse(hashText).cases;
const buckets: BucketCase[] = JSON.parse(bucketText).cases;
const evals: { rulesets: Record<string, Ruleset>; cases: EvalCase[] } = JSON.parse(evalText);
const fuzz: FuzzSet[] = JSON.parse(fuzzText).sets;

const bytes = (hex: string) =>
  Uint8Array.from(hex.match(/../g) ?? [], (pair) => parseInt(pair, 16));

describe("published hashes", () => {
  it.each(hashes)("$name", ({ hex, seed, want }) => {
    expect(murmur32(bytes(hex), seed)).toBe(want);
  });
});

describe("buckets", () => {
  it.each(buckets)("$name", (row) => {
    expect(murmur32(join(row.parts))).toBe(row.hash);
    expect(bucket(...row.parts)).toBe(row.bucket);
  });
});

describe("hand-written cases", () => {
  it.each(evals.cases)("$name", ({ rules, flag, key, attrs, want }) => {
    const { variant, value, reason, rule, error } =
      evaluate(evals.rulesets[rules]!, flag, key, attrs);
    expect({ variant, value, reason, rule, error }).toStrictEqual(want);
  });
});

describe("generated cases, full trace", () => {
  it.each(fuzz.map((set, num) => ({ num, set })))("set $num", ({ set }) => {
    for (const { flag, key, attrs, want } of set.cases) {
      expect(evaluate(set.rules, flag, key, attrs)).toStrictEqual(want);
    }
  });

  it("covers every reason and error", () => {
    const all = fuzz.flatMap((set) => set.cases.map((row) => row.want));
    expect(new Set(all.map((res) => res.reason))).toEqual(
      new Set(["KILLED", "OFF", "PREREQ", "MUTEX", "RULE", "ROLLOUT", "DEFAULT", "ERROR"]),
    );
  });
});
