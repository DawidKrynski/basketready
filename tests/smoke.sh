#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -u tests/smoke.py
exec python3 -u tests/smoke_restdocs.py
