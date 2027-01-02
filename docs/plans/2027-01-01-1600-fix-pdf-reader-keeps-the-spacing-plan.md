---
title: The PDF reader keeps the spacing on a safe pypdf - Plan
type: fix
date: 2027-01-01
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# The PDF reader keeps the spacing on a safe pypdf - Plan

**Base:** `main` at `9fbfbf8a47774afa651832c7a95d0393ef7f639f`. The whole change is drafted as a patch that the coder gets with the work order. What is called "tried" below was run with that draft, not assumed.

## Goal Capsule

- **Objective:** The workbench reads PDFs with pypdf 7.4.2, which has the fix for GHSA-vxwm-8m4v-3m2w, and every page text keeps the spaces and line breaks it has today.
- **Means:** One new module, `api/app/pdf_text.py`. It works out each space and each line break by pypdf 7.1.0's own steps, inside 7.4.2's reading of a page (KTD2).
- **Authority:** `AGENTS.md`, then this plan.
- **Stop and ask** if a page text of a sample document or a saved model answer changes, if an existing test would need another expectation, if something pypdf shares would have to be changed, or before the app code passes 300 added lines. None is expected.
- **Profile:** one pull request, API only, no migration, no route, no permission, no screen. About 260 added and 10 removed lines of app code, 30 of them a licence notice. About 1,580 lines of tests and one recorded file of 410 lines.

## Product Contract

### Problem Frame

`main` reads PDFs with pypdf 7.1.0. A small crafted PDF can make that version fill the memory (GHSA-vxwm-8m4v-3m2w); 7.2.0 and later refuse it.

A plain update is not safe. Later versions decide differently where a space or a new line belongs, so two cells of a table can run together: drivers "12" and units "5" become "125". Stored page text is also compared exactly with a fresh reading of the file, so every document stored before would be reported as incomplete.

Sums that only look like 7.1.0's are not enough either. A gap that lies exactly at the limit gets its space or loses it by the last binary digit of a number.

### Requirements

**The text**

- R1. Every space and every line break is where pypdf 7.1.0 puts it, also for a gap exactly at the limit.
- R2. Every number behind such a decision is the same to the last bit as in 7.1.0: the width of each letter, the default width, which code is the space and its width, the size, the positions, the sum and the limit.
- R3. The letters are 7.4.2's. They differ from 7.1.0's only in the cases under "Letters that differ".

**The readers**

- R4. All four readers take page text from `page_text` and from nowhere else: intake, "Check source coverage", the appetite guide and the agents' web reader.
- R5. A damaged page is an answer and never a server error, in all four.
- R6. Nothing that pypdf shares is changed. Which forms are read, how often, and every limit stay pypdf's own. A page is left as it was found.
- R7. The two crafted files of the advisory's kind are refused with less than 50 MB of memory.

**What exists already**

- R8. A page stored before the change counts as complete after it, and the other way round after going back. The exceptions are those of R3.
- R9. Every saved model answer is found again. Nothing is recorded anew.

### Letters that differ

Here 7.4.2 reads other letters than 7.1.0. The spacing is 7.1.0's in all of them. None occurs in a sample document, nor in the 63 readable files among the 73 real PDFs in pypdf's source archive (the other 10 need a password).

| The font | 7.1.0 | Now |
|---|---|---|
| A code is missing from its `/ToUnicode` map | the bare code | the right letter |
| Type 1 with its own program, whose inner table disagrees with the PDF's encoding | the inner table's letter | the letter the page shows |
| The same, with an inner table 7.1.0 could not read (`dup 33/space put`) | the bare code | the right letter |
| A letter name that stands for two letters (Hebrew) | one order | the other order |

Only a font broken by hand does the following: unknown letter names give the name itself ("/g1"); wrong `/Differences` entries, a default width that is no number, a second descendant font or a `/Subtype` that is no name no longer stop the page; a width written as text leaves the page unread, as today.

### A wrong number that main reads

In the second row of the table `main` can read a wrong number: the page shows "Power units: 15" and the text says 16. It takes a Type 1 font that carries its own program, has no `/ToUnicode` map, and whose inner table gives a digit's code to another digit than the PDF's encoding does. 8 of the 63 readable real PDFs have fonts that differ in this way, but only at codes that none of their pages uses, and none of those is a digit. The new version reads what the page shows. `test_a_figure_is_read_as_the_page_shows_it_and_one_stored_wrong_is_reported` fails on `main` and passes with the change.

### Pages stored before

A stored page keeps its old letter until the file is read anew from a new upload; "Read again" on an email does not touch page text. "Check source coverage" reports such a page as incomplete and says to check the original. The values in the file are read from the PDF itself, not from the page text; the page text serves the evidence check, the playbook check and the agents.

Known limit: in an installed copy the AI review of a file is refused while one of its stored pages is incomplete, so such an old letter stops it; no sample document and none of the 63 readable real PDFs has one. The way out is to delete the email in Intake, with a reason, and upload it again (uploading alone only finds the stored email); if that email opened the file, the file starts again from the upload, and an email under a retention hold or behind a recorded outcome cannot be deleted.

### Scope Boundaries

- No stored page is rewritten and no job reads old files again.
- No new limit on pages or reading time.
- The tests of the sample writer (`synth/tests`) keep reading with plain pypdf: they test the writer, not our reader.

## Planning Contract

### Key Technical Decisions

- KTD1. **pypdf 7.4.2.** It is the newest release (December 19, 2026) and contains the fix. `api/pyproject.toml` asks for `>=7.4.2`, `infra/databricks/pyproject.toml` for `==7.4.2`, and both lock files name it. The module uses names private to pypdf, so an update of pypdf is a change of its own, with the proof run again. A version that lacks one of these names fails at once in the tests.
- KTD2. **7.1.0's own lines, not sums with the same meaning.** `_Lines` inherits from 7.4.2's `TextExtraction` and replaces the steps that add widths, take the limit and compare a move. Each sum stands in 7.1.0's order, with its divisions and multiplications. Repairing single sums was tried before and left rounding faults twice.
- KTD3. **The font's widths too.** `_as_before` gives each font the widths, the default width, the space and the space's width that 7.1.0 gave it. 7.4.2 builds these fonts anew for each page or form, so nothing shared changes. For a Type 1 font with its own program this needs the inner table: 7.1.0 took from it which code is the space. The program is read without being kept in memory.
- KTD4. **The letters stay 7.4.2's.** Putting back 7.1.0's letters would bring back wrong numbers.
- KTD5. **The guide answers every reading error the same way.** pypdf raises more kinds than the three the guide expected (a `TypeError` or an `OverflowError` from a damaged font). It now catches `Exception` and says "The PDF could not be read", as its Excel branch and the other three readers already do.
- KTD6. **A lasting test needs 7.1.0's numbers, not 7.1.0.** They are recorded once in `api/tests/fixtures/pdf-limits.json`.
- KTD7. **The licence.** pypdf is under the 3-clause BSD licence. It asks that the copyright notice, the conditions and the disclaimer stay with the source and go with what is delivered, and that the authors' names are not used for advertising. The full notice stands at the head of `pdf_text.py`, and the images ship that file.

### Where each number comes from

| Number | 7.4.2 alone | Here, as in 7.1.0 |
|---|---|---|
| Limit for a space | another formula, compared only when text follows | font size × half the space's width; right after a change of font the smaller of the old and new limit; compared at every move |
| Limit inside a `TJ` | another | half the space's width × 0.95 |
| Width of a text | other order of the sum; word spacing and horizontal scaling count | letters' widths × size + 1000 × letter spacing × number of letters; the other two do not count |
| Number of letters | by its own encoding | by 7.1.0's encoding: one code can give several letters |
| Font widths, default width, the space | other rules for Type 3, for fonts without widths and for Type 1 with a program | `_as_before` |
| Positions and matrices | the same bits | taken from pypdf |

### What changed on main since the first draft

`coverage.py` and `text.py` read text files through the new `decoded`; the PDF lines beside it are unchanged. No new caller of `extract_text` has come into `api/app`. If `main` moves again, look at the import lines of `coverage.py` first and run `test_every_reader_takes_page_text_from_one_place`.

### Files in the folders that are kept closed

| File | Why |
|---|---|
| `api/tests/fixtures/pdf-limits.json` (new, 51 KB) | 400 rows with the exact number at which pypdf 7.1.0 parts two texts |
| `infra/databricks/pyproject.toml` | the version of pypdf, one line |
| `infra/databricks/uv.lock` | that version and its checksums, four lines |

## Implementation Units

### U1. The reader

- **Goal:** R1, R2, R3, R6.
- **Files:** `api/app/pdf_text.py` (new), `api/tests/test_pdf_text.py` (new).
- **Approach:** As drafted: `_Lines`, `_as_before`, `_own_letters`, and `_Reader`, which runs pypdf's own function with its own set of names so that other code and other threads read as before. Keep every sum as it is written.
- **Test scenarios:** 46 made pages, each with the text the real 7.1.0 reads, for every step in the table above. Two threads, one reading here and one plainly, each get their own answer. A form pypdf skips is never read. Memory that runs out at any line of the module is raised, and the page is as it was found. A font's program does not stay in memory.
- **Verification:** `uv run pytest api/tests/test_pdf_text.py`.

### U2. The four readers

- **Goal:** R4, R5, R7, R8.
- **Files:** `api/app/intake/text.py`, `api/app/intake/coverage.py`, `api/app/guide/passages.py`, `api/app/agent/pdf.py`; tests in `api/tests/test_damaged_files.py` and `api/tests/test_source_coverage.py`.
- **Approach:** `page_text(page)` in place of `page.extract_text() or ""`. In the guide also KTD5.
- **Test scenarios:** Five kinds of error and a width written as text: intake gives no text, the report says "failed", the agents' reader says unread, the guide answers that the PDF could not be read. Both crafted files are refused within 50 MB. A page stored by 7.1.0 is complete, and partial once a space is missing. The page that shows 15 reads 15.
- **Existing tests:** none gets another expectation. The two files above get new tests and the imports for them.

### U3. The version

- **Goal:** R7, KTD1.
- **Files:** `api/pyproject.toml`, `uv.lock`, `infra/databricks/pyproject.toml`, `infra/databricks/uv.lock`.
- **Approach:** Take the lock files from the draft if `main` has not changed them; otherwise make them again with `uv lock` in both folders. Only pypdf's entries may change.
- **Verification:** `uv lock --check`, `uv lock --check --project infra/databricks`, `make audit`.

### U4. The exact limits

- **Goal:** R1, KTD6.
- **Files:** `api/tests/pdf_limits.py` (new), `api/tests/fixtures/pdf-limits.json` (new).
- **Approach:** Each row shows some text, moves by a number and shows a "5". The script lets the real 7.1.0 read a row again and again and halves the distance until two neighbouring floating point numbers are left: at the lower one it joins the texts, at the upper one it parts them. The upper one is recorded. There are 100 rows each for a space, a space after another font, a space inside a `TJ` and a new line. The test reads each row at both numbers, so a fault in the last digit fails. The rows use only turns and scales whose sums are exact on every computer.
- **Making the file again:** `uv run --with pypdf==7.1.0 python api/tests/pdf_limits.py`, about 15 seconds; it gives the same file byte for byte. Nothing stays installed.
- **Verification:** the limits test, under a second; all of `test_pdf_text.py` takes about 8 seconds in one process.

## Verification Contract

Before the pull request: `make check`, then the proof. The proof compares a real 7.1.0 with the new code and comes with the draft; the coder runs it once on the finished branch. After the pull request: one full run on GitHub. No browser test is new.

### The proof

| What | Result when tried |
|---|---|
| Decisions compared, every number bit for bit | 4,160,417 on 27,218 pages: all sample documents, 73 real PDFs, 247 made font files covering every kind of font, random pages, shuffled pages, pages made at the limit |
| Of these exactly at the limit | 27,611 spaces, 2,747 spaces inside a `TJ`, 45,232 line breaks |
| Besides these, within 64 units of the last digit | 43,898, 5,057 and 5,203 |
| Pages on which any number differs | 0 |
| Pages with other letters | 9, all made by hand, as under "Letters that differ" |
| Files stored by one version and checked by the other, both ways | 533 files; only those 9 answer differently |
| Saved model answers, replayed | 147 of 147 found; the accuracy reports are byte for byte the same |
| Seeded database before and after | 93 tables, 51,916 rows, no difference |
| The two crafted files | refused, at most 29 MB |
| Time | faster than today: a page of 40,000 cells in 0.54 s, before 0.83 s |

As a control the same comparison was run with plain 7.4.2 and with an earlier repair of single sums. It finds both wrong.

### Faults to try

Each was put in alone and made a test fail, 43 of 43:

- **Sums:** the width added in another order; the size multiplied in letter by letter; the limit divided and multiplied back; the limit divided by 1000 first; the `TJ` limit as "a space less a twentieth", as 0.9, or as "over" instead of "at least".
- **The change of font:** the old limit forgotten, used alone, never given up, or taken with no text before it; another limit before any font.
- **What counts:** word spacing; horizontal scaling; letter spacing once for each code; letters counted by pypdf's encoding; the added space counted as width; the height not kept.
- **When it compares:** not at `Td`, `Tm`, `T*` or `Tj`; a `TJ` that looks only at the text since the last font, or adds a second space.
- **The font:** the space as wide as any letter; another width for a font without a space; pypdf's widths for Type 3; no widths for a standard font; a default width by reference or below zero passed over; no `/MissingWidth`; no `/DW`; widths for a font that gives no letters; the inner table not read, not used for the space, or not used for the count.
- **Around it:** pypdf's own builder changed for everybody; the program kept in memory; the guide expecting three kinds of error; each of the four readers reading plainly.

## Definition of Done

- R1 to R9 hold and `make check` passes.
- The proof gives the sums in the table on the finished branch.
- The change touches no file outside this plan; the three in closed folders are as listed.
- One full run on GitHub is green.
- This plan is in the pull request, with any deviation written into it.
