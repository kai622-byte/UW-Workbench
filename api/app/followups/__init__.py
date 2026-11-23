"""Paced follow-ups to a broker's contact (depth contract 15, F7, F8 and F10; lane
`m5j-brief`).

- `contact`: the contact of a submission, its producer, else its office, else its broker;
- `steps`: which ask items are due and at which step, counted from the copies;
- `job`: the tick's job, one follow-up for each underwriter and contact with items due;
- `copying`: marking one copied, refused when what it names has changed;
- `forgetting`: a deleted email's files taken out of the follow-ups that name them;
- `records`: the one writer of `follow_up`, which keeps a copied one unchanged;
- `numbers`: the tick's numbers, changed by the configuration owner.

Nothing is sent and there is no sent time: the workbench knows only that a text was
copied. No model is asked; every word is written by code.
"""
