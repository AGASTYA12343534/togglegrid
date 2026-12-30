"""Ruleset validation. Runs before a ruleset is stored, so evaluation can trust it."""

import math
from itertools import pairwise

from app.core.evaluate import MAX_DEPTH
from app.core.match import NUM_OPS, OPS, TEXT_OPS, is_num
from app.core.murmur import SCALE

KINDS = {"bool", "multi", "json"}
MAX_KEY = 200
MAX_INT = 2**53 - 1


def check(rules):
    """Return a list of problems. An empty list means the ruleset is valid."""
    if not isinstance(rules, dict):
        return ["ruleset: must be an object"]
    errs = []
    if rules.get("ver") != 1 or isinstance(rules.get("ver"), bool):
        errs.append("ver: must be 1")
    flags, groups = rules.get("flags"), rules.get("groups")
    if not isinstance(flags, dict):
        errs.append("flags: must be an object")
    if not isinstance(groups, dict):
        errs.append("groups: must be an object")
    if errs:
        return errs
    for key, flag in flags.items():
        check_flag(key, flag, flags, groups, errs)
    for key, group in groups.items():
        check_group(key, group, flags, errs)
    if not errs:
        check_needs(flags, errs)
    return errs


def is_int(val):
    return isinstance(val, int) and not isinstance(val, bool)


def is_share(val):
    return is_int(val) and 0 <= val <= SCALE


def is_key(val):
    return isinstance(val, str) and 0 < len(val) <= MAX_KEY


def check_flag(key, flag, flags, groups, errs):
    at = f"flags.{key}"
    if not is_key(key):
        errs.append(f"{at}: key must have 1 to {MAX_KEY} characters")
    if not isinstance(flag, dict):
        errs.append(f"{at}: must be an object")
        return
    if not known(flag.get("kind"), KINDS):
        errs.append(f"{at}.kind: must be one of {sorted(KINDS)}")
    if not isinstance(flag.get("salt"), str):
        errs.append(f"{at}.salt: must be a string")
    for name in ("live", "killed"):
        if not isinstance(flag.get(name), bool):
            errs.append(f"{at}.{name}: must be true or false")

    names = check_variants(at, flag, errs)
    check_name(f"{at}.off", flag.get("off"), names, errs)
    if "group" not in flag:
        errs.append(f"{at}.group: must be a group key or null")
    elif flag["group"] is not None and not known(flag["group"], groups):
        errs.append(f"{at}.group: unknown group")
    check_serve(f"{at}.base", flag.get("base"), names, errs)
    check_rules(at, flag.get("rules"), names, errs)
    check_need_list(at, flag.get("needs"), flags, errs)


def known(val, items):
    return isinstance(val, str) and val in items


def check_name(at, val, names, errs):
    if not known(val, names):
        errs.append(f"{at}: unknown variant")


def check_variants(at, flag, errs):
    variants = flag.get("variants")
    if not isinstance(variants, dict) or not variants:
        errs.append(f"{at}.variants: must be a non-empty object")
        return {}
    for name, val in variants.items():
        if not is_key(name):
            errs.append(f"{at}.variants: name must have 1 to {MAX_KEY} characters")
        if flag.get("kind") == "bool" and not isinstance(val, bool):
            errs.append(f"{at}.variants.{name}: must be true or false")
        if not is_json(val):
            errs.append(f"{at}.variants.{name}: not a valid JSON value")
    return variants


def is_json(val):
    """Reject values that JavaScript would read differently: NaN, infinity, huge integers."""
    if isinstance(val, float):
        return math.isfinite(val)
    if is_int(val):
        return abs(val) <= MAX_INT
    if isinstance(val, list):
        return all(is_json(item) for item in val)
    if isinstance(val, dict):
        return all(isinstance(key, str) and is_json(item) for key, item in val.items())
    return val is None or isinstance(val, (str, bool))


def check_serve(at, serve, names, errs):
    if not isinstance(serve, dict):
        errs.append(f"{at}: must be an object")
        return
    if set(serve) == {"variant"}:
        check_name(f"{at}.variant", serve["variant"], names, errs)
        return
    if set(serve) != {"pct", "split"}:
        errs.append(f"{at}: needs either variant, or pct and split")
        return
    if not is_share(serve["pct"]):
        errs.append(f"{at}.pct: must be an integer from 0 to {SCALE}")
    split = serve["split"]
    if not isinstance(split, list) or not split:
        errs.append(f"{at}.split: must be a non-empty list")
        return
    total = 0
    for pos, item in enumerate(split):
        if not isinstance(item, dict) or not is_share(item.get("weight")):
            errs.append(f"{at}.split[{pos}].weight: must be an integer from 0 to {SCALE}")
            return
        check_name(f"{at}.split[{pos}].variant", item.get("variant"), names, errs)
        total += item["weight"]
    if total != SCALE:
        errs.append(f"{at}.split: weights total {total}, not {SCALE}")


def check_rules(at, items, names, errs):
    if not isinstance(items, list):
        errs.append(f"{at}.rules: must be a list")
        return
    ids = set()
    for pos, rule in enumerate(items):
        here = f"{at}.rules[{pos}]"
        if not isinstance(rule, dict):
            errs.append(f"{here}: must be an object")
            continue
        if not is_key(rule.get("id")):
            errs.append(f"{here}.id: must have 1 to {MAX_KEY} characters")
        elif rule["id"] in ids:
            errs.append(f"{here}.id: already used")
        else:
            ids.add(rule["id"])
        check_serve(f"{here}.serve", rule.get("serve"), names, errs)
        conds = rule.get("all")
        if not isinstance(conds, list) or not conds:
            errs.append(f"{here}.all: must be a non-empty list")
            continue
        for num, cond in enumerate(conds):
            check_cond(f"{here}.all[{num}]", cond, errs)


def check_cond(at, cond, errs):
    if not isinstance(cond, dict):
        errs.append(f"{at}: must be an object")
        return
    op, vals = cond.get("op"), cond.get("vals")
    if not is_key(cond.get("attr")):
        errs.append(f"{at}.attr: must have 1 to {MAX_KEY} characters")
    if not known(op, OPS):
        errs.append(f"{at}.op: must be one of {sorted(OPS)}")
        return
    if not isinstance(vals, list) or not vals:
        errs.append(f"{at}.vals: must be a non-empty list")
        return
    if op == "exists":
        good = len(vals) == 1 and isinstance(vals[0], bool)
        need = "one true or false"
    elif op in NUM_OPS:
        good = len(vals) == 1 and is_num(vals[0]) and is_json(vals[0])
        need = "one number"
    elif op in TEXT_OPS:
        good = all(isinstance(val, str) for val in vals)
        need = "text only"
    else:
        good = all(isinstance(val, (str, int, float)) and is_json(val) for val in vals)
        need = "text, numbers, true, or false"
    if not good:
        errs.append(f"{at}.vals: {op} takes {need}")


def check_need_list(at, needs, flags, errs):
    if not isinstance(needs, list):
        errs.append(f"{at}.needs: must be a list")
        return
    for pos, need in enumerate(needs):
        here = f"{at}.needs[{pos}]"
        if not isinstance(need, dict) or not known(need.get("flag"), flags):
            errs.append(f"{here}.flag: unknown flag")
            continue
        want = need.get("in")
        if not isinstance(want, list) or not want:
            errs.append(f"{here}.in: must be a non-empty list")
            continue
        other = flags[need["flag"]]
        names = other.get("variants") if isinstance(other, dict) else None
        for name in want:
            check_name(f"{here}.in", name, names if isinstance(names, dict) else {}, errs)


def check_group(key, group, flags, errs):
    at = f"groups.{key}"
    if not is_key(key):
        errs.append(f"{at}: key must have 1 to {MAX_KEY} characters")
    if not isinstance(group, dict) or not isinstance(group.get("salt"), str):
        errs.append(f"{at}.salt: must be a string")
        return
    slots = group.get("slots")
    if not isinstance(slots, list):
        errs.append(f"{at}.slots: must be a list")
        return
    spans = []
    for pos, slot in enumerate(slots):
        here = f"{at}.slots[{pos}]"
        if not isinstance(slot, dict) or not known(slot.get("flag"), flags):
            errs.append(f"{here}.flag: unknown flag")
            continue
        flag = flags[slot["flag"]]
        if isinstance(flag, dict) and flag.get("group") != key:
            errs.append(f"{here}.flag: that flag does not name this group")
        lo, hi = slot.get("lo"), slot.get("hi")
        if not is_share(lo) or not is_share(hi) or lo >= hi:
            errs.append(f"{here}: needs 0 <= lo < hi <= {SCALE}")
            continue
        spans.append((lo, hi))
    spans.sort()
    for one, two in pairwise(spans):
        if two[0] < one[1]:
            errs.append(f"{at}.slots: {one} and {two} overlap")


def check_needs(flags, errs):
    """Find cycles and chains that are too long, without recursion."""
    left = {key: len({need["flag"] for need in flag["needs"]}) for key, flag in flags.items()}
    users = {key: set() for key in flags}
    for key, flag in flags.items():
        for need in flag["needs"]:
            users[need["flag"]].add(key)
    depth = {key: 1 for key in flags}
    ready = [key for key, cnt in left.items() if cnt == 0]
    done = 0
    while ready:
        key = ready.pop()
        done += 1
        if depth[key] > MAX_DEPTH:
            errs.append(f"flags.{key}.needs: more than {MAX_DEPTH} levels deep")
        for user in users[key]:
            depth[user] = max(depth[user], depth[key] + 1)
            left[user] -= 1
            if left[user] == 0:
                ready.append(user)
    if done < len(flags):
        stuck = sorted(key for key, cnt in left.items() if cnt > 0)
        errs.append(f"needs: dependency cycle involving {', '.join(stuck)}")
