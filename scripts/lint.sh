#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
uvx --from shellcheck-py==0.11.0.1 shellcheck scripts/*.sh tests/smoke.sh
# API and engine documents have separate owners; lint all remaining documentation.
mapfile -d '' markdown < <(find docs -type f -name '*.md' ! -name api-contract.md ! -name engine.md -print0)
npx --yes markdownlint-cli@0.45.0 --config .github/markdownlint.json README.md "${markdown[@]}"
