#!/usr/bin/env bash
# Development: the interface on http://localhost:5180 reloads itself; restart for backend changes.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
check_tools

(cd "$ROOT/backend" && exec uv run --frozen ai-factory serve) &
backend=$!
trap 'kill "$backend" 2>/dev/null || true' EXIT
cd "$ROOT/frontend"
npm run dev
