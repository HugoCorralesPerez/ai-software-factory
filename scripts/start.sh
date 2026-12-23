#!/usr/bin/env bash
# Start the platform as its user sees it: one server, on http://127.0.0.1:8400
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
check_tools

if [[ ! -f "$ROOT/frontend/dist/index.html" ]]; then
  say "Compiling the interface"
  (cd "$ROOT/frontend" && npm ci --no-fund && npm run build)
fi
cd "$ROOT/backend"
exec uv run --frozen ai-factory serve
