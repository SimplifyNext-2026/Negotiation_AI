#!/bin/bash
set -euo pipefail

uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 &
backend_pid=$!
nginx -g "daemon off;" &
nginx_pid=$!

shutdown() {
  kill -TERM "$backend_pid" "$nginx_pid" 2>/dev/null || true
  wait "$backend_pid" "$nginx_pid" 2>/dev/null || true
}

trap shutdown INT TERM EXIT
wait -n "$backend_pid" "$nginx_pid"
