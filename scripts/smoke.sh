#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project_root"
export TMPDIR=/mnt/e/CODEX/temporarios/optytech-20261105
export PYTHONPATH="$project_root/src"
mkdir -p "$TMPDIR"
db="$(mktemp "$TMPDIR/optycore-smoke-XXXXXX.sqlite3")"
log="$TMPDIR/optycore-dashboard-smoke.log"
server_pid=""

cleanup() {
  if [[ -n "$server_pid" ]]; then
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
  fi
  rm -f -- "$db" "$db-wal" "$db-shm" "$log"
}
trap cleanup EXIT

python3 -m optycore --db "$db" init
python3 -m optycore --db "$db" agent-create demo-agent \
  --model local-model --prompt-file examples/agent-prompt.txt
python3 -m optycore --db "$db" evaluate demo-agent --version 1 \
  --suite examples/fixture-suite.json --backend fixture

if python3 -m optycore --db "$db" promote demo-agent --version 1 \
  --run 1 --reviewer "Smoke test" 2>/dev/null; then
  echo "Fixture promotion unexpectedly succeeded" >&2
  exit 1
fi

python3 -m optycore --db "$db" serve --port 18765 >"$log" 2>&1 &
server_pid=$!
for _ in $(seq 1 30); do
  if curl --silent --fail http://127.0.0.1:18765/healthz >/dev/null; then
    break
  fi
  sleep 0.2
done
curl --silent --fail http://127.0.0.1:18765/healthz | grep -q '"status": "ok"'
curl --silent --fail http://127.0.0.1:18765/ | grep -q 'demo-agent'
curl --silent --fail http://127.0.0.1:18765/runs/1 | grep -q 'echo-hello'
echo "Linux CLI, promotion gate, and local dashboard smoke test passed."
