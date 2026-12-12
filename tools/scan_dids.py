"""Scan UDS ReadDataByIdentifier (0x22, read-only) DIDs on several ECUs over one connection.

Usage: scan_dids.py OUT.json TX:START-END[,START-END] [TX:...]
  e.g. scan_dids.py scan.json 7E2:0100-01FF,E000-E0FF 7E3:0100-01FF
Positive responses (0x62) are printed and saved; negative-response codes are counted.
"""
import sys, json, collections, os, time
from elm import ELM

out = sys.argv[1]


def connect():
    while True:
        try:
            e = ELM()
            e.init()
            e.cmd("ATST" + os.environ.get("SCAN_ATST", "32"))  # default ~200 ms; slow ECUs (7E2) need ~96+
            return e
        except OSError as ex:
            print("connect failed:", ex, "- retry in 5 s", flush=True)
            time.sleep(5)


def query(tx, req):
    global e
    for _ in range(5):
        try:
            return e.query(tx, req, partial=True)
        except OSError as ex:
            print("link lost:", ex, flush=True)
            e = connect()
    return None


e = connect()
found = json.load(open(out)) if os.path.exists(out) else {}
done = set(json.load(open(out + ".done"))) if os.path.exists(out + ".done") else set()
nrc = collections.Counter()
for spec in sys.argv[2:]:
    tx, ranges = spec.split(":")
    for rg in ranges.split(","):
        a, b = (int(x, 16) for x in rg.split("-"))
        for did in range(a, b + 1):
            key = f"{tx}:{did:04X}"
            if key in done:
                continue
            r = query(tx, "22%04X" % did)
            if r is None:          # adapter may still be recovering from a stalled long reply
                r = query(tx, "22%04X" % did)
            done.add(key)
            if did % 32 == 31:
                json.dump(sorted(done), open(out + ".done", "w"))
            if r and r[0] == 0x62:
                tot = getattr(r, "total", None)
                found[f"{tx}:{did:04X}"] = r.hex() + (f"~trunc/{tot}" if tot else "")
                print(tx, "%04X" % did, len(r), f"(truncated, ECU said {tot})" if tot else "", r.hex(" "), flush=True)
                json.dump(found, open(out, "w"), indent=1)
            else:
                nrc[(tx, r.hex() if r else "none")] += 1
    print("finished", tx, {k[1]: v for k, v in nrc.items() if k[0] == tx}, flush=True)
json.dump(found, open(out, "w"), indent=1)
print("done", len(found))
