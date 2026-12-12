# Data sources – what comes from OBD and what comes from CAN / comma

Rule: **use OBD first** (works with any ELM327, also on ESP32 / Android without comma);
use **CAN via comma4** only for what OBD can't give (ADAS, cruise, radar, body signals).

## Hardware paths

| Source | Link | Notes |
|---|---|---|
| OBD | WiFi ELM327 `192.168.0.10:35000` | request/response, ~5–15 queries/s total. Only ECUs 7E0–7E7 answer; body modules (7A0 BCM, 7D1 ABS, TPMS …) do not respond (gateway). |
| CAN | comma4 `10.240.4.171` (phone hotspot; `192.168.3.105` on home WiFi) (sunnypilot v2026.002.004, SSH user `comma`) | passive, full rate. Platform `HYUNDAI_SANTA_FE_PHEV_2022`, DBC `hyundai_can_generated`. openpilot already decodes much of it into cereal topics (`carState`, `radarState`, `selfdriveState`, `liveTracks`). |

Buses seen on comma: 0 = chassis/gateway CAN (no EMS/HCU/MCU frames), 1 = front radar (0x201–0x26F tracks),
2 = camera (LKAS11, HDA, MFC), 128/130 = panda-forwarded copies.

## Field → source map

### Drive page
| Field | Source | Where |
|---|---|---|
| Engine RPM | OBD | 010C (ECM 7E8) |
| Vehicle speed | OBD | 010D; CAN fallback `carState.vEgo` |
| Motor RPM / motor power | OBD (TBD) | MCU 7E3 / HCU 7E2 DIDs – scan in progress |
| HV battery SOC | OBD | BMS 7E4 220101 b[7]/2, display SOC 220105 b[34]/2 |
| HV power = V × I | OBD | BMS 220101 voltage b[15..16], current b[13..14] |
| Fuel level | OBD | 012F |
| Fuel rate (L/h) | OBD | 015E (NO DATA when engine off) or calc from MAF 0110 |
| Electric consumption | OBD derived | HV power / speed |
| Gear | CAN | `carState.gearShifter`; OBD fallback TCM 7E1 |
| Coolant temp | OBD | 0105 |
| Range (DTE) | CAN | CLU13 `CF_Clu_DTE` |
| Cruise set speed / state | CAN | `carState.cruiseState`, `vCruiseCluster` |
| Lead distance / rel. speed | CAN | `radarState.leadOne.dRel / vRel` |
| openpilot engaged / alerts | CAN | `selfdriveState` |
| Blinkers, blind spot | CAN | `carState.leftBlinker / leftBlindspot` |
| Steering angle | CAN | `carState.steeringAngleDeg` |

### Battery page (all OBD, BMS 7E4)
SOC, SOH (220105 b[28..29]/10), pack V/I/power, 96 cell voltages (220102–04),
max/min cell + number, deviation, module temps B01–B04, inlet temp, cumulative
charge/discharge Ah/kWh, operating time, AC charge energy & count (220111),
available charge/discharge power (formula to verify).

### Vehicle page
| Field | Source | Where |
|---|---|---|
| Tire pressure ×4 | CAN | TPMS11 0x593 (255 = not yet received; needs driving) |
| Wheel speeds ×4 | CAN | WHL_SPD11 0x386 (OBD ABS unreachable) |
| Odometer | CAN | CLU12 `CF_Clu_Odometer` (km) |
| Doors / seatbelt / lights / wipers | CAN | CGW1 0x541 |
| 12 V voltage | OBD | ATRV / 0142 |
| Ambient temp | OBD | 0146 |
| Intake air temp, MAP, load, throttle | OBD | 010F, 010B, 0104, 0111 |
| ATF temp | OBD (TCM 7E1, TBD) | scan in progress |
| 4WD mode / clutch | CAN | _4WD11 0x428 |
