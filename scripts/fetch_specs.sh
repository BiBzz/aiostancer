#!/usr/bin/env bash
#
# Refresh specs/ from the Stancer documentation website, then regenerate the code.

set -euo pipefail

cd "$(dirname "$0")/.."
url="https://docs.stancer.com/api/openapi.json"

curl -fsSL "$url" -o specs/openapi.json.new
uv run python -c 'import json, sys; spec = json.load(open(sys.argv[1])); assert spec["openapi"].startswith("3."), spec.get("openapi")' specs/openapi.json.new ||
    { echo "fetch_specs: ${url} is not an OpenAPI document" >&2; rm -f specs/openapi.json.new; exit 1; }
mv specs/openapi.json.new specs/openapi.json

uv run python scripts/generate.py
