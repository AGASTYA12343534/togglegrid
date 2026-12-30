import pytest

from app.core.match import test as match


def cond(op, *vals):
    return {"attr": "x", "op": op, "vals": list(vals)}


@pytest.mark.parametrize("val", [10**400, -(10**400)])
def test_huge_integers_act_like_javascript_infinity(val):
    assert match(cond("gt", 0), {"x": val}) is (val > 0)
    assert match(cond("in", 5), {"x": val}) is False


def test_unknown_operator_never_matches():
    assert match(cond("regex", ".*"), {"x": "a"}) is False


@pytest.mark.parametrize("op", ["gt", "in", "exists", "contains", "starts"])
def test_empty_vals_do_not_match(op):
    assert match(cond(op), {"x": 1}) is False


@pytest.mark.parametrize("op", ["contains", "starts", "ends"])
def test_text_operators_ignore_other_types(op):
    assert match(cond(op, 1, True, None), {"x": "1"}) is False
