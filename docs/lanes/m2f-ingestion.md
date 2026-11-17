# Lane `m2f-ingestion`: ingestion as one replaceable stage

| | |
|---|---|
| Branch | `m2f-ingestion` (Conductor may prefix it with `kai622-byte/`) |
| Review link | `uw-workbench-m2f`, published on each push; removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | The contract. Its last test, a delivery that reaches "ready for rating", needs `m2a-clearance`, `m2c-triage` and `m2e-handoff` merged, so it is started after them |
| Its link gets the model key | No |
| Cut line if it must split | None needed |

## What the owner will judge

As the administrator, create a sender and copy its key, shown once. Run the command that delivers synthetic submissions: one in each of the five lines arrives without any document being read by the built-in reader. Open the commercial auto one: its vehicles, governing state and limit are there, each value naming the product that delivered it; values that came without a page and quote are marked unevidenced. The deliveries list shows each delivery, its product and version, and what the checks found. A delivery with a wrong key is refused.

## The thin slice

- **The route.** `POST /api/ingestion/deliveries`, signed with the sender's key; the key is stored hashed. The body is stored unchanged before anything else happens. A repeated `external_id` from the same sender is answered with the first result and not taken in twice.
- **The published shape.** `DeliveryIn` from the contract, documented in `docs/contracts/delivery.md` with an example for each line, so an outside product can be checked against it.
- **Landing.** A delivery becomes a submission through the same writer and field schema as the built-in reader: the same checks, except the check of a quote against its page when no page is given. Facts carry `source_type = delivery`, the delivery, the product and its version. A failed check is a finding on the delivery and a flag on the fact; no value is dropped or changed. Documents a delivery carries are stored as originals.
- **Uncertain deliveries** (an unknown broker, an unreadable value) wait for a person with a reason, as emails do.
- **Then the path.** The submission enters "extracted" through `move_stage`, so clearance and triage follow as for any other.
- **The command.** `make deliver` posts the generator's submissions in the new lines to the route, as an outside product would.
- **Senders and deliveries.** A page for the administrator: senders, issue or revoke a key, the list of deliveries with their findings.
- **Seed step.** Creates a sender and delivers a handful of generated submissions through the route's own code.

## Left for depth

Readers for new document types; accuracy work on real documents; checking the shape against a real product (at work).

## Files

| Owns | What for |
|---|---|
| `api/app/ingestion/` | Senders, keys, taking in and landing a delivery |
| `api/app/routers/ingestion.py` | Its routes; one line in `main.py` |
| `api/app/seed/ingestion.py` | Its seed step |
| `api/tests/access/rows_ingestion.py`, `api/tests/test_ingestion*.py` | Its tests |
| `docs/contracts/delivery.md` | The published shape, with examples |
| `synth/uw_synth/deliver.py` | The generator's output in the published shape; the `make deliver` target |
| `web/src/lib/api/ingestion.ts` | Its calls |
| `web/src/pages/Ingestion.tsx` | Senders and deliveries, on the shared table component; one route line in `App.tsx` |

Uses, does not change: `app/intake/apply.py`, `app/intake/checks.py`, `app/extraction/fields.py`, `app/enums.py`, `app/schemas.py`, `app/auth/permissions.py`, the models and migrations. The contract's code has already made the checks and the writer take a delivery as the source of values; if they need more, that is a contract amendment.

## Contract it relies on

`ingestion_sender`, `ingestion_delivery`, `fact.delivery_id`, `document.delivery_id`, `FactSource.delivery`, the field schema of section 4.3; `ingestion:manage`; `SenderOut`, `SenderIn`, `DeliveryOut`, `DeliveryIn`.

## Tests it adds

- Its rows file for who may do what, including the delivery route with no key, a wrong key and a revoked key.
- A delivery in each of the five lines lands with the right records and facts, a property one with its locations and buildings.
- Unevidenced values are marked; a value with a page and quote is checked like a document's.
- A failed check is a finding and a flag, and the value is kept.
- The same `external_id` twice makes one submission.
- The stored body is byte for byte what was sent.
- Browser test, once the other lanes have merged: a fresh delivery in each line is cleared, triaged, reviewed and handed off ready for rating.

## Report at the end

The review link and what to click; screenshots under `.context/`; test results; what Codex found and what was fixed; what was not done.
