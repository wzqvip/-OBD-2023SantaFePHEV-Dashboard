#!/usr/bin/env bash
# Copy bridge.py to the comma device and (re)start it. Read-only: never sends on CAN.
# Usage: comma_bridge/deploy.sh [host] [port=8765]
#   host: $COMMA_HOST or 10.240.4.171 (phone hotspot); home WiFi was 192.168.3.105
# Not autostarted: rerun after every comma reboot.
set -e
# DISABLED 2026-12-12: running bridge.py on the comma caused continuous openpilot
# "commIssue" (services invalid/not alive) and openpilot could not engage; errors
# stopped as soon as the bridge was killed. Do not deploy until redesigned.
[ "$FORCE_UNSAFE" = 1 ] || { echo "bridge deploy disabled (breaks openpilot), see comment"; exit 1; }
HOST=${1:-${COMMA_HOST:-10.240.4.171}}
PORT=${2:-8765}
DIR=$(cd "$(dirname "$0")" && pwd)
ssh -o StrictHostKeyChecking=accept-new comma@"$HOST" 'mkdir -p /data/obd_bridge'
scp -q "$DIR/bridge.py" comma@"$HOST":/data/obd_bridge/bridge.py
# Stop old copy in its own ssh call (the start command line would match the pattern too).
ssh -n comma@"$HOST" 'pkill -f /data/obd_bridge/[b]ridge.py; sleep 1; true'
# setsid -f + all fds redirected: survives ssh exit, ssh returns immediately
ssh -n comma@"$HOST" "cd /data/obd_bridge && PYTHONPATH=/data/openpilot setsid -f \
  /usr/local/venv/bin/python /data/obd_bridge/bridge.py $PORT > bridge.log 2>&1 < /dev/null"
sleep 5
ssh -n comma@"$HOST" "pgrep -af /data/obd_bridge/[b]ridge.py; tail -3 /data/obd_bridge/bridge.log"
echo "state: http://$HOST:$PORT/state   ws: ws://$HOST:$PORT/ws   can: http://$HOST:$PORT/can"
