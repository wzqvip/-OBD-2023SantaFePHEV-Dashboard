"""TCP man-in-the-middle logger between a phone OBD app (e.g. Car Scanner) and the WiFi ELM327.

Phone (on the adapter's WiFi)  ->  laptop:35000  ->  192.168.0.10:35000
Every command and response is appended to sniff_log.txt with timestamps.
"""
import socket, threading, time, sys

ADAPTER = ("192.168.0.10", 35000)
LISTEN = ("0.0.0.0", int(sys.argv[1]) if len(sys.argv) > 1 else 35000)
log = open("sniff_log.txt", "a", encoding="utf8", buffering=1)


def pump(src, dst, tag):
    buf = b""
    try:
        while True:
            d = src.recv(4096)
            if not d:
                break
            dst.sendall(d)
            buf += d
            sep = b"\r" if tag == ">>" else b">"
            while sep in buf:
                chunk, buf = buf.split(sep, 1)
                txt = chunk.decode(errors="ignore").replace("\r", " | ").strip(" |")
                if txt:
                    line = f"{time.strftime('%H:%M:%S')} {tag} {txt}"
                    log.write(line + "\n")
                    print(line, flush=True)
    except OSError:
        pass
    finally:
        for s in (src, dst):
            try:
                s.close()
            except OSError:
                pass


srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(LISTEN)
srv.listen(1)
print("listening on", LISTEN, "->", ADAPTER, flush=True)
while True:
    c, addr = srv.accept()
    print("client", addr, flush=True)
    log.write(f"=== client {addr} {time.ctime()}\n")
    a = socket.create_connection(ADAPTER)
    threading.Thread(target=pump, args=(c, a, ">>"), daemon=True).start()
    threading.Thread(target=pump, args=(a, c, "<<"), daemon=True).start()
