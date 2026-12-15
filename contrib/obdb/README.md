# OBDb contribution drafts: 2023 Santa Fe Plug-in Hybrid (TM, 1.6T TMED)

**Status: these are drafts only.** Nothing here has been pushed, forked, opened as a PR or posted anywhere.
You review them and decide whether and how to submit them.

The drafts are built from our own captures: `tools/scan_static.json`, `tools/logs/drive_20261212_*.jsonl` and
`tools/logs/corr_idle_engine.jsonl`. They contain no VIN. No `F190` / `0902` response is used anywhere.
Every response was checked with OBDb's own VIN detector (`tests/schemas/python/vin.py`, which CI also runs).

---

## 1. Target repo and branch

**Target: [`OBDb/Hyundai-Santa-Fe-Hybrid`](https://github.com/OBDb/Hyundai-Santa-Fe-Hybrid), branch `main`, model year folder `2023`.**
The drafts are based on commit `226b49f` (2026-12-12).

Why this repo:

- OBDb has no Santa Fe plug-in repo. All 942 repos in the OBDb org were checked through the GitHub API. The Hyundai
  repos are `Hyundai-Santa-Fe`, `Hyundai-Santa-Fe-Hybrid` and `Hyundai-IONIQ-PlugIn-Hybrid`, but there is no
  `Hyundai-Santa-Fe-Plug-in-Hybrid` / `-PHEV`.
- Pelican only lists "Santa Fe" (2000-2026) and "Santa Fe Hybrid" (2020-2026). There is no Santa Fe plug-in entry.
  "Plug-In Hybrid" appears only for the IONIQ.
- **The repo's existing 2023 data already comes from a Santa Fe PHEV.** It is not our car: its cumulative counters
  are different.
  - Its `7E4 220104` replies carry 32 real cell voltages. That is a 96-cell pack, while the HEV's 72-cell pack sends
    zeros after cell 72. The 2021 and 2024 HEV data shows those zeros.
  - Its `220101` pack voltage is 350-395 V. HEV data in the same repo reads 245-290 V.
  - Its max/min cell ids go above 72.

  So Pelican already files plug-in owners under "Santa Fe Hybrid", and the 2023 folder is effectively PHEV data.
- Only OBDb maintainers can create a new vehicle repo (`OBDb/.meta/create.sh`). If you would rather have a separate
  plug-in repo, ask the maintainers first. The Pelican Discord is linked in every OBDb README. These drafts would move
  over unchanged, apart from the signal ID prefix.

Caveat to mention in the PR: the 2023 folder mixes HEV and PHEV owners. A 2023 HEV owner would answer the same
commands but with 72 cells. The signalset patch below keeps that working: the extra cells decode to "no value" on
the HEV.

---

## 2. What Pelican's "tester needed" means, and what we can fill

The Pelican page never defines the term. The OBDb data shows how it works, though: each command has a `dbg` flag or
a `dbgfilter` year list.

- `"dbg": true` marks a command that no captured reply has confirmed yet, for any year.
- `"dbgfilter"` lists the years that are still unconfirmed. It always equals the years that have no test case under
  `tests/test_cases/<year>/commands/`. For example, `7E4 22 0101` has tests for 2021, 2023, 2024 and 2025, and its
  dbgfilter is `{to: 2020, years: [2022], from: 2026}`.

Pelican shows these unconfirmed (year, parameter) pairs as "tester needed": a driver with that car has to send a real
reply. The fetched page text only gives counts per group, not individual signal names. For example, the Santa Fe
Hybrid page shows "Battery: 22 of 229 supported, 207 needing a tester". So the list below was worked out from the
signalset.

Most of the repo's test data arrives automatically from Pelican app users. The near-daily "Update command data" PRs
come from Pelican uploads. Hand-written PRs with real captures work too.

### MY2023 items in `Hyundai-Santa-Fe-Hybrid` that are still unconfirmed

| Command | Signals | Our car | Draft |
|---|---|---|---|
| `7E1 22 01A0` (TCM) | engine RPM, VSS, accel pedal, turbine (= motor) speed, output speed, ATF temp, current/commanded gear, selector, brake | answers; 777 live samples | **PR 1**: 9 test cases |
| `7E4 22 0111` (BMS) | number of standard / quick charges, accumulated AC charge energy | answers; values match Car Scanner | **PR 1**: 2 test cases |
| `7E4 22 0106` (BMS) | WCS inlet temp, battery fan duty, A/C compressor RPM, PRA temp | answers; values plausible | `hold/`: not submitted yet (see section 5) |
| `7E2 22 E003` (HCU) | clutch fluid pressure, engine clutch pressure command | answers (72 B, needs ATST96+), **but no reply is saved on disk yet** | none; capture it on the next drive |
| `7E0 22 E001…E0F2` (ECM, 11 commands) | battery/injection/knock/misfire… | our ECM answers only E02A and the E042-E0D4 freeze blocks; these return negative | cannot fill |
| `770`, `7A0`, `7B3`, `7C6`, `7D4` (body/cluster/MDPS/HVAC) | doors, lights, TPMS extras, odometer… | NO DATA through our adapter | cannot fill (see section 5) |
| all `"dbg": true` commands | n/a | we only answer `7E4 010A/010B/010C/0114`; the first three do not hold cell voltages on our car | not proposed |

The Pelican app may also count the BMS signals we add in PR 2 (current, voltage, cell min/max, lifetime counters).
OBDb did not define them for this car before.

---

## 3. Files in this folder

File names use `+` where OBDb uses `|`. Example: OBDb's `7E4.7EC.220101|fc=1.yaml` is drafted here as
`7E4.7EC.220101+fc=1.yaml`. Windows cannot store `|` in a file name. `tools/copy_into_clone.sh` renames the files
back. The test runner reads `command_id` from inside each file; the name only has to follow the convention.

Test responses use the same format as the repo: ATH1 frames with headers. They were rebuilt from our reassembled
ISO-TP payloads, so the unused tail of the last frame is padded with `AA`. The payload bytes are exactly what the car
sent. Every `expected_values` entry was produced by running OBDb's own decoder on the response, against the repo's
signalset (PR 1) or the patched signalset (PR 2).

| Path | What it is |
|---|---|
| `pr1-confirm-2023/tests/test_cases/2023/commands/7E1.7E9.2201A0.yaml` | 9 TCM cases: parked (P); EV creep in 3rd with the engine off; engine idling and charging while the motor drives (clutch open) in 2nd/3rd/4th/5th/6th; and manual mode at 114 km/h with the clutch closed (engine RPM = turbine RPM) |
| `pr1-confirm-2023/tests/test_cases/2023/commands/7E4.7EC.220111.yaml` | 2 BMS charge-counter cases |
| `pr1-confirm-2023/tests/test_cases/2023/command_support.yaml` | the repo's 2023 file plus the two lines `7E1.7E9.2201A0:…` and `7E4.7EC.220111:…` |
| `pr2-signalset-additions/signalset.diff` | patch for `signalsets/v3/default.json` (applies with `git apply`; already in the repo's formatter style) |
| `pr2-signalset-additions/tests/test_cases/2023/commands/7E4.7EC.220101+fc=1.yaml` | the repo's 14 existing 2023 cases, unchanged, plus 4 of ours covering the new signals: parked, strongest charge (-135.6 A), a mid-range value and strongest discharge |
| `pr2-signalset-additions/tests/test_cases/2023/commands/7E4.7EC.220104+fc=1.yaml` | the repo's 4 existing cases plus 2 of ours with cells 65-96 |
| `pr2-signalset-additions/tests/test_cases/2023/command_support.yaml` | PR 1's file plus the new signal IDs on the 0101/0104 lines (a superset of PR 1's) |
| `hold/7E4.7EC.220106+fc=1.yaml` | 4 cases for BMS 0106, held back until the values are verified |
| `tools/gen.py`, `tools/patch.py` | scripts that regenerate the YAMLs and the patched signalset from our logs |
| `tools/copy_into_clone.sh` | copies a PR's files into a clone, restoring `|`, and applies the diff for PR 2 |

### What the signalset patch (PR 2) changes

1. **`7E4 22 0101`: adds 12 signals.** They use the standard Hyundai/Kia BMS layout, the same as
   `Kia-Sportage-PHEV` and the `Hyundai` make repo:
   - `SANTAFEHYB_HVBAT_CURR` and `SANTAFEHYB_HVBAT_VDC`
   - `SANTAFEHYB_C_V_MAX` / `_ID` and `SANTAFEHYB_C_V_MIN` / `_ID`
   - `SANTAFEHYB_VPWR_V2`
   - `SANTAFEHYB_HVBAT_CHRG_TOT_C` / `DSCH_TOT_C` / `CHRG_TOT_E` / `DSCH_TOT_E`
   - `SANTAFEHYB_DRIVE_TIME`

   The HEV test replies from 2021, 2024 and 2025 decode to sensible values with this layout too: 245-290 V, cell
   voltages around 3.6 V, plausible counters.
2. **`7E4 22 0104`: adds `SANTAFEHYB_HVBAT_CMU073…096_VOLT`.** They have `nullmin: 0`, so the HEV's zero bytes decode
   to "no value" instead of 0 V.
3. **`7E1 22 01A0`: adds a description to `SFHEV_TURBINE_SPEED_7E1`.** On TMED the traction motor sits on the
   transmission input shaft, so this signal is the motor RPM. The repo already had the signal; only the meaning was
   missing.
4. **dbgfilter for `7E1 01A0` and `7E4 0111`:** `{to:2020, from:2022}` becomes `{to:2020, years:[2022], from:2024}`,
   which marks 2023 as confirmed. Maintainer tooling may make this change automatically. Drop this hunk if they ask.

Local check: the repo's whole suite ran in a copy of the repo with the patch applied. That covers every year (192
tests, including the formatter test), JSON-schema validation against `OBDb/.schemas/signals.json`, and the
overlapping-bits check. Everything passed. PR 1 alone also passes.

---

## 4. Confidence per signal

"Verified against Car Scanner" means the same bytes decode to the value Car Scanner showed. "Verified by
correlation" means the value tracks an independent source in our logs. Only these two levels are proposed.

| Signal(s) | Bytes (b[n] from the 0x62 byte) | Confidence | Evidence |
|---|---|---|---|
| `SFHEV_RPM_7E1` | 7E1 01A0 b[7..8]/4 | verified by correlation | matches OBD 010C (median difference 0 rpm; r = 0.98 over 150 s) |
| `SFHEV_TURBINE_SPEED_7E1` (= motor RPM) | b[12..13]/4 | verified by correlation | nonzero in EV mode with engine RPM 0; equals engine RPM when the clutch is closed |
| `SFHEV_OUTPUT_SPEED_7E1`, `SFHEV_CURRENT_GEAR_7E1` | b[14..15]/4, b[24] | verified by correlation | turbine/output ratio for gears 1-6 = 4.645 / 2.828 / 1.841 / 1.386 / 1.000 / 0.772, which is the 6-speed hybrid AT ratio set |
| `SFHEV_VSS_7E1` | b[9] | verified by correlation | tracks 010D (mean difference +1 km/h; larger differences only from sample timing) |
| `SFHEV_GEAR` (selector) | b[23] | verified by correlation | 0 = PARK whenever the speed is 0 and the car is parked; 5 = DRIVE while driving; 12 (map: MANUAL) seen only at 56-115 km/h |
| `SFHEV_ATF_T_7E1` | b[16]-40 | plausible | 25 °C cold, rising to 54 °C while driving. Car Scanner's "ATF temp" was not cross-checked byte for byte |
| `SFHEV_REL_APP`, `SFHEV_COMMANDED_GEAR_7E1`, `SFHEV_BRAKE_PEDAL_7E1` | b[11], b[25], b[27] | not checked | these already exist in the repo and are decoded as-is in the tests. The brake byte reads 240/241/244 and does not look like a simple pedal flag |
| `SFHEV_NUM_STANDARD_CHG`, `SFHEV_NUM_QUICK_CHG`, `SFHEV_ACCUMULATED_NORMAL` | 7E4 0111 b[7..10], b[11..14], b[15..18] | verified against Car Scanner | 255 / 0 / 1681-1687 kWh. The 255 may be a saturated counter (0xFF) |
| `SANTAFEHYB_HVBAT_VDC`, `SANTAFEHYB_HVBAT_CURR` | 0101 b[15..16]/10, b[13..14] signed/10 | verified by correlation (and Car Scanner for voltage) | match OBD 019A: voltage within 0.1 V on average, current within a few A at the same moment |
| `SANTAFEHYB_C_V_MAX/MIN` + `_ID` | b[26], b[27], b[28], b[29] | verified against Car Scanner and by correlation | equal the max/min of the 96 cells from 0102-0104 (29 of 37 snapshots exact; the rest off by 1 count from sample timing) |
| `SANTAFEHYB_HVBAT_CMU073…096_VOLT` | 0104 b[31..38]/50 | verified by correlation | same check as above: cells 65-96 hold the pack min/max cell ids reported by 0101 |
| `SANTAFEHYB_HVBAT_CHRG/DSCH_TOT_C/E` | b[33..48]/10 | verified against Car Scanner | counters match Car Scanner and rise during charge/discharge |
| `SANTAFEHYB_DRIVE_TIME` | b[49..52] s | verified against Car Scanner | about 3758-3838 h |
| `SANTAFEHYB_VPWR_V2` (12 V) | b[32]/10 | verified by correlation | tracks OBD 0142, reading about 0.3 V lower |

**Tentative, so not proposed:**
- 0101 available charge/discharge power (b[8..11]/100).
- Max/min module temperatures and modules 1-4 (b[17..22]). Tmax equals the max of modules 1-4 in only 77 % of samples,
  so there are probably more sensors.
- 0101 inlet temperature.
- Our TCM b[17]. It is a gear-ratio code: 18 = 1st, 11 = 2nd, 7 = 3rd, 5 = 4th, 0 = 5th or P, 3 = 6th. The shaft
  ratios confirm the tentative map in `docs/pid_notes.md` and add 18 = 1st. It is redundant with
  `SFHEV_CURRENT_GEAR_7E1`, so it is not proposed.
- `7E6 22 01A0` b[7..8]/4 (engine RPM, r = 0.99). That would be a new command for a duplicate signal.
- `7E5 22 0200-0204` and `7E7 22 C102/C103`: not decoded yet.

---

## 5. What still needs a test drive or more data

1. **Plug-in charging session (most valuable).** The existing `SANTAFEHYB_HVBAT_CHARGING` (0101 bit 79) and
   `SANTAFEHYB_HVBAT_PLUG_RAPD` (bit 78) read **1 on our parked, unplugged car, on the other 2023 PHEV, and on the 2021
   HEV**, which has no charge port at all. In the standard Hyundai layout, bit 79 is the BMS main relay and the
   charge/port flags are bits 72-74. Log `7E4 220101` before, during and after an AC charge to see which bit changes.
   Then propose a fix with that evidence. The drafts leave these signals as they are, and the test values simply
   reflect what the repo decodes today.
2. **`7E2 22 E003` / `E004`.** `tools/drive_logger.py` now polls them (uncommitted change), so the next drive will
   produce replies. With those, an E003 test case for 2023 can be drafted the same way: `tools/gen.py` needs one more
   block. Remember ATST96+.
3. **`7E4 22 0106` (in `hold/`).** Confirm the temperatures against Car Scanner, for example "Battery inlet temp" and
   "PRA temp". Also confirm that byte 15 × 20 is the A/C compressor RPM: switch the A/C on and off while parked. Then
   move the file into PR 1.
4. **Body modules (`7A0`, `770`, `7B3`, `7C6`, `7D4`) give NO DATA through our adapter, yet the other 2023 PHEV in OBDb
   answered `7A0 22C00B` (TPMS).** The likely cause is the adapter or protocol setup, not the car. Possibilities:
   flow-control settings (OBDb sets `fcm1`, so try `ATFCSH7A0`, `ATFCSD300000`, `ATFCSM1`), the receive filter
   (`ATCRA7A8`), or the car's state when you query. A working 7A0/770/7C6 read would confirm many more 2023 items.
5. **A "commands our car does not support" list.** OBDb's 2021 file has an `unsupported_commands_by_ecu` section;
   2023 has none. Candidates from our scans:
   - 7E0 `E001-E023`, `E0F2`
   - 7E1 `01A4`, `01A5`
   - 7E4 `0201`, `0204`, `0205`
   - 7E5 `E001-E003`, `E011`

   `scan_dids.py` printed the negative codes but did not save them, so we don't know whether each one was a real
   `7F 22 31` or a timeout. Re-run with the NRC saved before proposing these. The 7E2 ones especially need the long
   timeout.
6. **Gear selector value 12** (mapped to MANUAL): confirm by using the paddles or manual gate and watching b[23].

---

## 6. How to submit (you do this, or approve it)

This work does not need any special access: it is a normal fork-and-PR. The repo contains file names with `|`, so a
plain clone **fails to check out on Windows**. Use WSL (work inside `~/`, not `/mnt/c`), a Linux/macOS machine, or a
GitHub Codespace. The repo ships a `.devcontainer` (`ghcr.io/obdb/devcontainer`) that has the test tools.

1. **Fork** `OBDb/Hyundai-Santa-Fe-Hybrid` on GitHub, for example with the Fork button or `gh repo fork OBDb/Hyundai-Santa-Fe-Hybrid --clone`.
2. **Branch:**
   ```bash
   cd Hyundai-Santa-Fe-Hybrid
   git checkout -b santa-fe-phev-2023-tcm-bms
   ```
3. **Copy the files** from this folder. Use either the WSL path to this repo or a copy of `contrib/obdb`:
   ```bash
   /path/to/contrib/obdb/tools/copy_into_clone.sh pr1 .
   # for the second PR (or together with the first in one PR):
   /path/to/contrib/obdb/tools/copy_into_clone.sh pr2 .
   ```
   If upstream `main` has moved since `226b49f` and changed the 2023 `command_support.yaml` or the 0101/0104 test
   files, merge by hand: keep upstream's lines and add ours. If `git apply` complains, re-run
   `tools/patch.py` on the new `default.json`.
4. **Run the tests**, the same way CI does:
   ```bash
   git clone --depth 1 https://github.com/OBDb/.schemas.git tests/schemas
   cp /path/to/OBDb-.devcontainer/template/tests/test_responses.py tests/   # or open in the devcontainer, which copies it
   pip install -r tests/schemas/requirements.txt
   pytest tests/ --ignore=tests/schemas -n auto
   ```
   Don't commit `tests/schemas` or the copied `tests/test_responses.py`.
5. **Commit and push to your fork**, then open a PR against `OBDb/Hyundai-Santa-Fe-Hybrid:main`. Two small PRs are
   easier to review: PR 1 is test data only; PR 2 changes the signalset plus its tests and assumes PR 1. One combined
   PR is also fine. Suggested texts:

   **PR 1 title:** `Confirm the TCM 01A0 and BMS 0111 reads for MY2023 (Santa Fe Plug-in Hybrid)`
   > Replies captured with an ELM327 from a US 2023 Santa Fe Plug-in Hybrid (TM, 1.6T TMED, 6AT).
   > - `7E1 22 01A0`: 9 cases (park, EV creep, engine charging with the clutch open in gears 2-6, manual mode with the clutch closed). The engine RPM matches 010C. Turbine/output ratios per gear are 4.645/2.828/1.841/1.386/1.000/0.772, which confirms `SFHEV_CURRENT_GEAR_7E1`.
   > - `7E4 22 0111`: 2 cases. The values match Car Scanner.
   > Frames were rebuilt from reassembled payloads (padding `AA`). The repo's existing 2023 data also appears to come from a PHEV (96 cells in 0104).

   **PR 2 title:** `Add the BMS 0101 pack readings and cells 73-96 (96-cell plug-in pack)`
   > Adds pack current and voltage, max/min cell and their ids, 12 V, lifetime Ah/kWh counters and operating time to `7E4 22 0101`. This is the standard Hyundai BMS layout, checked against OBD 019A and Car Scanner. It also adds cells 73-96 to `0104` with `nullmin: 0`, so the 72-cell HEV pack decodes them as no value. All existing tests for every year still pass.

6. Optional, per OBDb's own `AGENTS.md`: OBDb asks anyone who **ships a product** built on its data to email
   support@clutch.engineering and join the Pelican Discord first. That does not apply to a personal dashboard. It
   would apply if you ever publish the head-unit app.
