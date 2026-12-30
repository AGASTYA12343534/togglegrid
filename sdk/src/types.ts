export type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
export type Attrs = { [key: string]: Json };

export type Op =
  | "in" | "not_in" | "contains" | "starts" | "ends"
  | "gt" | "gte" | "lt" | "lte" | "exists";

export interface Cond { attr: string; op: Op; vals: Json[] }
export interface Share { variant: string; weight: number }
export type Serve = { variant: string } | { pct: number; split: Share[] };
export interface Rule { id: string; all: Cond[]; serve: Serve }
export interface Need { flag: string; in: string[] }

export interface Flag {
  kind: "bool" | "multi" | "json";
  salt: string;
  live: boolean;
  killed: boolean;
  variants: { [name: string]: Json };
  off: string;
  needs: Need[];
  group: string | null;
  rules: Rule[];
  base: Serve;
}

export interface Slot { flag: string; lo: number; hi: number }
export interface Group { salt: string; slots: Slot[] }

export interface Ruleset {
  ver: 1;
  flags: { [key: string]: Flag };
  groups: { [key: string]: Group };
}

export type Reason =
  | "KILLED" | "OFF" | "PREREQ" | "MUTEX" | "RULE" | "ROLLOUT" | "DEFAULT" | "ERROR";
export type Fault = "FLAG_NOT_FOUND" | "TARGETING_KEY_MISSING" | "CYCLE" | "TOO_DEEP";

export type Step =
  | { at: "kill" | "live"; ok: boolean }
  | { at: "prereq"; flag: string; got: string | null; ok: boolean }
  | { at: "mutex"; group: string; bucket: number; ok: boolean }
  | { at: "rule"; id: string; miss: number | null; ok: boolean }
  | { at: "rollout"; bucket: number; pct: number; ok: boolean }
  | { at: "split"; bucket: number; variant: string };

export interface Result {
  flag: string;
  variant: string | null;
  value: Json;
  reason: Reason;
  error: Fault | null;
  rule: string | null;
  trace: Step[];
}
