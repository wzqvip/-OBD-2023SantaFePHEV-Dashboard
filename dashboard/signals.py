"""Signal decoding for the 2023 Santa Fe PHEV (TM) over OBD (ELM327).

Byte indices b[n] count from the positive-response SID byte (0x62 / 0x41), as in docs/pid_notes.md.
Every decoder takes the raw payload bytes and returns {signal_name: value}.
Keep this file free of I/O so it can be ported (ESP32 / Android) as-is.
"""

BATTERY_KWH = 13.8          # nominal pack energy (Hyundai EU technical data)
ENGINE_MAX_KW = 132         # 180 hp @ 5500 rpm
MOTOR_MAX_KW = 67           # 67 kW / 304 Nm (EU sheet says 72 kW)

SELECTOR = {0: "P", 11: "P", 5: "D", 8: "D", 6: "N", 9: "N", 7: "R", 10: "R", 12: "M"}


def u8(b, i): return b[i]
def s8(b, i): return b[i] - 256 if b[i] > 127 else b[i]
def u16(b, i): return b[i] * 256 + b[i + 1]
def s16(b, i):
    v = u16(b, i)
    return v - 65536 if v > 32767 else v


def _tcm_01a0(b):
    if len(b) < 18:
        return {}
    return {
        "eng_rpm": u16(b, 7) / 4,
        "mot_rpm": u16(b, 12) / 4,          # transmission input shaft = motor (TMED)
        "gear_code": b[17],
        "atf_temp": b[16] - 40,             # OBDb: ATF temperature
        "tcm_speed_kmh": b[9],
        "tcm_accel_pct": b[11] * 100 / 255,     # OBDb: relative accelerator pedal
        "gear_cur": b[24],                  # OBDb: current gear (0 = none / P,N)
        "gear_cmd": b[25],
        "selector": b[23],                  # 0/11 P, 5/8 D, 6/9 N, 7/10 R, 12 manual
    }


def _bms_0101(b):
    if len(b) < 53:
        return {}
    return {
        "soc": b[7] / 2,
        "chg_limit_kw": u16(b, 8) / 100,    # unverified scaling
        "dis_limit_kw": u16(b, 10) / 100,   # unverified scaling
        "batt_a": s16(b, 13) / 10,          # + discharge, - charge
        "batt_v": u16(b, 15) / 10,
        "batt_tmax": s8(b, 17),
        "batt_tmin": s8(b, 18),
        "batt_mod_t": [s8(b, i) for i in range(19, 23)],
        "cell_max_v": b[26] * 0.02,
        "cell_max_no": b[27],
        "cell_min_v": b[28] * 0.02,
        "cell_min_no": b[29],
        "aux_v": b[32] / 10,
        "cum_chg_ah": int.from_bytes(b[33:37], "big") / 10,
        "cum_dis_ah": int.from_bytes(b[37:41], "big") / 10,
        "cum_chg_kwh": int.from_bytes(b[41:45], "big") / 10,
        "cum_dis_kwh": int.from_bytes(b[45:49], "big") / 10,
        "op_time_h": int.from_bytes(b[49:53], "big") / 3600,
    }


def _cells(offset):
    def dec(b):
        if len(b) < 39:
            return {}
        return {"cells_%d" % offset: [round(b[i] * 0.02, 2) for i in range(7, 39)]}
    return dec


def _bms_0105(b):
    if len(b) < 35:
        return {}
    return {"soh": u16(b, 28) / 10, "soc_disp": b[34] / 2}


def _bms_0106(b):
    return {"batt_inlet_t": s8(b, 7)} if len(b) > 7 else {}


def _bms_0111(b):
    if len(b) < 20:
        return {}
    return {"charge_count": b[11], "ac_charged_kwh": u16(b, 18)}


def _wheels(b):
    if len(b) < 18:
        return {}
    return {"wheel_fl": b[14], "wheel_fr": b[15], "wheel_rl": b[16], "wheel_rr": b[17]}


# mode 01 PIDs: payload = 41 PID A B ...
def _m01(fn, n=1):
    def dec(b):
        if len(b) < 2 + n:
            return {}
        return fn(b[2:2 + n])
    return dec


MODE01 = {
    "010D": _m01(lambda d: {"speed_kmh": d[0]}),
    "0110": _m01(lambda d: {"maf_gs": (d[0] * 256 + d[1]) / 100}, 2),
    "0144": _m01(lambda d: {"lambda_cmd": (d[0] * 256 + d[1]) * 2 / 65536}, 2),
    "0162": _m01(lambda d: {"eng_torque_pct": d[0] - 125}),
    "0163": _m01(lambda d: {"ref_torque_nm": d[0] * 256 + d[1]}, 2),
    "0105": _m01(lambda d: {"coolant_t": d[0] - 40}),
    "010F": _m01(lambda d: {"intake_t": d[0] - 40}),
    "0146": _m01(lambda d: {"ambient_t": d[0] - 40}),
    "012F": _m01(lambda d: {"fuel_pct": d[0] * 100 / 255}),
    "0142": _m01(lambda d: {"ecu_v": (d[0] * 256 + d[1]) / 1000}, 2),
    "013C": _m01(lambda d: {"cat_t": (d[0] * 256 + d[1]) / 10 - 40}, 2),
    "0149": _m01(lambda d: {"accel_pct": d[0] * 100 / 255}),
    "0104": _m01(lambda d: {"eng_load": d[0] * 100 / 255}),
    "010B": _m01(lambda d: {"map_kpa": d[0]}),
    "0133": _m01(lambda d: {"baro_kpa": d[0]}),
    "010C": _m01(lambda d: {"obd_rpm": (d[0] * 256 + d[1]) / 4}, 2),
}

UDS = {
    ("7E1", "2201A0"): _tcm_01a0,
    ("7E4", "220101"): _bms_0101,
    ("7E4", "220102"): _cells(1),
    ("7E4", "220103"): _cells(33),
    ("7E4", "220104"): _cells(65),
    ("7E4", "220105"): _bms_0105,
    ("7E4", "220106"): _bms_0106,
    ("7E4", "220111"): _bms_0111,
    ("7E7", "22C101"): _wheels,
}


def decode(tx, req, payload):
    """Decode one response. Mode-01 PIDs are accepted from 7DF or 7E0."""
    try:
        if req in MODE01 and payload[:1] == b"\x41":
            return MODE01[req](payload)
        fn = UDS.get((tx, req))
        if fn and payload[:1] == b"\x62":
            return fn(payload)
    except (IndexError, ValueError):
        pass
    return {}


# --- polling plan (one ELM327 answers ~4 requests/s) ---
FAST = [("7E1", "2201A0"), ("7E4", "220101"), ("7E0", "010D"), ("7E0", "0110"), ("7E0", "0162"),
        ("7E0", "0104"), ("7E0", "010B")]
MEDIUM = [("7E0", "0144"), ("7E0", "0105"), ("7E0", "010F"), ("7E0", "012F"), ("7E0", "0149"),
          ("7E4", "220105"), ("7E4", "220106"), ("7E0", "0146"), ("7E0", "0142"), ("7E7", "22C101"),
          ("7E0", "013C"), ("7E0", "0163"), ("7E4", "220111"), ("7E0", "0133")]
PAGE_EXTRA = {
    "battery": [("7E4", "220102"), ("7E4", "220103"), ("7E4", "220104")],
}
