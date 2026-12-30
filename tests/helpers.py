"""Small builders, so each test states only what matters to it."""

import json
from pathlib import Path

from app.core.murmur import SCALE

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def roll(pct, *split):
    """Percent plus (variant, weight) pairs. The default split is all `on`."""
    pairs = split or (("on", SCALE),)
    return {"pct": pct * 1000, "split": [{"variant": name, "weight": num} for name, num in pairs]}


def flag(**kw):
    out = {
        "kind": "bool",
        "salt": "s1",
        "live": True,
        "killed": False,
        "variants": {"on": True, "off": False},
        "off": "off",
        "needs": [],
        "group": None,
        "rules": [],
        "base": {"variant": "on"},
    }
    return out | kw


def rule(attr, op, *vals, name="r", serve=None):
    cond = {"attr": attr, "op": op, "vals": list(vals)}
    return {"id": name, "all": [cond], "serve": serve or {"variant": "on"}}


def need(name, *variants):
    return {"flag": name, "in": list(variants or ("on",))}


def rules(groups=None, **flags):
    return {"ver": 1, "flags": flags, "groups": groups or {}}
