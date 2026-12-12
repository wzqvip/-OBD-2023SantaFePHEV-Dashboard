"""comma4 data bridge – runs ON the comma device, read-only.

Subscribes to openpilot cereal topics plus raw CAN, decodes the signals the
dashboard needs, and serves them over HTTP/WebSocket for any client
(laptop browser, Android, ESP32):

  GET /state      -> latest JSON snapshot
  GET /ws         -> WebSocket, pushes the snapshot at ~10 Hz
  GET /can        -> every CAN id seen recently (bus, hz, last bytes, DBC decode) – discovery
  GET /can.csv?secs=N   (not implemented; use tools/comma_can_dump.py)

Start:  PYTHONPATH=/data/openpilot /usr/local/venv/bin/python /data/obd_bridge/bridge.py [port=8765]
It never sends anything on the CAN bus.
"""
import asyncio, json, sys, time, collections, threading
import cereal.messaging as messaging
from opendbc.can.dbc import DBC
from aiohttp import web

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
HZ = 10
DBC_NAME = "hyundai_can_generated"

# Raw CAN messages (bus 0) whose signals we expose, with a short alias map.
CAN_SIGNALS = {
    "TPMS11": {"PRESSURE_FL": "tpms_fl", "PRESSURE_FR": "tpms_fr", "PRESSURE_RL": "tpms_rl",
               "PRESSURE_RR": "tpms_rr", "UNIT": "tpms_unit", "TPMS_W_LAMP": "tpms_warn"},
    "WHL_SPD11": {"WHL_SPD_FL": "whl_fl", "WHL_SPD_FR": "whl_fr", "WHL_SPD_RL": "whl_rl", "WHL_SPD_RR": "whl_rr"},
    "CLU12": {"CF_Clu_Odometer": "odometer_km"},
    "CLU13": {"CF_Clu_DTE": "range_km", "CF_Clu_AvgFCI": "avg_fuel_cons", "CF_Clu_AvgFCU": "avg_fuel_unit"},
    "CGW1": {"CF_Gway_IGNSw": "ign", "CF_Gway_DrvDrSw": "door_fl", "CF_Gway_AstDrSw": "door_fr",
             "CF_Gway_TrunkTgSw": "trunk", "CF_Gway_HoodSw": "hood", "CF_Gway_HeadLampLow": "lamp_low",
             "CF_Gway_HeadLampHigh": "lamp_high", "CF_Gway_DrvSeatBeltSw": "belt_driver"},
    "_4WD11": {"AUTO_ACT": "awd_auto", "LOCK_ACT": "awd_lock", "CLU_DUTY": "awd_clutch_duty"},
    "E_EMS11": {"Accel_Pedal_Pos": "accel_pedal", "Brake_Pedal_Pos": "brake_pedal"},
    "TCS13": {"aBasis": "a_basis", "BrakeLight": "brake_light", "DriverBraking": "driver_braking"},
    "ESP12": {"LAT_ACCEL": "lat_accel", "LONG_ACCEL": "long_accel", "YAW_RATE": "yaw_rate"},
    "EPB11": {"EPB_I_LAMP": "epb_lamp"},
}


def decoder(msg):
    sigs = list(msg.sigs.values())

    def dec(data):
        data = bytes(data).ljust(8, b"\0")
        n = len(data)
        vl, vb = int.from_bytes(data, "little"), int.from_bytes(data, "big")
        out = {}
        for s in sigs:
            if s.is_little_endian:
                raw = (vl >> s.start_bit) & ((1 << s.size) - 1)
            else:
                pos = (n - 1 - s.lsb // 8) * 8 + s.lsb % 8
                raw = (vb >> pos) & ((1 << s.size) - 1)
            if s.is_signed and raw & (1 << (s.size - 1)):
                raw -= 1 << s.size
            out[s.name] = round(raw * s.factor + s.offset, 4)
        return out
    return dec


class Bridge:
    def __init__(self):
        self.dbc = DBC(DBC_NAME)
        self.dec = {a: decoder(m) for a, m in self.dbc.msgs.items()}
        self.name2addr = {m.name: a for a, m in self.dbc.msgs.items()}
        self.watch = {self.name2addr[n]: (n, m) for n, m in CAN_SIGNALS.items() if n in self.name2addr}
        self.sm = messaging.SubMaster(["carState", "radarState", "selfdriveState", "liveTracks", "deviceState"])
        self.can_sock = messaging.sub_sock("can", conflate=False, timeout=0)
        self.raw = {}                       # (bus, addr) -> (t, bytes)
        self.counts = collections.Counter()
        self.count_t0 = time.time()
        self.can = {}                       # alias -> value
        self.can_t = {}                     # alias -> last update time
        self.clients = set()

    def sm_thread(self):
        # SubMaster must be serviced continuously: calling update(0) only at 10 Hz
        # starves the 100 Hz carState socket (stale/empty data). Tight loop here.
        while True:
            self.sm.update(20)

    def poll(self):
        now = time.time()
        for m in messaging.drain_sock(self.can_sock):
            for c in m.can:
                key = (c.src, c.address)
                self.raw[key] = (now, bytes(c.dat))
                self.counts[key] += 1
                if c.src == 0 and c.address in self.watch:
                    name, alias = self.watch[c.address]
                    vals = self.dec[c.address](c.dat)
                    for sig, a in alias.items():
                        self.can[a] = vals.get(sig)
                        self.can_t[a] = now

    def snapshot(self):
        sm, now = self.sm, time.time()
        cs, rs, ss, ds = sm["carState"], sm["radarState"], sm["selfdriveState"], sm["deviceState"]

        def lead(l):
            return {"status": l.status, "d": round(l.dRel, 2), "v_rel": round(l.vRel, 2),
                    "v_lead": round(l.vLead, 2), "y": round(l.yRel, 2), "radar": l.radar,
                    "prob": round(l.modelProb, 2)}
        state = {
            "t": now,
            "alive": {s: sm.alive[s] for s in sm.services},
            "car": {
                "v_ego": round(cs.vEgo, 3), "a_ego": round(cs.aEgo, 3),
                "gear": str(cs.gearShifter), "standstill": cs.standstill,
                "gas_pressed": cs.gasPressed, "brake_pressed": cs.brakePressed,
                "steer_deg": round(cs.steeringAngleDeg, 1), "steer_rate": round(cs.steeringRateDeg, 1),
                "steer_torque": cs.steeringTorque, "steer_pressed": cs.steeringPressed,
                "blinker_l": cs.leftBlinker, "blinker_r": cs.rightBlinker,
                "blindspot_l": cs.leftBlindspot, "blindspot_r": cs.rightBlindspot,
                "door_open": cs.doorOpen, "belt_unlatched": cs.seatbeltUnlatched,
                "parking_brake": cs.parkingBrake, "brake_hold": cs.brakeHoldActive,
                "esp_active": cs.espActive, "esp_disabled": cs.espDisabled,
                "stock_fcw": cs.stockFcw, "stock_aeb": cs.stockAeb,
                "cruise": {"enabled": cs.cruiseState.enabled, "available": cs.cruiseState.available,
                           "speed": round(cs.cruiseState.speed, 2), "standstill": cs.cruiseState.standstill,
                           "v_cruise_kph": cs.vCruise, "v_cruise_cluster_kph": cs.vCruiseCluster},
            },
            "radar": {"lead1": lead(rs.leadOne), "lead2": lead(rs.leadTwo),
                      "tracks": [{"id": p.trackId, "d": round(p.dRel, 1), "y": round(p.yRel, 1),
                                  "v_rel": round(p.vRel, 1)} for p in sm["liveTracks"].points][:32]},
            "op": {"state": str(ss.state), "enabled": ss.enabled, "active": ss.active,
                   "engageable": ss.engageable, "experimental": ss.experimentalMode,
                   "personality": str(ss.personality), "alert1": ss.alertText1, "alert2": ss.alertText2},
            "can": {k: v for k, v in self.can.items() if now - self.can_t[k] < 3},
            "device": {"started": ds.started, "temp_max": round(ds.maxTempC, 1)},
        }
        return state

    def can_table(self):
        now, dt = time.time(), max(time.time() - self.count_t0, 1e-3)
        rows = []
        for (bus, addr), (t, data) in sorted(self.raw.items()):
            msg = self.dbc.msgs.get(addr)
            rows.append({"bus": bus, "addr": hex(addr), "name": msg.name if msg else None,
                         "hz": round(self.counts[(bus, addr)] / dt, 1), "age": round(now - t, 2),
                         "data": data.hex(), "sigs": self.dec[addr](data) if msg and bus in (0, 2) else None})
        self.counts.clear()
        self.count_t0 = now
        return rows


B = Bridge()
threading.Thread(target=B.sm_thread, daemon=True).start()


async def loop_task(app):
    while True:
        B.poll()
        snap = json.dumps(B.snapshot())
        for ws in list(B.clients):
            try:
                await ws.send_str(snap)
            except Exception:
                B.clients.discard(ws)
        await asyncio.sleep(1 / HZ)


async def h_state(req):
    return web.json_response(B.snapshot(), headers={"Access-Control-Allow-Origin": "*"})


async def h_can(req):
    return web.json_response(B.can_table(), headers={"Access-Control-Allow-Origin": "*"})


async def h_ws(req):
    ws = web.WebSocketResponse(heartbeat=10)
    await ws.prepare(req)
    B.clients.add(ws)
    try:
        async for _ in ws:
            pass
    finally:
        B.clients.discard(ws)
    return ws


async def on_start(app):
    app["loop"] = asyncio.create_task(loop_task(app))


app = web.Application()
app.add_routes([web.get("/state", h_state), web.get("/can", h_can), web.get("/ws", h_ws)])
app.on_startup.append(on_start)
web.run_app(app, port=PORT, print=lambda *a: print("bridge on port", PORT, flush=True))
