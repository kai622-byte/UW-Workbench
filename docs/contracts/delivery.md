# The published shape of a delivery

An outside ingestion product delivers a submission to the workbench as structured data (plan section 9a). This document is what such a product is checked against. The shape is `DeliveryIn` in `api/app/schemas.py`; the route is `POST /api/ingestion/deliveries`; the code that takes a delivery in and lands it is `api/app/ingestion/`. Everything named here is synthetic.

## The route

```
POST /api/ingestion/deliveries
Content-Type: application/json
X-Workbench-Sender-Key: wbk_1a2b3c4d_...
```

- **The key.** The administrator creates a sender on the Ingestion page and copies its key, which is shown once. The workbench stores only its hash. The key travels in `X-Workbench-Sender-Key`, never in `Authorization`, which belongs to Azure's sign-in layer in front of a deployment. Issuing a new key or revoking it stops the old one at once. No session is needed or read.
- **Size.** At most 40 MB, documents included.

| Answer | When |
|---|---|
| `201 Created`, a `DeliveryOut` | The delivery was stored and taken in. Its `status` says how far it went |
| `200 OK`, the first `DeliveryOut` | The same sender already delivered this `external_id`. Nothing is taken in twice, whatever the body says the second time |
| `401` | No key, a key the workbench does not know, or a revoked key. Nothing is stored |
| `413` | The body is larger than 40 MB |
| `422` | The body is not a delivery in this shape (not JSON, a required part missing, a `product_version` over 100 characters), or it names a `product` other than the one its sender's key was issued for. Nothing is stored; `detail` says what is wrong |

`DeliveryOut` is `id`, `external_id`, `product`, `product_version`, `received_at`, `status`, `findings`, `error`, `value_count` and `submission_id`. The `status` is one of:

| Status | Meaning |
|---|---|
| `processed` | Landed as a submission (`submission_id`), which entered "extracted" and goes on to clearance and triage like any other |
| `received` | Stored, and waiting for a person: the broker contact it names is not known (`error` says so). A person places it with a broker and takes it in again |
| `rejected` | Stored, but no submission can be opened from it: it gives no readable insured name. Deliver it again, corrected, under a new `external_id` |
| `failed` | Stored, but landing it failed (`error` says why). A person can take it in again |

## The body

| Part | Type | |
|---|---|---|
| `external_id` | text, 1 to 200 | The sender's own reference for the delivery. A repeat from the same sender is answered with the first result |
| `product` | text, 1 to 200 | The product that read the documents: the one the sender's key was issued for (letter case aside). Every value is recorded as delivered by it |
| `product_version` | text or null | Its version, recorded with every value |
| `broker` | `{ "name", "email" }` | The broker's contact. The email finds the broker: a known producer's address, or else the broker's email domain. If it finds none, or more than one broker, the delivery waits for a person |
| `documents` | list, optional | The originals the product read, each `{ "name", "content_type", "content_base64" }`. Stored unchanged as the submission's documents. Names are unique within a delivery |
| `values` | list | Each `{ "path", "value", "evidence"? }` |

Each value:

- **`path`** is a field of the workbench's schema, `api/app/extraction/fields.py`: `insured.legal_name`, `submission.lines`, `coverage.<line>.<field>`, `locations[i].street`, `buildings[i].building_value`, `claims[i].paid`, `vehicles[i].vehicle_type`, and the rest. A field the configuration owner added is `custom.<key>` or `custom.<line>.<key>`. A path the schema does not have is reported, not stored. A path given twice keeps the first.
- **The depth contract's paths** (`docs/contracts/depth.md` 4.3 and `docs/exposure-research.md` 6.3), the same as the built-in reader fills: `exposures[i].line`, `.class_code`, `.class_description`, `.state`, `.location_number`, `.measure`, `.unit_label`, `.amount` (one measure of one line; `.exposure_basis` and `.exposure_amount` are gone, and a row with no line is general liability); `exposure_periods[i].line`, `.measure`, `.period_start`, `.period_end`, `.amount`, `.kind` (an earlier year, only where a figure was given); `vehicles[i].unit`, `.business_use`, `.garaging_state`, `.total_value`; `vehicle_list[i].vin`, `.model_year`, `.make`, `.model` (as printed; depth contract 14), `.vehicle_type`, `.truck_size`, `.unit` (one vehicle by its identification number: its model year is read by code from a well-formed number, and the last three only place it in its group); `underlying[i].line`, `.description`, `.carrier`, `.period_start`, `.period_end`, `.limit_each`, `.limit_aggregate`, `.premium` (the premium as reported, never calculated with); `coverage.excess.attachment_point`; `named_insureds[i].name`, `.relation`, `.operations`, `.state`, `.tax_id` (a name other than the insured's needs its relation: none is guessed); `broker.office` and `broker.retailer` (matched by name to a known office or broker, else left for a person); `loss_periods[i].valuation_date`; `buildings[i].roof_year`. A delivery whose values cite `named_insureds` or `vehicle_list` documents them as a schedule of named insureds or of vehicles.
- **`value`** is read as the field's type, as the built-in reader's values are: money as a string or number (`"1000000"`, `"$1,000,000"`), dates as ISO dates or as printed, lines and choices by their key or their words (`"commercial_auto"`, `"trucks"`), integers and booleans.
- **`evidence`**, optional: `{ "document", "page" or "cell", "quote" }`. `document` is the `name` of one of the delivery's documents; `page` counts from 1 in a PDF; `cell` is `"Sheet!B7"` in a workbook; `quote` is the text as it stands there (for a cell, what the cell holds, not its display format).

**What happens to the values.** The workbench does to a delivery what it does to its own reader's output (plan section 9a):

- A value with evidence is checked against its document: the quote must be on the stated page or in the stated cell, and a number must show in its quote. One that is not found is kept, flagged "the quoted text was not found", and counted as a failed check.
- A value without evidence is stored, marked **unevidenced** ("No source given" on screen). The check of a quote against its page is the one check it cannot have.
- A value that cannot be read as its field's type (`"five million"` for a limit) or held by its column (`NaN`, `1e20`, a state that is not one of the fifty states or DC by its two-letter code: territories are refused), or a record the writer cannot store (a vehicle group with no count), is not stored. The delivery records why, and the submission waits for a person with the reason. A value that can be held but is out of range (a negative number of employees) is stored and flagged, except a protection class outside 1 to 10 and a vehicle group count below 1, which their columns cannot hold and which wait for a person; and a negative paid or reserved amount is stored and flagged for data quality (depth contract section 13).
- Loss-run claims are added up against their totals, a statement of values against its total, and the documents are compared with one another (the named insured, the carrier, the premises), as for an email's documents.
- Every value of a record (the insured, the submission, a line's coverage, a location, building, claim, policy period or vehicle group, an added field) becomes a proposed fact naming the delivery, the product and its version, and the document and page or cell if it gave one. A person confirms or corrects it on the review screen, as for any other value. Values that exist only to be checked against (a statement of values' or a loss run's printed totals and headings, `sov.*` and `loss_run.*`) are used by the checks and not stored as facts, as with the built-in reader.

`findings` lists what the checks found: each `{ "code", "severity", "message", "fields", "document" }`, where `document` is the delivered document the values came from, or null for values sent without one.

**What a delivery opens.** A new submission for the broker, named by `insured.legal_name`, with the lines in `submission.lines`. If it gives no lines, the lines its values speak of (a `coverage.<line>` value, vehicles for commercial auto, buildings for property), or general liability, said so on the submission. Delivering to a submission that already exists is not part of this shape yet.

## Examples

One for each line. They are trimmed: a real delivery carries every value the product read, and `content_base64` holds the whole file. `make deliver` posts complete ones, generated by `synth/uw_synth/deliver.py`.

### General liability, with its documents and evidence

```json
{
  "external_id": "synthetic-20261114-20261116-SUB-2026-00104",
  "product": "Synthetic delivery generator",
  "product_version": "0.4.0",
  "broker": { "name": "Darius Balogun", "email": "darius.balogun@fathom-brokers.example" },
  "documents": [
    {
      "name": "elkwater_heating_air_group_llc_application.pdf",
      "content_type": "application/pdf",
      "content_base64": "JVBERi0xLjQKJ..."
    },
    {
      "name": "elkwater_heating_air_group_llc_loss_runs.pdf",
      "content_type": "application/pdf",
      "content_base64": "JVBERi0xLjQKJ..."
    }
  ],
  "values": [
    {
      "path": "insured.legal_name",
      "value": "Elkwater Heating & Air Group LLC",
      "evidence": { "document": "elkwater_heating_air_group_llc_application.pdf", "page": 1, "quote": "Elkwater Heating & Air Group LLC" }
    },
    {
      "path": "insured.sic_code",
      "value": "1711",
      "evidence": { "document": "elkwater_heating_air_group_llc_application.pdf", "page": 1, "quote": "1711" }
    },
    {
      "path": "submission.lines",
      "value": ["general_liability"],
      "evidence": { "document": "elkwater_heating_air_group_llc_application.pdf", "page": 1, "quote": "General liability" }
    },
    {
      "path": "submission.effective_date",
      "value": "2027-01-09",
      "evidence": { "document": "elkwater_heating_air_group_llc_application.pdf", "page": 1, "quote": "January 9, 2027" }
    },
    {
      "path": "coverage.general_liability.governing_state",
      "value": "OR",
      "evidence": { "document": "elkwater_heating_air_group_llc_application.pdf", "page": 1, "quote": "OR" }
    },
    {
      "path": "coverage.general_liability.each_occurrence",
      "value": "1000000",
      "evidence": { "document": "elkwater_heating_air_group_llc_application.pdf", "page": 2, "quote": "$1,000,000" }
    },
    {
      "path": "claims[0].paid",
      "value": "12400",
      "evidence": { "document": "elkwater_heating_air_group_llc_loss_runs.pdf", "page": 1, "quote": "12,400.00" }
    }
  ]
}
```

### Commercial auto: the vehicles, governing state and limit without evidence

No document the workbench reads carries these, so a product sends them as it has them; each is marked unevidenced.

```json
{
  "external_id": "synthetic-20261114-20261116-SUB-2026-00128",
  "product": "Synthetic delivery generator",
  "product_version": "0.4.0",
  "broker": { "name": "Darius Szymanski", "email": "darius.szymanski@lodestar-brokers.example" },
  "values": [
    { "path": "insured.legal_name", "value": "Foxglove Event Hall Ltd." },
    { "path": "insured.street", "value": "2210 Millrace Rd" },
    { "path": "insured.city", "value": "Boise" },
    { "path": "insured.state", "value": "ID" },
    { "path": "insured.postal_code", "value": "83702" },
    { "path": "submission.lines", "value": ["general_liability", "commercial_auto"] },
    { "path": "submission.effective_date", "value": "2027-01-02" },
    { "path": "coverage.commercial_auto.governing_state", "value": "ID" },
    { "path": "coverage.commercial_auto.liability_limit", "value": "1000000" },
    { "path": "vehicles[0].vehicle_type", "value": "trucks_tractors_trailers" },
    { "path": "vehicles[0].truck_size", "value": "heavy" },
    { "path": "vehicles[0].radius", "value": "intermediate" },
    { "path": "vehicles[0].count", "value": 6 },
    { "path": "vehicles[1].vehicle_type", "value": "private_passenger" },
    { "path": "vehicles[1].radius", "value": "local" },
    { "path": "vehicles[1].count", "value": 2 }
  ]
}
```

### Workers compensation

```json
{
  "external_id": "synthetic-20261114-20261116-SUB-2026-00118",
  "product": "Synthetic delivery generator",
  "product_version": "0.4.0",
  "broker": { "name": "Odette Ibarra", "email": "odette.ibarra@kingsmere-brokers.example" },
  "values": [
    { "path": "insured.legal_name", "value": "Cinderford Mechanical Corp." },
    { "path": "insured.annual_payroll", "value": "1840000" },
    { "path": "insured.employees", "value": 31 },
    { "path": "submission.lines", "value": ["general_liability", "workers_compensation", "excess"] },
    { "path": "submission.effective_date", "value": "2027-01-15" },
    { "path": "coverage.workers_compensation.governing_state", "value": "PA" },
    { "path": "coverage.workers_compensation.employers_liability_limit", "value": "1000000" },
    { "path": "loss_periods[0].line", "value": "workers_compensation" },
    { "path": "loss_periods[0].period_start", "value": "2022-01-15" },
    { "path": "loss_periods[0].period_end", "value": "2023-01-15" },
    { "path": "loss_periods[0].carrier", "value": "Orchard & Vane Insurance" }
  ]
}
```

### Excess

A value for `coverage.excess.limit` puts the excess line on the submission.

```json
{
  "external_id": "synthetic-20261114-20261116-SUB-2026-00101",
  "product": "Synthetic delivery generator",
  "product_version": "0.4.0",
  "broker": { "name": "Jorge Quillen", "email": "jorge.quillen@greywether-brokers.example" },
  "values": [
    { "path": "insured.legal_name", "value": "Copperleaf Kitchen Ltd." },
    { "path": "submission.lines", "value": ["general_liability", "excess"] },
    { "path": "submission.effective_date", "value": "2027-01-04" },
    { "path": "coverage.excess.governing_state", "value": "WA" },
    { "path": "coverage.excess.limit", "value": "5000000" }
  ]
}
```

### Property, with a statement of values cited by cell

```json
{
  "external_id": "synthetic-20261114-20261116-SUB-2026-00102",
  "product": "Synthetic delivery generator",
  "product_version": "0.4.0",
  "broker": { "name": "Odette Ibarra", "email": "odette.ibarra@kingsmere-brokers.example" },
  "documents": [
    {
      "name": "yarrowdale_assurance_partners_llc_statement_of_values.xlsx",
      "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      "content_base64": "UEsDBBQAAAAI..."
    }
  ],
  "values": [
    { "path": "insured.legal_name", "value": "Yarrowdale Assurance Partners LLC" },
    { "path": "submission.lines", "value": ["property"] },
    { "path": "coverage.property.governing_state", "value": "NY" },
    {
      "path": "buildings[0].location_number",
      "value": 1,
      "evidence": { "document": "yarrowdale_assurance_partners_llc_statement_of_values.xlsx", "cell": "Schedule!A6", "quote": "1" }
    },
    {
      "path": "buildings[0].building_number",
      "value": 1,
      "evidence": { "document": "yarrowdale_assurance_partners_llc_statement_of_values.xlsx", "cell": "Schedule!B6", "quote": "1" }
    },
    {
      "path": "buildings[0].street",
      "value": "3967 Tannery St",
      "evidence": { "document": "yarrowdale_assurance_partners_llc_statement_of_values.xlsx", "cell": "Schedule!C6", "quote": "3967 Tannery St" }
    },
    {
      "path": "buildings[0].construction_type",
      "value": "masonry_non_combustible",
      "evidence": { "document": "yarrowdale_assurance_partners_llc_statement_of_values.xlsx", "cell": "Schedule!H6", "quote": "MNC" }
    },
    {
      "path": "buildings[0].building_value",
      "value": "1535000",
      "evidence": { "document": "yarrowdale_assurance_partners_llc_statement_of_values.xlsx", "cell": "Schedule!N6", "quote": "1535000" }
    }
  ]
}
```

## The expiring premium (depth contract section 20)

A delivery may give the expiring premium of a requested line: `coverage.<line>.expiring_premium`, an amount of money, for any of the five lines, exactly as the submission reports it. It is optional, has no minimum and is never flagged. A delivery cannot mark a value as estimated: only a person does that, in the workbench. A value sent with `estimated` lands unmarked, and the delivery carries a finding that says so. The workbench uses the figure only to weigh the lines in the average of their appetite tiers.

## Trying it

```sh
make deliver KEY=wbk_...                          # five deliveries to this workspace's API
make deliver KEY=wbk_... BATCH=2                  # five more, different submissions
make deliver KEY=wbk_... URL=https://<link>       # a review link, through its sign-in layer
```

Against a review link the command asks the Azure CLI for a token for the link's sign-in layer. The first time, sign in for it with `az login --scope api://<GATE_CLIENT_ID>/.default` (the command prints the exact line).
