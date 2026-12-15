"""Build OBDb-style test case YAMLs from our captured responses.

Usage: python gen.py <project_root> <ws_repo_root> <out_dir> [signalset_json]
Decodes every response with the OBDb decoder (tests/schemas) against the given signalset, so
expected_values are exactly what the signalset produces.
"""
import json, os, sys

PROJ, WS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
SIGSET = sys.argv[4] if len(sys.argv) > 4 else os.path.join(WS, 'signalsets', 'v3', 'default.json')
sys.path.insert(0, os.path.join(WS, 'tests', 'schemas', 'python'))
from can.signals import SignalSet  # noqa: E402
from can.command_registry import decode_obd_response  # noqa: E402
from vin import contains_vin  # noqa: E402

LOGS = os.path.join(PROJ, 'tools', 'logs')
signalset = SignalSet.from_json(open(SIGSET, encoding='utf-8').read())
os.makedirs(OUT, exist_ok=True)


def frame(rx, payload_hex):
    p = bytes.fromhex(payload_hex)
    if len(p) <= 7:
        return [rx + '%02X' % len(p) + p.hex().upper()]
    lines = [rx + '1%03X' % len(p) + p[:6].hex().upper()]
    rest, seq = p[6:], 1
    while rest:
        chunk = rest[:7].ljust(7, b'\xaa')
        lines.append(rx + '2%X' % (seq % 16) + chunk.hex().upper())
        rest, seq = rest[7:], seq + 1
    return lines


def fmt(v):
    if isinstance(v, float):
        v = round(v, 6)
        if v.is_integer():
            return str(int(v))
        return repr(v)
    return str(v)


def decode(resp, only=None):
    vals = decode_obd_response(signalset, resp)
    out = {}
    for k, v in vals.items():
        if v is None:
            continue
        if only and not any(k.startswith(p) for p in only):
            continue
        out[k] = v
    return out


def write(command_id, rx, payloads, only=None, fname=None):
    cases = []
    for ph in payloads:
        resp = '\n'.join(frame(rx, ph))
        assert not contains_vin(resp), 'VIN-like data in ' + command_id
        vals = decode(resp, only)
        assert vals, 'nothing decoded for ' + command_id + ' ' + ph
        cases.append((vals, resp))
    text = ['command_id: ' + command_id, 'test_cases:']
    for vals, resp in cases:
        text.append('- expected_values:')
        for k in sorted(vals):
            text.append('    %s: %s' % (k, fmt(vals[k])))
        text.append('  response: |-')
        text += ['    ' + l for l in resp.split('\n')]
    name = fname or (command_id.replace('|', '+') + '.yaml')
    open(os.path.join(OUT, name), 'w', encoding='utf-8', newline='\n').write('\n'.join(text) + '\n')
    return cases


def load(files):
    rows = []
    for f in files:
        for line in open(os.path.join(LOGS, f), encoding='utf-8'):
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    return rows


static = json.load(open(os.path.join(PROJ, 'tools', 'scan_static.json')))
drive = load(['drive_20261212_122203.jsonl', 'drive_20261212_124224.jsonl'])
corr = load(['corr_idle_engine.jsonl'])


def u16(b, i):
    return int.from_bytes(b[i:i + 2], 'big')


# ---- 7E1 2201A0 (TCM) ------------------------------------------------------------------
tcm = [r for r in drive + corr if r['tx'] == '7E1' and r['req'] == '2201A0' and r['hex'].startswith('6201a0')]
picks, want = [static['7E1:01A0']], []
def first(pred):
    for r in tcm:
        b = bytes.fromhex(r['hex'])
        if pred(b) and r['hex'] not in picks:
            return r['hex']
# EV creep: engine off, selector D, input shaft turning
want.append(lambda b: b[23] == 5 and u16(b, 7) == 0 and u16(b, 12) > 2000 and b[9] < 25)
# engine running, clutch open (engine RPM != input shaft), low speed (from corr log)
want.append(lambda b: u16(b, 7) > 4000 and abs(u16(b, 7) - u16(b, 12)) > 1200 and b[9] > 10)
want += [lambda b, g=g: b[24] == g and u16(b, 7) > 0 and b[9] > 10 for g in (1, 2, 3, 4, 5, 6)]
# selector value 12 (manual / paddle mode)
want.append(lambda b: b[23] == 12)
for w in want:
    h = first(w)
    if h:
        picks.append(h)
write('7E1.7E9.2201A0', '7E9', picks)

# ---- 7E4 220111 (BMS charge counters) -----------------------------------------------------
c111 = [static['7E4:0111']]
for r in drive:
    if r['req'] == '220111' and r['hex'].startswith('620111') and r['hex'] not in c111:
        c111.append(r['hex'])
        break
write('7E4.7EC.220111', '7EC', c111)

# ---- 7E4 220106 (BMS temps / fan) - held back, values plausible only -------------------------
c106, seen = [static['7E4:0106']], set()
for r in drive:
    if r['req'] == '220106' and r['hex'].startswith('620106'):
        b = bytes.fromhex(r['hex'])
        key = (b[15], b[23] // 4)
        if key not in seen and r['hex'] not in c106:
            seen.add(key)
            c106.append(r['hex'])
write('7E4.7EC.220106|fc=1', '7EC', c106[:4])

# ---- 7E4 220101 / 220104 for the signalset patch (only if a patched signalset is given) -------
if len(sys.argv) > 4:
    b101 = [static['7E4:0101']]
    cands = [r['hex'] for r in drive + corr if r['req'] == '220101' and r['hex'].startswith('620101')]
    def cur(h):
        b = bytes.fromhex(h); x = u16(b, 13)
        return (x - 65536 if x > 32767 else x) / 10
    cands.sort(key=cur)
    b101 += [cands[0], cands[len(cands) // 2], cands[-1]]
    write('7E4.7EC.220101|fc=1', '7EC', b101, fname='NEW_CASES_7E4.7EC.220101+fc=1.yaml')
    b104 = [static['7E4:0104']]
    for r in drive:
        if r['req'] == '220104' and r['hex'].startswith('620104') and len(set(r['hex'][14:])) >= 3:
            b104.append(r['hex'])
            break
    write('7E4.7EC.220104|fc=1', '7EC', b104, fname='NEW_CASES_7E4.7EC.220104+fc=1.yaml')
print('ok')
