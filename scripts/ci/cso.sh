#!/usr/bin/env bash
# Scan the tracked working files. No scanner gets .env, the Git credentials,
# access to the Docker socket, or a network connection.
set -euo pipefail
cd "$(dirname "$0")/../.."

if ! docker info >/dev/null; then
  echo "Security review incomplete. Start Docker and run make cso again." >&2
  exit 2
fi

snapshot=$(mktemp -d)
trap 'rm -r "$snapshot"' EXIT
git ls-files -z | COPYFILE_DISABLE=1 tar -cf - --null -T - | tar -xf - -C "$snapshot"
if [[ ! -s "$snapshot/.gitleaks.toml" || -e "$snapshot/.gitleaksignore" ]]; then
  echo "Security review incomplete. Expected .gitleaks.toml and no .gitleaksignore." >&2
  exit 2
fi

scan() {
  docker run --rm --network none --read-only --cap-drop ALL \
    --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
    --tmpfs /tmp:rw,nosuid,size=64m --volume "$snapshot:/src:ro" --workdir /src "$@"
}

echo "Checking the tracked snapshot for secrets"
scan ghcr.io/gitleaks/gitleaks:v8.30.1@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f \
  dir --redact=100 --no-banner --config .gitleaks.toml --ignore-gitleaks-allow .

echo "Checking Python for unsafe execution, deserialization, SQL construction and disabled TLS checks"
scan ghcr.io/astral-sh/ruff:0.17.5@sha256:3abcaeec575bf06baac8e28f2462e75d7093a7740ecf61c5f833b0a827abac10 \
  check --isolated --no-cache --no-respect-gitignore --ignore-noqa --target-version py313 \
  --select S102,S301,S307,S501,S506,S602,S608,S701 api/app synth/uw_synth evals/uw_evals \
  infra/databricks scripts/build-databricks.py scripts/verify-release.py

echo "Checking GitHub Actions workflows"
cd "$snapshot"
shopt -s nullglob
workflows=(.github/workflows/*.yml .github/workflows/*.yaml)
if ((${#workflows[@]} == 0)); then
  echo "Security review incomplete. No tracked workflows found." >&2
  exit 2
fi
scan rhysd/actionlint:1.7.9@sha256:a0383f60d92601e2694e24b24d37df7b6a40bed7cedbc447611c50009bf02d94 \
  "${workflows[@]}"
