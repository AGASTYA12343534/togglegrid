from helpers import load
from hypothesis import given
from hypothesis import strategies as st

from app.core.murmur import SCALE, bucket, clean, join

ANY_TEXT = st.text(st.characters())  # includes lone surrogates


@given(st.lists(ANY_TEXT, max_size=4))
def test_bucket_is_in_range_and_repeatable(parts):
    num = bucket(*parts)
    assert 0 <= num < SCALE
    assert num == bucket(*parts)


@given(st.lists(st.text(), max_size=4), st.lists(st.text(), max_size=4))
def test_join_never_collides(one, two):
    assert (join(one) == join(two)) == (one == two)


def test_clean():
    assert clean("plain 🚀") == "plain 🚀"
    assert clean("\ud83d") == "\ufffd"
    assert clean("\ud83d\ude80") == "🚀"  # two halves held apart join up
    assert clean("\ude80\ud83d") == "\ufffd\ufffd"
    assert clean("\ud83d\ud83d\ude80") == "\ufffd🚀"


def test_buckets_spread_evenly():
    """Chi-square over 100 bins. The limit is the 99.99% point for 99 degrees of freedom."""
    users, bins = 100_000, [0] * 100
    for num in range(users):
        bins[bucket("rollout", "f", "s", f"user-{num}") // 1000] += 1
    want = users / 100
    assert sum((cnt - want) ** 2 / want for cnt in bins) < 161.3


def test_flags_and_salts_are_independent():
    """Users picked by one flag must not be the same users picked by another."""
    users = 20_000
    pairs = [(("f", "s"), ("g", "s")), (("f", "s"), ("f", "t"))]
    for one, two in pairs:
        both = 0
        for num in range(users):
            key = f"user-{num}"
            low = bucket("rollout", *one, key) < SCALE // 2
            both += low and bucket("rollout", *two, key) < SCALE // 2
        assert abs(both / users - 0.25) < 0.02


def test_emoji_keys_hit_all_four_tail_lengths():
    cases = load("vectors/bucket.json")["cases"]
    assert {len(join(case["parts"])) % 4 for case in cases} == {0, 1, 2, 3}
