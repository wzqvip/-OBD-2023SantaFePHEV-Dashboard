"""Read every DID in scan_static.json N times and diff against the static (engine-off) values.
Usage: snapshot_dids.py OUT.json [rounds=3]"""
import sys, json, time
from elm import ELM
out = sys.argv[1]; rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 3
static = json.load(open('scan_static.json'))
e = ELM(); e.init(); e.cmd('ATST32')
res = {k: [] for k in static}
for r in range(rounds):
    for k in static:
        tx, did = k.split(':')
        p = e.query(tx, '22' + did)
        res[k].append(p.hex() if p else None)
    print('round', r, 'done', flush=True)
json.dump({'t': time.time(), 'static': static, 'live': res}, open(out, 'w'), indent=1)
for k, s in static.items():
    vals = [v for v in res[k] if v]
    if not vals: print(k, 'NO RESPONSE'); continue
    sb = bytes.fromhex(s)
    diff = sorted({i for v in vals for i, (a, b) in enumerate(zip(bytes.fromhex(v), sb)) if a != b})
    moving = sorted({i for v in vals for i, (a, b) in enumerate(zip(bytes.fromhex(v), bytes.fromhex(vals[0]))) if a != b})
    if diff or moving:
        lv = bytes.fromhex(vals[-1])
        print(k, 'changed', [(i, '%02x>%02x' % (sb[i], lv[i])) for i in diff][:24], 'moving', moving[:24])
