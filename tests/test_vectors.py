"""The shared files that both languages must pass. See sdk/test/vectors.test.ts."""

import json

import pytest
from helpers import ROOT, load

from app.core.evaluate import evaluate
from app.core.murmur import SCALE, bucket, join, murmur32
from tools.vectors import build

HASH = load("vectors/hash.json")["cases"]
BUCKET = load("vectors/bucket.json")["cases"]
EVAL = load("vectors/eval.json")


def name_of(case):
    return ascii(case["name"])


def text(val):
    """Compare as JSON, because Python says True == 1."""
    return json.dumps(val, sort_keys=True)


@pytest.mark.parametrize("case", HASH, ids=name_of)
def test_published_hashes(case):
    assert murmur32(bytes.fromhex(case["hex"]), case["seed"]) == case["want"]


@pytest.mark.parametrize("case", BUCKET, ids=name_of)
def test_buckets(case):
    assert murmur32(join(case["parts"])) == case["hash"]
    assert bucket(*case["parts"]) == case["bucket"]
    assert 0 <= case["bucket"] < SCALE


@pytest.mark.parametrize("case", EVAL["cases"], ids=name_of)
def test_eval(case):
    res = evaluate(EVAL["rulesets"][case["rules"]], case["flag"], case["key"], case["attrs"])
    assert text({key: res[key] for key in case["want"]}) == text(case["want"])


def test_vectors_cover_the_sign_bit():
    hashes = [case["hash"] for case in BUCKET]
    assert any(num < 2**31 for num in hashes)
    assert any(num >= 2**31 for num in hashes)


@pytest.mark.parametrize("name", ["bucket.json", "fuzz.json"])
def test_generated_files_are_current(name):
    have = (ROOT / "vectors" / name).read_text(encoding="utf-8")
    assert have == build()[name], "run: python tools/vectors.py --write"
