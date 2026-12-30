from helpers import flag, need, roll, rule, rules
from hypothesis import given
from hypothesis import strategies as st

from app.core.check import check
from app.core.evaluate import MAX_DEPTH, evaluate

KEYS = [f"user-{num}" for num in range(3000)]
SPLIT = (("off", 0), ("a", 50_000), ("b", 50_000))
NAMES = {"off": 0, "a": 1, "b": 2}


def served(data, name, keys=KEYS):
    out = {}
    for key in keys:
        res = evaluate(data, name, key)
        if res["variant"] != "off":
            out[key] = res["variant"]
    return out


def test_ramp_up_never_moves_anyone():
    old = {}
    for pct in range(0, 101, 5):
        data = rules(f=flag(kind="multi", variants=NAMES, base=roll(pct, *SPLIT)))
        now = served(data, "f")
        assert old.items() <= now.items(), f"someone moved at {pct}%"
        old = now
    assert len(old) == len(KEYS)


def test_ramp_down_and_up_restores_the_same_users():
    high = rules(f=flag(base=roll(60)))
    low = rules(f=flag(base=roll(20)))
    first = served(high, "f")
    assert served(low, "f").keys() < first.keys()
    assert served(high, "f") == first


def test_new_salt_reshuffles():
    one = served(rules(f=flag(base=roll(50))), "f")
    two = served(rules(f=flag(base=roll(50), salt="s2")), "f")
    assert one.keys() != two.keys()


@given(st.text(), st.integers(1, 99_999))
def test_mutex_group_never_overlaps(key, cut):
    slots = [{"flag": "a", "lo": 0, "hi": cut}, {"flag": "b", "lo": cut, "hi": 100_000}]
    data = rules({"g": {"salt": "g", "slots": slots}}, a=flag(group="g"), b=flag(group="g"))
    assert check(data) == []
    got = [evaluate(data, name, key)["variant"] for name in ("a", "b")]
    assert sorted(got) == (["off", "on"] if key else ["off", "off"])


def test_flag_may_own_two_slots():
    slots = [{"flag": "a", "lo": 0, "hi": 10}, {"flag": "a", "lo": 10, "hi": 100_000}]
    data = rules({"g": {"salt": "g", "slots": slots}}, a=flag(group="g"))
    assert len(served(data, "a")) == len(KEYS)


def test_trace_records_each_step_in_order():
    data = rules(
        {"g": {"salt": "g", "slots": [{"flag": "f", "lo": 0, "hi": 100_000}]}},
        p=flag(),
        f=flag(needs=[need("p")], group="g", rules=[rule("x", "in", 1)], base=roll(100)),
    )
    trace = evaluate(data, "f", "u")["trace"]
    assert [step["at"] for step in trace] == [
        "kill",
        "live",
        "prereq",
        "mutex",
        "rule",
        "rollout",
        "split",
    ]
    assert trace[4] == {"at": "rule", "id": "r", "miss": 0, "ok": False}


def chain(size):
    flags = {}
    for num in range(size):
        needs = [need(f"f{num + 1}")] if num < size - 1 else []
        flags[f"f{num}"] = flag(needs=needs)
    return rules(**flags)


def test_depth_limit():
    assert evaluate(chain(MAX_DEPTH), "f0", "u")["variant"] == "on"
    assert evaluate(chain(MAX_DEPTH + 1), "f0", "u")["variant"] == "off"
    assert evaluate(chain(5000), "f0", "u")["variant"] == "off"


def test_shared_prerequisites_are_not_recomputed():
    """Two needs per level is 2^40 paths without the `seen` cache."""
    flags = {}
    for num in range(40):
        needs = [need(f"a{num + 1}"), need(f"b{num + 1}")] if num < 39 else []
        flags[f"a{num}"] = flag(needs=needs)
        flags[f"b{num}"] = flag(needs=needs)
    assert evaluate(rules(**flags), "a0", "u")["variant"] == "on"


def test_defaults():
    data = rules(f=flag(), g=flag(base=roll(100)))
    assert evaluate(data, "f")["variant"] == "on"
    assert evaluate(data, "g", None, None)["error"] == "TARGETING_KEY_MISSING"
