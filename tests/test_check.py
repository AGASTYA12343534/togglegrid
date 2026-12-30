import copy

import pytest
from helpers import flag, load, need, roll, rule, rules

from app.core.check import check
from app.core.evaluate import MAX_DEPTH

GROUP = {"g": {"salt": "g", "slots": [{"flag": "f", "lo": 0, "hi": 100}]}}


def slot(name, low, high):
    return {"flag": name, "lo": low, "hi": high}


def test_good_rulesets():
    assert check(load("examples/demo.json")) == []
    assert check(rules()) == []
    assert check(rules(GROUP, f=flag(group="g"))) == []


@pytest.mark.parametrize(
    "data", [None, [], "x", {}, {"ver": 2, "flags": {}, "groups": {}}, rules() | {"ver": True}]
)
def test_bad_top_level(data):
    assert check(data)


BAD_FLAGS = {
    "not an object": 5,
    "kind": flag(kind="text"),
    "salt": flag(salt=1),
    "live as number": flag(live=1),
    "killed missing": {key: val for key, val in flag().items() if key != "killed"},
    "group missing": {key: val for key, val in flag().items() if key != "group"},
    "group unknown": flag(group="nope"),
    "group is a list": flag(group=[]),
    "off unknown": flag(off="nope"),
    "off is a list": flag(off=[]),
    "no variants": flag(variants={}),
    "bool flag with text": flag(variants={"on": "yes", "off": False}),
    "empty variant name": flag(variants={"": True, "off": False}),
    "nan": flag(kind="json", variants={"on": [float("nan")], "off": 0}),
    "integer beyond 2^53": flag(kind="json", variants={"on": {"n": 2**53}, "off": 0}),
    "base missing": flag(base=None),
    "base unknown variant": flag(base={"variant": "nope"}),
    "base mixes both forms": flag(base=roll(1) | {"variant": "on"}),
    "pct above 100": flag(base=roll(101)),
    "pct below 0": flag(base=roll(-1)),
    "pct is a float": flag(base=roll(1) | {"pct": 0.5}),
    "pct is true": flag(base=roll(1) | {"pct": True}),
    "split empty": flag(base={"pct": 1, "split": []}),
    "split item not an object": flag(base={"pct": 1, "split": [1]}),
    "split total": flag(base=roll(1, ("on", 99_999))),
    "split variant": flag(base=roll(1, ("nope", 100_000))),
    "rules not a list": flag(rules={}),
    "rule not an object": flag(rules=[1]),
    "rule without id": flag(rules=[rule("x", "in", 1, name="")]),
    "rule id twice": flag(rules=[rule("x", "in", 1), rule("x", "in", 2)]),
    "rule without conditions": flag(rules=[rule("x", "in", 1) | {"all": []}]),
    "condition not an object": flag(rules=[rule("x", "in", 1) | {"all": [1]}]),
    "empty attribute": flag(rules=[rule("", "in", 1)]),
    "unknown operator": flag(rules=[rule("x", "regex", "a")]),
    "operator is a list": flag(rules=[rule("x", [], "a")]),
    "no vals": flag(rules=[rule("x", "in")]),
    "list in vals": flag(rules=[rule("x", "in", [1])]),
    "gt with text": flag(rules=[rule("x", "gt", "5")]),
    "gt with two": flag(rules=[rule("x", "gt", 1, 2)]),
    "starts with number": flag(rules=[rule("x", "starts", 1)]),
    "exists with number": flag(rules=[rule("x", "exists", 1)]),
    "needs not a list": flag(needs=None),
    "need unknown flag": flag(needs=[need("nope")]),
    "need unknown variant": flag(needs=[need("other", "nope")]),
    "need empty": flag(needs=[{"flag": "other", "in": []}]),
    "need itself": flag(needs=[need("f")]),
}


@pytest.mark.parametrize("name", BAD_FLAGS)
def test_bad_flags(name):
    assert check(rules(f=BAD_FLAGS[name], other=flag()))


@pytest.mark.parametrize(
    "group",
    [
        5,
        {"salt": 1, "slots": []},
        {"salt": "g", "slots": None},
        {"salt": "g", "slots": [5]},
        {"salt": "g", "slots": [slot("nope", 0, 1)]},
        {"salt": "g", "slots": [slot("other", 0, 1)]},
        {"salt": "g", "slots": [slot("f", 5, 5)]},
        {"salt": "g", "slots": [slot("f", 0, 100_001)]},
        {"salt": "g", "slots": [slot("f", 0, 10), slot("f", 9, 20)]},
    ],
)
def test_bad_groups(group):
    assert check(rules({"g": group}, f=flag(group="g"), other=flag()))


def test_key_length():
    assert check(rules(**{"é" * 200: flag()})) == []
    assert check(rules(**{"é" * 201: flag()}))
    assert check(rules(**{"": flag()}))
    assert check(rules({"": {"salt": "g", "slots": []}}))


def test_cycle_names_the_flags():
    data = rules(a=flag(needs=[need("b")]), b=flag(needs=[need("a")]), c=flag())
    assert check(data) == ["needs: dependency cycle involving a, b"]


def test_depth_limit():
    flags = {f"f{num}": flag(needs=[need(f"f{num + 1}")]) for num in range(MAX_DEPTH - 1)}
    flags[f"f{MAX_DEPTH - 1}"] = flag()
    assert check(rules(**flags)) == []
    flags["top"] = flag(needs=[need("f0")])
    assert len(check(rules(**flags))) == 1


def test_check_does_not_change_its_input():
    data = load("examples/demo.json")
    old = copy.deepcopy(data)
    check(data)
    assert data == old


def junk(val):
    """Yield copies of a ruleset with one node at a time replaced by a wrong type."""
    if isinstance(val, dict):
        items = list(val.items())
    elif isinstance(val, list):
        items = list(enumerate(val))
    else:
        return
    for key, item in items:
        for bad in (None, 5, "x", [], {}, [[]], True):
            out = copy.copy(val)
            out[key] = bad
            yield out
        for inner in junk(item):
            out = copy.copy(val)
            out[key] = inner
            yield out


def test_wrong_types_never_crash_the_validator():
    data = rules(GROUP, f=flag(group="g", rules=[rule("x", "gt", 1)], base=roll(5)), p=flag())
    data["flags"]["f"]["needs"] = [need("p")]
    cnt = 0
    for bad in junk(data):
        assert isinstance(check(bad), list)
        cnt += 1
    assert cnt > 200
