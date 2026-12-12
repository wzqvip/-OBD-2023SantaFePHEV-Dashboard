"""Brake blending analysis: comma CAN (pedal stroke, master-cyl pressure, decel) + OBD BMS power.
Usage: brake_blend.py comma_brake.csv drive.jsonl"""
import csv, json, sys, bisect
cf, of = sys.argv[1], sys.argv[2]
M, RHO, CDA, CRR, G = 2150.0, 1.2, 0.95, 0.012, 9.81
rows = [{k: float(v) if v not in ('', None) and k != 'gear' else v for k, v in r.items()} for r in csv.DictReader(open(cf))]
def u(b, i): return b[i] * 256 + b[i + 1]
def s(b, i): v = u(b, i); return v - 65536 if v > 32767 else v
bt, bp = [], []
eng = []
for l in open(of):
    r = json.loads(l); h = r['hex']
    if not h: continue
    b = bytes.fromhex(h)
    if r['req'] == '220101' and h.startswith('62'):
        bt.append(r['t']); bp.append(s(b, 13) / 10 * u(b, 15) / 10 / 1000)
    elif r['req'] == '2201A0' and h.startswith('62'):
        eng.append((r['t'], u(b, 7) / 4, u(b, 12) / 4))
def bat(t):
    i = bisect.bisect(bt, t)
    if i == 0 or i >= len(bt) or bt[i] - bt[i - 1] > 6: return None
    w = (t - bt[i - 1]) / (bt[i] - bt[i - 1]); return bp[i - 1] * (1 - w) + bp[i] * w
et = [e[0] for e in eng]
def coupled(t):
    i = min(max(bisect.bisect(et, t) - 1, 0), len(eng) - 1); _, e, m = eng[i]
    return e > 500 and abs(e - m) < 80
# per-sample table while braking
pts = []
for r in rows:
    if r['brakePressed'] != 1 or r['vEgo'] < 1: continue
    v = r['vEgo']; drag_a = (0.5 * RHO * CDA * v * v + CRR * M * G) / M
    brake_a = -r['aEgo'] - drag_a                      # decel the brakes (regen+friction) must provide
    p = bat(r['wall'])
    if p is None: continue
    regen_w = max(0, -p) / 0.85                        # kW at wheels
    need = M * max(0, brake_a) * v / 1000
    pts.append(dict(t=r['wall'], v=v * 3.6, a=brake_a / G, pres=r['ESP12.CYL_PRES'], stroke=r['AHB1.CR_Ahb_StDep_mm'],
                    pedal=r['E_EMS11.Brake_Pedal_Pos'], regen=regen_w, need=need, cpl=coupled(r['wall'])))
print('braking samples with OBD power:', len(pts))
print('\n-- by brake decel (engine decoupled) --')
print(' decel g     n   stroke_mm  pedal  cyl_pres  need_kW  regen_kW  share_regen  pres>1 %')
for lo, hi in ((0, .05), (.05, .1), (.1, .15), (.15, .2), (.2, .25), (.25, .3), (.3, .45)):
    g = [p for p in pts if lo <= p['a'] < hi and not p['cpl']]
    if not g: continue
    n = len(g); f = lambda k: sum(p[k] for p in g) / n
    sh = 100 * sum(min(p['regen'], p['need']) for p in g) / max(1e-6, sum(p['need'] for p in g))
    print('%.2f-%.2f %5d %9.1f %7.1f %8.2f %8.1f %8.1f %9.0f%% %8.0f%%' % (lo, hi, n, f('stroke'), f('pedal'), f('pres'), f('need'), f('regen'), sh, 100 * sum(p['pres'] > 1 for p in g) / n))
print('\n-- by pedal stroke (engine decoupled) --')
print(' stroke mm   n   decel_g  cyl_pres  regen_kW  need_kW')
for lo, hi in ((-3, 3), (3, 6), (6, 9), (9, 12), (12, 15), (15, 20), (20, 30), (30, 50)):
    g = [p for p in pts if lo <= p['stroke'] < hi and not p['cpl']]
    if not g: continue
    n = len(g); f = lambda k: sum(p[k] for p in g) / n
    print('%5.0f-%-4.0f %5d %8.3f %8.2f %8.1f %8.1f' % (lo, hi, n, f('a'), f('pres'), f('regen'), f('need')))
print('\n-- by speed: regen kW when pressure still ~0 (regen-only braking) --')
for lo, hi in ((0, 10), (10, 20), (20, 40), (40, 60), (60, 90), (90, 130)):
    g = [p for p in pts if lo <= p['v'] < hi and p['pres'] <= 1 and not p['cpl']]
    h = [p for p in pts if lo <= p['v'] < hi and p['pres'] > 1 and not p['cpl']]
    if g or h:
        mx = max((p['regen'] for p in g), default=0)
        print('%3d-%-3d km/h  regen-only n=%4d max regen %5.1f kW max decel %.2f g | with pressure n=%4d' % (
            lo, hi, len(g), mx, max((p['a'] for p in g), default=0), len(h)))
allr = max(p['regen'] for p in pts); print('\nmax regen during braking %.1f kW wheel (%.1f kW battery)' % (allr, allr * .85))
