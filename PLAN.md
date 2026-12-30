# ToggleGrid build plan

Approved 2026-12-30. `SPEC.md` is the source of truth for behaviour.

Each milestone is lean, runs on its own, and ships as one branch and one PR. Packages are
added only in the milestone that first uses them. Stop for review after each one.

## Owner setup (Windows, PowerShell 5.1)
These are machine-specific and belong in the shell only, never in committed config.

    $env:PIP_CACHE_DIR = 'D:\Projects\.cache\pip'
    $env:npm_config_cache = 'D:\Projects\.cache\npm'
    $env:PLAYWRIGHT_BROWSERS_PATH = 'D:\Projects\.cache\ms-playwright'

Git identity, checked before the first commit:

    gh api user --jq .login     # must print AGASTYA12343534, else stop
    gh api user --jq .id        # must print 169457671, else stop
    git config --local user.name "AGASTYA12343534"
    git config --local user.email "169457671+AGASTYA12343534@users.noreply.github.com"

Confirm the repo name and visibility before `gh repo create`.

### Playwright (milestone 7, not before)
Set `PLAYWRIGHT_BROWSERS_PATH` in the same session as both the install and the test run.
Check it first, because without it Chromium is saved under the user profile on C:.

    if ($env:PLAYWRIGHT_BROWSERS_PATH -ne 'D:\Projects\.cache\ms-playwright') { throw 'Set PLAYWRIGHT_BROWSERS_PATH first' }
    npx playwright install --dry-run chromium    # "Install location" must be on D:
    npx playwright install chromium

## Milestones

### 1. Core: `feat/core`
- Files: `app/core/{murmur,match,evaluate,check}.py`, `app/cli.py`,
  `sdk/src/{murmur,match,evaluate,types,index}.ts`, `vectors/*.json`, `tools/vectors.py`
- Vectors: Unicode and emoji flag and user keys; 0, 1, 99, and 100 percent, with users on
  each side of the line; empty, null, and missing attributes; hashes above 2^31; tail
  bytes above 127; lone surrogates; combining characters
- Tests: every operator, sticky ramps, even spread, variants that stay put, mutex overlap,
  cycles, depth limit, validator errors
- CI: Python and TypeScript tests on Linux and Windows. Later milestones extend it.
- Done when: both languages pass the same vectors, and the CLI traces a flag

### 2. API: `feat/api`
- Orgs, login, opaque sessions, roles, API keys, flags, revisions, audit chain
- Tests: every role on every route; cross-tenant access returns 404; a revoked session
  fails on the next request; UPDATE, DELETE, and TRUNCATE on the audit log fail; 50
  parallel appends give one unbroken chain; migration up and down
- CI: add PostgreSQL, and fail if its tests are skipped
- Done when: a flag can be created, changed, and evaluated over HTTP

### 3. Streaming: `feat/stream`
- Outbox, SSE, memory and Redis bus, SDK client, OpenFeature providers, OFREP, rate limits
- Tests: dropped connection, missed update, restart, slow client, shared bus test suite
- Done when: a small script sees a flag flip without polling

### 4. Control panel: `feat/panel`
- Signal-box design system, route panel, rollout slider, flag editor, command palette
- Tests: components, keyboard use, reduced motion, production build
- Done when: a flag can be created, traced, and ramped in the browser

### 5. Guarded rollouts: `feat/guard`
- Approvals, rollback, revision scrubber, guardrail worker
- Tests: self-approval refused, stale approval refused, rollback on bad metrics, no
  rollback on healthy ones
- Done when: a bad simulated metric rolls a flag back by itself

### 6. Experiments: `feat/exp`
- Ingestion, sample-ratio check, always-valid intervals, experiment view
- Tests: known statistical answers; duplicate and late events; simulated A/A runs with
  repeated peeking; the paper is cited beside the formula
- Done when: the measured false-positive rate is recorded with its script and raw data

### 7. Sandbox: `feat/sandbox`
- Clearly labelled simulated users and traffic, live clients, guided demo
- Tests: Playwright runs flip, ramp, kill, and automatic rollback
- Done when: the demo works from a clean clone

### 8. Benchmarks and docs: `bench/results`
- Benchmark scripts, raw results, README table, threat model
- Tests: README numbers match the results files

## Dependencies
Approved 2026-12-30. Resolved together in a Linux sandbox (Python 3.13, Node 22). Not yet
tested on Windows.

| Milestone | Packages |
|---|---|
| 1 | pytest 9.2.0, pytest-cov 7.1.0, hypothesis 6.179.0, ruff 0.17.8, typescript 6.0.3, vitest 5.1.2 |
| 2 | fastapi 0.170.7, uvicorn 0.58.0, sqlalchemy 2.1.10, alembic 1.20.1, pydantic-settings 2.16.4, argon2-cffi 25.1.0, psycopg[binary] 3.3.11 (`pg` extra), httpx2 2.18.4 |
| 3 | redis 8.2.1 (`redis` extra), @openfeature/core 1.12.0, web-sdk 1.10.0, server-sdk 1.23.0 |
| 4 | react and react-dom 19.3.1, react-router-dom 7.18.8, vite 8.4.6, @vitejs/plugin-react 6.4.0, happy-dom 21.0.4, @testing-library/react 16.3.3, @testing-library/dom 10.4.2, @types/react 19.3.4, @types/react-dom 19.3.0, @fontsource-variable/overpass and overpass-mono 6.0.2 |
| 7 | @playwright/test 1.66.1 |

The core has no runtime packages in either language.

## Risks
| Risk | Response |
|---|---|
| The two evaluators drift apart | Shared vectors plus generated cases, both in CI |
| Audit chain forks under load | Locked head row, plus a unique `(org_id, seq)` |
| Normal approximation fails at low conversion rates | Measured A/A runs, minimum sample |
| Eight milestones is a lot | Each one runs and is merged by itself |
