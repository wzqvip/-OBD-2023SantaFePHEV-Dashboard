"""Run ON the comma device (/usr/local/venv/bin/python). Passively listens to the `can`
socket for N seconds and prints every message on the chosen bus, decoded with
openpilot's hyundai_can_generated DBC where known.

  python comma_can_dump.py [seconds=4] [bus=0] [--json out.json]
"""
import sys, time, collections, json
import cereal.messaging as messaging
from opendbc.can.dbc import DBC

secs = float(sys.argv[1]) if len(sys.argv) > 1 else 4
bus = int(sys.argv[2]) if len(sys.argv) > 2 else 0
out = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None

sock = messaging.sub_sock("can", timeout=200)
cnt, last = collections.Counter(), {}
t0 = time.time()
while time.time() - t0 < secs:
    for m in messaging.drain_sock(sock, wait_for_one=True):
        for c in m.can:
            if c.src == bus:
                cnt[c.address] += 1
                last[c.address] = bytes(c.dat)

d = DBC("hyundai_can_generated")


def decode(msg, data):
    data = data.ljust(8, b"\0")
    n = len(data)
    v = int.from_bytes(data, "little")
    vb = int.from_bytes(data, "big")
    res = {}
    for s in msg.sigs.values():
        if s.is_little_endian:
            raw = (v >> s.start_bit) & ((1 << s.size) - 1)
        else:
            # Motorola: DBC bit b = byte b//8, bit b%8 -> position in big-endian int
            pos = (n - 1 - s.lsb // 8) * 8 + s.lsb % 8
            raw = (vb >> pos) & ((1 << s.size) - 1)
        if s.is_signed and raw & (1 << (s.size - 1)):
            raw -= 1 << s.size
        res[s.name] = round(raw * s.factor + s.offset, 4)
    return res


dump = {}
for a in sorted(cnt):
    msg = d.msgs.get(a)
    name = msg.name if msg else "?"
    line = f"{hex(a)} {name} {cnt[a] / secs:.1f}Hz {last[a].hex()}"
    sigs = decode(msg, last[a]) if msg else {}
    dump[hex(a)] = {"name": name, "hz": cnt[a] / secs, "data": last[a].hex(), "sigs": sigs}
    print(line)
    if sigs:
        print("    " + ", ".join(f"{k}={v}" for k, v in sigs.items()))
if out:
    json.dump(dump, open(out, "w"), indent=1)
