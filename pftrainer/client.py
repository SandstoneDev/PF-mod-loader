"""Live MemoryBackend over the PPSSPP WebSocket debugger (subprotocol
debugger.ppsspp.org). Each request carries a unique ticket; responses echo it."""
import base64
import json
import struct
import urllib.request

from .backend import MemoryBackend


class PPSSPPClient(MemoryBackend):
    def __init__(self, host="127.0.0.1", port=None):
        import websocket  # websocket-client
        url = self._discover(host, port)
        self.ws = websocket.create_connection(url, subprotocols=["debugger.ppsspp.org"], timeout=5)
        self._ticket = 0

    @staticmethod
    def _discover(host, port):
        """Resolve the PPSSPP debugger WebSocket URL.

        If a port is given, connect directly: ws://host:port/debugger (use the
        port PPSSPP prints when the debugger is enabled). Otherwise use PPSSPP's
        matchmaking list (report.ppsspp.org/match/list) — PPSSPP registers there
        when 'Allow remote debugger' is on — and pick the matching instance."""
        if port:
            return f"ws://{host}:{port}/debugger"
        local = host in ("127.0.0.1", "localhost", "::1")
        data, last = None, None
        for url in ("https://report.ppsspp.org/match/list",
                    "http://report.ppsspp.org/match/list"):
            try:
                # report.ppsspp.org rejects the default python-urllib User-Agent (403);
                # send a browser-like UA like the official web debugger does.
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 pf-mod-suite"})
                with urllib.request.urlopen(req, timeout=6) as r:
                    data = json.load(r)
                break
            except Exception as e:
                last = e
        if not data:
            raise RuntimeError(
                "Cannot reach PPSSPP matchmaking (%s). 'Allow remote debugger' must be ON "
                "(PPSSPP > More settings > Tools > Developer tools). If the matchmaking "
                "server is blocked on your network, open the PPSSPP debugger UI once to read "
                "its ws:// port and type that Port into the field here." % (last,))
        entry = next((e for e in data if e.get("ip") == host), data[0])
        p = entry.get("p") or entry.get("port")
        # on the same machine PPSSPP is reachable at 127.0.0.1 regardless of the
        # LAN ip it registered; only use the registered ip for a remote host.
        ip = "127.0.0.1" if local else (entry.get("ip") or host)
        if not p:
            raise RuntimeError("PPSSPP matchmaking returned no port; enter Port manually.")
        return f"ws://{ip}:{p}/debugger"

    def _req(self, event, **params):
        self._ticket += 1
        ticket = str(self._ticket)
        params.update(event=event, ticket=ticket)
        self.ws.send(json.dumps(params))
        while True:
            resp = json.loads(self.ws.recv())
            if resp.get("ticket") == ticket:
                if resp.get("event") == "error":
                    raise RuntimeError(resp.get("message", "ppsspp error"))
                return resp

    def read_u8(self, addr):  return self._req("memory.read_u8", address=addr)["value"]
    def read_u16(self, addr): return self._req("memory.read_u16", address=addr)["value"]
    def read_u32(self, addr): return self._req("memory.read_u32", address=addr)["value"]

    def write_u8(self, addr, val):  self._req("memory.write_u8", address=addr, value=val & 0xFF)
    def write_u16(self, addr, val): self._req("memory.write_u16", address=addr, value=val & 0xFFFF)
    def write_u32(self, addr, val): self._req("memory.write_u32", address=addr, value=val & 0xFFFFFFFF)

    def read_bytes(self, addr, size):
        resp = self._req("memory.read", address=addr, size=size)
        return base64.b64decode(resp["base64"])

    def write_bytes(self, addr, data):
        self._req("memory.write", address=addr, base64=base64.b64encode(data).decode())

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass
