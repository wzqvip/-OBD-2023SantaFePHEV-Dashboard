# 2023 Santa Fe PHEV — OBD Dashboard

Supplementary dashboard for a 2023 Hyundai Santa Fe Plug-in Hybrid (TM, US, 1.6T TMED), fed by a WiFi ELM327
(and later by comma rlog). Runs on a laptop today; the decode/derive logic is I/O-free so it can be ported to
ESP32 / Android.

## Layout

| Path | What |
|---|---|
| `dashboard/` | The dashboard: `server.py` (OBD poller / log replay + WebSocket), `signals.py` (decoders + poll plan), `metrics.py` (power, consumption, averages), `static/` (single-page UI) |
| `tools/` | ELM327 client (`elm.py`), scanners, drive / correlation loggers, analysis scripts. Logs go to `tools/logs/` (not committed) |
| `docs/` | PID notes and findings (`pid_notes.md`), data sources, comma access research, head-unit deployment notes |
| `comma_bridge/` | Experimental on-device bridge — **disabled**: extra msgq subscribers break openpilot |
| `contrib/obdb/` | Draft contributions for OBDb/Hyundai-Santa-Fe-Hybrid (not yet submitted) |
| `headunit/` | Gen5W head-unit research notes (raw dumps and firmware packages stay local) |

## Run

```
pip install -r dashboard/requirements.txt
cd dashboard
python server.py                       # live: adapter at 192.168.0.10:35000
python server.py --replay ../tools/logs/drive_XXXX.jsonl --speed 2 --loop
```

Open http://localhost:8080 (or `http://<laptop-ip>:8080` from a phone on the same network).

## Safety

Read-only diagnostics only (UDS 0x22 / 0x19 / 0x3E / 0x10 03). No SecurityAccess, never clear DTCs.
Efficiency zones on the dashboard are rule-of-thumb estimates, not manufacturer data.
