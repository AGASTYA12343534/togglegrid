# ToggleGrid repo rules

- Read `SPEC.md` first, then the current milestone in `PLAN.md`. One milestone per PR.
- `app/core` and `sdk/src` are the same evaluator in two languages. Change both together.
- `vectors/hash.json` and `vectors/eval.json` are written by hand. Never regenerate their
  expected values to make a test pass.
- After an evaluator change, run `python tools/vectors.py --write` and review the diff.
- The core has no runtime packages. Ask before adding any package.
- Python and JS/TS: short names, small functions. No lambdas in Python.
- No made-up numbers. Unmeasured values stay `TBD (not measured)`.
- No machine paths in committed config.

Checks before a commit:

    python -m pytest -q
    python -m ruff check .
    python -m ruff format --check .
    cd sdk, then: npm test, npm run types, npm run build
