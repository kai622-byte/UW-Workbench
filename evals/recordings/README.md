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

No recordings are committed yet: none could be made without an API key.
