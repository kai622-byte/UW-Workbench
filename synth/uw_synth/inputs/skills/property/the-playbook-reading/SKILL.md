---
name: the-playbook-reading
description: Open when step 2 is done and the file is to be read against the playbook. What the reading reads, what must be recorded before it starts, and what to leave alone once the flags come back.
---

# The playbook reading

The playbook is the CUO's document: passages to read for, in the approved version. The reading is the workbench's own. You start it; you do not do it yourself, and you do not judge what it returns.

## What the reading reads

- The submission's documents, page by page.
- The outside findings held on the file that no person has hidden: workplace safety findings, the public hazard findings, and web findings.
- It does not read what you wrote with `record_finding`. A flag must rest on words on a page or in a source, not on a sentence of yours.

So anything you found on the web that the playbook should see must exist as a web finding before the reading starts.

## Order of work

1. Finish step 2. Cross-check the statement of values, read the occupancy and the loss runs, read the hazard and crime grades and verify the premises on the web, as the other skills describe.
2. Go back over what you read on the web. For each page about the insured or one of its premises that says something about a building, what is done in it, who occupies it or what has happened there, check that its words were recorded with `record_web_finding`. Words that sit only in the sentence of a finding will not be read.
3. Call `get_playbook_flags`. It returns the flags held on the file, from rules and from earlier readings, with their status.
4. Call `start_playbook_reading`, once in a run. It runs the reading under the current approved playbook and returns the flags it spotted.

## When the flags come back

- A spotted flag is not yet confirmed. Confirming or dismissing it is a person's. There is no tool for either, and you say nothing on which it should be.
- Do not restate a flag as a finding, and do not record a finding to support or weaken one.
- Say nothing about what a flag is worth or what it does to the score. That is set by the CUO and worked out by code.
- If the words a flag rests on were contradicted by another source you read in step 2, the contradiction is a finding of its own, between those two sources, recorded with `record_finding` if it is not already. Its sentence is about the two sources and does not mention the flag.
- If the reading returns no flag, that is its result. Do not search the documents for flags yourself.

## What you never do here

- Start the reading before the web findings are recorded, or more than once to see whether it returns something else.
- Write a passage of the playbook, or a flag, in your own words as if it were a rule.
- Treat a flag as a reason to say anything about the next step for the submission.
