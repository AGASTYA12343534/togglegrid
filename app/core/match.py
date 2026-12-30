"""Targeting conditions. Must stay identical to sdk/src/match.ts."""

from app.core.murmur import clean

OPS = {"in", "not_in", "contains", "starts", "ends", "gt", "gte", "lt", "lte", "exists"}
NUM_OPS = {"gt", "gte", "lt", "lte"}
TEXT_OPS = {"starts", "ends"}


def is_num(val):
    """Python treats True as 1. JSON and JavaScript do not."""
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def to_float(num):
    """Compare numbers as doubles, because that is all JavaScript has."""
    try:
        return float(num)
    except OverflowError:
        return float("inf") if num > 0 else float("-inf")


def same(one, two):
    if isinstance(one, str) and isinstance(two, str):
        return clean(one) == clean(two)
    if isinstance(one, bool) and isinstance(two, bool):
        return one == two
    if is_num(one) and is_num(two):
        return to_float(one) == to_float(two)
    return False


def in_list(val, vals):
    return any(same(val, item) for item in vals)


def has_any(val, vals):
    if isinstance(val, list):
        return any(in_list(item, vals) for item in val)
    if isinstance(val, str):
        text = clean(val)
        return any(isinstance(item, str) and clean(item) in text for item in vals)
    return False


def edge(op, val, vals):
    if not isinstance(val, str):
        return False
    text = clean(val)
    for item in vals:
        if not isinstance(item, str):
            continue
        part = clean(item)
        if text.startswith(part) if op == "starts" else text.endswith(part):
            return True
    return False


def compare(op, val, vals):
    if not vals or not is_num(val) or not is_num(vals[0]):
        return False
    one, two = to_float(val), to_float(vals[0])
    if op == "gt":
        return one > two
    if op == "gte":
        return one >= two
    if op == "lt":
        return one < two
    return one <= two


def test(cond, attrs):
    """Return True when the user's attributes satisfy one condition."""
    op, vals = cond["op"], cond["vals"]
    val = attrs.get(cond["attr"])
    if op == "exists":
        return bool(vals) and vals[0] is (val is not None)
    if val is None:
        return False
    if op == "in":
        return in_list(val, vals)
    if op == "not_in":
        return not in_list(val, vals)
    if op == "contains":
        return has_any(val, vals)
    if op in TEXT_OPS:
        return edge(op, val, vals)
    if op in NUM_OPS:
        return compare(op, val, vals)
    return False
