#!/usr/bin/env bash
# End-to-end smoke test against a running server (local or deployed).
#
#   ./scripts/smoke.sh http://127.0.0.1:8000 "$API_SECRET_KEY"          # health + MFDS only
#   LIVE=1 ./scripts/smoke.sh http://127.0.0.1:8000 "$API_SECRET_KEY"   # + one live openFDA / SEC call
#
# Exits non-zero on the first failure so it can gate a deploy.
set -euo pipefail

BASE="${1:-http://127.0.0.1:8000}"
KEY="${2:-}"
LIVE="${LIVE:-0}"
FAIL=0

say() { printf '\n=== %s\n' "$1"; }
check() { # check <label> <expected-status> <curl args...>
  local label="$1" want="$2"; shift 2
  local out status body
  body=$(mktemp)
  status=$(curl -sS -o "$body" -w '%{http_code}' "$@" || echo 000)
  if [ "$status" = "$want" ]; then
    printf '  ok   %-38s %s\n' "$label" "$status"
  else
    printf '  FAIL %-38s got %s want %s\n' "$label" "$status" "$want"
    head -c 400 "$body"; echo
    FAIL=1
  fi
  rm -f "$body"
}

auth=()
[ -n "$KEY" ] && auth=(-H "X-API-Key: $KEY")

say "1. health (no auth)"
check "GET /healthz" 200 "$BASE/healthz"
check "GET / (service card)" 200 "$BASE/"
check "GET /openapi.json" 200 "$BASE/openapi.json"

say "2. auth is enforced"
check "POST mfds without key" 401 -X POST "$BASE/v1/mfds/compliance-check" \
  -H 'Content-Type: application/json' -d '{"inciText":"Water"}'
check "POST mfds with wrong key" 403 -X POST "$BASE/v1/mfds/compliance-check" \
  -H 'X-API-Key: wrong-key-wrong-key' -H 'Content-Type: application/json' -d '{"inciText":"Water"}'

say "3. sample tool responses"
check "POST /v1/mfds/compliance-check" 200 -X POST "$BASE/v1/mfds/compliance-check" \
  "${auth[@]}" -H 'Content-Type: application/json' \
  -d '{"inciText":"Water, Glycerin, Phenoxyethanol, 히드로퀴논"}'
check "GET /v1/actors" 200 "${auth[@]}" "$BASE/v1/actors"
check "POST /mcp initialize" 200 -X POST "$BASE/mcp" "${auth[@]}" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"smoke"}}}'
check "POST /mcp tools/list" 200 -X POST "$BASE/mcp" "${auth[@]}" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'

if [ "$LIVE" = "1" ]; then
  say "4. live upstream calls (slow, uses real quota)"
  check "POST /v1/fda/aesthetic-radar" 200 -X POST "$BASE/v1/fda/aesthetic-radar" \
    "${auth[@]}" -H 'Content-Type: application/json' \
    -d '{"mode":"new_510k_clearances","keywords":["intense pulsed light"],"daysBack":90,"maxItems":2}'
  check "POST /v1/sec/edgar" 200 -X POST "$BASE/v1/sec/edgar" \
    "${auth[@]}" -H 'Content-Type: application/json' \
    -d '{"mode":"company_filings","cikOrTicker":"AAPL","forms":["10-K"],"sinceDate":"2025-01-01","maxItems":2}'
fi

if [ "$FAIL" = "0" ]; then echo -e "\nALL CHECKS PASSED"; else echo -e "\nSOME CHECKS FAILED"; fi
exit "$FAIL"
