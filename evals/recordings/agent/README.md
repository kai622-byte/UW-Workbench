# The underwriter agents' recordings

What the replay stand-in (`evals/uw_evals/agent_replay.py`) plays through the run's
interface in tests (depth contract 17, A18). Each recorded custom tool call is answered by
the real tools; the recorded tool results are not used. No test, browser test or CI job
reaches the platform.

Every file carries one mark (a test fails otherwise):

- `recorded`: a live run's events, as the platform gave them.
- `edited`: a recording changed by hand; its `about` says what was changed.
- `scripted`: written by hand in the recorded shapes (the SDK's own types, `anthropic`
  2.8.0, as `model_dump(mode="json")` gives them).

| File | Mark | What it is |
|---|---|---|
| `main.json` | scripted | A whole run on the test's two-page submission (an application that says 14 power units, a schedule that lists 19): every tool once, three and four calls at once, a search with its results and a page read, a web finding, "nothing found", a finding that checks, one whose quote is not on its page, and one set against the web finding |
| `cap.json` | scripted | A run stopped at a cap of 10 cents, at 11 cents, after one finding was written |
| `limited.json` | scripted | A search the platform refused and a page reading that failed: "nothing found" is refused, "not reached" is kept |
| `error.json` | scripted | A run that failed: the model was overloaded and the platform's retries ran out |
| `live-case-4.json` | edited | The first live run (23 November 2026): the casualty agent on case 4, SUB-2026-09104, finished in 199 seconds at $1.43 of its $3.00 cap. Edited only to replace four search results that named real, unrelated businesses, and the platform's ids; every other event is as the platform gave it |
| `case.json` | scripted | A run on casualty case SUB-2026-09102 (`synth/uw_synth/inputs/agent-cases.json`): the search returns the case's own invented public-record entries, as the stand-in plays them in tests (depth contract 17, amendment point 8), and a web finding and a finding set against the broker's email are checked on that material. On a live run the expected result for this insured is "nothing found for this insured" |

The trial's own recordings (23 November 2026) were not kept, so the first fixtures are
scripted rather than edited from them. Every web page in them is invented, on a
`.example` address; they hold no key, token or contact detail. The platform's ids (agent,
environment, session) are invented in the platform's shapes; the events' own ids join a
request to its answer.

The first live run on a casualty case is `live-case-4.json`, marked `edited` because four of its search results named real businesses and were replaced. A recording of a
real-business case is never committed: it holds whole pages of third parties.
