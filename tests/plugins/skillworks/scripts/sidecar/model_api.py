# A stand-in for the model's API, on this machine, so a real Session needs no login and spends no tokens.

import contextlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MESSAGES = "/v1/messages"

REPLY = {
    "id": "msg_standin", "type": "message", "role": "assistant", "model": "stand-in",
    "content": [], "stop_reason": None, "stop_sequence": None,
    "usage": {"input_tokens": 1, "output_tokens": 1},
}
SAID = {"type": "text", "text": "Done."}
ENDED = {"stop_reason": "end_turn", "stop_sequence": None}

STREAMED = (
    {"type": "message_start", "message": REPLY},
    {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
    {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": SAID["text"]}},
    {"type": "content_block_stop", "index": 0},
    {"type": "message_delta", "delta": ENDED, "usage": {"output_tokens": 1}},
    {"type": "message_stop"},
)


class Answering(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        if self.path.split("?")[0] != MESSAGES:
            self.answer(404, "application/json", "{}")
            return
        request = json.loads(body)
        self.server.requests.append(request)
        if request.get("stream"):
            self.answer(200, "text/event-stream", "".join(
                "event: {}\ndata: {}\n\n".format(event["type"], json.dumps(event)) for event in STREAMED))
        else:
            self.answer(200, "application/json", json.dumps({**REPLY, **ENDED, "content": [SAID]}))

    def do_GET(self):
        self.answer(404, "application/json", "{}")

    def do_HEAD(self):
        self.answer(404, "application/json", "")

    # The Session's proxy is this server, so a call to an outside service ends here.
    def do_CONNECT(self):
        self.answer(403, "text/plain", "")

    def answer(self, status, kind, text):
        sent = text.encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(sent)))
        self.end_headers()
        self.wfile.write(sent)

    def log_message(self, *args):
        pass


class ModelApi:
    def __init__(self, server):
        self.url = "http://127.0.0.1:{}".format(server.server_address[1])
        self.requests = server.requests


@contextlib.contextmanager
def model_api():
    with ThreadingHTTPServer(("127.0.0.1", 0), Answering) as server:
        server.requests = []
        serving = threading.Thread(target=server.serve_forever)
        serving.start()
        try:
            yield ModelApi(server)
        finally:
            server.shutdown()
            serving.join()
