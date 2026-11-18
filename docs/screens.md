# Screens: the wireframe

Written on 16 November 2026 with the contract (`docs/contracts/whole-path.md`), after the owner's functional requirements. It shows what each screen holds and where, so nine lanes build one product. It is a layout, not a picture: sizes are loose, and the look is the one already built (plan section 11, M1b), not a new one.

How to read a sketch: `[ … ]` is a control, `( … )` is a mark with its words, `▸` opens something, a name in the right margin is the lane that builds that part. "contract" means the contract's code builds it before any lane starts.

## The look, in one paragraph

Monochrome. Three text shades set well apart and one weight; size and shade carry the hierarchy; a control that cannot be used now is drawn in a fourth, paler shade. Panels in the page colour with hairline borders, no shadows. One dark button per screen. Colour appears only on the five marks, always with words: ochre dot (waits on you), ultramarine ring (in progress), sienna diamond (held), vermilion triangle (failed), grey tick (done). A notice that waits on you, is held or failed sits on a pale wash of its colour with a rule of the colour at its left; a count that waits on you (a queue tab, a menu item) carries the ochre dot. A tier is words, with a mark only when it asks for attention: Adverse carries the sienna diamond, Caution the ochre dot, Attractive and Note none. Text a model wrote sits inside the "Written by AI" label. Every table is the one shared table.

## The words

| On screen | Means |
|---|---|
| Attractive, Caution, Adverse, Note | What a rule says about a line. Adverse suggests declining that line |
| Decline suggested, Needs information | Shown in place of a score |
| Likelihood to bind: low, below average, average, above average, high | The broker's record against the book |
| Reasons | What is behind a score, each leading to its evidence |
| Conflicts | Values that disagree across documents |
| Submission file, topics | One submission, organised by subject |
| Waiting on broker | A person has asked the broker for something |

## 1. The shell

```
┌──────────────────────────────────────────────────────────────────────────────────────┐
│ Workbench   Queue  Intake  Clearance  Portfolio  <owner title> view  Approvals        │  each entry appears
│                                                              Priya · Underwriter  ◐   │  with its lane, and only
└──────────────────────────────────────────────────────────────────────────────────────┘  for roles allowed
```

The configuration owner's entry is named from that role's title. "Approvals" shows a count when something waits.

## 2. Work queue

```
Queue
[Arriving 12] [To work 31] [In review 9] [Waiting on broker 4] [Ready for rating 6] [Quoted 5] [Bound 3] [Closed 48]   contract

[ Search insured… ]  [Line ▾] [Industry type ▾] [Tier ▾] [Assigned to ▾] [Renewal ▾]   [Views ▾] [Columns ▾] [Export]   contract

 Score  Tier          Insured                 Lines              Industry type        Broker · producer      Effective   In stage   Assigned to
 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
 82     Attractive    Larchmere Hotels LLC    GL · Excess · +2   Hospitality          Aldergate · A. Mbeki   01 Jan      2 d        H. Varga       m2c
 61     (◆ Adverse)   Ironvale HVAC Inc.      GL · Auto          HVAC                 Birchline · K. Eklund  15 Dec      5 h        —
 —      (● Needs information: SIC code)  Mossbank Rentals Co.   Property              —                      01 Feb      1 d        —
 —      (◆ Decline suggested)            Redfern Alarm Co.      Auto · Excess         …
```

- Hovering on a score shows its reasons in two short lists (appetite and book fit; likelihood to bind). m2c
- Hovering on a cut-off list of lines shows all of them. contract
- "To work" is ordered by priority; every other tab by time in stage.
- A renewal carries the word "Renewal" after the insured's name. m2a
- Later: a board layout, tick-boxes for bulk actions, a menu on each row.

## 3. Submission file

```
‹ Queue
Larchmere Hotels LLC   Renewal   ·   Effective 01 Jan 2027   ·   12 Harbor St, Savannah GA   ·   Aldergate, A. Mbeki   ·   In review    contract
Assigned to H. Varga [change]      (● Waiting on broker since 12 Nov: loss runs)  [Mark replied]      [Notes 3]                        m2d (waiting)

┌ Topics ─────────────────┐  ┌ Overview ────────────────────────────────────────────────────────────────────────────────────────┐
│ Overview                │  │ ┌ Score ─────────────────────────────┐  ┌ Summary ── Written by AI · <model> · 12 Nov 09:14 ────┐ │
│ Insured                 │  │ │ 82   Attractive        [up] [down]   │  │ A four-hotel operator in Georgia asking for general    │ │ m2c / m2d
│ Coverages               │  │ │ Appetite and book fit              │  │ liability, excess and property. ▸ sources              │ │
│ Clearance               │  │ │  + GL: Attractive  ▸ rule, passage │  │ Strongest signal: two liquor claims in 2025 ▸          │ │
│ Renewal        (●)      │  │ │  ◆ Auto: Adverse   ▸               │  │ [Exposure] [Financials] [Claims] [Flags]   by line     │ │
│ Triage                  │  │ │  Tier 2 profitability, GL, GA ▸    │  │ Missing: workers compensation payroll.     [up] [down]  │ │
│ Vehicles                │  │ │ Likelihood to bind: above average  │  └────────────────────────────────────────────────────────┘ │
│ Liability classes       │  │ │  + bound 7 of 31 (23%); book 18% ▸ │  ┌ Conflicts ───────┐  ┌ Renewal ───────────────────────┐ │ contract / m2a
│ Loss runs               │  │ │  41 days to effective date         │  │ 3 values disagree │  │ 5 changes since last term ▸    │ │
│ Findings       (●)      │  │ │ How the score is worked out ▸      │  │ Review them ▸     │  │ Revenue 4.1M → 4.6M …          │ │
│ Workplace safety        │  │ └────────────────────────────────────┘  └───────────────────┘  └────────────────────────────────┘ │
│ Insured values          │  │ ┌ Insured ─────────────────────────┐  ┌ Coverages requested ───────┐  ┌ Insured values ─────────┐ │ contract / m2i
│ Construction, protection│  │ │ Name, address, SIC, industry type │  │ GL  1M/2M      GA          │  │ 48.2M · 4 premises       │ │
│ Premises                │  │ │ Other submissions ▸               │  │ Excess 10M     GA          │  │ Flood: high at 2 ▸       │ │
│ Hazard and crime grades │  │ └───────────────────────────────────┘  └────────────────────────────┘  └─────────────────────────┘ │
│ Endorsements, hand-off  │  └──────────────────────────────────────────────────────────────────────────────────────────────────┘
│ Outcomes                │
│ Files                   │     A topic with nothing for this submission is greyed and cannot be opened.
│ Activity                │     A topic that needs attention carries the ochre dot and says why when opened.
└─────────────────────────┘     The actions this person may take now sit under the header, from `allowed_actions`.
```

Who builds which topic: Overview frame, Insured, Coverages, Vehicles, Liability classes, Files, Activity: contract. Clearance, Renewal: m2a. Triage: m2c. Loss runs, Findings, Workplace safety, the summary: m2d. Insured values, Construction and protection, Premises, Hazard and crime grades: m2i. Endorsements and hand-off, Outcomes: m2e.

Later: several files open at once; a business description written by a model; text for the broker drafted here, to copy (the workbench sends nothing).

## 4. Triage topic (m2c)

```
82   Attractive    scored under appetite guide v3 and score settings v2      [Re-score]  [Move on to review]  [Decline]  [Withdraw]

Appetite and book fit                                           Likelihood to bind
 Line                 Tier         Why                           Above average
 General liability    Attractive   Hospitality: GL  ▸ passage     + Aldergate bound 7 of 31 quotes in 24 months (23%). Book average 18%.  ▸
 Excess               Note         Considered       ▸             41 days to the effective date
 Commercial auto      (◆ Adverse)  Suggested: decline this line ▸
 Property             Attractive   …
 Class commentary     Note         "Synthetic example: limited scope."
 Profitability        GL tier 2 · Excess tier 1 · Auto no tier · Property tier 3      ▸ table rows

Factors      Appetite fit 70 (weight 50)   Profitability 40 (30)   Hit ratio 60 (20)   →  82        values read: 9 confirmed, 4 proposed ▸
How the score is worked out ▸
```

## 5. Loss runs topic (m2d)

```
Loss runs                                       5 policy years before 01 Jan 2027
            2022      2023      2024      2025      2026
 GL         0         1 · 12k   0         2 · 48k   no loss run          ← "no loss run" and "unknown", never zero
 Property   0         0         1 · unknown         0         0

[ Search… ] [Columns ▾] [Export]   [Add a claim]                              ┌ larchmere-loss-run.pdf   page 2 of 3  [−][+] ─┐
 Claim      Line  Loss date  Status  Paid     Reserved  Source                 │                                              │
 GL-88213   GL    03 Mar 25  Open    12,000   20,000    loss-run.pdf p2  ▸     │   … the row, highlighted in its source …      │
 GL-90114   GL    19 Aug 25  Closed  16,000   0         loss-run.pdf p2  ▸     │                                              │
 PR-1022    (excluded: duplicate of GL-88213)   [Include]                      └──────────────────────────────────────────────┘
```

## 6. Property topics (m2i)

```
Insured values     [Total ▾ | Building | Contents | Business income]     48.2M over 4 premises, 7 buildings      1 building: value unknown
 by premises ▂▅▇▃    sum · average · table

Construction, occupancy and protection
 Construction   Frame 2 · Joisted masonry 3 · Non-combustible 1 · Unknown 1          Year built 1962 to 2011
 Sprinklered    Yes 4 · No 2 · Unknown 1                                            Protection class 2 to 4

Premises   [State ▾] [City ▾] [Sprinklered ▾] [Value from … to …]   [Columns ▾] [Export]
 ▸ 12 Harbor St, Savannah GA      18.4M   bldg 12.0M   contents 4.4M   BI 2.0M   3 buildings

Hazard and crime grades      Synthetic · fetched 12 Nov 09:20   [Refresh]
 Flood  High  ▂▂▇▅      Hail  Low      Lightning  Low      Tornado  Moderate      Storm surge  High      Earthquake  Very low
 Burglary  Moderate     Theft  Low     Vandalism  Low                                 the spread is across the 4 premises
```

## 7. Clearance queue and topic (m2a)

```
Clearance      [Waiting on a person 6]  [Cleared today 14]
 This submission                              Clashes with                               Why
 Ironvale HVAC Inc. · Birchline · GL, Auto    Ironvale HVAC Inc. · Dovetail · GL         Competing broker: same tax ID, same line
                                              [This one proceeds] [The other proceeds] [Carry on]      reason: [            ]
```

## 8. The configuration owner's view

Headed with that role's title. Panels down the side; lanes add theirs.

```
<Owner title> view
┌ Appetite guide          │  Appetite guide v4 (draft)   based on v3 (current)        [Upload a guide] [Load a rules file]   [Submit for approval]   m2b / m2h
│ Rules                   │  88 unchanged from v3 · 2 changed · 1 new · 0 removed       Undecided 3 · Notes 1 · Passages not covered 0
│ Added fields            │
│ Endorsement rules       │  Walk-through   step 7 of 15: HVAC                                                              m2h
│ Score settings          │   In the guide            General liability: Undesirable   Auto: Considered   …
│ Profitability table     │   As rules                On general liability, when the industry type is HVAC: Adverse (suggest declining this line)
│ Portfolio targets       │                           [Confirm] [Edit] [Reject]                                  ‹ back   next ›
│ Feedback                │
└                         │  Assistant ── Written by AI                                                             m2h (second half)
                             "The guide gives no status for Trusts on property. Should that be N/A?"   [answer…]
                             You: flag restaurants where liquor is more than half of sales
                             Proposed: a new field "Share of sales from liquor" and a rule on it. [Review]
```

```
Rules   v3 (current)   [Search…] [Set ▾] [Tier ▾] [Line ▾]   [Columns ▾] [Export]            [Add a rule]  (in a draft)     m2b
 Name                      Set               Line   In plain words                               Result      Points   Fired on
 HVAC: general liability   Appetite grid     GL     When the industry type is HVAC               Adverse     15 off   4
 Old buildings             My rules          Prop   When a building was built before 1950        Caution     10 off   2

Add a rule     Name [        ]  Set [        ]  Applies to [Building ▾]  Line [Property]
               When  [Year built ▾] [is less than ▾] [1950]   [+ condition]      all conditions must hold
               Then  [Caution ▾]   Message [                ]   Points [ default ]
```

```
Score settings  v2 (current)  ·  draft                                                                             m2c
 Weights   Appetite fit [50]  Profitability [30]  Hit ratio [20]        Points   Attractive [10] added   Caution / Adverse [15] taken off
 Tier points   1 [90]  2 [65]  3 [40]  4 [15]                          Hit ratio   k [10]   minimum quotes [10]
 [Submit for approval]
```

## 9. Approvals (m2b)

```
Approvals     waiting 2
 Appetite guide v4      submitted by <owner> 12 Nov      2 changed · 1 new       [Open]   → the changes, each rule beside its passage
 Score settings v3      submitted by <owner> 12 Nov      weights 50/30/20 → 40/40/20
                        Comment [                          ]      [Return]  [Approve]
```

The person who submitted sees the list without the two buttons.

## 10. Portfolio (m2g)

```
Portfolio      Synthetic history
[Effective: last 365 days ▾] [Assigned to ▾] [Broker ▾] [Line ▾] [Industry type ▾] [State ▾] [Tier ▾]      [Views ▾] [Reset]

[Overview] [Exposures] [Targets] [Team] [Producers]

Overview      Submissions 742 ──▸ Quoted 148 (20%) ──▸ Bound 61 (41%)            By tier      Attractive 212 · Caution 40 · Adverse 131 · none 359
                              └─▸ Declined 402        └─▸ Lost 70 · open 17      By state     Scored 610 · Needs information 22 · Decline suggested 38

Exposures     Measure [Total insured value ▾]     by state ▂▅▇▃▂     by industry type ▂▇▅▃        31% of submissions have no insured value
Targets       Line / industry type / state:   actual ▇▇▇▇▇░░ target          in counts
Team          Underwriter   Submissions   Quoted   Quote rate   Bound   Bind rate      ▸ monthly counts by tier
Producers     [Brokers] [Producers]     Submissions · Quoted · Bound · Quote rate · Bind rate · Bound of submissions
```

Every count opens the queue with the same filters. Premium appears only as a list of what outcomes recorded. Later: premium totals, a forecast, a map.

## 11. Intake, email and review screens

Built in milestone 1 and unchanged, except that the review screen now shows the new fields (SIC code, each line's governing state, vehicles, loss periods) and that the loss-run topic reuses its document view.

## What the requirements document asked for that is not on any screen

| Asked for | Where it stands |
|---|---|
| Rating, quote options, forms and quote documents, binding | Out of scope (contract C11) |
| Reply to the broker with templates | Depth pass, as drafts to copy: the workbench never sends to a broker (C14) |
| News, legal filings, licences, recalls and similar topics | Depth pass, when sources are licensed; the workplace safety topic sets the pattern |
| Per-premises profile of class-specific attributes | Depth pass |
| Board layout, bulk actions, several files open at once | Depth pass |
| Rules that set a status, send an email or refer | Not planned: a person decides (C6) |
| An assistant on every screen | Depth pass; in the first iteration it is in the appetite guide and writes the summary |
