"""Dashboard backend: polls the ELM327 (or replays a recorded log), decodes, derives, pushes over WebSocket.

  python server.py                       # live OBD (adapter 192.168.0.10:35000)
  python server.py --replay ../tools/logs/drive_20261212_124224.jsonl [--speed 2]
Then open http://localhost:8080 (or http://<laptop-ip>:8080 from a phone).
"""
import argparse, asyncio, json, os, sys, threading, time

from aiohttp import web

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
import signals                      # noqa: E402
from metrics import Metrics         # noqa: E402

PUSH_HZ = 2


class State:
    def __init__(self):
        self.sig, self.ts = {}, {}
        self.lock = threading.Lock()
        self.page = "drive"
        self.src, self.status = "", "starting"

    def feed(self, tx, req, payload, t=None):
        vals = signals.decode(tx, req, payload)
        t = t or time.time()
        with self.lock:
            for k, v in vals.items():
                self.sig[k] = v
                self.ts[k] = t

    def snapshot(self):
        with self.lock:
            return dict(self.sig), dict(self.ts)


def obd_thread(st, host, port, log_path):
    from elm import ELM
    log = open(log_path, "a", buffering=1) if log_path else None
    st.src = "obd"
    mi = pi = 0
    while True:
        try:
            st.status = "connecting"
            e = ELM(host, port)
            e.init()
            e.cmd("ATST64")
            st.status = "ok"
            while True:
                batch = list(signals.FAST) + [signals.MEDIUM[mi % len(signals.MEDIUM)]]
                mi += 1
                extra = signals.PAGE_EXTRA.get(st.page)
                if extra:
                    batch.append(extra[pi % len(extra)])
                    pi += 1
                for tx, req in batch:
                    p = e.query(tx, req, partial=True)
                    if p is None:
                        continue
                    st.feed(tx, req, bytes(p))
                    if log:
                        log.write(json.dumps({"t": round(time.time(), 3), "tx": tx, "req": req, "hex": p.hex()}) + "\n")
        except OSError as ex:
            st.status = "adapter offline: %s" % ex
            time.sleep(3)


def replay_thread(st, path, speed, loop):
    st.src = "replay:" + os.path.basename(path)
    while True:
        recs = [json.loads(l) for l in open(path) if l.strip()]
        recs = [r for r in recs if r.get("hex")]
        st.status = "ok"
        t_log0, t_real0 = recs[0]["t"], time.time()
        for r in recs:
            wait = (r["t"] - t_log0) / speed - (time.time() - t_real0)
            if wait > 0:
                time.sleep(wait)
            st.feed(r["tx"], r["req"], bytes.fromhex(r["hex"]))
        if not loop:
            st.status = "replay finished"
            return
        time.sleep(2)


def build_payload(st, met):
    sig, ts = st.snapshot()
    now = time.time()
    m = met.compute(sig, now, ts)
    age = {k: round(now - t, 1) for k, t in ts.items()}
    return {"t": now, "src": st.src, "status": st.status, "sig": sig, "age": age, "m": m}


def make_app(st, met):
    app = web.Application()
    clients = set()

    async def index(_):
        return web.FileResponse(os.path.join(HERE, "static", "index.html"))

    async def ws_handler(req):
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(req)
        clients.add(ws)
        try:
            async for msg in ws:
                try:
                    cmd = json.loads(msg.data)
                except (ValueError, TypeError):
                    continue
                if cmd.get("page"):
                    st.page = cmd["page"]
                if cmd.get("cmd") == "reset_trip":
                    met.reset_trip()
        finally:
            clients.discard(ws)
        return ws

    async def pusher(_app):
        async def run():
            while True:
                data = json.dumps(build_payload(st, met), default=float)
                for ws in list(clients):
                    try:
                        await ws.send_str(data)
                    except Exception:
                        clients.discard(ws)
                await asyncio.sleep(1 / PUSH_HZ)
        task = asyncio.create_task(run())
        yield
        task.cancel()

    app.router.add_get("/", index)
    app.router.add_get("/ws", ws_handler)
    app.router.add_static("/static", os.path.join(HERE, "static"))
    app.cleanup_ctx.append(pusher)
    return app


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", help="drive_*.jsonl to replay instead of live OBD")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--host", default="192.168.0.10")
    ap.add_argument("--port", type=int, default=35000)
    ap.add_argument("--http", type=int, default=8080)
    ap.add_argument("--nolog", action="store_true", help="don't record raw OBD responses")
    a = ap.parse_args()
    st, met = State(), Metrics()
    if a.replay:
        threading.Thread(target=replay_thread, args=(st, a.replay, a.speed, a.loop), daemon=True).start()
    else:
        logdir = os.path.join(HERE, "..", "tools", "logs")
        os.makedirs(logdir, exist_ok=True)
        log = None if a.nolog else os.path.join(logdir, time.strftime("dash_%Y%m%d_%H%M%S.jsonl"))
        threading.Thread(target=obd_thread, args=(st, a.host, a.port, log), daemon=True).start()
    print("dashboard on http://0.0.0.0:%d" % a.http, flush=True)
    web.run_app(make_app(st, met), host="0.0.0.0", port=a.http, print=None)


if __name__ == "__main__":
    main()
