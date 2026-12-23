import json
from pftrainer.client import PPSSPPClient

class FakeWS:
    """Echoes a canned response for each request, matching its ticket."""
    def __init__(self, responder):
        self.responder = responder
        self.sent = []
    def send(self, text):
        self.sent.append(json.loads(text))
    def recv(self):
        req = self.sent[-1]
        resp = dict(self.responder(req))
        resp["ticket"] = req["ticket"]
        return json.dumps(resp)

def make_client(responder):
    c = PPSSPPClient.__new__(PPSSPPClient)   # bypass real connect
    c.ws = FakeWS(responder)
    c._ticket = 0
    return c

def test_read_u32_request_and_parse():
    c = make_client(lambda req: {"value": 0xCAFEBABE} if req["event"] == "memory.read_u32" else {})
    val = c.read_u32(0x08900000)
    assert val == 0xCAFEBABE
    sent = c.ws.sent[-1]
    assert sent["event"] == "memory.read_u32" and sent["address"] == 0x08900000

def test_write_u32_request():
    c = make_client(lambda req: {"value": req.get("value", 0)})
    c.write_u32(0x08900000, 7)
    sent = c.ws.sent[-1]
    assert sent["event"] == "memory.write_u32" and sent["address"] == 0x08900000 and sent["value"] == 7

def test_read_bytes_base64():
    import base64
    payload = base64.b64encode(b"\x01\x02\x03\x04").decode()
    c = make_client(lambda req: {"base64": payload})
    assert c.read_bytes(0x100, 4) == b"\x01\x02\x03\x04"
