# Click-through report: Pricing actuary deck (`act`)

Stack 3 (web http://localhost:29616), signed in as Ignatius Bello. Evidence: `.context/manual/v2/act/*.png`; chosen pictures in `.context/manual/v2/act/final/`, uploaded as assets to https://claude.ai/artifact/4pQsGTXv3sdW1NW6qtkabb (nothing published).

## Slide by slide
- cover: unchanged (every claim seen).
- role: corrected. "Read every submission and each of its topics" became "Find submissions…, export them and read each topic of a file" (I read every topic of SUB-2026-00039; greyed topics have nothing). Merged reading lines; added Intake, Clearance (both shown without controls). "Left to others": the draft named roles; it now says what is not drawn for the actuary (no confirm control on the review screen, no Triage buttons, no list of underwriters, no Upload button, no control in the configuration view) and that Outcome imports answers "Your role does not open this page."
- signin: corrected: removed the review-link gate step and the Entra ID note; menu named (Work queue, Brief, Intake, Clearance, Portfolio, Operations, Chief underwriting officer view, Factors).
- path: shared, not edited, not checked.
- queue: corrected: it opens on To work, not "lists every submission"; tabs Arriving … Closed then All; filters line, tier, underwriter and More filters used (Property 6, Preferred 5, Tobias 1; Restaurants 4; New business 4); Export downloaded `work-queue.csv`; clicking the insured opened the file.
- file: corrected: header lists reference, stage, lines, effective date, address, broker and contact; greyed topics; Key figures card on Overview. Removed "Exposure, Loss runs and Outcomes are the topics you will read most" (opinion; Outcomes was greyed on this file). Note now says no deciding button and no underwriter list are drawn.
- readings: shared, not edited, not checked.
- lossdev: corrected wording: amounts read "claims · amount"; "the factors" opens the Factor table page; note shortened.
- factors: corrected: the field is "Note for the log"; loaded my own `factors-2027-review.csv` (62 rows) with a note: it became "Load 2" with the note; "Earlier loads: Load 1 … (synthetic)". On SUB-2026-00039 Loss runs › Developed and trended then read "factor table 2" (was "factor table 1 Synthetic") and GL 2022 went from $54,477 to $65,950, CA 2022 from $67,810 to $74,154. Note added saying so.
- portfolio: corrected wording ("Assigned to", the queue opens with the filter shown); every view opened, line filter used, 267 followed.
- operations: corrected: the counts are labelled Quoted, Bound, Quote rate, Bind rate; added "Rests on" and filters/breakdowns (each filter used once).
- score: corrected: Likelihood to bind also reads "Not available yet"; hit ratio "Not ticked"; no control drawn (the manager sees "Re-score all open submissions", the actuary does not). Removed "no score reads it" claim for profitability.
- words, limits, help: shared, not edited, not checked.

## Could not click through
- "Read every submission": I read one file's topics fully and opened another from the queue.
- Whether the actuary may resolve clearance flags: nothing was waiting when I looked (Too early only, no buttons), so it is left out.
- Outcomes topic: greyed on the file I read.
- Review-link gate and Entra ID.

## Model-calling actions
None in this deck.

## Shared slides
Not checked for this deck.

## Looked broken or odd
- Developed and trended footnote: "1 year say what is missing."
- The actuary's menu includes Intake and Clearance though no control is drawn there for him.
