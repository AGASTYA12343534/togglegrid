# ToggleGrid

Self-hosted, multi-tenant feature flags, guarded rollouts, and A/B experiments.

Status: milestone 1 (evaluation core) only. Every number below is a target or a
placeholder, not a result. This is a portfolio project. It has not had a professional
security audit.

## Architecture

    React control panel --+
    Apps via SDK ---------+--> FastAPI -> services -> repo -> SQLite / PostgreSQL
    Sandbox clients ------+       |          |
                                  |          +-> outbox -> bus: memory / Redis
                                  +--< SSE stream <-----------+
    Workers: outbox, event ingestion, guardrail checks

- The evaluator is a pure function: ruleset + flag + user in, result + trace out.
- There are two evaluators: Python on the server, TypeScript in the SDK and UI. Both must
  pass the same files in `vectors/`.
- App code depends on small interfaces (`repo`, `bus`, `limits`), never on one backend.

### Config
| Variable | Default | Deploy |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./togglegrid.db` | managed PostgreSQL |
| `REDIS_URL` | unset, uses the memory bus and limits | managed Redis |
| `COOKIE_SECURE` | `false` | `true`, startup fails otherwise |
| `CORS_ORIGINS` | `http://localhost:5173` | panel URL |

The memory bus works for one process only. Refuse to start with several workers and no
Redis.

## Evaluation (milestone 1)

### Ruleset
    { "ver": 1, "flags": { "<key>": Flag }, "groups": { "<key>": Group } }

    Flag   { kind, salt, live, killed, variants, off, needs, group, rules, base }
    Rule   { id, all: [ { attr, op, vals } ], serve }
    Serve  { "variant": "on" }
           { "pct": 25000, "split": [ { "variant": "on", "weight": 100000 } ] }
    Group  { salt, slots: [ { flag, lo, hi } ] }

- `kind` is `bool`, `multi`, or `json`. `variants` maps a variant name to its value.
- Shares are integers from 0 to 100000 (100000 = 100%), so no float rounding is involved.
- `needs` is a list of `{ flag, in: [variant names] }`. `group` is a group key or null.

### Order
| Step | Stops when | Reason |
|---|---|---|
| 1. Kill switch | `killed` is true | `KILLED` |
| 2. Live | `live` is false | `OFF` |
| 3. Prerequisites | a needed flag is missing, failed, or served another variant | `PREREQ` |
| 4. Mutex group | the user's bucket is outside this flag's slot | `MUTEX` |
| 5. Rules, in order | every condition in a rule matches | `RULE` |
| 6. Base | always | `ROLLOUT` or `DEFAULT` |

Steps 1 to 4 serve the `off` variant. A user outside a rollout also gets `off`, and does
not fall through to the next rule. Every step is recorded in `trace`.

Errors: `FLAG_NOT_FOUND`, `TARGETING_KEY_MISSING`, `CYCLE`, `TOO_DEEP`. A prerequisite that
ends in an error never counts as met.

### Buckets
    text   = for each part: "<UTF-8 byte length>:<part>"
    bucket = murmur3_x86_32(utf8(text), seed 0) * 100000 >> 32      (0 to 99999)

| Bucket | Parts |
|---|---|
| In the rollout? | `rollout`, flag key, flag salt, user key |
| Which variant? | `variant`, flag key, flag salt, user key |
| Which mutex slot? | `mutex`, group key, group salt, user key |

- A user is in when `bucket < pct`. Raising `pct` only adds users.
- The variant uses its own bucket, so ramping never moves a user between variants.
  Changing the weights or the salt can.
- The length prefix stops `("ab", "c")` and `("a", "bc")` from sharing a bucket.
- Hashes are unsigned 32-bit. JavaScript must use `>>> 0` before scaling.
- MurmurHash3 is not a security control. A user can work out their own bucket.

### Text and types
- Keys are compared and hashed as given: case-sensitive, no trimming, and no Unicode
  normalisation. `é` as one code point and as two are different users.
- A lone UTF-16 surrogate becomes U+FFFD in both languages before hashing or comparing.
- An empty or missing user key is an error only when a bucket is needed. Fixed rules work.
- `true` is not `1`, and `"1"` is not `1`. `1` equals `1.0`. Numbers compare as doubles.
- A missing or null attribute fails every operator except `exists` with `false`. This
  includes `not_in`.

| Operator | Matches when |
|---|---|
| `in`, `not_in` | the value equals any / none of `vals` |
| `contains` | a string contains, or a list includes, any of `vals` |
| `starts`, `ends` | a string starts / ends with any of `vals` |
| `gt`, `gte`, `lt`, `lte` | a number compares with `vals[0]` |
| `exists` | presence equals `vals[0]` (true or false) |

### Validation
Writes are checked before they are stored: known variants, weights that total 100000,
integer shares, unique rule ids, known flags and groups, no overlapping slots, no
dependency cycles, and at most 50 levels of dependencies.

## Auth (milestone 2)
**Decision: opaque session tokens stored as hashes. No JWTs, and no custom signing.**
- A session token is 32 random bytes from `secrets.token_urlsafe`. It has no meaning by
  itself. The database stores only its SHA-256 hash.
- A fast hash is right here because the token is random and long. Passwords use Argon2id.
- It is sent in an `HttpOnly`, `SameSite=Strict` cookie, with idle and absolute expiry.
- Every request looks up the session, so revoking it takes effect on the next request.
- API keys work the same way: random value, shown once, hash stored, with a readable
  prefix (`tg_srv_`, `tg_cli_`) that names the type.
- If signed tokens are ever needed, use PyJWT with a fixed algorithm list. That is a new
  dependency and needs approval.

## Tenancy and roles (milestone 2)
- `org -> project -> environment`. Every tenant row carries `org_id`, and every repo call
  needs an org scope. Another org's data returns 404.
- Roles: `viewer`, `editor`, `approver`, `admin`. An environment can require a stricter
  role.
- Client keys receive evaluated values only. Server keys receive the ruleset.

## Audit log (milestone 2)
Append-only, with one hash chain per org.

    hash = sha256(prev_hash + canonical_json(row))      first prev_hash = 64 zeros

- `seq` is unique per org, so a fork fails at the database even if locking has a bug.
- The change, its revision, its audit row, and its outbox row commit in one transaction.
- Rollback writes a new revision. It never edits or removes an old one.

**Immutability.** The Alembic migration branches on `op.get_bind().dialect.name`:

| | SQLite | PostgreSQL |
|---|---|---|
| UPDATE, DELETE | two `BEFORE` triggers with `SELECT RAISE(ABORT, ...)` | one PL/pgSQL function that raises, used by a `BEFORE UPDATE OR DELETE ... FOR EACH ROW` trigger |
| TRUNCATE | not a SQLite statement | a separate `BEFORE TRUNCATE ... FOR EACH STATEMENT` trigger |
| Downgrade | drop the triggers | drop the triggers, then the function |

Any other dialect fails the migration.

**Serialised appends.** Reading the last hash and then inserting is a race, so:
- PostgreSQL: `audit_heads` holds one row per org with the latest `seq` and `hash`. An
  append runs `SELECT ... FOR UPDATE` on that row, inserts, then updates the head, all in
  the same transaction. Orgs do not block each other. The head row is created with the org.
- SQLite: the write transaction starts with `BEGIN IMMEDIATE`, which allows one writer.

**Limits.** A database owner can drop the triggers. The chain then exposes an edited or
missing row, but not a full rewrite or a trimmed tail, unless the head hash was saved
elsewhere. `GET /audit/head` exists so it can be.

## Streaming (milestone 3)
- SSE, read with `fetch` so the key goes in a header and never in the URL.
- Each environment has a rising version. Clients resume with `Last-Event-ID`, and get a
  full snapshot if there is a gap. Heartbeats carry the version, so a lost message shows.
- Propagation delay = commit to client acknowledgement, on one server clock. It includes
  the return trip, so it slightly overstates the delay.
- OpenFeature: web and Node providers, plus the OFREP HTTP endpoints.
- Rate limits per key and per IP. Return 429 with `Retry-After`.

## Approvals and guarded rollouts (milestone 5)
- Production changes need an approver who is not the author. An approval is tied to one
  base revision and goes stale if the flag changes.
- Kill switches and automatic rollbacks skip approval and are audited. Ramping back up
  needs approval.
- A guardrail compares treatment with control using the sequential test below, because it
  checks many times.

## Experiments (milestone 6)
- First exposure per user counts. Event ids make retries safe. A conversion counts only
  after that user's exposure.
- Sample-ratio mismatch: chi-square test on assignment counts, flagged at p < 0.001.

### Sequential method
Always-valid confidence interval from the normal-mixture sequential probability ratio
test (mSPRT):

> R. Johari, P. Koomen, L. Pekelis, D. Walsh. "Always Valid Inference: Continuous
> Monitoring of A/B Tests." Operations Research 70(3), 1806-1821, 2022. arXiv:1512.04922.

For the difference in conversion rate `d`, its estimated variance `V`, and a mixing
variance `t2` fixed before the experiment starts:

    interval = d +/- sqrt( V * (V + t2) / t2 * ( ln((V + t2) / V) - 2 * ln(alpha) ) )

    V = pA(1 - pA)/nA + pB(1 - pB)/nB

- The code comment beside this formula must cite the paper and state the assumptions: the
  normal approximation, a plug-in variance, and a minimum sample per arm.
- The guarantee is approximate for conversion data, so it is checked and not assumed.
- **Required check:** simulated A/A runs, peeking after every batch and stopping at the
  first "significant" result. Record how often that happens for this method and, as a
  contrast, for a fixed-horizon z-test. Repeat at low and mid base rates and with uneven
  splits. Label the results as simulated.
- Pass rule: the upper end of the 95% interval on the measured false-positive rate is at
  or below `alpha`, or the README states the real figure and the base rates it fails at.

## Metrics to record
| Metric | How | Target | Result |
|---|---|---|---|
| Evaluation time p50 / p95, Python and TypeScript | one flag, 5 rules, warm | p95 under 100 us | TBD (not measured) |
| Propagation delay p50 / p95 | commit to acknowledgement, localhost | p95 under 100 ms | TBD (not measured) |
| Sequential false-positive rate | simulated A/A with peeking | at or below 5% | TBD (not measured) |
| Test coverage | `pytest --cov=app` | 90%+ | TBD (not measured) |

Each results file stores date, git SHA, machine, OS, runtime version, backend, and raw
samples.

## Out of scope for the MVP
Docker, SSO, email, billing, multi-region, native mobile SDKs, semver targeting.
