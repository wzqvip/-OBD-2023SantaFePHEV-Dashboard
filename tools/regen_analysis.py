"""Estimate regen vs friction braking from an OBD drive log (no brake sensor on OBD).
Needed braking power = m*(-a)*v - drag power; regen = battery charge power / eta (while engine decoupled).
Usage: regen_analysis.py [log.jsonl]"""
import json, glob, sys
f = sys.argv[1] if len(sys.argv) > 1 else sorted(glob.glob('logs/drive_*.jsonl'))[-1]
M, G, RHO, CDA, CRR, ETA = 2150.0, 9.81, 1.2, 0.95, 0.012, 0.85   # kg (car+driver), ..., motor+inverter eff.
def u(b, i): return b[i] * 256 + b[i + 1]
def s(b, i): v = u(b, i); return v - 65536 if v > 32767 else v
spd, bat, tcm = [], [], []
for l in open(f):
    r = json.loads(l); h = r['hex']
    if not h: continue
    b = bytes.fromhex(h)
    if r['req'] == '010D' and h.startswith('410d'): spd.append((r['t'], b[2] / 3.6))
    elif r['req'] == '220101' and h.startswith('62'): bat.append((r['t'], s(b, 13) / 10 * u(b, 15) / 10 / 1000))
    elif r['req'] == '2201A0' and h.startswith('62'): tcm.append((r['t'], u(b, 7) / 4, u(b, 12) / 4))
def near(lst, t):
    return min(lst, key=lambda x: abs(x[0] - t))
ev = []
for (t1, v1), (t2, v2) in zip(spd, spd[1:]):
    dt = t2 - t1
    if not 0.5 < dt < 4: continue
    a = (v2 - v1) / dt; v = (v1 + v2) / 2
    if a > -0.3 or v < 2: continue
    tm = (t1 + t2) / 2
    _, eng, mot = near(tcm, tm)
    coupled = eng > 500 and abs(eng - mot) < 80            # engine clutch closed -> engine braking/charging mixes in
    drag = (0.5 * RHO * CDA * v ** 2 + CRR * M * G) * v / 1000
    need = M * (-a) * v / 1000 - drag                      # kW the brakes (regen+friction) must absorb
    regen = max(0.0, -near(bat, tm)[1]) / ETA              # kW at the wheels from battery charge
    ev.append((tm, v * 3.6, a, need, regen, coupled))
t0 = spd[0][0]
print(f, 'decel samples', len(ev))
print('   t   km/h  decel(g)  need_kW  regen_kW  friction_kW  coupled')
for tm, kmh, a, need, regen, c in ev:
    print('%5.0f %5.0f %8.2f %8.1f %8.1f %10.1f   %s' % (tm - t0, kmh, -a / G, need, regen, max(0, need - regen), 'Y' if c else ''))
dec = [e for e in ev if not e[5] and e[3] > 2]
if dec:
    print('\nengine-decoupled events:', len(dec))
    for lo, hi in ((0, .1), (.1, .15), (.15, .2), (.2, .3), (.3, 1)):
        g = [e for e in dec if lo <= -e[2] / G < hi]
        if g:
            print('decel %.2f-%.2f g: n=%2d  mean need %5.1f kW  mean regen %5.1f kW  regen share %3.0f%%' % (
                lo, hi, len(g), sum(e[3] for e in g) / len(g), sum(e[4] for e in g) / len(g),
                100 * sum(min(e[4], e[3]) for e in g) / max(1e-6, sum(e[3] for e in g))))
    print('max regen seen %.1f kW (wheel)  %.1f kW (battery)' % (max(e[4] for e in ev), max(e[4] for e in ev) * ETA))
