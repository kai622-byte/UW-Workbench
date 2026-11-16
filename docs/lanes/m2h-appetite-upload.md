# Lane `m2h-appetite-upload`: upload the appetite guide, draft its rules, walk the CUO through them

| | |
|---|---|
| Branch | `m2h-appetite-upload` (Conductor may prefix it with `kai622-byte/`) |
| Review link | `uw-workbench-m2h`, published on each push; removed when the branch is deleted |
| Model and effort | Opus 5.5, high |
| Starts after | `m2b-rules` |
| Its link gets the model key | Yes: it calls the model to draft rules and to ask and answer in the chat. The owner adds `m2h` to the `REVIEW_MODEL_KEY_LINKS` repository variable; never the sample inbox |
| Cut line if it must split | (1) upload, passages, drafting, the walk-through, what changed since the current version, submit; (2) the clarification chat, the coverage view, fields the model proposes. It is expected to split |

## What the owner will judge

As the CUO, upload the appetite guide as Excel, then again as PDF. Each time the assistant drafts the rules and walks you through the guide one sub-industry at a time: the row as it appears in the file, then each rule drafted from it in plain words, to confirm, correct or reject. Anything the model wrote for you to read, such as its questions, carries the "Written by AI" label. Change one cell in the Excel file and upload it again: the walk-through shows only what changed. In the second half: the assistant asks about what it could not convert, you answer, and it redrafts; every passage shows as covered by a rule, covered by a note, or not covered. Submit, and approve as the head of the profit centre.

## The thin slice

- **Upload.** PDF or Excel, stored unchanged, as a new draft version based on the current one.
- **Passages.** Code splits the file into passages with their place in it: each sentence and list item of a PDF, each cell of a table with its row and column headings. Deterministic, no model.
- **Drafting.** One model task with its prompt version beside it, through `app/llm.py` only: given the passages and the field catalogue, return rules in the rule format, each with its passage; the SIC mapping; and notes for statements no rule can express. Output constrained to the format; each rule checked against the catalogue by the loader's own validation before it is stored. A rule that fails is kept as a note saying why.
- **What changed.** A drafted rule identical to one in the current version is stored as `carried` and already confirmed. The walk-through covers new, changed and removed rules and mapping rows.
- **The walk-through.** Step by step through the passages in the file's order, grouped as the file groups them. Rules are worded by `m2b-rules`' plain wording, never by the model. Confirm, edit, reject; mark a passage "no rule needed".
- **The chat (second half).** The model asks one question per passage it could not draft with confidence; the CUO answers or asks back; the model proposes new or changed rules and notes, each citing the passage and the message. A proposal is an undecided rule like any other.
- **A rule from a plain instruction (second half).** The CUO can also type what they want in their own words, with no passage behind it ("flag restaurants where liquor is more than half of sales"). The model drafts the rule in the rule format, proposes a field if the catalogue lacks one, and says so if the instruction cannot be expressed. The result is an undecided rule citing the message.
- **Proposed fields (second half).** When a passage tests something the catalogue does not hold, the model proposes a `custom_field` and a rule on it; neither exists for triage until the CUO confirms both. The draft's rules are checked and worded against the catalogue plus the draft's own proposed fields; confirming a rule on a proposed field confirms the field with it, and rejecting the field rejects its rules.
- **Coverage (second half).** The guide with every passage marked covered by a rule, covered by a note, or not covered.
- **Submit.** Through `m2b-rules`. Refused while anything is undecided.
- **Measured.** `make eval` reports the draft against `synth/uw_synth/inputs/appetite-rules.xlsx` from recorded responses: rules matched, missed and extra, for the Excel and the PDF. The owner records once with the key; CI replays. No test calls a live model.
- **Seed step.** None: the seeded current version is `m2b-rules`' loaded file.

## Left for depth

A test run of a new version against past submissions; the triage design assistant; scanned PDFs.

## Files

| Owns | What for |
|---|---|
| `api/app/guide/` | Upload, passages, drafting, comparison with the current version, the chat |
| `api/app/guide/prompts.py` | The drafting and chat prompts, each with its version |
| `api/app/routers/guide.py` | Its routes; one line in `main.py` |
| `api/tests/access/rows_guide.py`, `api/tests/test_guide*.py` | Its tests |
| `evals/uw_evals/drafting.py` | The drafting report; one line in the eval command |
| `web/src/lib/api/guide.ts` | Its calls |
| `web/src/pages/cuo/guide.tsx`, `web/src/pages/cuo/walkthrough.tsx`, `web/src/pages/cuo/chat.tsx` | Its CUO view panels; lines in `CUO_PANELS` |

Uses, does not change: `app/llm.py`, `app/rules/`, `app/approval.py`, `app/storage.py`, `app/enums.py`, `app/schemas.py`, `app/auth/permissions.py`, the models and migrations.

## Contract it relies on

`guide_document`, `guide_passage`, `rule`, `guide_note`, `industry_type`, `sic_mapping`, `config_thread`, `config_message`, `custom_field`, `config_version`; `config:read`, `config:edit`; sections 4.4 and 5; `GuideDocumentOut`, `PassageOut`, `NoteOut`, `RuleOut`, `RuleIn`, `ThreadOut`, `MessageOut`, `MessageIn`.

## Tests it adds

- Its rows file for who may do what.
- Passages from the owner's Excel file: 75 status cells and 15 commentary cells, each with its headings; the same from the PDF.
- With the answer-key stand-in: a full draft equals the expected rules file; an unknown field becomes a note; a malformed rule is not stored as a rule.
- A second upload with one cell changed carries 89 rules and offers one change.
- Submitting with an undecided rule or an uncovered passage is refused.
- The chat: a proposal cites its passage and message and arrives undecided. A rule from a plain instruction cites its message, is validated like any other, and one that cannot be expressed becomes a note. The model's output never changes a decided rule.
- Browser test, against the twin with no model key: the walk-through of a draft prepared by the stand-in.

## Report at the end

The review link and what to click; screenshots under `.context/`; test results, and the drafting report if the owner recorded one; what Codex found and what was fixed; what was not done.
