# User manual

**Sign-in has changed since these screenshots.** Choose a role on the first screen or open **More roles**. The Underwriter button opens Priya Venkataraman's queue. The older walkthrough shows Halima Osei's queue.

A walk-through of the workbench for a new user, as eight slide decks: one for each role. Each deck says what that role can do, how to sign in, and then goes step by step through the screens that role is offered, with a screenshot of each.

| Role (as seeded) | Signed in as | Slides | Open in a browser | Published deck |
|---|---|---|---|---|
| Underwriter | Halima Osei | 21 | [underwriter.html](underwriter.html) | <https://claude.ai/artifact/UikZd5ATMhHhRfP5nHG9XG> |
| Underwriting assistant | Dexter Lindgren | 19 | [underwriting_assistant.html](underwriting_assistant.html) | <https://claude.ai/artifact/SH9mtSkBU41Hv6KLvvnj4u> |
| Underwriting manager | Constance Achterberg | 22 | [underwriting_manager.html](underwriting_manager.html) | <https://claude.ai/artifact/XwkW5i9PNZHBM9wgbPSExn> |
| Pricing actuary | Ignatius Bello | 15 | [pricing_actuary.html](pricing_actuary.html) | <https://claude.ai/artifact/4pQsGTXv3sdW1NW6qtkabb> |
| Administrator | Rowan Castellane | 11 | [administrator.html](administrator.html) | <https://claude.ai/artifact/DbmR4sijB3Rk2TdpGQn1CZ> |
| Chief underwriting officer | Margarethe Oyelaran | 22 | [configuration_owner.html](configuration_owner.html) | <https://claude.ai/artifact/YN4Ph7rEVVy71ebSCtCxef> |
| Head of the profit centre | Silas Thorvaldsen | 16 | [configuration_approver.html](configuration_approver.html) | <https://claude.ai/artifact/52NAjqf6yBmfYodPRFR7jx> |
| Technical lead | Wendeline Marchetti | 8 | [technical_lead.html](technical_lead.html) | <https://claude.ai/artifact/FEPSMRsyhr4QxXeHKs67th> |

The folders are named by the role's key (`app/enums.py`, `RoleKey`), since a role's title is data and may change. The decks use the titles the seed gives.

## Two ways to open a deck

- **From this folder.** Open a role's `.html` file in a browser (after cloning the repository; GitHub shows the source, not the page). Every slide is on one page, scaled to the window, and printing the page gives one slide per page, so "Save as PDF" makes a copy to hand out. The pages need nothing but this folder; the typeface comes from Google Fonts when the browser is online and falls back to Arial when it is not.
- **The published decks.** The links in the table open the same slides as presentations on claude.ai, where they can be presented, edited and exported to PowerPoint or PDF. They are private to the owner's account until shared from the deck's Share menu.

## How it was made

On 31 December 2026 the underwriter’s hand-off was photographed again for the warnings it settles, and the queue for the place of a file just given.

On 31 December 2026 the underwriter’s queue and AI check were photographed again for files that come back.

On 30 December 2026 the underwriter’s AI check, queue, Triage and file, the assistant’s file and the manager’s queue and Triage were photographed again for the preliminary score.

On 30 December 2026 the file pictures for the underwriter and underwriting assistant, the underwriter’s review and the manager’s assignment and Triage pictures were taken again.

On 29 December 2026 the underwriter’s queue, file, Triage, values, hand-off, drafts, findings and loss runs, the assistant’s queue, file and values, the manager’s queue and Triage and the pricing actuary’s queue were photographed again for “Next”.

On 29 December 2026 the five file overviews, four Triage views, three values pages, two hand-offs and the underwriter’s Outcomes page were photographed again.

The four pictures of the Triage topic were taken again on 29 December 2026, after it was folded into two parts.

Every step on a role's own slides was performed in the running app on 30 November 2026, signed in as that role's seeded person, against `main` at `819ae9e`. A step that could not be performed was left out of the slide. Nothing was taken from the code, the tests or `docs/screens.md`. A few lines name a button that was seen offered but not pressed; they say "offers", not "press".

The click-through ran on four freshly seeded copies of the stack, each with its own database and document folder, so every screenshot shows synthetic data only. `reports/` holds the record: one report per role, and two for the second pass that closed gaps, each listing what was done slide by slide, what could not be clicked through and why, the model calls made, and what looked wrong in the app.

The shared slides (`shared/`) are the same in every deck that has them. They were corrected from what the reports saw. "What the workbench never does" states ground rules, some of which cannot be clicked; and no open file on the seeded book had a green flag, so what a green flag does is quoted from the app's own "How the score is worked out" text.

### Not clicked through, and so not in the slides

- Uploading a playbook (it starts drafting by the model; the slide covers reading the current playbook).
- The Microsoft sign-in in front of a review link (the local copies have no gate).
- "This one proceeds" at clearance and "Confirmed match" on a sanctions flag.
- The property agent, and a quote marked "source not found".
- An email that needs review at Intake, and Try again.
- A delivery whose status is Attention needed, Rejected or Failed.
- A playbook version going through approval.

## What is in this folder

```
README.md
<role key>.html            the deck as one page, to open in a browser
deck.css                   the look every slide shares
shared/<slide>.html        slides used by several decks: path, readings, words, limits, help, brief, versions
<role key>/deck.json       the deck's title, the order of its slides and its outline
<role key>/slides/<slide>.html   the role's own slides, one file each, exactly as published
<role key>/screens/<slide>.png   the screenshot on that slide
reports/                   the click-through reports
```

A slide file is one `<section>` in the format of the Slides artifact type. In the slide files a picture's address is the published deck's own (`/_blob/<id>`); the picture itself is `screens/<slide>.png` beside it, which is what the `.html` pages show. The screenshots here are 256-colour copies of the uploaded ones, to keep the folder small. A plain reduction can merge a colour that fills few pixels: the orange of “Considered” in the tier legend came out in the red of “Undesirable”. Keep the four `--tier-*` colours of `web/src/index.css` as fixed entries of the palette, and compare their pixels in the saved picture with the full one.

## Changing a deck

Change the slide file, then publish it to the deck's address with the Artifact tool (the published deck is what people present from): the changed `slides/<id>.html` as `project/slides/<id>.html`, a shared slide under the same path, `deck.json` as `project/deck.json` when the order changes, and a new screenshot uploaded to that deck as an asset, with the address it returns put in the slide. Then rebuild the `.html` pages from their slides with `uv run python scripts/manual/build-pages.py`; with `--check` it changes nothing and exits 1, naming each page that is out of date.

Keep to how the decks were made: a step goes into a slide only after it has been performed in the running app as that role, on a seeded copy of the stack and never on a stack that holds anything but synthetic data.
