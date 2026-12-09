---
title: Suggestions By Email - Plan
type: feat
date: 2026-12-09
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Suggestions By Email - Plan

## Goal Capsule

- **Objective:** When someone using the workbench sends a suggestion, the owner finds it in their inbox, in the sender's own words and with any screenshots they pasted, without opening the workbench to look.
- **Means:** The API emails each suggestion as written through one small mail module that speaks SMTP to a server named in settings (KTD1, KTD2). No model is involved (KD2).
- **Authority:** The owner's ruling of 9 December 2026 (KD1 to KD5) outranks the texts it amends. `AGENTS.md` and `docs/plan.md` govern everything else. Where this plan and those rules disagree on a point the ruling does not cover, the rules win and the disagreement is reported.
- **Execution profile:** One pull request. Six units in dependency order, governing texts first.
- **Stop conditions:** Stop and report if a schema change turns out to be unavoidable (KTD3 says none is needed), if a permission would have to change, or if the review-pack tests cannot be satisfied without writing an address, a host name or an identifier into `docs/review-pack/`.
- **Who finishes:** The implementer delivers the pull request with `make check` and the browser tests passing on the workspace stack. The owner runs the one-time set-up in "Going live", merges, and sends the first real suggestion on the `main` link.

---

## Product Contract

### Summary

The Suggest panel loses its model step and its confirm step.
A person types, pastes screenshots if they want, and presses Send once.
The text is saved as typed and emailed, screenshots attached, to the one inbox the owner named.
The panel and both lists say what happened to the email, and the text stays listed in the workbench whatever the mail server did.
One set-up script and a change to the deploy script make this work on the Azure review links.

### Problem Frame

Checked against `main` at commit 9479a5a: a suggestion is only saved inside the workbench and nobody is told.
A model rewrites the text first, so whatever is pasted goes to the model, and the panel does not warn of that.
The writer must then confirm the rewrite, and a suggestion left before that step is stranded as "Awaiting confirmation" (`docs/manual/reports/technical_lead.md`).
Only three roles can read the list, and one of them has to think to open it.
The owner reviews the workbench with other people through the Azure links and wants their remarks, with screenshots, to arrive where the owner already reads.

### Key Decisions

- KD1. **A suggestion can carry screenshots, added by pasting into the Suggest panel** (session-settled: user-directed — chosen over text only: the owner's point 1 of 9 December 2026). Governs R1, R2, R7, R21.
- KD2. **No model reads, restates or sorts a suggestion** (session-settled: user-directed — chosen over the model restatement with a confirm step: the owner's point 2, pasted text must not go to a model). Governs R3.
- KD3. **Every suggestion is emailed when the person sends it** (session-settled: user-directed — chosen over stored only, a daily digest or a Slack post: today nobody is notified). Governs R4, R8.
- KD4. **It is live on the Azure-hosted workbench for anyone using a link** (session-settled: user-directed — chosen over working only locally or a setting left off on the link: the owner's point 3). Governs R15, R17.
- KD5. **The inbox is the one address the owner named** (session-settled: user-directed — chosen over the mailboxes of the reader roles: the owner's point 4). Governs R4, R5. For the links the address is kept in Key Vault and reaches the API container as a secret; it is written in no file of the repository, no repository variable and no log. A workspace `.env` holds it only when the owner asks.

### Requirements

**Writing and sending**

- R1. A person with `suggestion:give` adds a screenshot by pasting an image into the open Suggest panel or dropping one on it; each shows as a numbered thumbnail that can be removed before sending.
- R2. A suggestion takes at most 4 screenshots, PNG or JPEG, 10 MB together. One that breaks a limit is refused in words, at paste and again by the API, and then nothing is saved or sent.
- R3. No model call is made for a suggestion. The task `suggestion.restate`, its prompt and the confirm step are removed.
- R4. Pressing Send saves the text exactly as typed, untrimmed, and, in the same request, emails it with its screenshots to the inbox held in the setting `SUGGESTION_INBOX`.
- R5. The recipient comes only from settings. No request, record or screen can name another.
- R6. The email is plain text with the person's words first and unchanged, followed by lines the workbench adds, worded by code. The added lines give the signed-in person's name and role from the record, the screen's path, this copy's name when one is set, the time in UTC and the number of screenshots. The subject line is fixed words with the person and the screen, never the suggestion's text. Attachments are named by number.
- R7. Screenshots are not stored in the workbench: they travel in the email only. The one exception is a development copy whose outbox folder is set (KTD6). The outcome entry keeps their count, sizes and SHA-256 hashes, which say what left without holding it.

**Outcomes**

- R8. Each send ends in one recorded outcome: emailed (the mail server accepted it), not emailed with a reason worded by code, or not emailed because this copy has no mail set up. The text is kept in every case.
- R9. The panel shows the outcome. After a failed send it keeps the words and screenshots so the person can press Send again, and it says that the screenshots of the failed send were not kept.
- R10. Both lists show each suggestion's email outcome. A row with no outcome on record reads "No email on record", never "not sent". In the readers' list a row whose email failed carries the failed mark and row tint.
- R11. Before sending, the panel says where the suggestion goes. On a copy with mail set up it says the suggestion is emailed as written and that screenshots are not kept in the workbench. On a copy without, it says nothing is emailed there. Until it knows which, it says neither, and if it cannot find out it says so.
- R21. The panel always shows a line saying a screenshot can be pasted or dropped, with the limits of R2.
- R22. On a copy with mail set up, the panel says the email carries the name of the workbench person signed in, and asks the writer to add their own name if they want an answer.

**Lists and earlier suggestions**

- R12. The readers' list and "Your suggestions" stay, with their permissions unchanged. The Subject column and filter go. A row a model restated before this change keeps that wording inside `WrittenByAI` with the person's own words beside it.
- R13. The writer can withdraw their own suggestion from "Your suggestions". Withdrawing takes it off the readers' list, and the screen says an email already sent stays sent. The route `POST /api/suggestions/{suggestion_id}/keep` is removed.

**Live on Azure**

- R15. Every review link that is not a test twin is given the mail settings when the repository variables and the Key Vault secrets exist. A link without them lists suggestions only, and its build summary says which of the two it does.
- R16. The mail settings are all set or none. A copy with some and not others stops the API at start with a message naming what is missing and no values. An inbox or a sender equal to `INTAKE_MAILBOX` is refused the same way.
- R17. One script, run once by the owner, checks the sender by sending a test message to the inbox, then stores the inbox's address, the sender's addresses and the password in Key Vault, and the mail server's host and port as repository variables.
- R18. No test, browser spec, CI job, seed step or random exploration reaches a mail server.
- R19. `GET /api/health` says whether suggestion mail is set up. The inbox's address appears in no response, activity entry, log line, health answer or build summary.

**Governing texts**

- R20. The owner's ruling is recorded as point 74 of `docs/plan.md` section 14, and every governing text the change makes untrue is corrected in the same branch. The role manuals follow after the merge (Deferred to Follow-Up Work).

### Acceptance Examples

- AE1. **Covers R1, R4, R8.** Given a copy with mail set up, when an underwriter types a remark, pastes two PNG screenshots and presses Send, then the inbox receives one plain-text email with the remark first and two attachments, the panel says it was emailed, and both lists show the row as emailed.
- AE2. **Covers R8, R9, R10.** Given the mail server refuses the sign-in, when a person presses Send, then the answer is still 201, the text is listed, the panel says the email was not sent and why, the words and thumbnails stay in the panel, and the readers' list shows the row with the failed mark.
- AE3. **Covers R8, R11.** Given a workspace stack with no mail settings and its outbox folder set, when a person presses Send, then the message is written to that folder, the panel says it was listed and not emailed because this copy has no mail set up, and no network connection is opened.
- AE4. **Covers R2.** Given four screenshots are attached, when a fifth is pasted, then it is refused with "At most 4 screenshots" and the four stay.
- AE5. **Covers R10, R12.** Given a row kept before this change whose wording a model restated, when a reader opens the list, then the row shows the restated wording inside `WrittenByAI`, the person's own words beside it, and "No email on record".
- AE6. **Covers R16.** Given `SUGGESTION_INBOX` is set and `SUGGESTION_SMTP_PASSWORD` is not, when the API starts, then it stops with a message naming `SUGGESTION_SMTP_PASSWORD` and showing no value.
- AE7. **Covers R7, R8.** Given a copy with no mail settings and no outbox folder, when a person sends a suggestion with a screenshot, then no file is written anywhere, and the outcome entry holds the screenshot's size and hash.

### Scope Boundaries

Not built, considered and left out:

- **A retry that reuses the failed row.** Pressing Send again writes a second suggestion, so a failed attempt and its retry are two rows. The harm is a duplicate row that everyone can see. A reader mistaking the pair for two remarks would change the call.
- **Confirming delivery.** "Emailed" means the mail server accepted the message. Bounces and spam filing are not read. The text stays listed whatever happens, so nothing is lost. A suggestion marked emailed that never arrived would change the call.
- **Keeping the draft after the panel is closed.** Closing clears it, as today. The loss is seen at once and the screenshots can be pasted again. Reviewers reporting lost drafts would change the call.
- **Naming the real reviewer.** On a review link the mail names the demo person signed in. Reading the gate's own identity is left to the owner (Open Questions).
- **A button that opens a file chooser.** The owner asked for paste. A reviewer who cannot paste would change the call.
- **Shrinking or converting an oversized screenshot in the browser.** It is refused with the limit in words.
- **Stripping metadata from a pasted JPEG photograph.** It travels as pasted; a screenshot carries none.
- **A cap on how many suggestions one person may send, or how many send at once.** The mail server's own limit answers the first, as a failed send. The second would take a deliberate flood by someone already let through the gate. The API stalling under suggestion sends would change the call.
- **Seeding suggestions.** The seed writes none today and still writes none.

#### Deferred to Follow-Up Work

- **The role manuals.** `docs/manual/shared/help.html`, `docs/manual/technical_lead/slides/suggestions.html` and `docs/manual/technical_lead/slides/role.html` describe Send, Keep and "Awaiting confirmation". A manual step is taken only from a click-through on a running copy (`docs/manual/README.md`), and the words a reviewer sees on a link with mail set up cannot be clicked through until the `main` link is live. The slides are redone then, and the published decks only on the owner's word.

### Open Questions

None blocks the work. Each has a default the plan builds on.

- **Which account sends.** The set-up script takes any SMTP server. The owner chooses the sender account when running it. Default advice in "Going live": a Google account kept only for this, because an app password can read the mailbox it belongs to.
- **Whether the mail should name the reviewer's own Microsoft account** from the gate in front of a review link. Default: no. The API reads no gate identity today (`AGENTS.md`, API), and the panel asks people to add their name (R22).
- **The words on screen and in the mail.** U1 writes proposed words into `docs/screens.md` section 12. They are the owner's to change.
- **A later contract step with a migration,** holding the email outcome and the screenshot count on the row itself. Default: not now (KTD3).

---

## Planning Contract

### Key Technical Decisions

- KTD1. **The mail goes by SMTP submission, using Python's standard library, to a server named in settings.** Three facts decided it. Azure Communication Services Email is being retired: Microsoft announced it on 23 September 2026, it ends on 30 September 2028, new set-ups are discouraged, and this subscription has never held one, so creating one may be refused. Sending through Microsoft Graph needs the Microsoft 365 developer tenant that was never connected (the repository holds no mailbox variables), whose `onmicrosoft.com` senders Microsoft caps and calls test-only. The inbox is hosted on Google Workspace, so a Google sender account reaches it with no third party in between. SMTP needs no new dependency and is the one interface any later host can offer. No bake-off: the choice sits behind one small module, so reversing it is cheap.
- KTD2. **One module, `api/app/suggestions/mail.py`, is the only code that sends.** It holds an SMTP sender and a stand-in, chosen from settings as `api/app/intake/mailbox.py` chooses its mailbox. Its send takes no recipient argument (R5). It returns an outcome and never raises for a delivery failure. It verifies the server's certificate with `ssl.create_default_context()`, because `starttls()` given no context does not verify. Its time-out is 20 seconds. A failure's reason is a fixed sentence chosen from the reply code, never the raw error, which can carry an address.
- KTD3. **No migration.** The row is saved as `kept` at once, with `restated` equal to `said`, `subject` `other` and no model, all of which the existing columns and CHECK constraints allow. The outcome is an append-only activity entry, and the lists read each row's email state from its latest outcome entry with one query for the page. Set aside: columns for the outcome and the screenshot count, which would be a contract step with migration 0035. The log can backfill such columns later, so waiting costs nothing.
- KTD4. **The send runs inside the request, after the row is committed.** The route is a plain function, so it runs on the thread pool and nothing blocks the event loop. This follows the route's own precedent: it called the model before answering. Background work was set aside because the writer might never see the outcome and the screenshots would have to outlive the response in memory. Whatever the send raises, the route records a failed outcome and still answers 201 (R8). Only a process that stops mid-send leaves a listed row with no outcome, which reads "No email on record".
- KTD5. **A screenshot is identified by its first bytes** (the PNG signature or the JPEG start-of-image marker), never by its name or declared type, and is renamed by number. The file name a browser gives a pasted image is always the same, and a dropped file's name can carry an insured's name.
- KTD6. **The stand-in writes the message to disk only when `SUGGESTION_OUTBOX_DIR` is set.** That setting is empty by default, so a copy with no mail writes no screenshot anywhere: a hosted link before set-up, the test twin, and a copy at work with the feature off. A workspace sets it, so the owner can open exactly what would have been sent as an `.eml` file. The stand-in's outcome is "not set up", never "emailed" (R8, `AGENTS.md`: do not fake features).
- KTD7. **Three new activity actions record the outcome:** `suggestion.emailed`, `suggestion.email_failed` and `suggestion.email_not_set_up`. The save itself logs the existing `suggestion.kept`. All are listed in `NOT_EVENTS`; the three earlier names stay registered because old entries carry them.
- KTD8. **The health answer gains `suggestion_mail`** (`smtp` or `not_configured`). The panel reads it to choose its sentence (R11), the browser spec reads it to skip a real send, and the deploy script reads it for the build summary.
- KTD9. **Every non-twin link sends once the variables and the secrets exist.** The deploy script reads the inbox's address, the sender's user name and From address, and the password from Key Vault and masks each, so no address shows in a build log even when the owner sends from the inbox's own account (R19). Only the mail server's host and port are repository variables. It passes all of the settings or none, and warns when they are incomplete, as it does for the mailbox. The test twin is never given them.

### High-Level Technical Design

The send, from the press to the recorded outcome:

```mermaid
flowchart TB
  A[Press Send] --> B{Text with a visible character, at most 4,000; at most 4 PNG or JPEG, 10 MB together}
  B -- no --> R[Refused in words. Nothing saved, nothing sent]
  B -- yes --> C[Save the row as kept, log suggestion.kept, commit]
  C --> D{Mail settings present}
  D -- no --> S1[Write the .eml only if the outbox folder is set. Log suggestion.email_not_set_up]
  D -- yes --> E[SMTP: connect, STARTTLS with a verifying context, sign in, send to the one inbox]
  E -- accepted --> S2[Log suggestion.emailed with count, sizes and hashes]
  E -- refused, unreachable, timed out or any other error --> S3[Log suggestion.email_failed with a reason worded by code]
  S1 --> Z[Answer 201 with the email state]
  S2 --> Z
  S3 --> Z
```

How a row's email state is read, for the response and both lists:

| The row | Recognised by | State | Proposed words |
|---|---|---|---|
| Accepted by the mail server | latest outcome entry is `suggestion.emailed` | `sent` | Emailed |
| Refused, unreachable, timed out or failed some other way | latest outcome entry is `suggestion.email_failed` | `failed` | Not emailed: the reason |
| Written on a copy with no mail | latest outcome entry is `suggestion.email_not_set_up` | `not_set_up` | Not emailed: no mail set up |
| Kept before this change, or the process stopped mid-send | no outcome entry | `none` | No email on record |
| Drafted before this change | status `drafted` | not listed for readers | Never confirmed |
| Withdrawn | status `withdrawn` | not listed for readers | Withdrawn |

Which sender a copy gets:

| Settings | Sender | Where it happens |
|---|---|---|
| no mail setting set | the stand-in, which writes a file only when the outbox folder is set | tests, Docker Compose, the test twin, a workspace stack, a link before set-up |
| inbox, host, user name, password and From all set | SMTP | a review link after set-up; a workspace `.env` only when the owner asks |
| some set and others missing | the API refuses to start | a workspace `.env` or settings set by hand; the deploy script passes all or none (KTD9), so a link never starts half set |

### Assumptions

These are the planner's own bets, made with no person to confirm them.

- The readers' list and "Your suggestions" stay, as a trail and as the fallback when mail fails.
- Screenshots are not stored in the workbench, with the one exception R7 names. This also keeps a picture of a submission away from the technical lead, who is given nothing on a submission (`docs/contracts/depth.md`, DP21).
- Withdraw stays and moves to "Your suggestions", since its only button was in the confirm step that goes. It is the one way to take a wrong paste off the readers' list, and the exit for rows stranded as drafts.
- The Subject column and filter go, since no model sorts and every new row would read "Other".
- All non-twin links send, not `main` alone.
- A dropped image is taken as a pasted one. Without that, a drop on the panel makes the browser leave the workbench.
- The limits are 4 screenshots and 10 MB together. Gmail's limit is 25 MB before encoding, so this leaves room.
- The mail names the signed-in workbench user, which on a review link is a demo person.
- The panel is built without a drawing shown first. It adds a row of thumbnails to an existing panel, and screenshots of the built panel come with the hand-over.
- The role manuals are redone after the merge (Scope Boundaries).

### Risks & Dependencies

- **The real mail path is first exercised after the merge.** This branch's name maps to no review link, and no test may reach a mail server. The set-up script's test message proves the account, the TLS handshake and delivery to the inbox, from the owner's machine. The module is covered against a scripted stand-in for the server. Microsoft documents port 587 as unrestricted in Azure in general; it is not confirmed for this Container Apps environment. The owner's first Send on the `main` link is the last proof, and a failure there shows in the panel and the list with its reason.
- **An app password is not limited to sending.** Google documents it as valid for IMAP and POP too, and the sender account keeps a copy of each message it sent, screenshots included, which the same password can read. Mitigation: a sender account kept only for this, the password held only in Key Vault and as a container secret on non-twin links. The set-up script warns when the sender is the inbox itself.
- **Nothing tells the owner when mail stops working,** such as a revoked password or a daily limit. The failed rows in the Suggestions list are the only sign. Accepted: the texts are still listed.
- **Google could end app passwords.** No end date is announced as of 9 December 2026. The module is the one place to change.
- **A picture of a submission is confidential data leaving by a person's paste.** At home the data is synthetic. The settings are empty by default, the panel says where the suggestion goes, and the threat model gains the row. At work the settings stay empty until IT security approves them, as for the public hazard services, and with them empty no screenshot is written anywhere (KTD6).
- **A time-out can hide a message that did go.** The reason says so, and a second press may then send a second mail. Accepted.
- **The request holds one of the seven request slots while it sends,** for 20 seconds at worst. The volume is a handful a day.
- **The first mails may be filed as spam.** "Going live" tells the owner to check and to add a filter.
- **`docs/review-pack/decisions.md` quotes two `AGENTS.md` headings word for word under a test.** U1 adds sentences after those headings and does not reword them.
- **Depends on:** nothing unmerged. `gh pr list` was empty on 9 December 2026.

### System-Wide Impact

- **A new boundary.** The API gains one outbound connection, to the SMTP server named in settings. The threat model and data-flow pages say the API calls nothing but the model's provider, Microsoft Graph and Azure, and are corrected first (U1).
- **Four new secrets.** `suggestion-inbox`, `suggestion-smtp-username`, `suggestion-mail-from` and `suggestion-smtp-password` join Key Vault and reach the API container of non-twin links. The password is the first mail secret the API container itself holds.
- **One model task fewer.** The inventory drops from 21 rows to 20.
- **Routes.** `POST /api/suggestions` changes from JSON to multipart, and `/keep` goes. No permission changes.
- **Cardinal rules amended.** "No send mechanism, no permission to send mail" and "the brief is the only notification channel" each gain one stated exception (U1).

### Sources & Research

Repository, read 9 December 2026 at `main` 7a4e35d:

- The flow being replaced: `api/app/suggestions/__init__.py`, `api/app/suggestions/prompts.py`, `api/app/routers/suggestions.py`, `web/src/components/SuggestPanel.tsx`, `web/src/pages/Suggestions.tsx`.
- The record: `api/app/models/unattended.py` (`Suggestion`), `api/migrations/versions/20261119_0016_tick_brief_suggestion.py`. `restated` and `subject` are required; the status CHECK allows `drafted`, `kept`, `withdrawn`.
- The stand-in pattern: `api/app/intake/mailbox.py` (`from_settings`, an injected transport), `api/app/storage.py` (`status()` feeding health).
- Text with several files in one post: `api/app/routers/triage.py` (the assistant's message route), `web/src/lib/api/triage.ts`.
- Showing an image from a blob URL: `web/src/components/review/AttachmentPreview.tsx` (`ImageView`). vitest's jsdom has no `URL.createObjectURL`; `web/src/pages/Email.test.tsx` stubs it.
- What enumerates model tasks: `api/tests/test_review_pack.py`, `api/tests/test_llm_routes.py`, `api/tests/test_depth_machinery.py`, `docs/review-pack/model-inventory.toml`.
- Activity actions: `api/app/events.py` (`NOT_EVENTS`). A string literal under `api/app` that starts `suggestion.` is read as an action by `test_every_action_in_the_code_makes_an_event_or_is_listed_as_none`, so no file name in code may start that way.
- The access table: `api/tests/access/rows_suggestions.py`, `api/tests/access/test_who_may_do_what.py`. It posts with no body as every role, which must be refused before any mail work.
- Settings forced off for tests, and the guard that fails a test which reached the network: `api/tests/conftest.py` (`_no_public_service`).
- How a link gets settings and secrets: `infra/azure/deploy-review.sh` (`kv_secret`, `write_spec`, the `TWIN` guards, the mailbox block as the all-or-nothing precedent), `.github/workflows/review-link.yml`. A repository variable passed through the workflow's `env` block is printed unmasked in each step's log; a Key Vault secret read by `kv_secret` is masked.
- Runners that press Send: `web/e2e/depth-machinery.spec.ts`, `web/bombadil/workbench.ts` (`OUT_OF_BOUNDS`, and it fails on any 4xx or 5xx). Two other buttons read "Send": `web/src/pages/cuo/assistant.tsx` and `web/src/pages/cuo/chat.tsx`.

Outside, all read in December 2026:

- Azure Communication Services retirement: https://learn.microsoft.com/en-us/azure/communication-services/acs-retirement-and-breaking-changes-guide
- Limits on `onmicrosoft.com` senders: https://techcommunity.microsoft.com/blog/exchange/limiting-onmicrosoft-domain-usage-for-sending-emails/4446167
- Google app passwords and their preconditions: https://support.google.com/accounts/answer/185833
- Sending from an app through `smtp.gmail.com` on port 587: https://knowledge.workspace.google.com/admin/gmail/send-email-from-a-printer-scanner-or-app
- Gmail's SMTP reply codes: https://knowledge.workspace.google.com/admin/support/troubleshooting/gmail-smtp-errors-and-codes
- Port 587 is not restricted in Azure: https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-network/troubleshoot-outbound-smtp-connectivity
- `smtplib` and the verifying context: https://docs.python.org/3/library/smtplib.html and https://docs.python.org/3/library/ssl.html

Not confirmed by a first-party page: what Gmail does to a From address that is not the signed-in account (so the set-up script defaults From to the user name), and whether a Workspace organisation can switch app passwords off.

---

## Implementation Units

### U1. The governing texts, first

- **Goal:** Record the ruling and correct every governing text the change makes untrue, before any code.
- **Requirements:** R20; KD1 to KD5.
- **Dependencies:** none.
- **Files:** `docs/plan.md`, `AGENTS.md`, `docs/screens.md`, `docs/contracts/depth.md`, `docs/review-pack/threat-model.md`, `docs/review-pack/data-flow.md`, `docs/review-pack/data-flow.mmd`, `docs/review-pack/data-flow.png`, `docs/review-pack/data-flow.svg`, `docs/review-pack/data-flow.excalidraw`, `docs/review-pack/decisions.md`.
- **Approach:**
  1. `docs/plan.md`: add point 74 to section 14, dated 9 December 2026, in the form of the points before it. It states the exception narrowly: a person's own suggestion about the workbench, as written, with pasted screenshots, to one address held as a setting, started by that person pressing Send, never to a broker, never unattended, no model. It opens with what it adds and does not add: no record, field, permission or migration; one route changed and one removed. Rewrite the "Suggestions" paragraph of Step 5. Add a pointer to point 74 on design decisions 16 and 17 and on the section 2 sentence that says there is no way to send. Leave the dated entries of 18 November as they are.
  2. `AGENTS.md`: keep both bold headings word for word. After "The workbench never sends anything to a broker" add the one exception and that `app/suggestions/mail.py` is the only sender, with its recipient a setting. After the unattended-work rule add that a suggestion's email is started by a person and is not a notification from unattended work.
  3. `docs/screens.md`: rewrite "Suggestions (depth contract)" and add "The owner's changes of 9 December 2026" to section 12 with the proposed words: the panel's sentences (R11), the line about pasting or dropping a screenshot with its limits (R21), the line about whose name the email carries (R22), the outcome lines (R9), the list's email words (the table in High-Level Technical Design), the withdraw line (R13) and the mail's make-up (R6).
  4. `docs/contracts/depth.md`: correct the stage-and-action row and the `suggestion` record row, and add section 22 after section 21. Section 22 holds the routes, how the unchanged record is used (KTD3), the activity actions (KTD7), the settings, the limits (R2), exactly what leaves the workbench and what does not, the one place a screenshot can rest (R7), and that the settings are empty by default and in every test.
  5. `docs/review-pack/threat-model.md`: correct "has no way to send mail at all" and "calls nothing but", drop the suggestion from the list of model answers, and add the new boundary: a person's paste leaving, the mail outliving anything deleted in the workbench, the mail password reaching the API container, and the sender account keeping a copy of what it sent.
  6. `docs/review-pack/data-flow.md` and `.mmd`: add the arrow from the API to the mail server and on to the inbox, with its row, and correct the sentence that begins "The API calls nothing else", which lists the API's only calls out. Render the picture again from the changed source (`data-flow.png`, `data-flow.svg`, `data-flow.excalidraw`), as `docs/review-pack/README.md` asks after the system changes shape. If the picture cannot be rendered here, say so in the pull request and leave the three files unchanged.
  7. `docs/review-pack/decisions.md`: add a row for point 74 in the form its test expects.
- **Execution note:** Citations in `docs/review-pack/` must resolve to files and symbols that exist. Cite `api/app/suggestions/mail.py` only in the commit that creates it (U2).
- **Patterns to follow:** point 73 of `docs/plan.md` section 14; section 21 of `docs/contracts/depth.md`; "The owner's changes of 8 December 2026" in `docs/screens.md`.
- **Test scenarios:** Test expectation: none -- prose. The review-pack tests are the check: every decision row resolves to its source, every cited file and symbol exists, and the pack holds no Azure host name and no identifier.
- **Verification:** `api/tests/test_review_pack.py` passes. No file holds the inbox's address or its domain.

### U2. The mail module, its settings and the health word

- **Goal:** One module that sends a suggestion's message to the one inbox, with a stand-in and settings that are empty by default.
- **Requirements:** R5, R6, R7, R8, R16, R18, R19; KTD1, KTD2, KTD5, KTD6, KTD8.
- **Dependencies:** U1.
- **Files:** `api/app/suggestions/mail.py` (new), `api/app/config.py`, `api/app/main.py`, `api/app/schemas.py`, `api/tests/conftest.py`, `api/tests/test_suggestion_mail.py` (new), `.env.example`, `docs/review-pack/threat-model.md` and `docs/review-pack/data-flow.md` (citations of the new module).
- **Approach:**
  1. Settings, all empty by default: `SUGGESTION_INBOX`, `SUGGESTION_SMTP_HOST`, `SUGGESTION_SMTP_PORT` (587), `SUGGESTION_SMTP_USERNAME`, `SUGGESTION_SMTP_PASSWORD`, `SUGGESTION_MAIL_FROM`, `SUGGESTION_ORIGIN` (what this copy calls itself in the mail) and `SUGGESTION_OUTBOX_DIR`.
  2. Start-up validation beside `check_connections`, raising `SettingsError` with no value in it (R16). The group that is all set or none is the inbox, the host, the user name, the password and From. The port's default counts as unset, and the origin and the outbox folder stand outside the group.
  3. The module builds the message from the text, the person, the screen, the time and the screenshots (R6), then hands it to the sender chosen from settings.
  4. Lines the workbench adds are cleaned of control characters. The person's words are not altered.
  5. `suggestion_mail` joins the health answer (KTD8).
  6. `conftest.py` forces the mail settings and the outbox folder empty before the app is imported, and an autouse fixture fails any test that opens an SMTP connection it did not supply.
- **Technical design** (directional, not a specification): the SMTP connection is made through a factory held at module level, as the public hazard connector holds its transport, so a test supplies a scripted stand-in and the guard supplies one that refuses.
- **Patterns to follow:** `api/app/intake/mailbox.py` for choosing from settings; `api/app/outside/public_hazards.py` and `_no_public_service` in `api/tests/conftest.py` for the replaceable connection and its guard; `api/app/storage.py` `status()` for health.
- **Test scenarios** (`api/tests/test_suggestion_mail.py`; this seam catches message make-up, recipient handling and failure mapping; it does not catch real TLS or a real server's replies):
  - Covers AE3. With no mail settings and the outbox folder set, a message with two screenshots is written as one `.eml` file in that folder, holding the text and both attachments, and the outcome is "not set up".
  - Covers AE7. With no mail settings and no outbox folder, nothing is written anywhere and the outcome is "not set up".
  - With every setting present and a server stand-in that accepts, the outcome is "sent"; the conversation shows STARTTLS given a verifying context, a sign-in with the user name and password, the envelope sender equal to `SUGGESTION_MAIL_FROM`, and exactly one envelope recipient, the inbox.
  - The body starts with the text exactly as given, including non-ASCII characters, leading and trailing blank lines and a line longer than 998 characters, and the added lines follow a separator.
  - A text containing lines that look like headers ("To: someone", "Bcc: someone") adds no recipient and no header.
  - The subject line holds the person, role and screen, and has no line break when the screen's path carries one.
  - Attachments are named by number with the extension of their kind, and their declared types are `image/png` and `image/jpeg`.
  - `SUGGESTION_ORIGIN` empty leaves its line out; set, the line is present.
  - Each failure returns "failed" with its fixed sentence and never raises: sign-in refused (535), daily limit (550 5.4.5), message too large (552), recipient refused, connection refused, a time-out (whose sentence says it may or may not have gone), and the server closing the connection.
  - No failure reason contains the inbox's address, the host, the user name or the password.
  - Covers AE6. Each of the five grouped settings set with another missing raises `SettingsError` naming what is missing and no value, including a host set with no inbox. Everything empty raises nothing, and so does the port alone.
  - An inbox or a From equal to `INTAKE_MAILBOX` raises `SettingsError`.
  - Health reads `not_configured` with no mail settings and `smtp` with all of them; neither answer holds an address.
  - The guard: a test that sends with settings present and no stand-in supplied fails with a message saying a test reached a mail server.
- **Verification:** The scenarios pass. `make check` passes with a workspace `.env` that holds mail settings, because the tests override them.

### U3. The suggestion flow in the API

- **Goal:** One multipart post saves the text as typed and sends it; the lists report each row's email state; the model step is gone.
- **Requirements:** R2, R3, R4, R7, R8, R10, R12, R13; KTD3, KTD4, KTD5, KTD7.
- **Dependencies:** U2.
- **Files:** `api/app/suggestions/__init__.py`, `api/app/suggestions/prompts.py` (deleted), `api/app/routers/suggestions.py`, `api/app/events.py`, `api/app/enums.py` (a docstring), `api/tests/test_suggestions.py` (new), `api/tests/test_depth_machinery.py`, `api/tests/test_llm_routes.py`, `api/tests/access/rows_suggestions.py`, `docs/review-pack/model-inventory.toml`, `docs/review-pack/model-inventory.md` (regenerated, never edited by hand).
- **Approach:**
  1. `POST /api/suggestions` takes the text, the screen and the screenshots as one multipart form, in a plain function (KTD4). The form's own validation refuses a post with no text before any other work.
  2. The text is kept as typed (R4). A browser's form sends each line break as CR LF, so the API turns those back into the line breaks typed before it counts or saves. Nothing is trimmed.
  3. Checks before anything is saved: a text with no visible character is refused, then the limits of R2 and the kind by first bytes (KTD5). A refusal is the existing `Refused`, answered as a conflict, in words.
  4. Save the row (KTD3), log `suggestion.kept` for the person, commit, send, log the outcome entry (KTD7) with the count, sizes and SHA-256 hashes (R7), and answer 201 with the row and its email state.
  5. Whatever the send raises is caught: the route logs the error's type without its message, records `suggestion.email_failed` with a fixed sentence, and answers 201 (KTD4).
  6. `GET /api/suggestions/mine` and `GET /api/suggestions` carry each row's email state, read with one query over the activity log for the page. The readers' route loses its `subject` filter.
  7. `/keep` is removed. `/withdraw` is unchanged.
  8. Remove `restate`, the prompts module, the row of the inventory and the entries in the two tests that list sent schemas and task names. Regenerate the inventory page with `uv run python -m uw_evals.model_inventory`.
  9. Register the three new actions in `NOT_EVENTS` and keep the three earlier names.
- **Execution note:** Start with a failing test for the request and response contract: a multipart post answered 201 with an email state.
- **Patterns to follow:** the assistant's message route in `api/app/routers/triage.py` for a form with files and a commit before outside work; `api/app/triage/assistant.py` for reading each file with a cap of one byte over the limit.
- **Test scenarios** (`api/tests/test_suggestions.py`; this seam proves the route, the record and the log together; it does not prove the browser's form):
  - Covers AE1. Text with two PNG files as an underwriter, with a sender that accepts: 201; the row is `kept` with `said` and `restated` both equal to the text, `subject` `other` and no model; the log holds `suggestion.kept` by the person, then `suggestion.emailed`; the state is `sent`.
  - The outcome entry's details hold the count, each size and each SHA-256 hash, and no address, text or image content.
  - Covers AE2. A sender that returns "failed": 201, the row is kept, the state is `failed` with the reason, and the log holds `suggestion.email_failed`.
  - Covers AE3. With test settings, the outbox folder set and no sender supplied, the stand-in runs: the state is `not_set_up` and a file is in the folder.
  - Covers AE7. With test settings and no outbox folder, a post with a screenshot writes no file, and the outcome entry holds the screenshot's size and hash.
  - A sender that raises an error nobody foresaw: 201, the state is `failed` with the fixed sentence, and the API's log line holds the error's type and not its message.
  - The row is committed before the send: a sender stand-in that reads the row from a second session finds it.
  - Leading and trailing spaces and blank lines in the text are kept in `said` and in the message handed to the sender.
  - A text of exactly 4,000 characters whose line breaks arrive as CR LF is accepted, and `said` holds the line breaks as typed.
  - Refused with words and nothing saved or sent: a text of only spaces and line breaks, text of 4,001 characters, five screenshots, screenshots over 10 MB together, a GIF, a PDF, and a WebP file named `.png`.
  - Text of exactly 4,000 characters with four screenshots totalling exactly 10 MB is accepted.
  - A post with no body as each role is answered 422 and the sender is not called.
  - With a model stand-in installed that fails on any call, the post still succeeds.
  - Covers AE5. A row inserted as kept before the change, with a model and a different `restated`, lists with its model, both wordings and state `none`.
  - The readers' list returns only kept rows, newest first; a drafted and a withdrawn row are absent. "Mine" returns the writer's own rows of every status.
  - Withdraw: the writer's kept row becomes withdrawn and leaves the readers' list; another person's row answers 404; a drafted row from before the change can be withdrawn.
  - `POST /api/suggestions/{suggestion_id}/keep` no longer exists, and the access table has no row for it.
  - The three reader roles can list and an underwriter cannot, as before.
- **Verification:** The scenarios pass, with `api/tests/test_review_pack.py`, `api/tests/test_llm_routes.py`, `api/tests/test_depth_machinery.py` and the access table. `uv run alembic check` still reports models and migrations in agreement.

### U4. The Suggest panel

- **Goal:** Type, paste, send once, and see what happened.
- **Requirements:** R1, R2, R4, R9, R11, R13, R21, R22; KTD8.
- **Dependencies:** U3.
- **Files:** `web/src/components/SuggestPanel.tsx`, `web/src/components/SuggestPanel.test.tsx`, `web/src/lib/api/suggestions.ts`, `web/src/lib/api/index.ts`.
- **Approach:**
  1. The client posts a `FormData` holding the text exactly as typed, and reads the health word once when the panel opens (R11).
  2. The panel listens for paste and drop on the whole panel, so a paste works wherever focus is inside it. A screenshot, a copied image and a copied image file paste as pictures; copied spreadsheet cells and a passage of text paste as text. A drop on the panel never lets the browser leave the page.
  3. Focus goes to the box when the panel opens.
  4. Each thumbnail is an `<img>` from a blob URL, revoked on removal, with the edge from the tokens, labelled "Screenshot 1 of 2", with a ghost icon button "Remove screenshot 1". Adding and removing are announced in a live region. After a removal focus goes to the next remove button or the box.
  5. Limits are checked at paste with the words of R2. With screenshots and no words, a line says the words are needed.
  6. The box takes at most 4,000 characters, so the screen cannot produce a refusal by length.
  7. The send button's visible word stays "Send" and its accessible name is "Send suggestion", so it can be told from the two other buttons that read "Send".
  8. Outcomes use the marks: `Working` while sending, `Marked kind="done"` when emailed, plain words when not set up, `Notice kind="failed" role="alert"` for a failed send or a refusal. The emailed and not-set-up outcomes are also announced in the live region. Every button stays `ghost`, since the panel sits on every screen.
  9. "Your suggestions" shows each row's date and state in the words of the table in High-Level Technical Design, and a Withdraw button on the writer's own rows with the line that an email already sent stays sent.
  10. The compose step no longer uses `WrittenByAI`.
- **Execution note:** Which clipboard contents tell a picture from copied cells is not knowable from the code. Try the five cases of step 2 with real clipboards in Chrome and Safari, record what each clipboard held, and build the rule and its tests from that.
- **Patterns to follow:** `web/src/pages/cuo/assistant.tsx` for a removable list of attached files; `ImageView` in `web/src/components/review/AttachmentPreview.tsx` for blob URLs; `web/src/pages/Intake.test.tsx` for a fetch stub that reads a `FormData` body; `web/src/pages/Email.test.tsx` for stubbing `URL.createObjectURL`.
- **Test scenarios** (`web/src/components/SuggestPanel.test.tsx`; vitest catches the panel's states and the request it builds; it does not catch a real browser's clipboard, which the execution note and U5's browser spec cover):
  - Pasting a clipboard that holds one PNG and no text adds "Screenshot 1 of 1", and it is announced.
  - Pasting plain text puts it in the box and adds no thumbnail.
  - Each of the five clipboard cases of step 2, built from what a real clipboard held, behaves as that step says.
  - A paste while focus is on the Send button still adds the screenshot.
  - Dropping a PNG on the panel adds it, and the drop's default action is prevented.
  - Removing the first of two renumbers the other to "Screenshot 1 of 1" and moves focus to its remove button.
  - Covers AE4. A fifth screenshot, one that takes the total over 10 MB, and a GIF are each refused with words; the existing ones stay and nothing is posted.
  - With a screenshot and no words, Send is disabled and the line about words shows.
  - The line about pasting or dropping a screenshot, with its limits, shows when none is attached, on a copy with mail and on one without.
  - Send posts a `FormData` holding the text as typed, with its leading and trailing spaces, the current path and each screenshot.
  - State `sent`: the done mark shows, the outcome is announced, and the box and thumbnails clear.
  - State `not_set_up`: the plain words show with no signal colour, and the box clears.
  - Covers AE2. State `failed`: the failed notice shows the reason, the words and thumbnails stay, and Send is enabled.
  - A refusal from the API shows as a failed notice and keeps the draft.
  - With health `not_configured`, the sentence before sending says nothing is emailed on this copy. With `smtp`, it says the suggestion is emailed as written and screenshots are not kept in the workbench, and the line about whose name the email carries shows.
  - Before the health word arrives neither sentence shows; when the read fails the panel says it could not tell whether suggestions are emailed here.
  - Opening the panel focuses the box.
  - The send button is found by the accessible name "Send suggestion".
  - "Your suggestions" words each of the six kinds of row, and Withdraw on an own row calls the route and the row then reads "Withdrawn".
- **Verification:** The scenarios pass, and `web/src/design-rules.test.ts` passes: no colour, shadow or gradient of the panel's own, and signals only through the marks.

### U5. The readers' list, the browser spec and Bombadil

- **Goal:** Readers see what was emailed and what was not, and the two runners that drive a browser stay safe and green.
- **Requirements:** R10, R12, R18.
- **Dependencies:** U3, U4.
- **Files:** `web/src/pages/Suggestions.tsx`, `web/src/pages/Suggestions.test.tsx` (new), `web/e2e/depth-machinery.spec.ts`, `web/bombadil/workbench.ts`.
- **Approach:**
  1. The columns become When, Who, Suggestion, Email and Screen, in the shared `DataTable`.
  2. A failed row takes the failed mark and `rowTint("failed")`. The other states are plain words.
  3. A row with a model shows its restated wording inside `WrittenByAI` with "In their words" beside it. A row with none shows the text alone.
  4. The Subject filter and its place in the address go; an address that still carries `subject` shows every row.
  5. The opening words cover both kinds of row.
  6. The browser spec types unique words, pastes a small PNG through a synthetic paste event, sends, expects the stand-in's words, then reads the list as a reader. It reads health first and skips the send when the stack's mail is live.
  7. Bombadil's `OUT_OF_BOUNDS` gains a pattern for the accessible name "Send suggestion", since with live settings that button's effect reaches past the workbench. The two other buttons that read "Send" stay in bounds.
- **Patterns to follow:** the existing columns in `web/src/pages/Suggestions.tsx`; the spec in `web/e2e/depth-machinery.spec.ts` that reads a route and skips when a setting is off.
- **Test scenarios** (`web/src/pages/Suggestions.test.tsx`):
  - A `sent` row reads "Emailed"; a `not_set_up` row and a `none` row read their plain words with no signal.
  - A `failed` row shows the failed mark, the reason and the row tint.
  - Covers AE5. A row with a model shows `WrittenByAI` around the restated wording and the person's own words; a row without shows neither.
  - No Subject column or filter is drawn, and a `subject` value in the address does not hide rows.
  - The empty list still reads "No suggestions yet."
  - Browser spec (`web/e2e/depth-machinery.spec.ts`): as an underwriter, a pasted PNG appears as a thumbnail, Send answers with the stand-in's words, and a reader then finds the words in the list with "Not emailed: no mail set up".
- **Verification:** vitest passes. The browser spec passes against the workspace stack, twice on one seed.

### U6. Going live on Azure

- **Goal:** One script for the owner, and links that pass the settings on.
- **Requirements:** R15, R17, R18, R19; KTD9.
- **Dependencies:** U2.
- **Files:** `infra/azure/setup-suggestion-mail.sh` (new), `infra/azure/deploy-review.sh`, `.github/workflows/review-link.yml`, `README.md`.
- **Approach:**
  1. `setup-suggestion-mail.sh` follows `setup-mailbox.sh`: it checks the GitHub and Azure sign-ins, then asks for the inbox, the SMTP host (default `smtp.gmail.com`), the port (587), the user name, the From address (default the user name) and the password, read without echo.
  2. When the user name or the From address is the inbox itself it warns that the password can read that whole mailbox, and asks before going on.
  3. Before storing anything it sends one test message to the inbox with those values, verifying the certificate, and stops with the server's reply if that fails.
  4. It stores the inbox's address, the user name, the From address and the password as the Key Vault secrets `suggestion-inbox`, `suggestion-smtp-username`, `suggestion-mail-from` and `suggestion-smtp-password`, and the host and the port as the repository variables `SUGGESTION_SMTP_HOST` and `SUGGESTION_SMTP_PORT`. It is safe to run again, and running it again replaces the four secrets.
  5. `deploy-review.sh`: for a link that is not a twin, with the host variable set, read the four secrets and mask each. With everything present, add the secrets and the settings to the API container, with `SUGGESTION_ORIGIN` set to the link's name. With anything missing, pass none and warn, as the mailbox block does.
  6. The build summary gains one line, from health: suggestions on this link are emailed, or are listed only. It never prints an address.
  7. `review-link.yml` passes the two variables as names only. No address passes through the workflow.
  8. `README.md` describes the set-up beside the mailbox's.
- **Execution note:** This is shell and deploy configuration. Prove it by running the script's own checks and by building the app definition with dummy values, not by unit tests.
- **Patterns to follow:** `infra/azure/setup-mailbox.sh` for prompts, the Key Vault write and the repository variables; the mailbox block and `write_spec` in `infra/azure/deploy-review.sh` for a conditional secret and its `secretRef`.
- **Test scenarios:** Test expectation: none -- shell and deploy configuration with no unit seam. The checks are in Verification.
- **Verification:**
  - `bash scripts/gstack/health.sh shell` passes shellcheck on both scripts.
  - The `jq` program of `write_spec`, run with dummy values, yields valid JSON three ways: with the mail values (the four secrets and the settings present on the `api` container only), without them (the definition unchanged from today's), and for a twin (never present).
  - The set-up script, given a wrong password against the real server, stops at the test message and stores nothing. This check is the owner's, in step 2 of "Going live".

---

## Verification Contract

| Gate | Command | Applies to |
|---|---|---|
| Lint, type-check and every unit test | `make check` (run vitest under Node 22, as CI does) | all units |
| Models and migrations agree | `cd api && uv run alembic check` | U3 |
| The inventory page is fresh | `uv run python -m uw_evals.model_inventory --check` | U3 |
| Shell | `bash scripts/gstack/health.sh shell` | U6 |
| Browser tests on the workspace stack | `bash scripts/conductor/up.sh`, `make reseed`, then `cd web && E2E_BASE_URL=http://localhost:<web port from .env> pnpm test:e2e` | U4, U5 |
| Seen in a real browser | On the workspace stack, with `SUGGESTION_OUTBOX_DIR` set in the workspace `.env`: send one suggestion with a pasted screenshot, open the `.eml` file, and capture the panel and the readers' list in the not-set-up outcome. Capture the emailed and failed states with the API's answer stubbed in the browser, and name those screenshots as stubbed in the hand-over. Screenshots go under `.context/` | U4, U5 |
| The paste cases | The five clipboard cases of U4, tried with real clipboards in Chrome and Safari | U4 |

No gate sends mail. The real send is the owner's, in "Going live".

---

## Definition of Done

- R1 to R13 and R15 to R22 hold, and AE1 to AE7 are each covered by a passing test.
- `make check` passes, and the browser tests pass against the workspace stack.
- No model call remains for a suggestion, and the inventory holds no `suggestion.restate` row.
- No migration and no permission change is in the diff.
- No file in the repository holds the inbox's address or its domain, and `docs/review-pack/` holds no host name and no identifier.
- The two `AGENTS.md` headings quoted in `docs/review-pack/decisions.md` are unchanged word for word.
- Code from approaches that were tried and abandoned is removed from the diff.
- The pull request says what was not done: the role manuals, and the first real send.

---

## Going live

These are the owner's steps. None is done by the implementer.

1. Choose the sender account. A consumer Google account kept only for this is the simplest: turn on 2-Step Verification and create an app password for it. A Workspace user works only where its organisation allows app passwords, and the script's test message tells at once.
2. From this branch's checkout, run `infra/azure/setup-suggestion-mail.sh`. Give it a wrong password once first, and check that it stops at the test message and stores nothing. Then run it for real: the inbox is the address named on 9 December 2026. Check that the test message arrived, look in spam, and add a filter there if it was filed as spam.
3. Merge the pull request. The push to `main` rebuilds the `main` link with the settings; its build summary should say suggestions on this link are emailed. If the script is run after the merge, run the "Review link" workflow by hand on `main`.
4. On the `main` link, send one suggestion with a pasted screenshot and check the inbox. A failure shows in the panel and in the Suggestions list with its reason.
