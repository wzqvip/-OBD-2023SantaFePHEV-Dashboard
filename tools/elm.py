"""Minimal ELM327 client over TCP (WiFi adapters, default 192.168.0.10:35000).

Notes for this adapter (ELM327 v1.5 clone):
  * Use ATS0 (no spaces): with spaces + headers multi-frame output gets truncated.
  * The first ATSH after ATZ/ATSP is ignored until the protocol has been activated
    by one request, so init() sends 0100 once.
  * Car: 2023 Hyundai Santa Fe PHEV, ISO 15765-4 CAN 11bit 500k (ATSP6).
"""
import socket, time, re


class ELM:
    def __init__(self, host="192.168.0.10", port=35000, timeout=8):
        self.s = socket.create_connection((host, port), timeout=timeout)
        self.s.settimeout(timeout)
        self.header = None

    def _drain(self):
        self.s.settimeout(0.05)
        try:
            while self.s.recv(4096):
                pass
        except Exception:
            pass
        self.s.settimeout(8)

    def cmd(self, c, wait=6.0):
        self._drain()
        self.s.sendall((c + "\r").encode())
        buf = b""
        t0 = time.time()
        while time.time() - t0 < wait:
            try:
                d = self.s.recv(4096)
            except socket.timeout:
                break
            if not d:
                break
            buf += d
            if b">" in buf:
                break
        if b">" not in buf:
            # adapter stalled mid-response (long multi-frame): kick it back to the prompt
            try:
                self.s.sendall(b"\r")
                time.sleep(0.5)
            except OSError:
                pass
            self._drain()
        txt = buf.split(b">")[0].decode(errors="ignore").strip()
        lines = [l.strip() for l in txt.replace("\r", "\n").split("\n") if l.strip()]
        if lines and lines[0].replace(" ", "") == c.replace(" ", ""):
            lines = lines[1:]
        return lines

    def init(self):
        out = {}
        for c in ["ATZ", "ATE0", "ATL0", "ATS0", "ATH1", "ATSP6", "ATCAF1", "ATSTFF", "ATI", "ATRV", "0100"]:
            out[c] = self.cmd(c, wait=3)
        return out

    def set_header(self, tx, rx=None):
        if self.header == tx:
            return
        self.cmd("ATSH" + tx)
        rx = rx or "%03X" % (int(tx, 16) + 8)
        self.cmd("ATCRA" + rx)
        self.header = tx
        self.rx = rx

    def query(self, tx, req, partial=False):
        """Send request to ECU `tx`, return payload bytes (incl. positive response SID) or None.
        partial=True returns a TruncatedPayload when the adapter drops the tail of a long response."""
        self.set_header(tx)
        lines = self.cmd(req)
        return parse_isotp(lines, self.rx, partial)


def parse_isotp(lines, rx, partial=False):
    """Parse ATH1/ATS0 output lines like '7EC1026620101...' into the ISO-TP payload from `rx`."""
    frames = [bytes.fromhex(l[3:]) for l in lines
              if re.fullmatch(r"[0-9A-F]{3}([0-9A-F]{2})+", l) and l[:3] == rx]
    # drop "responsePending" (7F xx 78) single frames: the real answer follows
    frames = [f for f in frames if not (f[0] >> 4 == 0 and len(f) >= 4 and f[1] == 0x7F and f[3] == 0x78)]
    if not frames:
        return None
    pci = frames[0][0] >> 4
    if pci == 0:
        return frames[0][1:1 + (frames[0][0] & 0xF)]
    if pci != 1:
        return None
    total = ((frames[0][0] & 0xF) << 8) | frames[0][1]
    data = frames[0][2:]
    seq = 1
    for f in frames[1:]:
        if f[0] >> 4 == 2 and (f[0] & 0xF) == seq & 0xF:
            data += f[1:]
            seq += 1
    if len(data) >= total:
        return data[:total]
    # cheap ELM clones stop after ~9 frames (~62 bytes): optionally keep what arrived
    return TruncatedPayload(data, total) if partial else None


class TruncatedPayload(bytes):
    """Payload cut short by the adapter; .total is the length the ECU announced."""
    def __new__(cls, data, total):
        o = super().__new__(cls, data)
        o.total = total
        return o
