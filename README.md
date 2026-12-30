# ToggleGrid

Self-hosted feature flags, guarded rollouts, and A/B experiments.

**Status: milestone 1 of 8.** The flag evaluator works in Python and TypeScript. There is
no server, database, or web interface yet. See `PLAN.md` for what comes next.

## What works today
- Boolean, multivariate, and JSON flags with targeting rules and prerequisites
- Percentage rollouts that keep each user's answer as the rollout grows
- Mutex groups, so overlapping experiments never share a user
- A trace of every step behind each answer
- A validator that rejects broken rulesets, including dependency cycles

## Try it
Needs Python 3.13. The evaluator itself needs no packages.

    python -m app.cli check examples/demo.json
    python -m app.cli eval examples/demo.json new-checkout --user amara --attr plan=internal
    python -m app.cli ramp examples/demo.json new-checkout

`ramp` raises a rollout from 0 to 100% over simulated users and counts anyone who is
removed or switched. Both should stay at 0.

## Tests
Windows PowerShell:

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install --group dev
    .\.venv\Scripts\python.exe -m pytest -q
    cd sdk
    npm ci
    npm test
    npm run build

Linux and macOS: use `.venv/bin/python` instead.

## One evaluator, two languages
The server decides in Python. The SDK and the control panel decide in TypeScript, so a
rollout slider can respond without a network call. They must never disagree, so both run
the same files:

| File | Contents | Source of the expected values |
|---|---|---|
| `vectors/hash.json` | MurmurHash3 values | published test values |
| `vectors/eval.json` | rules, limits, types, encodings | written by hand from `SPEC.md` |
| `vectors/bucket.json` | emoji, combining marks, surrogates, sign bit | computed in Python |
| `vectors/fuzz.json` | random rulesets with full traces | computed in Python |

The first two show that the answers are right. The last two show that both languages agree.

## Limits
- Rulesets must pass the validator first. The evaluators trust their input.
- Unicode keys are not normalised, so `é` typed two different ways is two users.
- Changing a flag's salt or variant weights can move users. Changing its percentage cannot
  switch their variant.
- MurmurHash3 is not a security control.
- Speed: TBD (not measured).
