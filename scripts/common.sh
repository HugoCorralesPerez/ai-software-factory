# Shared by the scripts of this folder. Not meant to be run.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

say() { printf '\n\033[1m%s\033[0m\n' "$1"; }

need() {
  if ! command -v "$1" >/dev/null 2>&1; then
    printf "'%s' is not installed. %s\n" "$1" "$2" >&2
    exit 1
  fi
}

check_tools() {
  need uv "See https://docs.astral.sh/uv/ or run: brew install uv"
  need node "See https://nodejs.org or run: brew install node"
  need npm "It comes with Node.js"
}
