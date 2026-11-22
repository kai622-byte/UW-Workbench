# The outcome import: the published layout

Depth contract DP8. Outcomes recorded in another system (the CRM, the system of record) reach the workbench as a file in this layout. At work the CRM's own export is mapped to it; the workbench reads nothing else. A person with `outcome:import` loads it on the **Outcome imports** page. The code is `api/app/handoff/imports.py`.

## The file

- A CSV file in UTF-8 (a byte order mark is allowed), at most 5 MB and 20,000 rows.
- The first line names the columns. Columns may come in any order, and any optional column may be left out. A column the layout does not name, or one named twice, refuses the file.
- Dates are `YYYY-MM-DD` and amounts plain ASCII digits; nothing else is read as one.
- One row per outcome. A submission that was quoted and then bound has two rows.
- A blank line is skipped.

| Column | Required | Holds |
|---|---|---|
| `reference` | one of the two ways to match | The submission's reference in the workbench (`SUB-0123`), any case |
| `insured_name` | with `effective_date`, when there is no reference | The insured's legal name. Matched ignoring case and repeated spaces |
| `effective_date` | with `insured_name` | `YYYY-MM-DD` |
| `kind` | yes | `indicated`, `quoted`, `bound`, `lost` or `withdrawn` (any case) |
| `occurred_on` | yes | The date of the outcome, `YYYY-MM-DD`. For `indicated`, the date the indication went out |
| `occurred_at` | no | The time of day, `HH:MM` (24 hours), where the source gives one (DP3), in the organisation's own time zone |
| `premium` | no | The premium exactly as the system reported it; for `indicated`, the indicated figure (required then). Digits, a point and at most two decimals: no thousands separators, no currency |
| `premium_general_liability`, `premium_commercial_auto`, `premium_workers_compensation`, `premium_excess`, `premium_property` | no | The premium of that line, as reported, on a `quoted` or `bound` row. A line left empty is unknown, never zero. The lines are never summed into `premium` nor split from it |
| `source` | no | `import` (the default) or `system_of_record` (any case). A figure from the system of record takes the place of a line premium already held from a person or an import, and the log keeps both |
| `note` | no | Kept with the outcome |

## What happens to a row

1. **Read.** Every row is checked first. If any row cannot be read (a missing required value, an `indicated` row without its figure, a date, time or amount not written as above, an unknown kind or source), the file is refused with each such row's line number in the file (the header is line 1; a record spanning lines is numbered by its last), and **nothing is loaded**.
2. **Stored.** A file that reads is stored once, unchanged. Loading the same bytes again returns the import already held and lands nothing.
3. **Matched.** By `reference` when the row has one (a reference that matches no submission is not tried by name); otherwise by `insured_name` with `effective_date`. Nothing is guessed: a row that matches no submission, or more than one, waits.
4. **Landed.** A matched row lands through the same function a person's outcome uses, so every rule of outcomes holds: outcomes are recorded once the submission is ready for rating; at most one indication, before the quote; one quote; an ending not before its quote or indication; bound, or lost with no indication, brings the quote with it when there is none (lost after an indication with no quote is not a quote). Within one submission the rows land in date order, the indication first, then the quote, then the ending. Each quote's record of what was known (DP14) is marked reconstructed.
5. **Held.** A row whose outcome is already recorded (the same kind on the same date) is counted as held and lands nothing. Only a `system_of_record` row speaks again: its line premiums are reported, and replace the ones from a person or an import. A different ending on a submission already ended is refused, with the reason, for a person to look at.
6. **Waiting.** A row that matched nothing, matched more than one submission, or that the outcome rules refused, is kept on the import with the reason. A person settles each one by giving the submission's reference, which lands it through the same function, or dismisses it with a reason.

The import's status is `unsettled` while a row waits and `loaded` when none does.

## Example

```csv
reference,insured_name,effective_date,kind,occurred_on,occurred_at,premium,premium_general_liability,premium_property,source
SUB-0042,,,quoted,2026-10-02,14:30,18450.00,12000.00,6450.00,import
SUB-0042,,,bound,2026-10-20,,18450.00,12000.00,6450.00,import
,Harbor Lane Bakery LLC,2026-12-01,lost,2026-11-03,,,,,import
SUB-0042,,,bound,2026-10-20,,,12100.00,6350.00,system_of_record
```

The fourth row finds the bound outcome held and, being from the system of record, replaces its two line premiums; the log keeps the earlier figures beside the new ones.
