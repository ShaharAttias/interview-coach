#!/usr/bin/env bash
#
# Starts InterviewCoach: the FastAPI backend and the Vite frontend.
#
#   ./start.sh             start both and open the browser
#   ./start.sh --no-open   start both without opening the browser
#
# Press Ctrl+C to stop both.
#
# First-time setup, from the project folder:
#   python3.12 -m venv backend/.venv
#   backend/.venv/bin/pip install -r backend/requirements.txt
#   cp backend/.env.example backend/.env      (then add your GEMINI_API_KEY)
#   (cd frontend && npm install)
#
# Works with the Bash 3.2 that comes with macOS.

set -u

BACKEND_PORT=8000
FRONTEND_PORT=5173 # The backend accepts requests from this port only.
FRONTEND_URL="http://localhost:$FRONTEND_PORT"
READY_TIMEOUT=60 # seconds
STOP_TIMEOUT=8   # seconds

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)" || exit 1
BACKEND_PID=""
FRONTEND_PID=""

if [ -t 1 ]; then
  GREEN=$'\033[32m' BLUE=$'\033[34m' RED=$'\033[31m' RESET=$'\033[0m'
else
  GREEN="" BLUE="" RED="" RESET=""
fi

say() { printf '[start]    %s\n' "$*"; }

fail() {
  printf '%s[start]    %s%s\n' "$RED" "$1" "$RESET" >&2
  shift
  for line in "$@"; do printf '           %s\n' "$line" >&2; done
  exit 1
}

# --- Checks -------------------------------------------------------------------

check_setup() {
  [ -x "$ROOT/backend/.venv/bin/python" ] && [ -f "$ROOT/backend/.venv/bin/uvicorn" ] ||
    fail "The backend is not installed. Run:" \
      "python3.12 -m venv \"$ROOT/backend/.venv\"" \
      "\"$ROOT/backend/.venv/bin/pip\" install -r \"$ROOT/backend/requirements.txt\""

  command -v node >/dev/null ||
    fail "Node.js was not found. Install it from https://nodejs.org"

  [ -f "$ROOT/frontend/node_modules/vite/bin/vite.js" ] ||
    fail "The frontend is not installed. Run:" \
      "(cd \"$ROOT/frontend\" && npm install)"

  # Only checks that a value exists. The key itself is never printed.
  if [ -z "${GEMINI_API_KEY:-}" ] &&
    ! grep -Eqs "^[[:space:]]*(export[[:space:]]+)?GEMINI_API_KEY[[:space:]]*=[[:space:]\"']*[A-Za-z0-9]" \
      "$ROOT/backend/.env"; then
    fail "GEMINI_API_KEY is not set." \
      "Copy backend/.env.example to backend/.env and add your key there."
  fi
}

check_port() { # name, port
  local pid
  pid="$(lsof -nP -t -iTCP:"$2" -sTCP:LISTEN 2>/dev/null | head -n 1)"
  [ -z "$pid" ] && return
  fail "Port $2 is needed for the $1, but another program is using it:" \
    "$(ps -o comm= -p "$pid" 2>/dev/null) (process $pid)" \
    "Stop that program, then run ./start.sh again. It was not changed."
}

# --- Services -----------------------------------------------------------------

add_prefix() { # label; reads log lines from standard input
  trap '' INT TERM # Keep printing until the service has closed its output.
  awk -v label="$1" '{ print label $0; fflush() }'
}

start_services() {
  # Job control gives each service its own process group, so we can stop it
  # together with its child processes. It is on only while starting them: with job
  # control, Ctrl+C would reach the current "sleep" and not this script.
  set -m

  (
    cd "$ROOT/backend" &&
      PYTHONUNBUFFERED=1 exec .venv/bin/python -m uvicorn main:app \
        --host 127.0.0.1 --port "$BACKEND_PORT" --timeout-graceful-shutdown 5
  ) </dev/null > >(add_prefix "${GREEN}[backend]${RESET}  ") 2>&1 &
  BACKEND_PID=$!

  (
    cd "$ROOT/frontend" && exec node node_modules/vite/bin/vite.js
  ) </dev/null > >(add_prefix "${BLUE}[frontend]${RESET} ") 2>&1 &
  FRONTEND_PID=$!

  set +m
  disown -a # Bash would print its own message when a service stops.
}

is_running() { kill -0 "$1" 2>/dev/null; }

require_running() {
  is_running "$BACKEND_PID" || fail "The backend stopped. See its messages above."
  is_running "$FRONTEND_PID" || fail "The frontend stopped. See its messages above."
}

wait_until_ready() {
  local deadline=$((SECONDS + READY_TIMEOUT))

  until curl -fs --max-time 2 "http://127.0.0.1:$BACKEND_PORT/health" >/dev/null &&
    curl -fs --max-time 2 "$FRONTEND_URL" >/dev/null; do
    require_running
    [ "$SECONDS" -lt "$deadline" ] ||
      fail "The services were not ready after $READY_TIMEOUT seconds."
    sleep 0.5
  done

  require_running
}

# Only stops the process groups that this script started.
stop_services() {
  trap - EXIT
  trap '' INT TERM HUP # A second Ctrl+C must not interrupt the cleanup.
  [ -n "$BACKEND_PID$FRONTEND_PID" ] || return

  say "Stopping the backend and the frontend."
  local pid deadline=$((SECONDS + STOP_TIMEOUT))

  for pid in $BACKEND_PID $FRONTEND_PID; do
    kill -TERM -- "-$pid" 2>/dev/null
  done

  for pid in $BACKEND_PID $FRONTEND_PID; do
    while kill -0 -- "-$pid" 2>/dev/null && [ "$SECONDS" -lt "$deadline" ]; do
      sleep 0.2
    done
    kill -KILL -- "-$pid" 2>/dev/null
  done

  say "Stopped."
}

# --- Main ---------------------------------------------------------------------

OPEN_BROWSER=yes
case "${1:-}" in
  "") ;;
  --no-open) OPEN_BROWSER=no ;;
  *) fail "Unknown option: $1" "Usage: ./start.sh [--no-open]" ;;
esac

check_setup
check_port backend "$BACKEND_PORT"
check_port frontend "$FRONTEND_PORT"

trap stop_services EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

say "Starting the backend and the frontend."
start_services
wait_until_ready
say "InterviewCoach is ready: $FRONTEND_URL"
say "Press Ctrl+C to stop."

if [ "$OPEN_BROWSER" = yes ] && [ "$(uname)" = Darwin ]; then
  open "$FRONTEND_URL" || say "Open $FRONTEND_URL in your browser."
fi

while true; do
  require_running
  sleep 1
done
