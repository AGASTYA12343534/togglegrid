import { describe, expect, it } from "vitest";
import { bucket, evaluate, SCALE } from "../src/index.js";
import type { Flag, Ruleset } from "../src/index.js";

const flag = (more: Partial<Flag> = {}): Flag => ({
  kind: "multi", salt: "s1", live: true, killed: false,
  variants: { off: 0, a: 1, b: 2 }, off: "off",
  needs: [], group: null, rules: [], base: { variant: "a" }, ...more,
});
const only = (one: Flag): Ruleset => ({ ver: 1, flags: { f: one }, groups: {} });

describe("sticky rollout", () => {
  it("never moves a user while ramping up", () => {
    const split = [{ variant: "a", weight: 50_000 }, { variant: "b", weight: 50_000 }];
    let old = new Map<string, string | null>();
    for (let pct = 0; pct <= SCALE; pct += 10_000) {
      const rules = only(flag({ base: { pct, split } }));
      const now = new Map<string, string | null>();
      for (let num = 0; num < 2000; num++) {
        const res = evaluate(rules, "f", `user-${num}`);
        if (res.variant !== "off") now.set(`user-${num}`, res.variant);
      }
      for (const [key, variant] of old) expect(now.get(key)).toBe(variant);
      old = now;
    }
    expect(old.size).toBe(2000);
  });
});

describe("bucket", () => {
  it("is never negative, and reaches both halves", () => {
    const all = Array.from({ length: 5000 }, (_, num) => bucket("x", `user-${num}`));
    expect(Math.min(...all)).toBeGreaterThanOrEqual(0);
    expect(Math.max(...all)).toBeLessThan(SCALE);
    expect(all.some((num) => num >= SCALE / 2)).toBe(true);
    expect(all.some((num) => num < SCALE / 2)).toBe(true);
  });
});

describe("arguments", () => {
  it("has safe defaults", () => {
    expect(evaluate(only(flag()), "f").variant).toBe("a");
    const base = { pct: SCALE, split: [{ variant: "a", weight: SCALE }] };
    expect(evaluate(only(flag({ base })), "f").error).toBe("TARGETING_KEY_MISSING");
  });
});
