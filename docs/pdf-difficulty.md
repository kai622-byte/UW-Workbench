# PDF difficulty ranks for intake

These ranks are guidance for manual review, and Workbench does not assign or track them automatically.

## Owner's rubric

| Rank | PDF Type | Characteristics | Main Extraction Hurdles |
| --- | --- | --- | --- |
| **1. Easiest** | **Clean Digital / Native Text PDFs** | Generated directly from software (Word, Google Docs, ERP systems). Contains selectable text and clean fonts. | Minimal; mostly dealing with multi-column reading order or page headers/footers. |
| **2. Easy-Moderate** | **Structured Forms & Invoices** | Digital PDFs with fixed layouts, key-value pairs, and simple borders (e.g., standard tax forms, receipts). | Preserving spatial relationships (matching labels to values) rather than reading straight across. |
| **3. Moderate** | **Complex Tables & Multi-Column Layouts** | Financial statements, academic papers, or catalogs with nested tables, merged cells, and charts. | Maintaining row/column alignment and preventing text from bleeding across columns. |
| **4. Hard** | **Clean Scanned PDFs** | Physical documents scanned at high resolution (300+ DPI) with straight alignment and typed text. | Requires OCR; susceptible to minor character confusion (e.g., `0` vs `O`, `1` vs `l`). |
| **5. Hardest** | **Degraded, Skewed, or Handwritten PDFs** | Low-DPI scans, skewed pages, watermarks, stamps, checkboxes, or cursive handwriting. | High OCR error rates, layout breakage, and difficulty distinguishing noise from actual characters. |

## Local conventions for manual audits

**Classify before looking at results.** Set the target fields first. Record the family (document type) by primary purpose. A claims experience report is a loss run. An application with schedules stays an application. Neither type nor layout name determines rank.

Inspect every page. Give it the **highest rank that applies to any required detail**. The hardest such page sets the file rank. Record page numbers, evidence and uncertainty.

Skip pages without target fields, even if scanned. These include blank pages, empty covers, boilerplate and signature-only or declaration-only pages. Count PDFs with no applicable pages, unreadable PDFs (give reasons) and non-PDF inputs separately. Leave all three unranked.

- **Ranks 1 and 2.** Continuous digital text is rank 1. Matching labels to values is rank 2, with or without boxes. Repeated blocks with their own labels need no shared headings. One complete row mapping directly to its headings also stays at 2.
- **Rank 3.** Choose 3 if you must align multiple rows, rely on column position to interpret blanks in even a single row, or follow a claim or policy across a page break without repeated labels.
- **Ranks 4 and 5.** A scan remains a scan even with selectable OCR text. Use 4 for a clean, straight, typed scan at 300+ DPI. Use 5 for low resolution, degradation, skew, required handwriting or ambiguous checkboxes. Stamps and watermarks count as 5 when they obscure target fields. Clear ticks, printed signature lines and decorative marks alone do not raise the rank.

## Examples from the synthetic book

The 20 December 2026 local audit used generator 0.7.0, seed `20261114`, as of 18 December 2026. All 13 stored PDFs had native text. There were no scans or fresh extraction runs. Prefilled values and replayed answers cannot validate fresh intake.

- **Cinderford application (`SUB-2026-00059`), rank 3.** Page 1 is rank 2. The named insured and premises tables each have one complete row. Page 2 requires aligning 14 exposure rows, so it sets the file rank.
- **Cinderford loss run (same submission), rank 2.** Borderline, medium confidence. Despite the columns, each claim on pages 1 and 2 repeats "Net paid" and "Outstanding" beside its amounts.
- **Harrowgate loss run (`SUB-2026-00041`), rank 3.** On page 1, match paid and reserve amounts to claims and repeated subtotals to policy periods. The term starting February 2023 is absent (unknown). The February 2025 term explicitly reports zero claims.

## Investigate an accuracy drop

1. **Match the samples.** Record dates and versions of the data, reader, model and prompt. Compare one route at a time, keeping fresh intake separate from replay. Use the same fields and scoring rules. For each document type and rank, count eligible files, failures at each stage (classification, extraction, checks) and unmeasured files with reasons.
2. **Count labelled values.** Check fresh intake against a verified answer key. File counts show coverage. Group accuracy is total correct divided by total labelled on measured files. Count wrong values and omissions separately. Both reduce accuracy. Report extras and duplicates outside the denominator.
3. **Test the mix.** Flag new, missing and small groups. Use only groups with measured labels in both samples. Compute both observed rates from those totals. Predict the later rate by summing **earlier group accuracy × later share of labelled values** across these groups. Shares must total 100% within this set. Compare the prediction with the earlier rate for the mix effect and with the later rate for the net change within groups.
4. **Trace the errors.** Files can change within a group. All five seeded applications ranked 3, so rank alone cannot reveal a shift towards longer schedules. Compare the same PDFs across versions where possible. Find the first stage that differs. Look for paid and reserve amounts from different claims, a field mapped to the wrong location, missing rows and subtotals counted twice.

**Mix example.** Suppose rank 2 and 3 loss runs score 100% and 80% on equal numbers of labelled values, or 90% overall. If their later shares of labels are 25% and 75%, unchanged rates predict 85%. The mix explains five percentage points. A later observed rate of 82% leaves a net drop of three points within groups.

**Using evaluation reports.** `make eval` saves reports without ranks or PDFs. For the default set, use `uw_evals.dataset.build().documents` with the generator version, seed, date and submission count in `report.json` under `meta`. Open each PDF from its `data` bytes and rank it before reading scores.

Pair the full list, including spreadsheets, by position with one provider's entries under `providers`. Filenames can repeat. Verify the length and each `filename`, `kind` and `layout` before filtering. For measured PDFs (`measured` is true), sum the `fields` counts (`labelled`, `correct`, `wrong`, `missing`, `extra`) per group.
