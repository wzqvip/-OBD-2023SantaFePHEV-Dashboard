"""Find every 11-bit diagnostic address that answers. Sends harmless requests
(TesterPresent 3E00 and ReadDID F190) to each tx id in 0x700-0x7FF and accepts
any 0x7xx response.  Usage: scan_addrs.py [start=700] [end=7FF]"""
import sys
from elm import ELM

a = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x700
b = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x7FF
e = ELM()
e.init()
e.cmd("ATST19")       # ~100 ms
e.cmd("ATCF700")      # accept any 0x7xx response
e.cmd("ATCM700")
for tx in range(a, b + 1):
    if tx in (0x7DF,):
        continue
    e.cmd("ATSH%03X" % tx)
    for req in ("3E00", "22F190"):
        lines = [l for l in e.cmd(req, wait=1.5) if len(l) > 3 and l[:3] != "%03X" % tx]
        lines = [l for l in lines if l[0] == "7" and not l.startswith("NO")]
        if lines:
            print("%03X" % tx, req, lines[:3], flush=True)
            break
print("done")
