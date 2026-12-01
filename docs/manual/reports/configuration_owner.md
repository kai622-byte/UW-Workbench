# Click-through report: deck `own` (Chief underwriting officer)

Stack 4 (web http://localhost:29618), signed in as Margarethe Oyelaran. Set-up steps done as others are named below.

## Slides

- cover: unchanged (nothing to click).
- role: corrected: said "Draft, upload and decide rules", "Read … feedback and suggestions", and listed "Loading the factor table: the pricing actuary" and "Confirming values, moving a file on, declining and handing off" under Left to others. I did not see either of those last two refused, so they are out. Now: You can = load/upload/decide rules and submit; targets, clearance settings, tick's numbers, added fields, class tables; assign, re-score, send on; outcome imports, revoke an escalated clearance, remove an unused broker; the File status and follow-ups switch; read Portfolio, Operations, Feedback, Suggestions. Left to others = approving (her menu has no Approvals), escalating a clearance (no Escalate control on her Clearance topic), adding a broker (Brokers has no add button). Note changed to the one on Approvals.
- signin: corrected: the Microsoft-gate step and the Entra note were not something I could do on the stack, so they are out. Now: the Sign in screen lists each person with their role; clicking your name lands on the Work queue; the top bar shows name and role.
- view: corrected: said Appetite rules shows "how often it fired" and that submit needs no rule undecided. The Fired on column shows only on the current version. Submit for approval stays off while a rule is undecided, and also while a passage is left uncovered: rejecting a rule left "1 passages are not covered and not marked as needing no rule" and kept Submit off. Now lists Load a rules file (.xlsx), the per-rule Confirm, Reject, Edit and Remove, Confirm all undecided, the note for the approver, and the "Waiting for approval" result.
- versions (shared): not edited; see the section on the shared slide.
- guide: corrected: said "You go through them one part of the guide at a time" and "A note that calls for judgement reads Needs review". The draft had no notes, so I could not see "Needs review", and that note is out. Now covers the upload (PDF or workbook), the drafting into a new draft, the Walk-through, No rule needed with its passage and page, and asking in the Assistant with Send. Note: proposals arrive undecided.
- playbook: corrected: the title was "Load the playbook" and the slide said "press Upload a playbook" and "Decide each one". I did not upload a playbook: uploading one starts the model's drafting (`POST /guide/upload` schedules `draft`), and that model call is not on my list. Title now "Read the playbook". The slide covers the current version with The file as uploaded, the Walk-through by industry with the lines as columns, As rules with its decisions, and Next and Back.
- score: corrected: said to submit the draft directly. The screen refuses: "Not ready to submit: replay it first". The steps are now Change the settings, Save and replay this draft, then Submit for approval with a note (shown as "20 (was 15)"). After approval, Re-score all open submissions reported "Re-scored 40 submissions against the current versions".
- readings (shared): not checked, as my task did not ask for it.
- endorsements: corrected: said "Decide the rules". The grid has no decision per rule, so the step is now Confirm all undecided, a note, and Submit for approval. Also added the screen's line that while it waits it recommends nothing.
- skills: corrected: said "Check Lines that hold a figure" and "a run keeps the version it started under". The second is panel text only; I started no agent run. Now covers Upload skill files (a zip of casualty/ and property/), reading Lines that hold a figure, and Submit for approval. The picture shows "You submitted it, so someone else decides."
- replays: corrected (small): the version choices, over the closed history or the open book, Run the replay, and what the result reads. I ran it over the closed history only.
- assistant: corrected: said "Decide the draft yourself, then submit it". My one message proposed nothing, so I decided and submitted nothing. Start a conversation refused while appetite rules v2 and v3 were waiting ("Appetite rules version 2 is submitted: finish or discard it before starting a conversation"). After the approvals it opened on appetite rules version 4, "copied from the approved rules · Draft". Each reply comes with a replay of the draft.
- targets: corrected: the order of the choices (Year, By, For, Counting), Remove, and the Targets view. I changed Line/Property/Bound policies from 6 to 7, set Industry type/Construction/Submissions to 50, saw it in Portfolio › Targets ("50(26%)"), removed it, and saw "no target".
- settings: corrected: the Class tables card said only what a class table means, and the Assignment rules card said the manager keeps them. I did not see anyone refused assignment rules, and I saw no form on that panel, so the card is out. It is replaced by Likelihood to bind, where I loaded a model and submitted it. Every card now says what I did: changed one clearance window from 90 to 120 and pressed Save the settings; changed one tick number from 7 to 5 and pressed Save the numbers; added a Number field with Add the field; loaded a 2-row class table CSV for TX with Load.
- brokers: corrected: now says that only an unused broker has Remove and that Remove for good asks for a reason. The note now says a broker is added at Intake by a person who may upload, on an email. I found that by doing it: Brokers has no add button. As Halima Osei (underwriter) I uploaded one sample email (unrelated_newsletter.eml), which was read as Unrelated. I pressed Treat as a submission, then Add a broker, filled the form and pressed Add to the list of brokers ("Tidewater Lane Brokers was added…"). I did not press Save decision. Then, as the owner, I removed Tidewater Lane Brokers.
- queue: corrected: said "ordered by priority on To work". It is sorted by Score, highest first. Thumbs are now a note pointing to Feedback. I did these steps: assigned SUB-2026-00008 to Priya Venkataraman with the header list; pressed Re-score on Triage; pressed Send on to review…, gave a reason and pressed Send on to review, and the stage became In review; pressed Thumbs down on the Score card, and it appears in Feedback.
- imports: corrected: added what I saw. A CSV with a bad value was refused whole, with each bad row named ("source is not one of import, system_of_record"). On a reload, one row was refused by the outcome rules ("A quote is already recorded") and one matched nothing. I dismissed the first with a reason and used Land it there to put the second on SUB-2026-00011.
- portfolio: corrected: the title is now "Read the Portfolio and Operations". It lists the views; the old line "Targets sets the mix against the targets you set" became the list of views. An underlined number (24 Bound) opened the Work queue filtered to bound. I opened Operations.
- words, limits, help (shared): not checked, as my task did not ask for them.

Pictures: 14 in `final/`, uploaded in one call to the deck, with each `src` replaced.

## Not clicked through, and why

- Uploading a playbook and its drafting: it calls the model, which is not on my list. The walk-through was done on the current playbook v1.
- "Needs review" on a guide note: the draft had no notes.
- The Suggest button and the Suggestions panel's content: Suggest has a model restate the suggestion, which is not on my list. The panel reads "No suggestions yet."
- The feedback comment: after Thumbs down a comment box appeared, but it was gone after a reload, so the feedback was kept with "No comment".
- Re-scoring changing a file: Re-score worked, and the file names "score settings v2", but the open book showed no change in rank.
- Running a replay over the open book: I saw the option and did not run it.
- The Review-link gate and Entra sign-in: not possible on a local stack.
- Assignment rules: read only. I made no change and found no form on the panel for the owner.
- The skill file version reaching an agent run: no agent was run.

## Model-calling actions made (each once)

1. The appetite guide drafted after uploading `appetite-guide.pdf` (the PDF only), as appetite rules v3.
2. One message in the guide's clarification chat: "Add a rule: on commercial auto, a construction firm with more than 50 power units is Undesirable." It proposed one rule, which I confirmed.
3. One message to the design assistant: "Should a red flag weigh more than a green one?"
4. One email upload, to add a broker: `synth/out/inbox/unrelated_newsletter.eml`, as Halima Osei. The reader classified it as Unrelated.

## Shared slide `versions.html`

Statuses I saw versions go through, with each screen's words:

- Draft: the tag "Draft" on appetite rules, score settings, endorsement rules, likelihood model and skill files; the version list says "v2: draft" or "v2 (draft)".
- Waiting for approval: the tag "Waiting for approval". The score panel instead reads "Score settings v2 submitted by … waiting for approval". The likelihood panel adds "Submitted: it waits in Approvals for someone else to decide." Skill files add "You submitted it, so someone else decides." Approvals lists it under "N waiting".
- Current: the tag "Current". The score panel reads "Score settings v2 current, approved Nov 30, 2026".
- Superseded: "Appetite rules v1: superseded" and "based on v1 (superseded)" after v3 was approved. Endorsement and skill file v1 read "superseded" too.
- Returned: there is no "Returned" status. A returned version goes back to "Draft", with the round "returned by Silas Thorvaldsen …: “comment”" and the notice "Returned with a comment. Change what it asks, then submit again."
- Discarded: after the owner pressed Discard draft on the returned v2 it reads "Discarded". Likelihood model v1 already read "Earlier: version 1 (Discarded)".

What is wrong in the slide:

1. "Nothing reads a draft" is not quite right. Replays and the design assistant read drafts: the assistant replays its draft, and Replays offers "Score settings v2 (Draft)".
2. The slide does not say that two versions of one kind can wait at once: appetite rules v2 and v3 both waited. I returned v2 before approving v3, so I did not see what approving one does to the other.
3. "This covers … playbook" was not tested, since no playbook was submitted. The list matches what I saw for the other five.

## What looked broken

- The design assistant's reply shows raw Markdown: `**For keeping red heavier** - A red flag …`, with the asterisks and hyphens printed.
- The escalation and revocation notices print a double full stop when the reason ends with one ("…asked for.. Waiting on a person"; "…released.. It stays open").
- "1 passages are not covered" (plural with 1).
- Replays: SUB-2026-00061's score went 35 → 30 at the same rank and was reported as "no change", so the summary read "0 move up, 0 move down". That is consistent, since rank did not move, but worth knowing.
- The Work queue's Ready for rating rows still showed the broker's hit-ratio wording for likelihood after the likelihood model was approved, while the To work rows showed the model. Re-score all reaches open triaged files only.
