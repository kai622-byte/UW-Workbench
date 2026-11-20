#!/usr/bin/env bash
# Measures extraction accuracy against the labelled test set with the real model,
# saving each model response under evals/recordings so CI can replay them for free.
# Run by .github/workflows/accuracy-baseline.yml, which a person starts by hand:
# each run that finds documents not yet recorded calls the Anthropic API and costs
# money. Documents already recorded are not sent again.
#
# The API key is read from the review links' Key Vault (anthropic-api-key, put there
# by setup-review-links.sh) and kept in this process only: never written to a file,
# the workflow or the log.
set -euo pipefail

: "${AZURE_KEY_VAULT:?set by the workflow from the repository variables}"

key=$(az keyvault secret show --vault-name "$AZURE_KEY_VAULT" --name anthropic-api-key \
  --query value -o tsv)
if [[ -z "$key" ]]; then
  echo "The Key Vault has no anthropic-api-key; rerun setup-review-links.sh to add it." >&2
  exit 1
fi
echo "::add-mask::$key"

# Which providers to measure (app/extraction/registry.py); a provider that calls no
# model, such as a plugged-in external one, is measured without the key being used.
if [[ "${RECORD_EXTRACTION:-true}" == "true" ]]; then
  ANTHROPIC_API_KEY="$key" MODEL_MODE=record \
    uv run uw-eval --providers "${PROVIDERS:-builtin}" --out evals/out
fi

# The two seeded summaries the summary test replays (api/tests/test_summary.py), written
# again when the synthetic world or the summary prompt changed. Needs TEST_DATABASE_URL.
if [[ "${RECORD_SUMMARIES:-false}" == "true" ]]; then
  (cd api && SUMMARY_RECORD_KEY="$key" SUMMARY_RECORD=1 \
    uv run pytest -q -p no:cacheprovider tests/test_summary.py -k recorded_summary >&2)
fi
