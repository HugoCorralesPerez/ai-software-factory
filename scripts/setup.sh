#!/usr/bin/env bash
# Install everything the platform needs, except the language model. Safe to run again.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
check_tools

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "Warning: generated code only runs isolated on macOS. On this system the platform opens,"
  echo "but it refuses to execute applications. See docs/SECURITY_MODEL.md."
fi

say "Backend"
cd "$ROOT/backend"
uv sync --frozen

say "Browser for the end-to-end tests of generated applications"
uv run --no-sync playwright install --only-shell chromium

say "Pinned dependencies of generated applications"
uv run --no-sync ai-factory setup

say "Interface"
cd "$ROOT/frontend"
npm ci --no-fund
npm run build

say "What this computer has"
cd "$ROOT/backend"
uv run --no-sync ai-factory doctor || true

cat <<'TEXT'

Next steps
  1. Start a local model, if you have not yet:  ollama serve
  2. Download one, for example:                 ollama pull ornith-1.5:9b
  3. Start the platform:                        make start
TEXT
