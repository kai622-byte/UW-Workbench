# Recorded model responses

`make eval-record` calls the model for every test-set document that has no
response saved here, and saves each one as `<task>/<request hash>.json`.
`make eval` and CI then replay them: the accuracy report is the same on every
run, needs no API key and costs nothing.

A recording is found by a hash of the task, the prompt version, the model, the
instructions, the schema and the document's bytes. Change any of those and the
old recording no longer matches: the report shows the document as not measured
until it is recorded again. That is deliberate. A prompt or model change must
be measured, not assumed.

To record without a key on your computer, start the "Measure extraction accuracy"
workflow in GitHub Actions. It reads the key from the review links' Key Vault and
commits the new responses here.
