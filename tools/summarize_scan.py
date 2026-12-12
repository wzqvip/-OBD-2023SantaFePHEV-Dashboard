"""Summarize scan_static.json: per ECU, list responding DIDs with length and a short preview;
runs of DIDs with identical length and header are collapsed (likely record buffers)."""
import json, sys, collections

d = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "scan_static.json"))
by = collections.defaultdict(list)
for k, h in d.items():
    tx, did = k.split(":")
    by[tx].append((int(did, 16), bytes.fromhex(h)))
for tx in sorted(by):
    items = sorted(by[tx])
    print(f"== {tx}: {len(items)} DIDs")
    i = 0
    while i < len(items):
        did, b = items[i]
        j = i
        while j + 1 < len(items) and items[j + 1][0] == items[j][0] + 1 and len(items[j + 1][1]) == len(b) \
                and items[j + 1][1][3:7] == b[3:7] and len(b) > 40:
            j += 1
        span = f"{did:04X}" if j == i else f"{did:04X}-{items[j][0]:04X} ({j - i + 1}x)"
        print(f"  {span:22s} len={len(b):3d}  {b[3:27].hex(' ')}")
        i = j + 1
