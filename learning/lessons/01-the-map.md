# Lesson 1: The map

## Goals

By the end of this lesson you can:

- say in two sentences what the workbench does and who uses it;
- name the four main parts of the system and which folder holds each;
- tell what kind of file you are looking at from its name;
- read a short Python file and explain, roughly, what it does, without knowing Python yet;
- run one line of Python on your own computer.

## Concepts

### What the workbench does

An insurance company gets requests from brokers: "please insure this business". Each
request (a *submission*) arrives as an email with attachments: application forms,
spreadsheets of buildings and their values, reports of past claims. An *underwriter* has to
read all of it, decide whether the business fits what the company wants to insure, and get
it ready for pricing.

The workbench helps with that. It takes the email in, uses an AI model to read the
documents, puts every value it read beside its source so a person can check it, scores the
submission against the company's rules, and hands it on, ready for pricing. It never prices
or sells insurance itself, and a person makes every decision.

### The four parts

Almost every web application has the same shape:

```
 Your browser                 A server                    Storage
┌──────────────┐  requests  ┌──────────────┐  queries  ┌──────────────┐
│  Front end   │ ─────────▶ │   Back end   │ ────────▶ │   Database   │
│   (web/)     │ ◀───────── │    (api/)    │ ◀──────── │ (PostgreSQL) │
└──────────────┘  answers   └──────┬───────┘           └──────────────┘
                                   │ asks to read a document
                                   ▼
                            ┌──────────────┐
                            │   AI model   │
                            │   (Claude)   │
                            └──────────────┘
```

- **Front end** (`web/`): the screens. Written in TypeScript with React. It shows things and
  sends what you click to the back end. It holds no business rules.
- **Back end** (`api/`): the brains. Written in Python with FastAPI. It holds the rules
  (who may do what, how a submission is scored) and is the only part that touches the data.
- **Database**: PostgreSQL, where submissions, people and decisions are kept. It runs in a
  container defined in `compose.yaml`.
- **AI model**: Claude, asked to read documents. Only one file, `api/app/llm.py`, talks to it.

Two more folders support those:

- `synth/`: makes up realistic but *fake* businesses, brokers and emails, so the workbench
  can be built and tested without anyone's real data.
- `evals/`: measures how accurately the AI reads documents.

And the rest:

- `docs/`: the plan, research and the user manual. Written for humans.
- `scripts/`, `infra/`, `.github/`: automation: starting things, deploying to Azure,
  checks that run on every change.
- `AGENTS.md`, `CLAUDE.md`: rules for the AI agents that write much of this code.

### Kinds of files

| Ending | What it is | Example |
|---|---|---|
| `.py` | Python code | `api/app/money_words.py` |
| `.ts`, `.tsx` | TypeScript code (`.tsx` also describes screen layout) | `web/src/lib/format.ts` |
| `.md` | Markdown: text with simple formatting (headings, lists, tables) | `README.md`, this file |
| `.json`, `.toml`, `.yaml` | Settings and data in a structured format | `web/package.json`, `pyproject.toml`, `compose.yaml` |
| `.sql` | Database commands | `scripts/init-test-db.sql` |
| `.sh` | Shell scripts: lists of terminal commands | `scripts/local-postgres.sh` |
| `Makefile` | Shortcuts for long commands (`make up`, `make test`) | `Makefile` |

### Reading code like prose

You can read a lot of code before you can write any. The trick is to read the *names* and
the *comments* first, and the symbols last. Well-written code (like this repo's) is named so
that it almost reads as English.

## Read these files

1. `README.md`, the first two sections ("Underwriting workbench" and "Read first"). Skip the rest.
2. Look at the list of top-level folders on GitHub and match each to a part above.
3. `api/app/money_words.py`, the whole file (41 lines). Don't worry about the symbols yet.

## Exercises

**1. Folder hunt** (GitHub in your browser, no install). Find and write down the path of:

- a Python file that has "vin" in its name;
- the file that lists the web app's dependencies (hint: `package.json`);
- one screenshot of the app in `docs/screenshots/`. Open it: what is the screen showing?

**2. Read `money_words.py` aloud.** Without looking anything up, guess the answers:

- What is the file for? (The text in `"""` at the top tells you.)
- `dollars(5000000)` gives back what? And `dollars(1500.5)`?
- Why might the code refuse to shorten `$1,234,567` to `$1.23M`? (Hint: the docstring says
  something about "exact".)

**3. Run it** (on your computer, needs Python 3, and the repo downloaded with `git clone`).
Open a terminal in the repo's `api` folder and type:

```sh
python3 -c "from app.money_words import dollars; print(dollars(5000000))"
```

Then change the number and run it again. Try `1500.5`, `-2000000`, `1234567` and
`2500000000`. Were your guesses from exercise 2 right?

If you don't have Python or the repo on your computer yet, say so: setting them up is the
first thing to do together.

## Checkpoint

Answer in your own words:

1. What does the workbench do, and what does it deliberately *not* do?
2. A button on a screen doesn't work. Which folder would you start looking in? And if the
   button works but the number it shows is wrong?
3. What is the difference between `README.md` and `money_words.py`, in purpose and in kind?
4. What did `dollars(1234567)` print, and why do you think the authors chose that?

When you can answer all four, tick lesson 1 in `PROGRESS.md`. Next: lesson 2, where you
learn what every symbol in `money_words.py` means.
