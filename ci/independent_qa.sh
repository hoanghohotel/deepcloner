#!/usr/bin/env bash
# Reproduce the independent functional and distribution checks.
set -uo pipefail
cd "$(dirname "$0")/.."
out="${1:?Usage: ci/independent_qa.sh OUTPUT_DIRECTORY}"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
rc=0
run() {
  local name="$1"
  shift
  "$@" > "$out/$name.log" 2>&1
  local result=$?
  cat "$out/$name.log"
  printf '%s=%s\n' "$name" "$result" | tee -a "$out/status.txt"
  if [ "$result" -ne 0 ]; then rc=1; fi
}
: > "$out/status.txt"
export PYTHONUNBUFFERED=1
export PYTHONFAULTHANDLER=1
if command -v timeout >/dev/null 2>&1; then
  run tests timeout -k 10 -s ABRT 360 python -X faulthandler -u -m unittest discover -s tests -v
else
  run tests python -X faulthandler -u -m unittest discover -s tests -v
fi
run build python scripts/build_distributions.py --out "$out/dist"
run validate python scripts/validate_packages.py --dir "$out/dist" --generate-checksums --verify-checksums
exit "$rc"
