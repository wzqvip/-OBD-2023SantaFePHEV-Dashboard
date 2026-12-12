# Santa Fe PHEV (TM PE 2023) – PID notes

Sources: direct reads with `tools/elm.py` (2026-12-12) and Car Scanner CSV logs
(2026-12-03, 2026-12-12). Byte index `b[n]` counts from the `62` response byte.

## BMS – request 7E4, response 7EC

### 220101 (62 bytes)
| bytes | meaning | formula | verified |
|---|---|---|---|
| b[7] | SOC BMS | /2 % | yes (matches OBD 015B) |
| b[8..9] | available charge power | /100 kW | Car Scanner 106 hp ≈ 79 kW? check |
| b[10..11] | available discharge power | /100 kW | check |
| b[13..14] | battery current | signed /10 A | plausible |
| b[15..16] | pack voltage | /10 V | yes (358 V, Car Scanner 372 V when charged more) |
| b[17] / b[18] | max / min module temp | °C signed | likely |
| b[19..22] | module temps B01–B04 | °C signed | Car Scanner shows 4 modules |
| b[26] / b[27] | max cell voltage / cell no. | ×0.02 V | yes |
| b[28] / b[29] | min cell voltage / cell no. | ×0.02 V | yes |
| b[32] | 12 V aux voltage | /10 V | plausible (13.6 V) |
| b[33..36] | cumulative charge current | /10 Ah | yes (≈6146–6341) |
| b[37..40] | cumulative discharge current | /10 Ah | yes |
| b[41..44] | cumulative energy charged | /10 kWh | yes (2195 → 2265) |
| b[45..48] | cumulative energy discharged | /10 kWh | yes |
| b[49..52] | operating time | s | yes (≈3758–3837 h) |

### 220102 / 220103 / 220104
Cell voltages 1–32, 33–64, 65–96: b[7..38] ×0.02 V. 96 cells in total.

### 220105
| bytes | meaning | formula |
|---|---|---|
| b[28..29] | SOH | /10 % (0x03E8 = 100.0) |
| b[34] | SOC display | /2 % (matches Car Scanner 57.5 %) |

### 220111
| b[18..19] | accumulated normal (AC) charging energy | kWh (0x0691 = 1681, matches) |
| b[11] | number of standard charges? | (0xFF = 255, matches) |

### Not yet located
Remaining energy (Wh), cell deviation, fan duty, WCS / PRA / coolant temps
(probably 220106 / 220107), motor RPM, HCU power, TPMS, TCM gear / ATF temp,
ABS wheel speeds.

## Standard OBD (7DF broadcast, ECM 7E8)
010C RPM, 010D speed, 0105 coolant, 012F fuel %, 015B hybrid SOC,
019A hybrid battery V / A, 0142 module voltage, 0146 ambient, 015E fuel rate (NO DATA when engine off).

## Car Scanner profile observations
* No motor RPM / motor power, no TPMS, no fuel-flow L/h beyond standard OBD.
* [VMCU] 12 V values are garbage (SoC 128 %, temp 15060 °C) – wrong formulas for this car.
* "CALC … 58/72/77 kWh" and DC fast charge estimates are EV-template leftovers.
* Usable: BMS (above), [TCM] gear / ATF temp / selector, [ABS] 4 wheel speeds, misfires.

## Static UDS scan (2026-12-12, car ON, parked) – `tools/scan_static.json`
Ranges scanned on 7E0–7E7: 0100-02FF, E000-E0FF, B000-B0FF, C000-C0FF (7E4: 0100-02FF, E000-E0FF).
Only 11-bit ECUs 7E0–7E7 answer at all (address sweep 700–7FF, 29-bit and 250k tried).

| ECU | id (F190 / guess) | readable DIDs |
|---|---|---|
| 7E0 | ECM (returns VIN) | E02A; E042-E054, E062-E074, E082-E094, E0A2-E0B4, E0C2-E0D4 – 5 blocks × 19 records of 77 bytes, look like stored snapshot/trip buffers |
| 7E1 | TCM "PSBG2333" | 01A0 (41 B), 01A1 (36 B) – gear / ATF temp candidates |
| 7E2 | HCU | none in these ranges (all 7F 22 31) – extended scan running |
| 7E3 | MCU | none in these ranges – extended scan running |
| 7E4 | BMS "TMPHEV-BMS" | 0101-0108, 010A-010C, 0111, 0114, 0130-0134 |
| 7E5 | OBC / VCU? | 0200-0204 |
| 7E6 | ? (HSG / engine 2?) | 01A0 (39 B, similar layout to TCM 01A0) |
| 7E7 | ? | none |

Next: diff these against the drive log to find motor / engine / gear fields.

## HCU 7E2 / MCU 7E3 – locked (2026-12-12)
Extended scan F400-F4FF, 0000-00FF, 0300-0FFF, 1000-10FF, 2000-20FF: every DID → 7F 22 31.
Extended session (10 03 → 50 03 OK) changes nothing; KWP 21xx not supported; F190 → 7F 22 12.
Data probably needs SecurityAccess (0x27) – not attempted.

Plan instead (Santa Fe PHEV = TMED: motor sits between engine clutch and 6AT input):
* **Motor RPM ≈ transmission input speed** → TCM 7E1 01A0/01A1 (Car Scanner's "torque converter speed"); verify on the drive.
* **Motor power ≈ HV battery power** (BMS V × I) minus ~0.3–5 kW aux/A-C; good enough for a gauge.
* **Engine RPM** from 010C; engine running = 010C > 0.

## 2026-12-12 READY / engine-on findings

- Address sweep 0x700-0x7FF with car READY + engine running: still only 7E0-7E7 answer.
  ABS / TPMS / BCM are not reachable through the OBD port with 11-bit physical addressing → keep TPMS/wheel speeds from CAN (comma).
- 7E0 E042..E0D4 records answer `7F 22 22` (conditionsNotCorrect) while the engine runs: engine-off only (freeze/learning data?). E02A still readable.
- **TCM 7E1 2201A0** (b[n] indexed from the 0x62 byte), correlated against 010C over 150 s of slow driving (logs/corr_idle_engine.jsonl):
  - b[7..8] u16 /4 = **engine RPM** (corr 0.98, 0 when engine off)
  - b[12..13] u16 /4 ≈ b[31..32] /4 = **input-shaft speed = motor RPM** (≈1400 rpm in EV at ~16-20 km/h; equals engine RPM when engine clutch closed)
  - b[14..15] /4: another shaft speed, ratio to b[12] changes with b[17] (3/5/7 → gear-related; to confirm)
  - b[16]: slowly rising 79→83 → temperature candidate (ATF?), offset TBD
- **7E6 2201A0** b[7..8] /4 = engine RPM too (corr 0.99).
- BMS 220101 with engine generating: current b[13..14] down to -112 A (charging), voltage 357-373 V.

## Brake blending (regen vs hydraulic) — drive 2026-12-12 17:42-18:02 UTC

Sources: comma rlog segments 64-85, extracted offline from the files (no msgq), giving `ESP12.CYL_PRES` (master-cylinder pressure, bar),
`AHB1.CR_Ahb_StDep_mm` (pedal stroke from the active hydraulic booster) and `E_EMS11.Brake_Pedal_Pos`, plus carState aEgo/vEgo.
These were merged with the OBD BMS 220101 power. Scripts: `tools/brake_blend.py`, `tools/regen_analysis.py` (OBD-only estimate).
Brake decel is -aEgo minus the modelled drag (m=2150 kg, CdA 0.95, Crr 0.012); regen at the wheel = battery charge kW / 0.85.

| brake decel | samples with pressure >1 bar | mean pressure | regen share |
|---|---|---|---|
| 0.05-0.10 g | 30% | 1.2 bar | ~65% |
| 0.10-0.15 g | 13% | 0.7 bar | ~73% |
| 0.15-0.20 g | 50% | 5.5 bar | ~60% |
| 0.20-0.25 g | 89% | 13.5 bar | ~33% |
| >0.25 g | 98-100% | 11-16 bar | ~43% |

- Normal braking up to **~0.15 g is regen-only**: the AHB holds hydraulic pressure at about 0.
- **Hydraulic blending starts around 0.15-0.2 g**, or at a pedal stroke of about 25-30 mm. Above 30 mm stroke the mean pressure is 14 bar.
- The regen ceiling seen during braking was **~34 kW battery-side (~43 kW at the wheel)**, at 40-60 km/h. Regen-only decel was smaller at high speed: 0.07-0.09 g above 60 km/h, because the power limit applies.
- Below ~10 km/h hydraulic takes over: regen fades, and pressure holds the car at the end of a stop.
- Caveats: OBD BMS power is only sampled every ~2 s and interpolated, and road grade is ignored.
