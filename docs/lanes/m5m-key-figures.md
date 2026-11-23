# Lane `m5m-key-figures`: a submission's key figures, set apart on the overview and in the summary

| | |
|---|---|
| Branch | `m5m-key-figures` (Conductor may prefix it with `kai622-byte/`) |
| Review link | Reviewed on the stack in this workspace (the Run button). `uw-workbench-m5m` only if the owner asks for it (the workflow run by hand on the branch); removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | This work order is on `main`, and the fix to the `Working` dots (#116) has merged or been closed: it changes `web/src/index.css`, `web/src/design-rules.test.ts` and the Motion line of `AGENTS.md`, which this lane changes too. The owner answered the eight questions of depth contract section 19 on 23 November 2026 |
| Its link gets the model key | No link is asked for. Part 2 makes new recordings of the summary, which calls the model once for each recorded case from the lane's own workspace: ask the owner in the first message for the say-so to read the key from Key Vault for that one run. Never commit the key |
| Cut line if it must split | It is built as two pull requests in turn. (1) the Key figures card and the numbers marked in the summary, which call no model; (2) the summary that says less |

A small lane on the submission file's overview. Read `docs/contracts/depth.md` section 19, which is the authority for every decision here (K1 to K13, the owner's answers, and the three readings at its end that the owner may correct), `docs/screens.md` section 3 and the part of section 12 headed "Key figures", and the design rules in `AGENTS.md` ("Web").

Before starting, the agent reports an estimate of agent time until it next needs the owner and every point where it will stop for the owner, and asks for everything it needs from the owner in that first message (`AGENTS.md`, "Working in lanes"). Estimate from what small lanes have taken, not from the count of parts.

## What the owner will judge

**Part 1.** As an underwriter, open a seeded submission in review that asks for general liability, excess and property (the owner's example was Ironvale Builders Group LLC). On the overview, straight after the Score card and before the Summary, the Key figures card shows the submission's three figures in its first row (effective in N days, years in business, annual revenue) and one row for each line: what was asked for, the exposure, and the losses over five policy years, every cell stacked. Each figure equals what its own topic shows and opens that topic. A value not supplied reads "unknown" and is counted in the card's head. A figure that a fired Caution or Adverse rule read is drawn as the out-of-line number with the tier's word, and opens the rule. The metric row and the Coverages requested card are gone from the overview, the Insured values card no longer repeats the total, and the Insured card no longer repeats the annual revenue. In the Summary card every number in a sentence stands out in the heavier first ink, and dates and names do not.

**Part 2.** On the same file, "Write it again": the summary no longer lists the limits or each building's values, each line's headings hold a few sentences, and what remains still leads to its sources. The owner compares it with the summary before, kept as a screenshot.

## What it builds

### Part 1: the card, and the numbers marked in the summary (no model)

- **`app/key_figures.py`** (K1 to K6, K9): puts the figures together from the code that owns each and works out nothing of its own. Read the requested coverage, `app/risk/exposure.py` (`view`), `app/risk/grid.py` (`loss_grid` and its totals), `total_insured_value` with its known part, the insured's `annual_revenue`, and the years in business as `app/rules/values.py` works it out. For the days to the effective date, counted from today, make one function that `app/tick/standing.py` and this module both call, on `app.clock` (K3a). Never read a premium of any kind.
- **Out of line** (K9): from the current evaluation of the approved appetite version, the rules that fired Caution or Adverse, and the facts each read (`rule_result.facts_read`). A figure is out of line when one of those facts is a value it rests on; it carries the tier, the rule and the rule's words as `m2b-rules` words them. A rule that read the days from receipt does not mark the days from today. Nothing here evaluates a rule: it reads results.
- **The route** `GET /submissions/{id}/key-figures` under `submission:read`, with its row in the table of who may do what. Another organisation's submission answers 404.
- **The card** (K7, K8): `Key figures` in `OVERVIEW_CARDS` after the Score card, drawn with the table primitives as a fixed grid, in the roles the section names. Take the metric row and the Coverages requested card off the overview, the total off the Insured values card (its "at least" line goes with it, to the new card), and the annual revenue off the Insured card. The topics keep everything they show today.
- **The Score card's reason** (K3a): the days from receipt say what they count from, "N days from receipt to the effective date". This is wording by code in the triage lane's reason; change the words only.
- **The numbers in a sentence** (K10, K11): the check in `app/risk/summary.py` says where each number it matched stands in the sentence as shown (after `clean_text`), in digits or in words. Hold that with the sentence when a summary is kept, and work it out on reading for a summary kept before. The screen draws the sentence from those positions in `type-figure` and never looks for numbers itself. A number the check did not match is never marked: a sentence holding one is dropped already.
- **`type-figure`**: a type role in `web/src/index.css` (the body's size and line height, the first ink, weight 600, tabular), marked "ours, not the owner's" with the date as the other two are, with its place in `web/src/design-rules.test.ts` and in the list of type roles in `AGENTS.md`.
- **The documents**: in `docs/screens.md`, bring "The look, in one paragraph" and the sketch of section 3 into line with the card (the metric tile's sentence goes; the Key figures card stands after the Score card). In `AGENTS.md`, one sentence under "Web" for the card and the marked numbers, so the next agent does not rebuild either.

### Part 2: the summary says less (K12)

- **The prompt** `summary-4` in `app/risk/prompts.py`: the opening names the lines and the effective date without the limits; under a line, no sentence gives a row's amounts one by one or only restates a figure of the Key figures card; a figure of the card is written only where two sources disagree on it, it changed since the last term, a rule or a flag rests on it, or part of it is unknown. Every other rule of the prompt stands.
- **The limits, in code**: the opening at most three sentences; under a line, two each for exposure and financials and three for claims; flags and what is missing unlimited. A sentence past its limit is dropped after the checks, in order, and the run records how many, as it records a sentence that failed its check.
- **Recordings**: new ones under `evals/recordings/submission-summary/` for `summary-4`, made once with the model's key; the seeded book's summaries are then written from them. `docs/review-pack/model-inventory.md` is generated again.
- **Nothing rewrites the book unseen**: a summary kept under `summary-3` stays until a person writes it again or its sources change, as today.
- **Before and after**: a screenshot of the example file's Summary card under `summary-3` and under `summary-4`, for the owner.

Each part is real or absent. No figure is drawn that the code does not produce.

## Left out

Key figures in the queue or the brief (K13). A list the CUO sets (the owner's answer 2). Any colour, tint or marker (answer 3). A chip in a sentence. Any ratio, loss against exposure, or sum across lines or measures (K3). Any premium (K4). Changes to the Exposure, Loss runs, Insured values or Coverages topics.

## Files

| Owns | What for |
|---|---|
| `api/app/key_figures.py` (new), `api/app/routers/key_figures.py` (new) | The figures and their route, included with one line in `api/app/main.py` |
| `api/tests/test_key_figures.py` (new), `api/tests/access/rows_key_figures.py` (new) | Its tests and its row |
| `api/app/risk/summary.py`, `api/app/risk/prompts.py`, the summary's shapes in `api/app/risk/schemas.py` and `api/app/risk/shapes.py`, `api/tests/test_summary.py` | The positions of the numbers; in Part 2 the prompt and the limits. `m5d-risk` owned these and has merged |
| `evals/recordings/submission-summary/` | Part 2's recordings |
| `web/src/lib/api/key-figures.ts` (new) | Its types and call, one line in each list of `web/src/lib/api/index.ts` |
| `web/src/pages/submission/key-figures.tsx` (new), with its test | The card, one line in `OVERVIEW_CARDS` (`web/src/pages/submission/index.tsx`) |
| `web/src/pages/submission/metrics.tsx` | Removed with the metric row, and its line in the overview |
| `web/src/pages/submission/summary.tsx`, `web/src/lib/api/` types of the summary, `web/src/pages/submission/summary.test.tsx` | Drawing a sentence from the positions |
| `web/e2e/key-figures.spec.ts` (new) | The path the owner will click |

Small changes in files this lane does not own, each named here and no wider: in `web/src/pages/submission/file.tsx`, the Coverages requested card off `FILE_CARDS` and the annual revenue off the Insured card (the topics unchanged); in `web/src/pages/submission/property/values.tsx`, the total off the overview's Insured values card; in `api/app/tick/standing.py`, calling the shared function for the days to the effective date; in the triage lane's reason for the days from receipt, its words; in `web/src/index.css`, `web/src/design-rules.test.ts`, `AGENTS.md` and `docs/screens.md`, what "What it builds" names. `m5l-agent` (#114) adds its own line to `web/src/pages/submission/index.tsx`: rebase, and keep both lines.

Uses, does not change: `app/enums.py`, the models and migrations, `app/auth/permissions.py`, `app/rules/`, `app/risk/exposure.py`, `app/risk/grid.py`, `web/src/components/ui/marks.tsx` (`HotNumber`, `AiMark`, `Tag`).

## Contract it relies on

`submission.requested_coverage`, `submission.effective_date`, `insured.annual_revenue`, `insured.year_established`; `exposure`, `exposure_period`, `vehicle_group`, `vehicle`, `underlying_policy`, `location`, `building` through the Exposure topic's view; `loss` and `loss_period` through the loss grid; `rule_evaluation` (the current one), `rule_result` (`result`, `facts_read`), `rule` and its tier; `fact` (proposed, confirmed, overridden); `submission_summary.sections`. Permission `submission:read`. No migration, no permission, no new action, nothing in `allowed_actions`.

## Tests it adds

- Its row in the table of who may do what; another organisation's submission answers 404.
- Each key figure equals the figure its own topic's code gives for the same submission: each line's exposure totals, the power units, the underlying limits, the insured value, the loss grid's five-year totals, the years in business as the rules read it.
- Unknown: a line with no rows, a total with a row missing ("at least", with the count), a year with no loss run (never a year without claims), an effective date not given and one that has passed. Missing is never zero.
- The days to the effective date move with the settable date; the days from receipt do not.
- No premium reaches the answer: an excess submission with underlying premiums, and one with a recorded outcome.
- Out of line: a figure a fired Caution rule read is marked with that rule; one an Attractive or Note rule read is not; one a rule that could not be evaluated named is not; a rule on the days from receipt does not mark the days from today.
- A removed row counts for nothing in any figure.
- The summary: every position marks a number the check matched; a date, a named record and a reference are not marked; a summary kept before is marked on reading; a number written in words is marked.
- Part 2: a sentence past its limit is dropped and counted; the recorded example no longer holds the limits or each building's values; every kept sentence still passes its checks.
- The web tests for the card (unknown shown and counted, the out-of-line number with its rule, a line with nothing held) and for a sentence drawn from positions; the design rules' test for the new role.
- Browser test in `web/e2e` for the path the owner will click, run against the workspace's own stack before the hand-over.

## Report at the end

The local address and what to click (which development user, which submission); screenshots under `.context/`, among them the Summary card before and after; test results, the browser tests included; what `/review` and Codex found and what was fixed; what was not done; and whether any of the three readings at the end of depth contract section 19 proved wrong on the seeded book.
