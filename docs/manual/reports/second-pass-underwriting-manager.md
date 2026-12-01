# Second pass, Underwriting manager deck (`mgr`): gaps 1 to 5

Stack 3 (http://localhost:29616, today Nov 30, 2026). I worked as Constance Achterberg except where it says otherwise. Evidence is in `.context/manual/v2/mgr/p2-*.png`. Scripts are in the scratch folder `agent6/`.

## Gap 1: what a manager can do on a file beyond triage

Every control below was offered to her, on assigned files and on unassigned ones. I did not press "Move on to review": stack 3 already had nine files In review.

- **Review values, on a file assigned to an underwriter.** SUB-2026-00027 is assigned to Tobias Ferreira and is Triaged. The header link "Review values against their source" opens "Documents and extracted values: …". Clicking a value opens Source, "Read by", **Confirm** and **Correct**.
  - Confirm on NAICS code: the value then reads "Confirmed by a person", with "Reviewed Constance Achterberg, Nov 30, 4:18 PM". The count went to "1 confirmed by a person".
  - Correct on Deductible opens "Correct value", "Reason for the correction", **Save correction** and Cancel. I changed $0 to 2500 with a reason. The value then reads "$2,500 / Corrected by a person / Was $0 · Broker confirmed a $2,500 deductible by phone". No attention item appeared for this field. (`p2-review-2..5`)
- **Review values, on an unassigned file.** SUB-2026-00040 is In review.
  - Confirm on NAICS code worked.
  - Correct on Governing state (MO to KS, with a reason) worked.
  - Entering a missing value: the "Not given yet: a line's expiring premium …" block has a text box, an "Estimated" tick box and **Enter**. Enter stays greyed until a figure is typed. I entered 41000 for general liability with Estimated ticked.
  - After the entry and the correction, an "Across documents" notice appeared: "Requested coverage.general liability.expiring premium has changed since triage: the decision may no longer hold", and the same for "Requested coverage.property.governing state". (`p2-review-6,7`)
- **Entering a missing value, on an assigned file.** SUB-2026-00038 is assigned to Priya Venkataraman and is In review. I entered 58000 for the property expiring premium. The same "changed since triage" notice appeared.
- **Endorsements and hand-off, on SUB-2026-00038 (assigned to Priya).** The topic "Endorsements, hand-off" shows Run the recommendations again (not pressed), "Remove…" on each endorsement, "Add an endorsement…", "Note for the log (optional)" and **Hand off ready for rating**.
  - Remove… asks "Reason (required)", and the Remove button stays greyed until a reason is typed. After removing, Endorsement 15 is struck through and marked "removed", with the line "Removed by Constance Achterberg on Nov 30, 2026: Not needed for this risk" and a button "Add back…".
  - Add an endorsement… offers an "Endorsement" list (Choose…, Endorsement 2 … 13), a required reason, Add and Cancel. I added Endorsement 7, shown as "Added by a person".
  - Hand off ready for rating, with a note: the header changed to **Ready for rating**, and the topic shows "Handed off ready for rating by Constance Achterberg on Nov 30, 4:20 PM: Endorsement set checked by the manager". (`p2-endorse-1..5`, `p2-handoff-1`)
- **Endorsements and hand-off, on the unassigned SUB-2026-00040.** The same controls are offered (Remove…, Add an endorsement…, Hand off ready for rating). I used none of them there.
- **Recording an outcome, on SUB-2026-00038.** The Outcomes topic was greyed before the hand-off and opened after it. Its fields are Outcome (Indicated, Quoted, Bound, Lost, Withdrawn), Date (defaulting to today), Time, Premium as reported, Note and "Premium for each line, as reported", with the button **Record quoted**. I recorded a quote of 61250, with 61250 for property. The topic then reads "Quoted on Nov 30, 2026 · premium $61,250.00 as reported / By line, as reported: Property $61,250.00 / Recorded by Constance Achterberg: … / What was known at the quote was kept on Nov 30, 4:21 PM", and the outcome list now offers Bound, Lost and Withdrawn. (`p2-outcome-1,2`)
- **Not done:** I recorded no outcome on an unassigned file, because no unassigned file was Ready for rating.

## Gap 2: deleting an email someone else uploaded

1. Signed in as Halima Osei. Intake read "No emails have been received." So no email uploaded by Constance existed (she deleted the first pass's upload), and I could not check whether Halima is offered Delete on Constance's email. I uploaded nothing else.
2. As Halima, I uploaded `unrelated_newsletter.eml`. It was read as Unrelated, and its row offers "Treat as a submission". (`p2-intake-halima-1`)
3. As Constance, I opened the email. It shows "uploaded by Halima Osei · read as unrelated", "Treat this email as a submission", This email is, Broker (preset to "Matched from the sender: Birchline Risk Partners"), Add a broker, Insured, Save decision and Delete this email.
   - **Add a broker** opens a form: Broker name, Kind (Retailer/Wholesaler), Appointed, Office name, City, State, Contact name, Contact email, "Email domain (optional)", and **Add to the list of brokers** (greyed until the form is filled), plus Cancel. I added "Tidewater Lane Insurance Services" (Portland, OR, with an `.example` contact). The page said "Tidewater Lane Insurance Services was added to the list of brokers." and the broker appeared in the list. It was not selected by itself.
   - I chose "A new submission", that broker and the insured "Harbourline Marine Supply Co.", then pressed **Save decision**. The email showed "Working … Decided by Constance Achterberg / Being worked: reading the email, classifying the attachments …", then "Processed". Under Submissions it read "Harbourline Marine Supply Co.: review documents and extracted values, SUB-2026-00062 · Received". In the queue it appears under Arriving with lines GL, SIC "unknown" and "Not scored". (`p2-email-1..8`)
4. **Delete this email** on Halima's email was offered to Constance. The confirmation reads: "Delete this email? This removes, for good: the email and its 0 stored documents; submission SUB-2026-00062 (Harbourline Marine Supply Co.), with every value read for it; what the activity history says about them …". It asks "Why is it being deleted? (required)", and "Delete for good" stays greyed until a reason is typed. After pressing it, the page said "The email was deleted, with everything read from it." Opening SUB-2026-00062 now says "Submission not found". Deciding the email did not make deletion impossible: the deletion took the new submission with it. (`p2-delete-1,2`)
5. The broker Tidewater Lane Insurance Services is still in the list.

## Gap 3: Re-score all open submissions

I pressed the button in Chief underwriting officer view, How the score is worked out, once. The page showed "Re-scoring", then "Re-scored 39 submissions against the current versions". (`p2-rescore-1,2`)

I compared the open files in the work queue before and after:
- No score and no tier changed.
- The likelihood to bind changed from "Average" to "Below average" on four files: SUB-2026-00022, 00035, 00045 and 00048. For example, "Lodestar Row Insurance Brokers bound 6 of 17 quotes … (35%) … Adjusted ratio 37%" (the count had been 16).
- The likelihood-to-bind texts were refreshed: Kingsmere went to 2 of 4, and every text now says "88 of the book's quotes are from the synthetic closed history".

Each file's Activity logs, under Constance's name, "Ran the appetite rules of version 1 …", "Ran the playbook rules of version 1 …" and "Scored 50, Considered under appetite rules version 1, score settings version 1 and playbook version 1". (`p2-rescore-3`)

## Gap 4: broker of record letter

No such flag is left on stack 3:
- Clearance shows "Waiting on a person 0", "Escalated 0" and "Sanctions 0".
- The two flags the first pass saw greyed (SUB-2026-00014, and SUB-2026-00056 against HIS-2023-00493 and SUB-2026-00018) are under Resolved with "Carry on" by Constance.
- The only other flag is under Too early: SUB-2026-00053, "The window opens on Dec 1, 2026". It has no broker of record choice.

I did not sign in as Rowan Castellane and did not move the date. (`p2-clear-1`, `p2-clear-Resolved`)

## Gap 5: an import row matching more than one submission

The Outcome imports page says that a row matching "more than one" submission waits for a person, and its columns include insured_name and effective_date. The Clearance screen shows two files with the same insured and the same effective date: Driftwood Bay Lounge LLC, effective Jan 18, 2027, as SUB-2026-00056 (Triaged) and SUB-2026-00018 (Withdrawn).

I loaded a one-row CSV of my own, with no reference, that insured and that date, kind quoted, and no premium. The page said "0 rows imported, 0 already held, 1 row needing attention." The row reads "Matches more than one submission / 2 submissions have this insured and date … Could be: SUB-2026-00018 (…), SUB-2026-00056 (…)", with "The submission's reference" / Land it there and "Why it is dismissed" / Dismiss. (`p2-import-1`)

"Land it there" with SUB-2026-00056 was refused: "Outcomes are recorded once the submission is ready for rating". I then dismissed the row with a reason, and it reads "Line 2: dismissed by Constance Achterberg: …". No outcome was recorded on either file. (`p2-import-2,3`)

## Slides changed (in `manual/mgr/slides/`)

- **Added `values`** (Step 4, "Check values against their source"): Review values against their source, Confirm, Correct / Save correction / "Was", and "Not given yet" with Estimated and Enter. Its note quotes the "… has changed since triage …" notice, which the first pass had removed as unseen and which I saw. Picture `final/values.png` (`/_blob/d04a5e0da265083c85ccd2674bace8fc`).
- **Added `handoff`** (Step 5, "Set endorsements, hand off, record an outcome"): Remove… and Add an endorsement… with reasons, Add back…, Hand off ready for rating, and Record quoted under Outcomes. Picture `final/handoff.png` (`/_blob/bdbde0be5afd04decae40bcecd47a74a`).
- **`deck.json`:** `values` and `handoff` were added to `order` after `triage`. The steps after them were renumbered: intake 6, clearance 7, assignment 8, portfolio 9, team 10, operations 11, imports 12, config 13 (the eyebrow line only).
- **`role`:**
  - Added "Review values, set endorsements, hand off and record outcomes on any file".
  - The intake line became "Upload, decide and delete received emails, a colleague’s too, and load outcome imports".
- **`intake`:**
  - Item 3: "Open an email: Add a broker adds one to the list; choose “This email is” and Save decision."
  - Item 4: Delete for good "removes it and any submission opened from it".
  - Picture unchanged.
- **`imports`:** item 3 now names a row matching more than one submission, which lists the candidates.
- **`config`:** item 3 now says Re-score all open submissions re-scores every open file.
- **Unchanged:** `triage` (Move on to review was not pressed) and `clearance` (its note on greyed broker of record choices still stands, though no such flag is left).

Only the two new pictures were uploaded as assets. Nothing was published.

## Still not done

- Halima's Delete offer on an email Constance uploaded: no such email exists.
- The broker of record choices ("This one proceeds", "The new broker proceeds"): no flag left on stack 3, so no date was moved.
- An outcome on an unassigned file: none was Ready for rating.
- Run the recommendations again and Write the summary: not pressed.

## Model calls

- Chosen: one upload of `unrelated_newsletter.eml`, as Halima. It was read as Unrelated, 97%.
- Not chosen, and uncertain: after Save decision as a new submission, the email showed "Being worked: reading the email …". The email had already been read, so I cannot tell from the screen whether the model was called again. The API log does not record model calls.
- Re-score all logged only rule runs and scores; I saw no model call. The hand-off, endorsement edits, value edits, outcome and import showed none either.

## Looked odd

- The "changed since triage" notice uses raw field paths: "Requested coverage.general liability.expiring premium", "Requested coverage.property.governing state".
- After Save decision, the insured name Constance typed shows on the review screen as "From AI, not yet confirmed by a person".
- The hand-off line wraps its note as ": Endorsement set checked by the manager", with the colon set apart in a lighter style.
- Correcting Deductible on a triaged file raised no notice; correcting an expiring premium or the governing state did. This may be intended.
