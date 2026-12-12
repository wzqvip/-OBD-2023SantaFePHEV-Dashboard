"""Fast loop of a few items for byte/signal correlation (keeps truncated long replies).
Usage: corr_log.py OUT.jsonl seconds [TX:REQ ...]
Default items: references (engine/motor rpm via TCM, BMS power) interleaved with HCU/MCU DIDs."""
import sys, json, time
from elm import ELM
out, dur = sys.argv[1], float(sys.argv[2])
REF = [('7E1', '2201A0'), ('7E4', '220101')]
items = [tuple(a.split(':')) for a in sys.argv[3:]] or \
    [('7E2', '22E003'), ('7E2', '22E004'), ('7E3', '22E001'), ('7E3', '22E002'), ('7E3', '22E003'),
     ('7E3', '22E005'), ('7E3', '22E007'), ('7E3', '22E010'), ('7E2', '22E0F2'), ('7E7', '22C101')]
e = ELM(); e.init(); e.cmd('ATSTC8')
f = open(out, 'a'); t0 = time.time(); n = 0; i = 0
while time.time() - t0 < dur:
    for tx, req in REF + [items[i % len(items)], items[(i + 1) % len(items)]]:
        p = e.query(tx, req, partial=True)
        rec = {'t': round(time.time(), 3), 'tx': tx, 'req': req, 'hex': p.hex() if p is not None else None}
        if getattr(p, 'total', None): rec['total'] = p.total
        f.write(json.dumps(rec) + '\n'); n += 1
    i += 2; f.flush()
print('records', n)
