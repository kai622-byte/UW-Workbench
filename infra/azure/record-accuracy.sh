#!/usr/bin/env bash
# Measures extraction accuracy against the labelled test set with the real model,
# saving each model response under evals/recordings so CI can replay them for free.
# Run by .github/workflows/accuracy-baseline.yml, which a person starts by hand, or on a
# computer by an agent on the owner's say-so: each run that finds documents not yet
# recorded calls the model and costs money. Documents already recorded are not sent again.
#
# One route per run (MODEL_ROUTE, docs/lanes/bg-foundry-route.md D10): anthropic, the
# default, reads anthropic-api-key; foundry-claude and foundry-gpt read foundry-api-key,
# and take their address and MODEL_NAME (the deployment) from the environment or .env.
# The report goes to evals/out, or evals/out/<route> for a Foundry route.
#
# The key is read from the review links' Key Vault and kept in the environment of the one
# command that needs it: never written to a file, the workflow or the log. The masking
# line is printed only inside GitHub Actions, which hides it; on a terminal it would
# print the key.
set -euo pipefail

: "${AZURE_KEY_VAULT:?set by the workflow from the repository variables, or: export AZURE_KEY_VAULT=\$(gh variable get AZURE_KEY_VAULT)}"

ROUTE="${MODEL_ROUTE:-anthropic}"
case "$ROUTE" in
  anthropic) secret=anthropic-api-key variable=ANTHROPIC_API_KEY out=evals/out ;;
  foundry-claude | foundry-gpt) secret=foundry-api-key variable=FOUNDRY_API_KEY out="evals/out/$ROUTE" ;;
  *)
    echo "MODEL_ROUTE is anthropic, foundry-claude or foundry-gpt, not '$ROUTE'." >&2
    exit 1
    ;;
esac
if [[ "${RECORD_SUMMARIES:-false}" == "true" && "$ROUTE" != anthropic ]]; then
  echo "The seeded summaries are recorded on the Anthropic route only." >&2
  exit 1
fi

key=$(az keyvault secret show --vault-name "$AZURE_KEY_VAULT" --name "$secret" \
  --query value -o tsv)
if [[ -z "$key" ]]; then
  echo "The Key Vault has no $secret; it is put there by hand (setup-review-links.sh for anthropic-api-key)." >&2
  exit 1
fi
if [[ "${GITHUB_ACTIONS:-}" == "true" ]]; then echo "::add-mask::$key"; fi

# Which providers to measure (app/extraction/registry.py); a provider that calls no
# model, such as a plugged-in external one, is measured without the key being used.
if [[ "${RECORD_EXTRACTION:-true}" == "true" ]]; then
  (
    export "$variable=$key"
    MODEL_ROUTE="$ROUTE" MODEL_MODE=record \
      uv run uw-eval --providers "${PROVIDERS:-builtin}" --out "$out"
  )
fi

# The two seeded summaries the summary test replays (api/tests/test_summary.py), written
# again when the synthetic world or the summary prompt changed. Needs TEST_DATABASE_URL.
if [[ "${RECORD_SUMMARIES:-false}" == "true" ]]; then
  (cd api && SUMMARY_RECORD_KEY="$key" SUMMARY_RECORD=1 \
    uv run pytest -q -p no:cacheprovider tests/test_summary.py -k recorded_summary >&2)
fi
