---
title: Preliminary score, and one button for the paid AI work - Plan
type: feat
date: 2026-12-30
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
---

# Preliminary score, and one button for the paid AI work - Plan

## Goal Capsule

- **Objective:** In the review of a submission nothing calls a model until a person presses one button. That button says beforehand what it starts and what is known of its cost. Until it has done its work the score says "Preliminary"; afterwards the old score is crossed out beside the new one, and the page says why.
- **Means:** One record for each press, `ai_check` (KTD1). One module starts and works the check (KTD3), one says what it stands for and so whether the score is preliminary (KTD2). The three places that called a model by themselves, and the three other buttons that did, go (KTD4). The page "AI check" takes the place of "Underwriter agent" in the topic list (KTD6).
- **Authority:** `AGENTS.md`, then this plan. The owner decided in December 2026: "yes, move the summary and playbook check behind the agents button." "Because there should really be one additional button to push, to call for additional action, and that is to trigger the underwrite agent, because that costs extra money. Everything else should be just really pulling up more information." The agents "Only after the start" of the review. And on 30 December 2026: a document that arrives after the AI check is checked only after a click, and one part again can be run only on the page "AI check". The words on screen in this plan are final.
- **Draft:** The coordinator hands over two patches with code and tests, the server and the pages. They stand on `main` with "Every click shows what it changed" as it was merged (`df4637f`, pull request 196). They were built and run outside the checkout; every figure and proof below comes from them. They prove that the plan works and are not applied: the coder writes the code from this plan. Their tests may be taken over, each one after it has been read against this plan and against "Six rules for the tests". Where draft and plan differ, the plan counts. Documents, manual and pictures are not in it, except the five lines in three files of `docs/review-pack/` that a test compares with the code.
- **Stop conditions:** Stop and report when a word on screen would have to differ from this plan; when an existing test other than those under "Existing tests" fails or would have to change; when more would have to be stored than the one table, or another permission or library added; when anything other than the paid button would call a model for a submission in review, apart from the reading of incoming emails and the AI greeting in a draft; or when the change passes 1,900 added lines outside tests and documents ("Size").
- **Execution profile:** One pull request, one coding session, two groups of commits: U1 to U5 the server, U6 to U11 the pages and the documents. It needs the release "Every click shows what it changed" on `main`. No model is called while it is built: every test runs on recorded or made-up answers.

---

## Product Contract

### Summary

"Start risk review" spends nothing any more. The score reads "Preliminary" everywhere it stands. On the topic "AI check" one dark button with a coin and "(paid)" starts what is missing: the agents for the file's lines, the check of the documents against the playbook, and the summary. Beside it stands what is known of the cost. The rest of the review and the hand-off work without it. When it has ended the row "What changed" shows the old and the new score, and the label becomes "Recalculated". If somebody adds a document, a line or another insured afterwards, or a new playbook is approved, the score is preliminary again and the page says why.

### Problem Frame

Today a review spends money in four ways nobody chose: at the start, when a document arrives, every night for every file in review, and with a run of an agent that also starts a playbook reading of its own. Three more buttons on three pages do so without a word about the cost. And the score does not say what stands behind it: the queue knows "Playbook unchecked", but nowhere does it say that no agent has looked, or that one stopped halfway.

There is a fault in the same place. When a playbook is approved while a file is in review, the documents are read under the new playbook, but the score keeps reading the old one. The new flag stands in Triage, and it does not count.

### Requirements

**The one button**

- R1. In a submission's file exactly one kind of control calls a model for the review: the button **Run the AI check (paid)**, on the topic "AI check". It is dark, has a coin and the word "(paid)". No other control on the pages of a file is dark, and none has the coin. (The tick box for the AI greeting in a draft to the broker stays, and says what it costs: table E.)
- R2. Above the button stands what it starts, in a numbered list; directly below it "What it costs", before anything has started. It starts exactly the parts that were listed when it was pressed (table C). Two things can follow from them, and the cost list says so beforehand: the playbook check, if an agent finds something new, and the summary, if what it is based on has changed by then (KTD3). The list and the cost name only what can run on this file.
- R3. It is there only once the review has started, and only for a person who may start it. For everybody else, and before and after the review, one sentence says why it is not there. What was found before stays readable.
- R4. A second press starts nothing: not a double click, not two presses of Enter, not Enter held down, not a second window, not a second person, and not a click sent once more because its answer was lost, also when the first check has ended by then. A mouse click within 600 milliseconds after the button has appeared does nothing, because it was meant for what stood there before.
- R5. The button does only what is missing. A part that is done stays, and nobody pays for it again unless the cost list has named it as what can follow. One part again can be started only on this page, in the closed part "Run a part again" (the owner, 30 December 2026).
- R6. On a phone the button may stand below the window's edge. While it does, the bar at the lower edge says so and leads to it. The keyboard is then on the box with the button and its cost, and never by itself on a button that costs money: not after the bar, not after a start, not after a refusal. The label "Next" never stands at the paid button: it is a choice, not a step.

**What starts by itself: nothing**

- R7. No start of a review, no new document, no changed value, no night and no agent has the documents checked or a summary written. What reads an incoming email and the values in its documents stays as it is, also for an email that arrives during a review ("Scope Boundaries"). What is recommended without a model (endorsements, tier, score, key figures) goes on as before.
- R8. A document that arrives after the check is not read against the playbook by itself. The score is preliminary, and the page says why (the owner, 30 December 2026).
- R9. "Start risk review" says so before and after the click: "No AI runs and nothing is charged.", "No AI was started and nothing was charged."

**Preliminary**

- R10. Beside every score of a file stands "Preliminary" or "Recalculated": in the work queue, on the Overview, in Triage, and in the queue's export. A state without a number ("needs information", "decline suggested") and a score of the earlier rules carry neither.
- R11. It is "Recalculated" when every agent the file's lines call for has finished, the documents were checked against the approved playbook, and nothing they looked at has changed since. The summary does not count: it changes no score. **Without an approved playbook, or without a document in the file, it stays "Preliminary", however much has run,** because nobody has looked at a document. What outside sources found is checked all the same and can move the score. Only where the playbook looks for nothing in a file like this is there nothing to look at, and then the label can change.
- R12. Preliminary again: another insured, a document, a line, a newly approved playbook, a new finding from an outside source, or other playbook passages that apply. The page names the first of these that holds (table F). A dropped line, or a finding that has gone, takes nothing back.
- R12a. Where the score stays "Preliminary" whatever is paid for, the page "AI check" says so at the top, before the click, with the reason (the second table under F). Nobody pays to get rid of the word.
- R13. While a check runs, the label stays as it was at the click, and changes once, at the end. When a review ends, the label stays for good as it was at that moment.
- R14. The page never says "none found" where nobody has looked. Without a check it says that the documents have not been checked. "No flag counted" appears only after a check that has looked.

**After the check**

- R15. On the Overview and on the page "AI check" the row "What changed" says what the check brought: the old score crossed out beside the new one, the label too, and because of which flags, also when a part failed or something changed while it ran. On every other page of the file nothing moves; the bar at the lower edge says it in one sentence and leads to the Overview. Both appear only in a window that had read the file's check before this one ended. On its own page, too, the row takes neither the keyboard nor the page with it, because nobody has just clicked.
- R16. **On the Overview each of three boxes says one thing: the Score box the numbers, the row "AI check" the state, the Summary box only what concerns the summary.** Below the score stands what it was before: "50 before the AI check." This stays, also for a second person and after loading the page again. How far the check is stands there only in Triage, and on the Overview once the review has ended, because the row is not there (table A).

**When it goes wrong**

- R17. Each part ends by itself. What went well stays. The button then reads "Run the AI check again (paid)", does only what is missing, and the page says that this costs again. An agent that stopped at its limit starts from the beginning and can stop there again; the page says that too. If a part that was done is run again and fails, what it had made before still stands: the score stays "Recalculated", the page says so in those words, and the button offers the part once more.
- R18. If no answer comes to the click, the check is read before anything is said, and once more after three seconds, because the click may still be on its way. If a check is there that was not there before, the page shows it, running or ended, and says nothing of a failure. Only when the workbench has refused does the page say "Nothing was started." with the reason. When there was no answer and nothing is there, it says "Nothing was started so far.", and that a second try starts only once. If the check cannot be read either, there is no button until it can.
- R19. If the workbench stopped while a check was at work, the check is closed after ten minutes with that reason. Nothing is started again by itself.
- R20. While a check runs, the hand-off, the decline and the withdrawal are not held up. Their forms say that they stop it and that what it has cost so far is still charged. The step at work ends, no further one begins, and the label keeps what had finished at that moment (R11, R13): "Preliminary", unless every agent and the check of the documents had already ended.
- R21. With AI off the page says so, and the review and the hand-off work to the end. Where only the agents can run (an installation at a customer's), the button starts them alone, and the page says that the other two cannot run there.

**What the review needs without it**

- R22. A file whose AI check never ran can be reviewed, handed off and recorded as before. At the hand-off the page says "The score of 50 is preliminary. You can hand off anyway."
- R23. Files that are in review when this goes live keep everything: findings, flags, summaries. A file with an agent's run has a check for it from the first moment; a file without one is "not run yet", and the button starts only what it lacks.

**The fault (item 128)**

- R24. A flag from a reading under a newer playbook counts at once, also when only a person's decision on a flag has the file scored. A score that missed it is made good in the night. No model is called for either.

### Words on screen

Square brackets mark what comes from the file. ~~Old~~ is crossed out, **new** is the new value's look, as in the release before.

**A. At the score**

| State | Beside the score | Below it |
|---|---|---|
| Not run | Preliminary | "The AI check has not run yet." |
| Not run, and AI is off | Preliminary | "The AI check is not available here." |
| Not run, and the review is over | Preliminary | "The AI check was not run." |
| Running | as it was | "The AI check is running." |
| Not complete, score as before | Preliminary | "The AI check is not complete." |
| Not complete, the score moved | Preliminary | "[50] before the AI check, which is not complete." |
| Something changed since | Preliminary | "The AI check no longer covers the whole file." |
| Done, the score moved | Recalculated | "[50] before the AI check." |
| Done, the same score | Recalculated | "Also [50] before the AI check." |
| Done, and a person changed something since | Recalculated | "[50] before the AI check, [35] after it." |
| Done, no score before | Recalculated | "No score before the AI check." |
| The check cannot be read | nothing | "Could not load the AI check." |

**On the Overview of a file in review** only the sentences stand that begin with a number, with "Also" or with "No score before"; the row "AI check" beside it says the others in its own words. The label always stands. Triage, and the Overview after the review, have the whole table.

The work queue and its export have the first column only. The export writes "50 (Preliminary)".

**B. The row "AI check" in "Continue review",** between what is still open and "Results so far"

| State | Words | Link |
|---|---|---|
| Not run | "Optional, costs money. Not run yet: the agents have not looked through the file, the documents are not checked against the playbook and no summary is written. One button does all three." With two: "… One button does both." With one: "… One button does it." Where the file has no documents: "… what outside sources found is not checked against the playbook …", and nothing of it if there is nothing | See what it does and costs |
| Not run, information missing | "Optional, costs money. Not run yet. [Industry type] is missing, so there is no score. The AI check can look for evidence, but it enters no value." | the same |
| Not run, the guide suggests declining | "Optional, costs money. Not run yet. It can look for evidence, but it does not change the guide’s suggestion to decline." | the same |
| Not run, and this person may not start it | "Not run yet. Your access does not include starting it." | none |
| AI off | "Not available here: AI is off. The score of [50] stays preliminary. That does not hold up the review." | none |
| Not run, and nothing of it can be started | "Not run yet. [The casualty agent] cannot run yet: the instructions for the agents are not approved. The score of [50] stays preliminary." | none |
| Running | "Running. You can go on working." | See the progress |
| Done | "Done on [date and time]: [1 red flag counted, not yet confirmed]." or "Done on […]: no flag counted." The same whether the score moved or not; the numbers stand in the Score box | What the agents found |
| Done, no score | "Done on […]. There is still no score: [industry type] is missing." or "… The guide still suggests declining this submission." | the same |
| Done, and no summary could be written | the words for "Done", then "The summary could not be written." | See what it does and costs |
| Done, and a part failed when it was run again | "Done: [1 red flag counted, not yet confirmed]. [The casualty agent] was run again on [date and time] and failed. What was found before still stands." At its limit: "… and reached its limit of [$3.00]. What …" The playbook check: "The check of the documents was run again on […] and failed. What …" The summary: "Done: […]. Writing the summary again failed. The one from before still stands." No date stands after "Done", because it would be that of the run that failed | See what it does and costs |
| A part failed | "Not complete: [the property agent] failed. The score of [50] stays preliminary." At its limit: "… reached its limit of [$3.00]." All parts: "The AI check failed. …" | See what it does and costs |
| Only an agent ran, before this release | "Not complete. Still to do: [the check against the playbook and the summary]. The score of [50] stays preliminary." | the same |
| No document was checked | "Not complete. The documents were not checked: [no playbook is approved yet / this file has no documents]. The score of [50] stays preliminary." | See what it does and costs, or What the agents found if nothing is missing |
| An agent cannot run yet | "Not complete. [The casualty agent] cannot run yet: the instructions for the agents are not approved. The score of [50] stays preliminary." | none, unless an agent has run on this file |
| Something changed since | "[The reason of table F] The score is preliminary." | See what it does and costs |
| An agent's result waits for somebody to accept it | "Not complete. What [the property agent] found waits for somebody to accept it. The score of [50] stays preliminary." | the same |
| Where only agents can run | "Not complete. The check against the playbook and the summary cannot run here. The score of [50] stays preliminary." | What the agents found |

Where several of the reasons for "Not complete" hold, the first of these is said: what failed or reached its limit, what is still to do, what waits for somebody, the documents, what cannot run.

Flags are counted as the score counts them, each passage once: "1 red flag and 2 green flags counted", then ", not yet confirmed" or ", 2 not yet confirmed". When flags count, a second link stands beside the first: "The flag in Triage", "The flags in Triage".

**C. The page "AI check"**

| Place | Words |
|---|---|
| At the top, above the parts, when something has changed since | "[The reason of table F] The score is preliminary." |
| In the same place, when the score stays preliminary whatever runs | "The score of [50] stays preliminary: [this file has no documents to check]." (the second table under F) |
| Above the list | "Optional. One click starts three things:" ("two things", "one thing"; after a check, or when a part is done or cannot run: "what is missing") |
| The list | "The [casualty agent looks] through the file for evidence." With two: "The casualty and property agents look …" · "The documents are checked against the playbook. A flag that counts changes the score of [50]." On a file without documents, if there is something: "What outside sources found is checked against the playbook. A flag that counts changes the score of [50]." · "A summary of the file is written." |
| Below it | "The AI decides nothing and changes no value in the file." |
| The button | **Run the AI check (paid)**, after a check **Run the AI check again (paid)** |
| "What it costs" | One line for what is in the list, one for what can follow, one for the rest: the two tables below |
| While it starts | "Starting" beside three moving dots |
| The workbench has refused | "Nothing was started. [The reason of table G]." |
| No answer, and no new check is there | "Nothing was started so far. The workbench did not answer. You can try again: it starts only once." |
| While it runs | "Running. You can go on working." and each part with "Waiting", "Working" or its result |
| Each part afterwards | "[2] findings. They change nothing by themselves." · "Nothing found." · "1 red flag counted, not yet confirmed." · "Written." · "Failed. [The reason]." · "Stopped at its limit of [$3.00]. What it found until then is kept below." · "Done. What it found waits below for somebody to accept it." · "No longer covers the whole file." · "Not done yet." · "Not available here." · "No playbook is approved yet." · "This file has no documents." · "The playbook looks for nothing in a file like this." · "Cannot run yet: the instructions for the agents are not approved." |
| Links there | "See it in Triage" / "See them in Triage", "Read it on the Overview", and at the end "Back to the review" |
| No button, before the review | "The AI check can run once the review has started." |
| No button, after it | "The AI check was not run on this file." If it was run: nothing |
| No button, AI off | "Not available here: AI is off. The review and the hand-off work without it." |
| No button, no right | "Your access does not include starting the AI check." |
| Run a part again (closed) | **Run the casualty agent again (paid)**, **Run the property agent again (paid)**, **Check the documents again (paid)**, on a file without documents **Check what was found outside again (paid)**, **Write the summary again (paid)**, and the cost of each (below) |
| The bar on a phone | "The AI check is optional and costs money." and the link "See its button and what it costs" |
| Below all | "What the agents found", with each agent's run as before. While no agent has run, nothing |

**What "What it costs" says, line by line,** in this order. A line stands only where its row holds; a part that cannot run on this file is never named.

| When | Line |
|---|---|
| One agent is in the list | "The agent: a limit of [$3.00]. The last step of the run can go over it." |
| Two agents are in the list | "The agents: a limit of [$3.00] each, two for this file. The last step of a run can go over the limit." |
| The playbook check and the summary are in the list | "The playbook check and the summary: extra, usually less than $1 together. They have no limit." |
| Only one of these two is | "The playbook check: extra, usually less than $1. It has no limit." or "The summary: extra, usually less than $1. It has no limit." |
| No agent is in the list | the two lines above without "extra, " |
| An agent is in the list, and the playbook check is not but can follow | "If the agent finds something new, the playbook check can run again too: usually less than $1, without a limit." |
| The same, and the summary is done | in place of the line above: "The playbook check can run again too if the agent finds something new, and the summary is written again if what it is based on has changed by then: usually less than $1 together, without a limit." |
| The summary is done, an agent or the playbook check is in the list, and the playbook check cannot follow | "If what the summary is based on has changed by then, the summary is written again too: usually less than $1, without a limit." |
| An agent in the list had stopped at its limit | "[The property agent] starts again from the beginning and can stop at its limit again." Two: "… start again from the beginning and can stop at their limit again." |
| Another part in the list had failed | "What failed costs again." |
| Any part is done | "Nothing else runs, and nothing else costs anything." |

With two agents in the list the lines on what can follow say "the agents find". **The playbook check can follow** when it is done, and also when there was nothing for it to look at yet: no document and nothing from outside. In the second case it has never run, and the word "again" goes: "… the playbook check can run too: …". It cannot follow without an approved playbook, where the playbook looks for nothing in a file like this, where only agents can run, and when it was missing at the click and nobody asked for it.

**Every state of the list.** The line for the agents comes first in rows 1 to 9. The lines on a limit and on a failure come in before "Nothing else …" wherever they hold.

| | In the list | Not in the list | What the box says after the line for the agents |
|---|---|---|---|
| 1 | one or two agents, playbook check, summary | – | both, extra |
| 2 | one or two agents, playbook check | summary done | playbook check, extra · the summary can follow · nothing else |
| 3 | one or two agents, summary | playbook check done | summary, extra · the playbook check can run again · nothing else |
| 4 | one or two agents | both done | both can follow · nothing else |
| 5 | one or two agents, summary | nothing for the playbook check to look at yet | summary, extra · the playbook check can run |
| 6 | one or two agents | the same, and the summary done | both can follow, without "again" for the playbook check · nothing else |
| 7 | one or two agents, summary | the playbook check cannot run | summary, extra |
| 8 | one or two agents | the same, and the summary done | the summary can follow · nothing else |
| 9 | one or two agents | neither can run here | no further line |
| 10 | playbook check, summary | the agents done, or not able to run | both, without "extra" · nothing else, if an agent is done |
| 11 | playbook check | summary done | playbook check, without "extra" · the summary can follow · nothing else |
| 12 | summary | the rest done, or not able to run | summary, without "extra" · nothing else, if a part is done |

If one agent is in the list and the other is done, "Nothing else runs, …" ends the box in every row. If nothing is in the list, there is neither button nor box.

**The cost in "Run a part again".** One click there runs one part, so each part that is done has a line of its own, and the line names what can follow in the words of the table above:

- "An agent: a limit of [$3.00]. The last step of the run can go over it." and then the line on what can follow.
- "The playbook check: usually less than $1, without a limit." and, if the summary is done, "If what the summary is based on has changed by then, …".
- "The summary: usually less than $1, without a limit."

**D. When it has ended**

| | Words |
|---|---|
| The row, score moved | "The AI check is done. Score: ~~50~~ **35**, ~~Preliminary~~ **Recalculated**, because [1 red flag] counted. New: **[a summary and 2 findings].**" The reason is what the score counts now and did not count before, or the other way round: "because [1 green flag] counted and [1 red flag] no longer counted" |
| The row, score moved, but by no flag | "The AI check is done. Score: ~~50~~ **35**, ~~Preliminary~~ **Recalculated**. No new flag moved it: something else has changed since the score was last worked out. New: **[…].**" |
| The row, same score | "The AI check is done. Still [50], ~~Preliminary~~ **Recalculated**: no flag counted. New: **[…].**" |
| The row, a score where there was none | "The AI check is done. Score: 35, ~~Preliminary~~ **Recalculated**. [1 red flag counted.] New: **[…].**" |
| The row, no score | "The AI check is done. [No flag counted.] There is no score. New: **[…].**" |
| The row, a part failed | "The AI check is not complete: [the property agent failed]. Score: ~~50~~ **35**, because [1 red flag] counted, and preliminary. New: **[a summary and 2 findings].**" The same score: "… Still [50], and preliminary. New: **[…].**" |
| The row, a part failed when it was run again | "[The casualty agent] was run again and failed. What was found before still stands. Still [35]: [1 red flag] counted." At its limit: "… was run again and reached its limit of [$3.00]. …" "The check of the documents was run again and failed. What was found before still stands. …" "Writing the summary again failed. The one from before still stands. …" After it the score as in the rows above |
| The row, no document was checked | "The AI check is not complete: the documents were not checked. Still [50], and preliminary. New: **[…].**" If what was found outside moved the score: "… Score: ~~50~~ **35**, because [1 red flag] counted, and preliminary. New: **[…].**" |
| The row, something changed while it ran | "The AI check is done. Still [50], and preliminary, because something changed while it ran. New: **[…].**" or "… Score: ~~50~~ **35**, because [1 red flag] counted, and preliminary, because something changed while it ran. New: **[…].**" If a part failed as well, the words for that stand, and nothing is said of the change here; the row "AI check" names it |
| The row, one part was run again while others are left behind | the same without "because something changed while it ran": it had changed before |
| The bar, other pages | "The AI check is done. Score [50], now [35]." · "… Still [50]." · "… Score now [35]." · "The AI check is not complete." · "The AI check is not complete. Score [50], now [35]." · if something changed while it ran: "The AI check is done. Score [50], now [35], and preliminary." or "The AI check is done. Still [50], and preliminary." · if a part failed when it was run again: "[The casualty agent] failed. The score stays [35]." or "… reached its limit of [$3.00]. The score stays [35]." ("The check of the documents failed. …", "Writing the summary again failed. …"). With "See what changed" and "Close" |

"New: …" stands only when there is something new: a summary this check has written, and what its agents found.

**E. The other pages**

| Page | Was | Becomes |
|---|---|---|
| Triage, below the decision | "Start risk review records your decision to continue. It starts document checks, a summary and endorsement recommendations where available. …" | "Start risk review records your decision to continue and lets the endorsement rules run. No AI runs and nothing is charged. Open items stay open. Cannot be undone." |
| Triage, the form to send on | "Sending on starts …" | "Sending on lets the endorsement rules run. No AI runs and nothing is charged. Cannot be undone." |
| The row after the start | document checks, summary, score | "New: **[9] endorsements recommended.** No AI was started and nothing was charged. Tier, score and open items are unchanged." Until they are there: "… Endorsement recommendations have been started.", after 20 seconds "… Not there yet: endorsement recommendations." The one "Refresh" stands below, in "Results so far", and what it finds comes into this row too. The start itself moves none of the three. If one of them has moved meanwhile, that is somebody else's work, and the row says only "[4] items are still open." |
| Overview, "Earlier work" | an entry for each agent somebody started | one entry for the click: "Started the AI check: [the casualty agent, the check against the playbook, the summary]", with the name and the time. What the check then does by itself is not listed there |
| Triage, "Flags from the playbook" | "Not read for the playbook yet." and a button | "The documents have not been checked against the playbook. That is part of the AI check, which is optional and costs money." with "See what it does and costs". On a file without documents, if there is something else to check: "What outside sources found has not been checked against the playbook. …". Before the review: "… That is part of the AI check, which can run after the review has started." While it runs, without a link: "The documents have not been checked against the playbook yet. The AI check is running." Where it cannot run, without a link: "The documents have not been checked against the playbook. [Not available here. / This file has no documents. / The playbook looks for nothing in a file like this.]" After a change: "Read for the playbook v[1] […]. That does not cover the file as it is now. That is part of …", and while it runs "… That does not cover the file as it is now. The AI check is running." If the documents are checked once more without a change, only "The AI check is running." stands behind the reading. Without an approved playbook it stays "There is no approved playbook yet." Closed, the part says "documents not checked yet" or "not checked since the file changed" |
| Summary | "No summary has been written yet." and a button | "Not written yet. It is part of the AI check." No link: the row "AI check" on the same page has it. While it is written: "The summary is being written." After the review: "No summary was written." Below a summary: "Written by the AI check that [name] started." When a value has changed: "A value it cites has changed since it was written ([date])." and, for whoever may start it, while the review goes on and no check runs: "It can be written again on the page “AI check”, which costs money." |
| Above the hand-off button | "[4] items are still open. You can hand off anyway." | "[4] items are still open and the score of [50] is preliminary. You can hand off anyway." Without open items: "The score of [50] is preliminary. You can hand off anyway." |
| Hand-off, decline, withdraw, while it runs | – | "The AI check is still running. [Handing off] stops it, and what it has cost so far is still charged." ("Declining", "Withdrawing") |
| Drafts for the broker | "Use AI for the greeting and closing" | "Use AI for the greeting and closing (paid, about 2 cents)" |
| Intake | "… is held for review." | "… is held for review. AI reads each new email, which costs a little each time." |
| Work queue, score | "Playbook unchecked" | "Preliminary" or "Recalculated" |
| Topic list | "Underwriter agent" | "AI check" |

**F. Why the score is preliminary after a check,** the first that holds

| | Words |
|---|---|
| Another insured | "The insured changed after the AI check." |
| A document added or taken away | "The documents changed after the AI check." |
| A line added | "A line was added after the AI check." |
| A new playbook | "A new playbook was approved after the AI check." |
| A new finding from outside | "New findings from outside sources arrived after the AI check." |
| Other passages apply | "Other parts of the playbook apply to this file since the AI check." |

**Why it stays preliminary whatever is paid for,** the first that holds. The sentence stands at the top of the page "AI check" while the file is in review, has a score and AI is on, before the click and after it. If a reason of the table above holds too, that reason stands before it, and "The score is preliminary." goes.

| | Words |
|---|---|
| No playbook is approved | "The score of [50] stays preliminary: no playbook is approved yet." |
| The file has no document | "The score of [50] stays preliminary: this file has no documents to check." |
| The agents' instructions are not approved | "The score of [50] stays preliminary: the instructions for the agents are not approved." |
| The playbook check, or an agent, cannot run in this installation | "The score of [50] stays preliminary: [the check against the playbook] cannot run here." |

The work queue shows "Preliminary" for all of them, before the check and after it, and gives no reason: it never does. When the first document arrives, or a playbook is approved, it is the ordinary case: the score is preliminary, and the button offers the check.

**G. What the server says**

| Case | Words |
|---|---|
| A check runs already | "The AI check is already running on this file" |
| The page was older than the file | "What this file needs has changed since you opened it" |
| The workbench stopped | "The workbench stopped while this was working" |
| The review ended first | "The review ended first" |
| Anything unexpected | "It stopped unexpectedly" |
| Activity | "Started the AI check: [the casualty agent, the check against the playbook, the summary]" · "The AI check is done" · "The AI check is not complete: [the summary] did not finish" · "The AI check is not complete", when nothing failed and the score stays preliminary |

### Acceptance

- AC1. A review from the start to the hand-off without the AI check: no call to a model, the words of tables A, B and E, "Preliminary" in the queue, the hand-off done (`ai-check.spec.ts` "the start of a review runs no AI, and with AI off the page says so and the hand-off works").
- AC2. The whole check by mouse at 1440 and at 390 pixels: a double click starts one check with exactly the listed parts; Triage does not move while it ends; the bar, the row and the mark say what table D says; after loading the page again the plain fact stays, without a mark (`ai-check.spec.ts` "one click starts the check once, and every page says what it brought: … wide").
- AC3. A part that failed: the others stay, the next click does only what is missing (`ai-check.spec.ts` "a part that failed: …"; `test_ai_check.py` `test_a_part_that_fails_leaves_the_others_and_the_next_click_does_only_that`). A part that was done and fails when it is run again: the score stays "Recalculated", the words of tables B and D for it, and the next click starts it (`test_a_part_that_failed_when_run_again_leaves_the_score_and_the_next_click_can_start_it`, for an agent, the playbook check and the summary; `ai-check.test.ts`, "an agent run again failed" and the cases after it).
- AC4. Starting the review, a changed value or a document that has been read in, and every job of the night call no model (`test_starting_the_review_new_facts_and_the_night_call_no_model`).
- AC5. Every row of table F, on the page and in the queue (`test_what_changes_after_the_check_makes_the_score_preliminary_again`, five cases; for the passages `test_playbook.py` `test_a_change_of_lines_leaves_a_gap_and_the_next_reading_retires_what_no_longer_applies`), and what takes nothing back (`test_what_is_taken_away_leaves_the_score_recalculated`).
- AC6. Two people, two windows, two presses at the same moment, a click sent a second time: one check (`test_a_second_person_starts_nothing_while_it_runs`, `test_a_click_sent_a_second_time_starts_nothing`; `ai-check.test.tsx` "starts once for two presses of a key before the answer"). A lost answer: nobody is told that nothing was started when it was (`ai-check.test.tsx` "does not take a check for unstarted that had already ended when its answer was missed", "looks once more for a start still on its way before it says that nothing was started", "looks once more also when the first look was lost with the answer, and then says what became of the click", "says that nothing was started so far, and the next click cannot start a second one"; `ai-check.spec.ts` "a part that failed: one click starts only what is missing, and a lost answer starts nothing twice", with Enter held down).
- AC7. A review that ends stops the check and keeps its label; afterwards nothing changes it (`test_a_review_that_ends_ends_the_check_and_the_label_stays`, `test_a_review_that_ends_unread_since_a_change_ends_preliminary`, `test_after_the_review_nothing_makes_it_preliminary_again`).
- AC8. The label moves once, when the whole check has ended, and the file's version rises with it (`test_the_label_changes_once_when_the_whole_check_has_ended`).
- AC9. A check that a stopped workbench left is closed after ten minutes, and one still at work is not (`test_a_check_a_stopped_workbench_left_is_closed_in_words`).
- AC10. The migration on a file with earlier runs, documents before and after them, and a run that was still working; and back again (`test_migrations.py` `test_0036_keeps_each_earlier_agent_run_as_a_check_of_the_file_as_it_was`).
- AC11. Item 128: `test_a_flag_read_under_a_newer_playbook_counts_at_once` and `test_the_night_makes_good_a_score_that_missed_the_newer_playbook`. Both fail without the repair.
- AC12. With AI off, without approved instructions for the agents, and where only agents can run: what can run runs, and the page, the row and "What changed" say in the same words what cannot, before the click and after it (`test_with_ai_off_nothing_can_be_started_and_nothing_is_said_to_be_found`, `test_without_approved_instructions_the_rest_runs`, `test_an_installation_with_agents_alone_offers_the_agents_and_stays_preliminary`).
- AC13. Every sentence of tables A to F, one case for each line (`ai-check.test.ts`, `ai-check.test.tsx`; for table E `triage.test.tsx`, `flags.test.tsx`, `summary.test.tsx`, `results.test.tsx`, `handoff.test.tsx`, `WorkQueue.test.tsx`). Two sentences of table E have no case in the draft, and the coder adds one for each: "Use AI for the greeting and closing (paid, about 2 cents)" in a new `drafts.test.tsx`, and "AI reads each new email, which costs a little each time." in `Intake.test.tsx`.
- AC14. The paid look, the dark fill and the coin, stands on a file's pages in one place of the code (`design-rules.test.ts` "draw the primary button and the coin on a submission's pages only for what costs money").
- AC15. Who may start it: the roles in `api/tests/access/rows_agent.py`, and nobody else.
- AC16. In the log only the click stands in the person's name, and what the check does later does not (`test_only_the_click_is_logged_in_the_name_of_the_person`, which holds the entries and their order).
- AC17. **The cost box in every state:** each of the twelve rows of "Every state of the list" in its words, with one agent and with two, and then every combination of the states a part can have. In none is a part named that cannot run, in none is something said to cost nothing that the click can start, and in each what can follow is named with its cost (`ai-check.test.ts` "says in every state of the list what the click costs", "names what can run or follow, and nothing else, whatever state each part is in"). What follows on the server is exactly what the box can name (`test_only_what_the_page_named_follows_a_part_run_again`, `test_what_comes_in_while_the_summary_is_written_again_is_not_checked_unasked`).
- AC18. **Files without a document, or without an approved playbook.** Nothing to look at from the start: the button starts the agent and the summary, the score stays "Preliminary" in the queue and on every page, before the click the page says so, and when the first document arrives the button offers its check (`test_without_a_document_the_score_stays_preliminary_and_the_first_one_is_offered`). Something found outside, and a flag that counts: the score moves, with old, new and the reason, and stays preliminary (`test_what_was_found_outside_moves_the_score_of_a_file_without_a_document`). Nothing to look at until an agent finds something on the web: the playbook check follows by itself (`test_what_an_agent_finds_is_checked_where_there_was_nothing_to_check`). No approved playbook: `test_without_an_approved_playbook_the_score_stays_preliminary`.
- AC19. On the page "AI check" the label "Next" stands at "Overview" in the list of topics, as on every other topic of a file in review, and never at the paid button (`ai-check.spec.ts` "one click starts the check once, …").

### Scope Boundaries

- The reading of incoming emails and of the values in their documents goes on by itself, also for an email that arrives during a review: without it there is no file, and a late document would not be in it. The Intake page now says that it costs a little.
- Drafting rules from an uploaded guide, and the two chats on the configuration pages, keep their buttons as they are. They are no part of a review. Saying there what they cost is a later, small item.
- No list "Needs you", and no message to anybody when a check has ended.
- Nobody is asked to confirm the click a second time. What it costs stands above and below the button.
- No cost is shown beside a finished part except the agents' own, as today: no other price is known to the workbench.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **One row for each click, in the new table `ai_check`.** It holds what the check was started on (the insured, the documents, the lines), how each part ended, the score before and after, and on the latest row the reason why the score is preliminary. The agents' runs, the flags, the summaries and the scores stay where they are; the row points at the runs. Without a table it cannot be done: each reason of table F needs to know what the check looked at, and an agent's run does not say that.
- KTD2. **The reason is worked out by code from those inputs, `app/ai_check/coverage.py`,** and kept on the latest row together with the file's version and the approved playbook it was worked out for. A page or the queue takes it as it is when both are the same, and works it out again when one has moved. So opening the queue costs one read for all rows, and no job has to run through the book after a new playbook. The function that does this is `settle`. While a check runs it changes nothing (R13), and after the review nothing either: a listener for the stage change settles the row one last time as the file leaves.
- KTD3. **The order: the agents side by side, then the playbook, then the summary,** `app/ai_check/check.py`. The documents are checked once, after the last agent, because what an agent finds on the web is read too. The summary comes last, because it speaks of the flags and the score. Each part is saved as it ends; one that fails rolls back its own work and leaves the others. Two parts can follow without having been asked for, and the cost list names them beforehand (table C). **The playbook check** follows the agents when something was found outside that it has not looked at, and at the click it was done or had nothing to look at. Without an agent in the click it never follows. **The summary** follows when what it is based on is no longer what it was, whether this check has changed it or somebody had before the click: it would otherwise still name the old score beside the new one. The sentence therefore says "has changed by then". A part that was missing at the click and that the person did not ask for ("Run a part again" beside something missing) does not follow: the check keeps what was left open. A document that arrives while the agents work starts nothing by itself (R8); if the playbook check runs in this check anyway, it reads that document too.
- KTD4. **What called a model before goes, and is not switched off:** the listeners that read for the playbook and wrote the summary when a review began, the one that read again when documents changed, the nightly jobs `read_changed` and `rewrite_stale`, the routes `POST …/agent/runs`, `POST …/flags/read` and `POST …/summary`, the action `write_summary` and the permission `summary:write`. The agent's tool `start_playbook_reading` keeps its name and now only returns the flags that are held; the definition of the agents gets version 6 for that.
- KTD5. **One permission, `agent:run`, starts everything.** It is held by the same three roles that could start an agent, have the summary written and have the documents read until now (underwriter, assistant, manager), on anybody's file. It is not a deciding action: like asking an outside source, it decides nothing. The action `run_agent` is offered in review only; hiding a finding stays possible before it.
- KTD6. **The topic keeps its address, `topic=agent`.** Old links and saved addresses go on working. Only its name changes.
- KTD7. **The parts that were shown are sent with the click, and the check that was shown** (`{"parts": [...], "seen": "…", "again": false}`; `seen` is the id of the latest check on the page, `null` before the first). If the file needs something else by then, or another check is the latest one, the server starts nothing and says so. The parts keep the promise "exactly what was listed", also with a page that has been open for a day. The server takes from the page what the page may list: every part that is not done, also one that failed when it was run again although what it had made before still stands. `seen` keeps the promise "nobody pays twice": a click whose answer was lost and that is sent once more, by a person or by the network, finds a later check and starts nothing. Without it a part "again" would start a second time once the first check has ended, because nothing else tells the two clicks apart.
- KTD8. **One check at a time for a file is held by the database,** a unique index over the unfinished rows. The answer to a second press is read from it, not guessed.
- KTD9. **The check's state comes with the answer that the Overview already asks for** (`GET …/overview` gets the field `ai_check`). Only Triage and a file opened on another page ask for it once themselves. While a check runs the page asks every three seconds; it stops with the end.
- KTD10. **When the check has ended, its file has a higher version.** The page sees it, reads the file again, and only then shows the row and the marks of "Every click shows what it changed". So old and new score stand in one picture with the file's new state.
- KTD11. **What is said about the cost comes from two sources.** The agents' limit is the setting of the organisation. "Usually less than $1 together" comes from the ten recorded answers of the summary and the playbook check and the list price of the model: 5 to 14 cents for a summary, about 1 cent for a short file's documents, 15 to 50 cents for a hundred pages. It is worded as a rule of thumb, and the sentence after it says that these two have no limit.
- KTD12. **What the check does after the click is logged as the work of the AI, not of the person who clicked.** "Every click shows what it changed" looks after a lost answer whether the newest entry in the person's name is the action they asked for. The check goes on for minutes, and the person goes on working. If its playbook reading, its score and its summary stood in their name, the next lost answer to a click of theirs would read "Nothing changed." although it was saved. So in the person's name stand only `agent.run_started`, one for each agent, and `ai_check.started`; everything after them is the model's or the system's, in this order at its end: `flag.spotted`, `playbook.read`, `rules.evaluated` twice, `triage.scored`, `summary.written`, `ai_check.finished`. Who asked for a summary is still kept with the summary.
- KTD13. **The reason for a new score is the difference between the two scores.** Each check keeps how many passages with a red and a green flag the score counted at the click and at the end, from the score itself (`Score.factors["flags"]`). The number of flags the documents gave would be wrong as a reason: a flag that had counted before the check moves nothing.
- KTD14. **The start goes through neither `useChange` nor `useDecision`.** Both say what a click has changed, and a start changes nothing yet. `ai-check.tsx` therefore has the same three rules of its own: a lock that holds in the click, reading before speaking after a lost answer, and the message that keeps the keyboard. When the check has ended it hands its result to `lastChange` like any other change.

### What is stored

One table, migration 0036, the only one of this step.

| Column | What it holds |
|---|---|
| `submission_id`, `started_by_user_id`, `started_at`, `finished_at` | whose file, who pressed, from when to when |
| `inputs` | the insured, the documents and the lines at the click, and what was missing then and not asked for |
| `parts` | for an agent the run it belongs to; for the playbook and the summary the state and, if it failed, the reason in words |
| `score_before`, `score_after` | the score at the click and at the end; empty if there was none |
| `flags_before`, `flags_after` | how many passages with a red and a green flag each of the two scores counted (KTD13); empty for a run from before this release |
| `gap` | why the score is preliminary, empty when it is not |
| `seen_version`, `seen_playbook_id` | the file's version and the approved playbook for which `gap` was worked out |

**On files that are there already.** The migration writes one row for each earlier run of an agent, with the documents that were there and read when it started, and with today's insured and lines, because those of that day were not kept. `gap` is worked out when the file is next shown. A run that was working while the workbench was stopped for the change ends as "failed" the next time it is read, as after every restart. Nothing else is touched. A file without a run gets no row and reads "The AI check has not run yet."

**Forwards only.** Going back drops the table and nothing else; the runs, flags, summaries and scores stay.

**What is not stored:** what the playbook check and the summary cost. No code knows it today.

### Who may start it, and what others see

| | |
|---|---|
| An underwriter, an assistant, a manager | the button, on any file in review, also on a colleague's |
| Everybody else who can read the file | the sentence "Your access does not include starting the AI check.", what was found, and the label |
| A second person or window while it runs | "Running. You can go on working.", each part's state, and no button |
| The same person in another window | the same; the row "What changed" appears in every window that had the file open before it ended |
| Somebody who opens the file afterwards | the label, the sentence below the score, the row "AI check" with date and result; no mark |
| Activity | who started what, and how it ended |

### Requests

Counted in the browser over one review of the same made-up file, with "Every click shows what it changed" and with this change on it.

| | Before | After |
|---|---|---|
| Open Triage | 11 | 12 |
| Start the review, and three seconds after | 13 | 12 |
| Open the Overview | 11 | 11 |
| From there to "AI check", back, and to Endorsements | 1 | 1 |
| Hand off | 6 | 7 |

Triage and the hand-off ask once for the check. After a start nothing is asked again for a summary or for flags any more, because none is coming. While a check runs, one request every three seconds.

### Differences from the design and from the version the owner tried

The coordinator knows of them; the design's author has read them and checks them in the walk. From 15 on they come from that reading.

1. **A new playbook** no longer says "This file has to be scored again first" with **Re-score** in Triage. With item 128 repaired, the check does it by itself.
2. **The row "AI check" does not say "Tier and open items are unchanged".** They are not the check's to change, and Triage's own row says it after every scoring.
3. **"No AI was started and nothing was charged."** in the row after the start, instead of "No AI has run": on a file with an earlier run the second would be untrue.
4. **At most two links in the row,** and none to the summary: it stands on the same page.
5. **While it runs the row does not list the parts;** the page "AI check" does, one click away.
6. **No extra line "Score at hand-off".** The label that stays says it.
7. **"Back to the review" is a plain link.** "Next" never stands at the paid button. As on every other topic of a file in review it stands at "Overview" in the list of topics, as it does today.
8. **"New" does not mark parts inside Triage.** The label at the score and the row on the Overview say what is new.
9. **The cost of the playbook check and the summary is named,** "usually less than $1 together". The version tried said that it had not been measured.
10. **On a phone a bar leads to the paid button** as long as it stands below the window's edge. The coordinator agreed on 30 December.
11. **No sentence "What would change if the answer is by itself".** The owner let it go on 30 December.
12. **A closed file from before this change** reads "Preliminary" and "The AI check was not run.", also when its documents were read by the automatic check of that time. It is true, and nobody can start one there any more.
13. **One "Refresh" on the Overview after a start, not two.** The row "What changed" had one of its own after 20 seconds. The one in "Results so far" now does both. The start brings only the endorsements, so there is only one thing to ask for.
14. **"Nothing was started so far." after a lost answer.** The version tried did not know this case. The sentence says "so far", because a click can still arrive, and that a second try cannot cost twice.
15. **What a click costs is said for every state,** in one line each for what is in the list, what can follow, and the rest. The version tried had one sentence for all of them.
16. **An agent that stopped at its limit** starts from the beginning when it runs again, and the cost says that it can stop there again.
17. **A file without a document, and a workbench without an approved playbook, stay "Preliminary" after a check,** and the page says so before the click. The version tried said "Recalculated" and "no flag counted".
18. **The Overview says each thing once.** The numbers stand in the Score box, the state in the row "AI check", and the Summary box has no link of its own to the button. The version tried had the old score in four places and the same link twice.
19. **The row "What changed" gives the reason for a new score also when a part failed** or something changed while it ran, and then what is new. If no flag moved the score, it says so.
20. **"Cannot run yet: the instructions for the agents are not approved."** in the row, on the page and in "What changed" alike.

### Size

Counted in the draft, without tests and documents: **1,884 lines added, 755 removed.** The first group, the server, is 1,048 added and 481 removed; the second, the pages with the rehearsal programs, 836 and 274. The largest new files: `check.py` 494, `ai-check.tsx` 311, `ai-check.ts` 257, `coverage.py` 155, the migration 112. The largest removals: `spotting.py` 142, `summary.py` 113, `agent.tsx` 91, `tools/playbook.py` 68. Tests: 2,595 lines added, 507 removed.

The first estimate was 1,000 to 1,300. What it had not counted: the words for a part that failed, reached its limit, cannot run here or was overtaken by a change; an installation where only agents run; and the four rehearsal programs of such an installation, which start a run themselves. The first draft then had 1,669. Moving it onto the step before as it was built, with what its review and its walks had found, added 90:

- **Nobody pays twice, and nobody is told a wrong thing after a lost answer: 45.** The check that was seen goes with the click, also in the rehearsal programs, the page reads twice before it speaks, and the keyboard never comes to a paid button by itself (R4, R6, R18, KTD7).
- **The right reason for a new score: 29.** Each check keeps what its two scores counted (KTD13).
- **The names in the log: 7.** What the check does after the click is not the person's work (KTD12).
- **The row after a start, and the row that comes by itself: 9.** Somebody else's change is not credited to the start, and nothing takes the keyboard unasked (R15, table E).

The last reading of the words, before this plan became final, added 125 more:

- **Files without a document or without an approved playbook: 58.** The score stays preliminary, the page says why before the click, and what was found outside is checked and named as that (table F, AC18).
- **The cost box and what can follow: 32.** Every state says what the click can start, and on the server nothing follows that the box did not name (table C, AC17).
- **A part that is run again and fails: 19.** What it had made before still stands, the words say so, and the next click can start it (R17).
- **Triage's flags while the check runs and where it cannot run: 14,** and the shorter Overview: 2 (table E, R16).

**The limit is 1,900 added lines, and it is a stop condition.** No line is squeezed for the number. Where the change passes it, the coder stops and asks the coordinator.

---

## Implementation Units

### First group: the server

Between the two groups the pages still call three routes that are gone. So the first group is proven by the server's tests alone, without the two that compare the server with the pages (Verification Contract, point 1). Nothing is uploaded between the groups.

**U1. The table and the migration.** R23, KTD1, KTD13. Files: `api/app/models/agent.py` (`AiCheck`), `api/app/models/__init__.py`, `api/app/enums.py` (`AiCheckPart`), new `api/migrations/versions/20261230_0036_ai_check.py`, `api/tests/test_migrations.py`. Take the next free number and the next free head when the work starts, and check with `alembic heads` that there is one.

**U2. What a check stands for.** R10 to R13, KTD2. File: new `api/app/ai_check/coverage.py`; `gap`, `nothing` and the new `unchecked` in `api/app/guide/spotting.py` (`unchecked`: no playbook is approved, or the file has no document; `settle` then keeps the reason "incomplete" whatever else has been done); `score_label` in place of `flags_read` in `api/app/queue/shapes.py`, `api/app/schemas.py` and `api/app/routers/submissions.py`; the listener for the stage change in `api/app/workflow/__init__.py`.

**U3. Starting and working a check.** R2, R4, R5, R17 to R21, KTD3, KTD5, KTD7, KTD8, KTD12, KTD13. File: new `api/app/ai_check/check.py`, `api/app/agent/work.py` (`unavailable`, `NotConfigured`, several named agents), `api/app/routers/agent.py` with `GET` and `POST /submissions/{id}/ai-check`, `ai_check` in the answer of `…/overview`, with `unchecked`, and with a state of its own for a playbook check that has nothing to look at yet, `empty`, because that one can still follow while an "unavailable" one cannot; `api/app/workflow/agent.py` (offered in review only).

**U4. What goes.** R7, R8, KTD4, KTD12. Files: `api/app/guide/spotting.py`, `api/app/guide/flags.py`, `api/app/risk/summary.py`, `api/app/tick/__init__.py`, `api/app/routers/playbook.py`, `api/app/routers/risk.py`, `api/app/workflow/risk.py`, `api/app/decisions.py`, `api/app/auth/permissions.py`, `api/app/agent/tools/playbook.py`, `api/app/agent/steps.py`, `api/app/agent/shapes.py`, `api/app/agent/ledger.py`, `api/app/agent/definition.py` (version 6), `api/app/seed/playbook.py`, `evals/uw_evals/agent_replay.py`, `docs/review-pack/` (`model-inventory.md`, `model-inventory.toml`, `data-flow.md`: a test compares them with the code). The recorded model answers are not touched and no prompt changes, so no accuracy figure moves.

**U5. The score reads the playbook its flags came from.** R24. Files: `api/app/triage/run.py` (`read_since`, used by `rerun_kept`), `api/app/triage/memo.py` (`_stale`). A reading retires the flags of the version before it. A score worked out again under the older version therefore counted none of the new flags. Now a scoring that a decision on a flag starts takes the version the documents were last read under, if that one is newer; and the night's work also takes up a score whose file was read under a newer version.

Verification of the group: AC3 to AC12, AC15, AC16, AC18, and of AC17 what follows on the server.

### Second group: the pages and the documents

**U6. The words.** R1, R2, R14 to R16. Files: new `web/src/lib/ai-check.ts` and its test, one case for each line of tables A to D and F, and every state of the cost box (AC17); new `web/src/test/ai-check.ts` (made-up checks for the tests); `web/src/lib/api/agent.ts`, `guide.ts`, `risk.ts`, `submission.ts`.

**U7. The page and its button.** R1 to R6, R17 to R21. Files: new `web/src/pages/submission/ai-check.tsx` and its test, `agent.tsx` and its test, `layout.tsx`, `web/src/components/next.tsx` and its test, `web/src/design-rules.test.ts`. The button is `PaidButton` in `ai-check.tsx`, the only place with the primary variant and the coin on a file's pages. It counts 600 milliseconds from the moment it is shown, also when somebody comes back to the topic; the keyboard has no such pause, because Enter is pressed on what has the focus. It locks itself in the click, before React draws it disabled; a held Enter is already stopped by the page (`onKeyDownCapture` in `index.tsx`). After a lost answer it reads the check, waits three seconds if nothing new is there or that reading failed too, reads once more and only then speaks (KTD14). After a start the keyboard goes to the heading "AI check", unless the person has gone elsewhere meanwhile; after a refusal to the message (`Unsaved`). `next.tsx` puts the keyboard on the box the bar leads to when that box takes it (`tabIndex={-1}`), and else on its first button, as before. `agent.tsx` says "Loading what the agents found" only for a file that was checked before: on a phone a line that comes and goes below the button would move it.

**U8. The other pages.** R9, R10, R14, R16, R20, R22. Files: `first-card.tsx`, `results.tsx`, `triage.tsx`, `flags.tsx`, `summary.tsx`, `handoff.tsx`, `drafts.tsx`, `index.tsx` in `web/src/pages/submission/`, `web/src/lib/next-step.ts`, `web/src/lib/use-change.ts`, `web/src/pages/Intake.tsx`, `web/src/pages/WorkQueue.tsx`, `web/src/pages/queue-score.ts`, and their tests. `ReadResults` in `results.tsx` no longer waits for a summary or for flags, and has no "Refresh" of its own. `EarlierWork` leaves out `agent.run_started`, because `ai_check.started` stands for the same click. "Cancel" in the forms to decline and withdraw stays as the step before left it.

**U9. When it has ended.** R13, R15, KTD10. Files: `AiCheckWatch` in `ai-check.tsx`, `bar` in `web/src/lib/what-changed.ts` and `web/src/components/what-changed.tsx`. `AiCheckWatch` stands on every page of a file from triage on. It claims a change only for a check that has ended since this window last read it, running or not yet there. `Row` moves neither the keyboard nor the page for a change that brings a `bar`.

**U10. The browser tests and the rehearsal programs.** Files: new `web/e2e/ai-check.spec.ts`, `agent.spec.ts`, `playbook.spec.ts`, `tier-score.spec.ts`, `triage-parts.spec.ts`, `what-changed.spec.ts`, `helpers.ts` (`waitForEntrance` and `hold` move there from `what-changed.spec.ts`, because two files use them now), `submission-file.spec.ts` (one line, see "Existing tests"), `old-cases.txt` (two lines fewer); `scripts/apps-review.mjs`, `scripts/apps_matrix.py`, `scripts/apps_review.py`, `scripts/apps_custody.py`, which start a run in an installation at a customer's. They now start the review first, and then the check.

**U11. Documents and manual.** Below.

Verification of the group: all acceptance criteria, then the whole set.

### U11: the documents, with their words

Each place is named by its words, because the release before this one moves the line numbers.

**`AGENTS.md`**

- **"Follow-ups and the standing picture":** the sentence "the tick calls no model" becomes true for all of it. After "All of it is worded by code: the tick calls no model" add ", in none of its jobs".
- **A new point after it: "The AI check** (the owner, 30 December 2026; plan section 14, point 83; depth contract section 24). Apart from the reading of incoming emails and the tick box for the AI greeting in a draft, one control calls a model for a submission in review: "Run the AI check (paid)" on the topic "AI check". It starts what is missing of the agents, the check of the documents against the playbook and the summary, in review only, and never without a person's click: no start of a review, document, changed value, night or agent does. What it costs stands beside the button before anything starts: what is in the list, what can follow, and that nothing else runs. Nothing that the click can start may be left out there, and nothing that cannot run on this file may be named. The score is "Preliminary" until every agent the lines call for has finished and the documents were checked against the approved playbook, for good on a file without a document or without an approved playbook, and again when the insured, a document, a line, the playbook or an outside finding has changed since; `app/ai_check/coverage.py` is the one place that says so. The review and the hand-off never wait for it. No page says that nothing was found where nobody has looked. A new call to a model for a submission in review becomes a part of the check; it gets no button of its own. Its button does not go through `useChange`, because a start changes nothing yet: `pages/submission/ai-check.tsx` holds the click, sends the check it has seen with it so that nobody pays twice, and reads before it speaks when the answer is lost. What the check does after the click is never logged in the person's name."
- **"The underwriter agents":** "An agent is started by a person" becomes "An agent is started by a person, as a part of the AI check and only in review,".
- **"A summary written by a model":** add "It is written only as a part of the AI check."
- **The design rules:** "one primary (`default`) button per screen" becomes "one primary (`default`) button per screen, and on the pages of a submission only the button that costs money, with the coin and the word "(paid)"".
- **"The appetite tier, the score and the likelihood to bind":** after "The score starts at 50 for every submission and moves only by the playbook's flags" add "(those its rules give from the fields, and those the AI check finds in the documents)".

**`docs/plan.md`, section 14, point 83** (or the next free number): "**The AI check** (decided by the owner, 30 December 2026; depth contract section 24). Starting the review costs nothing. One button, on the topic "AI check", starts the agents, the check against the playbook and the summary, after the review has started, with its cost beside it. The score is "Preliminary" until it has run, then "Recalculated", with the old score crossed out beside the new one. Without a document in the file, or without an approved playbook, it stays "Preliminary", and the page says so before the click. A document that arrives afterwards is checked only after a click. One part again can be run only on that page. This replaces the automatic summary and playbook check at the start of a review, the reading when a document arrives, and the nightly renewal of both. One new table, `ai_check`; the permission `summary:write` goes."

In the same file, the row "Work a submission as an underwriter agent" in the table of the model's tasks: "A person starts the casualty or the property agent" becomes "A person starts the AI check, and with it the casualty or the property agent or both", and "and starts the playbook reading" becomes "and reads the flags the playbook gave". In the row "Summarise a submission" of the same table, "One call when a submission enters review, and again when a person asks" becomes "One call in the AI check, which a person starts on a submission in review". Two more places say that an agent has the file read against the playbook. In the list of what is in scope, "and has the file read against the playbook" becomes "and reads the flags the playbook gave"; in design decision 21, "it can write a finding, record what a web page says and have the file read against the playbook" becomes "it can write a finding, record what a web page says and read the flags the playbook gave".

**`docs/contracts/whole-path.md`**

- P29, "When the summary is written": "As a part of the AI check, which a person starts on a submission in review (depth contract section 24). A value that changes afterwards marks the summary as written before the change; it is not rewritten by itself. A sentence whose citation does not resolve is not shown".
- The rows `summary:write` and `write_summary` go, and the system's row "Write the summary | entering in review".

**`docs/contracts/depth.md`**

- Section 7, the jobs of the tick: "refresh rule results, scores and summaries marked stale by a changed fact" becomes "refresh rule results and scores marked stale by a changed fact, and scores whose documents were read under a newer playbook; no job calls a model".
- A2: "A person starts a run" becomes "A person starts the AI check (section 24), which starts a run of each agent the lines call for. Action `run_agent`, permission `agent:run`, in review only. …", the rest as it is.
- The table of actions, `run_agent`: "Run the AI check (the agents the lines call for, the check against the playbook, the summary) | in review | `agent:run`".
- A11: after "The endpoint commits the run and schedules the work" add "together with the AI check it belongs to".
- A15: "The documents are read for the playbook after the last agent of the AI check has ended, so that what an agent found on the web is read too. `start_playbook_reading` starts nothing: it returns the flags that are held. The reading reads documents and outside findings, the web's among them; it does not read the agent's own findings, since a flag must rest on words on a page or in a source and not on a model's sentence".
- The table of tools: "`start_playbook_reading` | Returns the flags the documents gave (A15) | 4".
- The drawing of the Summary card: "[Write it again]" goes. In the point below it, "Nothing else on the card changes", "the feedback and "Write it again" are as they are" becomes "and the feedback are as they are".
- T14: "whoever started the reading" becomes "in the AI check a person started".
- T20: "A 50 says what it rests on | The score is "Preliminary" until the AI check stands behind it (section 24), and "Recalculated" from then on. A document check that found nothing works the score out again too, so the label changes also when the number does not | Decided (20.7; the owner, 30 December 2026)".
- The question 11 on T20: "Answered on 30 December 2026: the word is "Preliminary"."
- **New section 24, "Amendment: the AI check (the owner, 30 December 2026)":** the record from "What is stored"; the order and what follows from what (KTD3); the reasons of both tables under F with "the first that holds"; the cost line by line and in every state (table C); who may start it; what ends it (R19, R20); what goes (KTD4); and the sentence "The likelihood, the tier and the endorsements never wait for it and are never labelled by it."

**`docs/screens.md`**

- A new part of section 3, **"The AI check"**, with R1 to R6 and R10 to R16 in short, and tables A to G.
- The drawing of the queue and the paragraph on it: "Playbook unchecked" and "not read yet" become "Preliminary". The two later drawings that show "not read yet" beside a 50 get the same word, and so does the drawing of the Score card under "The owner's changes of 8 December 2026", where it stands beside a 35. The drawing of the topic list says "AI check" in place of "Underwriter agent".
- "What comes next", the lines "Below the buttons, small" and "In the form "Send on to review…"": the words of table E, in both tables that hold them.
- The paragraph "After a start here, the Overview checks for the summary …" becomes "After a start here, the Overview asks for the endorsement recommendations until they are there or 20 seconds have passed. Nothing else follows from a start."
- "What a click changed", the paragraph that begins "Only name a change with a known earlier reading": "After a start, show score movement only for a counted flag with no intervening scoring. Give the number of open items read after the start." becomes "A start moves neither tier nor score nor open items: say that they are unchanged, or, if somebody else has moved one of them meanwhile, only how many items are open."
- The paragraph that begins "Cross out the old value", after "If the control has gone, the keyboard goes on from the row’s heading.": "It does so too where the button stays but pressing it again would ask for something else (“Record quoted” becomes “Record bound”). Of the buttons that save, only Re-score and Run the recommendations again get the keyboard back. A paid button never does. What came by itself, the end of an AI check, moves neither the keyboard nor the page."
- The paragraph that begins "A refusal keeps the typed words", after "shows the intended result.": "Where the same click can be made twice (Re-score, Run the recommendations again, a wait, an outcome), what is read must be newer than what was seen before the click. An older entry by the same person proves nothing, even when the file shows what was asked for."
- Table C: the lines "Summary" and "Document checks" go, and "Cost | "No AI was started and nothing was charged."" comes in after the endorsements. "Open items": "“Tier, score and open items are unchanged.” If one of them has moved meanwhile: “[5] items are still open.”" "Still coming": "“Endorsement recommendations have been started.”" "After 20 seconds": "“Not there yet: endorsement recommendations.” “Refresh” stands in “Results so far”." Table D: at "Earlier work" one sentence more: "An AI check is one entry, “Started the AI check: …”; what it does afterwards is not listed."
- The drawing of Triage: "Documents haven’t been checked against the playbook." becomes "Preliminary", with "The AI check has not run yet." below it, and the lines below the buttons as in table E.
- "The underwriter agent (depth contract 17)": the title of the drawing becomes "AI check", its button **Run the AI check (paid)**; "The topic is in the submission file's list as "AI check". Before the review it says when it can run."
- The drawing of the Summary card: "[Write it again]" goes, and below the sentences stands "Written by the AI check that [name] started." In the point below it, "Nothing else on the card changes", "the feedback and "Write it again" are as they are" becomes "and the feedback are as they are".
- The paragraph that begins "“How the score was worked out” describes the flags counted in that score", in what the title of "Flags from the playbook" can say: after "“documents not checked yet”" comes "“not checked since the file changed”".

**`docs/review-pack/decisions.md`,** question 1, "Whether the tick calls a model": "Settled on 30 December 2026: it does not. The two jobs that did, reading changed documents again for the playbook and writing a stale summary again, are gone (`api/app/tick/__init__.py`, `JOBS`). Both are done only in the AI check, after a person's click."

**`docs/databricks.md` and `docs/installation.md`,** the same two steps in both:

- Step 4: "… only for that person's explicit click on **Run the AI check (paid)**, at `POST /api/submissions/{id}/ai-check` with `{"parts": ["casualty"], "seen": null, "again": false}`; `seen` is the `id` that `GET` on the same address gives, `null` before the first check. The review of the submission has to be started first."
- Step 5: "In **Underwriter agent**" becomes "In **AI check**". One sentence more at its end: "Until the evidence is accepted, and because the check against the playbook and the summary cannot run here, the score reads "Preliminary"."

**`docs/enterprise-connectors.md`.** Step 2: "… a person with `agent:run` opens a file in review, then **AI check** under **More topics** if needed, and selects **Run the AI check (paid)**. It runs both agents for a mixed file. Each agent has its own cap. The API commits before scheduling and refuses a second check while one is running." And in the point on the displayed cost "The existing playbook reading uses its own model call outside this cap." becomes "The check against the playbook and the summary, which follow the agents, use model calls of their own outside this cap."

**Manual, texts**

- `underwriter/slides/role.html`: "Run the casualty agent, have the summary written and draft a note for the broker" becomes "Run the AI check and draft a note for the broker".
- `underwriter/slides/queue.html`, second step: "Each row shows Score, Tier, Likelihood to bind and Lines. “Preliminary” beside a score: the AI check has not run, or no longer covers the file. Hover a score to see its reasons."
- `underwriter/slides/triage.html`, third step: before "After the start" the sentence "Starting the review runs no AI and costs nothing."
- `underwriter/slides/file.html`, fourth step: "Each summary sentence ends with a count of its sources. Open files stay as tabs above the header." The note: "The summary is written by the AI check."
- `underwriter/slides/agent.html`, the whole page: title "Run the AI check". 1. "Open AI check. It is optional: you can review and hand off without it." 2. "Read what one click starts and what it costs. Then press **Run the AI check (paid)**." 3. "Go on working. The agents look through the file, then the documents are checked against the playbook, then the summary is written." 4. "The score then reads “Recalculated”, with the old one crossed out beside it. Overview says which flags changed it." 5. "Press Hide on a finding and give a reason. It stays listed as Hidden, with Show again." The note: "A document that comes later makes the score preliminary. Nothing runs until you press the button."
- `underwriting_assistant/slides/role.html`: "have the summary written" becomes "run the AI check". `underwriting_assistant/slides/file.html`, third step: "On a file in review, AI check has one button that costs money: it runs the agents, checks the documents and writes the summary. Each sentence of the summary links its sources."
- `underwriting_manager/slides/queue.html`, first step, one sentence more: "“Preliminary” beside a score: no complete AI check stands behind it." `underwriting_manager/slides/triage.html`, first step, one sentence more: "Re-score calls no AI and costs nothing."
- `configuration_owner/slides/skills.html`, the note: "Skill files are what the two underwriter agents read: how an underwriter works a file. Until they are approved, the AI check runs without the agents and the score stays preliminary."
- `shared/readings.html`, Score: one sentence more: "“Preliminary” until the AI check has looked through the documents."
- `docs/manual/README.md`: one line under "How it was made" with the pictures taken again and the date.

**Manual, pictures.** Taken as in the release before this one (2160 × 1350 in 256 colours, the four `--tier-*` colours fixed, window 1440 × 900 at 1.5, made-up data, the same person and file): `underwriter/screens/agent` before the click, with the button and its cost in the picture; `underwriter/screens/queue`, `underwriter/screens/triage`, `underwriter/screens/file`; `underwriting_assistant/screens/file`; `underwriting_manager/screens/queue` and `underwriting_manager/screens/triage`. Seven. Then `uv run python scripts/manual/build-pages.py`, which also changes the name of the step in `underwriter.html`.

**Left alone:** `docs/manual/reports/`, `docs/lanes/`, and in the plan the points 23 to 33 on the agents: they are records of what was decided then, and point 83 says what has replaced them.

---

## What this step takes from the step before

"Every click shows what it changed" is on `main`: commit `df4637f`, pull request 196. The draft here stands on that commit, and every name below was read there. `main` is one commit further, at `a418c4b` (pull request 197): it changes only `web/pnpm-lock.yaml` and adds its own plan, so this table holds as it stands. Before the first line is written, the coder compares this table with what is on `main`; where a name differs, the name on `main` counts.

| Where, as it is in `df4637f` | What this step does with it |
|---|---|
| `web/src/lib/what-changed.ts`: `lastChange` with `set` and `add`, `useLastChange`, `figures(before, after)`, `changed(values)`, `followed(values, more)`, `openWords`, the types `Change`, `Seen`, `Mark`, `Words` | Used as they are. A check that has ended is a `Change` like any other (`at: "agent/check"`); it only brings the sentence for the bar with it, the new field `bar`. `Change.results` loses `summary` and `checks` and gets `cost`; `Seen` loses `summary`, because no summary follows from a start any more |
| `web/src/lib/use-change.ts`: `useChange`, `seen`, `follow`, `showChange`, `own`, `fromScoring`, `NotSaved` | Only `seen()` no longer reads the summary. Everything else stays, the lock, `shows` and "Refresh" with it. The paid start does not go through it (KTD14). `own()` takes the newest entry in the person's name for their last action, therefore KTD12 |
| `web/src/components/what-changed.tsx`: `WhatChanged` with `file`, `page`, `at`; `Row` with `here`, `trigger` and `repeatable`; `Marks`; `Value`; `Unsaved`; `SpokenChange` | One line: a change with a `bar` has its row only on the Overview and in its own place. One condition: such a row counts as not pressed here, so it takes neither the keyboard nor the page. `repeatable` stays at the two places it has; the paid buttons are not among them. `Unsaved` shows why nothing was started |
| `web/src/pages/submission/results.tsx`: `Arrived`, `ReadResults`, `ResultsSoFar`, `EarlierWork` | `ReadResults` loses the summary, the document checks, the moved score and its "Refresh", and gets the sentence on the cost. `ResultsSoFar` stays word for word, with the warnings of `stale`. `EarlierWork` leaves out one more kind of entry, `agent.run_started` |
| `web/src/pages/submission/first-card.tsx`: `Next` with `again`, the 20 seconds, `Arrived`, `ResultsSoFar`, `EarlierWork` | The two repeated requests for the summary and the flags go, the one for the endorsements stays. `AiCheckRow` stands between what is still open and "Results so far" |
| `web/src/pages/submission/index.tsx`: `WhatChanged` at `header`, `onKeyDownCapture` that stops a held key on any button, `data-settling` | Used as they are. The held key is the reason why the paid button needs no rule of its own for it. `AiCheckWatch` comes in below the header, and the answer of `…/overview` also fills `["ai-check", id]` |
| `web/src/pages/submission/triage.tsx`: `Marks` for tier and score in the box at the top, `WhatChanged` at `triage/decisions`, `STARTS`, `NotReadYet`, `ScoreCard` | `ScoreLabel` and `BelowScore` take the place of `NotReadYet`. In the Score card on the Overview the score gets its `Marks` too, because the Overview is where the person reads what the check brought; the tier there stays without |
| `web/src/pages/submission/flags.tsx`: `useChange` for a decision on a flag, `FlagsHint`, the button "Read for the playbook" | The button and its request go. The forms stay as they are, "Cancel" too: this step does not touch their lines |
| `web/src/pages/submission/summary.tsx`: "Write it again" | goes |
| `web/src/pages/submission/handoff.tsx`: `useDecision`, `stillOpen(n)` | `stillOpen` gets a second argument, the score while it is preliminary. The hand-off's own row stays |
| `web/src/lib/next-step.ts`: `stillOpen`, `recommendedCount`, `missingNames` | see above; the two others are used as they are |
| `web/src/components/next.tsx`: `Next` with `still`, `bar` and `reserve`, `lead()`, the place `#next-bar` | The bar goes for good once its thing is in view; without that it would stay in front of the paid button on a phone. `lead()` puts the keyboard on the first button in the box; new is that a box which takes the keyboard itself gets it |
| `web/src/pages/submission/shared.tsx`: `refusedHere` | for the sentence where the button would stand |
| `web/src/test/changed.ts`: `changes()` | reads the row in the unit tests |
| `web/e2e/what-changed.spec.ts`: `waitForEntrance`, `hold` | move to `web/e2e/helpers.ts` unchanged, because `ai-check.spec.ts` needs both |
| `api/app/triage/run.py`: `follow_review`, `on_facts`, `up_to_date`, `rerun_kept` | The first three stay as they are there. This step adds `read_since` and one line in `rerun_kept`. The AI check and a decision on a flag write no values, so nothing waits to be scored a second time after them; a whole check scores the file once, and `test_one_click_starts_every_part_once_and_the_score_follows` counts it |
| `api/tests/test_review_scores.py`: the names and the order of the entries that each click writes | stays. `test_only_the_click_is_logged_in_the_name_of_the_person` holds the same for the check |

---

## Existing tests

No picture-comparing tests exist. What is not named here does not change. A test that goes proved something that no longer exists, or is replaced by the one named.

**Server**

| Test | What becomes of it |
|---|---|
| `test_agent_run.py` `test_the_action_is_offered_while_triaged_or_in_review` | becomes `test_the_check_is_offered_in_review_alone_and_a_finding_is_hidden_while_triaged_too` |
| `test_agent_run.py` `test_the_playbook_reading_is_started_once_in_a_run` | becomes `test_an_agent_reads_nothing_for_the_playbook_itself` |
| `test_agent_run.py`: the helper `start`; `test_a_named_agent_with_no_line_of_its_kind_is_refused`, `test_a_run_is_refused_without_a_model`, `test_a_run_is_refused_without_approved_skill_files`, `test_where_one_agent_works_the_other_starts_and_the_answer_says_why`, `test_a_web_finding_is_hidden_while_triaged_and_no_other_is` | the run starts through the check; the last one puts the file into review first |
| `test_agent_bounds.py`: the helpers `start` and `_rows`; `test_the_definition_version_names_its_instructions_and_tools` | the same; version 6 |
| `test_agent_foundry.py`: the fixture `azure` and the five tests that start a run | the same route, the file in review |
| `test_playbook.py` `test_a_failed_reading_is_not_tried_again_on_the_same_documents` | becomes `test_a_failed_reading_is_recorded_and_said_and_leaves_the_file_unchecked` |
| `test_playbook.py` `test_a_change_of_lines_reads_again_and_retires_what_no_longer_applies` | becomes `test_a_change_of_lines_leaves_a_gap_and_the_next_reading_retires_what_no_longer_applies` |
| `test_playbook.py` `test_reading_again_refuses_without_a_model`, `test_the_tick_reads_again_where_documents_changed` | go with the route and the nightly job. AC12 and AC4 hold the new rule |
| `test_playbook.py`: the fixture `planted`, the test that a flag is recorded with its page, `test_a_tampered_answer_…`, `test_confirm_and_dismiss_need_fact_review_…` | read by the check, no longer by a route or a listener |
| `test_summary.py` `test_no_model_configured_gives_no_summary_and_no_error` | becomes `test_without_a_model_the_page_says_so_and_holds_no_summary` |
| `test_summary.py` `test_entering_review_writes_it_once`, `test_an_unusable_answer_on_entering_review_is_logged_not_raised`, `test_a_person_has_it_written_again` | go with the listener and the route. AC3 and AC4 hold the new rule |
| `test_summary.py` `test_a_summary_kept_under_summary_3_stays_…` | the summary is written by the function, not by the route |
| `test_tier_score_readings.py` `test_the_queue_says_when_a_file_has_not_been_read_for_the_playbook` | becomes `test_the_queue_says_which_scores_are_preliminary` |
| `test_submissions.py` `test_queue_lists_the_open_book` | `score_label` in place of `flags_read` |
| `test_migrations.py` `test_0029_…` | names the new table; and one new test (AC10) |
| `test_module_boundaries.py`, two tests | the new package `app.ai_check` |
| `test_web_contract.py`: the list of what the pages do not read | `AgentView.not_started[]` leaves it, because the field goes |
| `access/rows_agent.py`, `rows_playbook.py`, `rows_risk.py` | the rows of the new routes; the rows of `POST …/agent/runs`, `POST …/flags/read` and `POST …/summary` go |
| `conftest.py` `agent_replay` | also replays the agents that a check starts |

New: `api/tests/test_ai_check.py`, 37 cases in 30 tests.

**Browser**

| Test | What becomes of it |
|---|---|
| `agent.spec.ts` "the agent's topic offers the run, and with no model it is refused in words" | goes: with AI off there is no button any more. `ai-check.spec.ts` "the start of a review runs no AI, …" holds the new words |
| `playbook.spec.ts` "the Triage topic offers to read the planted submission for the playbook" | goes with the button; the same test holds the new words in Triage |
| `old-cases.txt` | those two lines go. The helpers `plantedClaimFile` and `triagedSubmission`, used by nothing else, go too |
| `agent.spec.ts` "the skill files: …" | the topic's new name |
| `tier-score.spec.ts`, `triage-parts.spec.ts`, `what-changed.spec.ts` "each click of a review …" | "Preliminary" and the words of table E in place of the old ones. `what-changed.spec.ts` also takes `waitForEntrance` and `hold` from `helpers.ts` |
| `submission-file.spec.ts` "files open as tabs, kept on reload; closing the last returns to the queue" | The application is right; the test breaks on the days when the first row of the queue carries the label "Next". Tried: red on January 1, 5, 6, 7, 8 and 11, green on January 2, 3 and 4 and on February 3. It takes the whole text of the first link in the work queue as the file's name. When the mark "Next" stands in that link, the text is the name and "Next", and no link of that name is ever found. Now it takes the name alone, the part of the link that a screen reader hears too: `rows.nth(0).locator("span:not([aria-hidden])").textContent()`. What it proves stays the same. No other browser test reads a name out of a link that can carry the mark: `clearance.spec.ts` and `clearance-depth.spec.ts` read a link of the page "Clearance", `triage-depth.spec.ts` one of the replays, `brief.spec.ts` one of a follow-up; `risk`, `review-link` and `handoff-depth` take only the addresses from the queue |

New: `ai-check.spec.ts` with four tests.

**Units**

| Test | What becomes of it |
|---|---|
| `first-card.test.tsx` "after a start made here asks until each result is there, and otherwise once" | becomes "after a start made here asks for the recommendations until they are there, and for nothing else twice" |
| `first-card.test.tsx` "after a start asks for the summary and playbook reading until each arrives" | goes: neither comes after a start. New: "does not ask again for recommendations that cannot run yet, or long after the start" |
| `results.test.tsx`, the tests on what follows from a start | "never announces an earlier reading …", "says what is still coming, …" and "after twenty seconds says what is missing, …" are kept in new words; "names each result, …" becomes "says that no AI was started, and what stands as it was". Five go, because their result no longer arrives: AI off, what was there before the start, the count of new flags, a score that is missing after the document checks, the open items before and after. New: "does not take somebody else's work for a result of the start", "compares nothing with a number that was not known at the click" |
| `results.test.tsx` "includes each person's work once, including requested runs but not their rule evaluations" | the list of the log's entries: `ai_check.started` is a person's work, `agent.run_started` belongs to it, `ai_check.finished`, `playbook.read` and `summary.written` are not a person's |
| `what-changed.test.tsx` "announces each result of the start once even when the summary arrives last" | becomes "… even when the recommendations arrive last"; one new case for what came by itself |
| `decide.test.tsx` "a start remembers the summary it showed and drops even a reading still under way before the save" | becomes "a start drops even a reading still under way before the save" |
| `next.test.tsx` | one new test: "leads to the box itself where it takes the focus, so that a second Enter presses nothing in it" |
| `agent.test.tsx` "with no run offers the run, and a refusal is said in words", "offers no run where the API does not allow it" | go with the button; `ai-check.test.tsx` holds both. New: "shows the AI check alone while no agent has run, …", "says %s, until their runs are read", "keeps the runs of an agent whose lines have gone, …" |
| `summary.test.tsx` | "Write it again" is no longer there; four new tests |
| `flags.test.tsx`, `triage.test.tsx`, `handoff.test.tsx`, `index.test.tsx` | the words of table E, the made-up answer has `ai_check`; new tests for each new sentence |
| `WorkQueue.test.tsx`, three tests | "Preliminary" and `score_label` |
| `actions.test.tsx`: the common part | the made-up answer without `can_read_again` |
| `design-rules.test.ts` | one new rule (AC14) |

New: `ai-check.test.ts`, `ai-check.test.tsx`, and one case each in `Intake.test.tsx` and in the new `drafts.test.tsx` (AC13). In the draft 1,914 unit tests, before it 1,660.

---

## Verification Contract

Run on a stack, a database and ports of your own, with made-up data and no model key. With no key the workbench says that AI is off. What a running or finished check looks like is shown in the browser tests by answers that the test itself gives for `…/ai-check`; what the server does is proven by the Python tests with recorded answers. **No test and no person calls a model for this change.**

1. After the first group: `uv run ruff check . && uv run ruff format --check . && uv run mypy`; `uv run pytest api/tests/test_ai_check.py api/tests/test_agent_run.py api/tests/test_agent_bounds.py api/tests/test_agent_foundry.py api/tests/test_playbook.py api/tests/test_summary.py api/tests/test_tier_score_readings.py api/tests/test_migrations.py api/tests/test_module_boundaries.py api/tests/test_review_pack.py api/tests/test_review_scores.py api/tests/test_submissions.py api/tests/access`. Two tests are left for the second group, because they compare the server with the pages: `test_web_contract.py`, and in `test_review_scores.py` `test_earlier_work_classifies_each_kind_of_submission_activity`.
2. After the second group: `cd web && pnpm exec tsc --noEmit && pnpm exec eslint src e2e recorded-e2e && pnpm exec vitest run`; `uv run pytest api/tests/test_web_contract.py api/tests/test_review_scores.py`.
3. `cd api && uv run alembic upgrade head && uv run alembic downgrade -1 && uv run alembic upgrade head && uv run alembic check && uv run alembic heads` on a scratch database with the seeded book.
4. On freshly seeded copies of the book, side by side: `ai-check`, `next-step`, `what-changed`, `handoff`, `handoff-depth`; `agent`, `playbook`, `ingestion`; `triage`, `triage-parts`, `triage-depth`, `tier-score`; `submission-file`, `clearance`, `clearance-depth`, `risk`, `risk-depth`, `brief`, `depth-machinery`.
5. The recorded summary: `uv run python -m app.seed --as-of 2026-11-16` in `api/`, `MODEL_MODE=replay`, `cd web && pnpm test:recorded-summary`.
6. The rehearsal of an installation at a customer's, `scripts/apps_review.py` with its three helpers, start to end.
7. `rg -n "can_read_again|flags_read|write_summary|summary:write|agent/runs\"" api web/src web/e2e scripts`: nothing is left except the reading route of the runs.
8. `uv run python scripts/manual/build-pages.py --check`
9. The new and changed tests on other days: `bash scripts/ci/another-day.sh 2027-01-02T12:00` and `… 2027-01-20T12:00` for Python, and the units with a setup file, in a throwaway copy, that moves `Date` to the same two days. January 2 is a Saturday. On January 20 three tests outside this change fail, before it and after it, because the sample book is too old by then: `test_reading_a_summary_marks_it_and_leaves_the_version_a_person_works_against`, `test_sorting_by_stage_follows_the_pipeline`, `test_handoff_entries`. The browser test "files open as tabs, kept on reload; …" once on a stack whose clock stands on January 5: program, book, database, test and browser. There it fails before the change (line 253, it looks for a link "Oxbow Reach Mechanical LLCNext") and passes after it.
10. **Commit the change first.** `test_a_package_holds_every_named_target` reads the last commit, not the files on the disk, and fails on a change that is not committed. Then `make check`, then `bash scripts/ci/browser-tests.sh`, the Python tests as of the other days, and with requests sent again (`SEND_AGAIN=1`), because two routes are new and three have gone. There `test_one_click_starts_every_part_once_and_the_score_follows` and `test_a_click_sent_a_second_time_starts_nothing` fail by themselves, as others do that count what the stand-in for the model was asked: every request is sent more than once. The run allows for that and stays green. The coordinator says where whole runs go.

### Six rules for the tests

Learned in the four releases before. They hold for every test that this change adds or changes.

1. **Two sources, two values.** Where a sentence sums up what is drawn elsewhere, the test gives the two sources different values, so that reading the wrong one fails. Here these are the score at the click, at the end of the check and now; the flags the check counted and all flags; the parts the page listed and the parts the file needs by then; the check's version of the file and the page's.
2. **A click is a click of the mouse, and only when the page stands.** A test of the button's first moment gives the time between showing and pressing, and says it. After "End", after the bar has led to the button, and after `[data-settling]`, the test waits until `window.scrollY` stands still. A link is looked for inside its card, its panel or `#next-bar`, never on the whole page, because the bar repeats it. Where a key is held down, `hold` presses it as a keyboard does.
3. **Green on a Mac is not green on GitHub.** Letters are a little wider or narrower there. No test takes a width at which a row is just about to wrap. Before the push `ai-check`, `next-step`, `what-changed` and `handoff` run once with every letter 0.01em wider and once 0.01em narrower: in a throwaway copy of the spec, `page.addInitScript` adds the style `* { letter-spacing: 0.01em !important }`, then `-0.01em`.
4. **What comes later is waited for, never read once.** A movement starts with the next drawn frame, a mark with the next answer, a request after the click. So `expect.poll`, `toHaveText` or `waitFor`, not one reading and an `expect`. That holds for "nothing" too: before a test says that nothing has come, it waits until what would have brought it has passed. In the draft a unit test said that a late answer does not bring the paid button back, and it passed without the line that prevents it, because it looked before the page had drawn the answer.
5. **A place is measured only when the page has finished moving in,** with `waitForEntrance`, and the place after the click is polled.
6. **No test carries a day or a year of today in it.** On GitHub January 1 begins on December 31 at 7 in the evening here. Days come from the sample book, from the program's own today or from the fixture `monday`; a job of the night is never tried on "today", because on a Saturday it does nothing and the test would prove nothing.

### Break each condition, not only the slips

**The list of slips below is not the list of rules.** The coder goes through the rules one by one: in every line this change adds or changes, each condition is broken by itself (each part of an `&&` or `||` left out, each `===` turned round, each `? :` and each `if` held at one side, each limit moved by one), and a test has to fail. Where none does, either a test is added or the report says why nobody can notice the difference.

In the draft all 782 conditions on the new and changed lines of the pages were broken, one at a time. 761 are held by a named test. Of the 21 others, 18 make no difference that anybody could see: a second guard for a state that the line before it has already ruled out, a check the types ask for, a limit of time hit to the millisecond, an empty paragraph. One is held by the browser test of the label "Next". **Two no unit test can hold:** whether the runs of a single agent take the page's full width (`run.length > 1` in `agent.tsx`). They are looked at ("What only a person in a browser can judge", point 10). The coder goes through their own, because their lines will differ.

**Not broken one by one by the planner, so the coder does it:** the conditions on the server. There 48 slips were tried instead; they hold the rules that matter.

### Slips to try

Make each one, see the named test fail, take it back. In the draft 114 were made, 66 in the pages and 48 on the server.

| Slip | Caught by |
|---|---|
| **Something spends money unasked: the start of the review writes a summary** | `test_starting_the_review_new_facts_and_the_night_call_no_model` |
| **More is started than the page showed; a done part runs again unasked; a part that cannot run here is started** | `test_one_click_starts_every_part_once_and_the_score_follows`, `test_one_part_once_more_only_when_asked_for_again`, `test_with_ai_off_nothing_can_be_started_and_nothing_is_said_to_be_found` |
| **Two presses at once: the second is refused without a reason** | `test_a_second_person_starts_nothing_while_it_runs`. If only the question in the code is left out, no test fails, because the unique index refuses too. That is meant: two guards |
| **A mouse click in the button's first moment pays; so does the second of a double click; coming back to the page does not start the first moment again** | `ai-check.test.tsx` "ignores a mouse click in the first moment, …" |
| **Two presses of a key start it twice** | `ai-check.test.tsx` "starts once for two presses of a key before the answer" |
| **A click whose answer was lost is sent once more and starts a second check; the click does not say which check it saw** | `test_a_click_sent_a_second_time_starts_nothing`; `ai-check.test.tsx` "does not take a check for unstarted that had already ended …", "does only what is missing after a part has failed" |
| **After a lost answer the page says that nothing was started although it was: it speaks before it has looked twice, or takes an ended check for none; a lost answer or a failure of the server reads as a refusal; where the first look failed too, nothing is said of the click** | `ai-check.test.tsx` "looks once more for a start still on its way …", "looks once more also when the first look was lost with the answer, …", "does not take a check for unstarted that had already ended …" |
| An answer from before the click brings the paid button back | `ai-check.test.tsx` "is not brought back by an answer from before the click" |
| **The keyboard comes to a paid button by itself: from the bar on a phone, after the start; or it is pulled away from where the person has gone** | `next.test.tsx` "leads to the box itself where it takes the focus, …"; `ai-check.test.tsx` "stands below what it starts …", "leaves the keyboard where the person has gone meanwhile" |
| The end of a check takes the keyboard or the page | `what-changed.test.tsx` "what came by itself takes neither the keyboard nor the page with it" |
| **The reading, the score or the summary stands in the log as the person's work** | `test_only_the_click_is_logged_in_the_name_of_the_person` |
| **A flag that had counted before is said to be the reason for the new score; one that no longer counts is not said** | `test_a_click_sent_a_second_time_starts_nothing`; `ai-check.test.ts` "a score no flag has moved", "a second check, one flag more and one gone" |
| The start is credited with somebody else's change; the row after it does not say that nothing was charged; an agent's start is listed as a second act of the person | `results.test.tsx` "does not take somebody else's work for a result of the start", "says that no AI was started, …", "includes each person's work once, …" |
| One click starts more than it listed; a part again is sent as a first start | `ai-check.test.tsx` "does only what is missing after a part has failed", "once all is done stands in the closed part, one part at a time" |
| It can be started before the review, or by somebody who may not; the button is there after the review; nobody says why there is none | `test_the_check_is_offered_in_review_alone_and_…`, `test_the_api_lets_through_only_the_roles_in_the_row`, `ai-check.test.tsx` "is not there …, and the page says why" |
| **What runs reads as a failure; the button is there though nobody can say what ran** | `ai-check.test.tsx` "shows what runs, not a failure, …", "claims nothing about a start of which nothing could be read, until it can" |
| Agents that refuse leave a check running; an installation with agents alone reads as "AI is off" | `test_a_start_the_agents_refuse_leaves_nothing_running`, `test_an_installation_with_agents_alone_offers_the_agents_and_stays_preliminary` |
| **One failed part takes the rest with it, or a model's error stops the check** | `test_a_part_that_breaks_undoes_its_own_work_and_leaves_the_others`, `test_a_part_that_fails_leaves_the_others_and_the_next_click_does_only_that` |
| The check goes on after the review; a part left waiting counts as done | `test_a_review_that_ends_ends_the_check_and_the_label_stays` |
| **A check a stopped workbench left runs for ever, or one still at work is closed** | `test_a_check_a_stopped_workbench_left_is_closed_in_words`, `test_a_part_that_fails_…` |
| What an agent found on the web is not checked against the playbook; the summary keeps the score as it was | `test_one_part_once_more_only_when_asked_for_again`, `test_a_summary_of_the_score_as_it_was_is_written_again` |
| The check scores the file twice | `test_one_click_starts_every_part_once_and_the_score_follows` |
| **The label changes while it still runs; a decision drawn from the score before still counts** | `test_the_label_changes_once_when_the_whole_check_has_ended` |
| **A new insured, document, line or playbook leaves it "Recalculated"; the queue keeps an old label, or does not see a new playbook; nothing read reads as nothing missing** | `test_what_changes_after_the_check_makes_the_score_preliminary_again`, the case of each |
| A dropped line, or a finding that has gone, makes it preliminary | `test_what_is_taken_away_leaves_the_score_recalculated` |
| A missing summary makes the score preliminary; an agent at its limit counts as done | `test_a_part_that_fails_…`, `test_an_agent_at_its_limit_keeps_the_score_preliminary` |
| After the review it turns preliminary again; the review ends with the label of the start | `test_after_the_review_nothing_makes_it_preliminary_again`, `test_a_review_that_ends_unread_since_a_change_ends_preliminary` |
| **Item 128: the flags read since are not counted; the night leaves a missed score; an older playbook takes over the score** | `test_a_flag_read_under_a_newer_playbook_counts_at_once`, `test_the_night_makes_good_a_score_that_missed_the_newer_playbook` |
| **Nobody has looked, and it reads as "none found"; a new document reads as nothing new; a check with a part missing is said to be done; a gap reads as "Recalculated"** | `ai-check.test.ts`, the line of each |
| The reason of a failure is left out; a stopped agent reads as done; the same score is said to have moved; each flag is counted, not each passage's colour | `ai-check.test.ts` |
| The limit is said of the whole check; the last step over the limit is not said; running a failed part again is said to be free | `ai-check.test.ts` "after a failure only what failed, and that it costs again" |
| **The cost box leaves out what can follow, names what cannot run, or says that something costs nothing that the click can start; an agent at its limit is offered again without a word that it can stop there again** | `ai-check.test.ts` "says in every state of the list what the click costs", "names what can run or follow, and nothing else, whatever state each part is in" |
| **More follows than the box named: a part left open at the click starts by itself, the playbook check follows where nothing new was found or no agent was started, or on an installation that has no model for it; what an agent found is not checked where there was nothing to check before** | `test_only_what_the_page_named_follows_a_part_run_again`, `test_one_part_once_more_only_when_asked_for_again`, `test_what_comes_in_while_the_summary_is_written_again_is_not_checked_unasked`, `test_an_installation_with_agents_alone_offers_the_agents_and_stays_preliminary`, `test_what_an_agent_finds_is_checked_where_there_was_nothing_to_check` |
| **Without a document, or without an approved playbook, the score turns "Recalculated"; the page does not say so before the click; the queue says something else** | `test_without_a_document_the_score_stays_preliminary_and_the_first_one_is_offered`, `test_what_was_found_outside_moves_the_score_of_a_file_without_a_document`, `test_without_an_approved_playbook_the_score_stays_preliminary`, `ai-check.test.ts` "says before the click that the score stays preliminary, and why" |
| **A part that is run again and fails can never be started again, or reads as "The AI check is done"** | `test_a_part_that_failed_when_run_again_leaves_the_score_and_the_next_click_can_start_it`; `ai-check.test.ts` "an agent run again failed" and the cases after it |
| A new score after a check with a failed part has no reason; a score no flag moved is laid to a flag; "something changed while it ran" is said of what had changed before | `ai-check.test.ts` "what it changed" |
| Triage offers the check while it runs, or where it cannot run | `flags.test.tsx` "says that the check is running, and why it cannot run, without a way to start it" |
| The Overview says the state of the check a second time below the score | `triage.test.tsx` "on the Overview says below the score only the numbers" |
| **The end is claimed for a check that had ended before the file was opened; one that ended unseen since is not said** | `ai-check.test.tsx` "claims nothing for a check that had ended before the file was opened, …", "claims nothing while it still runs, and says of another one that ended unseen what that brought" |
| The end does not read the file again; the page asks for ever, or never again | `ai-check.test.tsx` "reads the file again when the check has raised its version, …", "says on the Overview what it changed, and asks no more" |
| **The row moves the page somebody is reading; the bar stands on the Overview too** | `ai-check.test.tsx` "moves nothing on another page: …" |
| A check that could not be read counts as "Recalculated" | `ai-check.test.tsx` "is said below the score only once it has failed" |
| The hand-off does not say what it stops; the start does not say that it costs nothing | `handoff.test.tsx` "says that the score is preliminary and what the click stops, …", `triage.test.tsx` "says above and below the buttons what they do, …" |
| The queue or its export has no label | `WorkQueue.test.tsx` |
| The bar stays in front of the paid button on a phone | `next.test.tsx` "keeps the bar away when the page scrolls once more …" (from the step before), `ai-check.spec.ts` "one click starts the check once, …: 390 wide" |

### Before and after, to slide

The owner decided on 29 December 2026 that every change people will see is shown to them with a picture before and a picture after, and a slider between the two. The designer makes the pairs; they are not part of the coding session. Each page is taken at 1440 and at 390 pixels wide: before from main with "Every click shows what it changed", after from the finished change, with the same made-up file, person, click, window and place on the page, after the movement has ended. No model is called for a picture: the state of a check comes from an answer that the browser is given.

| | Page | File and person | What the pair shows |
|---|---|---|---|
| 1 | Triage, before the start | one's own triaged file, an underwriter | "Preliminary" and the sentence below the score; "No AI runs and nothing is charged." |
| 2 | Overview, just after the start | the same | no summary and no document check arriving; the row "AI check" |
| 3 | "Underwriter agent" and "AI check", nothing run yet | the same | two pages in one: what it starts, the button, what it costs |
| 4 | The same page while it runs | the same | each part's state, and no button |
| 5 | Overview, just after the check | the same | "Score: ~~50~~ **35**, ~~Preliminary~~ **Recalculated**" with the reason |
| 6 | Triage, when the check ends while it is open | the same | old and new score in the box, the bar at the lower edge, nothing else moved |
| 7 | Triage, "Flags from the playbook", nobody has looked | a file in review without a check | the sentence in place of the button |
| 8 | Overview, after a new document | the file of 5 | "The documents changed after the AI check." |
| 9 | "AI check", one part failed | a file with property lines | the reason, and the button for what is missing |
| 10 | Endorsements, before the hand-off | a file in review without a check | "… and the score of [50] is preliminary. You can hand off anyway." |
| 11 | The work queue | an underwriter | "Preliminary" and "Recalculated" in the column Score |

### What only a person in a browser can judge

At 1440 × 900, 2500 × 1300, 768 × 900 and 390 × 844, light and dark:

1. Does a newcomer who has just started the review understand that nothing has run, that nothing has to run, and where it could be started?
2. Is it clear before the click what the button starts and what it costs? Is "a limit of $3.00" understood as a limit and not as the price?
3. Does the paid button look like nothing else on the file's pages? Is it missed, or pressed by mistake? On a phone: does the bar lead to it without pushing?
4. "Preliminary": does it read as "not yet complete", or as "wrong"? Is it clear that the hand-off is allowed all the same?
5. Is the check's end noticed on another page, without disturbing? Is the way to "See what changed" found?
6. After the check: can the person say why the score moved, without searching?
7. After a new document: is it clear why the score is preliminary, and that nothing runs by itself?
8. With the keyboard and with a real screen reader: the button, the wait, the end.
9. Two people on the same file, one starting the check.
9a. A file without a document: is it clear before the click that the score stays preliminary, and what the click is good for all the same?
10. "What the agents found" with one agent and with two: one takes the full width, two stand side by side on a wide screen.
11. The points under "Differences from the design and from the version the owner tried".

---

## For the owner before the merge

| | |
|---|---|
| **New on screen** | A page "AI check" with one dark button that costs money. "Preliminary" or "Recalculated" beside every score, and below it what it was before. After the check the old score crossed out beside the new one, with the reason |
| **Starting the review** | Spends nothing any more. The summary and the check against the playbook come only with the button |
| **What it costs** | Stands beside the button, for what it starts and for what can follow: the limit of $3.00 for each agent, which its last step can go over, and "usually less than $1 together" for the playbook check and the summary, which have no limit. An agent that stopped at its limit starts from the beginning when it runs again and can cost as much a second time; the page says so. The second is a rule of thumb from ten recorded answers. What these two really cost is not recorded |
| **Decided by you on 30 December** | A document that arrives after the check is checked only after a click. One part again can be run only on the page "AI check". Both are built so |
| **What goes** | The buttons "Run the casualty agent", "Run the property agent", "Run both agents", "Read for the playbook" and "Write it again"; the reading of new documents and the renewal of summaries in the night. A summary that has fallen behind says so and is written again only with the button |
| **What still costs money without this button** | The reading of each new email with its documents, also one that arrives during a review (about 25 to 50 cents for an email with two or three documents); the tick box "Use AI for the greeting and closing" in a draft (about 2 cents); and, for whoever looks after the rules, a draft of the rules from an uploaded guide (about 30 cents, it starts with the upload) and each message in the two chats (cents). The first two say so on their page from now on, the last two do not yet |
| **Files in review today** | Keep everything, and no score changes on the day it goes live. A file on which no agent has run reads "Preliminary" and "The AI check has not run yet.", and the button starts only what it lacks. A file whose agents have run and whose documents were checked since reads "Recalculated"; if something is missing, its page names it. So most files will read "Preliminary" on the first day |
| **Files without a document** | Stay "Preliminary" after the check too, because nobody has looked at a document, and the page says so before anybody pays. In the sample book most files have none |
| **Closed files** | Read "Preliminary" and "The AI check was not run.", also when the automatic check of that time had read their documents |
| **A fault repaired** | A flag found under a newer playbook now counts at once. Scores that missed one are made good in the first night before a working day, so a few scores may move by themselves then |
| **Stored** | One new table. It is filled for files that had an agent's run. Going back removes the table and nothing else |
| **Who** | Underwriter, assistant and manager may start it, on any file in review, as they could start the parts before |
| **If the connection drops at the click** | Nobody pays twice: the workbench refuses a click it has already carried out, also when the first check has ended by then. The page looks twice before it says anything, and it never says that nothing was started when something was |
| **Size** | It adds about 1,880 lines to the app: the one page, the record of each check, and the words for everything that can happen to it. 755 old lines go, because what used to start by itself and the three other buttons are taken out |
| **`AGENTS.md`** | One new point, and a few words in five others |
| **Manual** | Sentences on ten pages, one page written anew, one line in its README, seven new pictures. The published copies do not change by themselves |
| **Different from the version you tried** | Twenty points, listed under "Differences from the design and from the version the owner tried" |

---

## Definition of Done

- AC1 to AC19 hold, every slip was seen to fail its named check, and every condition of the change was broken once ("Break each condition, not only the slips"), on the server too.
- Only the existing tests named above changed, in the way described.
- "What this step takes from the step before" was compared with `main` before the first line. The report names the counts of the finished change.
- There is one head in Alembic, and the migration was run forwards on a copy of the seeded book with files in review, with and without an agent's run.
- A search of the finished code for `get_client(` and for the start of an agent finds, for a file in review, only what `app/ai_check/check.py` starts, the reading of incoming emails and the greeting in a draft; and one place that draws the paid button.
- All checks of the Verification Contract pass; what was not run is named in the report.
- The documents, the manual and `AGENTS.md` say what the app does.
- No code of attempts that were given up is left, and no file of the draft that is not named here.
- No model was called, and the report says so.
- **Undo:** revert the pull request and run the migration back. The table `ai_check` goes, and with it who started which check. The agents' runs, the findings, flags, summaries and scores stay. From then on the start of a review calls the models again, and the night does too: each file in review whose documents were never read, or not since they changed, is read the next night, and each summary that has fallen behind is written again, which costs money. Say this to the owner before going back.

