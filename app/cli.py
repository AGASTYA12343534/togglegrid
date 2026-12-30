"""Command line for the evaluation core. Needs no server and no packages.

python -m app.cli check examples/demo.json
python -m app.cli eval examples/demo.json new-checkout --user amara --attr country=IN
python -m app.cli ramp examples/demo.json new-checkout --users 10000
"""

import argparse
import copy
import json
import sys
from pathlib import Path

from app.core.check import check
from app.core.evaluate import evaluate

STEPS = (0, 1, 10, 25, 50, 75, 99, 100)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_attr(text):
    """Read name=value. Numbers, true, false, null, and lists are typed."""
    name, sep, raw = text.partition("=")
    if not sep or not name:
        raise argparse.ArgumentTypeError(f"expected name=value, got {text!r}")
    try:
        return name, json.loads(raw)
    except ValueError:
        return name, raw


def show(step):
    rest = {key: val for key, val in step.items() if key not in ("at", "ok")}
    mark = {True: "pass", False: "stop", None: "pick"}[step.get("ok")]
    if step["at"] == "rule":
        mark = "match" if step["ok"] else "skip"
    info = "  ".join(f"{key}={json.dumps(val, ensure_ascii=False)}" for key, val in rest.items())
    return f"  {step['at']:<8} {mark:<6} {info}".rstrip()


def cmd_eval(rules, args):
    res = evaluate(rules, args.flag, args.user, dict(args.attr))
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        for step in res["trace"]:
            print(show(step))
        print(f"=> {res['variant']}  value={json.dumps(res['value'], ensure_ascii=False)}")
        print(f"   reason={res['reason']}  rule={res['rule']}  error={res['error']}")
    return 1 if res["error"] else 0


def cmd_ramp(rules, args):
    """Raise the base rollout step by step and count who changes."""
    if args.flag not in rules["flags"]:
        print(f"No flag named {args.flag}", file=sys.stderr)
        return 1
    if "split" not in rules["flags"][args.flag]["base"]:
        print(f"{args.flag} has no base rollout to ramp", file=sys.stderr)
        return 1
    rules = copy.deepcopy(rules)
    base = rules["flags"][args.flag]["base"]
    print(f"{args.users} simulated users, no attributes")
    print("  pct      in   added  removed  switched")
    old = {}
    for pct in STEPS:
        base["pct"] = pct * 1000
        now = {}
        for num in range(args.users):
            res = evaluate(rules, args.flag, f"sim-{num}")
            step = next((item for item in res["trace"] if item["at"] == "split"), None)
            if step:
                now[num] = step["variant"]
        moved = sum(1 for num in old if num in now and old[num] != now[num])
        print(
            f"{pct:>4}% {len(now):>7} {len(now.keys() - old.keys()):>7}"
            f" {len(old.keys() - now.keys()):>8} {moved:>9}"
        )
        old = now
    return 0


def build():
    top = argparse.ArgumentParser(prog="python -m app.cli")
    subs = top.add_subparsers(dest="cmd", required=True)
    subs.add_parser("check", help="validate a ruleset").add_argument("rules")
    one = subs.add_parser("eval", help="evaluate a flag and print the route")
    one.add_argument("rules")
    one.add_argument("flag")
    one.add_argument("--user", default="")
    one.add_argument("--attr", action="append", type=parse_attr, default=[])
    one.add_argument("--json", action="store_true")
    two = subs.add_parser("ramp", help="ramp a rollout over simulated users")
    two.add_argument("rules")
    two.add_argument("flag")
    two.add_argument("--users", type=int, default=10_000)
    return top


def main(argv=None):
    # Windows consoles may default to cp1252, which cannot print emoji keys.
    for out in (sys.stdout, sys.stderr):
        if hasattr(out, "reconfigure"):
            out.reconfigure(encoding="utf-8")
    args = build().parse_args(argv)
    try:
        rules = load(args.rules)
    except (OSError, ValueError) as err:
        print(f"Could not read {args.rules}: {err}", file=sys.stderr)
        return 2
    errs = check(rules)
    if errs:
        print("\n".join(errs), file=sys.stderr)
        return 2
    if args.cmd == "eval":
        return cmd_eval(rules, args)
    if args.cmd == "ramp":
        return cmd_ramp(rules, args)
    print(f"OK: {len(rules['flags'])} flags, {len(rules['groups'])} groups")
    return 0


if __name__ == "__main__":
    sys.exit(main())
