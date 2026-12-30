"""Pure flag evaluation. Must stay identical to sdk/src/evaluate.ts.

Expects a ruleset that has passed `app.core.check.check`.
"""

from app.core.match import test
from app.core.murmur import bucket

MAX_DEPTH = 50


def evaluate(rules, flag, key="", attrs=None):
    """Evaluate one flag for one user.

    Returns a dict with flag, variant, value, reason, error, rule, and trace.
    Treat `value` as read-only: it is the object stored in the ruleset.
    """
    return run(rules, flag, key or "", attrs or {}, [], {})


def run(rules, name, key, attrs, path, seen):
    """`path` holds the flags above this one. `seen` avoids repeated work."""
    if name in seen:
        return seen[name]
    if name in path:
        return fail(name, "CYCLE")
    if len(path) >= MAX_DEPTH:
        return fail(name, "TOO_DEEP")
    flag = rules["flags"].get(name)
    if flag is None:
        return fail(name, "FLAG_NOT_FOUND")
    res = decide(rules, name, flag, key, attrs, path, seen)
    seen[name] = res
    return res


def fail(name, error):
    return {
        "flag": name,
        "variant": None,
        "value": None,
        "reason": "ERROR",
        "error": error,
        "rule": None,
        "trace": [],
    }


def result(name, flag, variant, reason, trace, rule=None, error=None):
    return {
        "flag": name,
        "variant": variant,
        "value": flag["variants"][variant],
        "reason": reason,
        "error": error,
        "rule": rule,
        "trace": trace,
    }


def decide(rules, name, flag, key, attrs, path, seen):
    trace = []
    off = flag["off"]

    trace.append({"at": "kill", "ok": not flag["killed"]})
    if flag["killed"]:
        return result(name, flag, off, "KILLED", trace)

    trace.append({"at": "live", "ok": flag["live"]})
    if not flag["live"]:
        return result(name, flag, off, "OFF", trace)

    for need in flag["needs"]:
        got = run(rules, need["flag"], key, attrs, path + [name], seen)
        good = got["error"] is None and got["variant"] in need["in"]
        trace.append({"at": "prereq", "flag": need["flag"], "got": got["variant"], "ok": good})
        if not good:
            return result(name, flag, off, "PREREQ", trace)

    if flag["group"] is not None:
        if not key:
            return result(name, flag, off, "ERROR", trace, error="TARGETING_KEY_MISSING")
        if not in_slot(rules, name, flag["group"], key, trace):
            return result(name, flag, off, "MUTEX", trace)

    for rule in flag["rules"]:
        miss = first_miss(rule, attrs)
        trace.append({"at": "rule", "id": rule["id"], "miss": miss, "ok": miss is None})
        if miss is None:
            return serve(name, flag, rule["serve"], key, "RULE", trace, rule["id"])

    reason = "ROLLOUT" if "split" in flag["base"] else "DEFAULT"
    return serve(name, flag, flag["base"], key, reason, trace, None)


def in_slot(rules, name, group_key, key, trace):
    group = rules["groups"][group_key]
    num = bucket("mutex", group_key, group["salt"], key)
    good = False
    for slot in group["slots"]:
        if slot["flag"] == name and slot["lo"] <= num < slot["hi"]:
            good = True
    trace.append({"at": "mutex", "group": group_key, "bucket": num, "ok": good})
    return good


def first_miss(rule, attrs):
    """Index of the first condition that fails, or None when all of them match."""
    for pos, cond in enumerate(rule["all"]):
        if not test(cond, attrs):
            return pos
    return None


def serve(name, flag, plan, key, reason, trace, rule):
    if "split" not in plan:
        return result(name, flag, plan["variant"], reason, trace, rule)
    if not key:
        return result(name, flag, flag["off"], "ERROR", trace, rule, "TARGETING_KEY_MISSING")

    num = bucket("rollout", name, flag["salt"], key)
    good = num < plan["pct"]
    trace.append({"at": "rollout", "bucket": num, "pct": plan["pct"], "ok": good})
    if not good:
        return result(name, flag, flag["off"], reason, trace, rule)

    # A separate bucket picks the variant, so changing pct never reshuffles variants.
    num = bucket("variant", name, flag["salt"], key)
    variant = pick(plan["split"], num)
    trace.append({"at": "split", "bucket": num, "variant": variant})
    return result(name, flag, variant, reason, trace, rule)


def pick(split, num):
    top = 0
    for item in split:
        top += item["weight"]
        if num < top:
            return item["variant"]
    return split[-1]["variant"]
