// Pure flag evaluation. Must stay identical to app/core/evaluate.py.

import { own, test } from "./match.js";
import { bucket } from "./murmur.js";
import type {
  Attrs, Fault, Flag, Reason, Result, Rule, Ruleset, Serve, Share, Step,
} from "./types.js";

export const MAX_DEPTH = 50;

/**
 * Evaluate one flag for one user. The ruleset must already be validated by the server.
 * Treat `value` as read-only: it is the object stored in the ruleset.
 */
export function evaluate(rules: Ruleset, flag: string, key = "", attrs: Attrs = {}): Result {
  return run(rules, flag, key, attrs, [], new Map());
}

function run(
  rules: Ruleset, name: string, key: string, attrs: Attrs,
  path: string[], seen: Map<string, Result>,
): Result {
  const old = seen.get(name);
  if (old) return old;
  if (path.includes(name)) return fail(name, "CYCLE");
  if (path.length >= MAX_DEPTH) return fail(name, "TOO_DEEP");
  const flag = own(rules.flags, name);
  if (!flag) return fail(name, "FLAG_NOT_FOUND");
  const res = decide(rules, name, flag, key, attrs, path, seen);
  seen.set(name, res);
  return res;
}

function fail(flag: string, error: Fault): Result {
  return { flag, variant: null, value: null, reason: "ERROR", error, rule: null, trace: [] };
}

function result(
  name: string, flag: Flag, variant: string, reason: Reason, trace: Step[],
  rule: string | null = null, error: Fault | null = null,
): Result {
  return { flag: name, variant, value: flag.variants[variant]!, reason, error, rule, trace };
}

function decide(
  rules: Ruleset, name: string, flag: Flag, key: string, attrs: Attrs,
  path: string[], seen: Map<string, Result>,
): Result {
  const trace: Step[] = [];
  const { off } = flag;

  trace.push({ at: "kill", ok: !flag.killed });
  if (flag.killed) return result(name, flag, off, "KILLED", trace);

  trace.push({ at: "live", ok: flag.live });
  if (!flag.live) return result(name, flag, off, "OFF", trace);

  for (const need of flag.needs) {
    const got = run(rules, need.flag, key, attrs, [...path, name], seen);
    const ok = got.error === null && got.variant !== null && need.in.includes(got.variant);
    trace.push({ at: "prereq", flag: need.flag, got: got.variant, ok });
    if (!ok) return result(name, flag, off, "PREREQ", trace);
  }

  if (flag.group !== null) {
    if (!key) return result(name, flag, off, "ERROR", trace, null, "TARGETING_KEY_MISSING");
    if (!inSlot(rules, name, flag.group, key, trace)) {
      return result(name, flag, off, "MUTEX", trace);
    }
  }

  for (const rule of flag.rules) {
    const miss = firstMiss(rule, attrs);
    trace.push({ at: "rule", id: rule.id, miss, ok: miss === null });
    if (miss === null) return serve(name, flag, rule.serve, key, "RULE", trace, rule.id);
  }

  const reason = "split" in flag.base ? "ROLLOUT" : "DEFAULT";
  return serve(name, flag, flag.base, key, reason, trace, null);
}

function inSlot(
  rules: Ruleset, name: string, groupKey: string, key: string, trace: Step[],
): boolean {
  const group = rules.groups[groupKey]!;
  const num = bucket("mutex", groupKey, group.salt, key);
  const ok = group.slots.some((slot) => slot.flag === name && slot.lo <= num && num < slot.hi);
  trace.push({ at: "mutex", group: groupKey, bucket: num, ok });
  return ok;
}

/** Index of the first condition that fails, or null when all of them match. */
function firstMiss(rule: Rule, attrs: Attrs): number | null {
  const pos = rule.all.findIndex((cond) => !test(cond, attrs));
  return pos < 0 ? null : pos;
}

function serve(
  name: string, flag: Flag, plan: Serve, key: string, reason: Reason,
  trace: Step[], rule: string | null,
): Result {
  if (!("split" in plan)) return result(name, flag, plan.variant, reason, trace, rule);
  if (!key) return result(name, flag, flag.off, "ERROR", trace, rule, "TARGETING_KEY_MISSING");

  const num = bucket("rollout", name, flag.salt, key);
  const ok = num < plan.pct;
  trace.push({ at: "rollout", bucket: num, pct: plan.pct, ok });
  if (!ok) return result(name, flag, flag.off, reason, trace, rule);

  // A separate bucket picks the variant, so changing pct never reshuffles variants.
  const spot = bucket("variant", name, flag.salt, key);
  const variant = pick(plan.split, spot);
  trace.push({ at: "split", bucket: spot, variant });
  return result(name, flag, variant, reason, trace, rule);
}

function pick(split: Share[], num: number): string {
  let top = 0;
  for (const item of split) {
    top += item.weight;
    if (num < top) return item.variant;
  }
  return split[split.length - 1]!.variant;
}
