# Lane `m5k-hazards`: hazard grades from public sources, with the flood zone, elevation and seismic values beside them

| | |
|---|---|
| Branch | `m5k-hazards` (Conductor may prefix it with `kai622-byte/`) |
| Review link | Reviewed on the stack in this workspace (the Run button). `uw-workbench-m5k` only if the owner asks for it (the workflow run by hand on the branch); removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | The owner has answered the four points at the end of depth contract section 16. If an answer differs from what is proposed there, section 16 is corrected on `main` first |
| Its link gets the model key | No |
| Cut line if it must split | (1) the connector, the mapping, the background fetch and the tests; (2) the three findings and the screen |

A small lane on the property stage's outside source. It owns what `m5i-property` owned of the grades, and nothing else of property. Read `docs/contracts/depth.md` section 16, which is the authority for every decision here (H1 to H15), `docs/screens.md` section 6 and the part of section 12 headed "Hazard and crime grades from public sources", and plan section 14, point 31.

Before starting, the agent reports an estimate of agent time until it next needs the owner and every point where it will stop for the owner, and asks for everything it needs from the owner in that first message (`AGENTS.md`, "Working in lanes").

## What the owner will judge

With `LIVE_HAZARD_GRADES` on in this workspace, open a seeded property submission in review as an underwriter, correct one premises' address to a real public address, and press Refresh on Hazard and crime grades. The topic shows `Working`, then says "Public sources: FEMA National Risk Index, by census tract" with the time; the premises shows the address that was matched, its flood zone, elevation and seismic values; the hazard grades are the Index's; the crime grades say "unknown (no public source)"; a premises whose invented address was not found says so and has no grade. A rule on a grade names the premises it fired on, or says it could not be evaluated where the grade is unknown. A seeded submission that was not touched still shows the stand-in's grades, labelled synthetic. With the setting off, nothing has changed anywhere.

## What it builds

- **The connector** `public-hazards` (H1, H3, H5 to H9): the geocoder, then the Index for the tract, and the mapping of hazards and ratings to grades exactly as section 16 has them after the owner's answers. Check FEMA's own description of "No Rating", "Insufficient Data" and "Not Applicable" before coding the mapping, and say in the report if any means something other than section 16 takes it to mean; change nothing for it.
- **Who answers** (H2, H4): the setting, off by default; with it on, the public services answer a submission when at least one premises is found, and otherwise the stand-in does. The seed and the test suite force it off.
- **The three findings** (H10): flood zone, elevation and seismic design values as `outside_finding` rows under the same result, worded by code.
- **Failure** (H11): one more try; then `failed` for the geocoder or the Index, and a missing finding for the other three. The topic shows the last answer that returned.
- **The background fetch** (H12): through `app/background.py`, committing first, holding no database session while a service is awaited. Safe to ask again.
- **The screen**: where the grades came from, the matched address, unknown said and counted, the findings under their premises, `Working`, and the failed notice.
- **`make hazards-check`** (H14): asks each service once about a public landmark and prints what came back. Not run by `make check` or CI.

Each part is real or absent. The stand-in is not changed.

## Left out

A crime source, any licensed source, coordinates written to the location, a new grade subject (wind, hurricane), bands on the Index's loss rate, and anything of the underwriter agent (section 17).

## Files

| Owns | What for |
|---|---|
| `api/app/outside/public_hazards.py` (new) | The four services and the mapping; the only place that calls them |
| `api/app/outside/location_grades.py` | Choosing who answers; the stand-in itself unchanged |
| `api/app/property/grades.py`, `api/app/routers/property.py`, `api/app/workflow/property.py` | The background fetch, the last answer that returned, the findings in what the topic reads |
| `api/tests/test_public_hazards.py` (new), `api/tests/fixtures/public_hazards/` (new), `api/tests/test_property.py`, its access rows | Its tests and recorded answers |
| `web/src/lib/api/property.ts`, `web/src/pages/submission/property/` | The topic |
| `web/e2e/property.spec.ts` | The stand-in path still passes; no browser test calls a service |
| `scripts/hazards-check.sh` (new) | Behind `make hazards-check` |

One-line additions only: the setting in `api/app/config.py`, the target in the `Makefile`, the line in `.env.example` if the file lists settings. `infra/azure/deploy-review.sh` is not touched: the setting stays off on every link until the owner says otherwise.

Uses, does not change: `app/enums.py`, the models and migrations, `app/auth/permissions.py`, `app/rules/`, `app/guide/`, `app/background.py`, `app/seed/property.py`.

## Contract it relies on

`outside_data_result` (`connector`, `connector_version`, `status`, `payload`, `synthetic`), `outside_finding`, `location_grade`, the grade fields of the rule catalogue; `outside_data:request`; action `request_location_grades`. No migration, no permission, no new action.

## Tests it adds

- The mapping: each of the Index's eight rating values to its grade or to unknown; each hazard to its grade subject; hazards that feed no grade stay in the stored answer.
- A premises found, one not found, and one that matches two places; a submission with none found gets the stand-in, labelled synthetic; the setting off never builds a request.
- An empty answer is asked again once; the geocoder or the Index failing stores `failed` with no grades, and the topic still reads the last answer that returned; a findings service failing leaves the grades and names the service.
- A point with no flood zone says "no flood zone mapped here".
- A rule on a grade fires on real grades and names the premises; a rule on a crime grade could not be evaluated on a result from the public services.
- A grade changed by a fetch raises the attention item on a completed decision that read it, as today.
- Nothing is written to facts or to the location's coordinates.
- Every test replays recorded answers; a test fails if the suite opens a connection to any of the four hosts.

## Report at the end

The local address and what to click (which development user, which submission, which address to type); screenshots under `.context/` of the topic with the public sources and with the stand-in; test results, the browser tests included; what `make hazards-check` printed; what FEMA's description says of the three values that are not ratings; what Codex found and what was fixed; what was not done.
