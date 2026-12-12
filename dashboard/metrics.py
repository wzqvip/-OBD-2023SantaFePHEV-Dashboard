"""Derived values (power, consumption) and rolling averages. Pure logic, no I/O."""
import math
import collections

from signals import BATTERY_KWH, SELECTOR

GASOLINE_G_PER_L = 745.0
L_PER_GAL = 3.78541
KM_PER_MI = 1.609344
STOICH_AFR = 14.7
DEFAULT_REF_TORQUE = 350.0      # PID 0163 on this car reports 350 Nm


class Metrics:
    WINDOWS = {"30s": 30, "5min": 300}

    def __init__(self):
        self.hist = collections.deque()      # (t, d_mi, d_gal, d_kwh_out, ev_mi)
        self.trip = dict(mi=0.0, gal=0.0, kwh_out=0.0, kwh_regen=0.0, ev_mi=0.0, t0=None)
        self.last_t = None

    FRESH_S = 10

    def compute(self, s, now, ts=None):
        """s: latest decoded signals, ts: their timestamps. Stale inputs (> FRESH_S) are ignored."""
        if ts is not None:
            s = {k: v for k, v in s.items() if now - ts.get(k, now) <= self.FRESH_S
                 or k in ("soh", "ref_torque_nm", "fuel_pct", "baro_kpa")}
        m = {}
        eng, mot = s.get("eng_rpm"), s.get("mot_rpm")
        if eng is not None and mot is not None:
            m["clutch"] = eng > 500 and abs(eng - mot) < max(60, 0.03 * mot)
            m["engine_on"] = eng > 300
        if "selector" in s:
            sel = SELECTOR.get(s["selector"], "?")
            g = s.get("gear_cur") or 0
            m["gear"] = sel + (str(g) if sel in ("D", "M") and g else "")
        if s.get("map_kpa") is not None:
            m["boost_bar"] = (s["map_kpa"] - (s.get("baro_kpa") or 101)) / 100

        # battery
        v, a = s.get("batt_v"), s.get("batt_a")
        if v is not None and a is not None:
            m["batt_kw"] = v * a / 1000                # + discharge (drive), - charge (regen/engine)
            m["motor_kw_est"] = m["batt_kw"]           # approximation until MCU torque is decoded
        if s.get("soc") is not None:
            soh = s.get("soh") or 100
            m["batt_kwh_left"] = s["soc"] / 100 * BATTERY_KWH * soh / 100
        if s.get("cell_max_v") and s.get("cell_min_v"):
            m["cell_delta_mv"] = round((s["cell_max_v"] - s["cell_min_v"]) * 1000)

        # engine power from PID 0162 actual torque % x 0163 reference torque
        if eng is not None and s.get("eng_torque_pct") is not None:
            tq = s["eng_torque_pct"] / 100 * (s.get("ref_torque_nm") or DEFAULT_REF_TORQUE)
            m["eng_torque_nm"] = tq if eng > 300 else 0
            m["eng_kw"] = max(0.0, tq * eng * 2 * math.pi / 60 / 1000) if eng > 300 else 0.0

        # who is generating? clutch open + engine running + battery charging => only the HSG can
        # be turning engine power into electricity (the main motor is decoupled from the engine).
        bkw0 = m.get("batt_kw")
        pedal = s.get("tcm_accel_pct", s.get("accel_pct"))
        kmh = s.get("speed_kmh") or 0
        m["gen_src"] = None
        if bkw0 is not None and bkw0 < -0.5:
            if not m.get("engine_on"):
                m["gen_src"] = "regen"
            elif m.get("clutch"):
                m["gen_src"] = "main"               # engine drives the main motor as generator
            elif kmh < 3 or (pedal is not None and pedal > 2):
                m["gen_src"] = "hsg"                # engine decoupled, not coasting: only HSG can charge
            else:
                m["gen_src"] = "regen"              # coasting/braking: main motor regen (HSG may add)
        er, ekw = s.get("eng_rpm"), m.get("eng_kw")
        m["sweet"] = bool(m.get("engine_on") and er and 2000 <= er <= 2800 and ekw and 30 <= ekw <= 45)

        # fuel flow from MAF and commanded equivalence ratio
        gph = 0.0 if m.get("engine_on") is False else None
        if m.get("engine_on") and s.get("maf_gs") is not None:
            lam = s.get("lambda_cmd") or 1.0
            gs_fuel = s["maf_gs"] / (STOICH_AFR * lam)
            gph = gs_fuel * 3600 / GASOLINE_G_PER_L / L_PER_GAL
        m["fuel_gph"] = gph

        mph = (s.get("speed_kmh") or 0) / KM_PER_MI
        m["speed_mph"] = mph
        m["inst_mpg"] = mph / gph if gph and gph > 0.02 and mph > 1 else None
        bkw = m.get("batt_kw")
        m["inst_mi_kwh"] = mph / bkw if bkw and bkw > 0.5 and mph > 1 else None

        # integrate
        if self.last_t is not None and 0 < now - self.last_t < 5:
            dt = now - self.last_t
            d_mi = mph * dt / 3600
            d_gal = (gph or 0) * dt / 3600     # unknown flow (stale MAF) counts as 0
            d_kwh = (bkw or 0) * dt / 3600
            ev = d_mi if not m.get("engine_on") else 0.0
            self.hist.append((now, d_mi, d_gal, d_kwh, ev))
            tr = self.trip
            tr["t0"] = tr["t0"] or now
            tr["mi"] += d_mi
            tr["gal"] += d_gal
            tr["ev_mi"] += ev
            if d_kwh >= 0:
                tr["kwh_out"] += d_kwh
            else:
                tr["kwh_regen"] -= d_kwh
        self.last_t = now
        while self.hist and now - self.hist[0][0] > max(self.WINDOWS.values()):
            self.hist.popleft()

        for name, span in self.WINDOWS.items():
            rows = [h for h in self.hist if now - h[0] <= span]
            mi = sum(r[1] for r in rows)
            gal = sum(r[2] for r in rows)
            kwh = sum(r[3] for r in rows)
            m["avg_mpg_" + name] = mi / gal if gal > 1e-4 else None
            m["avg_mi_kwh_" + name] = mi / kwh if kwh > 1e-3 else None
            m["ev_only_" + name] = gal <= 1e-4 and mi > 0.01

        tr = self.trip
        net_kwh = tr["kwh_out"] - tr["kwh_regen"]
        m["trip"] = {
            "mi": tr["mi"], "gal": tr["gal"], "kwh_out": tr["kwh_out"], "kwh_regen": tr["kwh_regen"],
            "mpg": tr["mi"] / tr["gal"] if tr["gal"] > 1e-4 else None,
            "mi_kwh": tr["mi"] / net_kwh if net_kwh > 1e-3 else None,
            "ev_pct": 100 * tr["ev_mi"] / tr["mi"] if tr["mi"] > 0.01 else None,
            "minutes": (now - tr["t0"]) / 60 if tr["t0"] else 0,
        }
        return m

    def reset_trip(self):
        self.trip = dict(mi=0.0, gal=0.0, kwh_out=0.0, kwh_regen=0.0, ev_mi=0.0, t0=None)
        self.hist.clear()
