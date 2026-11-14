#!/usr/bin/env bash
# Run the development frontend and simulator together on dedicated loopback ports.
set -euo pipefail
cd "$(dirname "$0")/.."
web_port=${AURORA_WEB_PORT:-3100}
simulator_port=${AURORA_SIMULATOR_PORT:-8100}
for port in "$web_port" "$simulator_port"; do
  if [[ ! "$port" =~ ^[1-9][0-9]{0,4}$ ]] || (( port > 65535 )); then
    echo "Invalid Explorer port: $port" >&2
    exit 1
  fi
done
if [[ "$web_port" == "$simulator_port" ]]; then
  echo "The web and simulator ports must be different." >&2
  exit 1
fi
web=http://127.0.0.1:$web_port
backend=http://127.0.0.1:$simulator_port
if lsof -nP -iTCP:"$web_port" -iTCP:"$simulator_port" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Port $web_port or $simulator_port is occupied. Set AURORA_WEB_PORT and AURORA_SIMULATOR_PORT to use different ports." >&2
  exit 1
fi

(cd services/simulator && exec uv run --locked uvicorn --app-dir src simulator.api.main:app --host 127.0.0.1 --port "$simulator_port") &
simulator_pid=$!
SIMULATOR_INTERNAL_ORIGIN="$backend" node apps/web/node_modules/next/dist/bin/next dev apps/web --hostname 127.0.0.1 --port "$web_port" &
web_pid=$!
trap 'kill "$web_pid" "$simulator_pid" 2>/dev/null || true; wait 2>/dev/null || true' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

for origin in "$backend" "$web"; do
  curl --fail --silent --show-error --retry 30 --retry-connrefused --retry-delay 1 --max-time 5 "$origin/api/v1/health" >/dev/null
done
python3 scripts/verify_correctness_http.py --preflight-only --web "$web" --backend "$backend"
echo "Explorer ready: $web/explorer"
while kill -0 "$web_pid" 2>/dev/null && kill -0 "$simulator_pid" 2>/dev/null; do sleep 1; done
echo "An Explorer service stopped." >&2
exit 1
