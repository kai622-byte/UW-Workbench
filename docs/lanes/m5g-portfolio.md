# Lane `m5g-portfolio`: the portfolio over time, exposure and premium views, the broker's office, the operations views

| | |
|---|---|
| Branch | `m5g-portfolio` (Conductor may prefix it with `kai622-byte/`) |
| Review link | Reviewed on the stack in this workspace (the Run button). `uw-workbench-m5g` only if the owner asks for it (the workflow run by hand on the branch); removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m5-contract`, all three parts merged. Last of the depth lanes: its exposure views call `m5d-risk`'s and `m5i-property`'s functions, and its premium views read what `m5e-handoff` records |
| Its link gets the model key | No |
| Cut line if it must split | (1) periods, targets against the share of the year gone, "Over time", offices; (2) the exposure and premium views, size bands, maps; (3) the operations views |

Depth lane of the portfolio. It owns what `m2g-portfolio` owned. Read `docs/contracts/depth.md` (section 5 is the event record), `docs/exposure-research.md` sections 6.4 and 6.10, and `docs/screens.md` sections 10 and 12.

## What the owner will judge

The portfolio's period takes last month and last quarter. Targets shows each target against "expected by today", the year's target times the share of the year gone, counted in days. "Over time" shows the quote rate, the bind rate, the share Attractive and the submissions by month or by quarter of the effective date; choose an underwriter and see that person's series; every point opens its submissions in the queue. Producers has brokers, offices and producers. Exposures shows each line's own measure by state, class and industry type, as a map beside ranked bars, with "unknown" on every cut and no sum of unlike measures; risks by size band, the bands suggested from the view and movable; premium as reported by line, state and industry type, saying how many outcomes lack it. **Operations**, a new page: for the chosen period the time from received to extracted, cleared, triaged, in review, completed, quoted and closed, as medians and spread, with time waiting on the broker shown apart; by line, industry type, tier, broker, office, team and month; the quote and bind ratios beside them; every figure opens the submissions behind it.

## What it builds

- **Periods and time** (`docs/screens.md` section 12): last month, last quarter; views by month and by quarter; every date through `app.clock`.
- **Targets against the year gone**: "expected by today" for each target, in counts.
- **Over time**: the four series by effective date, narrowed to one underwriter by the roles that read the portfolio; the same filters as every other view.
- **Indications, a metric of their own** (the owner, 22 November 2026): the count of submissions indicated (a recorded outcome of the kind `indicated`, `m5e-handoff`) beside the quotes, and the ratios between them: indicated to quoted (the share of indications that became a quote), indicated to bound, and quoted per indication. In "Over time", in the Producers view by broker, office and producer, and on the Operations page beside the quote and bind ratios, each opening its submissions in the queue. An indication is never counted as a quote: the quote rate, the bind rate and the hit ratio stay on quoted outcomes, and a submission lost after an indication with no quote is not a quote. These are reporting figures only: no rule, score, weight or likelihood reads them, and the indicated figure itself appears in none of them.
- **Offices**: the Producers view by broker, office and producer; the office as a filter and a queue filter (the queue's column is `m5c-triage`'s).
- **Exposure views** (research 6.10's table): by state per line; general liability by measure; class and industry mix by exposure and the classes that carry most of it; fleet make-up; insured value by state, county and postcode, by construction, occupancy, protection, year built and hazard grade; payroll by class and hazard group; exposure over time; the change in each measure on renewals. All from the totals function of `m5d-risk` and the grades function of `m5i-property`; this lane works out no exposure figure of its own. Money measures and counts are charted apart.
- **Size bands** (E14): cut points suggested by code from the spread of the measure in the view (equal shares of the risks, rounded, five bands unless the view is small), movable by the person, kept in the view's address, and a view on suggested bands says so.
- **Premium as reported**: by line, state and industry type from `outcome_line_premium`, bound or quoted outcomes only; the share of premium beside the share of exposure on the same cut; premium for a unit of one measure on one line. Every figure says "as reported" and how many outcomes lack the line's premium. Indicated figures are never in it. No loss ratio.
- **Maps**: the shared map piece of `m5i-property`, by state, on the Exposures view.
- **The operations views** (contract section 5): one function per question over `event`, in one module, so a figure is the same on every screen that shows it (no database view: a lane writes no schema), and the Operations page (`operations:read`). Working time between milestones with weekends shown as they fall (no business-day arithmetic here); waiting on the broker taken out and shown apart; where a time is unknown (the seeded history has only received, quoted and the ending) the figure says how many submissions it rests on and how many are unknown. By named underwriter only for the roles that already read the portfolio by underwriter. Nothing on this page changes a rule, a weight or a score, and it says so.
- **Charts**: the chart tokens in their fixed order; "unknown" in grey; a new hue only with the colour-blind and contrast checks the design rules ask for.
- **Seed step**: targets as before; nothing else by hand.

## As built (22 November 2026)

- **A figure no plain filter can open carries a cut** (`app/portfolio/cuts.py`): the queue's `cut` filter, one field added to the portfolio's part of `QueueFilterParams` and passed through, as `m2g-portfolio` added its filters. The view counts with the same function the cut opens with, so a count always equals its queue: exposure parts and the risks holding a measure (`x`, `held`), size bands (`band`), premium cuts (`premium`, `perunit`), operations times (`ops`), indicated then quoted or bound (`outcomes`), and the offices not known (`office:none`). Cuts joined with `;` are all of them. A bad cut answers 422.
- **Exposure** is read per submission from the Exposure topic's `view` where there are exposure rows, and from `app.measures` and `app.property` for vehicles and buildings (the topic's whole view over the history's vehicles took four seconds); a book of the dev seed reads in under a second. The chosen measure's route parameter is `measure_line`, not `line`, which is the bar's filter.
- **The map by state** places one dot per state at its centre, worked out with d3 from the same outlines `map.tsx` draws; `map.tsx` is unchanged.
- **Chart kinds added** to `chart.tsx`, as agreed in the opening report: `LineChart`, `SpreadBar`, and an "expected by today" tick on `MeterBar`.
- **Operations** time from received to each milestone ("From received"), and from each milestone to the next for the whole view ("Step by step"). By underwriter in place of "by team" (the owner, 22 November 2026: no team record). The page keeps its state in its address but has no saved views: `ViewScreen` has no "operations" and a lane adds no enum value.
- **Periods** are counted from the organisation's today (`app.clock`), which the filter options now carry.
- **Found and fixed for `m5i-property`:** the book's premises count, insured value and the "lacking" filters leave out removed premises, buildings and vehicle groups.
- **Left for the owner (review, 22 November 2026):** a cut is open to every role that reads the queue, so an underwriter can open a size band or an operations set from an address; the figures on each file are theirs to see already. The queue reads a cut's set from the whole book on each request (about 0.7 s on the dev seed, twice per page: list and tabs); a set worked out in SQL, or kept for the length of a request, is the next step if the carrier's book makes it slow.
- **Seeded data:** the synthetic history holds no exposure rows (vehicles and premises, yes), and only the history holds line premiums, so the share of premium beside exposure and the premium per unit rest on few outcomes; each says how many. The seed records no indication (nothing by hand): two were recorded through the app on this workspace's stack for the owner's review.

## Left out

Loss ratio and anything on premium earned (the system of record); premium by class; time spent on a screen (not recorded, DP4); the book as an earlier version would have scored it beyond opening `m5c-triage`'s replays.

## Files

Owns what `m2g-portfolio` owned (`api/app/portfolio/`, `api/app/routers/portfolio.py`, `api/app/seed/portfolio.py`, its tests and access rows, `web/src/lib/api/portfolio.ts`, `web/src/pages/portfolio/`, `web/src/pages/cuo/targets.tsx`), and adds `api/app/portfolio/over_time.py`, `exposure.py`, `premium.py`, `bands.py`, `api/app/operations/` with its router and access rows, `web/src/pages/Operations.tsx` (one route line, one menu line with its permission).

Uses, does not change: `app/events.py` and the `event` table (read only), `app/risk/exposure.py`, `app/property/grades.py`, `web/src/components/ui/chart.tsx` beyond what a new chart kind needs (agreed in its report), `web/src/components/ui/map.tsx`, the models, migrations, enums and permissions.

## Contract it relies on

`event` and its kinds, `submission.completed_at`, `closed_at`, `office_id`, `broker_office`, `exposure` and its neighbours (read), `outcome`, `outcome_line_premium`, `portfolio_target`, `saved_view`; `portfolio:read`, `operations:read`, `config:edit`.

## Found by `m5i-property` (21 November 2026)

- `app/portfolio/book.py` and `app/portfolio/filters.py` still count a premises or building a person removed (DP12) in the premises count, the total insured value and the missing-value test. Read them through `app.property.values.placed` (or `app.measures.present`), as the Property topic and the queue do.
- The insured value at each hazard and crime grade is `app.property.grades.insured_value_by_grade`; the portfolio's exposure views call it, and the map is `web/src/components/ui/map.tsx` (`UsMap`).

## Tests it adds

- Its access rows; a view by named underwriter is refused to roles without the portfolio.
- "Expected by today" on a known date; a period of last quarter across a year's end.
- Indications: a submission indicated then quoted then bound counts once in each of indicated, quoted and bound; one lost after an indication with no quote counts as indicated and not as quoted; the ratios say how many submissions they rest on.
- Every count on every view equals the number of submissions it opens.
- No view adds unlike measures (a test over each exposure route's answer); every cut carries its "unknown".
- Suggested bands are the same for the same view, and a saved view keeps its bands.
- Premium views leave out indicated figures and say how many outcomes lack a line's premium.
- Operations: times between milestones from a table of events; waiting time taken out; an unknown milestone is counted as unknown, never as zero.
- Browser test: "Over time" narrowed to one underwriter; an exposure view with its map; the Operations page opening the submissions behind one figure.

## Report at the end

The local address and what to click (which development user, which submission); screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
