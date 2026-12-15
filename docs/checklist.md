# Checklist

Steps match the build order in `design-doc.md`. Finish a step before starting the next.

## 1. Skeleton and exploration

- [x] Create repo with `uv init --package`
- [x] Write design doc
- [x] Write ESPN API notes
- [x] Write `scratch/explore.py`
- [x] Compare `teams` in `mTeam` and `mRoster`
- [x] Save 2025 fixtures for each view
- [x] `uv add httpx`
- [x] `uv add --dev pytest ruff`
- [x] Add `.env`, `.pytest_cache/`, `.ruff_cache/` to `.gitignore`
- [x] Remove `[project.scripts]` from `pyproject.toml`
- [x] Commit `uv.lock`

## 2. Extract: `espn/client.py`

- [x] Add error classes: `ESPNError`, `LeagueNotFound`, `LeagueIsPrivate`, `ESPNUnavailable`
- [x] Write `fetch_season(league_id, season, views, cookies=None)`
- [x] Send repeated `view` params
- [x] Set a timeout
- [x] Raise on 401, 403, 404, 5xx, timeouts, and bad JSON
- [x] Choose how tests fake HTTP: `monkeypatch` (add a client parameter later only if step 6 needs connection reuse)
- [x] Test: 200 returns JSON
- [x] Test: 404 raises `LeagueNotFound`
- [x] Test: 401 and 403 raise `LeagueIsPrivate`
- [x] Test: 500 raises `ESPNUnavailable`
- [x] Test: network error raises `ESPNUnavailable`
- [x] Test: invalid JSON raises `ESPNUnavailable`

**Done when:** all tests pass offline and ruff is clean.

## 3. Transform: `espn/parse.py`

- [x] Write `parse_teams`: one row per team per season
- [x] Write `parse_matchups`: one row per game, with `is_complete`
- [x] Set `is_complete` false if `winner` is `UNDECIDED` or the score is 0-0 (ESPN marks some unplayed games as decided)
- [x] Skip bye weeks
- [x] Test against fixtures with no network

**Done when:** tests pass offline and team records match ESPN.

## 4. Load

- [x] Write `docker-compose.yml`
- [x] Write `sql/schema.sql`: `teams`, `matchups`, `raw_payloads` (`leagues`, `members` added in step 5, `roster_slots` in step 6)
- [x] Write `db.py`
- [x] Save to `raw_payloads` first
- [x] Upsert one season
- [x] Loop over `previousSeasons`
- [x] Record failed seasons and keep going

**Done when:** loading twice gives the same row counts and a league with dead seasons still finishes.

## 5. Serve

- [x] `GET /health`
- [x] `POST /leagues/{league_id}/sync` (public leagues)
- [x] `GET /leagues/{league_id}`
- [x] Standings
- [x] Matchups
- [x] Champions
- [x] Records
- [x] Head-to-head
- [x] Merge duplicate accounts so one person isn't split across seasons
- [ ] Private leagues: `X-ESPN-S2` and `X-ESPN-SWID` headers on `POST /sync`, never stored or logged
      (cut: the league used for development is public)

**Done when:** a league can be synced from an empty database and read back.

## 6. Rosters - cut

Not built. Weekly `mRoster` fetches multiply sync cost, and nothing
downstream needed bench points.

- [ ] Fetch `mRoster` per week
- [ ] Load `roster_slots`
- [ ] Add the bench points endpoint
- [ ] Decide if `POST /sync` is still fast enough

**Done when:** bench points match ESPN for a known week.

## 7. CI

- [x] GitHub Actions: ruff and pytest on every push
- [x] Postgres service container (once step 4 exists)

## 8. Config and secrets

- [x] Settings from environment variables
- [x] `.env.example` committed

## 9. Logging - cut

Not built. uvicorn already logs every request, and `sync_league` returns its
failed seasons to the caller. Structured logging was here to serve the
scheduled sync in step 11; that was cut, and this went with it.
`src/` is free of `print` either way.

- [ ] `logging` set up, no `print` in `src/`
- [ ] Failed seasons logged with the reason

## 10. Deploy - cut

`Dockerfile` and `.dockerignore` are written and the image is verified, so the
service is deployable. Hosting it was not worth the cost: an API docs page is a
weak demo next to the README, and a link that rots is worse than no link.

- [ ] Postgres on Neon
- [ ] API on Render or Fly.io
- [ ] Live URL in README

## 11. Scheduled sync - cut

Not built. The data is historical; a manual `POST /sync` is enough.

- [ ] One endpoint or CLI command a scheduler can trigger

## 12. Insight queries

- [x] Most points against
- [x] Unluckiest team: actual wins vs. all-play expected wins
- [x] Biggest blowouts and closest games
- [x] Best and worst seasons

## 13. Ask endpoint

- [x] Tool definitions for the `queries/` functions
- [x] `POST /leagues/{league_id}/ask`: tool-calling loop, max 5 calls
- [x] Check every number in an answer against the tool results
      (reports `grounded` / `ungrounded` rather than rejecting, so a wrong
      answer is visible instead of hidden behind a 500 - see README)
- [x] Response lists the tools called

## 14. Evals

- [x] Fixed questions with answers from the database, in `tests/evals/`
- [x] Run on demand with a pytest marker; report a score

## 15. README

- [x] Real usage metric and eval score

## Optional - not started

- [ ] Recaps built on the same tools
- [ ] Make.com delivery to the league chat
