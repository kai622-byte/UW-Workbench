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

Recordings are kept per route (`MODEL_ROUTE`, `docs/lanes/bg-foundry-route.md`
D10). The route and the effort are part of the hash, except on the Anthropic
route at effort `high`, which hashes as it did before there were routes, so
the recordings made then still answer. A recording made on a Foundry route
names its route and effort, and is never replayed on another route: a Foundry
deployment named like an Anthropic model does not answer from the Anthropic
route's recordings. All routes share these folders; the hash keeps them apart.

`make eval` replays the route the environment (or `.env`) names, and a Foundry
route's report goes to `evals/out/<route>`:

    MODEL_ROUTE=foundry-gpt MODEL_NAME=gpt-5-mini make eval

To record without a key on your computer, start the "Measure extraction accuracy"
workflow in GitHub Actions (the Anthropic route). It reads the key from the
review links' Key Vault and commits the new responses here. A Foundry route is
recorded by `infra/azure/record-accuracy.sh` with `MODEL_ROUTE` set, which reads
`foundry-api-key` from the Key Vault into the one command that needs it.
