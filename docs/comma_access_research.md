# Getting live data off the comma 4 without disturbing openpilot

Device: comma 4 ("mici"), sunnypilot v2026.002.004 (802cfde, release-mici), reached over SSH at 10.240.4.171.
Research date: 2026-12-12. Everything was done **read-only** while openpilot was onroad. No msgq/cereal sockets
were created, and no openpilot files, params or processes were touched. One helper script was written to `/tmp`
and deleted straight after it ran.

---

## 1. Root cause of the earlier `commIssue`

### msgq has a fixed number of reader slots

- `msgq_repo/msgq/msgq.h:9`: `#define NUM_READERS 15`.
- The header of each `/dev/shm/msgq_<topic>` file holds these arrays: `num_readers`, `write_pointer`,
  `write_uid`, `read_pointers[15]`, `read_valids[15]` and `read_uids[15]` (msgq.h:16-23).

### `msgq_init_subscriber` (msgq.cc:184-231)

- It increments `num_readers` with a CAS loop. **Slots are never released.** No code path decrements
  `num_readers` when a reader exits.
- If `num_readers + 1 > 15` (msgq.cc:196-210), it evicts **every** reader:
  - it sets `num_readers = 0`, `read_valids[i] = false` and `read_uids[i] = 0`;
  - it sends SIGUSR2 to each old reader thread.
- An evicted reader notices only on its next `msgq_msg_ready`/`msgq_msg_recv` call (msgq.cc:324-328 and 353-357):
  - its uid no longer matches, so it calls `msgq_init_subscriber` again;
  - `msgq_reset_reader` then moves its read pointer to the current write pointer;
  - any messages still queued for it are dropped.

### Live slot occupancy (decoded with a plain `open(...,'rb').read()` of the header; reader tid = low 32 bits of `read_uid`)

| topic | used | live owners | dead slots |
|---|---|---|---|
| carState | **15/15** | ui, loggerd, modeld, locationd (py and C++), calibrationd, torqued, controlsd, selfdrived, dmonitoringd, paramsd, lagd, plannerd, radard, feedbackd | 0 |
| deviceState | **15/15** | manager, ui, uploader, statsd, pandad x2, sunnylink statsd, **athenad x4**, sunnylinkd, loggerd, modeld, selfdrived | 0 |
| radarState | 11/15 | ui, loggerd, controlsd, selfdrived, plannerd | **6** |
| selfdriveState | 9/15 | ui, hardwared, pandad, loggerd, soundd, controlsd, dmonitoringd, plannerd | 1 |
| liveTracks | 10/15 | loggerd, radard | **8** |
| can | 9/15 | loggerd, card | **7** |
| pandaStates | 8/15 | manager, ui, hardwared, loggerd, selfdrived, card | 2 |

**Stock sunnypilot already fills every carState and deviceState slot with live readers.**

### Why it broke, and why our bridge and test scripts made it worse

- **A permanent livelock.** With 16 live readers and 15 slots, each re-registration overflows and evicts everyone
  again, so it never settles. Each eviction makes every reader, selfdrived included, skip to "now" and miss
  messages. selfdrived sees carState and deviceState as missing or late and raises `commIssue`. The 16th reader
  was our SubMaster on carState/deviceState, and it stayed connected.
- **Periodic re-subscription.** Each new `sub_sock`/SubMaster registers another slot. On a full topic, that
  re-registration starts a fresh eviction storm.
- **Repeated test scripts.** Each run left a **dead slot** behind (see the 6/8/7 dead slots on radarState,
  liveTracks and can). Dead slots stay until some overflow forces a global eviction. Each leftover brings those
  topics closer to their own eviction storm, and every later script run or process restart can trigger it.
- The dead slots are harmless while they sit there: the writer only flags them invalid. They also clear on the
  next global eviction or reboot.
- **No extra msgq reader of any kind is safe on carState or deviceState.**
- Side note: a stock process restarting (for example a ui crash) also triggers one eviction, but then 15 live
  readers settle back. Stock is close to the limit but stable. Our extra reader made it unstable.

---

## 2. Options

### A. Tail the log files loggerd is already writing (RECOMMENDED)

**How it works.** loggerd is already one of the 15 readers on every topic. It writes every message to
`/data/media/0/realdata/<route>--<seg>/rlog.zst` (all messages) and to `qlog.zst` (decimated messages).
Reading those files touches no shared memory and no openpilot process.

**What the code shows**

- `system/loggerd/logger.cc:189-193`:
  - it creates `rlog.lock`, then opens `rlog.zst` and `qlog.zst` through `ZstdFileWriter`;
  - the lock file is removed when the segment closes (logger.cc:175-182);
  - so "a `rlog.lock` exists" means "this segment is live".
- `logger.h:12`: `LOG_COMPRESSION_LEVEL = 10`.
- `zstd_writer.cc`: one zstd frame per file.
  - Input is cached until `ZSTD_CStreamInSize()` (about 128 KB), then compressed with `ZSTD_e_continue`.
  - Output goes through stdio `fwrite`, buffered in 4 KB pieces.
  - The frame is ended (`ZSTD_e_end`) only at segment close.
  - A streaming zstd decompressor can follow the growing file from byte 0. Verified: Python
    `zstandard.decompressobj()` decoded the live, unfinished files cleanly.
- `loggerd.cc:292,311`:
  - every message goes to rlog;
  - it goes to qlog when `counter % decimation == 0`, using the third field in `cereal/services.py`.
- Data is plain concatenated capnp `Event` messages (standard capnp framing).
- Segments rotate about every 60 s.

**Topic rates**

| topic | publish rate | rlog | qlog |
|---|---|---|---|
| carState (also carStateSP) | 100 Hz | 100 Hz | 10 Hz |
| selfdriveState (also SP) | 100 Hz | 100 Hz | 10 Hz |
| controlsState / carControl / carOutput | 100 Hz | 100 Hz | 10 Hz |
| radarState | 20 Hz | 20 Hz | 4 Hz |
| longitudinalPlan | 20 Hz | 20 Hz | 2 Hz |
| liveTracks | 20 Hz | 20 Hz | not logged |
| deviceState | 2 Hz | 2 Hz | 2 Hz |
| pandaStates | 10 Hz | 10 Hz | 10 Hz |
| can (raw, all buses) | 100 Hz | full rate | about 3 per segment (useless) |

**Measurements on the device (segment `...--66/67/68` of the live drive)**

| | rlog.zst | qlog.zst |
|---|---|---|
| Size per 60 s segment | 11.4-12.8 MB (about 210 KB/s) | about 0.5 MB (about 8 KB/s) |
| Compression ratio | about 3.5x (about 45 MB/min raw, about 100k msgs/min) | about 5.8x |
| How the file grows | several times per second, in 4 KB multiples | in 20-24 KB steps, about every 3 s |
| **Measured latency** (device `time.monotonic()` at read minus newest decoded `logMonoTime`) | **0.07 s and 0.38 s** | **about 5.9 s** |

- Older truncated segments exist, for example route `00000015--...--343`, which ends mid-message. Readers must
  tolerate a partial trailing message.
- Pick the live segment by route and segment number, or by the presence of `rlog.lock`. Directory mtime or
  plain sort order is not reliable: our first attempt picked the wrong segment.

**Risk to openpilot: about zero.**

- The comma only reads files, which is what `uploader` already does.
- The only cost is sshd sending about 210 KB/s, which is a few percent of one core.
- All decompression and capnp parsing should run on the laptop or phone, not on the comma.
- `/data` is 90 % full, but we add no writes.

**Effort: moderate.**

1. Run a follow loop on the comma, as one long-lived `ssh -n` command:
   - find the newest segment of the current route;
   - stream `rlog.zst` from offset 0 (`tail -c +1 -f`, or a 20-line Python read-and-sleep loop);
   - switch files when `rlog.lock` disappears or a new segment directory appears.
2. On the laptop:
   - run a `zstandard` streaming decompressor and split capnp frames;
   - decode with pycapnp and the schemas copied from `/data/openpilot/cereal/*.capnp`, read-only via `scp`;
   - keep only the latest message per topic and publish at 1-10 Hz to the dashboard.
3. When joining mid-segment, decode from the start of the segment and skip ahead. This is at most about
   12 MB, under 1 s on a laptop.
   - For a quick first look, the custom frame walker used for this report (logMonoTime plus union tag without
     pycapnp) already works.

**Data available:** everything in the comma logs.

- carState: `vEgo`, `gas`/`gasPressed`, `brake`/`brakePressed`, `gearShifter`, `cruiseState`, blinkers, steering,
  doors, seatbelt.
- selfdriveState / controlsState: engaged, enabled, alerts, state.
- radarState: lead distance, relative speed and acceleration.
- liveTracks: radar tracks.
- longitudinalPlan, modelV2, deviceState (temperatures, battery), pandaStates.
- **Raw CAN** for every bus the panda sees, at full rate.
- TPMS is **not** a field in `car.capnp`. It would have to be decoded from raw CAN, and only if the TPMS frame
  is on a bus the harness sees (not verified).

**Use qlog only** as a low-bandwidth fallback (about 8 KB/s). Its 3-6 s latency is too slow for a live dashboard.

### B. Existing network services

`ss -ltnp` shows only **sshd :22** and systemd-resolved :53 on localhost. No openpilot or sunnypilot service
listens locally.

| service | running? | what it does | can it feed us? |
|---|---|---|---|
| athenad (`system/athena/athenad.py`) | yes (pid 18358) | outbound websocket to `wss://athena.comma.ai` (line 45); holds `SubMaster(['deviceState'])` (line 262) | Its `getMessage` RPC (line 343) **creates a new `sub_sock` on every call**. On carState or deviceState that is exactly the eviction bug. It is also cloud-only, needs internet, and would route vehicle data via comma's servers. `startLocalProxy` only forwards port 22. **Not usable.** |
| sunnylinkd (`sunnypilot/sunnylink/athena/sunnylinkd.py`) | yes (pid 19750) | outbound to `wss://athena.sunnylink.ai` (line 38); reuses athenad's jsonrpc `dispatcher` and handler (imports at lines 19-25); `LOCAL_PORT_WHITELIST = {8022}` | Same risk as athenad (`getMessage` is probably exposed through the shared dispatcher; not verified). Cloud-only. **Not usable.** |
| webrtcd (`system/webrtc/webrtcd.py`) | **no** | `process_config.py:160`, condition `notcar` (comma body only) | It would need forcing on, which modifies openpilot. It subscribes through messaging, so it adds readers. **No.** |
| msgq to zmq `bridge` (`cereal/messaging/bridge`) | **no** | `process_config.py:159`, `notcar` | It registers one msgq reader per bridged topic: the same eviction problem. **No.** |
| sunnylink statsd / uploader / mapd | statsd yes | statsd sends telemetry to sunnylink; uploader uploads logs | No local real-time endpoint. |
| Dashy / fleet-manager-style web UI | not present in this build | none | none |

**Parameters seen (reported only, nothing changed)**

- loggerd runs under the `logging` condition (`process_config.py:27-28`), which `DisableLogging` affects only
  for notCar. Not set on this device.
- The `uploader_ready` and `use_sunnylink_uploader` shims gate the uploaders.

### C. Other approaches

| idea | how | risk | verdict |
|---|---|---|---|
| **C1. Passive read-only ring reader on `/dev/shm/msgq_<topic>`** | `open(O_RDONLY)` plus `mmap(PROT_READ)`. Never call `msgq_init_subscriber`. Read `write_pointer`. Walk the ring yourself: each message is an int64 size followed by data, 8-byte aligned, with size -1 meaning wraparound (msgq.cc:236-312). Re-check `write_pointer` cycles after each copy to throw away torn reads. | It never touches `num_readers`, `read_uids` or `read_valids`, so it **cannot evict anyone**, and the kernel enforces read-only access. The remaining risk is bugs in our own code, plus CPU use (keep polling at about 20 Hz and conflate to the latest message). It must never be opened with `O_CREAT`/`O_RDWR`, and it must never use `cereal.messaging` or `msgq` Python bindings. | Viable for about 10 ms latency, but it is custom code running on the comma and depends on msgq internals that could change on update. Build only if 0.1-0.4 s from Option A is not enough, and test offroad first. |
| C2. Reuse a dead slot | Write our uid into a stale `read_uids[i]` | Requires writing to shm with no lock while openpilot's CAS loop runs. carState and deviceState have no dead slots anyway. | **Unsafe. No.** |
| C3. New subscriber on non-full topics (liveTracks 10/15, can 9/15) | normal `sub_sock` | It would not evict right now, but each run leaks a slot (proved by the current dead slots). When the topic reaches 15, every reader on it is evicted (card on `can`, radard on `liveTracks`). | **No.** |
| C4. Talk to the panda directly | USB/SPI to the panda | pandad owns the device. A second client would fight pandad and can break safety heartbeats and the car interface. | **No.** |
| C5. VisionIPC (`/dev/shm` camera buffers) | connect as a VisionIPC client | Adds a client to camerad, uses a lot of CPU and bandwidth, and gives no vehicle data. | **No.** |
| C6. Separate CAN hardware (this repo's ELM/OBD path, or a second CAN tap) | independent of the comma | Zero risk to openpilot; any risk is on the car bus side. | Good complement, especially for PHEV-specific data (BMS, motor, TPMS via UDS) that openpilot does not log. |

---

## 3. Recommended design

```
comma (read-only)                               laptop / phone
-----------------                               --------------------------------------------
ssh -n comma@10.240.4.171 'follow.sh'   ---->   zstd stream decompress (python-zstandard)
  follow.sh: find current route's live          -> capnp frame split -> pycapnp decode
  segment (rlog.lock present), cat the          -> keep latest per topic (carState, selfdriveState,
  rlog.zst from byte 0 while growing,              radarState, liveTracks, deviceState, can)
  roll to next segment on rotation              -> throttle to 1-10 Hz -> dashboard / head unit
```

1. **Data path: tail `rlog.zst` over SSH.**
   - Measured end-to-end log latency on the comma: 0.07-0.4 s.
   - Bandwidth: about 210 KB/s.
   - Zero msgq interaction.
   - Do all decoding off the comma.
2. **On the comma, run only `cat`/`tail`, or a tiny file-reading loop.**
   - No `cereal`, `messaging` or `msgq` imports.
   - No writes under `/data/openpilot` or `/data/params`.
   - Always wrap the command in `timeout` or watchdog it from the laptop.
   - Reconnect with backoff, not a tight loop.
3. **Remove the old `comma_bridge/bridge.py` SubMaster approach** for good. Keep its deploy disabled (commit
   67e5f26 already does this).
4. **Get PHEV powertrain data from the existing OBD/UDS path** and merge it on the laptop. If TPMS turns out to
   be on a bus the panda sees, it can also come from the rlog `can` messages.
5. Optional later, only if sub-100 ms latency is ever needed: build the C1 passive read-only shm reader, and
   validate it offroad first.

Clearing the leftover dead slots (liveTracks, can, radarState) happens by itself at the next reboot. **Do not**
try to clean them up live.

---

## 4. Still unverified

- **Long-run behaviour of a continuous rlog tail.** Only snapshot reads were done. Not yet measured: sshd CPU
  over a full drive, and how it behaves across a route change (new route counter) or on going offroad.
- **Latency spread.** Two rlog samples (0.07 s and 0.38 s) and one valid qlog sample (5.9 s). The worst case
  under load could be higher; zstd may hold back up to about one block internally.
- **pycapnp on Windows/Android.** Not tested. The current dashboard host has `zstandard` 0.19 but no `capnp`.
  The head unit is Android 4.4 on ARMv7, so decoding should happen on the laptop or phone, not the head unit.
- **Whether the Santa Fe PHEV TPMS frames are on any bus the comma harness sees.** If not, TPMS needs the
  OBD path.
- **Whether `getMessage` is reachable through sunnylinkd's dispatcher.** Likely, because it imports athenad's
  handler, but this is moot since we will not use it.
- **The C1 passive shm reader.** Designed from reading msgq.cc only. No code was written or run.

> **Update (main session):** TPMS is on a bus the comma sees. Before it was disabled, the bridge decoded `TPMS11` from bus 0 raw CAN with plausible values: FL/FR/RL/RR = 32/33/33/32 psi, unit=0. So TPMS can come from the rlog `can` messages. UDS cannot be used, because no TPMS/BCM ECU answers on the OBD port.
