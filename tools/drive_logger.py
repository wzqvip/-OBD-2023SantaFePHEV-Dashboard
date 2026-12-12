"""Record raw OBD responses while driving, for reverse-engineering which bytes move.

Polls standard mode-01 PIDs plus every UDS DID that answered in the static scan
(scan_static.json), round-robin, and appends JSON lines:
  {"t": unix_time, "tx": "7E4", "req": "220101", "hex": "620101..."}
Fast PIDs (RPM, speed, BMS 0101) are polled more often.

Usage: python drive_logger.py [out=logs/drive_<date>.jsonl]
Stop with Ctrl+C. Reconnects automatically if WiFi drops.
Time-sync with the comma rlog by wall clock (both use NTP/GPS time).
"""
import sys, json, time, os, socket
from elm import ELM, parse_isotp

here = os.path.dirname(os.path.abspath(__file__))
os.makedirs(os.path.join(here, "logs"), exist_ok=True)
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "logs", time.strftime("drive_%Y%m%d_%H%M%S.jsonl"))

STD = ["010C", "010D", "0105", "0104", "0111", "010B", "010F", "0110", "012F", "015B", "015E",
       "0142", "0146", "0149", "019A", "015C", "0133", "010E", "0143", "0144", "0145", "0147", "014C"]
FAST = [("7DF", "010C"), ("7DF", "010D"), ("7E4", "220101"), ("7E1", "2201A0"), ("7DF", "0149")]  # 01A0: engine+motor rpm

scan = os.path.join(here, "scan_static.json")
dids = []
if os.path.exists(scan):
    for k in json.load(open(scan)):
        tx, did = k.split(":")
        if tx == "7E0" and did != "E02A":
            continue  # E042..E0D4 answer 7F2222 while engine runs
        dids.append((tx, "22" + did))
# found via OBDb references / Car Scanner capture / READY rescan (scan_e0c1.json, may hold truncated replies)
EXTRA = [("7E2", "22E003"), ("7E2", "22E004"), ("7E7", "22C101"), ("7E7", "22C102"), ("7E7", "22C103"),
         ("7E3", "22E002"), ("7E0", "22E001"), ("7E0", "22E002"), ("7E0", "22E00A"), ("7E0", "22E00D")]
scan2 = os.path.join(here, "scan_e0c1.json")
if os.path.exists(scan2):
    for k in json.load(open(scan2)):
        tx, did = k.split(":")
        if (tx, "22" + did) not in EXTRA and (tx, "22" + did) not in dids:
            EXTRA.append((tx, "22" + did))
slow = [("7DF", p) for p in STD] + dids + EXTRA


def connect():
    while True:
        try:
            e = ELM()
            e.init()
            e.cmd("ATST32")
            return e
        except OSError as ex:
            print("connect failed:", ex, flush=True)
            time.sleep(3)


def ask(e, tx, req):
    if tx == "7DF":
        # functional request: take the ECM (7E8) answer, else any
        if e.header != "7DF":
            e.cmd("ATSH7DF")
            e.cmd("ATCRA")  # accept all responders
            e.header, e.rx = "7DF", None
        lines = e.cmd(req, wait=2)
        r = parse_isotp(lines, "7E8")
        if r is None:
            for rx in ("7EC", "7EA", "7EB", "7E9"):
                r = parse_isotp(lines, rx)
                if r:
                    break
        return r
    return e.query(tx, req, partial=True)


e = connect()
f = open(out, "a", buffering=1)
print("logging to", out, "-", len(slow), "slow items", flush=True)
i, n = 0, 0
t0 = time.time()
try:
    while True:
        batch = FAST + [slow[i % len(slow)], slow[(i + 1) % len(slow)]]
        i += 2
        for tx, req in batch:
            try:
                r = ask(e, tx, req)
            except OSError as ex:
                print("link lost:", ex, flush=True)
                e = connect()
                continue
            if r:
                rec = {"t": round(time.time(), 3), "tx": tx, "req": req, "hex": r.hex()}
                if getattr(r, "total", None):
                    rec["total"] = r.total  # adapter truncated the reply
                f.write(json.dumps(rec) + "\n")
                n += 1
        if i % 40 == 0:
            print(f"{time.time() - t0:.0f}s  {n} records", flush=True)
except KeyboardInterrupt:
    print("stopped,", n, "records in", out)
