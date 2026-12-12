#!/usr/bin/env bash
# Copy bridge.py to the comma device and (re)start it. Read-only: never sends on CAN.
# Usage: comma_bridge/deploy.sh [host=192.168.3.105] [port=8765]
set -e
HOST=${1:-192.168.3.105}
PORT=${2:-8765}
DIR=$(cd "$(dirname "$0")" && pwd)
ssh comma@"$HOST" 'mkdir -p /data/obd_bridge'
scp -q "$DIR/bridge.py" comma@"$HOST":/data/obd_bridge/bridge.py
ssh comma@"$HOST" "pkill -f obd_bridge/bridge.py || true; cd /data/obd_bridge && \
  (PYTHONPATH=/data/openpilot nohup /usr/local/venv/bin/python /data/obd_bridge/bridge.py $PORT > bridge.log 2>&1 &); \
  sleep 5; tail -3 bridge.log"
echo "state: http://$HOST:$PORT/state   ws: ws://$HOST:$PORT/ws   can: http://$HOST:$PORT/can"
