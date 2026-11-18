# Lane `m2g-portfolio`: the portfolio's five views

| | |
|---|---|
| Branch | `m2g-portfolio` (Conductor may prefix it with `kai622-byte/`) |
| Review link | `uw-workbench-m2g`, published on each push; removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m2c-triage` |
| Its link gets the model key | No |
| Cut line if it must split | None needed |

## What the owner will judge

Open the portfolio as the head of the profit centre. One filter bar serves five views; it starts at effective dates in the last 365 days and can be saved as a named view. **Overview:** the flow from submissions to quoted or declined, then bound or lost, with percentages, and the count in each tier and outcome. **Exposures:** a chosen measure by state and by industry type, with a note of what share of submissions lack that measure. **Targets:** the mix by line, industry type and state against the CUO's targets, in counts. **Team:** each underwriter's submissions, quote rate and bind rate. **Producers:** brokers and their producers with submissions, quoted, bound and their rates. Any figure opens the submissions behind it in the queue. The closed history is labelled synthetic. As the CUO, set a target and see the mix measured against it.

## The thin slice

- **The filter bar.** Effective date range (the last 365 days to begin with), assigned underwriter, broker, producer, line, industry type and segment, governing state, tier, stage. In the address; saved through the shared table component's saved views.
- **Overview.** Counts of submissions that reached each stage in the period, and of those quoted and bound, from the stage changes in the activity log and from `outcome`, as a flow with the percentage carried from each step to the next. A submission counts as quoted when it has a quoted outcome. Counts by tier and by state of the score (scored, needs information, decline suggested, not yet triaged) and by ending.
- **Exposures.** A measure the reader picks: submissions, bound policies, annual revenue, payroll, total insured value, vehicles, premises. Broken down by governing state and by industry type, as bars with a table beside them. Each view says how many submissions lack the measure, and a submission with no industry type or no governing state is counted under "unknown", never dropped.
- **Targets.** Counts of submissions and of bound policies by line, industry type and governing state, each beside its target for the year. The CUO sets a count per line, industry type or state and year in a panel of the CUO view; changes are logged.
- **Team.** Per underwriter: submissions assigned, quoted, bound, quote rate, bind rate, each beside the average. A row opens to that underwriter's monthly counts by tier and a link to their submissions.
- **Producers.** Two tables on the shared table component, brokers and producers: submissions, quoted, bound, quote rate (quoted of submissions), bind rate (bound of quoted, which is the hit ratio), and bound of submissions, each with its definition written out. The hit ratio and its "not enough history" come from `m2c-triage`'s function; this lane does not compute it again.
- **Through to the queue.** Every count is a link to the work queue with the same filters in its address.
- **Premium.** Shown only where an outcome recorded one, as a list of what was reported. Never summed in this slice, never estimated.
- **Synthetic label.** Anything resting on the closed history says so on screen.
- **Seed step.** Sets a few targets as the seeded CUO.

## Left for depth

Targets feeding the ranking, premium totals and a premium-based mix, a forecast, a map, loss ratio, what-if views, hit ratio by industry type. Added on 18 November 2026 (plan Step 5): periods of last month and last quarter; views by month and by quarter; targets set against the share of the year gone; rates and tier mix over time, narrowed to one underwriter; the broker's office in the producer view; the book as an earlier version would have scored it. Loss ratio waits for the carrier's system of record, after depth.

## Files

| Owns | What for |
|---|---|
| `api/app/portfolio/` | The funnel, the mix, targets |
| `api/app/routers/portfolio.py` | Its routes; one line in `main.py` |
| `api/app/seed/portfolio.py` | Its seed step |
| `api/tests/access/rows_portfolio.py`, `api/tests/test_portfolio*.py` | Its tests |
| `web/src/lib/api/portfolio.ts` | Its calls |
| `web/src/pages/portfolio/` | The portfolio's frame, filter bar and five views; one route line in `App.tsx`, one entry in the shell's navigation |
| `web/src/pages/cuo/targets.tsx` | Its CUO view panel; one line in `CUO_PANELS` |

Uses, does not change: `app/triage/` (the hit ratio), `app/rules/industry.py`, `app/enums.py`, `app/schemas.py`, `app/auth/permissions.py`, the models and migrations.

## Contract it relies on

`portfolio_target`, `outcome`, `activity_event` (read), `submission`, `industry_type`, `sic_mapping`; `portfolio:read`, `config:edit`; `PortfolioTargetOut`, `PortfolioTargetIn`, `FunnelOut`, `MixRowOut`, `HitRatioOut`.

## Tests it adds

- Its rows file for who may do what.
- The funnel from a constructed set: a withdrawal with no quote is not a quote; bound implies quoted.
- The mix counts "unknown" and matches the totals; each exposure measure reports how many submissions lack it.
- Team and producer rates from a constructed set; each count's link carries the filters that produce it.
- The hit-ratio figures equal `m2c-triage`'s for the same broker.
- Premium appears only where recorded.
- Browser test: the five views on the seeded book, and one count followed through to the queue.

## Report at the end

The review link and what to click; screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
