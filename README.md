# League Ledger

A FastAPI service that pulls an ESPN fantasy football league into Postgres and answers
questions about it, including in plain English.

ESPN gives you this season. It does not tell you who has been unlucky for a decade,
who owns the longest winning streak, or who scored the most points in league history and
still missed the playoffs. This does.

## The part worth looking at

Wiring a language model to a database is easy. Proving it is not making numbers up is
not, so that is what this project is actually about.

The model cannot write SQL. It can only call a fixed set of tested query functions. Two
separate checks then sit on top of it:

| check | catches | does not catch |
| --- | --- | --- |
| **Grounding** | A number the model invented | A real number used to make a false claim |
| **Eval suite** | A wrong conclusion from real data | Nothing in the question set |

Neither one is sufficient. The grounding check proves a figure came from the database.
It cannot prove the model drew the right conclusion from it. That gap is measured below
rather than hidden.

## Accuracy

21 questions, answers computed from Postgres at run time rather than written down, so
the answer key cannot drift from the data.

```
19/21 correct, accuracy 90%
21/21 fully grounded
```

Across three runs: 95%, 90%, 90%. One run is one sample, not a figure.

Every number in every answer traced back to a tool result, a tool argument, or the
question itself. No answer in any run contained an invented figure.

### The failure

One question fails, and it is the same one each time:

> Which manager has had the most points scored against them all time?

```
database                     model
  Ltrain6590      13021.88     "chadno3442028, with 12787.72 points against"
  Spencer34440    12946.02
  chadno3442028   12787.72  <- third highest
```

The grounding check passes this answer, correctly, because 12787.72 really is in the
tool result. The model did not invent anything. It read ten five-digit decimals that all
begin with 12, tracked a running maximum, and stopped updating partway down.

Eleven of the 21 questions ask for a maximum. Ten pass. The ten that pass are ones where
SQL did the sorting and the model only had to read the first row. This one hands over a
dataset and asks the model to compute. That is the whole difference, and it is the
design rule the project settled on:

> Tools should return answers, not datasets. Push the computation into SQL and the model
> stops getting it wrong.

The single failing case is deliberately left failing. Adding a tool that answers exactly
this question would make the score 100% and make the score meaningless.

### Is it just a weak model?

Partly. `gemini-3.5-flash-lite` got this question wrong 3 times out of 3. `gemini-3.8-flash`
and `gemini-4-hydrogen` each got it right on the one trial that completed before hitting
their rate limits, so the evidence is thin but points that way.

It is not a fix available here. Flash-Lite allows 500 requests a day on the free tier;
Hydrogen allows 20, and one eval run costs about 50. The stronger model cannot run the
test suite that would prove it is better.

## Running it

Needs [uv](https://docs.astral.sh/uv/), Docker, and a free
[Gemini API key](https://aistudio.google.com) for `/ask`.

```sh
cp .env.example .env        # paste your key into GEMINI_API_KEY
docker compose up -d
uv sync
uv run --env-file .env fastapi dev src/league_ledger/main.py
```

Then load a league and ask it something:

```sh
curl -X POST localhost:8000/leagues/2127/sync

curl -X POST localhost:8000/leagues/2127/ask \
  -H 'content-type: application/json' \
  -d '{"question": "Who is the unluckiest manager of all time?"}'
```

### Private leagues

Public leagues need nothing. A private one needs the two cookies your browser already
holds, sent as headers:

```sh
curl -X POST localhost:8000/leagues/<league_id>/sync \
  -H 'X-ESPN-S2: <espn_s2 value>' \
  -H 'X-ESPN-SWID: {<SWID value>}'
```

To find them: sign in at fantasy.espn.com, open DevTools with F12, then
**Application -> Cookies -> https://fantasy.espn.com**. Copy `espn_s2` and `SWID`.
`SWID` includes its curly braces.

Both are required. Sending one is treated as sending neither, so a typo fails loudly
with a 401 instead of silently syncing nothing.

The cookies are forwarded to ESPN and used nowhere else: not stored, not logged, and not
written to the raw payload. They are session credentials for your whole ESPN account, so
treat them like a password and do not paste them into a shared terminal.

### Team names

Team names are replaced with `Team 1`, `Team 2`... before anything stores them, the raw
payload included. The league this was built against belongs to a stranger, their team
names are theirs, and none are needed: a manager's identity lives in
`members.display_name`, which is stable across seasons where a team name is not.

For a league of your own, put `SCRUB_TEAM_NAMES=0` in `.env` and sync again. Anything
other than `0` scrubs, so a typo fails safe.

```json
{
  "answer": "The unluckiest manager of all time is DJRogers850 with a luck rating of -7.78. They finished with 42 wins despite an expected 49.78 wins across 116 games.",
  "tool_calls": [{ "tool": "get_luck", "args": {}, "result": [ ... ] }],
  "model": "gemini-3.5-flash-lite",
  "grounding": {
    "grounded": ["116", "42", "49.78", "7.78"],
    "ungrounded": [],
    "verified": true
  }
}
```

All four figures were checked against the tool result. Had the model written 7.8, or a
number the query never returned, `ungrounded` would say so and `verified` would be false.

The tool results come back in the response on purpose. Checkable means you can check it.

Interactive docs are at `/docs`.

## API

| | |
| --- | --- |
| `POST /leagues/{id}/sync` | Fetch every season ESPN will serve and upsert it |
| `GET /leagues/{id}` | Name, season span, completed games, managers |
| `GET /leagues/{id}/champions` | Winner of every finished season |
| `GET /leagues/{id}/records` | Highest and lowest score, biggest blowout, closest game |
| `GET /leagues/{id}/luck` | All-play expected wins and luck per manager |
| `GET /leagues/{id}/streaks` | Longest winning and losing runs, and when |
| `GET /leagues/{id}/head-to-head` | All-time record for every manager pair |
| `GET /leagues/{id}/best-seasons` | Team seasons by points per game |
| `GET /leagues/{id}/seasons/{season}/standings` | Final standings |
| `GET /leagues/{id}/seasons/{season}/matchups` | Games, optionally one week |
| `POST /leagues/{id}/ask` | Plain English, answered with the tools above |
| `GET /health` | Database reachability |

## How it fits together

```
espn/client.py   fetch            one request per season, three views at once
espn/parse.py    JSON -> rows     pure, tested against saved fixtures
load.py          rows -> Postgres idempotent upserts
services/sync.py orchestrate      one transaction per season
queries/         read SQL         the only things the model can call
ai/              tool loop        tools, grounding, number matching
main.py          HTTP
```

Syncing is idempotent. Running it twice changes nothing, so a failed run is safe to
repeat. Each season commits in its own transaction, so one bad season fails alone.
Raw ESPN payloads are kept in `raw_payloads`, which means the parser can be rerun
against old data without refetching.

## Some decisions and why

**No ORM, no migrations.** One `schema.sql` with `create table if not exists`. At this
size an ORM would add a layer over SQL that is the interesting part of the project.

**Tool calling, not text to SQL.** Letting the model write SQL answers more questions and
makes none of them verifiable: the input space is every English sentence and the output
space is every query. A fixed tool set is a finite surface, which is the only reason an
accuracy number means anything.

**Luck is all-play, not points against.** Points against ignores your own score. Facing a
150 when you scored 90 cost you nothing. Facing a 150 when you scored 140 cost you a win
you would have had against eight of nine opponents. Measured here, the manager with the
most points against is a three-time champion, which is the counterexample that settles
it.

**All-play in one pass.** `rank() over (partition by season, week order by score) - 1` is
the number of teams a score beat, so a week needs one pass instead of a self join.
Luck across the league sums to zero, which is asserted in a test and is the property
that catches almost any mistake in the ranking, the ties, or the playoff filter.

**Manager identity, not team names.** Team names change every year, so `members` plus a
hand written `member_aliases` table carries one identity per person. Twelve people a
year does not justify probabilistic record linkage.

**Team names are replaced with placeholders.** The league read here belongs to strangers.
Names are scrubbed before anything stores them, including the raw payload. ESPN also
returns real first and last names; those are dropped at parse time and a test asserts it.

**`league_id` is not a model parameter.** It comes from the URL and is injected on
dispatch, so a question cannot reach another league's data. There is a test where the
model asks for a different league and still gets the right one.

## Tests

```sh
uv run pytest                              # 160 tests, no network, no API key
uv run --env-file .env pytest -m evals -s  # scores /ask, takes about 3 minutes
```

Evals are excluded by default and never run in CI, since they cost API quota and need a
synced database. CI runs ruff and pytest against a Postgres service container, so the
database tests actually execute instead of silently skipping.

## Not included

A frontend, user accounts, writing to ESPN, player level or roster data, an ORM,
migrations, Redis, embeddings, vector search, RAG, or an agent framework. Several of
those were cut after being planned, because they did not serve the thing the project is
about.
