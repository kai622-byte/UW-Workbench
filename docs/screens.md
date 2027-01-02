# Screens: the wireframe

Written on 16 November 2026 with the contract (`docs/contracts/whole-path.md`), after the owner's functional requirements. It shows what each screen holds and where, so nine lanes build one product. It is a layout, not a picture: sizes are loose, and the look is the one already built (plan section 11, M1b), not a new one.

How to read a sketch: `[ … ]` is a control, `( … )` is a mark with its words, `▸` opens something, a name in the right margin is the lane that builds that part. "contract" means the contract's code builds it before any lane starts.

## The look, in one paragraph

The navy theme (the owner, 20 November 2026). A navy top bar with the product and organisation on the left and the person and their account controls (Theme, Suggest, Sign out) on the right; below it the menu down the side on the page ground, and the screen in panels with a 1px border. Rank comes from ink and weight (a four-ink text ladder; weights 400, 500 and 600), never from size or capitals; a header is never lighter than the text under it, and a value outranks its label. A control that cannot be used now is drawn in the disabled colours. One primary button per screen. Colour that means "look here" is only the exception signals, always with an icon and a word: done is pass (check), waiting on you is refer (triangle), failed and held are fail (octagon), in progress is a ring and rising dots in the link ink (with reduce motion set, the dots stay in place and fade in turn). A notice that waits on you, is held or failed sits on its warm exception tint (cream for refer, pale pink for held and failed) with a rule at its left in its signal's ink; a table row that is itself the exception carries the same tint; the fail chip is a solid block, the refer chip an outlined amber tint, the pass chip green; a figure the API says is out of line is drawn in the out-of-guideline ink with the triangle; a count that waits on you (a queue tab, a menu item) is drawn in the refer ink with the triangle. A tier is no signal and takes none of these marks: the submission's is its word on the tier's own fill, a line's is text in the tier's own colour (section 12). Only a score kept from before 26 November 2026 keeps its earlier chips: Adverse the fail octagon, Caution the refer triangle, Attractive the pass check. A score that is not a number (needs information, decline suggested) is a chip in its place. The submission file's overview packs its cards into balanced columns, the Score card first and the Key figures card after it (section 12): the figures that matter, each once on the overview; a number in the summary's sentences stands out in the first ink at 600 (`type-figure`), and dates and names stay plain. Text a model wrote sits inside the "Written by AI" label. Every table is the one shared table.

## The words

| On screen | Means |
|---|---|
| Preferred, Considered, Undesirable, N/A | A line's appetite tier, in the appetite guide's own words (depth contract 20). Undesirable suggests declining that line. Attractive, Caution and Adverse are the words of scores kept from before 26 November 2026 and appear only on those |
| Red flag, Green flag, Note | What a playbook rule or a playbook reading says. A red flag takes points off the score and a green one adds them |
| Decline suggested, Needs information | Shown in place of a score |
| Likelihood to bind: low, below average, average, above average, high | The broker's record against the book, shown beside the score (the owner, 27 November 2026) |
| Reasons | What is behind a score, each leading to its evidence |
| Conflicts | One line for each document that disagrees with the file, then what else disagrees across the documents. The card counts those still open, and all of them once every one is settled; it shows the first three and says how many more are on the review page. A loss run missing its breakdown by line stays on the review page and in the request to the broker |
| Submission file, topics | One submission, organised by subject |
| Undeveloped, untrended | Losses as the loss runs report them: not developed to ultimate and not brought to today's cost level |
| Waiting on broker | A person has asked the broker for something |
| Attention needed | A delivery needs a broker decision, or outcome import rows need resolution |
| Imported | An outside delivery was imported as a submission |
| Resolved rows | Outcome import rows matched or dismissed by a person |
| Needs review | Appetite guide notes that require judgement |
| Reader unavailable, Reading failed | An attachment reading could not start, or it started and failed |
| Draft, Waiting for approval, Current, Superseded, Discarded | Configuration version statuses |
| Proposed, Active, Retired | Custom field statuses, including on the uploaded guide |

## 1. The shell

### Demo sign-in

“Choose a role” offers one button per access category. Show the underwriter, underwriting manager, configuration approver and configuration owner in that order. Each button has the organisation's current role title, a short description of the work and a right arrow. “More roles” expands to show the remaining choices. Leave personal names and email addresses off the picker.

Choosing a role signs in immediately as its demo account. The top bar shows the signed-in person's name. Signing out returns to the four choices with “More roles” closed. See plan section 14, point 77.

### Signed in

```
┌──────────────────────────────────────────────────────────────────────────────────────┐
│ Workbench   Queue  Intake  Clearance  Portfolio  <owner title> view  Approvals        │  each entry appears
│                                                              Priya · Underwriter  ◐   │  with its lane, and only
└──────────────────────────────────────────────────────────────────────────────────────┘  for roles allowed
```

Beside "Work queue", show the count from "Needs you" with the waiting mark. A screen reader hears "1 file needs you" or "2 files need you". When the number rises it fades in once. Leave it out at zero, for anyone without `submission:claim`, and while "File status and follow-ups" is off.

The configuration owner's entry is named from that role's title. "Approvals" shows a count when something waits. Since 7 December 2026, for whoever reads submissions, the foot of the menu holds the key to a line's colour (section 12, "The owner's changes of 7 December 2026").

Select your name in the top bar for Theme, Start page on this browser, Show the next step on this browser and Sign out (plan section 14, points 76 and 81). The start page defaults to Work queue for readers of submissions and Brief for everyone else. Offer only permitted pages, including Portfolio for those who can read it. Remember the choice separately for each person and organisation in the browser. Theme stays on the account. The top bar keeps Suggest where permitted and shows “File status and follow-ups” (depth contract 18). People who can change it see the organisation-wide switch. Everyone else sees “on” or “off”. Switching off asks once, in place: "Switch off for everyone at (the organisation)? Follow-ups prepared and not yet copied are withdrawn, and the brief stops saying where files stand." No signal colour: on and off are routine states.

“Next” moves at every step: a ring and a small step, one second each, twice as soon as its thing stands still in the window, then once every 8 seconds until that thing is clicked. The browser keeps the choice for this person and organisation, across windows and sign-ins. If storage is unavailable the choice lasts until reload.

| Situation | What happens |
|---|---|
| Comes into the window, also by scrolling | Starts half a second after the page stands still |
| Scroll, click or key elsewhere | Goes on |
| Typing in a field, also in an open form | Rests, starts again 3 seconds after the last key |
| The keyboard is on the thing | Only the label moves, so the focus ring stays visible |
| A request runs | No label |
| The answer to something this person just did on this page says no | The label rests while the message can be seen, and for nothing else. A message that was there when the page opened, or that came without a click of theirs, never stops it: an agent that failed, a card that could not be loaded. After "Cancel" without a refusal it moves again |
| Bar at the lower edge, topic list, row under the pointer | The same rhythm. Bar and thing never move together |
| Two windows; paid button; reduced motion | Each window for itself, also when not in front; never; never |

| Where | Words |
|---|---|
| Switch, below "Start page on this browser", for everybody who may read submissions | "Show the next step on this browser" |
| For a screen reader, with the thing that carries the label | "Next step"; the frame of the values page is named "Confirm or correct" |

## 2. Work queue

### Needs you

For a person with `submission:claim`, open the plain queue here from the menu, the start page, the submission file or the brief. Show all their open files, from received to ready for rating, in three groups. List "Needs you" first: what is new with the newest on top, then the rest by effective date. A file somebody gave the person keeps "New" but stands with the rest. Then fold "Waiting on others", a running AI check first and the others by due date, and "Moving", with files still to start first and those handed off last. Unknown dates come last. Keep an opened group open until sign-out or reload. Leave empty groups closed. The unassigned count opens "To work" filtered to "Unassigned". Search opens "All" for "Anyone".

| Where | Words |
|---|---|
| Heading, and the field beside it | "Work queue" · "Search all files" |
| The sum | "**8 open files are assigned to you:** 2 need you · 1 waiting on others · 5 moving." One file: "1 open file is assigned to you: 1 needs you · …" |
| Behind it | the link "16 files ready to start are assigned to nobody" ("1 file ready to start is assigned to nobody"), which opens "To work" with "Unassigned"; nothing at zero |
| Views | "Needs you ⚠ 2" · "By stage" · the five stages with their numbers · "History and all files" |
| Views on a small window | "Needs you ⚠ 2" and one choice, "Other views", in two groups: "By stage", "History and all files" |
| Above the list | "News leaves when you open the file. Work leaves when it is done." |
| In its place, one file came back while the list stands still | "**Emberton Climate Services LLC** is back: Broker replied, you waited for loss runs, 4 documents arrived." **Show it** |
| Several came back | "**2 files are back.** The newest: [insured], AI check failed." **Show them** The newest is the one that came last, wherever it stands, and the link leads to it |
| Files left, or something else changed | "[Insured] no longer needs you.", "2 files no longer need you.", "The list has changed." **Update the list** |
| No answer | "Not up to date since 3:12 PM. Trying again." |
| Heads | "Why it needs you" (for a screen reader in the folded groups: "Where it stands") · "Insured" · "Score" · "Tier" · "Effective" |
| Folded | "**Waiting on others** 1 · Nothing for you to do. A file comes up above as soon as it needs you, for example when its date passes." While a check runs: "**Waiting on others** 2 · ●●● 1 AI check running · Nothing for you to do. …" |
| Folded | "**Moving** 5 · In hand, nothing due. 2 not started yet, 3 handed off." Only what there is: "In hand, nothing due. 2 not started yet.", "In hand, nothing due. 3 handed off.", "In hand, nothing due." |
| Nothing needs the reader | "**None of your files needs you right now.** A file comes up here when the broker replies or another email arrives, when an AI check ends, when a date passes or is close, or when nothing has moved for 5 working days." The number is the setting's |
| Below it | "You could start with [insured]" for a file not started, "You could go on with [insured]" for another. If all wait: "All 3 of your files are waiting on others.", "Both of your files are waiting on others.", "Your one file is waiting on others." If some are handed off: "2 of your files are waiting on others, 3 handed off." |
| All are handed off | "**All 5 of your files are handed off.** Nothing to do right now. One comes back here when the broker replies, another email arrives or a value on it changes. When you know an outcome, record it on the file under Outcomes." Two: "**Both of your files are handed off.** …" One: "**Your one file is handed off.** Nothing to do right now. It comes back here when …" |
| No file at all | "**No open file is assigned to you.** A file comes to you when somebody assigns it to you, or when you upload its email under Intake and choose “Assign to me”." **Show everyone's files** |
| Not loaded | "Could not load your files: [reason]" **Try again** **Open To work** |

What came back stands before every other reason, with "New" beside it and the reason in weight 600, until the file's underwriter opens the file. Only a check that failed or is not complete has a mark, the octagon. It stays after the opening, without "New", until another check starts or the review ends.

| What came back | Second line |
|---|---|
| Broker replied | "You waited for loss runs · 4 documents arrived · 3 minutes ago", "… · an answer without a document · …". Several answers: "You waited for loss runs and a statement of values · 5 documents arrived · 3 minutes ago", with the time of the newest |
| Email arrived, 2 emails arrived | "With 2 documents · 20 minutes ago", "No document for this file · …" |
| AI check done | "Score 50, now 35 · just now", "Score still 50", "Score now 50" when there was none, "The guide still suggests declining", "No score yet: information is missing". Behind it, where it is so: "· the summary could not be written" |
| AI check not complete | "The property agent failed · the score of 50 stays preliminary · just now", "The property agent reached its limit of $3.00 · …", "The property agent failed and the check against the playbook failed · …" |
| AI check failed | "The score of 50 stays preliminary · just now", when every part failed. Without a score only the time |
| Ready for your decision | "Cleared and scored · 10 minutes ago" |
| Information is missing | "Not known yet: total insured value, construction and 2 more · 10 minutes ago". Name two at most |
| Assigned to you | "By Constance Achterberg · 2 hours ago", "By the assignment rule · …" |
| Clearance flag decided | "Not the same insured · by Constance Achterberg · 3 minutes ago". About a file the reader may not open only the time. It comes once no flag of the file waits for somebody else |
| Changed since the hand-off | "SIC code 5812, now 1711 · by Constance Achterberg · 3 minutes ago", "… · by a document · …", "SIC code and 2 more values · by …", the newest first |

A check somebody else started adds "· started by [name]". The times are "just now", "3 minutes ago", "2 hours ago", "yesterday", then "Dec 26". A value reads as a person writes it: "$1,250,000", "Feb 1, 2027", "yes", "unknown". An expiring premium gives no figure: "Expiring premium one figure, now another". A value whose email was deleted is "a deleted value".

A hand-off settles what called before it (depth contract 15, F3). Afterwards only what begins later brings the file back. Where the first reason of a file handed off is not news, its small line ends with the day of the last hand-off: "Also: a follow-up is ready to copy · handed off on Dec 28", alone "Also: handed off on Dec 28".

The first applicable reason in this table leads the row if nothing is new. List the remaining reasons after "Also:", what came back as "the broker replied", "an email arrived", "the AI check is done", "the AI check failed", "the AI check is not complete" or "a clearance flag was decided".

| Reason | Second line |
|---|---|
| Waiting on you | "For the roof report · since Dec 21 · due Jan 6" or "… · no date given" |
| Past its date | "Waiting on the broker for loss runs · due 2 days ago" |
| 1 clearance flag to decide | "Possibly the same insured as Quill Kitchen Inc. · holds the hand-off". Of several the oldest |
| 1 red flag to confirm | "Found by the AI check on Dec 29" |
| 1 item needs attention | the item itself, in the words it already has. The name of a document keeps its first letter as it is written, also in "… is back: …" |
| Follow-up ready to copy | "The first follow-up to the broker · 3 things asked". Count only the things due now. |
| Two follow-ups, no reply | "Call the broker or close the file" |
| Effective soon | "Effective in 2 days", "Effective today" |
| Effective date passed | "3 days ago" |
| Nothing has moved | "For 6 working days", for a file never opened "For 6 working days · you have not opened it yet" |

While a flag is open, a value changed since clearance does not call beside it.

Include an open wait with the other reasons, as in "Also: waiting on the broker for loss runs, due Jan 6", and a running check as "AI check running" with its dots. A flag that somebody else decides reads "waiting on a clearance decision" there.

In the folded groups, give each file its position and date.

| Where it stands | Second line |
|---|---|
| ●●● AI check running | "Started by you 2 minutes ago" or "Started by [name] 2 minutes ago" |
| Waiting on the broker | The same as "Waiting on you" |
| Waiting on a clearance decision | "By an underwriting manager · since Dec 31". The flag is about a file the reader may not open, and nothing more is said about it. A wait of the file's own comes before it |
| Not started yet | "Assigned to you on Dec 29" or "Assigned to you" when the date is unknown |
| To work | "Last change on Dec 29", once a person has worked on the file since it came to this stage. Opening it, giving it to somebody or taking it away, and scoring it again are not work |
| In review | "Last change on Dec 29" |
| Ready for rating or Arriving | "Since Dec 29" |

Put “Next” at the first insured under “Needs you” whose own page does not lead straight back to the queue. So pass over a file that waits on somebody else before the day given, or on somebody else's clearance decision, unless something new brought it to "Needs you". Lead to a file handed off for something new, and for the work on it once a day: until its underwriter has looked at it that day. The hand-off counts as a look. A file passed over keeps its place, its reason and its part in the number. When nothing is due, put “Next” beside the suggested file from “Moving”. Where every file under “Needs you” is passed over, show that suggestion on its own below the list. Leave “Next” out if all files are waiting or handed off, or if there are none. Below 1,184 pixels put the five cells together in one. At 390 pixels show the whole first row in the window. Keep the list within 1,180 pixels on wider screens.

The menu and tab use the same answer. Ask every ten seconds in the queue, every thirty on another page or every ten there while an AI check runs on one of the person's files, and immediately on return or after a change. One click asks once. Pause while the tab is hidden. Keep rows still under the pointer or keyboard and on a touch screen. Show the new count and say above the list what changed, with "Show it", "Show them" or "Update the list". The line lies over its place and, where it is longer, over the head of the table, so that no row moves. A screen reader hears it, also after the list has moved by itself. Otherwise show the new rows one second after the reader leaves them. A failed refresh keeps the last list with the time of the last answer.

### Lists by stage

For everyone else and while "File status and follow-ups" is off, open here as before. A stage, filter or search in the address also opens here. Keep the stage when the last filter goes. Where "Needs you" is available it comes before the stages and takes the waiting mark. Otherwise keep the waiting marks on "Arriving" and "Waiting on broker".

```
Work queue                                                                    7 submissions
[Arriving] [To work] [In review] [Waiting on broker] [Ready for rating] [History and all files ▾]

[Search insured or reference] [All lines ▾] [Any tier ▾] [Assigned to me ▾] [More filters]   [View options ▾]

Score                   Tier           Likelihood to bind    Insured                      Broker              Lines       Effective
50  Preliminary         Considered     Not enough history    Ironvale Builders Group LLC   Hollowell Com…     GL XS Prop  Jan 1, 2027
```

- The personal To work view starts with these seven columns. Other personal tabs also show Stage. Show Office by default for people who can assign submissions. On a narrow screen, show Insured first. Preserve explicit column choices and saved views.
- “History and all files” holds Bound, Closed and All. “View options” holds saved views, Columns and Export. Keep the active saved view named when folded. A link from Portfolio or Operations also shows a return link with the original filters. Leave it out of saved queue views.
- Hovering on a score shows its reasons in two short lists (appetite and book fit; likelihood to bind). m2c
- Hovering on a cut-off list of lines shows all of them. contract
- Each row is one line (the owner, 21 November 2026). The insured, broker and industry type are cut short to fit, with the whole value on hover; the reference is shown under the insured's name on hover, not as a second line. "Needs information" reads "Needs info" and "Decline suggested" reads "Decline?" in the queue, with the full words on hover and for screen readers, so the Score column stays narrow. When the window narrows, the space beside the score and tier goes first: those columns take only what their words need, and the insured, broker and industry type share the rest (broker names run long, so the broker keeps more), each down to a readable floor before the table scrolls in its card. Assigned to and Time in stage are hidden at first and can be shown from Columns; Office is hidden at first too, except for a person who can assign submissions, who sees it. An underwriter's queue opens on their own work ("Assigned to me"); "Anyone" shows everyone's (the owner, 21 November 2026). Search, lines, tier and Assigned to are always in view; the other filters sit behind "More filters", which counts those in use.
- "To work" is ordered by priority; every other tab by time in stage.
- A renewal carries the word "Renewal" after the insured's name. m2a
- Bulk assigning is built for roles with `submission:assign`. The board layout was retired on 10 December 2026 (plan section 14, point 75): the queue shows only the table, and legacy `layout=board` links and saved views open as the table. Across every table toolbar, filters sit on the left and view controls (`Saved views`, `Columns`, `Export`) sit on the right when both fit on one row; when the window narrows enough to wrap, the view controls drop cleanly to a left-aligned row below the filters, and `Columns` opens inside the viewport without overlapping the side navigation. Later: a menu on each row.
- Industry type and SIC code remain available in Columns and More filters.

On To work and In review, “Next” points to the first file on this page assigned to the reader. If there is none, a person who can assign and decide gets the first unassigned file. After 150 milliseconds over another eligible row or with keyboard focus on its name, the label goes there. Leaving the table brings it back, and it goes on moving. A touch leaves it in place.

| State | Words | "Next" |
|---|---|---|
| "To work" or "In review" with rows | Above the table: "Choose a file: click the insured’s name." The bar, if the row is out of the window: the same sentence and the name | in the first own row, or nowhere |
| "To work" is empty, "In review" is not | Above the table: "No files to decide right now. [3] files are in review." ("1 file is in review.") **Open In review** | at the link, if the queue shows "Assigned to me" |
| Both are empty, whatever tab is open | Above the table: "Nothing waits for your decision right now." | nowhere |
| "Assigned to me", and every tab is empty | In the table: "No files are assigned to you yet. A file comes to you when somebody assigns it to you, or when you upload its email under Intake and choose “Assign to me”." **Show everyone’s files** | nowhere |
| Filters without a match; other tabs; the queue cannot be read | Today's words | nowhere |

## 3. Submission file

The current grouping (plan section 14, point 76) takes precedence over the earlier drawings. A triaged file opens with Overview, Findings, Triage, Coverages, Loss runs and Drafts for the broker when available. Surface Clearance after extraction, Endorsements in review and Outcomes when available. Keep every alert and the topic being read in view. Hover briefly over More topics to preview the list. Click, tap or press Enter to keep it open. Escape closes it. Unavailable lists the disabled topics.

Below what comes next stands the Findings count when there is work to review at clearance or triage. In review “Still open” lists what remains after the next step. “Check in the file” includes unconfirmed values used by rules, guide notes and checks that need information. “Missing information” covers missing values, years and documents. Show the first item in each group and disclose the rest. Link to existing broker requests where allowed. The number of new requests can differ from the number of gaps. The separate document review shows how many values were flagged.

Keep Score and Key figures together, followed by the remaining cards in balanced columns. Keep the three readings, suggested declines, playbook status, flags, broker counts and losses as reported visible. Open “Why this tier and score?” for the calculation and links to Triage. “Show limits and exposures” reveals the rest of the figures. If a limit or exposure is unknown or out of line, leave those figures open. Keep the rule wording, source passage, cell reference, version and assignment available with their respective details. Never reword a saved decision in place.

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
│ Liability classes       │  │ │  + bound 7 of 31 (23%); book 18% ▸ │  ┌ Insured ────────────────────────┐  ┌ Conflicts ────────┐ │ contract
│ Loss runs               │  │ │  41 days from receipt to the       │  │ Name, address, SIC, industry    │  │ 3 values disagree │ │
│ Findings       (●)      │  │ │  effective date                    │  │ Other submissions ▸             │  │ Review them ▸     │ │
│ Workplace safety        │  │ │ How the score is worked out ▸      │  └─────────────────────────────────┘  └───────────────────┘ │
│ Insured values          │  │ └────────────────────────────────────┘  ┌ Renewal ────────────────────────┐  ┌ Insured values ───┐ │ m2a / m2i
│ Construction, protection│  │ ┌ Key figures (section 12) ──────────┐  │ 5 changes since last term ▸     │  │ Flood: high at 2  │ │ m5m
│ Premises                │  │ │ 41 days · 36 years · 4.6M          │  │ Revenue 4.1M → 4.6M …           │  └───────────────────┘ │
│ Hazard and crime grades │  │ │ by line: asked for,                │  └─────────────────────────────────┘                        │
│                         │  │ │ exposure, losses ▸                 │                                                             │
│                         │  │ └────────────────────────────────────┘                                                             │
│ Endorsements, hand-off  │  └──────────────────────────────────────────────────────────────────────────────────────────────────┘
│ Outcomes                │
│ Files                   │     A topic with nothing for this submission is greyed and cannot be opened.
│ Activity                │     A topic that needs attention carries the refer triangle and says why when opened.
└─────────────────────────┘     The actions this person may take now sit under the header, from `allowed_actions`.
```

Who builds which topic: Overview frame, Insured, Coverages, Vehicles, Liability classes, Files, Activity: contract. Clearance, Renewal: m2a. Triage: m2c. Loss runs, Findings, Workplace safety, the summary: m2d. Insured values, Construction and protection, Premises, Hazard and crime grades: m2i. Endorsements and hand-off, Outcomes: m2e.

Later: a business description written by a model; text for the broker drafted here, to copy (the workbench sends nothing). Decided on 18 November 2026 for the depth pass (section 12): the file becomes one long page, with the topics on the left leading to their place on it; several files open at once, as tabs; and new topics for exposure and for the named insureds. On 28 November 2026 the owner replaced the long page with one topic at a time, Overview first (section 12).

On another topic “Next” stands behind the topic that leads back. Only then is its name in the link colour and underlined.

### What comes next

Square brackets mark what comes from the file. A link is **bold**. The link or button follows its text closely and wraps below when space runs out. When naming what is missing in a sentence, keep an abbreviation in capitals (SIC code, ZIP code) and start an ordinary name in lower case (industry type).

One “Next” points to the reader’s own step on a file assigned to them or one they may take or decide on. Somebody who only checks values sees it for the linked value on any file. It points at no unavailable or paid action and waits for the page to load. An unreadable score, wait or record of who acted still leaves the Overview row in place.

Reserve space for the 24-pixel arrow in the link colour inside a link at least 36 pixels high or beside a thin frame in which the buttons wrap, with Re-score outside. While the control is out of view a bar at the lower edge carries the arrow and link or brings the decision into view and focuses it without deciding.

The label and the bar belong to the topic that is open. After a click in the bar the page takes no click for 600 milliseconds, also on the page the link opens, and holding Enter does nothing: a second tap would land on the decision that the bar has just brought under the finger.

| Page and state | At | In the bar |
|---|---|---|
| Overview, to work or in review, documents came in | **Open the documents**, once and before the file's own step, also on hold and while the rest of the page loads | "Something new came in. Look at it before you go on." and the link |
| Still arriving, documents came in | **Open the documents** in the row "What changed"; after the click nowhere | the same sentence and link |
| Overview, to work or in review | the row's link, or "Assign to me" | the row's sentence and its link; for the button **Go to “Assign to me”** |
| Overview, in review, on hold for a flag or a match | the row's link | "Decide the clearance flag first.", "An underwriting manager decides a clearance flag first." or "A possible sanctions match waits on a person.", and the link |
| Overview, in review, on hold for another reason | nowhere | |
| Overview, ready for rating, also for who handed it off | for its underwriter first the value that came back, the documents, then the work on the file, each once (the row "Ready for rating" below); then **Back to the work queue**. From there it leads to the next file, and to one handed off only as section 2 says | the row's sentence and its link |
| Files, Clearance, Findings, Drafts for the broker, handed off, its underwriter | "Overview" in the topic list | none |
| Triage, to work, with "Start risk review" or "Send on to review…" | the frame around the decisions | "Review this file, decline it or withdraw it." **Go to your decision** |
| Triage, nobody's and theirs to take | "Assign to me" | "Assign this file to yourself to decide on it." **Go to “Assign to me”** |
| Triage, information missing, not allowed to send on, and the file waits on nobody else, or the wait is overdue | **Review broker requests** | "Ask the broker for it." and the link |
| The same, while the file waits on somebody else and the wait is not overdue | "Overview" in the topic list. **Review broker requests** stays, without the label | none |
| Triage, to work, a form for a reason is open | the box until something is written, then the form's button | none |
| Triage, in review, "Decline…" or "Withdraw…" open | nowhere, also not in the topic list, because declining and withdrawing lead off the way. After "Cancel" the label is back at "Overview" | none |
| Triage, after a refusal that leaves only the typed words and "Cancel" | the frame again, if there is still something to decide; else nowhere | as above |
| Triage, declined or withdrawn, one's own file or one that nobody had and this person closed | **Back to the work queue** | "[Declined]." and the link |
| Values, opened by "Check the value and its source" | the frame around "Confirm" and "Correct"; afterwards **Back to the review** or **Back to the file**. For any other value nowhere, before and after the click | "Confirm the value or correct it." **Go to [SIC code]**; afterwards "Confirmed by you." and the link |
| The same on a file handed off, its underwriter | **Back to the file** at once, below the value that changed | "If the rating uses this value, change it in the rating system too." and the link |
| Endorsements, in review | "Hand off ready for rating" | "Look through the [9] endorsements, then hand off." **Go to the hand-off** |
| Endorsements, the rules never ran | "Run the recommendations" | "No recommendations have run on this submission yet." **Go to “Run the recommendations”** |
| Endorsements, on hold for a flag or a match | the link in place of the button | as on the Overview |
| Endorsements, while they are being worked out, or on hold for another reason | nowhere | |
| Overview, declined, withdrawn, bound, lost or blocked | nowhere | |
| Any other topic, to work and waiting on somebody else, before the wait is overdue | "Overview" in the topic list | none |
| Drafts for the broker, and Findings until a wait is recorded, information missing, cannot send on | nowhere | |
| Any other topic, to work | "Triage" in the topic list | none |
| Any other topic, Triage included, in review, except Clearance where the reader decides what holds the file, or on hold for another reason | "Overview" in the topic list | none |
| Clearance, in review, the reader decides the flag or the match | the frame around the reason and the choices of the first open one | "Decide the flag, with a reason." **Go to the flag**, "Decide the match, with a reason." **Go to the match** |
| Clearance, in review, somebody else decides the flag | "Overview" in the topic list | none |
| Clearance, in review, on hold for another reason | nowhere | none |
| Any other topic, at any other stage | nowhere | |

With one endorsement the bar says "Look through the endorsement, then hand off."; with none "No endorsement is recommended. Look at the list, then hand off."; with a number not known "Look through the endorsements, then hand off."

Triage keeps its decisions while the file waits. On other topics, wait for the header’s answer before pointing back, except when the reader can take the file. A failed read, an overdue wait or a wait on the underwriter leads back to Triage. An active wait on somebody else leads to Overview even from Drafts for the broker. Where the reader can only ask the broker, the label moves to Overview for that time in Triage too.

When the server allows "Assign to me", it appears once on the page. On an unassigned file it follows the assignment instruction in Overview or Triage. Otherwise it stands in the file header, including on a colleague's file and when a failed read replaces that instruction. While the row loads, the button waits with it.

**A. The Overview's first box while the file is triaged.** The first line that fits counts.

| State | Heading | Sentence | Link or button |
|---|---|---|---|
| Documents came in since its underwriter last looked, and they have not followed the link | Start here | "Something new came in. Look at it before you go on." | **Open the documents** |
| Nobody's, and this person may take it (`claim`) | Start here | "This file is assigned to nobody. Assign it to yourself, then decide in Triage." | Button "Assign to me" |
| It waits on somebody else, not overdue | Next step | "This file waits on [the broker] until [Jan 6]." Without a date: "This file waits on [the broker]." | **Back to the work queue** |
| Needs information, may send it on | Start here | "Information is missing: [industry type]. In Triage you can send the file on without it, or decline it." | **Go to Triage** |
| Needs information, may not | Start here | "Information is missing before this file can be reviewed: [industry type]. Ask the broker for it." Muted: "When you have asked, record the wait under Findings. If you know the answer, enter it in Triage. A person who can send files on can do so without it." | **Review broker requests** |
| The guide suggests declining the file | Start here | "The appetite guide suggests declining this submission. Decide in Triage." | **Go to Triage** |
| Nobody's, and this person may decide | Start here | "This file is assigned to nobody. Decide on it in Triage, or assign it to an underwriter at the top of this page." | **Go to Triage** |
| Everything else, one's own | Start here | "Decide in Triage whether to review this file." Muted: "This only opens a page. The open items can wait." | **Go to Triage** |

| Who, otherwise | Heading | Sentence | Muted |
|---|---|---|---|
| Somebody else's file | Next step for [Priya Venkataraman] | The sentence of the state above, without its second half: "This file waits on the broker until Jan 6.", "Information is missing before this file can be reviewed: [industry type].", "The appetite guide suggests declining this submission.", "Decide in Triage whether to review this file." | The API's reason; for a person who may decide: "You can decide too, because you can assign files." |
| Nobody's, may only assign | Next step | "Assign this file to an underwriter, at the top of this page." | none |
| Nobody's, may do neither | Next step | "Somebody who can assign files gives this one to an underwriter." | The API's reason, if the role decides |
| The role checks values and does not decide, and a value is to check | Start here | The finding's own words, for example "SIC code is unconfirmed", with **Check the value and its source** | "[Priya Venkataraman] decides on this file in Triage." |

For a role that does not decide, on an assigned file: nothing muted. [industry type] is the name alone: "Information is missing: industry type." The reason in brackets stands only in Triage, in the part "What is missing". Before triage (received, extracted, cleared) there is no such box.

A new or moved place for the label is checked by following one file through its links, for each person it can stand before, and before and after each wait. The label never stands at a step already done, and never leads to a page whose label leads straight back. See `stays in Findings to record a wait, then follows it until it becomes overdue` in `web/src/pages/submission/index.test.tsx`.

**B. Triage, above and below the buttons**

| State | Words |
|---|---|
| One's own, or nobody's and may decide | "Your decision: review this file, decline it or withdraw it." |
| It waits on somebody else | Above that: "This file waits on [the broker] until [Jan 6]. You can decide now anyway." |
| Somebody else's file, may decide | "Next step for [name]: decide on this file. You can decide too, because you can assign files." |
| Somebody else's file, may not | The API's reason |
| Nobody's | May take it: "Assign this file to yourself to decide on it." and "Assign to me". May only assign, or neither: the sentences of table A |
| The role does not decide | "Next step for [name]: decide on this file." |
| Needs information | "Ranking is on hold: [industry type] is missing." "Your decision: …" does not stand there then. Who may decide but not send on, further: "Ask the broker for it, or enter it below if you know it. A person who can send files on can do so without it." and **Review broker requests** |
| Below the buttons, small | "Start risk review records your decision to continue and lets the endorsement rules run. No AI runs and nothing is charged. Open items stay open. Cannot be undone." Then "Decline and Withdraw ask for a reason first."; who may send on: "All three ask for a reason first."; who may only send on, as today: "Send on asks for a reason first." |
| In the form "Send on to review…" | "Sending on lets the endorsement rules run. No AI runs and nothing is charged. Cannot be undone." |
| In review | "In review since [date and time]" and any current wait |
| Declined or withdrawn | "Declined by [name] on [date and time]." and "Reason: [reason]", two lines, then "Show all". One's own file, or one that nobody had and the reader closed: **Back to the work queue**. Without a recorded change of stage, only "On [date and time]." |

The buttons are "Start risk review", "Send on to review…", "Decline…", "Withdraw…", in this order. "Re-score" stands 24 pixels apart from them.

**C. The Overview's first box from the review on**

"Continue review", from top to bottom:

1. "Risk review started by [name] on [date and time]". Sent on: "Sent on to review by [name] on [date and time]" and "Reason: [reason]", without the words the server puts before a reason. No name known, or it cannot be read: "In review since [date and time]". When a colleague had started it before this person's click: "This review had already been started."
2. The next step:

| State | Heading | Sentence | Link |
|---|---|---|---|
| Documents came in | as in table A, also where the findings cannot be read; a value to check stands under "Still open" meanwhile | | |
| A value is to check | Start here | The finding's own words | **Check the value and its source** |
| A later document gives a value otherwise that a person had confirmed or corrected, and clearance, triage or the endorsements read it | Start here | "Effective date differs in a later document" | The same link, before the unconfirmed values. "Next" leads to each such value once; one left as it was stays under "Still open" |
| Nobody's file, and the person cannot simply go on | as in table A | "… Assign it to yourself, then go on with the review."; the others as in table A | "Assign to me" or none |
| It waits on somebody else | Next step | as in table A | **Back to the work queue** |
| A flag or a match holds the hand-off, and the reader decides it | On hold | "This file cannot be handed off yet. Decide the clearance flag first: possibly the same insured as [Quill Kitchen Inc.]" Several: "… Decide the 2 clearance flags first." A match: "… A possible sanctions match waits on a person: decide it at clearance first." | **Decide the flag**, **Decide the flags**, **Decide the match** |
| A flag about a file the reader may not open holds it | On hold | "This file cannot be handed off yet. An underwriting manager decides a clearance flag first, because it is about a file you cannot open. They find it in Clearance. When it is decided, this file comes up in your Work queue. If they block it, you find it under Closed, in History and all files." Small: "You do not have to send anything. If it is urgent, talk to them." | **Back to the work queue** |
| The hand-off is held for another reason | On hold | "This file cannot be handed off yet. [The API's reason]." | **Clearance** |
| Otherwise | Next step | "Look through the [9] recommended endorsements, then hand the file off." One: "Look through the recommended endorsement, then hand the file off." None: "No endorsement is recommended. Look at the list, then hand the file off." Not there yet: without the number | **Endorsements and hand-off** |

   What a flag is about, by its kind: "possibly the same insured as [name]", "possibly a duplicate of [number]", "[broker] has sent in the same insured", "[broker] holds the expiring policy", "the same retailer also came through [wholesaler]". "An underwriting manager" is the role's own title. A flag the reader decides comes before one that somebody else decides. While a flag or a match holds the file, its page asks for the file again every 30 seconds. When that changes or ends, all that the page shows of the file is read anew, and what somebody typed stays.

   On an assigned file every reader sees the same value to check. A person who checks values without deciding gets the link. A person whose role permits neither sees the finding without a link or a refusal.

   On somebody else's file, "Next step for [name]" gives the sentence without a link. For someone whose role decides, the next line gives the assignment reason or "You can do this too, because you can assign files." Who may decide the flag or the match gets the same box with its link, without “Next” and without the assignment reason. For a role that cannot hand off, the server gives only "Your role does not allow this"; what holds the file is said to every reader of it. The endorsement sentence ends at "Look through the [9] recommended endorsements." or "No endorsement is recommended. Look at the list."

3. "Still open (n)" counts the listed findings. Leave a value out only when the row above names it. Show four items, then "Show n more", with **Review broker requests** when something is missing. If the row names the only finding, say "Nothing else is open." If there are none, say "No open findings."
4. "Waiting on [the broker]" gives "[loss runs] · Since [date] · Due [date] (overdue)". Only a person who can set a wait sees **Manage wait**.
5. "Guide suggestion": "The guide suggests declining [XS]." and **Review XS in Triage**.
6. "Open items do not stop the hand-off." appears in muted text only when the server's answer shows that clearance allows the hand-off.
7. "Results so far" gives the recommended endorsements by number of endorsements and lines, the reasons for any gaps and any warnings from Endorsements, with **Refresh**.
8. "Earlier work (n)" shows the three newest entries by people since the review began, then **Show n more**. See table D under "What a click changed".

After a start here, the Overview asks for the endorsement recommendations until they are there or 20 seconds have passed. Nothing else follows from a start.

| Stage | First card |
|---|---|
| Ready for rating | "Handed off ready for rating by [name] on [date and time]." Who has the file or handed it off, further: "Next step" with the first line of the table below that fits. With a clearance flag still open, every reader: "A clearance flag is still open: possibly the same insured as [Quill Kitchen Inc.] Look at it before the file is rated. **Clearance**", about a file they may not open "A clearance flag is still open: a possible conflict with a file you cannot open. Talk to an underwriting manager before the file is rated. **Clearance**", without “Next”. Last line: "When you have the outcome, record it under **Outcomes**."; who may not record one: "The outcome is recorded under Outcomes." |
| Bound, lost, withdrawn after the hand-off | "Recorded by [name] on [date and time]." and **Outcomes** |
| Declined, withdrawn before it | "By [name] on [date and time]." and "Reason: [reason]". Without a recorded stage change, "On [date and time]." gives the time the file entered this stage. |
| Blocked at clearance | "On [date and time]." and **Clearance** |

After a hand-off the box leads its underwriter to what came back and to the work on the file, by the reasons of their list. One click on a step is enough: the browser's window remembers for that day which page was visited, so two reasons with the same page need one visit. The click asks for the file's pages again, because the list can know of work that they do not know yet. Nobody else is told of the work.

| Ready for rating, "Next step" | Sentence | Link |
|---|---|---|
| A value changed after the hand-off, and it is still on the file | "This file was handed off with the old value. Check the new one. If the rating uses it, change it in the rating system too." | **Check the value and its source** |
| More than one value changed, and is still on the file | "This file was handed off with the old values. Check the new ones. If the rating uses them, change them in the rating system too." | **Check the values and their sources**, to the first of them; one click is enough |
| Documents came in | "This came after the hand-off. If it changes the rating, enter it in the rating system too." | **Open the documents** |
| A sanctions match | "This file has a sanctions match. Look at it before the file is rated." | **Look at the match**, to Clearance |
| A wait whose date has passed | "The date for this wait has passed. Record a new wait, or clear this one." | **Manage the wait**, to Findings at "Waiting on" |
| A wait on the underwriter | "This file waits on you. When it is done, clear the wait." | **Manage the wait** |
| A follow-up is ready | "A follow-up to the broker is ready. Copy it into your email." | **Go to the follow-up**, to Drafts for the broker |
| Follow-ups without an answer | "The broker has not answered the follow-ups. Call, then mark what you received." | **Review broker requests** |
| All of it looked at, and something not settled | "This file stays in “Needs you”. The next one is in your work queue." | **Back to the work queue** |
| Nothing left | "This file is done for now. The next one is in your work queue." | **Back to the work queue** |
| The list has not answered since the hand-off; it cannot be read | "Loading…"; "Could not check whether this file needs you." | none; **Try again** |

**The hand-off, before the click.** On hold for a flag or a match, “On hold.” with the reason and the link stand in place of the open items, the note and the button, and the warnings below it. If the flag came after the page was opened, the click is refused there with “Not handed off.”, and what was typed stays while the file is open. Otherwise first what stays open, each line with the waiting mark and a link: a confirmed sanctions match in its own words, then "This stays open after the hand-off. **Clearance**"; "A follow-up to the broker is ready to copy. The request stays open after the hand-off. **Review broker requests**". Then what the click settles: "**2 warnings. Handing off settles them:** they stay in Activity and no longer bring this file back to you.", "**1 warning. Handing off settles it:** it stays in Activity and no longer brings this file back to you." Only who may hand off reads that sentence. A value is one line, however many decisions read it: "SIC code: ~~4767~~ **5812**. Changed after triage and after the endorsements were recommended. “Run the recommendations again”, at the top of this page, uses the new value.", "Changed after clearance.", "Changed after a line was dropped.", "Changed after the last hand-off." on a file taken back. A warning about a paper stands in its own words, a flag as "1 red flag is not confirmed." Show five, then **Show 3 more**. For a screen reader the lists are "Stays open after the hand-off" and "Warnings before the hand-off". Without warnings nothing of this stands there. That the endorsement rules wait for approval is not one of them: the page says so at its top, before and after the click.

**The hand-off, after the click:** "Handed off ready for rating by [name] on [date and time]", then where it is so "Changed since: SIC code ~~5812~~ **1711**, by [name] on [date and time]", one line for each value and whoever changed it, and muted "Settled with it:" with the lines of Activity. Nothing about it stands at the top of the page.

**The hand-off:** below the warnings and above the note: "4 items are still open. You can hand off anyway.", "1 item is still open. You can hand off anyway.", or nothing. Where the hand-off settles some of them, the sentence says that they are the ones above: "3 items are still open, 2 of them in the warning above. …", "2 items are still open, both in the warning above. …", from three on "all in the warning above", "1 item is still open, the one in the warning above. …"; with more than one warning "in the warnings above". A preliminary score is named there too ("The AI check", part E). **The values page:** "What changed" in the open value’s box, then **Back to the review**, before the start and after the hand-off **Back to the file**. After the hand-off a link leads to the record that changed, whatever its state, and only its underwriter is led back. **Settled warnings:** on Files and the values page one about a paper ends with "· settled by the hand-off on Dec 31, 2026"; one about a value stands beside the hand-off only. The card "Conflicts" goes on naming papers that disagree, "1 conflict across the documents", and leaves out "to check" once all are settled.

Following a link to a value keeps its row and Confirm in view, even if the PDF or workbook arrives later. The document scrolls within its pane to the passage or cell. Selecting a row by hand still scrolls the page to the source.

**D. After a refusal or without an answer**

| The file, read again | What the person sees |
|---|---|
| In the stage that was asked for, by this person | The normal result, no message |
| In that stage, a start by somebody else | The normal result and "This review had already been started." |
| Handed off while someone was declining or withdrawing | "Not declined. This file was handed off meanwhile." or "Not withdrawn. This file was handed off meanwhile." Triage keeps the typed reason with Cancel, without a submit button. |
| Beyond the requested stage on the same path | The Overview, no message |
| Declined or withdrawn meanwhile | "Review was not started. This file was declined meanwhile." (or "withdrawn"), and Triage's words for that stage |
| Still where it was | "Review was not started. [The API's reason]". No answer: "Review was not started. The workbench did not answer." |
| Still there, but changed | "Review was not started. This file has changed since you opened it. It has been reloaded: check it and try again." |
| It cannot be read either | "Could not confirm that the review started. [Reason] You can try again: a review starts only once." |

The others begin "Not sent on.", "Not declined.", "Not withdrawn.", "Not handed off."; when the file cannot be read either, "Could not confirm that the file was sent on.", "… declined.", "… withdrawn.", "… handed off.", then the reason and "You can try again." At the hand-off a changed file reads "Not handed off. This file has changed since you opened it. It has been reloaded: check it and try again." with the link **Activity**. The message appears once, beside the decision. A changed file also refreshes the wait in the header and Triage and the open items at hand-off. This applies even when a newer version reaches the screen before the person tries again and no decision is sent.

**E. What cannot be read:** "Could not load the score.", "… findings.", "… the endorsements.", "… the values.", "Could not find out who did this.", "Could not check whether this file waits on somebody.", then the reason and the link-like button "Try again". The values page has **Back to the file** below it. The file itself: today's message and "Try again". When the score cannot be read, Triage has no decision buttons. When the endorsements cannot be read, that page has no hand-off button. When only the score or the wait cannot be read, the Overview's row stays.

### What a click changed

The row belongs below the button, form or list the person used. On the other pages of the way through the file it stands above the next step. A page shows it once. The heading is "What changed", with a 3-pixel rule in the link ink on the left. Say what the person did, what changed, what stayed the same and where the work queue now lists the file if it moved.

Cross out the old value in the muted ink. Give the new one weight 600 on the selected surface, keeping the look of a stage, tier or score. Use "New:" for an addition. The crossing and appearance together take 700 milliseconds, once. "Next" starts a second later. With reduced motion both are there at once. A screen reader hears "before 50, now 35" and each result once, as it arrives. If the control has gone, the keyboard goes on from the row’s heading. It does so too where the button stays but pressing it again would ask for something else (“Record quoted” becomes “Record bound”). Of the buttons that save, only Re-score and Run the recommendations again get the keyboard back. A paid button never does. What came by itself, the end of an AI check or what came back (table F), moves neither the keyboard nor the page. After a start or a hand-off it goes on from the first heading of the page.

Only the last saved action in this window carries marks. They stay across topics and the values page. A new saved action replaces them. Leaving the file, reloading or signing out clears them. A second reader or window sees the new state and the activity. A mark goes if the value moves on. A later version with a different stage or underwriter from the one marked clears the row too.

A refusal keeps the typed words and any earlier marks. Without an answer, read the file and the newest action by a person. Check both who acted and whether the value, flag, line or endorsement shows the intended result. Where the same click can be made twice (Re-score, Run the recommendations again, a wait, an outcome), what is read must be newer than what was seen before the click. An older entry by the same person proves nothing, even when the file shows what was asked for. "Try again" only reads. For an outcome, the form opens for the next entry together with the new list.

Only name a change with a known earlier reading. Read the results afresh after the save. If another scoring came between, take the old score from the server’s history and claim neither a change of open items nor a new decline suggestion. A start moves neither tier nor score nor open items: say that they are unchanged, or, if somebody else has moved one of them meanwhile, only how many items are open. A failed score leaves the value saved.

The references in the tables are to the [rules for a change](plans/2026-12-29-2015-feat-every-click-shows-its-change-plan.md).

Square brackets mark what comes from the file. An old value is written here as ~~old~~, a new one as **new**. [Numbers] stands for tier, score and open items as in R6: "Tier: ~~Considered~~ **Undesirable**. Score: ~~50~~ **35**. Open items: ~~5~~ **4**." and, for what stayed, "The tier is still [Considered] and the score is still [50].", "[4] items are still open.", "1 item is still open.", "No item is open.", or R6's one sentence. One item can leave while another comes in, so what is new is named behind the number: "Open items: ~~2~~ **3**, one of them new: [Property: no loss run for 2026]." Where the number stays: "Tier and score are unchanged. Open items: still 3, one of them new: [General liability: no loss run for 2026]." Two are named as well: "two of them new: [A] and [B]". Of more than two only the number is said, for they stand in the file: "Open items: ~~3~~ **18**, 16 of them new." If all are new: "a new one: [A]", "both new: [A] and [B]", "all new". On the values page "Back to the review" keeps enough room below it for the longest of these sentences, which comes after the click; the page does not scroll for it. A rule that still cannot be evaluated is the same item, whatever it waits for. A score without a number is named as today, in quotation marks when it stayed: "the score is still “needs information”".

**A. The row, action by action**

| Action | Where | Words |
|---|---|---|
| Start risk review | Overview | "You started the review. Stage: ~~Triaged~~ **In review**. In the work queue it is now under In review." Then table C |
| Send on to review | Overview | "You sent the file on to review without [industry type]. Stage: ~~Triaged~~ **In review**. …" Then table C |
| Decline, withdraw | Triage | "You declined this file. Stage: ~~Triaged~~ **Declined**. In the work queue it is now under Closed, in “History and all files”." "You withdrew this file. …" |
| Hand off | Overview | "You handed the file off. Stage: ~~In review~~ **Ready for rating**. Warnings: ~~2~~ **0**, kept in Activity. The [4] open items stay listed in Findings. In the work queue it is now under Ready for rating." One open item: "The open item stays listed in Findings." Without warnings, or without open items, their sentence is left out. What stays open is not counted among the warnings. A value that a later document gives otherwise is not counted among the open items: the hand-off settles that document's line |
| Re-score | Triage, top box, below the buttons | "The file was scored again." If the guide's version moved: "Appetite guide: ~~v3~~ **v4**." [Numbers] |
| Drop a line | Triage, in the open part | "You dropped [excess]. Lines: ~~3~~ **2**." [Numbers] In review also "Endorsements: ~~9~~ **7**.", if it moved |
| Restore a line | the same | "You restored [excess]. Lines: ~~2~~ **3**." and the same |
| Expiring premium | where it was entered: Triage or the values page | "[Excess: expiring premium]: ~~unknown~~ **$12,000**." With the tick: "**$12,000, estimated**" [Numbers] |
| Another missing value | Triage, "What is missing" | "[Industry type]: ~~unknown~~ **[Restaurants]**." Then "Still missing: [number of employees]." or, if the file can be scored now, is triaged and is this person's to decide: "You can start the review now." [Numbers] |
| Confirm a value | Values page, in its row | "~~Unconfirmed~~ **Confirmed by you**. [SIC code] is still [7025]." [Numbers] A value a later document contradicts: "~~Needs attention~~ **Confirmed by you**. …" |
| Correct a value | the same | "[SIC code]: ~~7025~~ **7021**." [Numbers] |
| Confirm or correct a value on a file handed off | the same | The same first sentence, then "This file is handed off, so the score is not worked out again." After a correction also: "If the rating uses this value, change it in the rating system too." |
| Confirm all | Values page, above the list | "You confirmed [12] values. Confirmed by a person: ~~2~~ **14**." [Numbers] |
| Confirm a flag | Triage, at the flag | "You confirmed the flag." [Numbers] |
| Dismiss a flag | the same | "You dismissed the flag; it no longer counts." [Numbers] |
| Assign to me | where the button was: in the next step, in Triage's top box, or in the file's header | "This file is assigned to you now. In the work queue it is now one of your open files." When a colleague had the file: "This file is assigned to you now, no longer to [old name]. …" The header's name carries its mark too: "Assigned to ~~[old name]~~ **[your name]**" |
| Assign to somebody, or to nobody | header only, no row | "Assigned to ~~[old name]~~ **[new name]**", "~~[old name]~~ **Unassigned**". A screen reader hears "Underwriter: before [old name], now [new name]." |
| Record a wait | Findings, below the form | "New: **the file waits on [the broker] for [loss runs], until [Jan 6].**" If the queue moves it: "In the work queue it is now under Waiting on broker." |
| End a wait | the same | "The wait on [the broker] has ended." If the queue moves it: "In the work queue the file is under In review again." |
| Remove, add or add back an endorsement | Endorsements, below its line | "You removed “[name]”. [Excess]: ~~4~~ **3** endorsements." "You added “…”.", "You added back “…”." |
| Run the recommendations again | Endorsements | "Ran again under endorsement rules v[4]. Newly recommended: …. No longer recommended: …. Your changes, kept: …." Nothing differs: "Nothing changed: the same endorsements are recommended." When the answer was lost and the run was verified without a list of differences: "The recommendations were run again." |
| Record an outcome | Outcomes | "New: **[quoted] on [Jan 5, 2027], [$12,000].**" If it ends the file: "Stage: ~~Ready for rating~~ **Bound**. In the work queue it is now under Bound, in “History and all files”." |

After any of them, when the guide now suggests declining a line and did not before: "New: **the guide suggests declining [XS].**" and the link "See why" to that line in Triage. While the numbers are read: "The score is being worked out again." If they cannot be read: "The new score is not there yet." and "Refresh". If the score could not be worked out (R13): "The value is saved, but the score could not be worked out." and "Refresh". If "Refresh" finds that somebody else has changed the file in the meantime (R19): "The file has been changed again since."

The same words stand on every page. No row for notes, thumbs, copying a draft, hiding a finding, rows on claims, premises and vehicles, clearance: they show their result in place, as today.

**B. Refused, or no answer,** beside the button

| Case | Words |
|---|---|
| The API refuses | "Nothing changed. [The API's reason]." |
| Somebody else changed the file | "Nothing changed. This file has changed since you opened it. It has been reloaded: check it and try again." |
| No answer, not saved | "Nothing changed. The workbench did not answer." |
| No answer, saved | the normal row |
| No answer, and the file cannot be read | "Could not confirm whether this was saved. The workbench did not answer." and "Try again" |
| Start, send on, decline, withdraw, hand off | today's words: "Review was not started. …" and so on |
| Decline or withdraw, and somebody handed the file off before it arrived | today's words: "Not declined. This file was handed off meanwhile.", "Not withdrawn. …". A refusal like the others: nothing is marked as changed by this click, the typed reason stays, and only "Cancel" is left beside it. The stage in the header is the new one, without a mark |

**C. After the start,** in the row, in this order

| What | Words |
|---|---|
| Endorsements | "New: **[9] endorsements recommended.**" or "No endorsement is recommended." |
| Cost | "No AI was started and nothing was charged." |
| Open items | “Tier, score and open items are unchanged.” If one of them has moved meanwhile: “[5] items are still open.” |
| Still coming | “Endorsement recommendations have been started.” |
| After 20 seconds | “Not there yet: endorsement recommendations.” “Refresh” stands in “Results so far”. |

**D. The end of "Continue review"**

| Part | Words |
|---|---|
| Results so far | "[9] endorsements recommended on [3] lines." "No endorsement recommended." "Endorsements: not run yet." The API's reason to wait. If a rule lacks a value: "…; incomplete for [Property]: [industry type] missing." "Could not load endorsements. [Reason]." Always "Refresh". After the sentence, show each warning in `stale` exactly as it stands on Endorsements, including when the run is incomplete or has not yet taken place. An empty list adds nothing. |
| Earlier work ([n]) | Each entry as Activity words it, then the name and the time. The entry of this person's last click has "New:" and the new value's look. None: "Nothing recorded yet. What you confirm, request or decide is kept here." An AI check is one entry, “Started the AI check: …”; what it does afterwards is not listed. |

**E. Marks at the values themselves:** stage and underwriter in the header; tier and score in the box at the top of Triage; "~~0~~ **1** confirmed by a person" on the values page; "~~5~~ **4 items to review**" at Findings in the topic list; "New" there at Endorsements after a start and at Outcomes after a hand-off, small, in the room between two names; where a topic already gives a reason to look, the reason alone.

**F. What came back since its underwriter last looked,** in the same row, once, for them alone. Several stand one after the other: values, the answer, other emails. When something comes back while the file is in front of them, the file is read again and the row says it at once. A window in the background opens nothing.

| What | Words |
|---|---|
| The broker's answer | "The broker replied. 4 documents arrived. **Open the documents**", "The broker replied without a document." |
| Other emails | "An email arrived with 2 documents. **Open the documents**", "An email arrived. It has no document for this file.", "2 emails arrived with 3 documents. **Open the documents**" |
| A value changed after the hand-off | "SIC code: ~~5812~~ **1711**, changed by Constance Achterberg after the hand-off." |

**Open the documents** stands once on a page. In to work, in review and after the hand-off it is the step in the box, and the row only says that they came. On a file still arriving it stands in the row with "Next", until it is followed. Where nothing is left to do (blocked, declined, withdrawn, with an outcome) it is a plain link in the row.

The same words stand in the bar at the lower edge wherever that row is not in the window when it comes: on every other topic, on the page that shows the values beside their source, on an Overview scrolled away from it, and where the bar with "Next" covers it, as on a phone; there it stands above that bar. It takes its own room at the end of the page, so that the last value, link or field can be scrolled free of it. "See what changed" leads to the row and brings it into the window: on "AI check" the end of a check to the row on that page, everything else to the Overview. "Close" takes the bar away. The row and the bar never say it at once. A file from received to cleared has no box "Next step" on its Overview. There the row stands by itself above the page.

### The AI check

On a decided submission the check against the playbook shows the count of flags when the check was complete or only documents were missing and every remaining document was checked. If something else changed before the decision, keep “No longer covers the whole file.” Beside an agent or summary whose result went with an email, show “Its result was removed when an email was deleted.”

The one primary button in a submission file is **Run the AI check (paid)**, with a coin. Only a person who can start it sees it, in review, on AI check. The page names what will run above the button and what it will cost below, including anything that may follow. It offers only the missing work. Completed parts are under “Run a part again”. A second press does nothing, as does a mouse click in the first 600 milliseconds. On a phone the bar leads to the box, never to the paid button. “Next” never points to the button.

The label belongs to a number under the current score rules. It stays preliminary until every agent needed has finished and the documents have been checked against the approved playbook. A change that leaves something unchecked makes it preliminary again. Without documents or an approved playbook the page warns before the click. The label holds while work runs and is fixed when review ends. Say what is unchecked wherever nobody has looked.

At the end show the old score, the new one and why, without moving the keyboard or page. The row belongs on Overview and AI check. Elsewhere the bar leads to Overview. On Overview in review the score gives the numbers, the AI check row gives progress and the Summary card gives the summary.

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
| Running | the sentence of table C for this reader | See the progress |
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
| While it runs, for the file's underwriter | "Running. You can go on working here or open another file. This one comes back in “Needs you” when the check is done." and each part with "Waiting", "Working" or its result |
| For everybody else | "Running. You can go on working here or leave this file. The result comes back to [underwriter]." and the same |
| Nobody has the file, or "File status and follow-ups" is off | "Running. You can go on working here or leave this file. The check goes on." and the same |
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
| The row, no document was checked | "The AI check is not complete: this file has no documents to check. Still [50], and preliminary. New: **[…].**" The bar carries the same reason. Without an approved playbook the row says “The AI check is not complete: the documents were not checked.” If what was found outside moved the score: "… Score: ~~50~~ **35**, because [1 red flag] counted, and preliminary. New: **[…].**" |
| The row, something changed while it ran | "The AI check is done. Still [50], and preliminary, because something changed while it ran. New: **[…].**" or "… Score: ~~50~~ **35**, because [1 red flag] counted, and preliminary, because something changed while it ran. New: **[…].**" If a part failed as well, the words for that stand, and nothing is said of the change here; the row "AI check" names it |
| The row, one part was run again while others are left behind | the same without "because something changed while it ran": it had changed before |
| The bar, on other pages and on an Overview whose row is not in the window (table F) | "The AI check is done. Score [50], now [35]." · "… Still [50]." · "… Score now [35]." · "The AI check is not complete." · "The AI check is not complete. Score [50], now [35]." · if something changed while it ran: "The AI check is done. Score [50], now [35], and preliminary." or "The AI check is done. Still [50], and preliminary." · if a part failed when it was run again: "[The casualty agent] failed. The score stays [35]." or "… reached its limit of [$3.00]. The score stays [35]." ("The check of the documents failed. …", "Writing the summary again failed. …"). With "See what changed" and "Close" |

"New: …" stands only when there is something new: a summary this check has written, and what its agents found.

**E. The other pages**

| Page | Was | Becomes |
|---|---|---|
| Triage, below the decision | "Start risk review records your decision to continue. It starts document checks, a summary and endorsement recommendations where available. …" | "Start risk review records your decision to continue and lets the endorsement rules run. No AI runs and nothing is charged. Open items stay open. Cannot be undone." |
| Triage, the form to send on | "Sending on starts …" | "Sending on lets the endorsement rules run. No AI runs and nothing is charged. Cannot be undone." |
| The row after the start | document checks, summary, score | "New: **[9] endorsements recommended.** No AI was started and nothing was charged. Tier, score and open items are unchanged." Until they are there: "… Endorsement recommendations have been started.", after 20 seconds "… Not there yet: endorsement recommendations." The one "Refresh" stands below, in "Results so far", and what it finds comes into this row too. The start itself moves none of the three. If one of them has moved meanwhile, that is somebody else's work, and the row says only "[4] items are still open." |
| Overview, "Earlier work" | an entry for each agent somebody started | one entry for the click: "Started the AI check: [the casualty agent, the check against the playbook, the summary]", with the name and the time. What the check then does by itself is not listed there |
| Triage, "Flags from the playbook" | "Not read for the playbook yet." and a button | "The documents have not been checked against the playbook. That is part of the AI check, which is optional and costs money." with "See what it does and costs". On a file without documents, if there is something else to check: "What outside sources found has not been checked against the playbook. …". Before the review: "… That is part of the AI check, which can run after the review has started." While it runs, without a link: "The documents have not been checked against the playbook yet. The AI check is running." Where it cannot run, without a link: "The documents have not been checked against the playbook. [Not available here. / This file has no documents. / The playbook looks for nothing in a file like this.]" After a change: "Read for the playbook v[1] […]. That does not cover the file as it is now. That is part of …", and while it runs "… That does not cover the file as it is now. The AI check is running." If the documents are checked once more without a change, only "The AI check is running." stands behind the reading. Without an approved playbook it stays "There is no approved playbook yet." Closed, the part says "documents not checked yet" or "not checked since the file changed" |
| Summary | "No summary has been written yet." and a button | "Not written yet. It is part of the AI check." No link: the row "AI check" on the same page has it. While it is written: "The summary is being written." After the review: "No summary was written." If the summary went with an email: "The summary was removed when an email was deleted." Below a summary: "Written by the AI check that [name] started." When a value has changed: "A value it cites has changed since it was written ([date])." and, for whoever may start it, while the review goes on and no check runs: "It can be written again on the page “AI check”, which costs money." |
| Above the hand-off button, below the warnings | "[4] items are still open. You can hand off anyway." | "[4] items are still open and the score of [50] is preliminary. You can hand off anyway." Where warnings above name some: "[4] items are still open, [2] of them in the warning above, and the score of [50] is preliminary. …" Without open items: "The score of [50] is preliminary. You can hand off anyway." |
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

## 4. Triage topic (m2c)

```
Appetite tier     Score                                                    Likelihood to bind
[Considered]      50  Preliminary  Not enough history        [up] [down]
                  The AI check has not run yet.

By line    {GL Considered} · {XS Undesirable} · {Prop Preferred}
The guide suggests declining XS. See why, or drop the line ▸
Prop has no expiring premium. It only affects the weight of the line. Enter it ▸

Your decision: review this file, decline it or withdraw it.
[Start risk review]  [Decline…]  [Withdraw…]
Start risk review records your decision to continue and lets the endorsement rules run. No AI runs and nothing is charged.
Open items stay open. Cannot be undone.
Decline and Withdraw ask for a reason first.

Details    The explanation behind the summary. Open what you want to check.
▸ How the tier was worked out                  3 lines · 1 expiring premium missing
▸ How the score was worked out                 from 50
▸ How the likelihood to bind was worked out    1 of 3 quotes bound, 10 quotes needed
▸ Flags from the playbook                      documents not checked yet
▸ Versions and assignment
```

Each result stands once in the box, with its explanation in one part below. When the box has room, the three headings line up, as do the three results. The note about document checks goes beside the score or below the row of results. In a box narrower than 400 pixels the readings stack, each under its own heading, with the note under the score.

#### Above and below the buttons

The words asking for a decision apply while the file is triaged. Once the review starts, the box says “In review since [date and time]” and shows any current wait on somebody else. On an unassigned file in review, a person who may take it sees “Assign to me” in the header on Triage and in the first box on Overview. If the findings cannot be read, the header on Overview takes its place.

| State | Words |
|---|---|
| One's own, or nobody's and may decide | "Your decision: review this file, decline it or withdraw it." |
| It waits on somebody else | Above that: "This file waits on [the broker] until [Jan 6]. You can decide now anyway." |
| Somebody else's file, may decide | "Next step for [name]: decide on this file. You can decide too, because you can assign files." |
| Somebody else's file, may not | The API's reason |
| Nobody's | May take it: "Assign this file to yourself to decide on it." and "Assign to me". May only assign, or neither: the sentences of table A |
| The role does not decide | "Next step for [name]: decide on this file." |
| Needs information | "Ranking is on hold: [industry type] is missing." "Your decision: …" does not stand there then. Who may decide but not send on, further: "Ask the broker for it, or enter it below if you know it. A person who can send files on can do so without it." and **Review broker requests** |
| Below the buttons, small | "Start risk review records your decision to continue and lets the endorsement rules run. No AI runs and nothing is charged. Open items stay open. Cannot be undone." Then "Decline and Withdraw ask for a reason first."; who may send on: "All three ask for a reason first."; who may only send on, as today: "Send on asks for a reason first." |
| In the form "Send on to review…" | "Sending on lets the endorsement rules run. No AI runs and nothing is charged. Cannot be undone." |
| In review | "In review since [date and time]" and any current wait |
| Declined or withdrawn | "Declined by [name] on [date and time]." and "Reason: [reason]", two lines, then "Show all". One's own file: **Back to the work queue**. Without a recorded change of stage, only "On [date and time]." |

The buttons are "Start risk review", "Send on to review…", "Decline…", "Withdraw…", in this order. "Re-score" stands 24 pixels apart from them.

When Re-score is the only button, no explanation follows it.

When several lines lack a premium, the box says “GL, CA and WC have no expiring premium. It only affects the weight of the lines. Enter: GL · CA · WC”. Each line after “Enter:” is a link named for the field, such as “Enter the expiring premium for GL”. A person who cannot enter it sees just the two sentences.

When a value is missing, “What is missing” comes first under Details, open and with a count. The other parts start closed. The tier counts dropped lines separately, as in “2 lines · 1 dropped · 1 expiring premium missing”.

When an approved model gives the likelihood to bind, the title names the version, as in “from likelihood model version 3”. Otherwise a short record shows the minimum kept with the score, as in “0 of 1 quote bound, 10 quotes needed” or “no quotes yet, 10 needed”. A score without that minimum keeps “not enough history” when the record is short.

“How the score was worked out” describes the flags counted in that score. Without a counted flag the closed title says “from 50”. It adds “, no flag counted” only after a reading under the approved playbook, even if the file has since changed. Both links to counted flags in Triage open “Flags from the playbook” if a counted passage has a spotted flag. Otherwise they open “How the score was worked out”. “Flags from the playbook” uses the same current reading as the list inside. If the reading found none that count, the closed title says “no flag in the documents” or, when only outside findings were checked, “no flag in what outside sources found”. Its title stands alone while loading. It can say “no approved playbook yet”, “documents not checked yet”, “not checked since the file changed” or, after a change of version, “not checked for playbook v2 yet”. After a reading under the current version it gives the number of current flags with evidence that have not been dismissed, as in “1 flag, confirmed”, “3 flags, all confirmed” or “3 flags, 2 not yet confirmed”.

A link in the box keeps the open files and other topics’ settings. Each click opens its part and moves focus to the place it names. For an expiring premium the top of the line’s row comes into view below the header and the cursor goes into its box. Closing another file or refreshing the data leaves the part and scroll position alone. An error opens the part it belongs to. Closing a part preserves what was typed. Entering a premium, dropping a line or restoring one leaves the part open.

## 5. Loss runs topic (m2d)

```
Loss runs                                       5 policy years before 01 Jan 2027 · undeveloped, untrended
            2022      2023      2024      2025      2026
 GL         0         1 · 12k   0         2 · 48k   no loss run          ← "no loss run" and "unknown", never zero
 Property   0         0         1 · unknown         0         0

[ Search… ] [Columns ▾] [Export]   [Add a claim]                              ┌ larchmere-loss-run.pdf   page 2 of 3  [−][+] ─┐
 Claim      Line  Loss date  Status  Paid     Reserved  Source                 │                                              │
 GL-88213   GL    03 Mar 25  Open    12,000   20,000    loss-run.pdf p2  ▸     │   … the row, highlighted in its source …      │
 GL-90114   GL    19 Aug 25  Closed  16,000   0         loss-run.pdf p2  ▸     │                                              │
 PR-1022    (excluded: duplicate of GL-88213)   [Include]                      └──────────────────────────────────────────────┘
```

The words "undeveloped, untrended" beside the grid are the owner's call of 18 November 2026, to be in place before the demo. Later (section 12): a second view of the same grid, developed and trended. Since 7 December 2026 the topic opens on the developed and trended view, and both views set out a table per line with a row per policy year (section 12, "Loss runs: developed and trended"); the grid drawn here is the earlier layout.

A loss run must be by line of business (the owner, 18 November 2026): one that gives no policy periods by line, or none for a line it lists claims on, fails a check of its reading with the error "Loss run needs to be by line of business", and the submission needs attention for it until every requested line still on the file has a policy period. After one line has come, the request and drafts name the lines left, for example “Loss runs by line of business: still missing for commercial auto and property”. The grid still says "no loss run" for the years it leaves uncovered.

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

Built in the depth pass (`m5i-property`): a person adds, corrects or removes a premises and its buildings here; wildfire and the violent crime grades; the insured value at each grade; the roof's year and age; the rules on a grade and the premises each fired on; a map.

## 7. Clearance queue and topic (m2a)

```
Clearance      [Waiting on a person 6]  [Cleared today 14]
 This submission                              Clashes with                               Why
 Ironvale HVAC Inc. · Birchline · GL, Auto    Ironvale HVAC Inc. · Dovetail · GL         Competing broker: same tax ID, same line
                                              [This one proceeds] [The other proceeds] [Carry on]      reason: [            ]
```

A flag about a file the reader may not open says “An underwriting manager decides this, because it is about a file you cannot open. They find it in Clearance.” Once decided it reads “Decided” with the time, and not how or by whom. Who decides no flags reads “Awaiting a clearance decision.” Who may not revoke an escalated clearance reads “Awaiting a revocation decision.” The reason of a file in review begins with “Holds the hand-off.” These flags stand first under "Waiting on a person", then the others, the longest wait on top; a column somebody sorts by goes before that.

Depth (m5a): the tabs "Too early", "Escalated" and "OFAC" beside the others, each with its count; a choice that displaces the incumbent or the cleared broker is drawn disabled and says what letter it waits for.

OFAC screening (m5n, depth contract section 21): the step is "OFAC screening" on the Clearance topic's card and "OFAC" on the queue's tab, whichever list answered. Under the heading the card says where the answer came from, worded by the API from the result: "OFAC's SDN and consolidated lists, published Nov 23, 2026" (each list's own date when the two differ) for OFAC's lists; the "Synthetic" tag and "A stand-in list of invented names, not OFAC's" for the stand-in (the setting `LIVE_SANCTIONS_LISTS` off). Then how many names were screened and when, and "No possible match", or each possible match. A match on OFAC's lists reads "… reads 91% alike with ENTRY NAME (a.k.a. THE NAME THAT MATCHED)", the alternate only when it was one that matched, over a line with the entry's kind, programmes, list and date and its number on the list ("entity · programmes A, B · OFAC's SDN list, published Nov 23, 2026, entry 12345"); OFAC's files give no country or day of listing, so neither is shown. A stand-in match keeps its invented country, programme and day. The names count as screened only when the last screening did not fail, read the names on the file now, and read the list that answers now; otherwise the card holds, saying why, and the hand-off says "Not through OFAC screening: " and the same reason. "Not screened, hand-off held: OFAC's lists have not been downloaded yet. The daily run screens the names once OFAC's lists are held." (or "OFAC's copy of the lists could not be read (…)" in place of the first sentence); "… its last screening read a stand-in list of invented names, not OFAC's. The daily run screens the names against OFAC's lists."; "… OFAC's lists are newer than the last screening read. The daily run screens the names against OFAC's lists."; "… a name changed since the last screening. The daily run screens the names again, if nothing has sooner."; "… the last screening read OFAC's lists, and the stand-in answers now. The daily run screens the names again, if nothing has sooner." These words are drawn only from extracted to in review; a file past the hand-off shows what it was screened against and nothing held. While the copy of the lists cannot be read for a moment, a file screened before keeps its screening and the card holds with "OFAC's copy of the lists could not be read (…)" until it can. Under each match: "found Nov 20, 9:14 AM, last screened Nov 30, 4:02 PM", the last screening that did not fail; the queue's column for how long a match has waited is "Found". A name with no Latin letter or digit is not compared, and the card says so under the heading ("Общество could not be compared: it has no Latin letters or digits."), says "No possible match among the names compared." for the rest, and holds nothing for it. One possible match per name and entry, through the entry's closest name; a decision stays with the name as it is compared, so "Acme Ltd" corrected to "Acme Ltd." is not asked again. A match still returned when the file is screened again keeps its place and its age; one no longer returned is set aside with a reason in words: "Screened against OFAC's lists" (a stand-in match when OFAC's lists take over), "The name is no longer on the file", or "No longer a possible match on OFAC's SDN list, published Nov 23, 2026". The stand-in never sets aside a match from OFAC's lists while its name is on the file. The attention item and the log entry name the list that answered in the same words, and the log counts every match open on the file ("1 possible match open").

```
Clearance  [Waiting on a person 8] [Not qualifying 0] [Too early 1] [Escalated 0] [OFAC 1] [Resolved] [Cleared today]

Clearance topic
 Cleared until Jan 13, 2027: any reply from the broker moves the date on.          ▸ Escalate: kept alive without substance
 ⚠ Clearance lapsed: no reply from the broker since it was cleared until Nov 11, 2026. It no longer holds the insured. A reply from the broker may clear it again; if it doesn’t, an underwriting manager can say why.
 ⚠ Incumbent protected: Lodestar holds the expiring policy … needs a broker of record letter
   [Incumbent keeps the account] [The new broker proceeds (disabled)] [Carry on]     reason: [        ]
   ⚠ The new broker proceeds: a broker of record letter for Birchline is pending: it takes effect on Nov 27, 2026 unless rescinded

OFAC screening                                                                                      [Synthetic]
 A stand-in list of invented names, not OFAC's
 3 names screened Nov 20, 2026, 9:14 AM: the insured and every named insured. Screened again when a name changes or one is added.
 ⊗ Possible match, hand-off held: Karvella Shipping Holding LLC reads 98% alike with Karvella Shipping Holdings Ltd.
   Invented country · invented programme · listed Mar 4, 2024 · synthetic list
   [Not a match] [Confirmed match]   reason: [        ]
 Nothing is blocked or ended by a match; a person decides.

OFAC screening                                              (the setting on, OFAC's lists answering)
 OFAC's SDN and consolidated lists, published Nov 23, 2026
 2 names screened Nov 30, 2026, 4:02 PM: the insured and every named insured. Screened again when a name changes or one is added, and when OFAC publishes newer lists.
 ✓ No possible match.

Broker of record letters                                    the only way to displace the incumbent or the cleared broker
 Birchline for general liability in place of Lodestar   ⚠ Pending: takes effect on Nov 27, 2026 unless rescinded
 ▸ Record a rescinding letter   ▸ Reject the letter
 Record: Letter [file ▾] Received on [ ] Dated [ ] In place of [broker ▾]  Lines ☑ …  ☐ On the insured's letterhead ☐ Signed  [Record the letter]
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

While the design assistant that made a draft of the score settings is replying, the draft is neither saved nor submitted: “Not now: the assistant is still replying to your last message.” Discarding it stays open.

## 9. Approvals (m2b)

```
Approvals     waiting 2
 Appetite guide v4      submitted by <owner> 12 Nov      2 changed · 1 new       [Open]   → the changes, each rule beside its passage
 Score settings v3      submitted by <owner> 12 Nov      weights 50/30/20 → 40/40/20
                        Comment [                          ]      [Return]  [Approve]
```

The person who submitted sees the list without the two buttons.

Approvals and the skill file show the round being decided. A pending round is required. Approve and Return are disabled while a request runs. A refusal says “Your decision wasn’t applied.” The card checks the version itself even if it has left the list. A successful read with no pending version says “This version is no longer awaiting a decision.” If a refusal is known but the read fails, add “We couldn’t refresh the status.” If both the answer and the read are lost, say “We couldn’t confirm your decision or refresh the status. Don’t submit again.” Check status only reads. Unresolved and completed versions offer neither decision.

A refusal on an unchanged round gives the reason (“Your decision wasn’t applied. Not now: …”; a comment is at most 4,000 characters). When the version read back shows who decided, a lost or refused answer says so: the reader's own decision shows as done, and another's reads “Your decision wasn’t applied. Silas Thorvaldsen returned this version on Dec 25, 12:04 PM.” (or “approved”). A recorded decision moves focus to the page's heading (“Approvals” or “Skill files”) unless the reader moved elsewhere, and says “Endorsement rules v3 returned.” or “… approved.”

While reads fail the card says “Your comment is kept.” When the same round is read again, after a failed read or a lost answer, the comment is back in its box.

A new round keeps the card in place, with the current facts and a blank comment. Each earlier unsent note is read only while its round is still visible, and none replaces another. They stay in memory until the reader leaves. Review round 2 (using the actual round number) opens the fresh controls. Score settings must match the displayed version and round. A stale action focuses the notice once unless the reader moved elsewhere. Automatic changes focus it only from inside the active card. Otherwise the active page announces “An approval changed. Review the new round before deciding.” Hidden tabs and unchanged polls stay quiet.

A demo tab checks the account before sending. A switch or lost access covers the old page, clears its open files and drafts, and opens the current account’s start page or sign-in, without a landing notice.

## 10. Portfolio (m2g)

Effective date, Underwriter and Line of business stay visible. More filters holds the other eight selectors. Show every additional active filter with a way to remove it. Overview leads with counts and rates, followed by current status, appetite tier and score status. Keep synthetic history, future dates and unknowns visible. A submission without a recorded tier reads “No tier recorded”. Expand Stages reached, Reported premiums or How we count quotes and binds when needed.

```
Portfolio      Synthetic history
[Effective date ▾] [Underwriter ▾] [Line of business ▾] [More filters]      [Saved views ▾] [Reset]

[Overview] [Exposures] [Targets] [Team] [Producers] [Over time]

Overview      Submissions 742 ──▸ Quoted 148 (20%) ──▸ Bound 61 (41%)            By tier      Attractive 212 · Caution 40 · Adverse 131 · none 359
                              └─▸ Declined 402        └─▸ Lost 70 · open 17      By state     Scored 610 · Needs information 22 · Decline suggested 38

Exposures     Measure [Total insured value ▾]     by state ▂▅▇▃▂     by industry type ▂▇▅▃        31% of submissions have no insured value
Targets       Line / industry type / state:   actual ▇▇▇▇▇░░ target          in counts
Team          Underwriter   Submissions   Quoted   Quote rate   Bound   Bind rate      ▸ monthly counts by tier
Producers     [Brokers] [Offices] [Producers]   [Quote and bind rates ▾] [Columns] [Export]
```

Every count opens the queue with the same filters. Premium appears only as a list of what outcomes recorded. Later: premium totals, a forecast, a map. Decided on 18 November 2026 for the depth pass (section 12): more periods, targets set against the part of the year gone, rates over time, and the broker's office.

## 11. Intake, email and review screens

Intake shows whether automatic reading is available. Expand “How documents are read” to see the reader for each document type and model details. The review screen shows the SIC code, each line's governing state, vehicles and loss periods. Each loss run period and each vehicle group has a heading of its own that says what it is: “Loss run, general liability, Feb 21, 2022 to Feb 21, 2023”. The periods stand by line, the oldest first; a record that a person typed in ends with “added by hand”. The Loss runs topic reuses its document view.

### Documents that disagree with the file

The card "Conflicts", the notes under Files and the values page say it in the same words. A line counts as one thing to check, in the file, the brief and "Needs you".

| When | Words |
|---|---|
| A document gives one value otherwise | "application.pdf differs from the file in 1 value: federal tax ID" |
| Several values of one name | "statement_of_values.xlsx differs from the file in 45 values: building value (40) and year built (5)". The number in brackets stands only from 2 on |
| More than three names | "revised_application.xlsx differs from the file in 52 values: effective date, building value (40), year built (5) and 6 more". The last number counts values |
| Order of the names | Effective date, lines, limits, the insured's name, federal tax ID, sales, payroll; then the name with the most values |
| Two documents of the file share a name | "application.pdf (received Dec 30, 2026) differs …"; both on one day: "(received Dec 30, 2026, 2:05 PM)". The same words stand beside the name in the list under Files and in the tabs of the values page |
| A premises only one document lists | "Premises 3 is on statement_of_values.xlsx but not on application.pdf. Confirm or correct its street, or remove it under Property exposures." Without a street: "its address" |
| Dates in a sentence across documents | "The effective date differs: application.pdf says Feb 10, 2027; the broker's email says Mar 10, 2027" |
| The remark at the value | "The application (application.pdf) says Mar 10, 2027", written as the value above it is: a date, an amount "$450,000", "Yes" or "No", a choice and the lines by their names. Numbers and text stand as the document gives them |
| The remark where two documents share the name | "The application (application.pdf, received Jan 1, 2027, 10:03 PM) says …", and "Source: application.pdf, received Jan 1, 2027, 10:02 PM, cell B4" |
| A value a person had confirmed or corrected, and a later document says otherwise | On the values page it stands under "Needs attention" with "Check", and **Confirm** is there again beside **Correct** |

A value leaves the line when a person confirms or corrects it after the document came. The last one takes the line with it. Until then the remark at the value says what the document says, with the triangle and on the tint of a value to check, and the button that confirms all verified values leaves it out. As soon as the value has its tick, the remark stays to read as plain text without either; so it does where a hand-off settled the line of a value a person had confirmed or corrected. A later document that says otherwise brings both back.

Above the hand-off button the line stands in the same words. Activity and "Settled with it" name no file: "A document differs from the file in 2 values: effective date and federal tax ID". After the hand-off the line ends with "· settled by the hand-off on Dec 31, 2026"; a document that comes later has a line of its own, without these words.

### Deleting a received email

Under **Delete this email?**, name each submission that stays. Without documents, the first item under “This removes, for good:” is “the email;”. If no submission goes with it, the second is “what the activity history says about it. The history keeps who did what and when, and records this deletion with your reason.” Give one sentence for each untouched file, for example “SUB-2026-00062 (Osterley Tile Company) stays as it is.” Activity says “Deleted a received email”.

With documents, list the documents and every value read from them, including how many a person confirmed or corrected. Name only the work that goes (summary, all drafts, AI check and agent findings). An AI check still at work goes even on a decided submission. When the AI check goes, say “A new AI check costs money”. The last item says “most of what the activity history says about them. What stays: who did what and when, some lines about flags and insureds, and this deletion with your reason.”

Before the reason, give each changed name, including “Unknown insured” if nothing else names it. “What a person typed stays, except on a building, a vehicle or another entry that only this email listed.” The other documents and emails fill in the rest. In triage or review the score is worked out again. On a decided submission the stage and score stay as decided. Say nothing about a score before triage.

Intake says “The email was deleted, with its documents and every value read from it.” Without documents it says “The email was deleted, with every value read from it.” Only a changed file gets a link. It opens with the new score, documents and history even if the person just left the file. Link each changed submission by number in “[SUB-2026-00063] has changed: its other documents and emails count now.”

### Deciding an email, and adding a broker (27 November 2026; plan section 14, points 56 to 58)

For whoever may upload. On the Intake page the form opens under the email's row; on the email's page it is a card.

```
Received  From                     Subject                          Read as      Status        Submission
09:14     a colleague              Referral: Acme Print LLC         Unrelated    Unrelated     -            [Treat as a submission]
09:20     someone@new-agency…      New submission: Birch Foods      New subm…    Review needed -            [Try again] [Resolve]
            ⚠ someone@new-agency.example is not a known broker contact

 This opens 2 submissions, one for each insured the email names: Alder Fabrication LLC; Birch Haulage Inc. A name you type replaces the first, unless an application gives another.
 This email is [A new submission ▾]   Broker [Choose the broker ▾] [Add a broker]   Insured [                 ]   [Save decision]
 someone@new-agency.example is not a known broker contact. Choose the broker, or add it to the list.

 ┌ Add a broker ────────────────────────────────────────────────────────────────────────────────────┐
 │ Broker name [            ]  Kind [Retailer ▾]  ☐ Appointed                                        │
 │ Office name [            ]  City [          ]  State [  ]                                          │
 │ Contact (optional). Give a name and an email, or leave both empty.                                 │
 │ Contact name [           ]  Contact email [              ]                                         │
 │ Email domain (optional) [agency.example]  The part after the "@" in the broker's addresses, such as │
 │      agency.example. Every email from it is then matched to this broker. Leave it empty for a      │
 │      public mail service.                                                                          │
 │ [Add to the list of brokers] [Cancel]   Still needed: the contact's email (or clear the contact's name). │
 └────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- An email read as not a submission offers "Treat as a submission"; on its page the card is headed "Treat this email as a submission" and says when to use it. Any other email that waits offers "Resolve", and its card is headed "Decide what this email is".
- The broker list holds every broker of the organisation. Its first choice is "Matched from the sender: <broker>" when the sender is a known contact; otherwise "Choose the broker", and the decision cannot be saved for a new submission until one is chosen.
- When the sender is matched to no broker but an email attached to it is from a known broker's address, the list starts on that broker and the line under the row reads "The attached email is from <address>, which is <broker>'s. <broker> is chosen; change it if that is wrong." (plan section 14, point 62).
- "Add a broker" opens the form under the row. The contact is filled in from the email's sender unless the sender is one of the organisation's own people. When the sender is one of them and an attached email is from an address no broker has, the contact is filled in from the attached email instead. Once added, the broker is the one chosen, and the page says "<name> was added to the list of brokers." A refusal (a name already in the list, an address that is another broker's or the organisation's own) is shown in the API's words.
- An email attached to the email is listed with the attachments, and so are the files inside it.
- An attached email that could not be opened, or sits more than three emails deep, is named among the reasons the email needs review, and stays in the list as a document.
- The notes say when Outlook’s winmail.dat may hold files, when the email is encrypted or when part of it could not be read, and how to bring the files in. For a link in an Outlook message the note asks the reader to ask the sender to attach the file.
- On an email already on a submission, Intake leaves out "Try again" if only notes about files that could not be opened remain. Those notes stay until the office brings a document to that submission in a later email that has no such notes.
- Opening the add form puts the cursor in "Broker name"; closing it returns to "Add a broker".
- The email domain is refused in words when it is not one: a whole address typed there is answered with the domain to enter, and anything else that is not a domain (a web address, a single word) says what the field takes.
- A contact is a name and an email together, or neither. While "Add to the list of brokers" cannot be pressed, the form says beside it what is still needed, in the order of the form: the broker's name, the office's name, the office's city, the state as two letters, and the half of a contact that is missing.

### Brokers, in the configuration view (27 November 2026; plan section 14, point 61)

A panel of the configuration view, listed only for those who may remove a broker.

```
Brokers   9 brokers
 Every broker in the list, with its offices and contacts. A broker can be removed only while nothing refers to it: no
 submission, open or closed, and no broker of record letter, follow-up or assignment rule names it, its offices or its
 contacts. Removing it takes its offices and contacts with it, for good.

 Birchline Risk Partners      Retailer, appointed
   Offices   Atlanta office (Atlanta, GA); Savannah office (Savannah, GA)      Contacts   <name> <address>; …
   Email domain   birchline.example      Added   Nov 14, 2026
   Birchline Risk Partners has 192 submissions and 1 broker of record letter; it cannot be removed

 Tidewater Agency             Retailer, not appointed
   Offices   Savannah office (Savannah, GA)      Contacts   <name> <address>
   Email domain   unknown       Added   Nov 27, 2026                                                        [Remove]

   This removes Tidewater Agency, its 1 office and its 1 contact from the list of brokers, for good.
   The activity history records the removal with your reason.
   Reason for removing [ Why is it being removed? (required)        ]      [Remove for good] [Cancel]
```

- A broker that something refers to shows why it stays, in the API's words, and has no button.
- "Remove" opens the confirmation under the broker, with the cursor in the reason; "Remove for good" waits for a reason of three characters; Cancel returns to "Remove".
- After removing, the page says "<name> was removed from the list of brokers." and the list is read again. A refusal is shown in the API's words.

## 12. Decided for the depth pass (18 November 2026)

From the owner's notes after walking the review link. None of it is built before the demo, except the words "undeveloped, untrended" on the loss grid (section 5). "depth contract" in the margin means the part waits for the depth contract step (plan section 11, Step 5), because it needs a record, a field or an action the workbench does not have yet; the other parts need only the screen and the API.

### The submission file, one topic at a time

The owner, 28 November 2026: this replaces the long page decided on 18 November, where every topic followed on one page and it was hard to tell which boxes belonged to the topic chosen.

```
‹ Queue      [Larchmere Hotels LLC ×] [Ironvale HVAC Inc. ×] [Mossbank Rentals Co. ×]                     several files open, as tabs
Larchmere Hotels LLC   Renewal   ·   Effective 01 Jan 2027   ·   …   ·   In review                         the header stays in view

┌ Topics ─────────────────┐
│ Overview                │
│ Named insureds          │ ┌───────────────────────────────────────────────────────┐
│ Coverages               │ │ Coverages                                              │  only the chosen topic's boxes,
│ Triage                  │ │  …                                                     │  their middle level with its name
│ Casualty exposures (●)  │ └───────────────────────────────────────────────────────┘
│ Property exposures      │
│ …                       │
└─────────────────────────┘
   stays in view, and the names
   never move; the chosen topic
   has the reading fill
```

- One topic at a time. The file opens on Overview; choosing a name shows that topic's boxes and nothing else, with the page at its top. The address names the topic, so a link or a reload opens it.
- The names in the list stay where they are; each name that can be chosen keeps the room its chosen, heavier form needs, so choosing it re-wraps nothing. Where the chosen topic's boxes fit on the screen, their middle is level with its name, and no box is pushed off the screen to do it. Where they do not fit, the first box is at the top, under the header, and the page scrolls through the rest.
- The chosen topic has a fill of its own, darker than the selected surface: on its name in the list and behind its boxes. The boxes keep the panel colour. Where the fill behind the boxes is beside the name, the name reaches across to it, so the two are one shape.
- A topic keeps what a person typed in it while the file is open: going to another topic and back loses nothing.
- A topic's data is fetched when it is first chosen, so a long file opens as fast as a short one. The count of items to review is read when the file opens so the topic list can mark Findings before a topic is chosen.
- A topic with nothing for this submission stays greyed under Unavailable and cannot be opened. A topic that needs attention keeps its refer triangle in the list and says why at the top of its part.
- Each open file is a tab above the header; the open files are part of the address, so a reload keeps them. Closing the last one returns to the queue. The tab of a file that is not in front says what came back on it, in the words and with the mark of the work queue ("Broker replied", "AI check done"; a failed or incomplete check with its octagon), or "AI check running" with its dots. It says nothing of older work. The name may shorten for it, the reason may not.
- The owner's name for this view is "UW analysis". Where the view needs a name on screen (the page title, the menu), that is the name; the documents go on calling it the submission file.

### The owner's changes of 2 December 2026

Plan section 14, point 65. Where a drawing elsewhere in this file still shows the earlier names, this section governs. The order of the list, and where Vehicles is, changed again on 7 December 2026 (the next section).

```
┌ Topics ─────────────────┐
│ Overview                │   NAMED INSUREDS (one topic)
│ Named insureds          │   ┌ First named insured ─────────────────────────────┐
│ Coverages               │   │ Legal name · Address · Industry type · SIC · …   │
│ Clearance               │   └──────────────────────────────────────────────────┘
│ Renewal                 │   ┌ Other named insureds ────────────────────────────┐
│ Triage                  │   │ Organisation · Relation · Operations · State     │
│ Vehicles                │   │ [Add an organisation]                            │
│ Casualty exposures      │   └──────────────────────────────────────────────────┘
│ Property exposures      │   ┌ Other submissions of this insured ───────────────┐
│ Loss runs               │   └──────────────────────────────────────────────────┘
│ …                       │
└─────────────────────────┘   PROPERTY EXPOSURES (one topic, one part at a time)
                              [Premises] [Insured values] [Construction and protection] [Hazard and crime grades]
                              ┌──────────────────────────────────────────────────┐
                              │ the chosen part's boxes                          │
                              └──────────────────────────────────────────────────┘
```

- **Named insureds.** The insured is the first named insured, and is read with the others: its card first, then the other organisations under it, then the insured's other submissions. There is no topic "Insured". Where a list of named insureds was supplied, the first card also says how the list names the first named insured ("Named on the list as"), with its source and the AI mark while unconfirmed, beside the insured's legal name: the screen shows both and decides nothing between them. Another row a list marks as first named stays in the table and cannot be removed there.
- **Property exposures.** One name in the list. Its four parts are tabs, in the order above; the part chosen is the selected surface at 600, and a part with nothing for this submission is greyed, as a topic is. A part is fetched when it is first chosen and keeps what a person typed in it. The address names the part (`?topic=insured_values`), as it named the topic before, so every earlier link opens where it did; the topic's own name in the address opens its first part with something in it.
- **Casualty exposures** is the topic that was "Exposure": general liability, commercial auto, workers compensation and the excess tower. Its first card is "Exposure summary", one row per line, and keeps one row for property that opens Insured values. The property card (the largest premises, the value a square foot, the earlier years, and adding an earlier year) is under Insured values, titled "Largest premises and earlier years". The catastrophe and crime card is gone: the cards under Hazard and crime grades already give the highest grade, the spread and the insured value at each grade for every subject.
- **Drivers per power unit** is out of line, in the mark for a figure out of line, when there are more drivers than power units. The API says so; the screen works out nothing.
- **Vehicles by identification number.** What needs a look is listed first and its row takes the refer tint, with the reason in words under it: "Extra heavy truck", "Heavy truck", "High-value make or model". Then the rows with a flagged value, then the rest; removed rows last. A line above the table counts the vehicles to look at.
- **A premises' address** in the Premises table is a link, with the outside-link icon, that opens a satellite view of the address on Google Maps in a new browser tab.
- **County lines only where counties are told apart.** A map that shades states draws states alone.
- **Where the premises are.** Each state carries its postal code; only counties containing a mapped premises are shaded and outlined; "Zoom in", "Zoom out" and "Whole country" sit above the map.
- **The portfolio's map.** [By state | By county]. By state: each state is shaded by its figure in five steps of the sequential colours, the figure written on it (the postal code alone where the map is narrow), with the range of each step under the map and each state's share of the total in its hover text. By county: each county that holds a figure is shaded the same way, by the county its premises' addresses name; the states carry their postal codes, a county's figure is in its hover text, and the map can be zoomed. A county the outlines do not hold is counted under the map, never placed by guess. No dot; no signal colour.
- **Where the portfolio places an exposure row.** In its own state; else its premises' state; else the state of the insured's address, with a sentence under the map: "N rows name no state of their own and are placed by the insured's address." So a general liability or workers compensation measure has its map.

### The owner's changes of 7 December 2026

Plan section 14, points 66 to 68. Where a drawing elsewhere in this file shows the list in another order, Vehicles as a topic of its own, the file's header without the requested lines, the Triage topic's tier table with each line's name in full, the menu without the key to the colours, or Preferred's earlier fill, this section governs.

```
SUB-2026-00042 · Assigned to H. Varga · 3 days in this stage
Larchmere Hotels LLC   Triaged   GL  XS  Prop   Renewal                                       each line in its tier's colour, as in the queue
General liability, Excess, Property · Effective 01 Jan 2027 · 12 Harbor St, Savannah GA · Aldergate, A. Mbeki
```

```
┌ Topics ─────────────────┐
│ Overview                │   CASUALTY EXPOSURES (one topic, one part at a time)
│ Named insureds          │   [Exposure by line] [Vehicles]
│ Coverages               │   ┌──────────────────────────────────────────────────┐
│ Triage                  │   │ the chosen part's boxes                          │
│ Casualty exposures      │   └──────────────────────────────────────────────────┘
│ Property exposures      │
│ Loss runs               │
│ Findings                │
│ Workplace safety        │
│ Drafts for the broker   │
│ AI check                │
│ Endorsements, hand-off  │
│ Outcomes                │
│ Files                   │
│ Activity                │
│ Clearance               │
│ Renewal                 │
└─────────────────────────┘
```

- **Clearance and Renewal come last**, after Activity, Clearance first. A file read here has most likely been cleared. Clearance keeps its refer triangle and its reason in the list when it needs a person, and every link to either opens it as before.
- **The requested lines in the header**, right after the stage: each line's short name in its tier's colour, with no fill (point 73), the tier's word on hover and for a screen reader, drawn by the same code as the queue's Lines column ("The three readings", below). Before triage, under a score kept from the earlier structure, and for a line triage dropped, a line is a plain tag of its short name; a line whose tier is unknown is its short name in plain words. Renewal and Simulated follow the lines. The line under the name still names the lines in full, with the effective date, the address and the broker.
- **Vehicles is a part of Casualty exposures.** The topic has two parts, chosen by tabs as Property exposures' are. Exposure by line: the Exposure summary, one card per line and the excess tower. Vehicles: the vehicle groups as the submission states them, then "Commercial auto · vehicles", with the charts and the list of vehicles by identification number. The summary keeps its Vehicles row, whose power units open Vehicles. Vehicles can be chosen when commercial auto is asked for or a vehicle group is held; otherwise it is greyed. Each part keeps the key it had as a topic, so `?topic=liability_classes` and `?topic=vehicles` open where they did; `?topic=casualty_exposures` opens the first part with something in it.
- **The lines in the Triage topic's tier table.** The Line column shows each line as the header does, its short name in its tier's colour, with "Governing state" and the state under it; the Tier column beside it writes the tier's word, in the tier's colour too, and the line's full name is the short name's hover text and the name a screen reader gives. A line whose tier is unknown is its short name in plain words. This is the third place a line's tier is drawn without its word.

```
Line                 Tier            Why                                                                        each line and each tier here
GL                   (Preferred)     Restaurants: general liability                                             in the tier's colour, no fill
Governing state OH                   On general liability, when the industry type is Restaurants: Preferred.
XS                   (Undesirable)   Suggested: decline this line · …
Governing state OH
```

- **The key to a line's colour**, at the foot of the main menu on every page, under the menu and outside it, for whoever reads submissions. The caption says what the colour means; each entry is a small square of the tier's colour with the tier's word beside it in the text ink, never on the fill, in the guide's order. Down the side on a wide screen; on a phone, where the menu is a row, the entries wrap as a row under it.

```
Work queue
Brief
Intake
Clearance  ▲ 8

Color represents appetite tier
■ Preferred
■ Considered
■ Undesirable
■ N/A
```

- **Preferred is `#68A68A`**, the owner's green, in place of `#67909B`. The word on it, in the first text ink, reads at 6.17:1. It is not the pass signal's green: greyer than the pass ink, a fill with a word rather than a chip with a check.

### The owner's changes of 8 December 2026

Plan section 14, points 72 and 73. Where a drawing elsewhere in this file shows the Score card's reasons in words alone, this section governs. A pair of square brackets is the submission's tier, its word on its fill; a pair of braces is a line and its tier, the line's short name and the tier's word in the tier's colour with no fill (point 73, below).

```
┌ Score ─────────────────────────────────────────────────────────────────────────┐
│ 35   Preliminary   [Considered]                                  [up] [down]  │
│ Likelihood to bind average                                                     │
│ Appetite tier                                                                  │
│  − {GL Undesirable}, suggested: decline this line (Hospitality                 │   the rule's name as written
│    (Non-Hotel/Restaurant): general liability)                                  │
│  · Tier [Considered]: the average of {GL Undesirable}, {CA Preferred},         │
│    {WC Preferred}, each line weighing the same (no line has an expiring        │
│    premium).                                                                   │
│ Score                                                                          │
│  − Red flag: Three or more general liability claims in five years              │   the passage's statement
│    (playbook passage Synthetic Playbook!D5), from a rule on the record         │   as written
│ Likelihood to bind                                                             │
│  − Likelihood to bind average: Lodestar Row Insurance Brokers bound 6 …        │
└────────────────────────────────────────────────────────────────────────────────┘
```

- **A line and its tier, as one mark.** In the overview's Score card, under "Appetite tier", the words of a reason that name a line and its tier are drawn as one mark, the line's short name and the tier's word in the tier's colour with no fill (point 73; it was the tier's chip with the short name inside it): "General liability: Undesirable" in a line's suggested decline, and each "general liability Undesirable" in the tier's sentence. The submission's tier at the head of that sentence ("Tier Considered"), and "N/A" when every line is N/A, is the tier's mark alone, its word on its fill. The mark's hover text, and the name a screen reader gives, are the words it stands for, so the line's full name is one hover away. The whole reason still leads to its evidence on the Triage topic. A mark never breaks across lines, and a line of text with one in it keeps the card's 20px rhythm.
- **Where, from the API.** The API says where each mark stands in a reason (`marks`); the screen never looks for a tier's word. A reason whose marks cannot all be drawn, and a reason of a score worked out before, is its plain sentence.
- **Left as written.** No sentence changes its words. The rule's name in brackets is the appetite guide's own, and the playbook passage's statement ("Three or more general liability claims in five years") is the playbook's; both keep their words. A tier stated as "Unknown", a decline suggested for the submission itself, the flags, what could not be evaluated, the components and the likelihood to bind carry no mark.
- **Only here.** The work queue's hover on a score, a score kept from the earlier structure, and every other place a reason is read keep the plain sentence, and a summary's sentence keeps a tier's word as a word ("Key figures", below). Another place is the owner's to name.

### A line's tier in its colour, the submission's on its fill (the owner, 8 December 2026)

Plan section 14, point 73. Where a drawing or a sentence elsewhere in this file shows a line's tier on its colour, as a chip, this section governs. Here a pair of square brackets is the submission's tier, its word on its fill, and a line's short name or a line's tier written bare stands in the tier's colour with no fill.

```
 Score              Tier            Likelihood to bind   Insured            Lines
 50  Preliminary   [Considered]    Not enough history   Ironvale Buil…     GL  XS  Prop        each in its tier's colour

Larchmere Hotels LLC   Triaged   GL  XS  Prop   Renewal

Line                 Tier            Why
GL                   Preferred       Restaurants: general liability
```

- **The submission's tier keeps its fill**, the tier's word in the first text ink on the tier's colour, as before: the Score card's figure row and the head of the tier's sentence among its reasons, the Triage topic's box, the work queue's Tier column and its card on a phone, and the replays of the CUO view.
- **A line's tier is text in the tier's colour**, with no fill, no edge and no padding: its short name in the queue's Lines column, the file's header, the Line column of the Triage topic's tier table and the heading of a line's table in Loss runs; the tier's word in the Tier column of that table; the short name and the word in the Score card's reasons and, after "By line", the Triage topic's box; and the tier an appetite rule gives wherever rules are listed. The colours are the owner's four, the same values as the fills, in both themes. The word is at 600 and a short name before it at 500, as on the chip; short names in a row stand about 10px apart, and a row of plain tags keeps the tags' 4px.
- **Below 4.5:1 on the light theme, by the owner's choice.** As text on the panel the four read at 2.83:1 (Preferred), 2.19:1 (Considered), 3.35:1 (Undesirable) and 1.74:1 (N/A) in the light theme, and at 6.05:1, 7.84:1, 5.11:1 and 9.84:1 in the dark. On the ground, where the file's header draws the requested lines, the light theme's figures are lower: 2.62:1, 2.02:1, 3.10:1 and 1.61:1. The owner was shown the panel's figures and darker inks as an alternative, and kept the four colours: an exception for these words alone.
- **Unchanged:** the word on hover and for a screen reader where it is not written, the key at the foot of the main menu, a tier of the earlier structure (its chip with its word) and an unknown tier (plain grey words).

### The owner's changes of 9 December 2026

Plan section 14, point 74; depth contract section 22. A suggestion goes as written, with the screenshots pasted, to one inbox by email, and no model reads it. Where a sentence elsewhere in this file speaks of a model restating a suggestion, of confirming its wording or of "Awaiting confirmation", this section governs. The words below are proposed, and the owner's to change; the code and its tests take them from here. `{…}` is a value code fills in.

```
┌ Suggest something about the workbench ─────────────────────────────────── × ┐
│ Say it in your own words. It is emailed as you wrote it to the workbench's  │   on a copy with mail set up
│ suggestion inbox and listed for the people who read suggestions. Nobody     │
│ rewrites it. Screenshots go in the email and are not kept in the workbench. │
│ The email carries the name you are signed in as here. Add your own name if  │
│ you want an answer.                                                         │
│ ┌─────────────────────────────────────────────────────────────────────────┐ │
│ │ the person's words, as typed                                            │ │   focus here when the panel opens;
│ └─────────────────────────────────────────────────────────────────────────┘ │   at most 4,000 characters
│ Paste or drop screenshots here: at most 4, PNG or JPEG, 10 MB together.     │   always shown
│ [▣ 1 ×] [▣ 2 ×]                                                             │   "Screenshot 1 of 2", "Remove screenshot 1"
│                                                                    [Send]   │   named "Send suggestion"
│ (✓ Emailed. Thank you.)                                                     │
│                                                                             │
│ Your suggestions                                                            │
│  9 Dec 2026   Emailed                                           [Withdraw]  │
│  8 Dec 2026   No email on record                                [Withdraw]  │
└─────────────────────────────────────────────────────────────────────────────┘
```

- **Before sending, where it goes.** The panel reads whether this copy has mail set up when it opens (`GET /api/health`, `suggestion_mail`). With mail set up: "Say it in your own words. It is emailed as you wrote it to the workbench's suggestion inbox and listed for the people who read suggestions. Nobody rewrites it. Screenshots go in the email and are not kept in the workbench." Under it: "The email carries the name you are signed in as here. Add your own name if you want an answer." With no mail set up: "Say it in your own words. This copy of the workbench has no mail set up, so nothing is emailed: your words are listed for the people who read suggestions, and screenshots are not kept." Until the panel knows which, neither sentence; if it cannot find out: "Could not tell whether suggestions are emailed on this copy."
- **Screenshots.** Always under the box: "Paste or drop screenshots here: at most 4, PNG or JPEG, 10 MB together." A paste or a drop anywhere in the open panel adds a picture, wherever the focus is inside it; copied text and copied cells paste as text into the box, and a drop never takes the browser away from the page. Each screenshot is a numbered thumbnail with the edge from the tokens, labelled "Screenshot {n} of {count}", with a ghost icon button named "Remove screenshot {n}"; after a removal the focus goes to the next remove button, or to the box. Adding and removing are announced: "Screenshot added. {count} attached." and "Screenshot removed. {count} attached." Refused at paste, in a failed notice, with those already attached kept: "At most 4 screenshots", "Screenshots can be 10 MB together at most", "Only PNG and JPEG screenshots can be sent". With screenshots and no words: "Add a few words: a screenshot is not sent without them", and Send cannot be used.
- **Send.** The word on the button is "Send", and its name for a screen reader "Send suggestion", so it is told apart from the two other buttons that read "Send". While it sends: "Sending", with the progress dots. Every button in the panel is ghost: the panel sits over every screen, and the screen keeps its own primary button.
- **What happened.** Emailed: "Emailed. Thank you." with the done mark, announced; the box and the thumbnails clear. No mail set up: "Listed. Not emailed: this copy has no mail set up." in plain words, with no signal, announced; the box clears. Failed: a failed notice, "Listed, but the email was not sent: {reason}. The screenshots were not kept. Press Send to try again." The words and the thumbnails stay; pressing Send again sends a second suggestion. A refusal from the API is a failed notice in its words, and the draft stays. Closing the panel clears it, as before.
- **Why an email was not sent.** `{reason}` is one fixed sentence, chosen by code and never the mail server's own words: "the mail server refused the sign-in", "the mail server's daily limit is reached", "the message is too large for the mail server", "the mail server refused the inbox's address", "the mail server could not be reached", "the mail server did not answer in time, so it may or may not have gone", "the mail server ended the conversation", "the mail server refused it", "something went wrong while sending".
- **Your suggestions**, in the panel: each of the person's own, newest first, with its date and what happened to it: "Emailed", "Not emailed: {reason}", "Not emailed: no mail set up", "No email on record" (kept before this change, or its sending stopped half way: never read as "not sent"), "Never confirmed" (a draft left before this change), "Withdrawn". "Withdraw" stands on each of the person's own that is not withdrawn, with under it: "Takes it off the list the readers see. An email already sent stays sent." "Awaiting confirmation" and the step that asked for it are gone.

The Suggestions page, for whoever reads suggestions:

```
Suggestions
What people suggested about the workbench, as they wrote it, and whether it was emailed. A suggestion a model restated
before 9 December 2026 keeps that wording, marked as written by AI. Nothing changes by itself.

When          Who                  Suggestion                              Email                               Screen
9 Dec 14:02   Priya · Underwriter  The loss runs topic should open on …    Emailed                             /queue
8 Dec 09:15   Hal · Manager        (Written by AI) The queue's …           (✖ Not emailed: the mail server     /portfolio     the row takes
                                   In their words: why can't I …             refused the sign-in)                             the failed tint
```

- **Columns:** When, Who, Suggestion, Email, Screen, in the shared table. The Subject column and its filter are gone; an address that still names a subject shows every row.
- **Email** says what "Your suggestions" says. A row whose email failed carries the failed mark with its reason, and the failed row tint; the other states are plain words.
- **A row a model restated before this change** shows that wording inside "Written by AI", with "In their words: {said}" beside it. A row with no model shows the person's words alone. With nothing to list: "No suggestions yet."

The email, plain text. Its subject: "Workbench suggestion: {name} ({role name}) on {screen path}". The sender's name: "Underwriting workbench". Its body is the person's words first, exactly as typed, then a line holding only two hyphens and a space, then the lines the workbench adds:

```
{the person's words, exactly as typed}
-- 
Sent from the underwriting workbench. Everything above the line is the person's own words.
Signed in as: {name}, {role name}
Screen: {screen path}
Workbench: {this copy's name}            left out when no name is set
Time: {YYYY-MM-DD HH:MM} UTC
Screenshots: {n} attached                or "Screenshots: none"
Replies to this address are not read.
```

The screenshots are attached as `screenshot-1.png`, `screenshot-2.jpg` and so on, numbered in the order they were pasted; the name a file had is not sent.

### Named insureds topic (depth contract)

Since 2 December 2026 the first named insured has its own card above this one, the card below it is titled "Other named insureds", and the first named insured is not a row of it ("The owner's changes of 2 December 2026", above).

```
Named insureds     6 organisations under Larchmere Hotels LLC        from: schedule of named insureds p1 · the broker's email
 Larchmere Hotels LLC                 first named insured
 ├ Larchmere Savannah LLC             subsidiary        hotel operations, GA         ▸ source
 ├ Larchmere Catering Inc.            subsidiary        food and liquor service      ▸ source
 └ Harbor St Holdings LLC             affiliate         owns the premises            ▸ source
 [Add an organisation]
```

Every organisation the submission asks to cover, under the first named insured, each with how it is related and where that was read (a document, or the broker's email). A person adds, corrects or removes one. With no list supplied the topic says "not supplied", and the missing-document check asks for it.

### Exposure topic (depth contract), since 2 December 2026 "Casualty exposures"

Since 2 December 2026 the Property row opens Insured values, where the property card now is, and the Catastrophe and Crime rows are not drawn here: Hazard and crime grades holds them ("The owner's changes of 2 December 2026", above).

Since 7 December 2026 the topic has two parts, Exposure by line and Vehicles; the vehicles' card is under Vehicles, and the summary's Vehicles row opens it ("The owner's changes of 7 December 2026", above).

```
Exposure                                                                              which measures, per line: set by the research (plan Step 5)
 General liability      Sales 4.6M  ▸     Payroll 1.2M ▸     Area 212,000 sq ft ▸      by class ▂▅▇▃      by year ▂▃▅▇   2 years unknown
 Workers compensation   Payroll 1.2M ▸    Employees 84 ▸                               by class ▂▇▃       by state ▇▂
 Commercial auto        Vehicles 23 ▸                                                  by type ▇▅▂        by radius ▅▇▂
 Excess                 Underlying limits ▸
 Property               48.2M · 4 premises ▸                                           [All premises | one premises ▾]   by premises ▂▅▇▃   map

 Catastrophe            Flood  High at 2 premises · 21.4M of 48.2M      Hail  Low      Tornado  Moderate   …      Synthetic · fetched 12 Nov
 Crime                  Burglary  Moderate    Theft  Low    Vandalism  Low    violent crime grades …              Synthetic
```

- One row per requested line, each measure with its source; a chart by class, state, type or year where the measure has parts. Property is shown for all premises together or for one.
- The catastrophe and crime rows read the grades of the Hazard and crime grades topic and add the insured value at each grade. Grades for violent crime are new subjects (depth contract).
- A measure not supplied is "unknown" and counted, as everywhere.
- On a renewal, the Renewal topic compares each measure with the earlier term.

### Loss runs: developed and trended (depth contract)

```
Loss runs      [Developed and trended | As reported: undeveloped, untrended]
Losses developed and trended                5 policy years before 01 Jan 2027 · factor table 2 (Synthetic) · the factors

GL     [against sales ▾]
 Year     Exposure   Open claims  Reported claims  Paid as reported  Reserved as reported  Developed and trended loss  Loss evaluation date
 2026     $812,000   1            2                $30,000           $18,000               $71,300                     Sep 30, 2026
 2025     periods differ  0       1                $12,000           $0                    $14,100                     Sep 30, 2026
 2024     unknown    0            0                $0                $0                    unknown · no development factor   Sep 30, 2026
 2023     no loss run · 1 claim listed
 2022     no loss run
 5 years  -          unknown      unknown          unknown           unknown               unknown                     -
                                   4 claims listed

XS     no exposure of its own
 Year     Exposure   Open claims  …
```

Each line's table is headed by the line as the file's header shows it (the owner, 7 December 2026; point 71): its short name in its tier's colour with no fill (point 73), drawn `GL` here, with its full name and the tier's word on hover and for a screen reader, or a plain tag of its short name before triage gives it a tier. The developed and trended view is the topic's default (the owner, 7 December 2026; plan section 14, point 70): the address names `view=reported` for the other, and an address that names no view opens this one. Both views set out one table per line, a row per policy year, newest first, then the five-year total; the view as reported has the same columns with "Paid", "Reserved" and "Incurred". The developed and trended loss is the year's incurred times the development factor for the line, loaded by the pricing actuary and by nobody else, for the year's age at its loss evaluation date, times the loss trend to the effective date; its hover names the factors and the losses per unit of the line's exposure. In a year that several loss runs share (the owner, 27 December 2026; point 78), each claim is developed and trended from its own loss run. The cell shows each loss evaluation date, newest first, the hover names each loss run with its own factors, and no figure per unit is given. Paid and reserved stay as reported. The exposure is the year's where its period agrees with the loss run's within 31 days, trended for a money measure in the developed view and as given in the other; a line with more than one measure chooses which. The view names the factor table it used. It never produces a premium. A year without a loss run says "no loss run"; a figure, or a total, that takes in one or a claim without an amount says "unknown", and a total's claim counts that take in such a year say "unknown" over the number of claims listed; neither is counted as zero. In the view as reported the total row gives the five years' exposure of the measure chosen, as given, unknown unless every year's is known, with how many years are known beneath it, and the newest year's loss evaluation date, unknown if that year has none (the owner, 8 December 2026); in the developed view it gives neither, and excess has no exposure of its own in either.

### The three readings (depth contract 20; the owner, 26 November 2026)

This replaces what sections 2, 3, 4, 8 and 10 draw of the tier, the score and the likelihood to bind. Their drawings stand for everything else.

```
Work queue
 Score              Tier          Likelihood to bind   Insured            Lines
 65                 Preferred     Above average        Larchmere Hot…     GL  Prop             each in its tier's colour
 50  Preliminary   Considered    Not enough history   Ironvale Buil…     GL  XS  Prop
 Decline suggested  Undesirable   Average              Yarrowdale Co…     XS
```

- **The queue.** Three columns: the score, the submission's tier and the likelihood to bind. Each line of business is its short name alone (GL, CA, WC, XS, Prop) in its tier's colour (Preferred `#68A68A`, `#67909B` until 7 December 2026, Considered `#E9A04D`, Undesirable `#D37061`, N/A `#CFC2B7`), with no fill since 8 December 2026, when it was the name in the first text ink on the colour (point 73). The tier's word is not written in the Lines column (the owner, 26 November 2026); it is given on hover and to a screen reader, and the Tier column beside it still says the submission's tier in words. The submission file's header draws the lines the same way, after the stage, and so does the Line column of the Triage topic's tier table; a key at the foot of the main menu says what each colour means ("The owner's changes of 7 December 2026", above). Scored submissions are ordered by tier (Preferred, Considered, N/A, Undesirable, unknown), then score, then reference. A file without a complete, current AI check says "Preliminary" beside its 50. Hovering or focusing "decline suggested" lists the rule behind every line.
- **The Score card and the Triage topic** show the three readings apart. *Appetite tier*: the submission's tier as the average of its lines', and for each line its tier, the rules behind it with their passages, its value, its weight, and its expiring premium with its source and "estimated" where a person ticked it; the lines left out (N/A, unknown, dropped) are listed with why; it says whether the average was weighted and, when not, why. *Score*: 50, then each playbook passage counted, red or green, with its points, its rules and spotted flags and whether a person confirmed each; then the components with their weights, and what counted as 50 and why. *Likelihood to bind*: the level, with the broker's record behind it. No profitability tier is shown.
- **Giving the expiring premium.** On a line of the Triage topic and in the value review: an amount, and a tick "estimated". Offered to the assigned underwriter and to a person who may assign.
- **A score kept from before** shows its number and its earlier tier word, and says it was worked out under the earlier structure, where the worst line set the tier.
- **"How the score is worked out"** (the configuration owner's view): the components, each with a tick and a weight, the flag score always ticked, the likelihood to bind and profitability drawn "Not available yet"; the value of each tier; the points of a green and of a red flag; and the hit ratio's two numbers. The rule form offers Preferred, Considered, N/A, Undesirable and Note for an appetite rule, and Red flag, Green flag and Note for a playbook rule; an appetite rule takes no points. A "look for" passage takes its colour from the configuration owner. The Profitability page is out of the menu.
- **The portfolio and operations** count by the four tiers and unknown; "Share Attractive" is "Share Preferred".
- **The agent's panel** lists what an agent found under "Additional findings outside the playbook": they move nothing and are left to the underwriter.

### Flags from the playbook (depth contract)

The Score card and the Triage topic gain the flags that come from the playbook: the experienced underwriter's knowledge of what to look for in an industry, a document separate from the appetite guide. A flag a model spotted in the documents (an infestation notice, say) is shown inside "Written by AI" with the page and words it rests on, and says whether a person has confirmed it. A flag from a crime grade names the grade and the premises.

### Premises: add, correct, remove (depth contract)

```
Premises   …   [Add a premises]
 ▸ 12 Harbor St, Savannah GA      18.4M   …   3 buildings      [Edit] [Remove…]       a removal asks for a reason and is logged
```

### Portfolio

- On Targets replace Effective date with Target year. Preserve the chosen period for other views. Show the calendar year of effective dates, the company totals, annual targets and expected company progress. With filters, add the selected contribution alongside the company counts. A company count opens the whole company's matching submissions. A contribution opens only the selected subset.
- Over time uses the shared Underwriter selector. Returning from a count restores the grouping and filters, including the quarter or person selected.
- Brokers starts with Broker, Submissions, Quoted, Bound, Quote rate, Bind rate for the selected period and Hit ratio for the last 24 months. Keep the counts behind each rate in reach. Choose Indications for the other measures and expand “How these rates work” for definitions.
- Exposures, the insured's figures: a total that applies to some submissions and has no amount from any of them says “unknown” in the headline, the table and the chart, never $0 or 0.

```
[Effective: last month ▾]     last month · last quarter · this year · last year · last 365 days and later · any · between…
[Overview] [Exposures] [Targets] [Team] [Producers] [Over time]

Targets      as of 18 Nov: 88% of the year gone
             Line / industry type / state:   actual ▇▇▇▇▇░░ target for the year · ▏expected by today      in counts

Over time    [By month | By quarter]
             Quote rate  ▂▃▅▅▆      Bind rate  ▃▃▂▄▅      Share Attractive  ▅▅▆▆▇      Submissions  ▂▅▇▅▃
             by effective date; each point opens its submissions in the queue

Producers    [Brokers] [Offices] [Producers]                                                             depth contract (the office)
Exposures    by state: a map beside the bars
```

- "Expected by today" is the year's target times the share of the year gone, counted in days.
- "Over time" is read by the roles that read the portfolio today (the underwriting manager and above, and the pricing actuary); choosing an underwriter shows that person's series.
- A broker's office is a record of its own (depth contract): the queue, the file header and the hit ratio name it.
- Viewing the book as an earlier version of the rules and settings would have scored it waits for test runs against past submissions (plan Step 5).
- Loss ratio waits for a connection to the company's system of record for premium and losses, after the depth pass.

### Operations (`m5g-portfolio`; the owner, 22 November 2026)

```
Operations   [Effective date ▾] [Underwriter ▾] [Line of business ▾] [More filters]
             Nothing on this page changes a rule, a weight or a score.
From received        To extracted · cleared · triaged · in review · completed · quoted · closed
                     median (middle half) ▕━━┿━━▏   on n · unknown m          Waited on the broker: k, median d days
                     Quoted · Bound · quote rate · bind rate · Indicated · indicated to quoted · indicated to bound
Step by step         Received → extracted → … → closed, each with its median and what it rests on
[By line ▾] [Days to quoted ▾]   by line, industry type, tier, broker, office, underwriter, month of the effective date
```

- Days are calendar days, weekends as they fall; time waiting on the broker is taken out and shown apart.
- A time not recorded is "unknown" and counted beside the figure; the seeded history has only received, quoted and the ending.
- Every count opens its submissions in the queue. The view by underwriter is open to the roles that read the portfolio by underwriter. There is no "by team": the workbench holds no team record (the owner, 22 November 2026).

### Drafts to copy

```
Draft for the broker     Template [Missing loss runs ▾]      missing loss runs · missing list of named insureds
 ┌──────────────────────────────────────────────────────────────┐
 │ … the text, written from what the file is missing …           │     [Copy]
 └──────────────────────────────────────────────────────────────┘
 ( Add attachments )                                                    drawn in the disabled shade: "Not available yet"
```

"Indication" is one of the templates (the owner, 19 November 2026; depth contract DP2): the underwriter types the indicated figure, copies the text into their own mail, and records the outcome "indicated" with its date. The workbench calculates no figure and sends nothing. The attachment switch cannot be used and says so. The panel's working actions are copy and, for an indication, record.

### Suggestions (depth contract)

A person on any screen can write a suggestion for the workbench in their own words, paste screenshots, and press Send once. Since 9 December 2026 no model restates or sorts a suggestion and the person confirms nothing: the words are kept as typed and emailed, with the screenshots, to the one inbox held as a setting (plan section 14, point 74). "The owner's changes of 9 December 2026", above, has the panel, the list and their words. Suggestions are listed for people to read beside Feedback, each saying what happened to its email. Nothing acts on one.

### The Brief page: where the files stand, and follow-ups (depth contract 15)

Approved by the owner on 22 November 2026 (depth contract section 15). Lane `m5j-brief`. The page has one section today, the list of what is new; it gains two, and a third for a person who assigns.

```
Brief      Monday 23 November 2026   [earlier ▾]                          written 06:00

New since Friday                                                                      3
  SUB-2026-00412 · Harbor Freight Lines      Triaged
  SUB-2026-00398 · Northgate Bakery          The broker replied
  A follow-up to Dana Reyes at Calloway Risk is ready to copy: 3 files, 7 things asked     [Read and copy]

Where your files stand                                        as of 06:00 · 14 open files
  Needs you                                                                           5
   ▲ SUB-2026-00377 · Pine Hollow Camps      In review, 9 working days · no wait recorded
                                             nothing has moved for 6 working days · effective in 31 days
   ▲ SUB-2026-00351 · Alder Street Lofts     Triaged, 3 working days · waiting on the underwriting manager
                                             for an answer on the roof, due 2 days ago · effective in 12 days
   ▲ SUB-2026-00340 · Kestrel Haulage        In review, 16 working days · waiting on the broker for loss runs, 22 days
                                             two follow-ups copied, no reply: call the broker or close the file
  Waiting on others                                                                   6
     SUB-2026-00366 · Marlow Print Works     In review, 4 working days · waiting on the broker for loss runs, 5 days
                                             2 things asked · first follow-up not yet due · effective in 40 days
  Moving                                                                              3
     SUB-2026-00401 · Tidewater Cold Store   Cleared, 1 working day · effective date unknown
  Open these in the work queue

Where the team's files stand                                  (only for a person who assigns)
  Underwriter    Open  Needs them  On the broker  Nothing moved  Past a date  Effective soon  To copy  Unanswered
  R. Okafor        14           5              6              1            1               2        1           1
  M. Lindqvist      9           1              5              0            0               0        0           0
  Triaged and assigned to nobody   4    SUB-2026-00415 · SUB-2026-00416 · and 2 more
```

- **Words.** "New since (the day of the last brief)", "Where your files stand", "Needs you", "Waiting on others", "Moving", "Where the team's files stand". A manager's title in a row is the role's own name from the API, never written into the screen.
- **A row** is one or two lines of plain words: the reference as a link to the file, the insured, then the stage and its working days, the wait, the follow-up step and the effective date. A value not held is "unknown".
- **Red flags to confirm.** A current, undecided red playbook flag verified in a document on a triaged file or one in review adds the file to "Needs you" and to the manager's "Needs them" count. A file counts once however many reasons it has. The brief shows what the same rule as the queue found at the time it was written.
- **Marks.** Only a row under "Needs you" carries a mark: the waiting mark with its words, one for each reason. No row is tinted, as in the work queue. The count beside "Needs you" is a `WaitingCount`; the other counts are plain.
- **A follow-up** opens in place: the whole text, the files it covers, and Copy. Nothing is sent and no send button is drawn; a line under the text says the person copies it into their own mail. After copying, the row says "copied (the date)".
- **The team's files** is the shared table component with no paging: numbers right-aligned and tabular, each row opening the work queue narrowed to that underwriter.
- **An earlier day** shows what stood that day; a brief written before this was built says "not written that day" under the two new headings.
- **Switched off** (depth contract 18): where the two sections would be, one line of plain words, "File status and follow-ups are switched off for (the organisation)", and for a person who may change it, "Switch it on in the top bar". The list of what is new stays. On a file the Drafts panel then shows neither line below.
- **On a file,** the menu and the entry under “Drafts for the broker” show “Follow-up ready to copy” with the same triangle as the queue. The entry also gives the last copy date.

### Requests to the broker and the follow-up

Under “Drafts for the broker”, each open request has an outlined **Mark as received** button. A request a person marked stays out of “Not yet requested”, the next draft and follow-ups. While the file still lacks it, the first rows under “Resolved” say “marked as received Dec 30, 2026 by a person. The file still does not have it.” with **Ask again** and no tick. While Triage takes the value the last sentence ends “it: enter it in Triage.” A paper received by email keeps its tick and date.

Below the list, “What changed” shows ~~open request~~ **marked as received**. The next draft leaves it out. **Ask again** shows ~~marked as received~~ **open request**, still asked Dec 17, 2026. Activity records “Marked as received” and “Asked for again”.

The note about the loss run without lines stays under Files and on the review page with “Marked as received Dec 31, 2026 by a person. The file still does not have them.” It stands below the notes that count, in plain words with no mark and no tint. It leaves every count, “Files: 1 thing to check” included, until the request is opened again. A later loss run without lines counts in its own right, and the request stands under “Not yet requested” again. Once it has been asked again, the older request stays under “Resolved” with its date, and only the newer one can be marked and opened again.

The entry says “To Rosalind Lindqvist at Greywether Risk Partners, covering 3 files” with **Read and copy**. Omit “covering” for one file. The entry goes after copying and when nothing on this file is due. The last copy date stays. When the contact was written to recently, the entry gives the next day instead, for example “The next follow-up to Rosalind Lindqvist at Greywether Risk Partners can go out on Jan 15. There are 7 days between two follow-ups to one contact. If it cannot wait, write one yourself below.” Leave out the last sentence for a person who has no form to write a draft.

**Read and copy** shows only what is due now, here and in the brief. When the text changes before **Copy**, the new text appears with “This follow-up has changed since it was written. It has been written again: read it and copy it again.” When there is nothing left to ask, “No longer ready to copy.” replaces the text. When the follow-up was copied in another window with other words, the copy is refused too: the brief shows that text with the same sentence and **Copy**, the file says “No longer ready to copy.” and when it was copied.

### Hazard and crime grades from public sources (depth contract 16)

Approved by the owner on 22 and 23 November 2026 (plan section 14, point 31). Lane `m5k-hazards`. The topic of section 6 says where its grades came from. With the stand-in it looks as it does today. With the public sources:

```
Hazard and crime grades      Public sources: FEMA National Risk Index, by census tract · fetched 23 Nov 09:20   [Refresh]
 Flood  High  ▂▂▇▅      Hail  Low      Lightning  Low      Tornado  Moderate      Storm surge  Very low: does not apply here
 Earthquake  Very low    Wildfire  unknown
 Burglary, theft, vandalism, robbery, assault   unknown (no public source)

 ▸ Premises 1   matched to 2 PARK AVE, NEW YORK, NY, 10016
     Flood zone X, not a special flood hazard area · Ground elevation 58 ft · Seismic design values SDS 0.29, SD1 0.06
 ▸ Premises 2   not graded: address not found
```

- **Where it came from** stands where "Synthetic" stood: the sources, "by census tract", and the time. A grade from the Index describes the tract a premises lies in, not the building.
- **Each premises** shows the address that was matched, so a person sees what was graded. A premises that was not found says why and has no grade.
- **Unknown is said and counted**, as everywhere: a hazard the Index does not rate, and every crime grade. "Does not apply here" is the Index's own statement and reads as very low.
- **The flood zone, the elevation and the seismic values** sit under their premises as findings, with their source. No rule reads them. A person may hide one with a reason (Hide, then Show again); the playbook reading leaves a hidden one out and reads only the last answer's.
- **On a boundary** the premises says so ("On a census tract boundary (tracts … and …): each hazard's higher rating is read"), and a flood finding names the zones that meet there.
- **While a fetch runs** the topic shows `Working`. If a service did not answer, the topic shows the last answer that returned and a `Notice kind="failed"` naming the service and the time of the try.

### The underwriter agent (depth contract 17)

Approved by the owner on 22 and 23 November 2026 (plan section 14, points 23 to 33; depth contract section 17). Lane `m5l-agent`, after the contract step.

```
AI check                                                      [Run the AI check (paid)]     m5l-agent
 Casualty agent · run 23 Nov 10:42 by H. Osei · finished in 6 min · cost $1.85 of a $3.00 cap
 skill files version 2 · instructions 1 · claude-opus-5-5

  1  Where the submission stands          (done)
  2  Investigate and reconcile            (done)     7 findings · 3 from the web · 1 source not found
  3  Fill gaps from outside data          Not available yet
  4  Flags against the playbook           (done)
  5  Recommend the next step              Not available yet
  6  Schedule modification criteria       ( switch, drawn disabled )   Not available yet

 Findings                                                               [Kind ▾] [Line ▾]
  ▸ Values that disagree      Vehicles: the application says 14 (page 2); the vehicle schedule lists 19 (page 1)
       ┌ Written by AI ────────────────────────────────────────────────────────────────┐
       │ The schedule lists five more units than the application states.                │   [thumbs] [Hide]
       └────────────────────────────────────────────────────────────────────────────────┘
  ▸ Against the web           The business's own site lists a location at … ; the schedule of premises does not
  ▸ Changed since last term   Payroll: 4.2M last term, 6.9M now
  ▸ Premium, as the submission reports it     Underlying auto policy: 48,000 on the application (page 3); 52,500 on the declarations page (page 1)
  Source not found (1)        kept, and counts for nothing
```

- **The topic** is in the submission file's list as "AI check". Before the review it says when it can run.
- **A run** shows who started it, how long it took, what it cost against its cap, and the versions it ran under. While it works, the step it is at shows `Working`. A run that failed or reached its limit shows a `Notice kind="failed"` with the reason. A capped run says "Limit reached", and a step that did not finish says "Not completed". Findings already written stay.
- **The three placeholder steps** are listed on every run and say "Not available yet". The switch for schedule modification is drawn in the disabled colours. None does anything or shows a result.
- **A finding** is worded by code from its sides, each side leading to its page, fact or source. The agent's own sentence sits under it inside `WrittenByAI`, with feedback and Hide. A finding whose source was not found is listed apart. A quote of a page whose email a person has since deleted, while the submission stays, is kept and shown struck through with the words "from a deleted email", and leads to no page (depth contract 17, point 17).
- **A premium** on a finding always carries the words "as the submission reports it". No indicated or quoted figure appears here.
- **Where the rest shows.** A web finding is also in the Findings topic with the other outside findings, under "Web", with the page's address and the name it was matched to. A spotted flag is in the Triage topic and the Score card, as any flag from the playbook. The conflicts card is unchanged.
- **A simulated submission** says "Simulated" in the file's header and on its queue row.
- **In the configuration owner's view**, "Skill files" sits beside the playbook: the two agents' skills as a draft to read, the lines that hold a figure listed for the reader, Submit; in Approvals, approve or return. The agent's settings (the cap on a run, the web switch) are on the same page.

### Key figures (depth contract 19)

Approved by the owner on 23 November 2026 (depth contract section 19). Lane `m5m-key-figures`. The figures that matter to triage and to the decision are lifted out of the summary's paragraphs into a card of their own, the numbers left in the summary's sentences are set apart, and the summary says less.

On the overview, after the Score card and before the Summary. It takes the place of the metric row and of the Coverages requested card; the Insured values card keeps its hazards and leaves its total to it, and the Insured card leaves its annual revenue to it.

```
┌ Key figures ───────────────────────────────── 2 unknown · losses as reported: undeveloped, untrended ┐
│ 41 days                36 years             4.6M                                                     │
│ to the effective date  in business          annual revenue, the insured's own                        │
│                                                                                                      │
│ Line                   Asked for            Exposure                         Losses, 5 policy years  │
│ General liability      1M / 2M              4.6M          212,000 sq ft      60,000                  │
│                        occurrence / agg.    sales         area               3 claims, 1 open        │
│ Workers compensation   unknown              at least 1.2M        84          unknown                 │
│                        employers liability  payroll, 1 unknown   employees   2 years with no loss run│
│ Commercial auto        1M                   ▲ 23  Caution ▸                  0                       │
│                        liability limit      power units                      0 claims, 0 open        │
│ Excess                 10M                  1M / 2M                          0                       │
│                        excess limit         underlying limits                0 claims, 0 open        │
│ Property               25,000               48.2M                            unknown                 │
│                        deductible           4 premises, 7 buildings          1 claim, amount unknown │
└──────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Roles.** The figure is `type-metric`, the line under it `type-meta`, the line's name `type-value`. "unknown" is the faint ink in the same role, never a blank and never 0.
- **The first row** is the submission's own three figures; the rows under it are the lines asked for, in the order of the lines.
- **The table** is drawn with the table primitives, numbers tabular, and scrolls inside its card when the window is narrow. It is a fixed grid like the loss grid, not the shared data table: a handful of rows, with nothing to search, sort or page.
- **Out of line** is the only signal on the card, and only where K9 says so. A card with nothing out of line carries no colour at all.
- **A line with nothing held** still has its row, every cell "unknown": the row says what is missing.

The Summary card, with the owner's example as it reads once it says less. The numbers under a row of `▔` are in `type-figure`; everything else is as today.

```
┌ Summary ── Written by AI · <model> · Nov 23, 2:56 PM ──────────────────────── ──────────────── ┐
│ Ironvale Builders Group LLC is an Ohio insured in commercial and institutional building        │
│ construction.  3 sources                                                                       │
│ It requests general liability, excess and property effective 1 January 2027.  4 sources        │
│ Triage gave a score of 52, tier adverse, and the appetite rules found excess Adverse:          │
│                        ▔▔                                                                      │
│ Undesirable and property Attractive: Preferred.  3 sources                                     │
│                                                                                                │
│ [General liability] [Excess] [Property]                                                        │
│ Exposure                                                                                       │
│ Location 1, building 1 is a general merchandise warehouse of masonry non combustible           │
│ construction, built in 1962, 4 stories and 104200 square feet.  5 sources                      │
│                        ▔▔▔▔  ▔             ▔▔▔▔▔▔                                              │
│ It is not sprinklered and is in protection class 3.  2 sources                                 │
│                                                  ▔                                             │
│ Written by the AI check that [name] started.                                                   │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **What went:** the sentence of limits (they are in the card's "Asked for"), and the sentence of the building's three values (their total is the card's insured value).
- **Dates and names stay plain:** "1 January 2027" and "Location 1, building 1" are not numbers to the check.
- **A tier's word stays a word** in a sentence. The tier's mark is on the Score card and beside an out-of-line figure, and a mark in running text would read as a second signal.
- **Nothing else on the card changes:** the sources under each sentence, the lines' tabs and the feedback are as they are.

## What the requirements document asked for that is not on any screen

| Asked for | Where it stands |
|---|---|
| Rating, quote options, forms and quote documents, binding | Out of scope (contract C11) |
| Reply to the broker with templates | Depth pass, as drafts to copy: the workbench never sends to a broker (C14). Named templates (missing loss runs, missing list of named insureds). The switch for attachments, the indication template and the indication-sent mark are drawn as not available yet (section 12) |
| News, legal filings, licences, recalls and similar topics | Depth pass, when sources are licensed; the workplace safety topic sets the pattern |
| Per-premises profile of class-specific attributes | Depth pass |
| Board layout, bulk actions | Bulk assigning built in depth pass; board layout retired on 10 December 2026 (plan section 14, point 75) |
| Several files open at once | Depth pass, as tabs (section 12) |
| Rules that set a status, send an email or refer | Not planned: a person decides (C6) |
| An assistant on every screen | Depth pass; in the first iteration it is in the appetite guide and writes the summary |
