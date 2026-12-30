// Targeting conditions. Must stay identical to app/core/match.py.

import { clean } from "./murmur.js";
import type { Attrs, Cond, Json } from "./types.js";

/** Read an own property only, so an attribute named "constructor" is not found by accident. */
export function own<T>(obj: { [key: string]: T }, key: string): T | undefined {
  return Object.prototype.hasOwnProperty.call(obj, key) ? obj[key] : undefined;
}

function same(one: Json, two: Json): boolean {
  if (typeof one === "string" && typeof two === "string") return clean(one) === clean(two);
  if (typeof one === "boolean" || typeof one === "number") return one === two;
  return false;
}

const inList = (val: Json, vals: Json[]) => vals.some((item) => same(val, item));

function hasAny(val: Json, vals: Json[]): boolean {
  if (Array.isArray(val)) return val.some((item) => inList(item, vals));
  if (typeof val !== "string") return false;
  const text = clean(val);
  return vals.some((item) => typeof item === "string" && text.includes(clean(item)));
}

function edge(op: "starts" | "ends", val: Json, vals: Json[]): boolean {
  if (typeof val !== "string") return false;
  const text = clean(val);
  return vals.some((item) => {
    if (typeof item !== "string") return false;
    return op === "starts" ? text.startsWith(clean(item)) : text.endsWith(clean(item));
  });
}

/** Return true when the user's attributes satisfy one condition. */
export function test(cond: Cond, attrs: Attrs): boolean {
  const { op, vals } = cond;
  const val = own(attrs, cond.attr) ?? null;
  if (op === "exists") return vals.length > 0 && vals[0] === (val !== null);
  if (val === null) return false;
  if (op === "in") return inList(val, vals);
  if (op === "not_in") return !inList(val, vals);
  if (op === "contains") return hasAny(val, vals);
  if (op === "starts" || op === "ends") return edge(op, val, vals);

  const lim = vals[0];
  if (typeof val !== "number" || typeof lim !== "number") return false;
  if (op === "gt") return val > lim;
  if (op === "gte") return val >= lim;
  if (op === "lt") return val < lim;
  if (op === "lte") return val <= lim;
  return false;
}
