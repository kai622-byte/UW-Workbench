# Lane `m5n-ofac`: sanctions screening against OFAC's published lists

| | |
|---|---|
| Branch | `m5n-ofac` (Conductor may prefix it with `kai622-byte/`) |
| Review link | Reviewed on the stack in this workspace (the Run button). `uw-workbench-m5n` only if the owner asks for it (the workflow run by hand on the branch); removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | The owner answered the five points at the end of depth contract section 21 on 30 November 2026, each as proposed, and asked for the lane to start the same day |
| Its link gets the model key | No |
| Cut line if it must split | (1) the connector, the copy of the lists, who answers and the tests; (2) screening again on a newer publication, the words and the screen |

A small lane on clearance's outside source. It owns what `m5a-clearance` owned of sanctions screening, and nothing else of clearance. Read `docs/contracts/depth.md` section 21, which is the authority for every decision here (OF1 to OF14) and holds the owner's answers, decision DP6 in section 1, `docs/screens.md` section 7, and plan section 14, point 64. `api/app/outside/public_hazards.py` and section 16 are the pattern for a public source behind a setting.

Before starting, the agent reports an estimate of agent time until it next needs the owner and every point where it will stop for the owner, and asks for everything it needs from the owner in that first message (`AGENTS.md`, "Working in lanes").

## What the owner will judge

With `LIVE_SANCTIONS_LISTS` on in this workspace and the lists downloaded (`make ofac-lists`), open a seeded submission as an underwriter and look at the Clearance topic: the card is headed "OFAC screening" and says "OFAC's SDN and consolidated lists" with the lists' date, the number of names screened and "No possible match". Name a named insured by hand with a name the owner takes from OFAC's list: the file is screened again, the card shows the possible match with the entry's kind, programmes, list and number, the hand-off is held, and the queue's "OFAC" tab counts it. Mark it "Not a match" with a reason and the hand-off is offered again. With the setting off, everything is as it is today except the step's name, and a stand-in result still carries the Synthetic tag.

## What it builds

- **The connector** `ofac-lists` (OF1, OF3, OF12) in `api/app/outside/ofac.py`: the download of the four files, reading them into entries with their alternate names, and nothing else. It touches no database, so no session is held while the service is awaited. First find how the service states a publication's date, and say in the report what it is taken from.
- **The copy of the lists** (OF5, OF6): kept through `app.storage`, one publication under its own date, never changed; the tick's job that downloads once a day for the organisation while the setting is on, asking first for the publication's date where the service states it without the download, and never when a person opens a page; a failed download asked once more, then recorded.
- **Who answers** (OF2, OF6): the setting, off by default; with it on, OFAC's lists answer, and a screening with no copy held is stored as `failed` and counts as not screened. The seed and the test suite force it off. The stand-in itself is not changed.
- **The comparison** (OF4): the one in `app/outside/sanctions.py`, on every name and alternate name, fast enough to run inside clearance (a quick bound before the full ratio; 39 ms a name was measured without care on 30 November 2026).
- **Screening again** (OF7): by the tick, for a file from extracted to in review whose last screening read an older publication or the stand-in; a decided match is not asked again; an open stand-in match is set aside with its reason.
- **What a match holds and shows** (OF8, OF9): the hand-off and not the clearance, as today. The finding's `details` carry the kind, programmes, list, number, the name that matched and the lists' date.
- **The words** (OF10): the card, the tab, the attention item and the log entry, worded by code from the result; `docs/screens.md` section 7 to match.
- **`make ofac-lists`** (OF12): downloads the lists and prints their date and counts. Not run by `make check` or CI.

Each part is real or absent.

## Left out

A licensed list, another government's list, a threshold the CUO sets, OFAC's own scoring, screening brokers or people named in documents, anything after the hand-off, and anything of the underwriter agents.

## Files

| Owns | What for |
|---|---|
| `api/app/outside/ofac.py` (new) | The download and the reading of the files; the only place that calls the service |
| `api/app/outside/sanctions.py` | Choosing who answers, the comparison over a list given to it; the stand-in's list unchanged |
| `api/app/clearance/sanctions.py`, `holds.py`, `queries.py`, `shapes.py`, `schemas.py` | Screening again on a newer publication, the failed screening, the words, what the topic and the queue read |
| `api/tests/test_ofac.py` (new), `api/tests/fixtures/ofac/` (new, invented rows only), `api/tests/test_clearance.py`, `api/tests/access/rows_clearance.py` | Its tests |
| `web/src/lib/api/clearance.ts`, `web/src/pages/submission/clearance-depth.tsx`, `web/src/pages/Clearance.tsx` | The card, the row and the tab |
| `web/e2e/clearance-depth.spec.ts` | The stand-in path under the new words; no browser test calls the service |
| `scripts/ofac-lists.sh` (new) | Behind `make ofac-lists` |
| `docs/screens.md` section 7 | The wireframe's words |

One-line additions only: the setting in `api/app/config.py`, the job in `JOBS` (`api/app/tick/__init__.py`), the target in the `Makefile`, the line in `.env.example`, the comment on the source's line in `api/app/outside/__init__.py`, the action of a failed screening among those that make no event (`api/app/events.py`), the tab's name in `web/e2e/handoff.spec.ts`, in `api/tests/conftest.py` the setting forced off with OFAC's connector under the guard that refuses every request to a public service, and in `api/app/handoff/handoff.py` the hold read again under the hand-off's lock (OF17). `infra/azure/deploy-review.sh` is not touched: the setting stays off on every link until the owner says otherwise.

Uses, does not change: `app/enums.py`, the models and migrations, `app/auth/permissions.py`, `app/storage.py`, `app/workflow/`, `app/agent/`, `synth/`, `app/seed/`.

## Contract it relies on

`outside_data_result` (`connector`, `connector_version`, `status`, `payload`, `synthetic`), `outside_finding` (kind `sanctions_match`, `details`, its resolution), `named_insured` (read); `clearance:resolve`; action `resolve_sanctions_match`; the event `sanctions_screened`. No migration, no permission, no new action.

## Tests it adds

- Reading the files: an entry with alternate names, each kind of entry, both lists, the "-0-" blanks, a malformed row refused by name and not skipped silently.
- A name close to an entry's own name and one close only to an alternate name are each a possible match that says which name matched; a name under 88% is none.
- The setting off never builds a request and the stand-in answers, labelled synthetic; the setting on with a copy held answers from OFAC's lists, not synthetic; with no copy held the screening is `failed`, the file counts as not screened and the hand-off is held.
- A failed download is asked once more, then recorded; the copy held goes on answering.
- A newer publication screens an open file again and leaves a handed-off file alone; a decided match is not asked again; an open stand-in match is set aside with its reason.
- The attention item and the log entry name the list that answered.
- No sanctions match reaches an agent's tool (the existing bound still holds).
- A test fails if the suite opens a connection to the service's hosts, and one fails if a fixture holds a row of the real lists (the fixtures' names are checked against the invented ones).
- Browser test: the card and the tab under the new words on the stand-in path, a match decided.

## Report at the end

The local address and what to click (which development user, which submission, how to switch the setting on); screenshots under `.context/` of the card with OFAC's lists and with the stand-in; test results, the browser tests included; what `make ofac-lists` printed; where the publication's date is taken from; how long a screening of one file took; what Codex found and what was fixed; what was not done.
