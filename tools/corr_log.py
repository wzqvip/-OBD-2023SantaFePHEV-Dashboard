"""Fast loop of a few items for byte/signal correlation. Usage: corr_log.py OUT.jsonl seconds"""
import sys, json, time
from elm import ELM
out, dur = sys.argv[1], float(sys.argv[2])
items = [('7E0','010C'),('7E1','2201A0'),('7E0','010C'),('7E4','220101'),('7E0','010C'),('7E6','2201A0'),('7E0','010C'),('7E1','2201A1'),('7E0','010C'),('7E5','220200')]
e = ELM(); e.init(); e.cmd('ATST32')
f = open(out, 'a'); t0 = time.time(); n = 0
while time.time() - t0 < dur:
    for tx, req in items:
        p = e.query(tx, req)
        f.write(json.dumps({'t': time.time(), 'tx': tx, 'req': req, 'hex': p.hex() if p else None}) + '\n'); n += 1
    f.flush()
print('records', n)
