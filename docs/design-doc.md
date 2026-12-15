# League Ledger: Design Doc

Oct 14, 2026 · @Chimo

## Overview

A FastAPI service that syncs an ESPN fantasy football league into Postgres and serves its history through SQL. You give it a league ID (plus `espn_s2` and `SWID` for a private league), it pulls every season, and the read endpoints return standings, champions, records, head-to-head, and bench points.

The goal is a small real service with real users (my league): professional engineering practices, a live deployment, and one grounded AI feature: a league analyst you can ask questions in plain English ("who's the unluckiest team?"), answered by an LLM that calls our tested SQL queries as tools.

The point of that feature is not that it answers questions, it is that the answers are
checkable. The model cannot write SQL, every number it reports has to appear in a tool
result, and a fixed eval set scores how often it gets things right. Wiring an LLM to a
database is easy; proving it is not making numbers up is the part worth building.

Out of scope: a frontend, user accounts, writing to ESPN, other sports, an ORM or migration framework, Redis, vector databases, embeddings/RAG, agent frameworks, multi-agent setups, chat history storage, microservices, Kubernetes.

## Status

Dec 5, 2026 — **M2 (League in Postgres) reached.** `sync_league` loads league 2127: 2019–2026 loaded (80 teams, 660 matchups), 2016–2017 not found, 2018 private. Syncing twice changes nothing. Step 5 in progress: `GET /health` checks the database; `POST /sync` works for public leagues (private leagues deferred to the end of step 5). Standings and matchups endpoints done; queries tested against real Postgres. Next: champions.

Timeline: phases 1 and 2 by summer 2027, phase 3 live for the 2027 NFL season.

## Tech stack

| Tool | Used for |
| --- | --- |
| `fastapi[standard]` | The API (includes uvicorn and httpx) |
| `psycopg` | Running SQL against Postgres |
| PostgreSQL in Docker | The database |
| `pytest`, `ruff` | Tests, linting |
| `uv` | Dependencies, venv, loading `.env` |
| `logging` (stdlib) | Logs; no `print` in `src/` |
| GitHub Actions | CI: ruff and pytest on every push, Postgres as a service container |
| Render or Fly.io | Hosting the API |
| Neon (free tier) | Managed Postgres in production |
| Gemini API (free tier) | The `/ask` assistant: the model picks query functions, our code runs them |
| Make.com (optional) | Recap delivery to the league chat, only if time allows |

## Architecture

`main.py` handles HTTP, `services/` runs the sync, `espn/` talks to ESPN, `load.py` writes rows to Postgres, and `queries/` holds the read SQL. Endpoints move into `routers/` once there are enough of them to be worth splitting.

&#91;embedded content: request flow · 4 layers, 1 database\]

```
league-ledger/
  .github/workflows/ci.yml
  pyproject.toml
  docker-compose.yml
  .env.example
  sql/schema.sql
  src/league_ledger/
    main.py
    config.py
    db.py
    load.py
    schemas.py
    espn/        client.py, parse.py
    services/    sync.py, assistant.py
    queries/
    routers/
  tests/
    fixtures/
    evals/       questions with known answers, run on demand
```

## Data model

Everything is keyed by `league_id` and `season`. Loads are upserts, so re-syncing is safe.

| Table | One row per | Key columns |
| --- | --- | --- |
| `raw_payloads` | ESPN response | league\_id, season, view, fetched\_at, payload (JSONB) |
| `leagues` | League | league\_id (PK), name, first\_season, last\_synced\_at |
| `members` | ESPN user in a league | league\_id, member\_id, display\_name |
| `teams` | Team per season | league\_id, season, team\_id, member\_id, name, wins, losses, ties, points\_for, points\_against, final\_rank |
| `matchups` | Game | league\_id, season, week, home\_team\_id, away\_team\_id, home\_score, away\_score, playoff\_tier, is\_complete |
| `roster_slots` | Player per team per week | league\_id, season, week, team\_id, player\_id, player\_name, position, lineup\_slot, points |

`raw_payloads` keeps ESPN's JSON so the parser can be rerun without refetching.

`is_complete` is false when ESPN marks a game `winner: "UNDECIDED"` or the score is 0–0
(ESPN marks some unplayed placeholder games as decided). Without this flag every
lowest-score and closest-game query is wrong.

## API endpoints

| Method | Path | Returns |
| --- | --- | --- |
| GET | `/health` | Service and database status |
| POST | `/leagues/{league_id}/sync` | Pulls all seasons from ESPN and loads them; cookies in `X-ESPN-S2` and `X-ESPN-SWID` headers |
| GET | `/leagues/{league_id}` | League name, seasons available, last sync time |
| GET | `/leagues/{league_id}/seasons/{season}/standings` | Final standings for a season |
| GET | `/leagues/{league_id}/seasons/{season}/matchups` | Games, filterable by `?week=` |
| GET | `/leagues/{league_id}/champions` | Champion and last place per season |
| GET | `/leagues/{league_id}/records` | All-time highs and lows (top score, biggest blowout) |
| GET | `/leagues/{league_id}/head-to-head` | Record between two members, `?a=&b=` |
| GET | `/leagues/{league_id}/seasons/{season}/bench-points` | Points left on the bench per team |
| POST | `/leagues/{league_id}/ask` | Answer to a plain-English question, plus the tools called and the data they returned |

## Security

ESPN cookies come in as request headers on `POST /sync`, or from environment variables for the scheduled sync of my league. They are passed to ESPN and never stored or logged. Secrets (`DATABASE_URL`, cookies, LLM API key) live in `.env` locally, which is gitignored, and in the host's environment settings in production.

`/ask` costs money per request, so it caps tool calls per question and output tokens. The LLM never writes SQL; it can only call our query functions.

## Decisions

| Decision | Choice | Why |
| --- | --- | --- |
| Database | Postgres in Docker | Free, and closer to production than SQLite |
| Data access | Raw SQL with psycopg | The SQL is the point of the project |
| Migrations | None yet, one `schema.sql` | Dev data can just be re-synced |
| ESPN access | httpx, not `espn_api` | Parsing the JSON is the real work |
| Ties | Stored | Rare with decimal scoring, but whole-number leagues have them and wins + losses should always equal games played |
| Sync | On demand, plus one trigger a scheduler can call | History doesn't need a scheduler; answers about a live season need fresh data |
| Config | Environment variables (python-dotenv, or pydantic-settings if typed config is worth it) | Standard, works the same locally and in production |
| Hosting | Render or Fly.io, Postgres on Neon | Free tiers, real deployment |
| AI | Gemini (free tier) with tool calling over our query functions | Grounded: every number comes from a tested query, and the answer's numbers are checked against the tool results |
| No free-form SQL | The model can't write queries | No injection risk, and every answer is reproducible. If ever added: read-only role and a row limit |
| Evals | Fixed questions with known answers, scored on demand | Query tests run in CI; LLM evals cost money and vary, so they run separately and report a score |
| Delivery (optional) | Make.com posts recaps to the chat | Only if time allows; built on the same tools |

## AI assistant

`POST /leagues/{league_id}/ask` takes a question like "who has the most wins all time?" and returns an answer from our data.

**How it works:**
1. The question goes to one LLM, along with a list of tools. Each tool is one of our query functions, with its name, description and parameters.
2. The model picks a tool and its arguments. Our code runs the query and sends back the rows.
3. The model may call more tools (capped at 5 per question), then writes an answer using only the returned data.
4. Before responding, the numbers in the answer are checked against the tool results. If one doesn't match, the answer is rejected rather than shown.
5. The response includes the answer plus which tools were called and with what arguments.

**Provider: Gemini API, free tier.** The model only picks tools and phrases answers from their results, so a free model is enough. Free-tier limits are rate caps, and prompts may be used by Google, which is fine for public league data. The LLM call lives only in `services/assistant.py`, so the provider can be swapped if the eval score is poor.

**Tools are just query functions.** Every step 5 query is written as a clean, tested function with typed inputs and a list-of-dicts output, so it can become a tool with no changes. The LLM layer adds only the tool descriptions and the call loop.

**Insight queries** add fun stats as ordinary tested query functions first, then as tools:
- most points against (worst luck in opponents);
- unluckiest team: actual wins vs. expected wins from the all-play record (each team's record if it had played every team every week);
- biggest blowouts and closest games;
- best and worst seasons.

**Evals** live in `tests/evals/`: a fixed set of questions, each with an answer computed from the database. They run on demand (a pytest marker, not on every push) and report a score, e.g. "18 of 20 correct". Query correctness itself is covered by normal tests in CI.

**Tool candidates** (updated as step 5 is built):

| Query function | Answers questions like |
| --- | --- |
| `get_standings(league_id, season)` | "Who won 2023?", "What was my record last year?" |
| `get_matchups(league_id, season, week=None)` | "Who did I play in week 3?", "What was the score of the 2024 final?" |

## Risks

- ESPN's API is undocumented and can change. All ESPN code stays in `espn/` and is tested against saved JSON.
- `status.previousSeasons` over-reports. League 2127 lists 2016–2025, but 2016 and 2017 return 404 and 2018 returns 401 — only 2019 onward fetch. Treat it as a list of candidates and record which seasons actually loaded.
- 401 does not only mean expired cookies. A public league returns 401 for seasons that require auth. Pass the status through and name the season that failed.
- The `leagueHistory` fallback for pre-2018 seasons is **unverified**. It returned 404 for every year tried on league 2127, including years the seasons endpoint serves fine. Test it against a private league with cookies before building that branch.
- `raw_payloads` is keyed by `(league_id, season, view)`, so a re-fetch replaces the old row. `mRoster` is per week, so step 6 needs the week in that key or week 2 overwrites week 1.
- Roster data is fetched per week, so one league is roughly 17 requests a season. A full sync of eight seasons is ~140 calls, which may be too slow for a synchronous `POST /sync`.
- The LLM can invent numbers or pick the wrong tool. Answers are checked against tool results, and the eval score tracks how often it gets questions right.
- `/ask` costs money per request. Tool calls and output tokens are capped; a public deploy may need a simple rate limit.
- Make.com credits expire March 11, 2027. Delivery is optional now, so this only matters if recaps get built.
- The 2026 season is live now (Dec 2026, 60 of 75 games complete), so in-progress data (`final_rank` 0, incomplete games) can be tested for real. Every query has to handle a season that isn't finished.
- Still open: whether to allow deleting a synced league.

## Milestones

| # | Milestone | Steps | Done when |
| --- | --- | --- | --- |
| M1 | Offline ETL | 2–3 | Fetching and parsing are tested against fixtures, no network |
| M2 | League in Postgres | 4 | League 2127 syncs into Postgres; syncing twice changes nothing |
| M3 | v1 API | 5–6 | Every read endpoint works on a league synced from an empty database |
| M4 | Green CI | 7 | Every push runs ruff and pytest on GitHub Actions, with a Postgres service container so the database tests actually run instead of skipping |
| M5 | Live | 8–10 | Public URL backed by Neon, secrets only in environment variables |
| M6 | Hands-off sync | 11 | A scheduler syncs the league with no manual step |
| M7 | First grounded answer | 12–13 | `/ask` answers a question by calling a query tool, and its numbers match the database |
| M8 | Evaluated | 14 | The eval suite runs on demand and reports a score |
| M9 | Launched | 15 | Deployed `/ask` used by the league; README shows real usage and the eval score |

## Build order

Roughly ETL, then serve. The parsing is the hard part and the riskiest, so it goes first.
The database shows up at step 4, once there are rows to put in it and the shape is known.

**Phase 1: v1 core**

### 1. Skeleton and exploration

Repo, `uv init --package`, httpx. Hit ESPN and write down what comes back.

- `scratch/explore.py`, findings in `espn-api-notes.md`
- Check what `teams` actually holds under `mTeam` vs `mRoster`
- Save real responses to `tests/fixtures/` for a good season (401 and 404 cases are faked in tests)

Done when the fixtures are saved and parsing can be worked on with the wifi off.

### 2. Extract

`espn/client.py` — fetch one season for a given view.

- Build the URL, pass repeated `view` params
- 401 and 404 raise something catchable, not a crash
- Cookies accepted as arguments, never stored
- `tests/test_client.py`: one test per error case, no network

Done when fetching a good season returns JSON, a bad one raises cleanly, and the tests pass offline.

### 3. Transform

`espn/parse.py` — JSON into flat rows. Teams first, matchups second.

- `parse_teams`: one row per team per season
- `parse_matchups`: one row per game, with `is_complete`
- Tested against fixtures, no network

Done when the parser tests pass offline and the team records match what ESPN shows.

### 4. Load

The shape is known now, so the schema can be written.

- `docker-compose.yml`, `sql/schema.sql`, `db.py`
- `raw_payloads` first, so reparsing never needs a refetch
- Upsert one season, then walk `previousSeasons` for the rest
- Per-season failures are recorded and skipped, never fatal

Done when loading twice leaves identical row counts and a league with dead seasons still finishes.

### 5. Serve

FastAPI on top of something that already works.

- `/health`, then `POST /sync`
- `standings`, then the matchups-backed reads: `champions`, `records`, `head-to-head`
- Each query is a clean, tested function in `queries/`, because each becomes an LLM tool in phase 3

Done when a league can be synced from an empty database and read back.

### 6. Rosters

Bench points. Separated because roster data is per week, not per season — roughly 17 requests
a season, so this is where sync speed becomes a real question.

**Phase 2: production basics**

### 7. CI

GitHub Actions runs ruff and pytest on every push, with Postgres as a service container. Can start right after step 2.

### 8. Config and secrets

Settings (database URL, `espn_s2`, `SWID`, LLM key) from environment variables. `.env.example` committed, `.env` never.

### 9. Logging

Standard `logging` with useful messages, e.g. "season 2018 skipped: private". No `print` in `src/`.

### 10. Deploy

API on Render or Fly.io, Postgres on Neon. Live URL in the README.

### 11. Scheduled sync

One sync endpoint or CLI command that a scheduler can trigger.

**Phase 3: AI league analyst**

### 12. Insight queries

Fun stats as normal tested query functions: most points against, unluckiest team (actual vs. all-play expected wins), biggest blowouts, closest games, best and worst seasons.

### 13. Ask endpoint

`POST /leagues/{league_id}/ask`. One LLM with tool calling over the `queries/` functions: at most 5 tool calls, answer only from returned data, numbers checked against tool results, response lists the tools used.

### 14. Evals

A fixed set of questions with answers computed from the database, in `tests/evals/`. Run on demand, report a score. A priority, not an extra.

### 15. README with real metrics

E.g. "Used by a 10-person league, 8 seasons and 660 matchups synced; the assistant answers 18 of 20 eval questions correctly."

### Optional: recaps and delivery

Only if time allows. A recap is one more consumer of the same tools; Make.com posts it to the league chat.
